"""QR tile for the Pillow card renderers.

Builds a small white rounded tile (the quiet zone) containing a QR code
that encodes the job URL, so a phone camera pointed at the card jumps
straight to the listing. The dark modules use the theme's band colour —
always a deep sector colour on white, so contrast stays scanner-safe.

``qrcode`` is an optional dependency: every failure path (missing lib,
encode error) returns ``None`` so the caller renders the card without
the QR rather than failing the whole publish.
"""
from __future__ import annotations

import logging

from PIL import Image, ImageDraw

from app.services.card_themes import CardTheme

logger = logging.getLogger(__name__)

# Total tile edge in px (quiet zone included) and the inner padding that
# forms the quiet zone around the QR modules.
QR_TILE = 140
_QR_PAD = 12


def build_qr_tile(url: str, theme: CardTheme, edge: int = QR_TILE) -> Image.Image | None:
    """White rounded tile with a theme-coloured QR for ``url``, or None.

    ``edge`` is the tile's total pixel size (landscape cards use a
    smaller tile). Never raises — a missing ``qrcode`` install or any
    render error is logged at debug level and the caller simply skips
    the QR.
    """
    if not (url or "").strip():
        return None
    try:
        import qrcode
        import qrcode.constants
    except ImportError:
        logger.debug("qrcode not installed; skipping card QR")
        return None
    try:
        qr = qrcode.QRCode(
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=0,
        )
        qr.add_data(url.strip())
        qr.make(fit=True)
        # band is the deepest theme colour in both light and dark variants,
        # keeping module/background contrast high on the white tile.
        modules = qr.make_image(
            fill_color=theme.band, back_color=(255, 255, 255)
        ).convert("RGB")

        tile = Image.new("RGB", (edge, edge), (255, 255, 255))
        draw = ImageDraw.Draw(tile)
        draw.rounded_rectangle(
            (0, 0, edge - 1, edge - 1),
            radius=18,
            fill=(255, 255, 255),
            outline=theme.rule,
            width=2,
        )
        inner = edge - 2 * _QR_PAD
        modules = modules.resize((inner, inner), Image.NEAREST)
        tile.paste(modules, (_QR_PAD, _QR_PAD))
        return tile
    except Exception as exc:  # noqa: BLE001 — QR is decorative, never fatal
        logger.debug("card QR render skipped: %s", exc)
        return None
