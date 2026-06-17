import pytest
from unittest.mock import patch

@pytest.fixture
def mock_ingest_deps():
    from unittest.mock import patch
    with patch("app.api.v1.admin_tenders.download_pdf") as mock_download, \
         patch("app.api.v1.admin_tenders.extract_text") as mock_extract_text, \
         patch("app.api.v1.admin_tenders.extract_tenders_via_llm") as mock_llm, \
         patch("app.api.v1.admin_tenders.upload_to_tender_docs") as mock_upload:
         
        mock_download.return_value = b"fake_pdf_bytes"
        mock_extract_text.return_value = "fake text"
        mock_upload.return_value = "tender-docs/fake-id/document.pdf"
        
        yield {
            "download": mock_download,
            "extract_text": mock_extract_text,
            "llm": mock_llm,
            "upload": mock_upload
        }

@pytest.fixture(autouse=True)
def override_require_admin():
    from main import app
    from app.core.deps import require_admin
    app.dependency_overrides[require_admin] = lambda: {"id": "admin-id", "role": "admin"}
    yield
    app.dependency_overrides.pop(require_admin, None)

def test_admin_tenders_ingest_pdf_happy_path(client, mock_ingest_deps, admin_headers):
    # Happy path: 1 PDF -> 1 insert
    # extract_tenders_via_llm is async now in the code, but if we mock it we might need AsyncMock.
    from unittest.mock import AsyncMock
    mock_ingest_deps["llm"] = AsyncMock(return_value=[
        {
            "title": "Single Tender", 
            "procuring_entity": "TEST", 
            "closing_date": "2026-12-31", 
            "province": "Lusaka",
            "reference_number": "REF-001"
        }
    ])
    # The view calls `await extract_tenders_via_llm` so it must be awaited!
    # Mock download_pdf which is also async!
    mock_ingest_deps["download"] = AsyncMock(return_value=b"fake")
    
    # Let's override the yielded mocks with AsyncMocks
    with patch("app.api.v1.admin_tenders.download_pdf", new_callable=AsyncMock) as mock_download, \
         patch("app.api.v1.admin_tenders.extract_tenders_via_llm", new_callable=AsyncMock) as mock_llm, \
         patch("app.api.v1.admin_tenders.extract_text") as mock_extract_text, \
         patch("app.api.v1.admin_tenders.upload_to_tender_docs") as mock_upload, \
         patch("app.api.v1.admin_tenders._upsert_tender") as mock_upsert:
         
        mock_download.return_value = b"fake_pdf_bytes"
        mock_extract_text.return_value = "fake text"
        mock_upload.return_value = "tender-docs/fake-id/document.pdf"
        mock_upsert.return_value = "inserted"
        
        mock_llm.return_value = [
            {
                "title": "Single Tender", 
                "procuring_entity": "TEST", 
                "closing_date": "2026-12-31", 
                "province": "Lusaka",
                "reference_number": "REF-001"
            }
        ]
        
        resp = client.post(
            "/api/v1/admin/tenders/ingest-pdf",
            json={"pdf_url": "https://example.com/test.pdf"},
            headers=admin_headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["inserted"] == 1

def test_admin_tenders_ingest_pdf_multi(client, admin_headers):
    # Multi-tender PDF -> N inserts
    from unittest.mock import AsyncMock
    with patch("app.api.v1.admin_tenders.download_pdf", new_callable=AsyncMock) as mock_download, \
         patch("app.api.v1.admin_tenders.extract_tenders_via_llm", new_callable=AsyncMock) as mock_llm, \
         patch("app.api.v1.admin_tenders.extract_text") as mock_extract_text, \
         patch("app.api.v1.admin_tenders.upload_to_tender_docs") as mock_upload, \
         patch("app.api.v1.admin_tenders._upsert_tender") as mock_upsert:
         
        mock_download.return_value = b"fake_pdf_bytes"
        mock_extract_text.return_value = "fake text"
        mock_upload.return_value = "tender-docs/fake-id/document.pdf"
        mock_upsert.return_value = "inserted"
        
        mock_llm.return_value = [
            {"title": "Tender 1", "procuring_entity": "TEST", "closing_date": "2026-12-31", "province": "Lusaka"},
            {"title": "Tender 2", "procuring_entity": "TEST", "closing_date": "2026-12-31", "province": "Lusaka"},
        ]
        
        resp = client.post(
            "/api/v1/admin/tenders/ingest-pdf",
            json={"pdf_url": "https://example.com/multi.pdf"},
            headers=admin_headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["inserted"] == 2

def test_admin_tenders_ingest_pdf_duplicate(client, admin_headers):
    from unittest.mock import AsyncMock
    with patch("app.api.v1.admin_tenders.download_pdf", new_callable=AsyncMock) as mock_download, \
         patch("app.api.v1.admin_tenders.extract_tenders_via_llm", new_callable=AsyncMock) as mock_llm, \
         patch("app.api.v1.admin_tenders.extract_text") as mock_extract_text, \
         patch("app.api.v1.admin_tenders.upload_to_tender_docs") as mock_upload, \
         patch("app.api.v1.admin_tenders._upsert_tender") as mock_upsert:
         
        mock_download.return_value = b"fake_pdf_bytes"
        mock_extract_text.return_value = "fake text"
        mock_upload.return_value = "tender-docs/fake-id/document.pdf"
        mock_upsert.return_value = "updated"
        
        mock_llm.return_value = [
            {"title": "Tender 1", "procuring_entity": "TEST", "closing_date": "2026-12-31", "province": "Lusaka"},
        ]
        
        resp = client.post(
            "/api/v1/admin/tenders/ingest-pdf",
            json={"pdf_url": "https://example.com/multi.pdf"},
            headers=admin_headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["inserted"] == 0
        assert data["updated"] == 1

def test_admin_tenders_ingest_pdf_empty(client, admin_headers):
    from unittest.mock import AsyncMock
    with patch("app.api.v1.admin_tenders.download_pdf", new_callable=AsyncMock) as mock_download, \
         patch("app.api.v1.admin_tenders.extract_tenders_via_llm", new_callable=AsyncMock) as mock_llm, \
         patch("app.api.v1.admin_tenders.extract_text") as mock_extract_text:
         
        mock_download.return_value = b"fake_pdf_bytes"
        mock_extract_text.return_value = "fake text"
        mock_llm.return_value = []
        
        resp = client.post(
            "/api/v1/admin/tenders/ingest-pdf",
            json={"pdf_url": "https://example.com/empty.pdf"},
            headers=admin_headers
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["inserted"] == 0
        assert "No tenders found in PDF" in data["errors"][0]
