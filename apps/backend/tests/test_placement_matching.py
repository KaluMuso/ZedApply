"""Tests for placement-type match boosting."""
from app.services.placement_matching import apply_placement_boost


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
