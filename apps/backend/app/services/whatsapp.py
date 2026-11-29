"""WAHA WhatsApp integration — all sends route through notification_queue."""
import asyncio
import logging
import httpx
from app.core.config import get_settings
from app.core.deps import get_supabase
from app.services.notification_queue.enqueue import enqueue_notification
from app.services.notification_queue.processor import wait_for_queue_delivery

logger = logging.getLogger(__name__)


async def send_whatsapp_message(
    phone: str,
    text: str,
    *,
    message_type: str = "generic",
    user_id: str | None = None,
    priority: int = 50,
    wait: bool = True,
    idempotency_key: str | None = None,
) -> dict:
    """Enqueue then dispatch a 1:1 WhatsApp message via the central queue."""
    supabase = get_supabase()
    queue_id = await enqueue_notification(
        supabase,
        phone=phone,
        body=text,
        message_type=message_type,
        user_id=user_id,
        priority=priority,
        idempotency_key=idempotency_key,
    )
    if not wait:
        return {"queued": True, "queue_id": queue_id}
    return await wait_for_queue_delivery(supabase, queue_id, timeout_seconds=45.0)


async def send_whatsapp_otp(phone: str, code: str) -> dict:
    return await send_whatsapp_message(
        phone,
        f"*ZedApply* - Your verification code\n\nYour OTP code is: *{code}*\n\n"
        f"This code expires in 5 minutes.\nDo not share this code with anyone.",
        message_type="otp",
        priority=100,
    )


_NUMBER_EMOJI = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"]


def _first_name(name: str | None) -> str:
    """Friendly first name for greetings; falls back to a neutral address."""
    if not name:
        return "there"
    first = name.strip().split()[0] if name.strip() else ""
    return first or "there"


async def send_cv_received_ack(phone: str, name: str | None = None) -> dict:
    """F6 message 1: immediate 'got your CV' receipt so silence doesn't read
    as failure while matching runs. Sent on inbound WhatsApp/email intake."""
    greeting = _first_name(name)
    return await send_whatsapp_message(
        phone,
        f"Hi {greeting}! 👋 Got your CV — thank you.\n\n"
        "Our AI is matching you against live jobs across Zambia right now.\n\n"
        "We'll send your top matches here as soon as they're ready. 🇿🇲",
        message_type="cv_ack",
        priority=80,
    )


def _format_congrats_match(index: int, match: dict) -> list[str]:
    emoji = _NUMBER_EMOJI[index] if index < len(_NUMBER_EMOJI) else f"{index + 1}."
    title = match.get("title") or match.get("job_title") or "Role"
    company = match.get("company") or "a company"
    location = match.get("location")
    header = f"{emoji} *{title}* · {company}"
    if location:
        header += f" · {location}"
    lines = [header]
    score = match.get("score")
    skills = match.get("matched_skills") or []
    why = f"{round(score)}% match" if score is not None else "Strong match"
    if skills:
        why += f" — your {', '.join(skills[:3])} line up with what they're asking for."
    else:
        why += " — your experience lines up with what they're asking for."
    lines.append(why)
    return lines


async def send_match_congrats(
    phone: str,
    name: str | None,
    matches: list[dict],
    app_url: str,
) -> dict:
    """F6 message 2: the celebratory 'your matches are in' reveal with a
    short why-this-match clause per job and a deep link to the matches page.
    Caller guarantees `matches` is non-empty."""
    greeting = _first_name(name)
    count = len(matches)
    fit_word = "fit" if count == 1 else "fits"
    lines = [
        f"🎉 {greeting}, your matches are in!",
        "",
        f"We found {count} strong {fit_word} for you:",
        "",
    ]
    for i, match in enumerate(matches):
        lines.extend(_format_congrats_match(i, match))
        lines.append("")
    matches_url = f"{app_url.rstrip('/')}/matches"
    lines.append(f"See full details + apply → {matches_url}")
    lines.append("")
    lines.append("More matches land every morning. No spam, ever.")
    return await send_whatsapp_message(
        phone,
        "\n".join(lines),
        message_type="match_congrats",
        priority=70,
    )


async def send_match_digest(phone: str, matches: list[dict]) -> dict:
    if not matches:
        return await send_whatsapp_message(
            phone,
            "No new job matches today. We'll keep looking! Update your CV for better results.",
            message_type="digest_empty",
        )
    lines = ["*ZedApply* - Your Daily Job Matches\n"]
    for i, m in enumerate(matches[:5], 1):
        lines.append(f"{i}. *{m.get('title', 'Unknown')}* at {m.get('company', 'Unknown')}")
        lines.append(f"   Match: {round(m.get('score', 0))}%")
        skills = m.get("matched_skills", [])
        if skills:
            lines.append(f"   Skills: {', '.join(skills[:3])}")
        lines.append("")
    count = len(matches[:5])
    lines.append(f"Reply with a number (1-{count}) to see details.")
    return await send_whatsapp_message(
        phone,
        "\n".join(lines),
        message_type="match_digest",
        priority=60,
    )


