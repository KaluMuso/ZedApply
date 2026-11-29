"""Black Friday 2026 announcement copy (English, plain, no hype). Mirrors docs/campaigns/black_friday_2026.md."""
from __future__ import annotations

from html import escape

from app.services.black_friday_trial import EXTENSION_DAYS

PLACEHOLDER_NAMES = frozenset(
    {"n/a", "na", "none", "null", "progress", "unknown", "test", "user", "-", "--", "student", "applicant"}
)
END_DATE_TEXT = "29 December 2026"
APP_URL = "https://zedapply.com"
SETTINGS_URL = f"{APP_URL}/settings"
WHATSAPP_MAX_CHARS = 500

KIND_TRIAL = "trial"
KIND_EXTENSION = "paid_extension"

TIER_LABEL = {"starter": "Starter", "professional": "Professional", "super_standard": "Super Standard"}


def greeting_name(full_name: str | None) -> str:
    """First name, or a neutral greeting for blanks and placeholder values like 'N/A'."""
    parts = (full_name or "").strip().split()
    first = parts[0].strip(" ,.;:") if parts else ""
    if len(first) < 2 or len(first) > 20 or first.lower() in PLACEHOLDER_NAMES or not any(c.isalpha() for c in first):
        return "there"
    return first.capitalize() if first.isupper() else first


def mask_name(name: str) -> str:
    return "there" if name == "there" else f"{name[0]}***"


def whatsapp_text(name: str, kind: str, *, plan: str = "Starter", until_text: str = "") -> str:
    if kind == KIND_TRIAL:
        return (
            f"Hi {name}, it's King from ZedApply. As a thank-you this Black Friday weekend, your account now "
            f"has *Professional* free for 30 days, until {END_DATE_TEXT}. That means 125 job matches a month "
            "(Free has 3), AI cover letters, and a tailored CV for each match. I've also reset your monthly "
            f"match count so you start fresh. Nothing to pay or set up: just log in at {APP_URL}. "
            "On 30 December your account goes back to Free. Reply STOP if you'd rather not get messages like this."
        )
    return (
        f"Hi {name}, it's King from ZedApply. Thank you for being a paying member. For Black Friday weekend "
        f"I've added {EXTENSION_DAYS} days to your {plan} plan at no cost, so it now runs until {until_text}. "
        "I've also reset your monthly match count so you start fresh. Nothing to do on your side. "
        "Reply STOP if you'd rather not get messages like this."
    )


def email_content(name: str, kind: str, *, plan: str = "Starter", until_text: str = "") -> tuple[str, str]:
    """Return (subject, html). Includes an unsubscribe line."""
    n = escape(name)
    if kind == KIND_TRIAL:
        subject = "Professional is free on ZedApply until 29 December"
        body = (
            f"<p>Hi {n},</p>"
            "<p>As a thank-you this Black Friday weekend, your ZedApply account now has the "
            f"<strong>Professional</strong> plan free for 30 days, until {END_DATE_TEXT}.</p>"
            "<ul><li>125 job matches a month (the Free plan has 3)</li>"
            "<li>AI cover letters</li><li>A tailored CV for each match</li></ul>"
            "<p>We have also reset your monthly match count, so you start with a fresh allowance. "
            "There is nothing to pay and nothing to set up. Just log in and use it.</p>"
            f"<p><a href=\"{APP_URL}\">Open ZedApply</a></p>"
            "<p>On 30 December your account returns to the Free plan unless you choose to upgrade. "
            "Your CV, saved jobs, applications and matches are not touched.</p>"
            "<p>Thank you for being part of ZedApply.<br>King</p>"
        )
    else:
        subject = f"We added {EXTENSION_DAYS} days to your ZedApply {plan} plan"
        body = (
            f"<p>Hi {n},</p>"
            f"<p>Thank you for being a paying ZedApply member. For Black Friday weekend we have added "
            f"{EXTENSION_DAYS} days to your <strong>{escape(plan)}</strong> plan at no cost. "
            f"It now runs until {escape(until_text)}.</p>"
            "<p>We have also reset your monthly match count so you start with a fresh allowance. "
            "There is nothing you need to do.</p>"
            f"<p><a href=\"{APP_URL}\">Open ZedApply</a></p><p>Thank you,<br>King</p>"
        )
    unsub = (
        "<hr><p style=\"font-size:12px;color:#666\">You are getting this because email notifications are on "
        f"for your ZedApply account. To stop emails like this, turn them off in "
        f"<a href=\"{SETTINGS_URL}\">Settings &gt; Notifications</a>.</p>"
    )
    return subject, f"<div style=\"font-family:Arial,sans-serif;font-size:15px;line-height:1.5\">{body}{unsub}</div>"
