"""Placement analytics for institution dashboards."""
from __future__ import annotations

from collections import Counter
from typing import Any

from supabase import Client

from app.schemas.institutions import CohortAnalytics, InstitutionDashboardStats


async def compute_cohort_analytics(
    supabase: Client, cohort_id: str, cohort_name: str
) -> CohortAnalytics:
    """Per-cohort placement funnel, derived from cohort_members.

    Placement metrics (matched / placed / rate) are exact. Fields the
    cohort_members table does not separately track (applied, and the
    apprenticeship/internship split) default to their best available proxy or
    zero rather than blocking the cohort page.
    """
    res = (
        supabase.table("cohort_members")
        .select(
            "user_id, placement_status, matched_at, placed_at, "
            "onboarding_whatsapp_sent_at"
        )
        .eq("cohort_id", cohort_id)
        .limit(2000)
        .execute()
    )
    members = res.data or []
    total = len(members)
    status = Counter((m.get("placement_status") or "pending") for m in members)

    def _has(key: str) -> int:
        return sum(1 for m in members if m.get(key))

    placed = status.get("placed", 0) + status.get("employed", 0)
    first_match = _has("matched_at") or (status.get("matched", 0) + placed)
    active = _has("user_id")
    return CohortAnalytics(
        cohort_id=cohort_id,
        cohort_name=cohort_name,
        total_students=total,
        active_students=active,
        graduated_students=status.get("employed", 0),
        invited_students=_has("onboarding_whatsapp_sent_at"),
        cv_uploaded=active,
        first_match=first_match,
        applied=first_match,
        placed=placed,
        placement_rate=(round(placed / total * 100, 1) if total else None),
        apprenticeship_placed=0,
        internship_placed=0,
    )


def _count_by_key(rows: list[dict[str, Any]], key: str) -> list[dict[str, int]]:
    counter: Counter[str] = Counter()
    for row in rows:
        val = row.get(key)
        if val:
            counter[str(val)] += 1
    return [{"name": k, "count": v} for k, v in counter.most_common(10)]


async def compute_institution_dashboard(
    supabase: Client,
    *,
    institution_id: str,
    institution_name: str,
) -> InstitutionDashboardStats:
    """Aggregate placement metrics for an institution."""
    cohorts = (
        supabase.table("institution_cohorts")
        .select("id")
        .eq("institution_id", institution_id)
        .execute()
    )
    cohort_ids = [str(c["id"]) for c in (cohorts.data or [])]
    if not cohort_ids:
        return InstitutionDashboardStats(
            institution_id=institution_id,
            institution_name=institution_name,
            total_students=0,
            placement_rate_pct=0.0,
            matched_count=0,
            placed_count=0,
            employed_count=0,
            pending_count=0,
        )

    members_res = (
        supabase.table("cohort_members")
        .select("id, placement_status, trade, placed_at, created_at")
        .in_("cohort_id", cohort_ids)
        .execute()
    )
    members = members_res.data or []
    total = len(members)

    status_counts = Counter(m.get("placement_status", "pending") for m in members)
    matched = status_counts.get("matched", 0)
    placed = status_counts.get("placed", 0)
    employed = status_counts.get("employed", 0)
    pending = status_counts.get("pending", 0)

    placed_total = placed + employed
    rate = round((placed_total / total) * 100, 1) if total else 0.0

    member_ids = [str(m["id"]) for m in members]
    outcomes: list[dict[str, Any]] = []
    if member_ids:
        out_res = (
            supabase.table("placement_outcomes")
            .select("sector, province, time_to_placement_days, status")
            .in_("cohort_member_id", member_ids)
            .execute()
        )
        outcomes = out_res.data or []

    ttp_values = [
        o["time_to_placement_days"]
        for o in outcomes
        if o.get("time_to_placement_days") is not None
    ]
    avg_ttp = round(sum(ttp_values) / len(ttp_values), 1) if ttp_values else None

    return InstitutionDashboardStats(
        institution_id=institution_id,
        institution_name=institution_name,
        total_students=total,
        placement_rate_pct=rate,
        matched_count=matched,
        placed_count=placed,
        employed_count=employed,
        pending_count=pending,
        avg_time_to_placement_days=avg_ttp,
        top_trades=_count_by_key(members, "trade"),
        sector_demand=_count_by_key(outcomes, "sector"),
        geographic_distribution=_count_by_key(outcomes, "province"),
    )


async def compute_employer_demand_gaps(
    supabase: Client,
    *,
    institution_id: str,
) -> list[dict[str, Any]]:
    """Top trades with open apprenticeship/internship jobs vs cohort supply."""
    cohorts = (
        supabase.table("institution_cohorts")
        .select("id")
        .eq("institution_id", institution_id)
        .execute()
    )
    cohort_ids = [str(c["id"]) for c in (cohorts.data or [])]

    supply: Counter[str] = Counter()
    if cohort_ids:
        mem = (
            supabase.table("cohort_members")
            .select("trade")
            .in_("cohort_id", cohort_ids)
            .execute()
        )
        for row in mem.data or []:
            if row.get("trade"):
                supply[row["trade"]] += 1

    jobs = (
        supabase.table("jobs")
        .select("title, employment_type")
        .eq("is_active", True)
        .in_("employment_type", [
            "internship", "apprenticeship", "industrial_attachment", "graduate_placement",
        ])
        .limit(500)
        .execute()
    )
    demand: Counter[str] = Counter()
    for job in jobs.data or []:
        title = (job.get("title") or "").lower()
        for trade in supply:
            if trade.lower() in title:
                demand[trade] += 1

    gaps: list[dict[str, Any]] = []
    all_trades = set(supply) | set(demand)
    for trade in sorted(all_trades):
        s = supply.get(trade, 0)
        d = demand.get(trade, 0)
        gaps.append({
            "trade": trade,
            "student_supply": s,
            "job_demand": d,
            "gap": d - s,
        })
    gaps.sort(key=lambda x: abs(x["gap"]), reverse=True)
    return gaps[:20]