async def ensure_session_started(
    session_name: str = "default",
    timeout_seconds: int = 45,
) -> bool:
    """Idempotently ensure a WAHA session is in WORKING state.

    WAHA persists `creds.json` to its volume across container restarts
    but does NOT auto-start the saved session on boot — that requires
    an explicit POST /api/sessions/start. On 2026-05-12 we discovered
    this the hard way when OTP delivery silently broke after a WAHA
    restart even though all the credentials were on disk. This function
    is called from the backend startup hook so recovery is automatic
    from then on; it's also safe to call mid-runtime if a session goes
    STOPPED.

    Returns True if a session named `session_name` is WORKING by the
    time we return; False if WAHA was unreachable, the start call
    failed, or the session didn't reach WORKING within `timeout_seconds`.
    Best-effort — the caller should log on False rather than fail.
    """
    settings = get_settings()
    if not settings.waha_api_url:
        # Dev environment with no WAHA configured — no-op, not an error.
        return False

    headers = {"X-Api-Key": settings.waha_api_key}
    deadline = asyncio.get_event_loop().time() + timeout_seconds

    session_status: str | None = None
    async with httpx.AsyncClient(timeout=min(10.0, float(timeout_seconds))) as client:
        # 1. Fast path: session already WORKING.
        try:
            r = await client.get(f"{settings.waha_api_url}/api/sessions", headers=headers)
            if r.status_code == 200:
                sessions = r.json()
                if isinstance(sessions, list):
                    for s in sessions:
                        if s.get("name") == session_name:
                            session_status = s.get("status")
                    if session_status == "WORKING":
                        return True
        except Exception as e:
            # WAHA unreachable. Backend startup shouldn't block on this —
            # OTP requests will surface the failure with a clean 503 (auth.py
            # try/except added 2026-05-12).
            logger.warning("ensure_session_started: WAHA unreachable: %s", e)
            return False

        # 1b. FAILED/STOPPED: one automatic restart before the generic start.
        started_ok = False
        if session_status in ("FAILED", "STOPPED"):
            logger.warning(
                "ensure_session_started: session %r is %s; attempting automatic restart",
                session_name, session_status,
            )
            try:
                r = await client.post(
                    f"{settings.waha_api_url}/api/sessions/{session_name}/restart",
                    headers=headers,
                )
                started_ok = r.status_code < 400
                logger.info(
                    "ensure_session_started: restart %r -> %s %s",
                    session_name, r.status_code, r.text[:200],
                )
            except Exception as e:
                logger.warning("ensure_session_started: restart failed: %s", e)

        # 2. Try to start the session. Two endpoint shapes have shipped across
        #    WAHA versions — try both, accept the first that returns < 400.
        for path in () if started_ok else (
            f"/api/sessions/{session_name}/start", "/api/sessions/start"
        ):
            try:
                r = await client.post(
                    f"{settings.waha_api_url}{path}",
                    json={"name": session_name},
                    headers=headers,
                )
                # 422 with "session already exists" is acceptable — it means
                # we're racing another caller, the next poll will see WORKING.
                if r.status_code < 400 or "already" in r.text.lower():
                    started_ok = True
                    break
                logger.info(
                    "ensure_session_started: POST %s → %s %s",
                    path, r.status_code, r.text[:200],
                )
            except Exception as e:
                logger.info("ensure_session_started: POST %s failed: %s", path, e)
                continue

        if not started_ok:
            logger.warning(
                "ensure_session_started: no /sessions/start variant accepted"
            )
            return False

        # 3. Poll until WORKING or deadline. NOWEB engine usually takes 3-8s.
        while asyncio.get_event_loop().time() < deadline:
            await asyncio.sleep(3)
            try:
                r = await client.get(
                    f"{settings.waha_api_url}/api/sessions", headers=headers
                )
                if r.status_code == 200:
                    sessions = r.json()
                    if isinstance(sessions, list) and any(
                        s.get("name") == session_name and s.get("status") == "WORKING"
                        for s in sessions
                    ):
                        return True
            except Exception:
                # Transient network errors during boot are normal. Keep polling.
                continue

        logger.warning(
            "ensure_session_started: session %r did not reach WORKING within %ss",
            session_name, timeout_seconds,
        )
        return False


async def check_waha_health() -> bool:
    """Return True only if WAHA has at least one session in WORKING state.

    A bare 200 from /api/sessions is misleading — it stays 200 when the
    sessions list is empty or every session is STOPPED. We learned this
    the hard way on 2026-05-12 when OTP delivery silently failed for hours
    while monitoring reported "green". The endpoint is unusable for OTP
    delivery unless at least one session has status == "WORKING", so that's
    what we check.
    """
    settings = get_settings()
    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(
                f"{settings.waha_api_url}/api/sessions",
                headers={"X-Api-Key": settings.waha_api_key},
                timeout=5.0,
            )
            if r.status_code != 200:
                return False
            sessions = r.json()
            if not isinstance(sessions, list) or not sessions:
                return False
            return any(s.get("status") == "WORKING" for s in sessions)
    except Exception:
        return False
