"""Daily AI content factory — tips, scripts, market insights."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from openai import OpenAI
from supabase import Client

from app.core.config import get_settings
from app.services.automation_metrics import record_automation_failure, record_automation_success

logger = logging.getLogger(__name__)

METRIC = "content_factory"

PROMPTS: list[tuple[str, str]] = [
    ("cv_tip", "Write a 3-sentence CV tip for Zambian job seekers. Include ZedApply CTA."),
    ("interview_tip", "Write a 3-sentence interview tip for Zambia. Include zedapply.com link."),
    ("career_advice", "One career growth tip for graduates in Lusaka. CTA: ZedApply."),
    ("market_insight", "One sentence Zambia hiring trend this week. Mention ZedApply."),
    ("reel_script", "30-word TikTok script hook about finding jobs in Zambia. End with ZedApply."),
    ("carousel", "3 bullet carousel caption about job search in Zambia + CTA zedapply.com"),
]


async def run_content_factory(supabase: Client) -> dict[str, int]:
    """Generate and store daily content pieces (OpenRouter)."""
    settings = get_settings()
    if not settings.openrouter_api_key:
        return {"created": 0, "failed": 0, "skipped": 1}

    limit = max(1, min(settings.content_factory_daily_limit, len(PROMPTS)))
    created = failed = 0
    app_url = settings.app_url.rstrip("/")
    client = OpenAI(
        api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
    )
    system = (
        "You write short social content for ZedApply, an AI job platform in Zambia. "
        "Always include the website link and a clear call to action. No hashtag spam."
    )

    for kind, prompt in PROMPTS[:limit]:
        try:
            resp = client.chat.completions.create(
                model=settings.llm_model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": f"{prompt}\nWebsite: {app_url}"},
                ],
                max_tokens=256,
            )
            body = (resp.choices[0].message.content or "").strip()
            if not body:
                failed += 1
                continue
            # supabase-py insert() returns the inserted row(s) in .data by
            # default (returning=representation); chaining .select() on the
            # insert builder raises "'SyncQueryRequestBuilder' object has no
            # attribute 'select'" and previously broke every content_factory run.
            insert_res = (
                supabase.table("content_posts")
                .insert(
                    {
                        "kind": kind,
                        "platform": "internal",
                        "title": kind.replace("_", " ").title(),
                        "body": body,
                        "metadata": {"generated_at": datetime.now(timezone.utc).isoformat()},
                    }
                )
                .execute()
            )
            created += 1
            post_id = None
            if insert_res.data:
                post_id = str(insert_res.data[0].get("id") or "")
            if post_id:
                from app.services.content_channel_publisher import publish_content_post_to_channel

                await publish_content_post_to_channel(supabase, post_id)
        except Exception as exc:
            failed += 1
            record_automation_failure(supabase, METRIC, str(exc))
            logger.warning("content_factory item failed kind=%s", kind, exc_info=True)

    if created:
        record_automation_success(supabase, METRIC, count=created)
    return {"created": created, "failed": failed}
