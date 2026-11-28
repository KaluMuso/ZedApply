"""bulk-approve-passing: only fully-passing, unexpired, non-junk rows are approved."""
from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import MagicMock

from app.services.review_queue_approve import approve_jobs, evaluate_pending_jobs

GOOD_DESC = "Responsibilities and requirements. " * 20
FUTURE = (date.today() + timedelta(days=10)).isoformat()
PAST = (date.today() - timedelta(days=10)).isoformat()


def _row(i: str, **kw):
    base = {
        "id": i, "title": "Accountant", "description": GOOD_DESC,
        "apply_url": "https://x.zm/apply", "apply_email": None, "contact_phone": None,
        "closing_date": FUTURE, "application_instructions": None, "deactivation_reason": None,
    }
    base.update(kw)
    return base


def _sb(rows, skill_job_ids):
    sb = MagicMock()

    def table(name):
        t = MagicMock()
        if name == "jobs":
            t.select.return_value.eq.return_value.is_.return_value.not_.is_.return_value \
                .order.return_value.limit.return_value.execute.return_value.data = rows
        else:
            t.select.return_value.in_.return_value.execute.return_value.data = [
                {"job_id": j} for j in skill_job_ids
            ]
        return t

    sb.table.side_effect = table
    return sb


def test_only_passing_rows_are_eligible():
    rows = [
        _row("ok"),
        _row("expired", closing_date=PAST),
        _row("thin", description="short"),
        _row("noapply", apply_url=None),
        _row("junk", deactivation_reason="thin_description"),
        _row("fewskills"),
    ]
    skills = ["ok"] * 3 + ["expired"] * 3 + ["thin"] * 3 + ["noapply"] * 3 + ["junk"] * 3 + ["fewskills"]
    scanned, eligible, skipped = evaluate_pending_jobs(_sb(rows, skills), 100)
    assert scanned == 6
    assert eligible == ["ok"]
    assert skipped["expired"] == 1 and skipped["junk_marker"] == 1


def test_approve_sets_review_cleared_and_active():
    sb = MagicMock()
    sb.table.return_value.update.return_value.in_.return_value.eq.return_value \
        .is_.return_value.execute.return_value.data = [{"id": "a"}]
    assert approve_jobs(sb, ["a"], "admin-1") == 1
    patch_arg = sb.table.return_value.update.call_args.args[0]
    assert patch_arg["is_review_required"] is False and patch_arg["is_active"] is True
    assert patch_arg["admin_reviewed_by_user_id"] == "admin-1"
