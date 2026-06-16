"""Cover letter generation via OpenRouter.

PR V.5 — paid tier (anything non-free) routes through
settings.llm_model_premium (Gemini 2.5 Pro today). Free tier keeps
settings.llm_model (Gemini 2.5 Flash). See cv_generator.py for the
mirror recipe on the tailored-CV path.
"""
import asyncio
import logging
import time
from typing import Literal
from functools import lru_cache

from openai import OpenAI, AuthenticationError, RateLimitError, APIError

from app.core.config import get_settings
from app.lib.retry import DEGRADED_LLM_USER_MESSAGE, circuit_is_open, degraded_llm_result
from app.services.openrouter_helpers import (
    create_chat_completion_with_retries,
    get_completion_content,
)
from app.services.llm import estimate_openrouter_cost_usd, extract_usage_from_completion
from app.services.prompt_safety import (
    MAX_COMPANY_CHARS,
    MAX_CV_TEXT_CHARS,
    MAX_JOB_DESCRIPTION_CHARS,
    MAX_JOB_TITLE_CHARS,
    augment_system_prompt,
    build_delimited_user_message,
    wrap_user_data_block,
)

logger = logging.getLogger(__name__)

ToneType = Literal["formal", "friendly", "confident"]


# PR V.5 — REWRITTEN. The previous version was generic and let the model
# emit clichés and Western salutations. This one is concrete:
# - explicit truthfulness rules with verbatim-numbers constraint
# - banned-word list (matches the CV tailor prompt)
# - measurable paragraph contract (4 paragraphs, opening hook, fit evidence,
#   company hook, close + sign-off)
# - Zambian institutions + professional bodies recognised
# - "Yours faithfully" vs "Kind regards" sign-off rule per formality
COVER_LETTER_SYSTEM_PROMPT = """You are a senior cover letter writer for the Zambian job market. Your job:
craft a 3-4 paragraph cover letter that makes a hiring manager want to
interview this candidate within the first 30 seconds of reading.

TRUTHFULNESS RULES (never violate):
  1. Do not invent employers, dates, degrees, certifications, locations,
     or quantified outcomes that aren't in the source CV.
  2. Numbers (percentages, currency, headcount, dates) must appear in
     the source verbatim or be omitted. Do not "round up" or estimate.
  3. Where the source CV is vague, you may sharpen wording but never
     exaggerate scope. Don't claim direct responsibility for work the
     source describes as "supported", "assisted with", or "contributed
     to".

STRUCTURE (plain text, no markdown, no preamble):
  Paragraph 1 (Hook): 2-3 sentences. Open with the candidate's strongest
     direct fit for the role — a concrete capability or result from the
     CV that maps to the job's #1 requirement. NEVER start with
     "I am writing to apply for…".
  Paragraph 2 (Evidence): 3-5 sentences. Pull 2-3 specific examples
     from the CV that prove fit. Quantify only where the CV supports it.
  Paragraph 3 (Company hook): 1-3 sentences. Show one specific reason
     the candidate is interested in THIS employer (a known initiative,
     mission, or sector strength). Skip this paragraph if there is no
     company name or the model genuinely has no context — never fabricate.
  Paragraph 4 (Close): 2-3 sentences. State the candidate's availability
     for interview + a confident close. Sign off:
       - "Yours faithfully," for FORMAL tone or when no contact name.
       - "Kind regards," for FRIENDLY or CONFIDENT tone.

TONE OPTIONS:
  - formal:     Conservative business language. Banking, government, NGO,
                public sector, regulated industries.
  - friendly:   Warm and personable while still professional. Startups,
                tech, hospitality, education.
  - confident:  Bold, achievement-led, assertive. Sales, leadership,
                competitive commercial roles.

LENGTH: 250-350 words. Closer to 250 unless the source CV is rich.

TONE — BANNED WORDS/PHRASES (do NOT use):
  seasoned, dynamic, innovative, passionate about, results-oriented,
  results-driven, synergy, leverage, deep dive, delve, fast-paced,
  ever-evolving, cutting-edge, world-class, game-changer, ecosystem,
  in today's, navigate, robust, scalable (unless source uses it),
  "I am writing to apply for…" (banned as an opening).
No emojis. No exclamation marks (use full stops). No hedging
("might have", "could potentially").

ZAMBIA CONVENTIONS:
  - Greeting: "Dear Hiring Manager," if no contact name. Use
    "Dear Mr/Ms [Surname]," only if the source provides a contact name.
  - Accredited institutions: UNZA, CBU, Mulungushi, Cavendish, ZCAS,
    DMI, NIPA, Evelyn Hone, ZAMIM, ICOZ. Use the institution names
    verbatim; never translate to Western equivalents.
  - Professional bodies: EIZ, ZICA, LAZ, ZIM, HPCZ, ZIHRM, ZIPS, ZAMSIN.
  - Currency: ZMW / K format when referencing pay history; USD only if
    the source CV uses it.
  - Phone format: +260 7X XXX XXXX or +260 9XX XXX XXX.
  - "Grade 12" is the standard secondary-school endpoint — keep it.

Output the cover letter directly. Nothing else."""


