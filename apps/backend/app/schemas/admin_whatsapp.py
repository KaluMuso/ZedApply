"""Schemas for admin WhatsApp monitoring endpoints."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, Field


class AdminWhatsAppReceiptsToday(BaseModel):
    sent: int = 0
    delivered: int = 0
    failed: int = 0
    total: int = 0


class AdminWahaHealthSnapshot(BaseModel):
    session_name: Optional[str] = None
    is_healthy: bool = False
    session_status: Optional[str] = None
    checked_at: Optional[str] = None
    dashboard_flag: bool = False
    alert_sent_at: Optional[str] = None


class AdminWhatsAppDeadLetterRow(BaseModel):
    id: str
    message_type: str
    destination: str
    last_error: str
    moved_at: str


class AdminWhatsAppRetryRow(BaseModel):
    id: str
    message_type: str
    destination: str
    attempt_count: int
    next_attempt_at: str
    last_error: Optional[str] = None


class AdminWhatsAppDashboard(BaseModel):
    sent_today: int = 0
    pending_count: int = 0
    retry_queue_count: int = 0
    dead_letter_count: int = 0
    delivery_rate_pct: Optional[float] = None
    failure_rate_pct: Optional[float] = None
    receipts_today: AdminWhatsAppReceiptsToday = Field(
        default_factory=AdminWhatsAppReceiptsToday
    )
    waha_health: Optional[AdminWahaHealthSnapshot] = None
    recent_dead_letters: list[AdminWhatsAppDeadLetterRow] = Field(default_factory=list)
    recent_retry_queue: list[AdminWhatsAppRetryRow] = Field(default_factory=list)


class AdminWhatsAppQueueDrainResult(BaseModel):
    sent: int = 0
    retry_scheduled: int = 0
    dead_letter: int = 0
    errors: int = 0


class OperatorAlertRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    message_type: str = Field(default="operator_alert", max_length=64)
    idempotency_key: str | None = Field(default=None, max_length=200)
    wait: bool = True


class OperatorAlertResponse(BaseModel):
    ok: bool = True
    queue_id: str | None = None
    status: str
    waha_message_id: str | None = None
