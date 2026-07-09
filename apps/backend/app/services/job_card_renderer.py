"""Offline branded job-card renderer — a free alternative to Canva autofill.

Canva's autofill + brand-template APIs are Enterprise-only, so they cannot back
an affordable plan. This renders the same branded social card locally with
Pillow (already a dependency) using the bundled DejaVu fonts, uploads the PNG to
the public ``social-cards`` Supabase bucket, and returns the public URL — the
same shape ``canva_api.render_job_card`` returns, so callers are interchangeable.

Fields are all optional; the layout adapts:
  * structured job (company/salary/location/deadline present) -> labelled meta rows
  * generic content post (title + body only) -> title + wrapped body paragraph
  * ``qr_url`` present -> small QR tile bottom-right linking to the job page

Sizes: "square" 1080x1080 (default), "portrait" 1080x1350 (WhatsApp/IG
portrait), "landscape" 1200x630 (FB link / OG). Same layout, adjusted
wrapping/spacing — landscape compacts the meta rows into a single line.

Themes v2: the palette comes from app/services/card_themes.py (sector-keyed,
light/dark variants), the glassy border + header/logo slot from card_chrome.py.
Text/upload primitives live in card_primitives.py.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi.concurrency import run_in_threadpool
from PIL import Image, ImageDraw
from supabase import Client

from app.services.card_chrome import (
    apply_glass_frame,
    draw_header_band,
    fetch_company_logo,
    linear_gradient,
    paint_background,
)
from app.services.card_kinds import draw_kind_emblem, kind_label, kind_of
from app.services.card_primitives import _font, _initials, _upload, _wrap
from app.services.card_qr import build_qr_tile
from app.services.card_themes import RGB, CardTheme, resolve_card_theme

logger = logging.getLogger(__name__)

# Square edge — social_cards' square-only templates key their layout off this.
_SIZE = 1080

# Per-platform canvas dimensions (width, height).
CARD_SIZES: dict[str, tuple[int, int]] = {
    "square": (1080, 1080),      # WA channel image, IG feed
    "portrait": (1080, 1350),    # WA/IG portrait
    "landscape": (1200, 630),    # FB link post / OG image
}

# Which field labels to show, in order, when present.
_META_FIELDS: list[tuple[str, str]] = [
    ("salary", "SALARY"),
    ("location", "LOCATION"),
    ("deadline", "CLOSES"),
]

# amber-600 — the "ZAQA required" ribbon colour (matches the website badge).
_ZAQA_RIBBON = (202, 138, 4)

# Per-opportunity-type call to action on the footer button.
_CTA_BY_KIND: dict[str, str] = {
    "job": "Apply free  →  zedapply.com",
    "content": "Read more  →  zedapply.com",
    "tender": "View tender  →  zedapply.com",
    "grant": "View grant  →  zedapply.com",
    "countdown": "Apply now  →  zedapply.com",
}


def _truthy(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    return str(v or "").strip().lower() in ("1", "true", "yes", "y")


def _fill_gradient_rounded(
    img: Image.Image, box: tuple[int, int, int, int], top: RGB, bottom: RGB, radius: int
) -> None:
    """Paste a vertical-gradient-filled rounded rectangle into ``img``."""
    x0, y0, x1, y1 = box
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    grad = linear_gradient((w, h), top, bottom)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    img.paste(grad, (x0, y0), mask)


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


def _paste_qr(
    img: Image.Image,
    fields: dict[str, str],
    theme: CardTheme,
    *,
    right: int,
    height: int,
    bottom: int,
    landscape: bool,
) -> int | None:
    """Paste the QR tile bottom-right; return its left x, or None if skipped."""
    qr_url = str(fields.get("qr_url") or "").strip()
    if not qr_url:
        return None
    tile = build_qr_tile(qr_url, theme, edge=120 if landscape else 140)
    if tile is None:
        return None
    qr_left = right - tile.width
    # Bottom-aligned just inside the frame; pokes slightly above the CTA
    # button but stays below content_bottom by construction.
    img.paste(tile, (qr_left, height - bottom + 8 - tile.height))
    return qr_left


def _render_png(
    fields: dict[str, str],
    theme: CardTheme | None = None,
    logo: Image.Image | None = None,
    size: str = "square",
) -> bytes:
    theme = theme or resolve_card_theme(fields)
    w, h = CARD_SIZES.get(size, CARD_SIZES["square"])
    landscape = h < w
    img = Image.new("RGB", (w, h), theme.background)
    paint_background(img, theme)  # subtle depth gradient behind everything
    draw = ImageDraw.Draw(img)

    left = 72
    right = w - 72
    width = right - left

    # ── Header band (logo slot / wordmark + decorative discs) ────────────────
    band_h = 120 if landscape else 178
    draw_header_band(img, draw, theme, _font, logo=logo, band_h=band_h)

    # ── Glassy chrome: translucent sheet + gradient rounded border ───────────
    img = apply_glass_frame(img, theme, band_h=band_h)
    draw = ImageDraw.Draw(img)

    # Footer CTA button geometry — reserved up front so the body clamps above it.
    bottom = 42 if landscape else 54
    btn_h = 92 if landscape else 106
    btn_top = h - bottom - btn_h
    content_bottom = btn_top - (24 if landscape else 30)

    y = band_h + (28 if landscape else 48)

    company = (fields.get("company") or "").strip()
    meta = [(k, lbl) for k, lbl in _META_FIELDS if str(fields.get(k) or "").strip()]

    # ── Opportunity-type pill (emblem + label, gradient fill) ────────────────
    kind = kind_of(fields)
    label = kind_label(fields)
    pill_font = _font(True, 22 if landscape else 26)
    pill_h = 44 if landscape else 50
    es = pill_h - (22 if landscape else 20)
    tw = draw.textlength(label, font=pill_font)
    text_x = left + 22 + es + 12
    pill_w = int(text_x - left + tw + 24)
    _fill_gradient_rounded(img, (left, y, left + pill_w, y + pill_h),
                           theme.accent, theme.accent_dark, pill_h // 2)
    draw_kind_emblem(draw, left + 22 + es // 2, y + pill_h // 2, es, kind, theme.on_accent)
    draw.text((text_x, y + (9 if landscape else 11)), label, font=pill_font,
              fill=theme.on_accent)
    # ── "ZAQA required" ribbon (right-aligned on the pill row) ────────────────
    if _truthy(fields.get("requires_zaqa")):
        z_label = "ZAQA REQUIRED"
        z_font = _font(True, 20 if landscape else 22)
        z_tw = draw.textlength(z_label, font=z_font)
        z_left = right - (z_tw + 40)
        draw.rounded_rectangle((z_left, y, right, y + pill_h),
                               radius=pill_h // 2, fill=_ZAQA_RIBBON)
        draw.text((z_left + 20, y + (9 if landscape else 12)), z_label,
                  font=z_font, fill=(255, 255, 255))
    y += 64 if landscape else 80

    # ── Title (auto-sized) + accent underline ────────────────────────────────
    # Structured job cards (company + meta) cap the title at 2 lines so the
    # avatar + three meta rows always clear the footer; posters allow 3.
    if landscape:
        max_title_lines = 2
        ladder = (54, 48, 42, 38)
    else:
        max_title_lines = 2 if (company and meta) else 3
        ladder = (78, 70, 62, 54)
    title = (fields.get("title") or "Opportunity").strip()
    for pt in ladder:
        title_font = _font(True, pt)
        lines = _wrap(draw, title, title_font, width, max_title_lines)
        if len(lines) <= max_title_lines:
            break
    line_h = int(pt * (1.08 if landscape else 1.1))
    for line in lines:
        draw.text((left, y), line, font=title_font, fill=theme.title)
        y += line_h
    y += 10 if landscape else 14
    draw.rounded_rectangle((left, y, left + 96, y + 8), radius=4, fill=theme.accent)
    y += 26 if landscape else 38

    # ── Company row (initials avatar) ────────────────────────────────────────
    if company:
        av = 52 if landscape else 62
        draw.ellipse((left, y, left + av, y + av), fill=theme.band)
        ini_font = _font(True, 23 if landscape else 27)
        iw_ = draw.textlength(_initials(company), font=ini_font)
        draw.text((left + (av - iw_) / 2, y + (12 if landscape else 15)),
                  _initials(company), font=ini_font, fill=theme.on_accent)
        name_font = _font(True, 32 if landscape else 38)
        for line in _wrap(draw, company, name_font, width - av - 24, 1):
            draw.text((left + av + 24, y + 9), line, font=name_font, fill=theme.text)
        y += av + (16 if landscape else 22)

    # ── Meta rows (stacked; single line on landscape) or body fallback ───────
    draw.line((left, y, right, y), fill=theme.rule, width=3)
    y += 20 if landscape else 32
    if meta and landscape:
        inline = "  ·  ".join(str(fields[k]).strip() for k, _ in meta)
        meta_font = _font(False, 30)
        for line in _wrap(draw, inline, meta_font, width, 1):
            draw.text((left, y), line, font=meta_font, fill=theme.text)
    elif meta:
        label_font = _font(True, 23)
        value_font = _font(False, 37)
        row_h = min(94, max(76, (content_bottom - y) // len(meta)))
        for key, lbl in meta:
            chip = 44
            cy = y + 4
            draw.rounded_rectangle(
                (left, cy, left + chip, cy + chip), radius=12, fill=theme.accent_tint
            )
            draw.rounded_rectangle(
                (left + 15, cy + 15, left + 29, cy + 29), radius=4,
                fill=theme.accent_dark
            )
            tx = left + chip + 22
            draw.text((tx, y), lbl, font=label_font, fill=theme.muted)
            value = str(fields[key]).strip()
            vlines = _wrap(draw, value, value_font, width - chip - 22, 1)
            draw.text((tx, y + 28), vlines[0] if vlines else value,
                      font=value_font, fill=theme.text)
            y += row_h
    else:
        body = (fields.get("body") or "").strip()
        if body:
            body_font = _font(False, 34 if landscape else 39)
            body_line_h = 48 if landscape else 54
            max_lines = max(1, min(6, (content_bottom - y) // body_line_h))
            for line in _wrap(draw, body, body_font, width, max_lines):
                draw.text((left, y), line, font=body_font, fill=theme.text)
                y += body_line_h

    # ── QR tile (optional) + footer CTA button ───────────────────────────────
    qr_left = _paste_qr(img, fields, theme, right=right, height=h,
                        bottom=bottom, landscape=landscape)
    btn_right = right if qr_left is None else qr_left - 20
    btn_deep = tuple(int(round(c * 0.78)) for c in theme.band)  # type: ignore[assignment]
    _fill_gradient_rounded(
        img, (left, btn_top, btn_right, btn_top + btn_h), theme.band, btn_deep, 26
    )
    cta_font = _font(True, 32 if landscape else 37)
    cta = _CTA_BY_KIND.get(kind, _CTA_BY_KIND["job"])
    cw = draw.textlength(cta, font=cta_font)
    draw.text(
        ((left + btn_right - cw) / 2, btn_top + (btn_h - (40 if landscape else 46)) / 2),
        cta, font=cta_font, fill=theme.on_accent,
    )

    from io import BytesIO

    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


async def render_job_card_local(
    fields: dict[str, str],
    supabase: Client,
    slug: str = "card",
    *,
    dark: bool | None = None,
    size: str = "square",
) -> dict[str, Any]:
    """Render + upload a branded card; return {status, design_id, design_url}.

    Mirrors ``canva_api.render_job_card``'s return shape so callers can swap
    providers without branching on the result. Raises ValueError on failure.
    ``dark=None`` follows the SOCIAL_CARD_DARK_MODE env setting; ``size`` is
    one of CARD_SIZES ("square" default, "portrait", "landscape").
    """
    try:
        theme = resolve_card_theme(fields, dark=dark)
        # Best-effort company logo — any failure falls back to the wordmark.
        logo = await fetch_company_logo(supabase, fields.get("company"))
        png = await run_in_threadpool(_render_png, fields, theme, logo, size)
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
