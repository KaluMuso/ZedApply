"""Content-quality review gates: thin descriptions / too few skills."""
from app.services.job_activation import compute_review_state

FULL_DESC = "x" * 400
THIN_DESC = "Full-time Senior Monitor and Evaluation Officer in Copperbelt."


def _base_kwargs(**overrides):
    kwargs = {
        "apply_url": "https://example.com/apply",
        "apply_email": None,
        "contact_phone": None,
        "closing_date": "2026-07-14",
    }
    kwargs.update(overrides)
    return kwargs


class TestQualityGates:
    def test_thin_description_queues_review_but_stays_active(self):
        state = compute_review_state(
            **_base_kwargs(), description=THIN_DESC, skills_count=5
        )
        assert state.is_review_required is True
        assert state.is_active is True
        assert state.review_reason == "thin_content"
        assert state.admin_review_reason == "thin_content"

    def test_insufficient_skills_queues_review(self):
        state = compute_review_state(
            **_base_kwargs(), description=FULL_DESC, skills_count=2
        )
        assert state.is_review_required is True
        assert state.is_active is True
        assert state.review_reason == "insufficient_skills"

    def test_both_quality_failures_listed_in_admin_reason(self):
        state = compute_review_state(
            **_base_kwargs(), description=THIN_DESC, skills_count=2
        )
        assert state.review_reason == "thin_content"
        assert state.admin_review_reason == "thin_content,insufficient_skills"

    def test_quality_ok_returns_clean_state(self):
        state = compute_review_state(
            **_base_kwargs(), description=FULL_DESC, skills_count=3
        )
        assert state.is_review_required is False
        assert state.review_reason is None

    def test_none_args_skip_quality_gates(self):
        """Callers that never evaluate content (deep_link, admin promote)
        keep legacy behavior when description/skills_count are omitted."""
        state = compute_review_state(**_base_kwargs())
        assert state.is_review_required is False

    def test_legacy_reason_wins_review_reason_quality_rides_in_csv(self):
        """Auto-dismiss and admin presets match exact review_reason values,
        so legacy encodings must be preserved when quality also fails."""
        state = compute_review_state(
            **_base_kwargs(closing_date=None),
            description=THIN_DESC,
            skills_count=1,
        )
        assert state.review_reason == "no_deadline"
        assert state.admin_review_reason == (
            "missing_deadline,thin_content,insufficient_skills"
        )
        assert state.is_review_required is True

    def test_no_apply_path_keeps_legacy_encoding(self):
        state = compute_review_state(
            **_base_kwargs(apply_url=None),
            description=FULL_DESC,
            skills_count=5,
        )
        assert state.review_reason == "no_apply_path"
        assert state.admin_review_reason == "missing_apply_link,missing_contact"

    def test_whitespace_only_description_counts_as_thin(self):
        state = compute_review_state(
            **_base_kwargs(), description="   \n  ", skills_count=5
        )
        assert state.review_reason == "thin_content"
