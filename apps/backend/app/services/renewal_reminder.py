"""Deprecated shim — use app.services.renewal_reminders instead."""
from __future__ import annotations

from app.services.renewal_reminders import (  # noqa: F401
    RENEWAL_KIND,
    run_renewal_reminder_emails,
)

__all__ = ["RENEWAL_KIND", "run_renewal_reminder_emails"]
