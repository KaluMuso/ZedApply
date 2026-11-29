import pytest
from httpx import AsyncClient
from unittest.mock import patch, MagicMock
from tests.conftest import FakeSupabaseQuery

def _wire_admin_user(fake_supabase):
    fake_supabase.set_table(
        "users", 
        FakeSupabaseQuery(data=[{"id": "admin-user-id", "role": "admin", "phone": "+260970000011"}])
    )

@pytest.mark.asyncio
async def test_ingest_url_success(client: AsyncClient, admin_headers: dict, fake_supabase):
    _wire_admin_user(fake_supabase)
    with patch("app.services.deep_enrich.fetch_source_page") as mock_fetch, \
         patch("app.services.job_extractor.extract_job_from_message") as mock_extract, \
         patch("app.api.v1.jobs._is_foreign_job", return_value=False), \
         patch("app.api.v1.jobs._ingest_one_job") as mock_ingest:
        
        mock_fetch.return_value = (200, "<html><body>" + "Some long job description here. " * 10 + "</body></html>")
        
        mock_extracted = MagicMock()
        mock_extracted.title = "Software Engineer"
        mock_extracted.company = "Tech Corp"
        mock_extracted.location = "Lusaka"
        mock_extracted.description = "We are looking for a software engineer."
        mock_extracted.apply_url = "https://techcorp.com/apply"
        mock_extracted.apply_email = None
        mock_extracted.closing_date = None
        mock_extracted.skills_required = ["Python"]
        mock_extracted.employment_type = "full_time"
        mock_extracted.work_arrangement = "remote"
        mock_extracted.benefits = []
        mock_extracted.application_instructions = None
        mock_extracted.tools_tech_stack = []
        mock_extracted.salary_text = None
        mock_extract.return_value = mock_extracted
        
        mock_ingest.return_value = ("job-123", "OK")

        query_mock = MagicMock()
        query_mock.execute.side_effect = [
            MagicMock(data=[]),
            MagicMock(data=[{"id": "job-123"}])
        ]
        
        table_mock = MagicMock()
        table_mock.select.return_value.eq.return_value = query_mock
        table_mock.update.return_value.eq.return_value.execute.return_value = None
        
        original_table = fake_supabase.table
        def fake_table(name):
            if name == "jobs":
                return table_mock
            return original_table(name)
            
        with patch.object(fake_supabase, "table", side_effect=fake_table):
            resp = client.post(
                "/api/v1/admin/jobs/ingest-url",
                headers=admin_headers,
                json={"url": "https://techcorp.com/careers/123", "override_location": "Ndola"}
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "pending_review"
            assert data["job_id"] == "job-123"
            assert data["title"] == "Software Engineer"

@pytest.mark.asyncio
async def test_ingest_url_duplicate(client: AsyncClient, admin_headers: dict, fake_supabase):
    _wire_admin_user(fake_supabase)
    fake_supabase.set_table("jobs", FakeSupabaseQuery(data=[{"id": "job-456"}]))
    resp = client.post(
        "/api/v1/admin/jobs/ingest-url",
        headers=admin_headers,
        json={"url": "https://techcorp.com/careers/123"}
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "job-456"

@pytest.mark.asyncio
async def test_ingest_url_fetch_failed(client: AsyncClient, admin_headers: dict, fake_supabase):
    _wire_admin_user(fake_supabase)
    fake_supabase.set_table("jobs", FakeSupabaseQuery(data=[]))
    with patch("app.services.deep_enrich.fetch_source_page", side_effect=Exception("Timeout")):
        resp = client.post(
            "/api/v1/admin/jobs/ingest-url",
            headers=admin_headers,
            json={"url": "https://techcorp.com/careers/123"}
        )
        assert resp.status_code == 502
        assert "Timeout" in resp.json()["detail"]

@pytest.mark.asyncio
async def test_ingest_url_foreign_country(client: AsyncClient, admin_headers: dict, fake_supabase):
    _wire_admin_user(fake_supabase)
    with patch("app.services.deep_enrich.fetch_source_page") as mock_fetch, \
         patch("app.services.job_extractor.extract_job_from_message") as mock_extract, \
         patch("app.api.v1.jobs._is_foreign_job", return_value=True):
        
        fake_supabase.set_table("jobs", FakeSupabaseQuery(data=[]))
        mock_fetch.return_value = (200, "<html><body>" + "Tanzania job " * 10 + "</body></html>")
        
        mock_extracted = MagicMock()
        mock_extracted.title = "Software Engineer"
        mock_extracted.company = "Tech Corp Tanzania"
        mock_extracted.location = "Dar es Salaam"
        mock_extract.return_value = mock_extracted

        resp = client.post(
            "/api/v1/admin/jobs/ingest-url",
            headers=admin_headers,
            json={"url": "https://techcorp.com/careers/123"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "excluded_foreign_country"
        assert "Excluded" in data["extraction_warnings"][0]

@pytest.mark.asyncio
async def test_ingest_url_empty_title(client: AsyncClient, admin_headers: dict, fake_supabase):
    _wire_admin_user(fake_supabase)
    with patch("app.services.deep_enrich.fetch_source_page") as mock_fetch, \
         patch("app.services.job_extractor.extract_job_from_message") as mock_extract:
        
        fake_supabase.set_table("jobs", FakeSupabaseQuery(data=[]))
        mock_fetch.return_value = (200, "<html><body>" + "Tanzania job " * 10 + "</body></html>")
        
        mock_extracted = MagicMock()
        mock_extracted.title = ""
        mock_extract.return_value = mock_extracted

        resp = client.post(
            "/api/v1/admin/jobs/ingest-url",
            headers=admin_headers,
            json={"url": "https://techcorp.com/careers/123"}
        )
        assert resp.status_code == 422
        assert "job title" in resp.json()["detail"]
