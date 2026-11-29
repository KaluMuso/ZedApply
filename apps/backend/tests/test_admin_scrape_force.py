"""Force scrape: background run + status polling (scrape_target_runs)."""
from unittest.mock import AsyncMock, patch

import pytest

from tests.conftest import FakeSupabaseQuery
from tests.test_track4b import MemorySupabase

ADMIN_HEADERS = {"INGEST_API_KEY": "test-ingest-key"}


@pytest.fixture(autouse=True)
def override_require_admin():
    from main import app
    from app.core.deps import require_admin

    app.dependency_overrides[require_admin] = lambda: {
        "id": "admin-id",
        "role": "admin",
    }
    yield
    app.dependency_overrides.pop(require_admin, None)

TARGET = {
    "id": "target-1",
    "company_name": "Bank of Zambia",
    "url": "https://boz.zm/careers",
    "target_type": "jobs",
    "is_active": True,
}


class TestForceScrapeEndpoint:
    def test_unknown_target_returns_404(self, client, fake_supabase):
        fake_supabase.set_table("scrape_targets", FakeSupabaseQuery(data=[]))
        resp = client.post(
            "/api/v1/admin/scrape-targets/force",
            headers=ADMIN_HEADERS,
            json={"id": "nope"},
        )
        assert resp.status_code == 404

    @patch(
        "app.api.v1.admin_scrape.run_force_scrape",
        new_callable=AsyncMock,
    )
    def test_start_returns_run_id_and_schedules_background_run(
        self, mock_run, client, fake_supabase
    ):
        fake_supabase.set_table("scrape_targets", FakeSupabaseQuery(data=[TARGET]))
        fake_supabase.set_table("scrape_target_runs", FakeSupabaseQuery())

        resp = client.post(
            "/api/v1/admin/scrape-targets/force",
            headers=ADMIN_HEADERS,
            json={"id": "target-1"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "started"
        assert body["company_name"] == "Bank of Zambia"
        assert body["run_id"]
        mock_run.assert_awaited_once()

    def test_status_endpoint_returns_run_row(self, client, fake_supabase):
        fake_supabase.set_table(
            "scrape_target_runs",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "run-1",
                        "target_id": "target-1",
                        "target_type": "jobs",
                        "status": "complete",
                        "items_found": 7,
                        "new_inserted": 4,
                        "error": None,
                        "started_at": "2026-07-03T10:00:00+00:00",
                        "finished_at": "2026-07-03T10:01:00+00:00",
                    }
                ]
            ),
        )
        resp = client.get(
            "/api/v1/admin/scrape-targets/force/run-1", headers=ADMIN_HEADERS
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "complete"
        assert body["items_found"] == 7
        assert body["new_inserted"] == 4

    def test_status_unknown_run_returns_404(self, client, fake_supabase):
        fake_supabase.set_table("scrape_target_runs", FakeSupabaseQuery(data=[]))
        resp = client.get(
            "/api/v1/admin/scrape-targets/force/ghost", headers=ADMIN_HEADERS
        )
        assert resp.status_code == 404


class TestRunForceScrape:
    @pytest.mark.asyncio
    async def test_successful_run_stamps_target_and_completes(self):
        from app.services.force_scrape import run_force_scrape

        supabase = MemorySupabase(
            {
                "scrape_targets": [dict(TARGET)],
                "scrape_target_runs": [
                    {"id": "run-1", "target_id": "target-1", "status": "running"}
                ],
                "jobs": [],
            }
        )
        items = [
            {"title": "Analyst", "apply_url": "/jobs/analyst", "location": "Lusaka"},
            {"title": "", "apply_url": "https://x.zm/a"},  # skipped: no title
        ]
        with patch(
            "app.services.target_scraper.fetch_and_extract_jobs",
            new_callable=AsyncMock,
            return_value=items,
        ), patch(
            "app.services.target_job_ingest.generate_embedding",
            new_callable=AsyncMock,
            return_value=[0.0] * 768,
        ), patch(
            "app.services.deep_enrich.schedule_post_ingest_deep_enrich",
            new_callable=AsyncMock,
        ) as mock_enrich:
            await run_force_scrape(supabase, "run-1", dict(TARGET))
        mock_enrich.assert_awaited_once()

        run = supabase.rows("scrape_target_runs")[0]
        assert run["status"] == "complete"
        assert run["items_found"] == 2
        assert run["new_inserted"] == 1
        assert run["finished_at"]
        # last_scraped_at claimed at start
        assert supabase.rows("scrape_targets")[0]["last_scraped_at"]
        # relative apply_url resolved against the target origin
        job = supabase.rows("jobs")[0]
        assert job["source_url"] == "https://boz.zm/jobs/analyst"
        # same quality path as board jobs: listing link is the apply path,
        # a default deadline is set and the job is tied to its target
        assert job["apply_url"] == "https://boz.zm/jobs/analyst"
        assert job["apply_source"] == "source_fallback"
        assert job["closing_date"]
        assert job["scrape_target_id"] == "target-1"
        # run counters recorded for the yield / dead-target stats
        tgt = supabase.rows("scrape_targets")[0]
        assert tgt["last_items_found"] == 2 and tgt["last_new_inserted"] == 1
        assert tgt["consecutive_empty_runs"] == 0

    @pytest.mark.asyncio
    async def test_scrape_exception_marks_run_failed(self):
        from app.services.force_scrape import run_force_scrape

        supabase = MemorySupabase(
            {
                "scrape_targets": [dict(TARGET)],
                "scrape_target_runs": [
                    {"id": "run-1", "target_id": "target-1", "status": "running"}
                ],
            }
        )
        with patch(
            "app.services.target_scraper.fetch_and_extract_jobs",
            new_callable=AsyncMock,
            side_effect=RuntimeError("playwright timeout"),
        ):
            await run_force_scrape(supabase, "run-1", dict(TARGET))

        run = supabase.rows("scrape_target_runs")[0]
        assert run["status"] == "failed"
        assert "playwright timeout" in (run["error"] or "")
        assert run["finished_at"]

    @pytest.mark.asyncio
    async def test_duplicate_job_not_reinserted(self):
        from app.services.force_scrape import run_force_scrape

        supabase = MemorySupabase(
            {
                "scrape_targets": [dict(TARGET)],
                "scrape_target_runs": [
                    {"id": "run-1", "target_id": "target-1", "status": "running"}
                ],
                "jobs": [
                    {
                        "id": "existing",
                        "title": "Analyst",
                        "company": "Bank of Zambia",
                        "source_url": "https://boz.zm/jobs/analyst",
                    }
                ],
            }
        )
        with patch(
            "app.services.target_scraper.fetch_and_extract_jobs",
            new_callable=AsyncMock,
            return_value=[
                {"title": "Analyst", "apply_url": "https://boz.zm/jobs/analyst"}
            ],
        ), patch(
            "app.services.target_job_ingest.generate_embedding",
            new_callable=AsyncMock,
            return_value=[0.0] * 768,
        ):
            await run_force_scrape(supabase, "run-1", dict(TARGET))

        run = supabase.rows("scrape_target_runs")[0]
        assert run["status"] == "complete"
        assert run["new_inserted"] == 0
        assert len(supabase.rows("jobs")) == 1


class TestListScrapeRuns:
    def test_returns_runs_with_target_names(self, client, fake_supabase):
        fake_supabase.set_table(
            "scrape_target_runs",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": "run-2",
                        "target_id": "target-1",
                        "target_type": "jobs",
                        "status": "complete",
                        "items_found": 5,
                        "new_inserted": 2,
                        "error": None,
                        "started_at": "2026-07-04T09:00:00+00:00",
                        "finished_at": "2026-07-04T09:01:00+00:00",
                    },
                    {
                        "id": "run-1",
                        "target_id": "target-1",
                        "target_type": "jobs",
                        "status": "failed",
                        "items_found": 0,
                        "new_inserted": 0,
                        "error": "playwright timeout",
                        "started_at": "2026-07-04T08:00:00+00:00",
                        "finished_at": "2026-07-04T08:01:00+00:00",
                    },
                ]
            ),
        )
        fake_supabase.set_table("scrape_targets", FakeSupabaseQuery(data=[TARGET]))

        resp = client.get("/api/v1/admin/scrape-targets/runs", headers=ADMIN_HEADERS)
        assert resp.status_code == 200
        runs = resp.json()["runs"]
        assert len(runs) == 2
        assert runs[0]["company_name"] == "Bank of Zambia"
        assert runs[1]["error"] == "playwright timeout"

    def test_empty_history(self, client, fake_supabase):
        fake_supabase.set_table("scrape_target_runs", FakeSupabaseQuery(data=[]))
        resp = client.get("/api/v1/admin/scrape-targets/runs", headers=ADMIN_HEADERS)
        assert resp.status_code == 200
        assert resp.json()["runs"] == []
