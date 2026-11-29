"""F6: POST /intake/cv — inbound CV intake for the WhatsApp/email flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from tests.conftest import FakeSupabaseQuery
from app.api.v1.intake import normalize_zm_phone

INGEST_HEADERS = {"INGEST_API_KEY": "test-ingest-key"}


def test_normalize_zm_phone():
    assert normalize_zm_phone("260970000000") == "+260970000000"
    assert normalize_zm_phone("+260 97 000 0000") == "+260970000000"
    assert normalize_zm_phone("0970000000") == "+260970000000"
    assert normalize_zm_phone("970000000") == "+260970000000"
    assert normalize_zm_phone("123") == ""
    assert normalize_zm_phone(None) == ""


def test_intake_requires_auth(client):
    resp = client.post(
        "/api/v1/intake/cv",
        files={"file": ("cv.pdf", b"abc", "application/pdf")},
        data={"phone": "260970000000"},
    )
    assert resp.status_code in (401, 403)


def test_intake_no_contact(client):
    resp = client.post(
        "/api/v1/intake/cv",
        headers=INGEST_HEADERS,
        files={"file": ("cv.pdf", b"abc", "application/pdf")},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "no_contact"


def test_intake_not_registered(client, fake_supabase):
    fake_supabase.set_table("users", FakeSupabaseQuery(data=[]))
    resp = client.post(
        "/api/v1/intake/cv",
        headers=INGEST_HEADERS,
        files={"file": ("cv.pdf", b"abc", "application/pdf")},
        data={"phone": "260970000000"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "not_registered"


@patch("app.api.v1.intake.send_first_match_congrats", new_callable=AsyncMock)
@patch("app.api.v1.intake.ingest_cv_file", new_callable=AsyncMock)
@patch("app.api.v1.intake.send_cv_received_ack", new_callable=AsyncMock)
def test_intake_success_sends_ack_and_congrats(
    mock_ack, mock_ingest, mock_congrats, client, fake_supabase
):
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(
            data=[
                {
                    "id": "user-1",
                    "full_name": "Mwila Banda",
                    "phone": "+260970000000",
                    "whatsapp_number": None,
                    "whatsapp_verified": True,
                    "email": "mwila@example.com",
                }
            ]
        ),
    )
    mock_ingest.return_value = {
        "status": "matched",
        "cv_id": "cv-1",
        "parsed_skills": ["python"],
        "top_matches": [
            {"title": "Backend Engineer", "company": "MTN", "score": 92, "matched_skills": ["python"]},
            {"title": "Data Analyst", "company": "ZANACO", "score": 85, "matched_skills": ["sql"]},
        ],
    }
    mock_congrats.return_value = True

    resp = client.post(
        "/api/v1/intake/cv",
        headers=INGEST_HEADERS,
        files={"file": ("cv.pdf", b"fake-pdf", "application/pdf")},
        data={"phone": "260970000000"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "matched"
    assert body["cv_id"] == "cv-1"
    assert body["matches_found"] == 2
    assert body["congrats_sent"] is True
    assert body["ack_sent"] is True

    mock_ack.assert_awaited_once()
    mock_ingest.assert_awaited_once()
    mock_congrats.assert_awaited_once()
    # congrats forced + replies to the messaged number
    assert mock_congrats.await_args.kwargs.get("force") is True


@patch("app.api.v1.intake.send_first_match_congrats", new_callable=AsyncMock)
@patch("app.api.v1.intake.ingest_cv_file", new_callable=AsyncMock)
@patch("app.api.v1.intake.send_cv_received_ack", new_callable=AsyncMock)
def test_intake_busy_status_passthrough(
    mock_ack, mock_ingest, mock_congrats, client, fake_supabase
):
    fake_supabase.set_table(
        "users",
        FakeSupabaseQuery(
            data=[{"id": "user-1", "phone": "+260970000000", "whatsapp_verified": True}]
        ),
    )
    mock_ingest.return_value = {"status": "busy"}

    resp = client.post(
        "/api/v1/intake/cv",
        headers=INGEST_HEADERS,
        files={"file": ("cv.pdf", b"fake-pdf", "application/pdf")},
        data={"phone": "260970000000"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "busy"
    mock_congrats.assert_not_awaited()
