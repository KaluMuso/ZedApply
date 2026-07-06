"""Tender-notice ingest gate: procurement notices must not publish as jobs."""
from app.services.job_activation import compute_review_state, looks_like_tender_notice


def test_tender_titles_detected():
    for title in [
        "Tender for Construction of a 1x2 Primary Classroom Block",
        "RE-ADVERTISED - Tender for the Supply and Delivery of Materials",
        "Expression of Interest (EOI): Supplier Registration 2026/2027",
        "Request for Proposal: ICT Audit Services",
        "Consultancy Expert Database Registration (Multiple Disciplines)",
    ]:
        assert looks_like_tender_notice(title), title


def test_normal_job_titles_pass():
    for title in [
        "Software Engineer",
        "Tender Documentation Clerk",  # role about tenders, not a notice
        "Procurement Officer",
        "Accounts Clerk",
    ]:
        assert not looks_like_tender_notice(title), title


def test_review_state_gates_tender_notice():
    state = compute_review_state(
        apply_url="https://example.com/apply",
        apply_email=None,
        closing_date="2026-08-01",
        description="A long and perfectly reasonable description " * 20,
        skills_count=5,
        title="Tender for Construction of a Clinic",
    )
    assert state.is_review_required is True
    assert state.review_reason == "tender_notice"
