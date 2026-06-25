"""Tests for saved search CRUD."""
from tests.conftest import FakeSupabaseQuery


class TestSavedSearches:
    def test_create_and_list_saved_search(self, client, auth_headers, fake_supabase):
        table = FakeSupabaseQuery(data=[])
        fake_supabase.set_table("saved_searches", table)

        create = client.post(
            "/api/v1/users/me/saved-searches",
            headers=auth_headers,
            json={
                "name": "Lusaka finance",
                "filters": {"location": "Lusaka", "skills": ["finance"]},
            },
        )
        assert create.status_code == 201
        body = create.json()
        assert body["name"] == "Lusaka finance"
        assert body["filters"]["location"] == "Lusaka"

        fake_supabase.set_table(
            "saved_searches",
            FakeSupabaseQuery(
                data=[
                    {
                        "id": body["id"],
                        "name": body["name"],
                        "filters": body["filters"],
                        "created_at": body["created_at"],
                        "updated_at": body["updated_at"],
                    }
                ]
            ),
        )
        listed = client.get("/api/v1/users/me/saved-searches", headers=auth_headers)
        assert listed.status_code == 200
        assert len(listed.json()["items"]) == 1

    def test_saved_searches_require_auth(self, client):
        resp = client.get("/api/v1/users/me/saved-searches")
        assert resp.status_code in (401, 403)
