"""CSV cohort import — parse, validate, and persist student rows."""
from __future__ import annotations

import csv
import io
import logging
from datetime import datetime, timezone
from typing import Any

from supabase import Client

from app.schemas.institutions import normalize_zm_phone

logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = frozenset({"full_name", "phone"})
OPTIONAL_COLUMNS = frozenset({
    "email", "program", "trade", "year_of_study", "skills", "student_number",
})

CHUNK_SIZE = 100


def parse_cohort_csv(content: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse CSV bytes into validated row dicts + parse errors."""
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return [], ["CSV has no header row"]

    headers = {h.strip().lower() for h in reader.fieldnames if h}
    missing = REQUIRED_COLUMNS - headers
    if missing:
        return [], [f"Missing required columns: {', '.join(sorted(missing))}"]

    rows: list[dict[str, Any]] = []
    errors: list[str] = []

    for line_no, raw in enumerate(reader, start=2):
        name = (raw.get("full_name") or "").strip()
        phone_raw = (raw.get("phone") or "").strip()
        if not name:
            errors.append(f"Row {line_no}: full_name is required")
            continue
        try:
            phone = normalize_zm_phone(phone_raw)
        except ValueError:
            errors.append(f"Row {line_no}: invalid phone {phone_raw!r}")
            continue

        skills_raw = (raw.get("skills") or "").strip()
        skills = [s.strip() for s in skills_raw.split(",") if s.strip()] if skills_raw else []

        year_raw = (raw.get("year_of_study") or "").strip()
        year_of_study: int | None = None
        if year_raw:
            try:
                year_of_study = int(year_raw)
            except ValueError:
                errors.append(f"Row {line_no}: year_of_study must be an integer")
                continue

        rows.append({
            "full_name": name,
            "phone": phone,
            "email": (raw.get("email") or "").strip().lower() or None,
            "program": (raw.get("program") or "").strip() or None,
            "trade": (raw.get("trade") or "").strip() or None,
            "year_of_study": year_of_study,
            "skills": skills,
            "student_number": (raw.get("student_number") or "").strip() or None,
        })

    return rows, errors


def insert_cohort_members(
    supabase: Client,
    *,
    cohort_id: str,
    import_id: str,
    rows: list[dict[str, Any]],
) -> tuple[int, list[str]]:
    """Upsert cohort member rows. Returns (processed, errors)."""
    processed = 0
    errors: list[str] = []

    for i, row in enumerate(rows):
        payload = {
            "cohort_id": cohort_id,
            "import_id": import_id,
            **row,
        }
        try:
            supabase.table("cohort_members").upsert(
                payload,
                on_conflict="cohort_id,phone",
            ).execute()
            processed += 1
        except Exception as exc:
            errors.append(f"Row {i + 1} ({row.get('phone')}): {exc}")
            logger.warning("cohort member upsert failed: %s", exc)

        if (i + 1) % CHUNK_SIZE == 0:
            logger.info("cohort import progress: %d/%d", i + 1, len(rows))

    return processed, errors


def create_import_record(
    supabase: Client,
    *,
    cohort_id: str,
    uploaded_by: str | None,
    filename: str | None,
    row_count: int,
) -> str:
    now = datetime.now(timezone.utc).isoformat()
    res = supabase.table("cohort_imports").insert({
        "cohort_id": cohort_id,
        "uploaded_by_user_id": uploaded_by,
        "filename": filename,
        "row_count": row_count,
        "status": "processing",
        "started_at": now,
    }).execute()
    data = res.data[0] if res.data else {}
    return str(data["id"])
