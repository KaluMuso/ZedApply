"""CSV parsing for cohort bulk invite imports."""
from __future__ import annotations

import csv
import io
import re
from typing import Iterable

from pydantic import ValidationError

from app.schemas.institutions import CohortImportRow

_PHONE_RE = re.compile(r"^\+260[0-9]{9}$")


def normalize_zambian_phone(raw: str | None) -> str | None:
    """Normalize common Zambian phone formats to +260XXXXXXXXX."""
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw.strip())
    if digits.startswith("260") and len(digits) == 12:
        return f"+{digits}"
    if digits.startswith("0") and len(digits) == 10:
        return f"+260{digits[1:]}"
    if len(digits) == 9:
        return f"+260{digits}"
    candidate = f"+{digits}" if not raw.startswith("+") else raw.strip()
    return candidate if _PHONE_RE.match(candidate) else None


def iter_cohort_csv_rows(raw: bytes) -> Iterable[tuple[int, CohortImportRow | str]]:
    """Yield (row_number, CohortImportRow) or (row_number, error_message)."""
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        yield 1, "CSV header row missing"
        return

    normalized_headers = {h.strip().lower(): h for h in reader.fieldnames if h}

    def _col(*names: str) -> str | None:
        for name in names:
            key = normalized_headers.get(name.lower())
            if key:
                return key
        return None

    phone_col = _col("phone", "mobile", "whatsapp", "phone_number")
    email_col = _col("email", "email_address")
    name_col = _col("full_name", "full name", "name", "student_name")

    if not phone_col:
        yield 1, "CSV must include a Phone column"
        return

    for idx, row in enumerate(reader, start=2):
        phone = normalize_zambian_phone(row.get(phone_col or "", ""))
        if not phone:
            yield idx, f"Invalid phone on row {idx}"
            continue
        payload = {
            "phone": phone,
            "email": (row.get(email_col or "") or "").strip() or None,
            "full_name": (row.get(name_col or "") or "").strip() or None,
        }
        try:
            yield idx, CohortImportRow.model_validate(payload)
        except ValidationError as exc:
            yield idx, f"Row {idx}: {exc.errors()[0]['msg']}"
