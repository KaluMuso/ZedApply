"""Offline branded job-card renderer — a free alternative to Canva autofill.

Canva's autofill + brand-template APIs are Enterprise-only, so they cannot back
an affordable plan. This renders the same 1080x1080 social card locally with
Pillow (already a dependency) using the bundled DejaVu fonts, uploads the PNG to
the public ``social-cards`` Supabase bucket, and returns the public URL — the
same shape ``canva_api.render_job_card`` returns, so callers are interchangeable.

Fields are all optional; the layout adapts:
  * structured job (company/salary/location/deadline present) -> labelled meta rows
  * generic content post (title + body only) -> title + wrapped body paragraph
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

from fastapi.concurrency import run_in_threadpool
from PIL import Image, ImageDraw, ImageFont
from supabase import Client

logger = logging.getLogger(__name__)

_BUCKET = "social-cards"
_SIZE = 1080
_FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

# Brand palette — mirrors apps/frontend/tailwind.config.ts.
_GREEN = (14, 92, 58)       # primary #0E5C3A
_GREEN_DARK = (7, 55, 36)   # primary.700 #073724
_COPPER = (217, 119, 6)     # accent #D97706
_COPPER_DARK = (180, 83, 9)  # accent.600 #B45309
_OFFWHITE = (250, 250, 247)  # #FAFAF7
_INK = (23, 37, 30)          # near-black green ink
_MUTED = (110, 123, 114)     # muted label grey-green

# Which field labels to show, in order, when present.
_META_FIELDS: list[tuple[str, str]] = [
    ("salary", "SALARY"),
    ("location", "LOCATION"),
    ("deadline", "CLOSES"),
]


def local_card_status() -> dict[str, Any]:
    """Status row for the admin Social integrations panel.

    The local renderer needs no API keys, so it is always available — it is
    the free default when Canva (Enterprise-only autofill) is not configured.
    """
    return {
        "provider": "local_card_renderer",
        "enabled": True,
        "configured_keys": {},
    }


def _font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(_FONT_DIR / name), size)


def _wrap(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
    max_lines: int,
) -> list[str]:
    """Greedy word-wrap; last line gets an ellipsis if the text overflows."""
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
            if len(lines) == max_lines:
                break
    if len(lines) < max_lines and current:
        lines.append(current)
    # Truncate the final line with an ellipsis if content remains.
    consumed = sum(len(line.split()) for line in lines)
    if consumed < len(words) and lines:
        last = lines[-1]
        while draw.textlength(last + "…", font=font) > max_width and last:
            last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
        lines[-1] = last + "…"
    return lines


def _render_png(fields: dict[str, str]) -> bytes:
    img = Image.new("RGB", (_SIZE, _SIZE), _GREEN)
    draw = ImageDraw.Draw(img)

    # Off-white panel inset inside a green frame.
    pad = 56
    draw.rounded_rectangle(
        (pad, pad, _SIZE - pad, _SIZE - pad), radius=36, fill=_OFFWHITE
    )

    # Footer bar geometry — computed up front so the meta/body block can be
    # clamped to stay clear of it (no clipped rows on dense job cards).
    bar_h = 96
    by = _SIZE - pad - bar_h
    content_bottom = by - 28

    left = pad + 64
    right = _SIZE - pad - 64
    width = right - left
    y = pad + 64

    # Header: wordmark + copper dot, and the domain on the right.
    wordmark_font = _font(True, 44)
    draw.text((left, y), "ZedApply", font=wordmark_font, fill=_GREEN)
    mark_w = draw.textlength("ZedApply", font=wordmark_font)
    draw.ellipse(
        (left + mark_w + 14, y + 12, left + mark_w + 34, y + 32), fill=_COPPER
    )
    domain_font = _font(False, 28)
    dom_w = draw.textlength("zedapply.com", font=domain_font)
    draw.text((right - dom_w, y + 10), "zedapply.com", font=domain_font, fill=_MUTED)
    y += 88

    # Category / kind pill.
    label = (fields.get("category") or fields.get("kind") or "OPPORTUNITY").upper()
    label = label[:28]
    pill_font = _font(True, 26)
    tw = draw.textlength(label, font=pill_font)
    draw.rounded_rectangle(
        (left, y, left + tw + 44, y + 48), radius=24, fill=_COPPER
    )
    draw.text((left + 22, y + 10), label, font=pill_font, fill=_OFFWHITE)
    y += 84

    # Title — scale down font until it fits in <=3 lines.
    title = (fields.get("title") or "Opportunity").strip()
    for size in (76, 68, 60, 52):
        title_font = _font(True, size)
        lines = _wrap(draw, title, title_font, width, 3)
        if len(lines) <= 3:
            break
    line_h = int(size * 1.12)
    for line in lines:
        draw.text((left, y), line, font=title_font, fill=_GREEN_DARK)
        y += line_h
    y += 16

    # Company.
    company = (fields.get("company") or "").strip()
    if company:
        company_font = _font(True, 40)
        for line in _wrap(draw, company, company_font, width, 1):
            draw.text((left, y), line, font=company_font, fill=_COPPER_DARK)
        y += 60

    # Divider.
    y += 10
    draw.line((left, y, right, y), fill=(226, 224, 216), width=3)
    y += 34

    # Meta rows (salary/location/deadline) or a body paragraph fallback — both
    # clamped to the space above the footer so dense cards never clip.
    meta = [(k, lbl) for k, lbl in _META_FIELDS if str(fields.get(k) or "").strip()]
    if meta:
        label_font = _font(True, 24)
        value_font = _font(False, 36)
        row_h = min(88, max(58, (content_bottom - y) // len(meta)))
        for key, lbl in meta:
            draw.text((left, y), lbl, font=label_font, fill=_MUTED)
            value = str(fields[key]).strip()
            vlines = _wrap(draw, value, value_font, width, 1)
            draw.text((left, y + 30), vlines[0] if vlines else value,
                      font=value_font, fill=_INK)
            y += row_h
    else:
        body = (fields.get("body") or "").strip()
        if body:
            body_font = _font(False, 38)
            body_line_h = 52
            max_lines = max(1, min(6, (content_bottom - y) // body_line_h))
            for line in _wrap(draw, body, body_font, width, max_lines):
                draw.text((left, y), line, font=body_font, fill=_INK)
                y += body_line_h

    # Footer call-to-action bar.
    draw.rounded_rectangle(
        (pad, by, _SIZE - pad, _SIZE - pad), radius=36, fill=_GREEN
    )
    cta_font = _font(True, 36)
    cta = "Apply free on zedapply.com"
    cw = draw.textlength(cta, font=cta_font)
    draw.text(((_SIZE - cw) / 2, by + 28), cta, font=cta_font, fill=_OFFWHITE)

    from io import BytesIO

    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _upload(png: bytes, supabase: Client, slug: str) -> tuple[str, str]:
    file_hash = hashlib.sha256(png).hexdigest()[:16]
    path = f"{slug}/{file_hash}.png"
    try:
        supabase.storage.from_(_BUCKET).upload(
            path, png, {"content-type": "image/png"}
        )
    except Exception as exc:  # noqa: BLE001 — dedup by content hash is expected
        if "Duplicate" not in str(exc) and "already exists" not in str(exc):
            raise
    return path, supabase.storage.from_(_BUCKET).get_public_url(path)


async def render_job_card_local(
    fields: dict[str, str], supabase: Client, slug: str = "card"
) -> dict[str, Any]:
    """Render + upload a branded card; return {status, design_id, design_url}.

    Mirrors ``canva_api.render_job_card``'s return shape so callers can swap
    providers without branching on the result. Raises ValueError on failure.
    """
    try:
        png = await run_in_threadpool(_render_png, fields)
        path, url = await run_in_threadpool(_upload, png, supabase, slug)
    except Exception as exc:  # noqa: BLE001
        logger.warning("local job-card render failed: %s", exc, exc_info=True)
        raise ValueError(f"Local card render failed: {exc}") from exc
    return {
        "status": "success",
        "design_id": path,
        "design_url": url,
        "provider": "local",
    }
