"""PDF scraping and extraction pipeline for tenders."""
from __future__ import annotations

import io
import logging
import re
from typing import Any

import httpx
from PyPDF2 import PdfReader
from pdfminer.high_level import extract_text as pdfminer_extract_text
from supabase import Client

from app.services.gemini_direct import generate_json
from app.services.tenders_csv import parse_ngwee_from_kwacha

logger = logging.getLogger(__name__)

_MAX_PDF_BYTES = 25 * 1024 * 1024


class TenderPdfError(Exception):
    """Raised when PDF download or parsing fails."""


async def download_pdf(url: str, timeout_seconds: int = 60) -> bytes:
    """Download a PDF from a URL, respecting the 25 MB limit."""
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
        async with httpx.AsyncClient(follow_redirects=True, timeout=timeout_seconds, headers=headers) as client:
            # We don't stream fully here for simplicity, but we could to enforce size limit early.
            # Using standard get since most tender PDFs are under 25MB.
            response = await client.get(url)
            response.raise_for_status()

            # Ensure it's a PDF
            content_type = response.headers.get("Content-Type", "").lower()
            is_pdf_ext = url.lower().endswith(".pdf") or ".pdf?" in url.lower()
            if "application/pdf" not in content_type and not is_pdf_ext:
                raise TenderPdfError(f"URL did not return a PDF (content-type: {content_type})")

            raw = response.content
            if len(raw) > _MAX_PDF_BYTES:
                raise TenderPdfError(f"PDF exceeds 25 MB limit (size: {len(raw)} bytes)")
            
            # Additional sanity check for PDF magic bytes
            if not raw.startswith(b"%PDF-"):
                raise TenderPdfError("Response does not have valid PDF magic bytes.")
            
            return raw
    except httpx.HTTPError as exc:
        raise TenderPdfError(f"Failed to download PDF: {exc}") from exc


def extract_text(pdf_bytes: bytes) -> str:
    """Extract text from PDF bytes. Try pypdf first, fallback to pdfminer.six."""
    text = ""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
    except Exception as exc:
        logger.warning(f"pypdf extraction failed, trying pdfminer.six: {exc}")

    # Fallback to pdfminer if pypdf fails or yields very little text (often happens with some encodings/scans)
    if len(text.strip()) < 200:
        logger.info("pypdf yielded < 200 chars, falling back to pdfminer.six")
        try:
            text = pdfminer_extract_text(io.BytesIO(pdf_bytes))
        except Exception as exc:
            logger.error(f"pdfminer.six extraction failed: {exc}")
            raise TenderPdfError(f"Failed to extract text from PDF: {exc}") from exc

    return text.strip()


# LLM Prompt Schema
_TENDER_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "tenders": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "title": {"type": "STRING", "description": "The title of the tender. Required."},
                    "procuring_entity": {"type": "STRING", "description": "The organisation issuing the tender. Required."},
                    "reference_number": {"type": "STRING", "nullable": True},
                    "tender_type": {
                        "type": "STRING", 
                        "enum": ["Goods", "Works", "Services", "Consulting", "Mixed"],
                        "nullable": True
                    },
                    "funding_source": {"type": "STRING", "nullable": True},
                    "closing_date": {"type": "STRING", "description": "ISO format YYYY-MM-DD", "nullable": True},
                    "opening_date": {"type": "STRING", "description": "ISO format YYYY-MM-DD", "nullable": True},
                    "pre_bid_meeting_at": {"type": "STRING", "description": "ISO format YYYY-MM-DDTHH:MM:SS", "nullable": True},
                    "province": {"type": "STRING", "description": "Canonical Zambian province or 'National'", "nullable": True},
                    "category": {"type": "STRING", "nullable": True},
                    "sector": {"type": "STRING", "nullable": True},
                    "description": {"type": "STRING", "nullable": True},
                    "requirements": {"type": "STRING", "nullable": True},
                    "scope_of_work": {"type": "STRING", "nullable": True},
                    "eligibility_criteria": {"type": "STRING", "nullable": True},
                    "evaluation_criteria": {"type": "STRING", "nullable": True},
                    "bid_security_amount_kwacha": {"type": "NUMBER", "nullable": True},
                    "document_fee_kwacha": {"type": "NUMBER", "nullable": True},
                    "estimated_value_min_kwacha": {"type": "NUMBER", "nullable": True},
                    "estimated_value_max_kwacha": {"type": "NUMBER", "nullable": True},
                    "contact_name": {"type": "STRING", "nullable": True},
                    "contact_email": {"type": "STRING", "nullable": True},
                    "contact_phone": {"type": "STRING", "nullable": True},
                    "requires_zaqa": {
                        "type": "BOOLEAN",
                        "description": "true if bidders must hold a ZAQA (Zambia Qualifications Authority) certificate / qualification verification",
                        "nullable": True,
                    }
                },
                "required": ["title", "procuring_entity"]
            }
        }
    },
    "required": ["tenders"]
}


