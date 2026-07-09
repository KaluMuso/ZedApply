"""Per-opportunity-type labels + emblems for the branded cards.

The card is "segregated by the type of opportunity" — a job, a tender, a
grant, or a closing-soon countdown each get their own pill label and a small
clean emblem drawn to the left of that label. The sector palette (card_themes)
still tints the whole card; this adds the orthogonal *type* signal.
"""
from __future__ import annotations

from PIL import ImageDraw

RGB = tuple[int, int, int]

_LABELS: dict[str, str] = {
    "job": "NEW JOB",
    "tender": "TENDER",
    "grant": "GRANT",
    "countdown": "CLOSING SOON",
    "content": "INSIGHT",
}

# Category strings that are just the default marker — safe to replace with the
# richer per-kind label. Anything else (e.g. "1 DAY LEFT") is kept verbatim.
_GENERIC_CATEGORIES = {"", "new job", "opportunity", "job"}


def kind_of(fields: dict) -> str:
    """Resolve the opportunity type from an explicit ``kind`` or the category."""
    k = str(fields.get("kind") or "").strip().lower()
    if k in _LABELS:
        return k
    cat = str(fields.get("category") or "").lower()
    if "tender" in cat or "procure" in cat or "bid" in cat:
        return "tender"
    if "grant" in cat or "funding" in cat or "scholar" in cat:
        return "grant"
    if any(w in cat for w in ("clos", "deadline", "left", "days", "hours")):
        return "countdown"
    if "insight" in cat or "tip" in cat:
        return "content"
    return "job"


def kind_label(fields: dict) -> str:
    """Pill text: the per-kind label, unless a specific category was supplied."""
    category = str(fields.get("category") or "").strip()
    if category.lower() in _GENERIC_CATEGORIES:
        return _LABELS[kind_of(fields)]
    return category.upper()[:26]


def draw_kind_emblem(
    draw: ImageDraw.ImageDraw, cx: int, cy: int, s: int, kind: str, color: RGB
) -> None:
    """Draw a small ``s``-px emblem centred on (cx, cy) in ``color``.

    Simple, legible line/fill shapes: briefcase (job), document (tender),
    coin (grant), clock (countdown), spark (content).
    """
    half = s // 2
    lw = max(2, s // 10)
    if kind == "tender":
        draw.rounded_rectangle((cx - half + 2, cy - half, cx + half - 2, cy + half),
                               radius=3, outline=color, width=lw)
        for i, dy in enumerate((-half // 2, 0, half // 2)):
            draw.line((cx - half + 6, cy + dy, cx + half - 6 - (i == 2) * 6, cy + dy),
                      fill=color, width=lw)
    elif kind == "grant":
        draw.ellipse((cx - half, cy - half, cx + half, cy + half), outline=color, width=lw)
        r2 = half - lw - 3
        draw.ellipse((cx - r2, cy - r2, cx + r2, cy + r2), outline=color, width=max(1, lw - 1))
    elif kind == "countdown":
        draw.ellipse((cx - half, cy - half, cx + half, cy + half), outline=color, width=lw)
        draw.line((cx, cy, cx, cy - half + 5), fill=color, width=lw)          # minute hand
        draw.line((cx, cy, cx + half - 7, cy), fill=color, width=lw)          # hour hand
    elif kind == "content":
        # A four-point spark.
        draw.line((cx, cy - half, cx, cy + half), fill=color, width=lw)
        draw.line((cx - half, cy, cx + half, cy), fill=color, width=lw)
    else:  # job — briefcase
        body_top = cy - half + s // 5
        draw.rounded_rectangle((cx - half, body_top, cx + half, cy + half),
                               radius=3, outline=color, width=lw)
        # handle
        draw.rounded_rectangle((cx - s // 5, cy - half, cx + s // 5, body_top),
                               radius=2, outline=color, width=lw)
        draw.line((cx - half, cy, cx + half, cy), fill=color, width=max(1, lw - 1))
