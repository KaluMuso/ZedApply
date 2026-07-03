"""F3: GET /admin/funnel aggregates the activation funnel.

registered (users.created_at cohort) → signup_completed → cv_uploaded →
first_match_shown → apply_click (analytics_events, scoped to the cohort and
intersected with the previous stage so the funnel is monotonic by
construction). The FakeSupabaseQuery doesn't filter on .eq(), so each event
read returns the same rows here — we assert the wiring, cohort scoping, and
shape, not per-event filtering (covered implicitly by the live query in prod).
"""

from __future__ import annotations

from tests.conftest import FakeSupabaseQuery


def test_funnel_requires_auth(client):
    resp = client.get("/api/v1/admin/funnel")
    assert resp.status_code in (401, 403)


def test_funnel_returns_steps(client, admin_headers, fake_supabase):
    # Same "users" mock serves get_current_user (role, first row) and the
    # registration cohort read (all rows -> cohort ids).
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(
            data=[
                {"id": "admin-user-id", "phone": "+260971111111", "role": "superadmin"},
                {"id": "u1"},
                {"id": "u2"},
            ],
        ),
    )
    # u3 is event activity from OUTSIDE the registration cohort (an old
    # account): it must not count in any funnel stage.
    fake_supabase.set_table(
        "analytics_events",
        FakeSupabaseQuery(
            data=[
                {"user_id": "u1"},
                {"user_id": "u2"},
                {"user_id": "u2"},
                {"user_id": "u3"},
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
    assert steps[0]["users"] == 3
    assert steps[0]["conversion_from_prev"] is None
    # Event steps count only cohort users (u1, u2 — u3 is excluded) and only
    # their events (3 of the 4 rows).
    assert steps[1]["users"] == 2
    assert steps[1]["events"] == 3
    assert steps[1]["conversion_from_prev"] == round(2 / 3, 4)

    # Monotonicity: no later stage may exceed an earlier one.
    user_counts = [s["users"] for s in steps]
    assert all(a >= b for a, b in zip(user_counts, user_counts[1:]))
