"""Notification queue constants and retry schedule."""
from __future__ import annotations

# Exponential retry delays after failed attempts (seconds).
# Attempt 1 is immediate; retries follow this schedule.
RETRY_DELAYS_SECONDS: tuple[int, ...] = (60, 300, 900, 3600, 21600, 86400)

MAX_QUEUE_ATTEMPTS = len(RETRY_DELAYS_SECONDS) + 1

STATUS_PENDING = "pending"
STATUS_PROCESSING = "processing"
STATUS_SENT = "sent"
STATUS_FAILED = "failed"
STATUS_DEAD_LETTER = "dead_letter"

CHANNEL_WHATSAPP_1TO1 = "whatsapp_1to1"
CHANNEL_WHATSAPP_CHANNEL = "whatsapp_channel"
CHANNEL_WHATSAPP_ADMIN = "whatsapp_admin"

RECEIPT_SENT = "sent"
RECEIPT_DELIVERED = "delivered"
RECEIPT_READ = "read"
RECEIPT_FAILED = "failed"

# WAHA ack codes: 0=pending, 1=sent/server, 2=delivered, 3=read, -1=error
WAHA_ACK_TO_RECEIPT: dict[int, str] = {
    1: RECEIPT_SENT,
    2: RECEIPT_DELIVERED,
    3: RECEIPT_READ,
    -1: RECEIPT_FAILED,
}
