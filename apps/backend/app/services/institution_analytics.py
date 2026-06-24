"""Cohort placement analytics for institution dashboards."""
from __future__ import annotations

from typing import Any

from supabase import Client

from app.schemas.institutions import CohortAnalytics

_PLACED_STATUSES = frozenset({"placed", "confirmed", "closed_won"})
_APPLIED_STATUSES = frozenset({"applied", "interviewing", "offered", "placed", "confirmed", "closed_won"})


def _distinct_users(rows: list[dict[str, Any]], key: str = "user_id") -> set[str]:
    return {str(r[key]) for r in rows if r.get(key)}


async def compute_cohort_analytics(
    cohort_id: str,
    institution_id: str,
    supabase: Client,
) -> CohortAnalytics:
    cohort_res = (
        supabase.table("cohorts")
        .select("id, name")
        .eq("id", cohort_id)
        .eq("institution_id", institution_id)
        .limit(1)
        .execute()
    )
    if not cohort_res.data:
        raise ValueError("Cohort not found")
    cohort_name = cohort_res.data[0]["name"]

    members_res = (
        supabase.table("institution_members")
        .select("user_id, status, role")
        .eq("cohort_id", cohort_id)
        .eq("role", "student")
        .execute()
    )
    members = members_res.data or []
    user_ids = [str(m["user_id"]) for m in members if m.get("user_id")]
    total = len(members)
    active = sum(1 for m in members if m.get("status") == "active")
    graduated = sum(1 for m in members if m.get("status") == "graduated")
    invited = sum(1 for m in members if m.get("status") == "invited")

    cv_uploaded = 0
    first_match = 0
    applied = 0
    placed = 0
    apprenticeship_placed = 0
    internship_placed = 0

    if user_ids:
        cvs_res = (
            supabase.table("cvs")
            .select("user_id")
            .in_("user_id", user_ids)
            .eq("is_primary", True)
            .execute()
        )
        cv_uploaded = len(_distinct_users(cvs_res.data or []))

        events_res = (
            supabase.table("analytics_events")
            .select("user_id, event")
            .in_("user_id", user_ids)
            .in_("event", ["first_match_shown", "apply_click", "cv_uploaded"])
            .limit(50000)
            .execute()
        )
        events = events_res.data or []
        first_match = len(
            _distinct_users([e for e in events if e.get("event") == "first_match_shown"])
        )

        saved_res = (
            supabase.table("saved_jobs")
            .select("user_id, application_status")
            .in_("user_id", user_ids)
            .execute()
        )
        saved_rows = saved_res.data or []
        applied = len(
            _distinct_users(
                [r for r in saved_rows if r.get("application_status") in _APPLIED_STATUSES]
            )
        )
        placed = len(
            _distinct_users(
                [r for r in saved_rows if r.get("application_status") in _PLACED_STATUSES]
            )
        )

        placement_res = (
            supabase.table("placement_outcomes")
            .select("user_id, placement_type, status")
            .eq("cohort_id", cohort_id)
            .in_("status", ["placed", "confirmed"])
            .execute()
        )
        for row in placement_res.data or []:
            ptype = row.get("placement_type")
            if ptype == "apprenticeship":
                apprenticeship_placed += 1
            elif ptype == "internship":
                internship_placed += 1

    placement_rate = (placed / total) if total > 0 else None

    return CohortAnalytics(
        cohort_id=cohort_id,
        cohort_name=cohort_name,
        total_students=total,
        active_students=active,
        graduated_students=graduated,
        invited_students=invited,
        cv_uploaded=cv_uploaded,
        first_match=first_match,
        applied=applied,
        placed=placed,
        placement_rate=round(placement_rate, 4) if placement_rate is not None else None,
        apprenticeship_placed=apprenticeship_placed,
        internship_placed=internship_placed,
    )
