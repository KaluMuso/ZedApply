"""F1: /cv/upload returns top matches inline for the immediate reveal.

The upload endpoint now runs matching synchronously and returns a compact
`top_matches` preview list so the activation "wow" moment happens on the
upload screen. Matching is mocked here — we assert the call site wires the
synchronous match + fetch into the response shape, and that an inline
failure degrades gracefully (empty list, status still 200).
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from tests.conftest import FakeSupabaseQuery


def _mime_for_pdf(_bytes):
    return "application/pdf"


_LONG_CV = (
    "Mwila Banda — backend engineer with five years building Python and "
    "FastAPI services. Shipped production systems across Lusaka fintechs."
)


@patch("app.api.v1.cv._sniff_mime", side_effect=_mime_for_pdf)
@patch("app.api.v1.cv.resolve_skill_ids", new_callable=AsyncMock)
@patch("app.api.v1.cv.generate_embedding", new_callable=AsyncMock)
@patch("app.api.v1.cv.parse_cv_with_llm", new_callable=AsyncMock)
@patch("app.api.v1.cv.extract_text_from_file", new_callable=AsyncMock)
@patch("app.services.matching.fetch_delivered_match_rows", new_callable=AsyncMock)
@patch("app.services.batch_matching.run_on_demand_match_for_user", new_callable=AsyncMock)
def test_upload_returns_top_matches_inline(
    mock_match,
    mock_fetch,
    mock_extract,
    mock_parse,
    mock_embed,
    mock_resolve,
    mock_sniff,
    client,
    auth_headers,
    fake_supabase,
):
    mock_resolve.return_value = ["sk-1"]
    mock_extract.return_value = _LONG_CV
    mock_parse.return_value = {
        "skills": ["python"],
        "experience_summary": "5 years backend",
        "confidence": 0.85,
    }
    mock_embed.return_value = [0.1] * 768
    mock_match.return_value = ("batch-1", 2)
    mock_fetch.return_value = [
        {
            "id": "m1",
            "job_id": "j1",
            "score": 92,
            "matched_skills": ["python", "fastapi", "sql", "docker", "aws"],
            "jobs": {"title": "Backend Engineer", "company": "MTN", "location": "Lusaka"},
        },
        {
            "id": "m2",
            "job_id": "j2",
            "score": 85,
            "matched_skills": ["sql"],
            "jobs": {"title": "Data Analyst", "company": "ZANACO", "location": "Lusaka"},
        },
    ]

    fake_supabase.set_table(
        "cvs",
        FakeSupabaseQuery(
            data=[{"id": "cv-100", "user_id": "test-user-id", "file_url": "x.pdf"}]
        ),
    )

    resp = client.post(
        "/api/v1/cv/upload",
        headers=auth_headers,
        files={"file": ("resume.pdf", b"fake-pdf-content", "application/pdf")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    mock_match.assert_awaited_once()
    assert "top_matches" in body
    tm = body["top_matches"]
    assert len(tm) == 2
    assert tm[0]["match_id"] == "m1"
    assert tm[0]["job_id"] == "j1"
    assert tm[0]["score"] == 92
    assert tm[0]["job_title"] == "Backend Engineer"
    assert tm[0]["company"] == "MTN"
    assert tm[0]["location"] == "Lusaka"
    # matched_skills capped at 4 in the preview.
    assert tm[0]["matched_skills"] == ["python", "fastapi", "sql", "docker"]


@patch("app.api.v1.cv._sniff_mime", side_effect=_mime_for_pdf)
@patch("app.api.v1.cv.resolve_skill_ids", new_callable=AsyncMock)
@patch("app.api.v1.cv.generate_embedding", new_callable=AsyncMock)
@patch("app.api.v1.cv.parse_cv_with_llm", new_callable=AsyncMock)
@patch("app.api.v1.cv.extract_text_from_file", new_callable=AsyncMock)
@patch("app.services.batch_matching.run_on_demand_match_for_user", new_callable=AsyncMock)
def test_upload_degrades_gracefully_when_inline_match_fails(
    mock_match,
    mock_extract,
    mock_parse,
    mock_embed,
    mock_resolve,
    mock_sniff,
    client,
    auth_headers,
    fake_supabase,
):
    """If synchronous matching raises, the upload still succeeds with an
    empty top_matches (matching falls back to the background task)."""
    mock_resolve.return_value = ["sk-1"]
    mock_extract.return_value = _LONG_CV
    mock_parse.return_value = {
        "skills": ["python"],
        "experience_summary": "5 years backend",
        "confidence": 0.85,
    }
    mock_embed.return_value = [0.1] * 768
    mock_match.side_effect = RuntimeError("RPC down")

    fake_supabase.set_table(
        "cvs",
        FakeSupabaseQuery(
            data=[{"id": "cv-101", "user_id": "test-user-id", "file_url": "x.pdf"}]
        ),
    )

    resp = client.post(
        "/api/v1/cv/upload",
        headers=auth_headers,
        files={"file": ("resume.pdf", b"fake-pdf-content", "application/pdf")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body.get("top_matches") == []
    assert "cv_id" in body
