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
_GREEN_SOFT = (20, 110, 71)  # lighter band accent
_COPPER = (217, 119, 6)     # accent #D97706
_COPPER_DARK = (180, 83, 9)  # accent.600 #B45309
_COPPER_TINT = (247, 231, 205)  # soft copper wash for chips
_OFFWHITE = (250, 250, 247)  # #FAFAF7
_INK = (23, 37, 30)          # near-black green ink
_MUTED = (120, 132, 124)     # muted label grey-green
_RULE = (231, 229, 221)      # hairline divider
_ON_GREEN = (206, 224, 214)  # muted text on the green band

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


def _initials(company: str) -> str:
    parts = [p for p in company.split() if p[:1].isalnum()]
    if not parts:
        return "Z"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][:1] + parts[1][:1]).upper()


def _render_png(fields: dict[str, str]) -> bytes:
    img = Image.new("RGB", (_SIZE, _SIZE), _OFFWHITE)
    draw = ImageDraw.Draw(img)

    left = 72
    right = _SIZE - 72
    width = right - left

    # ── Header band (brand + decorative discs) ───────────────────────────────
    band_h = 178
    draw.rectangle((0, 0, _SIZE, band_h), fill=_GREEN)
    draw.ellipse((_SIZE - 150, -120, _SIZE + 130, 140), fill=_GREEN_SOFT)
    draw.ellipse((_SIZE - 92, 62, _SIZE - 12, 142), fill=_COPPER)
    wordmark_font = _font(True, 46)
    draw.text((left, 54), "ZedApply", font=wordmark_font, fill=_OFFWHITE)
    mark_w = draw.textlength("ZedApply", font=wordmark_font)
    draw.ellipse((left + mark_w + 14, 68, left + mark_w + 36, 90), fill=_COPPER)
    draw.text((left, 114), "zedapply.com", font=_font(False, 27), fill=_ON_GREEN)

    # Footer CTA button geometry — reserved up front so the body clamps above it.
    btn_h = 106
    btn_top = _SIZE - 54 - btn_h
    content_bottom = btn_top - 30

    y = band_h + 48

    company = (fields.get("company") or "").strip()
    meta = [(k, lbl) for k, lbl in _META_FIELDS if str(fields.get(k) or "").strip()]

    # ── Category / kind pill ─────────────────────────────────────────────────
    label = (fields.get("category") or fields.get("kind") or "OPPORTUNITY").upper()[:26]
    pill_font = _font(True, 26)
    tw = draw.textlength(label, font=pill_font)
    draw.rounded_rectangle((left, y, left + tw + 46, y + 50), radius=25, fill=_COPPER)
    draw.text((left + 23, y + 11), label, font=pill_font, fill=_OFFWHITE)
    y += 80

    # ── Title (auto-sized) + copper accent underline ─────────────────────────
    # Structured job cards (company + meta) cap the title at 2 lines so the
    # avatar + three meta rows always clear the footer; posters allow 3.
    max_title_lines = 2 if (company and meta) else 3
    title = (fields.get("title") or "Opportunity").strip()
    for size in (78, 70, 62, 54):
        title_font = _font(True, size)
        lines = _wrap(draw, title, title_font, width, max_title_lines)
        if len(lines) <= max_title_lines:
            break
    line_h = int(size * 1.1)
    for line in lines:
        draw.text((left, y), line, font=title_font, fill=_GREEN_DARK)
        y += line_h
    y += 14
    draw.rounded_rectangle((left, y, left + 96, y + 8), radius=4, fill=_COPPER)
    y += 38

    # ── Company row (initials avatar) ────────────────────────────────────────
    if company:
        av = 62
        draw.ellipse((left, y, left + av, y + av), fill=_GREEN)
        ini = _initials(company)
        ini_font = _font(True, 27)
        iw_ = draw.textlength(ini, font=ini_font)
        draw.text((left + (av - iw_) / 2, y + 15), ini, font=ini_font, fill=_OFFWHITE)
        name_font = _font(True, 38)
        for line in _wrap(draw, company, name_font, width - av - 24, 1):
            draw.text((left + av + 24, y + 11), line, font=name_font, fill=_INK)
        y += av + 22

    # ── Meta rows (icon-chipped) or body paragraph fallback ──────────────────
    draw.line((left, y, right, y), fill=_RULE, width=3)
    y += 32
    if meta:
        label_font = _font(True, 23)
        value_font = _font(False, 37)
        row_h = min(94, max(76, (content_bottom - y) // len(meta)))
        for key, lbl in meta:
            chip = 44
            cy = y + 4
            draw.rounded_rectangle(
                (left, cy, left + chip, cy + chip), radius=12, fill=_COPPER_TINT
            )
            draw.rounded_rectangle(
                (left + 15, cy + 15, left + 29, cy + 29), radius=4, fill=_COPPER_DARK
            )
            tx = left + chip + 22
            draw.text((tx, y), lbl, font=label_font, fill=_MUTED)
            value = str(fields[key]).strip()
            vlines = _wrap(draw, value, value_font, width - chip - 22, 1)
            draw.text((tx, y + 28), vlines[0] if vlines else value,
                      font=value_font, fill=_INK)
            y += row_h
    else:
        body = (fields.get("body") or "").strip()
        if body:
            body_font = _font(False, 39)
            body_line_h = 54
            max_lines = max(1, min(6, (content_bottom - y) // body_line_h))
            for line in _wrap(draw, body, body_font, width, max_lines):
                draw.text((left, y), line, font=body_font, fill=_INK)
                y += body_line_h

    # ── Footer CTA button ────────────────────────────────────────────────────
    draw.rounded_rectangle(
        (left, btn_top, right, btn_top + btn_h), radius=26, fill=_GREEN
    )
    cta_font = _font(True, 37)
    cta = "Apply free  →  zedapply.com"
    cw = draw.textlength(cta, font=cta_font)
    draw.text(
        ((_SIZE - cw) / 2, btn_top + (btn_h - 46) / 2), cta, font=cta_font,
        fill=_OFFWHITE,
    )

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
