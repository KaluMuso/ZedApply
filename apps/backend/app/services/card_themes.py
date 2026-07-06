"""Palette themes for the Pillow social-card renderers (themes v2).

Each theme family is a small set of base colours (header band + accent)
from which a light and a dark :class:`CardTheme` variant are derived.
The family is chosen from the job's category/sector/title keywords:

  * engineering / construction / mining -> orange accents
  * ICT / tech                          -> blue
  * health / medical                    -> teal
  * finance / accounting                -> deep green / gold
  * education                           -> purple
  * everything else                     -> ZedApply brand green

Dark mode is opt-in per call (``dark=True``) or globally via the
``SOCIAL_CARD_DARK_MODE`` env setting (see app/core/config.py).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from app.core.config import get_settings

RGB = tuple[int, int, int]

_OFFWHITE: RGB = (250, 250, 247)
_INK: RGB = (23, 37, 30)
_MUTED: RGB = (120, 132, 124)
_RULE: RGB = (231, 229, 221)
_DARK_BG: RGB = (16, 19, 17)


@dataclass(frozen=True)
class CardTheme:
    """Resolved palette used by the card renderers."""

    key: str
    dark: bool
    background: RGB
    band: RGB          # header band fill
    band_soft: RGB     # decorative disc on the band
    accent: RGB        # pills, underline, brand dot
    accent_dark: RGB   # icon glyphs inside chips
    accent_tint: RGB   # soft chip wash
    title: RGB         # headline text
    text: RGB          # body/value text
    muted: RGB         # labels / secondary text
    rule: RGB          # hairline dividers
    on_band: RGB       # secondary text on the header band
    on_accent: RGB     # text on accent/band fills


@dataclass(frozen=True)
class _Family:
    band: RGB
    band_soft: RGB
    band_deep: RGB
    accent: RGB
    accent_dark: RGB
    accent_tint: RGB


_FAMILIES: dict[str, _Family] = {
    # ZedApply brand green + copper (mirrors tailwind.config.ts).
    "default": _Family((14, 92, 58), (20, 110, 71), (7, 55, 36),
                       (217, 119, 6), (180, 83, 9), (247, 231, 205)),
    # Engineering / construction / mining — rust band, orange accents.
    "engineering": _Family((124, 45, 18), (146, 58, 26), (67, 20, 7),
                           (234, 88, 12), (194, 65, 12), (255, 237, 213)),
    # ICT / tech — indigo band, sky-blue accents.
    "ict": _Family((30, 58, 138), (37, 72, 168), (17, 33, 86),
                   (14, 165, 233), (2, 132, 199), (224, 242, 254)),
    # Health / medical — teal.
    "health": _Family((15, 118, 110), (17, 138, 128), (7, 63, 58),
                      (20, 184, 166), (13, 148, 136), (204, 251, 241)),
    # Finance / accounting — deep green + gold.
    "finance": _Family((6, 78, 59), (6, 95, 70), (2, 44, 34),
                       (202, 138, 4), (161, 98, 7), (254, 243, 199)),
    # Education — purple.
    "education": _Family((76, 29, 149), (91, 33, 182), (46, 16, 91),
                         (147, 51, 234), (126, 34, 206), (243, 232, 255)),
}

# Checked in order; the first family whose keyword appears in the combined
# category/sector/title text wins. Engineering outranks ICT so "mining
# technician" reads as mining, not tech.
_SECTOR_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("engineering", ("engineer", "construction", "mining", "miner", "civil",
                     "mechanical", "electrician", "artisan", "welder",
                     "builder", "quarry", "drilling")),
    ("health", ("health", "medical", "nurse", "nursing", "clinic", "pharma",
                "doctor", "dental", "midwife", "physio", "laboratory")),
    ("finance", ("finance", "financial", "account", "audit", "bank", "tax",
                 "treasury", "insurance", "actuar", "bookkeep")),
    ("education", ("education", "teacher", "teaching", "lecturer", "school",
                   "tutor", "academic", "curriculum")),
    ("ict", ("ict", "software", "developer", "information technology", " it ",
             "tech", "data", "network", "programmer", "cyber", "devops",
             "digital")),
)


def _blend(a: RGB, b: RGB, t: float) -> RGB:
    """Linear blend of two RGB colours; t=0 -> a, t=1 -> b."""
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))  # type: ignore[return-value]


def theme_key_for(*parts: str | None) -> str:
    """Pick a theme family key from category/sector/title text fragments."""
    text = " " + " ".join(p.lower() for p in parts if p) + " "
    for key, words in _SECTOR_KEYWORDS:
        if any(word in text for word in words):
            return key
    return "default"


def get_card_theme(key: str = "default", *, dark: bool = False) -> CardTheme:
    if key not in _FAMILIES:
        key = "default"
    fam = _FAMILIES[key]
    if not dark:
        return CardTheme(
            key=key, dark=False, background=_OFFWHITE,
            band=fam.band, band_soft=fam.band_soft,
            accent=fam.accent, accent_dark=fam.accent_dark,
            accent_tint=fam.accent_tint, title=fam.band_deep,
            text=_INK, muted=_MUTED, rule=_RULE,
            on_band=_blend(fam.band, (255, 255, 255), 0.8),
            on_accent=_OFFWHITE,
        )
    return CardTheme(
        key=key, dark=True, background=_DARK_BG,
        band=fam.band_deep, band_soft=_blend(fam.band_deep, fam.band, 0.5),
        accent=fam.accent, accent_dark=fam.accent,
        accent_tint=_blend(fam.accent, _DARK_BG, 0.82),
        title=(245, 246, 244), text=(222, 226, 222),
        muted=(148, 156, 150), rule=(52, 58, 54),
        on_band=_blend(fam.band_deep, (255, 255, 255), 0.65),
        on_accent=_OFFWHITE,
    )


def resolve_card_theme(
    fields: Mapping[str, Any] | None = None,
    *,
    dark: bool | None = None,
) -> CardTheme:
    """Theme for a card's field dict; ``dark=None`` follows the env setting."""
    fields = fields or {}
    if dark is None:
        dark = get_settings().social_card_dark_mode
    key = theme_key_for(
        str(fields.get("category") or ""),
        str(fields.get("sector") or ""),
        str(fields.get("title") or ""),
    )
    return get_card_theme(key, dark=bool(dark))