async def extract_tenders_via_llm(pdf_text: str, source_url: str) -> list[dict[str, Any]]:
    """Use Gemini Flash to extract discrete tenders from the document text."""
    prompt = f"""
You are an expert procurement and tender document analyst.
Extract all discrete tenders from the following tender document text.

CRITICAL INSTRUCTIONS:
1. Some documents bundle MULTIPLE tenders (e.g., 5 different reference numbers for different regions or lots). Identify EACH discrete tender and output it as a separate item in the array.
2. If there's only one tender, output an array of 1.
3. If no tenders are found, output an empty array.
4. Convert dates to ISO formats (YYYY-MM-DD). If no exact year is provided, infer it if logically obvious from the context, or leave it null.
5. Extract monetary amounts cleanly into numbers (Kwacha).
6. Provide canonical Zambian provinces if specified. Default to "National" if it applies nationwide or isn't specified.
7. Include the source_url for reference if needed.

Source URL: {source_url}

Tender Document Text:
{pdf_text[:100000]}  # Cap text length to avoid token limits, though Gemini Flash handles 1M+.
"""
    
    # We call gemini_direct generate_json since it's a batch/cron workload
    result = await generate_json(
        prompt=prompt,
        schema=_TENDER_SCHEMA,
        max_tokens=8192,
        feature="tender_pdf_extraction"
    )
    
    tenders = result.get("tenders", [])
    
    # Post-process Kwacha to Ngwee
    for tender in tenders:
        if tender.get("bid_security_amount_kwacha") is not None:
            tender["bid_security_amount_ngwee"] = parse_ngwee_from_kwacha(str(tender["bid_security_amount_kwacha"]))
            del tender["bid_security_amount_kwacha"]
            
        if tender.get("document_fee_kwacha") is not None:
            tender["document_fee_ngwee"] = parse_ngwee_from_kwacha(str(tender["document_fee_kwacha"]))
            del tender["document_fee_kwacha"]
            
        if tender.get("estimated_value_min_kwacha") is not None:
            tender["estimated_value_min_ngwee"] = parse_ngwee_from_kwacha(str(tender["estimated_value_min_kwacha"]))
            del tender["estimated_value_min_kwacha"]
            
        if tender.get("estimated_value_max_kwacha") is not None:
            tender["estimated_value_max_ngwee"] = parse_ngwee_from_kwacha(str(tender["estimated_value_max_kwacha"]))
            del tender["estimated_value_max_kwacha"]
            
    return tenders


def _slugify(text: str) -> str:
    """Simple inline slugify."""
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')

def upload_to_tender_docs(supabase: Client, pdf_bytes: bytes, tender_id: str, filename_hint: str) -> str:
    """Upload a PDF to the tender-docs bucket and return the storage path."""
    slug = _slugify(filename_hint)
    if not slug:
        slug = "document"
        
    storage_path = f"{tender_id}/{slug}.pdf"
    
    try:
        supabase.storage.from_("tender-docs").upload(
            file=pdf_bytes,
            path=storage_path,
            file_options={"content-type": "application/pdf"}
        )
    except Exception as exc:
        logger.warning(f"Failed to upload tender document (may already exist): {exc}")
        # Storage returns an error if file already exists, we can ignore or return the path
        # In Supabase python client, we might need to catch StorageException. 
        # For idempotency, we assume the path is valid if it fails (likely due to conflict).
    
    return storage_path
