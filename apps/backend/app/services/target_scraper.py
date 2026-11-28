import logging
from datetime import datetime, timezone
from typing import Any

from supabase import Client

from app.services.gemini_direct import generate_json
from app.services.scrape_target_status import TargetScrapeError, record_target_result
from app.services.tender_link_scraper import fetch_source_html

logger = logging.getLogger(__name__)

SCRAPE_PROMPT = """You are an expert at extracting job postings from careers pages.
Below is the raw text content of a careers page for the company: {company_name}.

Extract all currently open job postings from this text.
Return a JSON object with a single key "jobs" which is a list of objects.
Each object must have:
- "title": The title of the job.
- "apply_url": The specific URL or relative path to apply or read more about the job.
- "location": The location of the job, or an empty string if not found.
- "description": Any description text for this job that appears on the page
  (summary, responsibilities, requirements) reproduced faithfully. Use an
  empty string if the page only lists titles/links with no per-job text.
  Never invent content that is not on the page.

Raw Page Content:
-------------------
{text_content}
"""

JOB_LIST_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "jobs": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "title": {"type": "STRING"},
                    "apply_url": {"type": "STRING"},
                    "location": {"type": "STRING"},
                    "description": {"type": "STRING"},
                },
                "required": ["title", "apply_url", "location", "description"],
            },
        }
    },
    "required": ["jobs"],
}
TENDER_SCRAPE_PROMPT = """You are an expert at extracting procurement tenders, RFPs, and RFQs from web pages.
Below is the raw text content of a procurement page for the entity: {company_name}.

Extract all currently open tenders/bids from this text.
Return a JSON object with a single key "tenders" which is a list of objects.
Each object must have:
- "title": The title or description of the tender.
- "apply_url": The specific URL or relative path to read more about or apply for the tender.
- "category": A short category string (e.g. "Construction", "Consulting", "Supply").
- "closing_date": An ISO 8601 date string for the deadline (if present, else empty).
- "province": The location or province (default "National" if not specified).

Raw Page Content:
-------------------
{text_content}
"""

TENDER_LIST_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "tenders": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "title": {"type": "STRING"},
                    "apply_url": {"type": "STRING"},
                    "category": {"type": "STRING"},
                    "closing_date": {"type": "STRING"},
                    "province": {"type": "STRING"},
                },
                "required": ["title", "apply_url", "category", "closing_date", "province"],
            },
        }
    },
    "required": ["tenders"],
}

async def fetch_and_extract_tenders(company_name: str, url: str) -> list[dict[str, str]]:
    # Shared hardened fetch: browser headers + TLS degrade, Jina reader, then a
    # lenient direct GET (Jina answers 422 for some hosts, ZEDCV-BACKEND-4V).
    html_text, fetch_error = await fetch_source_html(url)

    tenders = []
    if html_text:
        try:
            result = await generate_json(
                TENDER_SCRAPE_PROMPT.format(company_name=company_name, text_content=html_text[:100000]),
                schema=TENDER_LIST_SCHEMA,
                max_tokens=8192,
                feature="target_scraper_tenders",
            )
            tenders = result.get("tenders", [])
        except Exception as exc:
            logger.warning("Failed to extract tenders via Gemini for %s: %s", url, exc)

    if tenders:
        return tenders

    logger.info("Standard fetch yielded 0 tenders for %s, falling back to Playwright rendering.", url)
    try:
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(url, wait_until="networkidle", timeout=45000)
            playwright_text = await page.content()
            await browser.close()
            
            if playwright_text:
                result = await generate_json(
                    TENDER_SCRAPE_PROMPT.format(company_name=company_name, text_content=playwright_text[:100000]),
                    schema=TENDER_LIST_SCHEMA,
                    max_tokens=8192,
                    feature="target_scraper_tenders_playwright",
                )
                return result.get("tenders", [])
    except Exception as exc:
        logger.warning("Playwright fallback failed for %s: %s", url, exc)
    if fetch_error:
        raise TargetScrapeError(fetch_error)
    # Page fetched but nothing found (or Playwright empty). Returning a list
    # (never None) keeps trigger_scrape_targets' len() safe.
    return []


async def fetch_and_extract_jobs(company_name: str, url: str) -> list[dict[str, str]]:
    # 1. Try standard HTTP fetch first
    # Shared hardened fetch: browser headers + TLS degrade, Jina reader, then a
    # lenient direct GET (Jina answers 422 for some hosts, ZEDCV-BACKEND-4V).
    html_text, fetch_error = await fetch_source_html(url)

    jobs = []
    if html_text:
        try:
            result = await generate_json(
                SCRAPE_PROMPT.format(company_name=company_name, text_content=html_text[:100000]),
                schema=JOB_LIST_SCHEMA,
                max_tokens=8192,
                feature="target_scraper",
            )
            jobs = result.get("jobs", [])
        except Exception as exc:
            logger.warning("Failed to extract jobs via Gemini for %s: %s", url, exc)

    if jobs:
        return jobs

    # 2. Fallback to Playwright (for JS-rendered SPAs like Workday)
    logger.info("Standard fetch yielded 0 jobs for %s, falling back to Playwright rendering.", url)
    try:
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()
            await page.goto(url, wait_until="networkidle", timeout=45000)
            
            # Additional wait for typical SPA job containers to appear
            await page.wait_for_timeout(5000)
            playwright_text = await page.content()
            await browser.close()
            
            if playwright_text:
                result = await generate_json(
                    SCRAPE_PROMPT.format(company_name=company_name, text_content=playwright_text[:100000]),
                    schema=JOB_LIST_SCHEMA,
                    max_tokens=8192,
                    feature="target_scraper_playwright",
                )
                return result.get("jobs", [])
    except Exception as exc:
        logger.warning("Playwright fallback failed for %s: %s", url, exc)
    if fetch_error:
        raise TargetScrapeError(fetch_error)
    return []


