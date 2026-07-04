"""Extra social card templates built on the job_card_renderer primitives.

  * countdown card  — "closing in N days" urgency card for deadline posts
  * multi-job card  — a carousel-style list of several jobs (top/closing roundup)

Both render 1080x1080 PNGs with the bundled DejaVu fonts and upload to the
public ``social-cards`` bucket, returning the same {status, design_id,
design_url, provider} shape as job_card_renderer.render_job_card_local.
"""
from __future__ import annotations

import logging
from io import BytesIO
from typing import Any

from fastapi.concurrency import run_in_threadpool
from PIL import Image, ImageDraw
from supabase import Client

from app.services.job_card_renderer import (
    _COPPER,
    _COPPER_DARK,
    _COPPER_TINT,
    _GREEN,
    _GREEN_DARK,
    _GREEN_SOFT,
    _INK,
    _MUTED,
    _OFFWHITE,
    _ON_GREEN,
    _RULE,
    _SIZE,
    _font,
    _upload,
    _wrap,
)

logger = logging.getLogger(__name__)

_URGENT = (198, 40, 40)  # deadline red


def _header_band(draw: ImageDraw.ImageDraw, eyebrow: str) -> None:
    """Shared green header band with wordmark + decorative discs + eyebrow."""
    draw.rectangle((0, 0, _SIZE, 178), fill=_GREEN)
    draw.ellipse((_SIZE - 150, -120, _SIZE + 130, 140), fill=_GREEN_SOFT)
    draw.ellipse((_SIZE - 92, 62, _SIZE - 12, 142), fill=_COPPER)
    wm = _font(True, 46)
    draw.text((72, 54), "ZedApply", font=wm, fill=_OFFWHITE)
    mw = draw.textlength("ZedApply", font=wm)
    draw.ellipse((72 + mw + 14, 68, 72 + mw + 36, 90), fill=_COPPER)
    draw.text((72, 118), eyebrow, font=_font(True, 26), fill=_ON_GREEN)


def _cta_button(draw: ImageDraw.ImageDraw, label: str) -> None:
    btn_h = 106
    top = _SIZE - 54 - btn_h
    draw.rounded_rectangle((72, top, _SIZE - 72, top + btn_h), radius=26, fill=_GREEN)
    f = _font(True, 37)
    w = draw.textlength(label, font=f)
    draw.text(((_SIZE - w) / 2, top + (btn_h - 46) / 2), label, font=f, fill=_OFFWHITE)


