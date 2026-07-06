"""Scrape accuracy guard: extracted apply_email must appear in the source text."""
import logging

from app.services.apply_email_guard import validate_extracted_apply_email
from app.services.deep_enrich import DeepEnrichRole, _sanitize_role_apply_emails


class TestValidateExtractedApplyEmail:
    def test_kept_when_present_case_insensitive(self):
        text = "Send your CV to Jobs@Company.co.zm before Friday."
        assert (
            validate_extracted_apply_email("jobs@company.co.zm", text)
            == "jobs@company.co.zm"
        )

    def test_dropped_when_absent(self, caplog):
        with caplog.at_level(logging.WARNING):
            result = validate_extracted_apply_email(
                "hr@company.com", "Apply via our careers portal.", context="unit"
            )
        assert result is None
        assert any("hr@company.com" in r.message for r in caplog.records)

    def test_none_and_blank_pass_through(self):
        assert validate_extracted_apply_email(None, "anything") is None
        assert validate_extracted_apply_email("  ", "anything") is None

    def test_empty_source_keeps_email(self):
        # No raw text to validate against — keep the email rather than
        # regress paths that don't retain source text.
        assert (
            validate_extracted_apply_email("jobs@company.co.zm", "")
            == "jobs@company.co.zm"
        )
        assert (
            validate_extracted_apply_email("jobs@company.co.zm", None)
            == "jobs@company.co.zm"
        )


class TestDeepEnrichRoleSanitizer:
    def _role(self, email: str | None) -> DeepEnrichRole:
        return DeepEnrichRole(
            title="Accountant",
            description_md="A long enough description of the accountant role.",
            apply_email=email,
        )

    def test_hallucinated_email_is_dropped(self):
        roles = [self._role("guessed@employer.com")]
        _sanitize_role_apply_emails(
            roles, "Apply online at https://employer.com/careers", "job-1"
        )
        assert roles[0].apply_email is None

    def test_real_email_survives(self):
        roles = [self._role("recruit@employer.com")]
        _sanitize_role_apply_emails(
            roles, "Email RECRUIT@employer.com with your CV.", "job-2"
        )
        assert roles[0].apply_email == "recruit@employer.com"
