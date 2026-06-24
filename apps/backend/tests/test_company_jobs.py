"""GET /companies/{slug}/jobs — open vs closed split for the company page."""
from tests.conftest import FakeSupabaseQuery


class VisibilityFilteringJobsQuery(FakeSupabaseQuery):
    """jobs_user_facing mock that honours .in_('visibility_status', [...]).

    The endpoint issues two queries (one for ['open'], one for the closed
    feed statuses); the default fake ignores filters and would return the
    same rows for both. This subclass applies the visibility_status filter
    so the test can assert the open/closed split.
    """

    def __init__(self, data=None, count=None):
        super().__init__(data, count)
        self._all = list(data or [])
        self._visibility: list[str] | None = None

    def in_(self, *args, **kwargs):
        if len(args) == 2 and args[0] == "visibility_status":
            self._visibility = list(args[1])
        return self

    def execute(self):
        rows = list(self._all)
        if self._visibility is not None:
            rows = [r for r in rows if r.get("visibility_status") in self._visibility]
        self._visibility = None
        self._data = rows
        return super().execute()


def _seed(fake_supabase):
    fake_supabase.set_table(
        "companies",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "comp-uuid",
                    "name": "Kalu Inc",
                    "slug": "kalu-inc",
                    "industry": "Tech",
                    "provinces": ["Lusaka"],
                    "districts": [],
                    "employee_count_band": "small",
                    "is_active": True,
                }
            ]
        ),
    )
    fake_supabase.set_table(
        "jobs_user_facing",
        VisibilityFilteringJobsQuery(
            data=[
                {
                    "id": "job-open",
                    "title": "Software Engineer",
                    "company": "Kalu Inc",
                    "company_id": "comp-uuid",
                    "companies": {"slug": "kalu-inc"},
                    "description": "Open role",
                    "posted_at": "2026-06-10T00:00:00Z",
                    "source": "manual",
                    "is_review_required": False,
                    "visibility_status": "open",
                    "is_active": True,
                },
                {
                    "id": "job-closed",
                    "title": "Old Analyst",
                    "company": "Kalu Inc",
                    "company_id": "comp-uuid",
                    "companies": {"slug": "kalu-inc"},
                    "description": "Closed role",
                    "posted_at": "2026-01-01T00:00:00Z",
                    "source": "manual",
                    "is_review_required": False,
                    "visibility_status": "archived",
                    "is_active": False,
                },
            ]
        ),
    )
    fake_supabase.set_table("job_skills", FakeSupabaseQuery(data=[]))


class TestCompanyJobs:
    def test_splits_open_and_closed(self, client, fake_supabase):
        _seed(fake_supabase)
        resp = client.get("/api/v1/companies/kalu-inc/jobs")
        assert resp.status_code == 200
        body = resp.json()

        assert body["company"]["slug"] == "kalu-inc"
        assert body["open_count"] == 1
        assert body["closed_count"] == 1

        assert [j["id"] for j in body["open_jobs"]] == ["job-open"]
        assert [j["id"] for j in body["closed_jobs"]] == ["job-closed"]
        # company_slug flattened from the embedded companies(slug) join.
        assert body["open_jobs"][0]["company_slug"] == "kalu-inc"

    def test_unknown_company_returns_404(self, client, fake_supabase):
        fake_supabase.set_table("companies", FakeSupabaseQuery(data=[]))
        resp = client.get("/api/v1/companies/does-not-exist/jobs")
        assert resp.status_code == 404
