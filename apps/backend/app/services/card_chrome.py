"""Shared chrome for the Pillow card renderers: header band, glassy
gradient border, and the company-logo slot (themes v2).

Kept separate from job_card_renderer so both it and social_cards can use
the same drawing primitives without circular imports. Font loading stays
in job_card_renderer; callers pass their ``_font`` helper in.
"""
from __future__ import annotations

import logging
from io import BytesIO
from typing import Any, Callable

import httpx
from PIL import Image, ImageDraw, ImageFont

from app.services.card_themes import RGB, CardTheme

logger = logging.getLogger(__name__)

FontLoader = Callable[[bool, int], ImageFont.FreeTypeFont]

_LOGO_TIMEOUT = 5.0
_FRAME_INSET = 24
_FRAME_WIDTH = 5
_FRAME_RADIUS = 36


def _lighten(color: RGB, t: float = 0.55) -> RGB:
    return tuple(int(round(c + (255 - c) * t)) for c in color)  # type: ignore[return-value]


def _shade(color: RGB, t: float = 0.16) -> RGB:
    """Darken toward black by fraction ``t`` (adds depth to gradients)."""
    return tuple(int(round(c * (1 - t))) for c in color)  # type: ignore[return-value]


def linear_gradient(
    size: tuple[int, int], top: RGB, bottom: RGB, *, horizontal: bool = False
) -> Image.Image:
    """A 2-stop linear gradient RGB image (vertical by default).

    Rendered as a 1px strip then stretched — fast, and smooth once resized.
    """
    w, h = size
    n = max(1, (w if horizontal else h))
    strip = Image.new("RGB", (n, 1) if horizontal else (1, n))
    px = strip.load()
    for i in range(n):
        t = i / max(1, n - 1)
        color = tuple(int(round(top[j] + (bottom[j] - top[j]) * t)) for j in range(3))
        px[(i, 0) if horizontal else (0, i)] = color
    return strip.resize((w, h))


def paint_background(img: Image.Image, theme: CardTheme) -> None:
    """Fill the canvas with a subtle vertical gradient for depth.

    Light themes ease from the off-white background into a whisper of the
    band colour at the base; dark themes lift slightly toward the band so the
    card never reads as a flat rectangle.
    """
    w, h = img.size
    if theme.dark:
        top = theme.background
        bottom = _blend(theme.background, theme.band, 0.35)
    else:
        top = _lighten(theme.background, 0.15)
        bottom = _blend(theme.background, theme.band, 0.07)
    img.paste(linear_gradient((w, h), top, bottom), (0, 0))


def _blend(a: RGB, b: RGB, t: float) -> RGB:
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))  # type: ignore[return-value]


