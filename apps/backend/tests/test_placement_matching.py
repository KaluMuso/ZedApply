"""Tests for placement-type match boosting."""
from app.services.placement_matching import apply_placement_boost, match_row_score


def test_placement_boost_for_apprenticeship():
    rows = [
        {
            "job_id": "j1",
            "final_score": 60.0,
            "bonus_score": 2.0,
            "explanation": "Good skills fit",
            "jobs": {"employment_type": "apprenticeship", "title": "Apprentice Electrician"},
        },
        {
            "job_id": "j2",
            "final_score": 65.0,
            "bonus_score": 1.0,
            "jobs": {"employment_type": "full_time", "title": "Engineer"},
        },
    ]
    boosted = apply_placement_boost(rows, is_institution_student=True)
    assert boosted[0]["job_id"] == "j1"
    assert boosted[0]["final_score"] == 68.0
    assert "placement boost" in boosted[0]["explanation"]


def test_no_boost_for_non_students():
    rows = [
        {
            "job_id": "j1",
            "final_score": 60.0,
            "bonus_score": 2.0,
            "jobs": {"employment_type": "apprenticeship"},
        }
    ]
    result = apply_placement_boost(rows, is_institution_student=False)
    assert result[0]["final_score"] == 60.0


class TestMatchRowScore:
    """RPC rows carry final_score; stored rows carry score. Both must work —
    reading only "score" silently zeroed every RPC row (2026-07-06 audit F7)."""

    def test_reads_final_score_from_rpc_rows(self):
        assert match_row_score({"final_score": 72.5}) == 72.5

    def test_reads_score_from_stored_rows(self):
        assert match_row_score({"score": 61.0}) == 61.0

    def test_final_score_wins_when_both_present(self):
        assert match_row_score({"final_score": 70.0, "score": 55.0}) == 70.0

    def test_missing_and_garbage_values_are_zero(self):
        assert match_row_score({}) == 0.0
        assert match_row_score({"score": None}) == 0.0
        assert match_row_score({"final_score": "not-a-number"}) == 0.0
