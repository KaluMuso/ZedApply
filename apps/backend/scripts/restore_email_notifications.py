#!/usr/bin/env python3
"""One-off: turn users.email_notifications_enabled back ON for users who never opted out.

Context: every user ended up with email_notifications_enabled=false although the
column default is true (see the PR notes). This restores the flag for everyone
EXCEPT users with a record of explicitly opting out of email:

  1. consent_log: the LATEST 'marketing_email' row has granted=false (written by
     POST /users/me/consent, PATCH /profile/preferences and the email
     unsubscribe link/endpoint), or
  2. users.alert_frequency = 'muted' (the user explicitly muted all digests;
     pass --include-muted to restore those too).

Dry-run by default; nothing is written without --apply. Only rows that are
currently false are touched (``.eq(flag, false)`` on the update), so re-running
is harmless.

    cd apps/backend && python scripts/restore_email_notifications.py
    cd apps/backend && python scripts/restore_email_notifications.py --apply

Requires SUPABASE_URL and SUPABASE_KEY (service role).
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Iterable

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

CHUNK = 100


def latest_email_opt_outs(consent_rows: Iterable[dict[str, Any]]) -> set[str]:
    """User ids whose most recent marketing_email consent row is granted=false."""
    latest: dict[str, tuple[str, bool]] = {}
    for row in consent_rows:
        if row.get("consent_type") != "marketing_email" or not row.get("user_id"):
            continue
        stamp = str(row.get("granted_at") or "")
        uid = str(row["user_id"])
        if uid not in latest or stamp >= latest[uid][0]:
            latest[uid] = (stamp, bool(row.get("granted")))
    return {uid for uid, (_, granted) in latest.items() if not granted}


def plan_restore(
    disabled_users: Iterable[dict[str, Any]],
    consent_rows: Iterable[dict[str, Any]],
    *,
    include_muted: bool = False,
) -> tuple[list[str], dict[str, list[str]]]:
    """Return (ids to restore, {reason: [ids kept off]})."""
    opted_out = latest_email_opt_outs(consent_rows)
    restore: list[str] = []
    kept: dict[str, list[str]] = {"consent_log_opt_out": [], "alert_frequency_muted": []}
    for user in disabled_users:
        uid = str(user["id"])
        if uid in opted_out:
            kept["consent_log_opt_out"].append(uid)
        elif not include_muted and (user.get("alert_frequency") or "").lower() == "muted":
            kept["alert_frequency_muted"].append(uid)
        else:
            restore.append(uid)
    return restore, kept


def _fetch_all(query_builder, page: int = 1000) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    start = 0
    while True:
        rows = query_builder().range(start, start + page - 1).execute().data or []
        out.extend(rows)
        if len(rows) < page:
            return out
        start += page


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true", help="write changes (default: dry run)")
    ap.add_argument("--include-muted", action="store_true",
                    help="also restore users with alert_frequency='muted'")
    args = ap.parse_args(argv)

    os.environ.setdefault("SUPABASE_KEY", os.environ.get("SUPABASE_SERVICE_KEY", ""))
    os.environ.setdefault("JWT_SECRET", "unused-by-maintenance-scripts")
    from supabase import create_client

    from app.core.config import get_settings

    cfg = get_settings()
    sb = create_client(cfg.supabase_url, cfg.supabase_key)
    print(f"target: {cfg.supabase_url}  mode: {'APPLY' if args.apply else 'dry-run'}")

    disabled = _fetch_all(
        lambda: sb.table("users")
        .select("id, alert_frequency")
        .eq("email_notifications_enabled", False)
        .order("id")
    )
    consent = _fetch_all(
        lambda: sb.table("consent_log")
        .select("user_id, consent_type, granted, granted_at")
        .eq("consent_type", "marketing_email")
        .order("granted_at")
    )
    restore, kept = plan_restore(disabled, consent, include_muted=args.include_muted)
    print(f"users with flag=false: {len(disabled)}")
    print(f"  keep off (consent_log opt-out): {len(kept['consent_log_opt_out'])}")
    print(f"  keep off (alert_frequency=muted): {len(kept['alert_frequency_muted'])}")
    print(f"  would restore: {len(restore)}")
    if not args.apply:
        print("dry run only - re-run with --apply to write.")
        return 0

    done = 0
    for i in range(0, len(restore), CHUNK):
        chunk = restore[i : i + CHUNK]
        res = (
            sb.table("users")
            .update({"email_notifications_enabled": True})
            .in_("id", chunk)
            .eq("email_notifications_enabled", False)
            .execute()
        )
        done += len(res.data or [])
    print(f"restored: {done}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
