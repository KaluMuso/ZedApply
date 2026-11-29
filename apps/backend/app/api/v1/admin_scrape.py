import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel
from supabase import Client
from typing import Any

from app.core.deps import get_supabase, require_admin, require_admin_or_ingest_key
from app.services.force_scrape import run_force_scrape
from app.services.scrape_target_status import YIELD_WINDOW_DAYS, compute_target_yield
from app.services.target_scraper import trigger_scrape_targets, fetch_and_extract_jobs  # noqa: F401  -- patch point for tests

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/list", response_model=list[dict[str, Any]])
def list_targets(
    supabase: Client = Depends(get_supabase),
    _=Depends(require_admin),
):
    res = supabase.table("scrape_targets").select("*").order("created_at", desc=True).execute()
    targets = [t for t in (res.data or []) if isinstance(t, dict)]
    yields = compute_target_yield(supabase, targets)
    for t in targets:
        y = yields.get(str(t["id"]), {})
        t["yield_window_days"] = YIELD_WINDOW_DAYS
        t["jobs_found_30d"] = y.get("found", 0)
        t["jobs_published_30d"] = y.get("published", 0)
    return targets

class AddTargetRequest(BaseModel):
    company_name: str
    url: str
    cron_interval_hours: int
    target_type: str = "jobs"

@router.post("/add", response_model=dict[str, Any])
def add_target(
    req: AddTargetRequest,
    supabase: Client = Depends(get_supabase),
    _=Depends(require_admin),
):
    res = supabase.table("scrape_targets").insert({
        "company_name": req.company_name,
        "url": req.url,
        "cron_interval_hours": req.cron_interval_hours,
        "target_type": req.target_type,
    }).execute()
    return res.data[0] if res.data else {}

class ToggleTargetRequest(BaseModel):
    id: str
    is_active: bool

@router.patch("/toggle", response_model=dict[str, Any])
def toggle_target(
    req: ToggleTargetRequest,
    supabase: Client = Depends(get_supabase),
    _=Depends(require_admin),
):
    res = supabase.table("scrape_targets").update({"is_active": req.is_active}).eq("id", req.id).execute()
    return res.data[0] if res.data else {}

class DeleteTargetRequest(BaseModel):
    id: str

@router.delete("/delete", response_model=dict[str, Any])
def delete_target(
    req: DeleteTargetRequest,
    supabase: Client = Depends(get_supabase),
    _=Depends(require_admin),
):
    supabase.table("scrape_targets").delete().eq("id", req.id).execute()
    return {"success": True}

@router.post("/trigger", response_model=dict[str, Any])
async def trigger_scrape(
    supabase: Client = Depends(get_supabase),
    _=Depends(require_admin_or_ingest_key),
):
    """Trigger the dynamic scrape targets that are past their cron interval."""
    from app.services.target_scraper import trigger_scrape_targets
    return await trigger_scrape_targets(supabase)


class ForceScrapeRequest(BaseModel):
    id: str


class ForceScrapeStartResponse(BaseModel):
    run_id: str
    status: str
    company_name: str
    target_type: str
    started_at: str


class ForceScrapeStatusResponse(BaseModel):
    run_id: str
    target_id: str
    target_type: str
    status: str
    items_found: int
    new_inserted: int
    error: str | None = None
    started_at: str
    finished_at: str | None = None


@router.post("/force", response_model=ForceScrapeStartResponse)
def force_scrape_target(
    req: ForceScrapeRequest,
    background_tasks: BackgroundTasks,
    supabase: Client = Depends(get_supabase),
    _=Depends(require_admin),
):
    """Force an immediate scrape for a specific target, regardless of interval.

    The scrape (Playwright fallback can take ~50s) runs as a background task;
    poll GET /admin/scrape-targets/force/{run_id} for the outcome.
    """
    target_res = supabase.table("scrape_targets").select("*").eq("id", req.id).execute()
    if not target_res.data:
        raise HTTPException(status_code=404, detail="Target not found")

    target = target_res.data[0]
    target_type = target.get("target_type", "jobs")
    run_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc).isoformat()
    supabase.table("scrape_target_runs").insert(
        {
            "id": run_id,
            "target_id": str(target["id"]),
            "target_type": target_type,
            "status": "running",
            "started_at": started_at,
        }
    ).execute()

    background_tasks.add_task(run_force_scrape, supabase, run_id, target)

    return ForceScrapeStartResponse(
        run_id=run_id,
        status="started",
        company_name=target["company_name"],
        target_type=target_type,
        started_at=started_at,
    )


@router.get("/force/{run_id}", response_model=ForceScrapeStatusResponse)
def force_scrape_status(
    run_id: str,
    supabase: Client = Depends(get_supabase),
    _=Depends(require_admin),
):
    """Status of a background force-scrape run."""
    res = supabase.table("scrape_target_runs").select("*").eq("id", run_id).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Run not found")
    row = res.data[0]
    return ForceScrapeStatusResponse(
        run_id=row["id"],
        target_id=row["target_id"],
        target_type=row.get("target_type", "jobs"),
        status=row["status"],
        items_found=row.get("items_found", 0) or 0,
        new_inserted=row.get("new_inserted", 0) or 0,
        error=row.get("error"),
        started_at=row["started_at"],
        finished_at=row.get("finished_at"),
    )


class ScrapeRunListItem(ForceScrapeStatusResponse):
    company_name: str | None = None


class ScrapeRunListResponse(BaseModel):
    runs: list[ScrapeRunListItem]


@router.get("/runs", response_model=ScrapeRunListResponse)
def list_scrape_runs(
    limit: int = Query(20, ge=1, le=100),
    target_id: str | None = Query(None),
    supabase: Client = Depends(get_supabase),
    _=Depends(require_admin),
):
    """Recent force-scrape runs, newest first (admin run-history panel)."""
    query = (
        supabase.table("scrape_target_runs")
        .select("*")
        .order("started_at", desc=True)
        .limit(limit)
    )
    if target_id:
        query = query.eq("target_id", target_id)
    rows = [r for r in (query.execute().data or []) if isinstance(r, dict)]

    # Resolve target names in one query (runs keep working if a target was
    # deleted — company_name is simply null then).
    names: dict[str, str] = {}
    target_ids = sorted({str(r["target_id"]) for r in rows if r.get("target_id")})
    if target_ids:
        targets = (
            supabase.table("scrape_targets")
            .select("id, company_name")
            .in_("id", target_ids)
            .execute()
        )
        names = {
            str(t["id"]): t.get("company_name")
            for t in (targets.data or [])
            if isinstance(t, dict)
        }

    return ScrapeRunListResponse(
        runs=[
            ScrapeRunListItem(
                run_id=r["id"],
                target_id=str(r.get("target_id") or ""),
                target_type=r.get("target_type", "jobs"),
                status=r["status"],
                items_found=r.get("items_found", 0) or 0,
                new_inserted=r.get("new_inserted", 0) or 0,
                error=r.get("error"),
                started_at=r["started_at"],
                finished_at=r.get("finished_at"),
                company_name=names.get(str(r.get("target_id") or "")),
            )
            for r in rows
        ]
    )
