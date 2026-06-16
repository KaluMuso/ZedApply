"""CSV parsing helpers for tenders ingest (PR Z5).

Mirrors apps/backend/app/services/companies_csv.py — pure-Python helpers,
no DB or I/O, unit-testable. Lands tender rows curated from ZPPA EOIs,
parastatal procurement portals, ministry circulars, etc.

CSV schema (admin must include these headers; missing columns are tolerated
and treated as NULL):

  Title (REQUIRED)
  Procuring Entity (REQUIRED)
  Reference Number
  Category
  Sector
  Tender Type            (Goods / Works / Services / Consulting / Mixed)
  Funding Source         (e.g. GRZ, World Bank, AfDB, EU, USAID)
  Description
  Requirements
  Scope of Work
  Eligibility Criteria
  Evaluation Criteria
  Closing Date (REQUIRED) — ISO YYYY-MM-DD or "15 August 2026"
  Opening Date           — ISO YYYY-MM-DD or "15 August 2026"
  Pre-Bid Meeting        — ISO YYYY-MM-DDTHH:MM or "15 August 2026 10:00"
  Province (REQUIRED)    — one of the 10 canonical Zambian provinces
  Source URL             — link to the tender notice
  Bid Security Amount    — Kwacha value, e.g. "5000" or "K5,000" → stored as ngwee
  Bid Security Currency  — default "ZMW"
  Document Fee           — Kwacha value, stored as ngwee
  Estimated Value Min    — Kwacha value, stored as ngwee
  Estimated Value Max    — Kwacha value, stored as ngwee
  Contact Name
  Contact Email
  Contact Phone
  Authenticity Status    — verified / unverified / suspicious / fraudulent (default unverified)
  Procuring Entity Verified  — Yes/No/True/False (default false)
  Document URLs          — pipe-separated, each item "Name :: URL" or just "URL"
  Notes                  — admin-only authenticity notes

Dedup rule:
  - If Reference Number present → match on (procuring_entity, reference_number).
  - Else → fingerprint hash of (procuring_entity, title, closing_date).
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from datetime import date, datetime
from typing import Iterable

from app.services.companies_csv import (
    ZAMBIAN_PROVINCES,
    parse_provinces,
)


_VALID_AUTHENTICITY_STATUS = {"unverified", "verified", "suspicious", "fraudulent"}
_TRUTHY = {"yes", "y", "true", "1", "verified", "v"}


# ── Numeric / currency parsing ──────────────────────────────────────────


def parse_ngwee_from_kwacha(raw: str | None) -> int | None:
    """Parse a Kwacha amount → ngwee (1 ZMW = 100 ngwee, integer-stored).

    >>> parse_ngwee_from_kwacha("K1,250,000")
    125000000
    >>> parse_ngwee_from_kwacha("1250000")
    125000000
    >>> parse_ngwee_from_kwacha("1.25M")
    125000000
    >>> parse_ngwee_from_kwacha("500K")
    50000000
    >>> parse_ngwee_from_kwacha("0")
    0
    >>> parse_ngwee_from_kwacha("")
    >>> parse_ngwee_from_kwacha("TBC")
    """
    if not raw:
        return None
    cleaned = str(raw).strip()
    if not cleaned:
        return None
    # Drop currency prefix and spaces. Keep digits, dot, comma, K/M/B suffixes.
    upper = cleaned.upper()
    upper = re.sub(r"\b(ZMW|K|KWACHA)\b", "", upper, flags=re.IGNORECASE)
    upper = upper.replace(",", "").strip()
    # Recognise M / B suffix (millions / billions).
    multiplier = 1
    if upper.endswith("B"):
        multiplier = 1_000_000_000
        upper = upper[:-1].strip()
    elif upper.endswith("M"):
        multiplier = 1_000_000
        upper = upper[:-1].strip()
    elif upper.endswith("K"):
        multiplier = 1_000
        upper = upper[:-1].strip()

    try:
        kwacha = float(upper) * multiplier
    except (ValueError, TypeError):
        return None
    if kwacha < 0:
        return None
    # Convert kwacha → ngwee (multiply by 100, round to int).
    return int(round(kwacha * 100))


# ── Date parsing ────────────────────────────────────────────────────────


_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d %B %Y",
    "%d %b %Y",
    "%B %d, %Y",
    "%b %d, %Y",
)

_DATETIME_FORMATS = tuple(
    fmt + suffix
    for fmt in _DATE_FORMATS
    for suffix in (" %H:%M", "T%H:%M", " %H:%M:%S", "T%H:%M:%S")
)


def parse_date_iso(raw: str | None) -> str | None:
    """Parse a date-ish string to ISO 'YYYY-MM-DD'. Returns None on garbage.

    >>> parse_date_iso("2026-08-15")
    '2026-08-15'
    >>> parse_date_iso("15 August 2026")
    '2026-08-15'
    >>> parse_date_iso("15/08/2026")
    '2026-08-15'
    >>> parse_date_iso("")
    >>> parse_date_iso("TBC")
    """
    if not raw:
        return None
    cleaned = str(raw).strip()
    if not cleaned:
        return None
    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(cleaned, fmt).date()
            return parsed.isoformat()
        except ValueError:
            continue
    return None


def parse_datetime_iso(raw: str | None) -> str | None:
    """Parse a datetime-ish string to ISO. Falls back to date-only ISO."""
    if not raw:
        return None
    cleaned = str(raw).strip()
    if not cleaned:
        return None
    for fmt in _DATETIME_FORMATS:
        try:
            parsed = datetime.strptime(cleaned, fmt)
            return parsed.isoformat()
        except ValueError:
            continue
    return parse_date_iso(cleaned)


# ── Other field parsers ─────────────────────────────────────────────────


def parse_single_province(raw: str | None) -> str | None:
    """Pick the FIRST recognised province. Tenders are typically one-province
    (unlike companies which can serve nationwide), so we collapse to a single
    canonical value matching the `tenders.province` text column."""
    if not raw:
        return None
    provinces = parse_provinces(raw)
    return provinces[0] if provinces else (raw.strip() or None)


def parse_authenticity_status(raw: str | None) -> str:
    """Normalise to enum value. Defaults to 'unverified' for safety."""
    if not raw:
        return "unverified"
    cleaned = str(raw).strip().lower()
    if cleaned in _VALID_AUTHENTICITY_STATUS:
        return cleaned
    return "unverified"


def parse_bool(raw: str | None) -> bool:
    """Truthy parser for Yes/No, True/False, 1/0 columns."""
    if raw is None:
        return False
    return str(raw).strip().lower() in _TRUTHY


def parse_document_urls(raw: str | None) -> list[dict[str, str]]:
    """Parse a pipe-separated list of documents.

    Each item: "Display Name :: https://url" OR just "https://url".

    >>> parse_document_urls("Bidding Document :: https://x/1.pdf | https://x/2.pdf")
    [{'name': 'Bidding Document', 'url': 'https://x/1.pdf'}, {'name': 'https://x/2.pdf', 'url': 'https://x/2.pdf'}]
    >>> parse_document_urls("")
    []
    """
    if not raw:
        return []
    out: list[dict[str, str]] = []
    parts = re.split(r"[|;]", str(raw))
    for part in parts:
        cleaned = part.strip()
        if not cleaned:
            continue
        if "::" in cleaned:
            name, url = cleaned.split("::", 1)
            out.append({"name": name.strip(), "url": url.strip()})
        else:
            out.append({"name": cleaned, "url": cleaned})
    return out


def fingerprint_tender(
    procuring_entity: str,
    title: str,
    closing_date: str | None,
) -> str:
    """Stable hash used for dedup when Reference Number is missing.

    Deliberately includes closing_date so a re-issued tender (same title,
    new closing date) gets ingested as a new row rather than overwriting.
    """
    blob = "|".join(
        [
            (procuring_entity or "").strip().lower(),
            (title or "").strip().lower(),
            (closing_date or "").strip(),
        ]
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


# ── CSV-row → dict converter ────────────────────────────────────────────


class TenderRowError(ValueError):
    """Raised when a row cannot be normalised (missing required field)."""


def tender_row_to_upsert(row: dict[str, str]) -> dict:
    """Normalise a Tenders CSV row → public.tenders INSERT/UPSERT dict.

    Raises TenderRowError when Title / Procuring Entity / Closing Date /
    Province are missing or unparsable.
    """
    title = (row.get("Title") or "").strip()
    procuring_entity = (row.get("Procuring Entity") or "").strip()
    closing_date_raw = (row.get("Closing Date") or "").strip()
    province_raw = (row.get("Province") or "").strip()

    missing: list[str] = []
    if not title:
        missing.append("Title")
    if not procuring_entity:
        missing.append("Procuring Entity")
    if not closing_date_raw:
        missing.append("Closing Date")
    if not province_raw:
        missing.append("Province")
    if missing:
        raise TenderRowError(f"Required column(s) blank: {', '.join(missing)}")

    closing_date = parse_date_iso(closing_date_raw)
    if not closing_date:
        raise TenderRowError(
            f"Closing Date '{closing_date_raw}' could not be parsed (use YYYY-MM-DD or '15 August 2026')."
        )

    province = parse_single_province(province_raw)
    if not province:
        raise TenderRowError(
            f"Province '{province_raw}' is not one of the 10 canonical Zambian provinces."
        )

    return {
        "title": title,
        "procuring_entity": procuring_entity,
        "reference_number": (row.get("Reference Number") or "").strip() or None,
        "category": (row.get("Category") or "").strip() or None,
        "sector": (row.get("Sector") or "").strip() or None,
        "tender_type": (row.get("Tender Type") or "").strip() or None,
        "funding_source": (row.get("Funding Source") or "").strip() or None,
        "description": (row.get("Description") or "").strip() or None,
        "requirements": (row.get("Requirements") or "").strip() or None,
        "scope_of_work": (row.get("Scope of Work") or "").strip() or None,
        "eligibility_criteria": (row.get("Eligibility Criteria") or "").strip() or None,
        "evaluation_criteria": (row.get("Evaluation Criteria") or "").strip() or None,
        "closing_date": closing_date,
        "opening_date": parse_date_iso(row.get("Opening Date")),
        "pre_bid_meeting_at": parse_datetime_iso(row.get("Pre-Bid Meeting")),
        "province": province,
        "source_url": (row.get("Source URL") or "").strip() or None,
        "bid_security_amount_ngwee": parse_ngwee_from_kwacha(row.get("Bid Security Amount")),
        "bid_security_currency": (row.get("Bid Security Currency") or "ZMW").strip().upper() or "ZMW",
        "document_fee_ngwee": parse_ngwee_from_kwacha(row.get("Document Fee")),
        "estimated_value_min_ngwee": parse_ngwee_from_kwacha(row.get("Estimated Value Min")),
        "estimated_value_max_ngwee": parse_ngwee_from_kwacha(row.get("Estimated Value Max")),
        "contact_name": (row.get("Contact Name") or "").strip() or None,
        "contact_email": (row.get("Contact Email") or "").strip() or None,
        "contact_phone": (row.get("Contact Phone") or "").strip() or None,
        "document_urls": parse_document_urls(row.get("Document URLs")),
        "authenticity_status": parse_authenticity_status(row.get("Authenticity Status")),
        "authenticity_notes": (row.get("Notes") or "").strip() or None,
        "procuring_entity_verified": parse_bool(row.get("Procuring Entity Verified")),
        "is_active": True,
    }


def iter_csv_rows(raw_bytes: bytes) -> Iterable[dict[str, str]]:
    """Decode + yield CSV rows. UTF-8 with BOM stripping."""
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        if any((v or "").strip() for v in row.values()):
            yield row