def apply_glass_frame(img: Image.Image, theme: CardTheme, *, band_h: int = 178) -> Image.Image:
    """Layer the glassy chrome onto a rendered background.

    Two elements: a slightly lighter translucent rounded panel behind the
    content area (the "glass" sheet), and a rounded-rect border stroked
    with a vertical gradient from the accent colour down to a lighter,
    near-transparent accent. Returns a new RGB image; draw content on it.
    """
    w, h = img.size
    base = img.convert("RGBA")

    # Glass sheet behind the content column (below the header band).
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    sheet_alpha = 14 if theme.dark else 26
    pad = _FRAME_INSET + _FRAME_WIDTH + 8
    odraw.rounded_rectangle(
        (pad, band_h + 18, w - pad, h - pad),
        radius=_FRAME_RADIUS - 8,
        fill=(255, 255, 255, sheet_alpha),
    )
    base = Image.alpha_composite(base, overlay)

    # Vertical gradient (accent -> lighter accent, fading out) clipped to a
    # rounded-rectangle outline mask.
    top = (*theme.accent, 210)
    bottom = (*_lighten(theme.accent), 40)
    grad = Image.new("RGBA", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        grad.putpixel(
            (0, y),
            tuple(int(round(top[i] + (bottom[i] - top[i]) * t)) for i in range(4)),
        )
    grad = grad.resize((w, h))
    mask = Image.new("L", base.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (_FRAME_INSET, _FRAME_INSET, w - _FRAME_INSET, h - _FRAME_INSET),
        radius=_FRAME_RADIUS,
        outline=255,
        width=_FRAME_WIDTH,
    )
    border = Image.new("RGBA", base.size, (0, 0, 0, 0))
    border.paste(grad, (0, 0), mask)
    base = Image.alpha_composite(base, border)
    return base.convert("RGB")


def draw_header_band(
    img: Image.Image,
    draw: ImageDraw.ImageDraw,
    theme: CardTheme,
    font: FontLoader,
    *,
    logo: Image.Image | None = None,
    subline: str = "zedapply.com",
    subline_bold: bool = False,
    band_h: int = 178,
) -> None:
    """Header band: theme fill + decorative discs + logo slot top-left.

    With a company logo: white chip with the logo, brand name + subline
    stacked to its right. Without: ZedApply wordmark (accent "Z" disc +
    name) top-left with the subline beneath — never centered.
    """
    size = img.size[0]
    left = 72
    # Compact bands (landscape cards) keep everything on one line; the
    # decorative discs hang off the band's bottom-right in both modes.
    compact = band_h < 150
    # Gradient band (a touch lighter at the top, deeper at the base) reads far
    # more premium than a flat fill.
    band_grad = linear_gradient(
        (size, band_h), _blend(theme.band, (255, 255, 255), 0.10), _shade(theme.band, 0.14)
    )
    img.paste(band_grad, (0, 0))
    # Soft translucent disc (glow) + a crisp accent disc for a modern accent.
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(
        (size - 150, band_h - 298, size + 130, band_h - 38),
        fill=(*theme.band_soft, 150),
    )
    img.paste(Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB"), (0, 0))
    draw.ellipse((size - 92, band_h - 116, size - 12, band_h - 36),
                 fill=theme.accent)

    if logo is not None:
        chip = min(88, band_h - 40)
        top = 34 if not compact else (band_h - chip) // 2
        draw.rounded_rectangle(
            (left, top, left + chip, top + chip), radius=18, fill=(255, 255, 255)
        )
        fitted = logo.copy()
        fitted.thumbnail((chip - 16, chip - 16))
        img.paste(
            fitted,
            (left + (chip - fitted.width) // 2, top + (chip - fitted.height) // 2),
            fitted,
        )
        tx = left + chip + 22
        draw.text((tx, top + 8), "ZedApply", font=font(True, 32),
                  fill=theme.on_accent)
        draw.text((tx, top + 52), subline, font=font(subline_bold, 25),
                  fill=theme.on_band)
        return

    disc = 52
    dy = 52 if not compact else (band_h - disc) // 2
    draw.ellipse((left, dy, left + disc, dy + disc), fill=theme.accent)
    z_font = font(True, 30)
    zw = draw.textlength("Z", font=z_font)
    draw.text((left + (disc - zw) / 2, dy + 8), "Z", font=z_font, fill=theme.on_accent)
    name_font = font(True, 44)
    draw.text((left + disc + 16, dy + 1), "ZedApply", font=name_font,
              fill=theme.on_accent)
    if compact:
        # No room under the wordmark — subline sits inline to its right.
        nw = draw.textlength("ZedApply", font=name_font)
        draw.text((left + disc + 16 + nw + 28, dy + 16), subline,
                  font=font(subline_bold, 24), fill=theme.on_band)
    else:
        draw.text((left, band_h - 60), subline, font=font(subline_bold, 26),
                  fill=theme.on_band)


def load_logo_image(data: bytes) -> Image.Image | None:
    """Decode logo bytes to RGBA; None when Pillow can't parse them."""
    try:
        logo = Image.open(BytesIO(data))
        logo.load()
        return logo.convert("RGBA")
    except Exception:  # noqa: BLE001 — any undecodable payload means "no logo"
        return None


async def fetch_company_logo(supabase: Any, company: str | None) -> Image.Image | None:
    """Best-effort company logo via ilike name match on the companies table.

    Resolves ``companies.logo_storage_path`` (a Supabase storage object path or
    absolute URL) to a public URL — with a website-favicon fallback — through
    the shared ``resolve_company_logo_url`` helper, then downloads and decodes
    it. Never raises: any lookup/download/decode failure returns None so the
    renderer falls back to the ZedApply wordmark.
    """
    name = (company or "").strip()
    if not name:
        return None
    try:
        from app.services.company_logo import resolve_company_logo_url

        res = (
            supabase.table("companies")
            .select("logo_storage_path, website")
            .ilike("name", name)
            .limit(1)
            .execute()
        )
        rows = getattr(res, "data", None)
        if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
            return None
        logo_url = resolve_company_logo_url(
            logo_storage_path=rows[0].get("logo_storage_path"),
            website=rows[0].get("website"),
            supabase=supabase,
        )
        if not logo_url or not logo_url.lower().startswith(("http://", "https://")):
            return None
        async with httpx.AsyncClient(timeout=_LOGO_TIMEOUT, follow_redirects=True) as client:
            resp = await client.get(logo_url)
        if resp.status_code != 200:
            return None
        return load_logo_image(resp.content)
    except Exception as exc:  # noqa: BLE001 — logo is decorative, never fatal
        logger.info("company logo fetch skipped for %r: %s", name, exc)
        return None
