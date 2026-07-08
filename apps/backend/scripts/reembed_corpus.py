#!/usr/bin/env python3
"""Re-embed all active jobs + all CVs with the current embedding config.

Activation step for the structured-embedding upgrade (#10): after
STRUCTURED_EMBEDDING_INPUT is on and the backend is deployed, run this once to
re-embed the corpus so every job carries its required skills + location and both
sides get the asymmetric taskType (RETRIEVAL_DOCUMENT / RETRIEVAL_QUERY). Same
logic as POST /admin/re-embed but runnable without a superadmin token — it uses
the service-role client directly. Idempotent overwrite, safe to re-run.

Run inside the backend container::

    docker exec zedcv-backend python scripts/reembed_corpus.py

Requires SUPABASE_URL, SUPABASE_KEY (or SUPABASE_SERVICE_KEY), GEMINI_API_KEY.
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

os.environ.setdefault("SUPABASE_KEY", os.environ.get("SUPABASE_SERVICE_KEY", ""))
os.environ.setdefault("JWT_SECRET", "unused-by-reembed-script")

from supabase import create_client  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.services.embedding import generate_embedding  # noqa: E402
from app.services.embedding_inputs import (  # noqa: E402
    build_cv_embedding_text,
    build_job_embedding_text,
    cv_task_type,
    job_task_type,
)


async def reembed_jobs(supabase, structured: bool) -> tuple[int, int]:
    rows = (
        supabase.table("jobs")
        .select("id, title, company, description, location")
        .eq("is_active", True)
        .execute()
    )
    job_rows = rows.data or []
    skills_by_job: dict[str, list[str]] = {}
    if structured and job_rows:
        js = (
            supabase.table("job_skills")
            .select("job_id, skills(name)")
            .in_("job_id", [r["id"] for r in job_rows])
            .eq("is_required", True)
            .execute()
        )
        for r in (js.data or []):
            name = (r.get("skills") or {}).get("name")
            if name:
                skills_by_job.setdefault(r["job_id"], []).append(name)
    ok = err = 0
    for row in job_rows:
        try:
            text = build_job_embedding_text(
                title=row["title"],
                company=row.get("company"),
                description=row.get("description"),
                skills=skills_by_job.get(row["id"]),
                location=row.get("location"),
            )
            emb = await generate_embedding(text, task_type=job_task_type())
            supabase.table("jobs").update({"embedding": emb}).eq("id", row["id"]).execute()
            ok += 1
        except Exception as exc:  # noqa: BLE001 - record and continue
            err += 1
            print(f"  job {row.get('id')}: {type(exc).__name__}: {exc}")
    return ok, err


async def reembed_cvs(supabase) -> tuple[int, int]:
    rows = supabase.table("cvs").select("id, raw_text").execute()
    ok = err = 0
    for row in (rows.data or []):
        try:
            text = build_cv_embedding_text(row.get("raw_text"))
            if not text.strip():
                continue
            emb = await generate_embedding(text, task_type=cv_task_type())
            supabase.table("cvs").update({"embedding": emb}).eq("id", row["id"]).execute()
            ok += 1
        except Exception as exc:  # noqa: BLE001 - record and continue
            err += 1
            print(f"  cv {row.get('id')}: {type(exc).__name__}: {exc}")
    return ok, err


async def main() -> None:
    settings = get_settings()
    supabase = create_client(settings.supabase_url, settings.supabase_key)
    structured = settings.structured_embedding_input
    print(
        f"structured_embedding_input={structured} "
        f"taskType={'ON (RETRIEVAL_DOCUMENT/QUERY)' if structured else 'OFF'}"
    )
    j_ok, j_err = await reembed_jobs(supabase, structured)
    print(f"jobs re-embedded: {j_ok} ok, {j_err} errors")
    c_ok, c_err = await reembed_cvs(supabase)
    print(f"cvs  re-embedded: {c_ok} ok, {c_err} errors")
    print("Done. Notify the assistant so it can measure the new similarity "
          "distribution and retune the semantic ramp.")


if __name__ == "__main__":
    asyncio.run(main())