async def trigger_scrape_targets(supabase: Client) -> dict[str, Any]:
    """Finds all due targets, fetches jobs, deduplicates, and queues for review."""
    now = datetime.now(timezone.utc)
    
    # 1. Fetch due targets
    res = supabase.table("scrape_targets").select("*").eq("is_active", True).execute()
    targets = res.data or []
    
    due_targets = []
    for t in targets:
        last_scraped_str = t.get("last_scraped_at")
        cron_hours = t.get("cron_interval_hours", 72)
        if not last_scraped_str:
            due_targets.append(t)
            continue
        
        last_scraped = datetime.fromisoformat(last_scraped_str.replace("Z", "+00:00"))
        if (now - last_scraped).total_seconds() >= cron_hours * 3600:
            due_targets.append(t)

    results = []
    for target in due_targets:
        target_id = target["id"]
        company_name = target["company_name"]
        url = target["url"]
        target_type = target.get("target_type", "jobs")

        # One bad target must not abort the whole batch: before this guard a
        # single crash (e.g. the JS-heavy Standard Bank/StanChart targets)
        # 500'd the run and left every remaining target unscraped.
        try:
            # Claim up front so an n8n retry / overlapping hourly tick skips
            # this target instead of scraping and inserting it twice.
            supabase.table("scrape_targets").update(
                {"last_scraped_at": now.isoformat()}
            ).eq("id", target_id).execute()
            if target_type == "tenders":
                items = await fetch_and_extract_tenders(company_name, url)
            else:
                items = await fetch_and_extract_jobs(company_name, url)
        except Exception as exc:
            if isinstance(exc, TargetScrapeError):
                logger.warning("scrape target unreachable company=%s: %s", company_name, exc)
            else:
                logger.exception(
                    "scrape target failed company=%s url=%s", company_name, url
                )
            # Stamp last_scraped_at (+ error state) so a poison target doesn't
            # stay permanently due and re-crash at the top of every run.
            record_target_result(supabase, target, now, error=str(exc) or "scrape_failed")
            results.append({
                "company_name": company_name,
                "target_type": target_type,
                "items_found": 0,
                "new_inserted": 0,
                "error": "scrape_failed",
                "error_detail": str(exc)[:200],
            })
            continue

        new_inserted = 0
        from urllib.parse import urlparse

        for item in items or []:
            try:
                title = item.get("title", "").strip()
                apply_url = item.get("apply_url", "").strip()
            except AttributeError:
                logger.warning("scrape target %s returned malformed item: %r", company_name, item)
                continue

            if not title or not apply_url:
                continue

            # Basic absolute URL resolution
            if apply_url.startswith("/"):
                parsed_base = urlparse(url)
                base = f"{parsed_base.scheme}://{parsed_base.netloc}"
                apply_url = f"{base}{apply_url}"

            if target_type == "tenders":
                category = item.get("category", "")
                province = item.get("province", "National")
                closing_date_str = item.get("closing_date", "")
                
                # Check duplicate
                dup_url = supabase.table("tenders").select("id").eq("source_url", apply_url).execute()
                if dup_url.data:
                    continue
                    
                dup_title = supabase.table("tenders").select("id").eq("title", title).eq("procuring_entity", company_name).execute()
                if dup_title.data:
                    continue

                # Close date parsing fallback
                try:
                    dt = datetime.fromisoformat(closing_date_str.replace("Z", "+00:00"))
                    cd_iso = dt.isoformat()
                except Exception as e:
                    from datetime import timedelta
                    logger.warning("tender closing_date parse failed (%r), defaulting to +14 days: %s", closing_date_str, e)
                    cd_iso = (datetime.now(timezone.utc) + timedelta(days=14)).isoformat()

                supabase.table("tenders").insert({
                    "title": title,
                    "procuring_entity": company_name,
                    "category": category,
                    "province": province,
                    "closing_date": cd_iso,
                    "source_url": apply_url,
                    "authenticity_status": "unverified",
                    "is_active": False,
                }).execute()
                new_inserted += 1
            else:
                location = item.get("location", "").strip()

                # Check duplicate
                dup_url = supabase.table("jobs").select("id").eq("source_url", apply_url).execute()
                if dup_url.data:
                    continue
                    
                dup_title = supabase.table("jobs").select("id").eq("title", title).eq("company", company_name).execute()
                if dup_title.data:
                    continue

                supabase.table("jobs").insert({
                    "title": title,
                    "company": company_name,
                    "location": location,
                    "description": (item.get("description") or "").strip() or None,
                    "source_url": apply_url,
                    "is_review_required": True,
                    "is_active": False,
                }).execute()
                new_inserted += 1

        # Update last_scraped_at
        record_target_result(supabase, target, now)
        
        results.append({
            "company_name": company_name,
            "target_type": target_type,
            "items_found": len(items or []),
            "new_inserted": new_inserted
        })

    return {"processed": len(due_targets), "results": results}
