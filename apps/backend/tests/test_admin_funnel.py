"""F3: GET /admin/funnel aggregates the activation funnel.

registered (users.created_at) ΓåÆ signup_completed ΓåÆ cv_uploaded ΓåÆ first_match_shown ΓåÆ apply_click
(analytics_events). The FakeSupabaseQuery doesn't filter on .eq(), so each
event read returns the same rows here ΓÇö we assert the wiring and shape, not
per-event filtering (covered implicitly by the live query in prod).
"""

from __future__ import annotations

from tests.conftest import FakeSupabaseQuery


def test_funnel_requires_auth(client):
    resp = client.get("/api/v1/admin/funnel")
    assert resp.status_code in (401, 403)


def test_funnel_returns_steps(client, admin_headers, fake_supabase):
    # Same "users" mock serves get_current_user (role) and the registered
    # count; data[0] gives the superadmin row, count gives registered.
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(
            data=[{"id": "admin-user-id", "phone": "+260971111111", "role": "superadmin"}],
            count=30,
        ),
    )
    fake_supabase.set_table(
        "analytics_events",
        FakeSupabaseQuery(
            data=[
                {"user_id": "u1"},
                {"user_id": "u2"},
                {"user_id": "u2"},
            ]
        ),
    )

    resp = client.get("/api/v1/admin/funnel?days=14", headers=admin_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["days"] == 14
    assert "since" in body
    steps = body["steps"]
    assert [s["step"] for s in steps] == [
        "registered",
        "signup_completed",
        "cv_uploaded",
        "first_match_shown",
        "apply_click",
    ]
    assert steps[0]["users"] == 30
    assert steps[0]["conversion_from_prev"] is None
    # Event steps dedupe users (u1, u2) -> 2 distinct, 3 raw events.
    assert steps[1]["users"] == 2
    assert steps[1]["events"] == 3
    # conversion = 2/30, rounded to 4 decimals by the endpoint.
    assert steps[1]["conversion_from_prev"] == round(2 / 30, 4)