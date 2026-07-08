"""Embedding-input builders: legacy is byte-identical, structured adds skills.

The structured form is gated behind settings.structured_embedding_input so
routing the ~10 call sites through these builders is a no-op until a coordinated
corpus re-embed flips the flag.
"""
from app.services.embedding_inputs import (
    CV_TASK_TYPE,
    JOB_TASK_TYPE,
    build_cv_embedding_text,
    build_job_embedding_text,
    cv_task_type,
    job_task_type,
)


class TestLegacyMode:
    """Flag OFF must reproduce the pre-consolidation strings exactly."""

    def test_job_legacy_matches_old_fstring(self):
        # Old call sites used f"{title} {company or ''} {description}".
        assert build_job_embedding_text(
            title="Accountant", company="FNB", description="Do the books", structured=False
        ) == "Accountant FNB Do the books"

    def test_job_legacy_empty_company(self):
        assert build_job_embedding_text(
            title="Nurse", company=None, description="Care", structured=False
        ) == "Nurse  Care"  # two spaces where company was ''

    def test_job_legacy_ignores_skills_when_off(self):
        assert build_job_embedding_text(
            title="Dev", company="X", description="d",
            skills=["python"], location="Lusaka", structured=False
        ) == "Dev X d"

    def test_cv_legacy_is_raw_text(self):
        assert build_cv_embedding_text("  full CV text  ", structured=False) == "  full CV text  "

    def test_cv_legacy_none_is_empty(self):
        assert build_cv_embedding_text(None, structured=False) == ""

    def test_task_types_none_when_off(self):
        assert job_task_type(structured=False) is None
        assert cv_task_type(structured=False) is None


class TestStructuredMode:
    """Flag ON adds the discriminating signal (skills + location) and taskType."""

    def test_job_structured_includes_skills_and_location(self):
        text = build_job_embedding_text(
            title="Backend Engineer",
            company="ACME",
            description="Build APIs",
            skills=["Python", "FastAPI", "SQL"],
            location="Lusaka",
            structured=True,
        )
        assert "Job title: Backend Engineer" in text
        assert "Company: ACME" in text
        assert "Location: Lusaka" in text
        assert "Required skills: Python, FastAPI, SQL" in text
        assert "Description: Build APIs" in text

    def test_job_structured_omits_missing_pieces(self):
        text = build_job_embedding_text(
            title="Cleaner", company=None, description="", skills=None, structured=True
        )
        assert text == "Job title: Cleaner"

    def test_job_structured_drops_blank_skills(self):
        text = build_job_embedding_text(
            title="X", description="d", skills=["", "  ", "Excel"], structured=True
        )
        assert "Required skills: Excel" in text

    def test_task_types_set_when_on(self):
        assert job_task_type(structured=True) == JOB_TASK_TYPE == "RETRIEVAL_DOCUMENT"
        assert cv_task_type(structured=True) == CV_TASK_TYPE == "RETRIEVAL_QUERY"


def test_override_falls_back_to_settings(monkeypatch):
    """No explicit override reads settings.structured_embedding_input."""
    import app.services.embedding_inputs as mod

    class _S:
        structured_embedding_input = True

    monkeypatch.setattr(mod, "get_settings", lambda: _S())
    assert job_task_type() == "RETRIEVAL_DOCUMENT"
    assert "Required skills: Go" in build_job_embedding_text(
        title="T", description="d", skills=["Go"]
    )