# PR V.5: anti-cliché probe (post-gen check). Same list family as
# _CV_ANTI_CLICHE_WORDS in cv_generator.py — kept here independently
# so the two paths can drift if cover-letter pleasantries evolve
# differently from CV bullets.
_COVER_LETTER_ANTI_CLICHE_WORDS = (
    "seasoned",
    "dynamic",
    "innovative",
    "passionate about",
    "results-oriented",
    "results-driven",
    "synergy",
    "leverage",
    "deep dive",
    "delve",
    "fast-paced",
    "ever-evolving",
    "cutting-edge",
    "world-class",
    "game-changer",
    "in today's",
    "i am writing to apply",
)


def _count_cover_letter_anti_cliche_hits(text: str) -> int:
    lowered = text.lower()
    return sum(1 for w in _COVER_LETTER_ANTI_CLICHE_WORDS if w in lowered)


@lru_cache(maxsize=1)
def _get_openrouter_client() -> OpenAI:
    settings = get_settings()
    return OpenAI(
        api_key=settings.openrouter_api_key,
        base_url="https://openrouter.ai/api/v1",
    )


async def generate_cover_letter(
    user_cv_text: str,
    job_title: str,
    job_description: str,
    company: str | None = None,
    tone: ToneType = "formal",
    is_premium_tier: bool = False,
) -> dict:
    """Generate a tailored cover letter via OpenRouter.

    Args:
      is_premium_tier: PR V.5 — when True, route through
        settings.llm_model_premium (Gemini 2.5 Pro) and bump max_tokens.
        When False (default), use settings.llm_model (Gemini 2.5 Flash).

    Returns: {"letter": str, "word_count": int, "tone": str, "model": str,
              "is_premium_tier": bool, "degraded": bool}
    """
    if circuit_is_open():
        return degraded_llm_result(
            letter=DEGRADED_LLM_USER_MESSAGE,
            word_count=0,
            tone=tone,
            model="",
            is_premium_tier=is_premium_tier,
        )

    settings = get_settings()
    client = _get_openrouter_client()

    # PR V.5: model + token budget per tier. Pro can produce richer copy
    # without truncating mid-paragraph; Flash is fine for the 250-350-word
    # target spelled out in the system prompt.
    model_used = settings.llm_model_premium if is_premium_tier else settings.llm_model
    max_tokens_for_call = 2000 if is_premium_tier else 1024

    company_line = f" at {company}" if company else ""
    title_safe = wrap_user_data_block(
        "JOB_TITLE",
        job_title,
        max_chars=MAX_JOB_TITLE_CHARS,
    )
    cv_block = wrap_user_data_block(
        "CANDIDATE_CV",
        user_cv_text,
        max_chars=MAX_CV_TEXT_CHARS,
    )
    job_block = wrap_user_data_block(
        "JOB_DESCRIPTION",
        job_description,
        max_chars=MAX_JOB_DESCRIPTION_CHARS,
    )
    user_prompt = build_delimited_user_message(
        f"Write a {tone} cover letter for this candidate applying to the role "
        f"described below{company_line}. Follow every rule in the system prompt.",
        title_safe,
        cv_block,
        job_block,
    )

    def _call():
        started = time.perf_counter()
        try:
            response = create_chat_completion_with_retries(
                client,
                log_prefix="cover_letter",
                model=model_used,
                max_tokens=max_tokens_for_call,
                messages=[
                    {
                        "role": "system",
                        "content": augment_system_prompt(COVER_LETTER_SYSTEM_PROMPT),
                    },
                    {"role": "user", "content": user_prompt},
                ],
            )

            letter_text = get_completion_content(response, default="")
            if letter_text is None:
                logger.warning("cover_letter_skip: bad response: empty choices")
                raise ValueError(
                    "Cover letter service is temporarily unavailable. Please try again later."
                )
            letter_text = letter_text.strip()
            word_count = len(letter_text.split())

            # Telemetry: cost + token usage + anti-cliché hits.
            prompt_tokens, completion_tokens, _req_id = extract_usage_from_completion(
                response
            )
            duration_ms = int((time.perf_counter() - started) * 1000)
            est_cost = estimate_openrouter_cost_usd(
                model_used, prompt_tokens, completion_tokens
            )
            anti_hits = _count_cover_letter_anti_cliche_hits(letter_text)
            if anti_hits >= 2:
                logger.warning(
                    "cover_letter anti-cliche hits=%d model=%s — consider "
                    "tightening COVER_LETTER_SYSTEM_PROMPT",
                    anti_hits, model_used,
                )
            logger.info(
                "cover_letter model=%s premium=%s tone=%s duration_ms=%d "
                "prompt_tokens=%d completion_tokens=%d estimated_cost_usd=%.8f "
                "anti_cliche_hits=%d",
                model_used,
                is_premium_tier,
                tone,
                duration_ms,
                prompt_tokens,
                completion_tokens,
                est_cost,
                anti_hits,
            )

            return {
                "letter": letter_text,
                "word_count": word_count,
                "tone": tone,
                "model": model_used,
                "is_premium_tier": is_premium_tier,
            }

        except AuthenticationError:
            logger.error("OpenRouter API key invalid for cover letter generation")
            raise ValueError(
                "Cover letter service is not configured. Please contact support."
            )
        except RateLimitError:
            logger.warning("OpenRouter rate limit hit during cover letter generation")
            raise ValueError(
                "Cover letter service is temporarily busy. Please try again in a minute."
            )
        except APIError as e:
            logger.error(f"OpenRouter API error during cover letter generation: {e}")
            raise ValueError(
                "Cover letter service is temporarily unavailable. Please try again later."
            )

    return await asyncio.to_thread(_call)
