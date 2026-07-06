"""Low-level shared helpers for the Pillow card renderers.

Font loading, greedy word-wrap, company initials, and the social-cards
bucket upload. Split out of job_card_renderer so it, social_cards, and
future templates share one copy without circular imports (card_chrome
holds the drawing chrome; this holds text + storage plumbing).
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import ImageDraw, ImageFont
from supabase import Client

_BUCKET = "social-cards"
_FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"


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
