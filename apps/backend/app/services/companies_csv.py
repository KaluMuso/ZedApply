"""CSV parsing helpers for companies + procurement_sources (PR Y1b).

The Careers / Tenders CSVs Kaluba curated use a handful of conventions
that need normalising before they land in the schema:

  - "All 10 Provinces"  → expand to all 10 Zambian provinces.
  - "Lusaka, Copperbelt" → ["Lusaka", "Copperbelt"].
  - "500-1000" (Company Size) → company_size_band='large' + raw kept.
  - "Tenders|Accreditation" (Opportunity Type) → ["Tenders", "Accreditation"].
  - "info@x.com, sales@x.com" (Email Contacts) → ["info@x.com", "sales@x.com"].
  - Company Name "Zanaco Bank" → slug "zanaco-bank".

Each helper is pure (no DB, no I/O) and unit-testable.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
from typing import Iterable


# Canonical 10 Zambian provinces. Kept here (not in a DB table) because
# the list hasn't changed in decades and a constant beats a join.
ZAMBIAN_PROVINCES: tuple[str, ...] = (
    "Central",
    "Copperbelt",
    "Eastern",
    "Luapula",
    "Lusaka",
    "Muchinga",
    "Northern",
    "North-Western",
    "Southern",
    "Western",
)

# Lookup keyed on lowercased province name (with hyphen variations) so
# "North Western", "North-Western", and "north-western" all resolve.
_PROVINCE_LOOKUP: dict[str, str] = {}
for p in ZAMBIAN_PROVINCES:
    _PROVINCE_LOOKUP[p.lower()] = p
    _PROVINCE_LOOKUP[p.lower().replace("-", " ")] = p
    _PROVINCE_LOOKUP[p.lower().replace(" ", "-")] = p


def slugify(value: str) -> str:
    """URL-safe slug. Same behaviour as Next's slug filter.

    >>> slugify("Zambia National Commercial Bank")
    'zambia-national-commercial-bank'
    >>> slugify("AB Bank Zambia")
    'ab-bank-zambia'
    >>> slugify("Stanbic Bank Zambia (Std. Chartered)")
    'stanbic-bank-zambia-std-chartered'
    """
    if not value:
        return ""
    # Strip accents (e.g. "Société" → "Societe").
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = value.lower()
    # Replace anything that isn't alphanumeric with a hyphen.
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-")


def parse_provinces(raw: str | None) -> list[str]:
    """Parse the Province(s) column.

    >>> parse_provinces("All 10 Provinces")  # doctest: +ELLIPSIS
    ['Central', 'Copperbelt', ...]
    >>> parse_provinces("Lusaka")
    ['Lusaka']
    >>> parse_provinces("Lusaka, Copperbelt")
    ['Lusaka', 'Copperbelt']
    >>> parse_provinces("")
    []
    """
    if not raw:
        return []
    lowered = raw.strip().lower()
    if not lowered:
        return []
    if "all" in lowered and "provinces" in lowered:
        return list(ZAMBIAN_PROVINCES)
    # Split on commas, semicolons, pipes.
    parts = re.split(r"[,;|]", raw)
    out: list[str] = []
    seen: set[str] = set()
    for part in parts:
        cleaned = part.strip()
        if not cleaned:
            continue
        canon = _PROVINCE_LOOKUP.get(cleaned.lower())
        if canon and canon not in seen:
            out.append(canon)
            seen.add(canon)
        elif cleaned not in seen:
            # Unrecognised — keep the raw string. Better to surface a
            # weird value to the admin than silently drop data.
            out.append(cleaned)
            seen.add(cleaned)
    return out


def parse_districts(raw: str | None) -> list[str]:
    """Parse the District(s) column. Light touch — admin curates.

    "Nationwide" stays as-is (one entry). Otherwise comma/semicolon-split.
    """
    if not raw:
        return []
    cleaned = raw.strip()
    if not cleaned:
        return []
    parts = re.split(r"[,;|]", cleaned)
    return [p.strip() for p in parts if p.strip()]


# Map upper-bound headcount → company_size_band enum value. Picked the
# upper bound rather than midpoint because Kaluba's CSV uses "500-1000",
# "100-500" style ranges where the upper number is what most external
# data sources publish.
def parse_size_band(raw: str | None) -> str:
    """Map a Company Size CSV value to the company_size_band enum.

    >>> parse_size_band("500-1000")
    'large'
    >>> parse_size_band("2000+")
    'very_large'
    >>> parse_size_band("100-500")
    'large'
    >>> parse_size_band("50-200")
    'medium'
    >>> parse_size_band("20-100")
    'small'
    >>> parse_size_band("")
    'unknown'
    """
    if not raw:
        return "unknown"
    numbers = [int(n) for n in re.findall(r"\d+", raw)]
    if not numbers:
        return "unknown"
    upper = max(numbers)
    if upper >= 1000:
        return "very_large"
    if upper >= 250:
        return "large"
    if upper >= 50:
        return "medium"
    if upper >= 10:
        return "small"
    return "micro"


def parse_pipe_or_comma_list(raw: str | None) -> list[str]:
    """Split "Tenders|Accreditation" or "Tenders, Accreditation" → list.

    Used for opportunity_types and email_contacts (multi-value CSV cells).
    """
    if not raw:
        return []
    parts = re.split(r"[,;|]", raw)
    out: list[str] = []
    seen: set[str] = set()
    for part in parts:
        cleaned = part.strip()
        if cleaned and cleaned not in seen:
            out.append(cleaned)
            seen.add(cleaned)
    return out


def parse_int_or_none(raw: str | None) -> int | None:
    """Parse Priority Score → int. Returns None on garbage."""
    if not raw:
        return None
    try:
        return int(str(raw).strip())
    except (ValueError, TypeError):
        return None


# ── CSV-row → dict converters ───────────────────────────────────────────
# These produce the dict shape we INSERT into the table. Validation of
# required fields (`name` non-empty etc.) is done by the endpoint via
# Pydantic; here we just normalise.


def company_row_to_upsert(row: dict[str, str]) -> dict | None:
    """Normalise a Careers CSV row → companies INSERT/UPSERT dict.

    Returns None when `Company Name` is blank — caller treats as a
    skipped row and adds it to the errors list.
    """
    name = (row.get("Company Name") or "").strip()
    if not name:
        return None

    raw_size = (row.get("Company Size") or "").strip() or None

    return {
        "name": name,
        "slug": slugify(name),
        "industry": (row.get("Industry") or "").strip() or None,
        "application_method": (row.get("Application Method") or "").strip() or None,
        "provinces": parse_provinces(row.get("Province(s)")),
        "districts": parse_districts(row.get("District(s)")),
        "employee_count_band": parse_size_band(raw_size),
        "raw_employee_count": raw_size,
        "email_contacts": parse_pipe_or_comma_list(row.get("Email Contacts")),
        "linkedin_url": (row.get("LinkedIn Page") or "").strip() or None,
        "facebook_url": (row.get("Facebook Page") or "").strip() or None,
        "website": (row.get("Website") or "").strip() or None,
        "careers_page_url": (row.get("Career Page URL") or "").strip() or None,
        "vacancy_frequency": (row.get("Vacancy Frequency") or "").strip() or None,
        "summary": (row.get("Summary") or "").strip() or None,
    }


def procurement_source_row_to_upsert(row: dict[str, str]) -> dict | None:
    """Normalise a Tenders CSV row → procurement_sources INSERT/UPSERT dict."""
    name = (row.get("Organization Name") or "").strip()
    if not name:
        return None

    return {
        "name": name,
        "slug": slugify(name),
        "tender_url": (row.get("Tender URL") or "").strip() or None,
        "grant_url": (row.get("Grant URL") or "").strip() or None,
        "supplier_registration_url": (row.get("Supplier Registration URL") or "").strip() or None,
        "industry": (row.get("Industry") or "").strip() or None,
        "provinces": parse_provinces(row.get("Province")),
        "districts": parse_districts(row.get("District")),
        "contact_email": (row.get("Contact Email") or "").strip() or None,
        "website": (row.get("Website") or "").strip() or None,
        "opportunity_types": parse_pipe_or_comma_list(row.get("Opportunity Type")),
        "scraping_difficulty": (row.get("Scraping Difficulty") or "").strip() or None,
        "update_frequency": (row.get("Update Frequency") or "").strip() or None,
        "priority_score": parse_int_or_none(row.get("Priority Score")),
        "notes": (row.get("Notes") or "").strip() or None,
    }


def iter_csv_rows(raw_bytes: bytes) -> Iterable[dict[str, str]]:
    """Decode + yield CSV rows. UTF-8 with BOM stripping.

    Yields dict[str, str] keyed on the header row. Empty rows are
    skipped silently.
    """
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    for row in reader:
        if any((v or "").strip() for v in row.values()):
            yield row
