"""Growth automation router is mounted and collision-free (round 4).

The router was imported-but-unmounted for weeks, which 404'd seven n8n
growth/content workflows. These tests pin the mount and the /insights
dedup (admin_growth owns it) so a refactor can't silently regress either.
"""
from main import app

GROWTH_CRON_PATHS = [
    "/api/v1/admin/growth/behavioral-v2",
    "/api/v1/admin/growth/behavioral-publish",
    "/api/v1/admin/growth/channel-publish-job/{job_id}",
    "/api/v1/admin/growth/deadline-reminders",
    "/api/v1/admin/growth/weekly-growth-loop",
    "/api/v1/admin/growth/weekly-referral-broadcast",
    "/api/v1/admin/growth/retention-nudges",
    "/api/v1/admin/growth/content-factory",
    "/api/v1/admin/growth/content-repost-channel",
    "/api/v1/admin/growth/metrics",
]


def _app_paths() -> list[str]:
    return [getattr(r, "path", "") for r in app.routes]


def test_growth_automation_routes_are_mounted():
    paths = _app_paths()
    for path in GROWTH_CRON_PATHS:
        assert path in paths, f"growth route not mounted: {path}"


def test_growth_insights_declared_exactly_once():
    paths = _app_paths()
    assert paths.count("/api/v1/admin/growth/insights") == 1
