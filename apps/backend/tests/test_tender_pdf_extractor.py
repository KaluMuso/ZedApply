import pytest
from unittest.mock import patch, MagicMock
from app.services.tender_pdf_extractor import extract_tenders_via_llm, extract_text, TenderPdfError

@pytest.fixture
def mock_generate_json():
    with patch("app.services.tender_pdf_extractor.generate_json") as mock:
        yield mock

@pytest.mark.asyncio
async def test_extract_tenders_via_llm_ncz(mock_generate_json):
    """Test NCZ raw-materials with 5 ref numbers."""
    # Mock the LLM to return 5 tenders
    mock_generate_json.return_value = {
        "tenders": [
            {"title": "Raw Materials 1", "procuring_entity": "NCZ", "reference_number": "NCZ/001"},
            {"title": "Raw Materials 2", "procuring_entity": "NCZ", "reference_number": "NCZ/002"},
            {"title": "Raw Materials 3", "procuring_entity": "NCZ", "reference_number": "NCZ/003"},
            {"title": "Raw Materials 4", "procuring_entity": "NCZ", "reference_number": "NCZ/004"},
            {"title": "Raw Materials 5", "procuring_entity": "NCZ", "reference_number": "NCZ/005"},
        ]
    }
    
    result = await extract_tenders_via_llm("Fake NCZ PDF text", "https://example.com/ncz.pdf")
    
    assert len(result) == 5
    assert result[0]["reference_number"] == "NCZ/001"
    
    # Verify the prompt structure
    call_args = mock_generate_json.call_args[1]
    prompt = call_args["prompt"]
    assert "https://example.com/ncz.pdf" in prompt
    assert "Fake NCZ PDF text" in prompt
    assert "CRITICAL INSTRUCTIONS:" in prompt

@pytest.mark.asyncio
async def test_extract_tenders_via_llm_zra(mock_generate_json):
    """Test ZRA HQ remodel with 1 ref number."""
    mock_generate_json.return_value = {
        "tenders": [
            {"title": "ZRA HQ Remodel", "procuring_entity": "ZRA", "reference_number": "ZRA/ORD/008/2022"}
        ]
    }
    
    result = await extract_tenders_via_llm("Fake ZRA PDF text", "https://example.com/zra.pdf")
    
    assert len(result) == 1
    assert result[0]["reference_number"] == "ZRA/ORD/008/2022"

def test_extract_text_pypdf_success():
    with patch("app.services.tender_pdf_extractor.PdfReader") as mock_reader:
        mock_page = MagicMock()
        mock_page.extract_text.return_value = "Extracted text via pypdf" * 10 # > 200 chars
        mock_reader.return_value.pages = [mock_page]
        
        text = extract_text(b"fake_pdf_bytes")
        assert "Extracted text via pypdf" in text

def test_extract_text_fallback_pdfminer():
    with patch("app.services.tender_pdf_extractor.PdfReader") as mock_reader, \
         patch("app.services.tender_pdf_extractor.pdfminer_extract_text") as mock_miner:
        
        mock_page = MagicMock()
        mock_page.extract_text.return_value = "Too short"
        mock_reader.return_value.pages = [mock_page]
        
        mock_miner.return_value = "Extracted text via pdfminer"
        
        text = extract_text(b"fake_pdf_bytes")
        assert text == "Extracted text via pdfminer"
        mock_miner.assert_called_once()
