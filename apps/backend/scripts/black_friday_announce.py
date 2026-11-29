"""Black Friday 2026 announcement. DRY-RUN by default; pass --apply to send.

  cd apps/backend
  python scripts/black_friday_announce.py             # counts + masked sample messages, sends nothing
  python scripts/black_friday_announce.py --apply     # needs the trial script to have run first

WhatsApp goes through notification_queue, scheduled >= 25 s apart (send_after), so the
queue dispatcher delivers them one by one even if this script exits. Email goes only to
users whose email notifications are ON now. Each user gets each channel at most once.
Output never contains phones, emails or full names.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.black_friday_announce import (  # noqa: E402
    inside_send_window,
    plan_announcement,
    send_announcement,
)
from app.services.black_friday_copy import email_content, mask_name, whatsapp_text  # noqa: E402
from app.services.black_friday_trial import CAMPAIGN_KEY  # noqa: E402


def _samples(plan, limit: int = 3) -> list[dict]:
    out = []
    for rec in plan.whatsapp[:limit]:
        out.append({"channel": "whatsapp", "kind": rec.kind, "text": whatsapp_text(
            mask_name(rec.name), rec.kind, plan=rec.plan, until_text=rec.until_text)})
    for rec in plan.email[:1]:
        subject, html = email_content(mask_name(rec.name), rec.kind, plan=rec.plan, until_text=rec.until_text)
        out.append({"channel": "email", "kind": rec.kind, "subject": subject, "html_chars": len(html)})
    return out


def main(argv: list[str] | None = None, supabase=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true", help="actually send (default is dry-run)")
    parser.add_argument("--start-in-minutes", type=float, default=2.0, help="delay before the first WhatsApp")
    parser.add_argument("--allow-outside-hours", action="store_true", help="skip the 08:00-19:00 Lusaka guard")
    args = parser.parse_args(argv)
    if supabase is None:
        from app.core.deps import get_supabase

        supabase = get_supabase()

    plan = plan_announcement(supabase, granted_only=args.apply)
    report = {
        "campaign": CAMPAIGN_KEY,
        "mode": "APPLY" if args.apply else "DRY-RUN",
        "whatsapp_recipients": len(plan.whatsapp),
        "email_recipients": len(plan.email),
        "skipped": plan.skipped,
        "est_whatsapp_minutes": round(len(plan.whatsapp) * 27.5 / 60, 1),
        "samples (names masked)": _samples(plan),
    }
    if args.apply:
        now = datetime.now(timezone.utc)
        if not args.allow_outside_hours and not inside_send_window(now):
            print("Refusing: outside 08:00-19:00 Africa/Lusaka (use --allow-outside-hours).", file=sys.stderr)
            return 2
        start = now + timedelta(minutes=args.start_in_minutes)
        report["result"] = asyncio.run(send_announcement(supabase, plan, start=start))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
