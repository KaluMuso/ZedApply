"""Tests for GET /universities."""
from tests.conftest import FakeSupabaseQuery


def test_list_universities_returns_active_rows(client, fake_supabase):
    fake_supabase.set_table(
        "universities",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "uni-1",
                    "name": "University of Zambia",
                    "slug": "university-of-zambia",
                    "short_name": "UNZA",
                    "type": "public",
                    "province": "Lusaka",
                    "city": "Lusaka",
                    "website": None,
                }
            ],
            count=1,
        ),
    )
    resp = client.get("/api/v1/universities?q=unza")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["items"]) == 1
    assert body["items"][0]["short_name"] == "UNZA"
