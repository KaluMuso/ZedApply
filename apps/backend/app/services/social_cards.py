"""Extra social card templates built on the job_card_renderer primitives.

  * countdown card  — "closing in N days" urgency card for deadline posts
  * multi-job card  — a carousel-style list of several jobs (top/closing roundup)
  * salary card     — salary-range-as-hero variant for jobs with pay data

All render 1080x1080 PNGs with the bundled DejaVu fonts and upload to the
public ``social-cards`` bucket, returning the same {status, design_id,
design_url, provider} shape as job_card_renderer.render_job_card_local.

Themes v2: palettes come from card_themes (sector accents + dark variant),
header band + glassy border from card_chrome, text/upload helpers from
card_primitives.
"""
from __future__ import annotations

import logging
from io import BytesIO
from typing import Any

from fastapi.concurrency import run_in_threadpool
from PIL import Image, ImageDraw
from supabase import Client

from app.services.card_chrome import apply_glass_frame, draw_header_band, paint_background
from app.services.card_primitives import _font, _upload, _wrap
from app.services.card_themes import CardTheme, resolve_card_theme
from app.services.job_card_renderer import _SIZE, _fill_gradient_rounded

logger = logging.getLogger(__name__)

_BAND_H = 178


def _urgent(theme: CardTheme) -> tuple[int, int, int]:
    """Deadline red — brighter on the dark background for contrast."""
    return (239, 82, 82) if theme.dark else (198, 40, 40)


