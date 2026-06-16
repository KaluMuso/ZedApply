"""Jinja2-based CV HTML and WeasyPrint PDF renderer (PR W)."""
from __future__ import annotations

import os
import re
from typing import Optional
from jinja2 import Environment, FileSystemLoader
from weasyprint import HTML

from app.schemas.cv_sections import CVSections

VALID_TEMPLATE_IDS = ("classic", "modern", "compact", "executive", "creative")

# Find the absolute path to apps/backend/app/templates/
# File structure: apps/backend/app/services/cv_template_renderer.py
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_DIR = os.path.dirname(os.path.dirname(_CURRENT_DIR))
TEMPLATES_DIR = os.path.join(_BACKEND_DIR, "app", "templates")

# Initialize Jinja2 Environment with autoescape=True and FileSystemLoader
_jinja_env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=True,
)


def render_cv_html(
    sections: CVSections,
    *,
    template_id: str = "classic",
    full_name: str = "",
    contact_line: str = "",
    show_photo: bool = False,
    photo_url: str | None = None,
    accent_color: str | None = None,
    include_references: bool = True,
    job_title: str = "",
    skills: list[str] | None = None,
) -> str:
    """Render the structured CV sections into print-ready HTML using Jinja2."""
    if template_id not in VALID_TEMPLATE_IDS:
        raise ValueError("Unknown CV template")

    # Load the requested Jinja2 template
    template_name = f"cv/{template_id}.html"
    template = _jinja_env.get_template(template_name)

    # Use default accent color if none specified
    if not accent_color:
        accent_map = {
            "classic": "#1f2937",
            "modern": "#0f6bff",
            "compact": "#111827",
            "executive": "#1e3a8a",
            "creative": "#14b8a6",
        }
        accent_color = accent_map.get(template_id, "#1f2937")

    # Render template with context variables
    context = {
        "sections": sections,
        "full_name": full_name,
        "contact_line": contact_line,
        "accent_color": accent_color,
        "show_photo": show_photo,
        "photo_url": photo_url,
        "include_references": include_references,
        "job_title": job_title,
        "skills": skills or [],
    }

    return template.render(context)


def render_cv_pdf(*, html: str) -> bytes:
    """Compile print-ready HTML into A4 PDF bytes using WeasyPrint."""
    # WeasyPrint parses inline style / <style> tags inside the HTML document
    return HTML(string=html).write_pdf()