def _save(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _render_countdown_png(fields: dict[str, str]) -> bytes:
    img = Image.new("RGB", (_SIZE, _SIZE), _OFFWHITE)
    draw = ImageDraw.Draw(img)
    _header_band(draw, "DEADLINE ALERT")

    left, right = 72, _SIZE - 72
    width = right - left
    days_raw = str(fields.get("days") or "").strip()
    today = days_raw in ("0", "today", "Today")

    # Big urgency number / TODAY.
    y = 232
    if today:
        big = _font(True, 150)
        draw.text((left, y), "TODAY", font=big, fill=_URGENT)
        y += 176
    else:
        num = days_raw or "3"
        big = _font(True, 210)
        draw.text((left, y - 20), num, font=big, fill=_URGENT)
        nw = draw.textlength(num, font=big)
        lbl = _font(True, 54)
        draw.text((left + nw + 28, y + 60), "DAY" + ("" if num == "1" else "S"),
                  font=lbl, fill=_GREEN_DARK)
        draw.text((left + nw + 28, y + 118), "LEFT", font=lbl, fill=_GREEN_DARK)
        y += 224
    draw.rounded_rectangle((left, y, left + 96, y + 8), radius=4, fill=_COPPER)
    y += 34

    # Title + company.
    title = (fields.get("title") or "Opportunity").strip()
    for size in (64, 56, 48):
        tf = _font(True, size)
        lines = _wrap(draw, title, tf, width, 2)
        if len(lines) <= 2:
            break
    for line in lines:
        draw.text((left, y), line, font=tf, fill=_GREEN_DARK)
        y += int(size * 1.12)
    y += 8
    company = (fields.get("company") or "").strip()
    if company:
        for line in _wrap(draw, company, _font(True, 36), width, 1):
            draw.text((left, y), line, font=_font(True, 36), fill=_COPPER_DARK)
        y += 56
    closing = (fields.get("closing_date") or "").strip()
    if closing:
        draw.text((left, y), f"Closes: {closing}", font=_font(False, 32), fill=_MUTED)

    _cta_button(draw, "Apply now  →  zedapply.com")
    return _save(img)


def _render_multi_png(title: str, jobs: list[dict[str, Any]]) -> bytes:
    img = Image.new("RGB", (_SIZE, _SIZE), _OFFWHITE)
    draw = ImageDraw.Draw(img)
    _header_band(draw, "ZEDAPPLY ROUNDUP")

    left, right = 72, _SIZE - 72
    width = right - left
    y = 220

    for line in _wrap(draw, title or "Featured jobs", _font(True, 60), width, 2):
        draw.text((left, y), line, font=_font(True, 60), fill=_GREEN_DARK)
        y += 68
    draw.rounded_rectangle((left, y + 4, left + 96, y + 12), radius=4, fill=_COPPER)
    y += 44

    rows = jobs[:5]
    row_h = min(120, max(88, (_SIZE - 200 - y) // max(1, len(rows))))
    num_font = _font(True, 30)
    title_font = _font(True, 36)
    sub_font = _font(False, 28)
    for i, job in enumerate(rows, 1):
        chip = 52
        draw.ellipse((left, y, left + chip, y + chip), fill=_COPPER_TINT)
        nw = draw.textlength(str(i), font=num_font)
        draw.text((left + (chip - nw) / 2, y + 8), str(i), font=num_font, fill=_COPPER_DARK)
        tx = left + chip + 22
        jt = str(job.get("title") or "Role")
        for line in _wrap(draw, jt, title_font, width - chip - 22, 1):
            draw.text((tx, y), line, font=title_font, fill=_INK)
        sub_bits = [str(job.get("company") or "").strip()]
        if job.get("closing_date"):
            sub_bits.append(f"closes {job['closing_date']}")
        sub = "  ·  ".join(b for b in sub_bits if b)
        if sub:
            for line in _wrap(draw, sub, sub_font, width - chip - 22, 1):
                draw.text((tx, y + 44), line, font=sub_font, fill=_MUTED)
        y += row_h
        if y < _SIZE - 200:
            draw.line((tx, y - 12, right, y - 12), fill=_RULE, width=2)

    _cta_button(draw, "See all  →  zedapply.com/jobs")
    return _save(img)


async def render_countdown_card(
    fields: dict[str, str], supabase: Client, slug: str = "countdown"
) -> dict[str, Any]:
    """Render + upload a deadline countdown card."""
    try:
        png = await run_in_threadpool(_render_countdown_png, fields)
        path, url = await run_in_threadpool(_upload, png, supabase, slug)
    except Exception as exc:  # noqa: BLE001
        logger.warning("countdown card render failed: %s", exc, exc_info=True)
        raise ValueError(f"Countdown render failed: {exc}") from exc
    return {"status": "success", "design_id": path, "design_url": url, "provider": "local"}


async def render_multi_job_card(
    title: str, jobs: list[dict[str, Any]], supabase: Client, slug: str = "roundup"
) -> dict[str, Any]:
    """Render + upload a multi-job roundup/carousel card."""
    try:
        png = await run_in_threadpool(_render_multi_png, title, jobs)
        path, url = await run_in_threadpool(_upload, png, supabase, slug)
    except Exception as exc:  # noqa: BLE001
        logger.warning("multi-job card render failed: %s", exc, exc_info=True)
        raise ValueError(f"Roundup render failed: {exc}") from exc
    return {"status": "success", "design_id": path, "design_url": url, "provider": "local"}