def _new_card(theme: CardTheme, eyebrow: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    """Background + themed header band + glass frame, ready for content."""
    img = Image.new("RGB", (_SIZE, _SIZE), theme.background)
    paint_background(img, theme)  # subtle depth gradient (matches job cards)
    draw = ImageDraw.Draw(img)
    draw_header_band(
        img, draw, theme, _font, subline=eyebrow, subline_bold=True, band_h=_BAND_H
    )
    img = apply_glass_frame(img, theme, band_h=_BAND_H)
    return img, ImageDraw.Draw(img)


def _cta_button(
    img: Image.Image, draw: ImageDraw.ImageDraw, label: str, theme: CardTheme
) -> None:
    btn_h = 106
    top = _SIZE - 54 - btn_h
    btn_deep = tuple(int(round(c * 0.78)) for c in theme.band)  # type: ignore[assignment]
    _fill_gradient_rounded(img, (72, top, _SIZE - 72, top + btn_h), theme.band, btn_deep, 26)
    f = _font(True, 37)
    w = draw.textlength(label, font=f)
    draw.text(((_SIZE - w) / 2, top + (btn_h - 46) / 2), label, font=f,
              fill=theme.on_accent)


def _save(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _render_countdown_png(fields: dict[str, str], theme: CardTheme | None = None) -> bytes:
    theme = theme or resolve_card_theme(fields)
    img, draw = _new_card(theme, "DEADLINE ALERT")

    left, right = 72, _SIZE - 72
    width = right - left
    days_raw = str(fields.get("days") or "").strip()
    today = days_raw in ("0", "today", "Today")
    urgent = _urgent(theme)

    # Big urgency number / TODAY.
    y = 232
    if today:
        big = _font(True, 150)
        draw.text((left, y), "TODAY", font=big, fill=urgent)
        y += 176
    else:
        num = days_raw or "3"
        big = _font(True, 210)
        draw.text((left, y - 20), num, font=big, fill=urgent)
        nw = draw.textlength(num, font=big)
        lbl = _font(True, 54)
        draw.text((left + nw + 28, y + 60), "DAY" + ("" if num == "1" else "S"),
                  font=lbl, fill=theme.title)
        draw.text((left + nw + 28, y + 118), "LEFT", font=lbl, fill=theme.title)
        y += 224
    draw.rounded_rectangle((left, y, left + 96, y + 8), radius=4, fill=theme.accent)
    y += 34

    # Title + company.
    title = (fields.get("title") or "Opportunity").strip()
    for size in (64, 56, 48):
        tf = _font(True, size)
        lines = _wrap(draw, title, tf, width, 2)
        if len(lines) <= 2:
            break
    for line in lines:
        draw.text((left, y), line, font=tf, fill=theme.title)
        y += int(size * 1.12)
    y += 8
    company = (fields.get("company") or "").strip()
    if company:
        for line in _wrap(draw, company, _font(True, 36), width, 1):
            draw.text((left, y), line, font=_font(True, 36), fill=theme.accent_dark)
        y += 56
    closing = (fields.get("closing_date") or "").strip()
    if closing:
        draw.text((left, y), f"Closes: {closing}", font=_font(False, 32),
                  fill=theme.muted)

    _cta_button(img, draw, "Apply now  →  zedapply.com", theme)
    return _save(img)


def _render_multi_png(
    title: str, jobs: list[dict[str, Any]], theme: CardTheme | None = None
) -> bytes:
    # Roundups span many sectors — default (brand) family unless overridden.
    theme = theme or resolve_card_theme({})
    img, draw = _new_card(theme, "ZEDAPPLY ROUNDUP")

    left, right = 72, _SIZE - 72
    width = right - left
    y = 220

    for line in _wrap(draw, title or "Featured jobs", _font(True, 60), width, 2):
        draw.text((left, y), line, font=_font(True, 60), fill=theme.title)
        y += 68
    draw.rounded_rectangle((left, y + 4, left + 96, y + 12), radius=4,
                           fill=theme.accent)
    y += 44

    rows = jobs[:5]
    row_h = min(120, max(88, (_SIZE - 200 - y) // max(1, len(rows))))
    num_font = _font(True, 30)
    title_font = _font(True, 36)
    sub_font = _font(False, 28)
    for i, job in enumerate(rows, 1):
        chip = 52
        draw.ellipse((left, y, left + chip, y + chip), fill=theme.accent_tint)
        nw = draw.textlength(str(i), font=num_font)
        draw.text((left + (chip - nw) / 2, y + 8), str(i), font=num_font,
                  fill=theme.accent_dark)
        tx = left + chip + 22
        jt = str(job.get("title") or "Role")
        for line in _wrap(draw, jt, title_font, width - chip - 22, 1):
            draw.text((tx, y), line, font=title_font, fill=theme.text)
        sub_bits = [str(job.get("company") or "").strip()]
        if job.get("closing_date"):
            sub_bits.append(f"closes {job['closing_date']}")
        sub = "  ·  ".join(b for b in sub_bits if b)
        if sub:
            for line in _wrap(draw, sub, sub_font, width - chip - 22, 1):
                draw.text((tx, y + 44), line, font=sub_font, fill=theme.muted)
        y += row_h
        if y < _SIZE - 200:
            draw.line((tx, y - 12, right, y - 12), fill=theme.rule, width=2)

    _cta_button(img, draw, "See all  →  zedapply.com/jobs", theme)
    return _save(img)


def _render_salary_png(fields: dict[str, str], theme: CardTheme | None = None) -> bytes:
    """Salary-highlight variant: the pay range is the hero element."""
    salary = (fields.get("salary") or "").strip()
    if not salary:
        raise ValueError("salary text required for the salary-highlight card")
    theme = theme or resolve_card_theme(fields)
    img, draw = _new_card(theme, "SALARY SPOTLIGHT")

    left, right = 72, _SIZE - 72
    width = right - left

    def _centered(text: str, font: Any, y: int, fill: tuple[int, int, int]) -> None:
        tw = draw.textlength(text, font=font)
        draw.text(((_SIZE - tw) / 2, y), text, font=font, fill=fill)

    # Muted eyebrow above the hero so the number reads as compensation.
    y = 268
    _centered("PAYING", _font(True, 30), y, theme.muted)
    y += 66

    # Hero salary — auto-sized down until the WHOLE string fits on at most
    # 2 centered lines (a trailing ellipsis means _wrap had to truncate,
    # so keep stepping down; "K25,000 /…" would misstate the pay).
    for pt in (104, 92, 80, 68, 56):
        hero_font = _font(True, pt)
        hero_lines = _wrap(draw, salary, hero_font, width, 2)
        if hero_lines and not hero_lines[-1].endswith("…"):
            break
    for line in hero_lines:
        _centered(line, hero_font, y, theme.accent)
        y += int(pt * 1.12)
    y += 20
    draw.rounded_rectangle(((_SIZE - 96) / 2, y, (_SIZE + 96) / 2, y + 8),
                           radius=4, fill=theme.accent)
    y += 48

    # Title + company, smaller and centered below the hero.
    title = (fields.get("title") or "Opportunity").strip()
    for pt in (52, 46, 40):
        title_font = _font(True, pt)
        title_lines = _wrap(draw, title, title_font, width, 2)
        if len(title_lines) <= 2:
            break
    for line in title_lines:
        _centered(line, title_font, y, theme.title)
        y += int(pt * 1.12)
    y += 10
    company = (fields.get("company") or "").strip()
    if company:
        for line in _wrap(draw, company, _font(True, 36), width, 1):
            _centered(line, _font(True, 36), y, theme.accent_dark)
        y += 54
    sub_bits = [b for b in (
        (fields.get("location") or "").strip(),
        f"Closes {fields['deadline'].strip()}" if (fields.get("deadline") or "").strip() else "",
    ) if b]
    if sub_bits:
        _centered("  ·  ".join(sub_bits), _font(False, 30), y, theme.muted)

    _cta_button(img, draw, "Apply now  →  zedapply.com", theme)
    return _save(img)


async def render_salary_card_local(
    fields: dict[str, str],
    supabase: Client,
    slug: str = "salary",
    *,
    dark: bool | None = None,
) -> dict[str, Any]:
    """Render + upload the salary-highlight card.

    Only meaningful when the job has salary data — callers should pass a
    formatted ``salary`` string (e.g. "K18,000 – K25,000 / month") built
    from salary_min/salary_max; a missing salary raises ValueError.
    """
    try:
        theme = resolve_card_theme(fields, dark=dark)
        png = await run_in_threadpool(_render_salary_png, fields, theme)
        path, url = await run_in_threadpool(_upload, png, supabase, slug)
    except Exception as exc:  # noqa: BLE001
        logger.warning("salary card render failed: %s", exc, exc_info=True)
        raise ValueError(f"Salary card render failed: {exc}") from exc
    return {"status": "success", "design_id": path, "design_url": url, "provider": "local"}


async def render_countdown_card(
    fields: dict[str, str],
    supabase: Client,
    slug: str = "countdown",
    *,
    dark: bool | None = None,
) -> dict[str, Any]:
    """Render + upload a deadline countdown card."""
    try:
        theme = resolve_card_theme(fields, dark=dark)
        png = await run_in_threadpool(_render_countdown_png, fields, theme)
        path, url = await run_in_threadpool(_upload, png, supabase, slug)
    except Exception as exc:  # noqa: BLE001
        logger.warning("countdown card render failed: %s", exc, exc_info=True)
        raise ValueError(f"Countdown render failed: {exc}") from exc
    return {"status": "success", "design_id": path, "design_url": url, "provider": "local"}


async def render_multi_job_card(
    title: str,
    jobs: list[dict[str, Any]],
    supabase: Client,
    slug: str = "roundup",
    *,
    dark: bool | None = None,
) -> dict[str, Any]:
    """Render + upload a multi-job roundup/carousel card."""
    try:
        theme = resolve_card_theme({}, dark=dark)
        png = await run_in_threadpool(_render_multi_png, title, jobs, theme)
        path, url = await run_in_threadpool(_upload, png, supabase, slug)
    except Exception as exc:  # noqa: BLE001
        logger.warning("multi-job card render failed: %s", exc, exc_info=True)
        raise ValueError(f"Roundup render failed: {exc}") from exc
    return {"status": "success", "design_id": path, "design_url": url, "provider": "local"}
