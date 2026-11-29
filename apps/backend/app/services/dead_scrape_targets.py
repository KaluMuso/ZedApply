"""Detect scrape targets that never produce live jobs (used by the owner script).

A target is "dead" when ALL hold:
  * it is active and older than the observation window,
  * it produced 0 published jobs/tenders in the last ``days`` days, and
  * it has at least ``min_runs`` consecutive failures OR consecutive empty
    (ok but 0 items found) runs.

Nothing is deleted; the script only flips ``is_active`` to false.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

DEFAULT_DAYS = 60
DEFAULT_MIN_RUNS = 3


@dataclass
class DeadTargetVerdict:
    target_id: str
    company_name: str
    url: str
    dead: bool
    reason: str
    published: int
    consecutive_failures: int
    consecutive_empty_runs: int


def _parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def count_published_by_target(
    supabase: Any, targets: list[dict[str, Any]], *, since_iso: str
) -> dict[str, int]:
    """Published jobs (or active tenders) per target since ``since_iso``.

    Jobs match on ``scrape_target_id`` OR (conservatively) on company name, so
    rows created before migration 199 never make a productive target look dead.
    """
    out = {str(t["id"]): 0 for t in targets}
    jobs = (
        supabase.table("jobs")
        .select("scrape_target_id, company, is_active, is_review_required")
        .gte("created_at", since_iso)
        .eq("is_active", True)
        .limit(20000)
        .execute()
        .data
        or []
    )
    live = [j for j in jobs if j.get("is_review_required") is not True]
    for t in targets:
        tid = str(t["id"])
        if (t.get("target_type") or "jobs") == "tenders":
            rows = (
                supabase.table("tenders")
                .select("id")
                .eq("procuring_entity", t["company_name"])
                .eq("is_active", True)
                .gte("created_at", since_iso)
                .limit(1000)
                .execute()
                .data
                or []
            )
            out[tid] = len(rows)
            continue
        name = str(t.get("company_name") or "").strip().lower()
        out[tid] = sum(
            1
            for j in live
            if str(j.get("scrape_target_id") or "") == tid
            or (name and str(j.get("company") or "").strip().lower() == name)
        )
    return out


def evaluate_targets(
    targets: list[dict[str, Any]],
    published: dict[str, int],
    *,
    days: int = DEFAULT_DAYS,
    min_runs: int = DEFAULT_MIN_RUNS,
    now: datetime | None = None,
) -> list[DeadTargetVerdict]:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    verdicts: list[DeadTargetVerdict] = []
    for t in targets:
        tid = str(t["id"])
        failures = int(t.get("consecutive_failures") or 0)
        empties = int(t.get("consecutive_empty_runs") or 0)
        pub = published.get(tid, 0)
        created = _parse_ts(t.get("created_at"))
        if t.get("is_active") is not True:
            dead, reason = False, "already disabled"
        elif created is not None and created > cutoff:
            dead, reason = False, f"younger than {days} days"
        elif pub > 0:
            dead, reason = False, f"{pub} published in {days}d"
        elif failures < min_runs and empties < min_runs:
            dead, reason = False, (
                f"only {failures} failures / {empties} empty runs (need {min_runs})"
            )
        else:
            kind = "failures" if failures >= min_runs else "empty runs"
            dead, reason = True, (
                f"0 published in {days}d and {max(failures, empties)} consecutive {kind}"
            )
        verdicts.append(
            DeadTargetVerdict(
                target_id=tid,
                company_name=str(t.get("company_name") or ""),
                url=str(t.get("url") or ""),
                dead=dead,
                reason=reason,
                published=pub,
                consecutive_failures=failures,
                consecutive_empty_runs=empties,
            )
        )
    return verdicts
