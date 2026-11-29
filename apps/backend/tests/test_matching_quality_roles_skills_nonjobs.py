"""Matching-quality fixes: target-role relevance, text skill fallback, non-job exclusion."""
from pathlib import Path

import pytest

from app.services.job_skill_text_fallback import (
    attach_text_fallback_skills,
    build_vocabulary,
    extract_skill_ids,
    normalize_text,
)
from app.services.matching import apply_preferences_to_match
from app.services.non_job_listing import is_non_job_listing, job_row_is_non_job
from app.services.role_relevance import role_title_relevance

ROLES = [
    "Economist – Cash Management Unit",
    "Monitoring, Evaluation, Accountability and Learning (MEAL) Officer",
    "Planner",
]
MIGRATION = (
    Path(__file__).resolve().parents[3]
    / "infra/supabase/migrations/188_match_skills_text_fallback_non_job_exclusion.sql"
)


# ---- role relevance -------------------------------------------------------
@pytest.mark.parametrize(
    "title,minimum",
    [
        ("Monitoring & Evaluation Officer", 0.85),
        ("Senior Economist", 0.5),
        ("Economist - Debt Management", 0.5),
        ("Projects and Planning Engineer", 0.5),
        ("Economist – Cash Management Unit", 1.0),
    ],
)
def test_role_relevance_positive(title, minimum):
    score, role = role_title_relevance(title, ROLES)
    assert score >= minimum and role


@pytest.mark.parametrize(
    "title",
    ["Procurement Coordinator", "Administrative Programme Assistant", "Conservation Development Officer"],
)
def test_role_relevance_negative(title):
    assert role_title_relevance(title, ROLES)[0] == 0.0


def test_role_relevance_empty_inputs():
    assert role_title_relevance(None, ROLES) == (0.0, None)
    assert role_title_relevance("Economist", []) == (0.0, None)


def test_preferences_boost_uses_fuzzy_role():
    prefs = {"target_roles": ROLES}
    boosted, _, note = apply_preferences_to_match(
        base_score=60.0, base_bonus=0.0, job={"title": "Monitoring & Evaluation Officer"}, preferences=prefs
    )
    flat, _, no_note = apply_preferences_to_match(
        base_score=60.0, base_bonus=0.0, job={"title": "Procurement Coordinator"}, preferences=prefs
    )
    assert boosted > 63 and "target role match" in note
    assert flat == 60.0 and no_note is None


# ---- non-job listings -----------------------------------------------------
@pytest.mark.parametrize(
    "title",
    [
        "Consulting 101: Free 3-Month Skills Programme",
        "Free Online Webinar on Public Budgeting",
        "Chevening Scholarship 2027",
        "Data Analysis Short Course - Enrol now",
    ],
)
def test_non_job_detected(title):
    assert is_non_job_listing(title)


@pytest.mark.parametrize(
    "title",
    ["Economist", "Programme Manager - Health", "Senior Programme Officer", "Training Officer", "Accountant"],
)
def test_real_jobs_not_flagged(title):
    assert not is_non_job_listing(title)


def test_internship_type_opt_in_not_excluded():
    assert not is_non_job_listing("Graduate Trainee - Finance", "internship")
    assert job_row_is_non_job({"title": "Free Skills Programme", "employment_type": "full_time"})
    assert not job_row_is_non_job(None)


# ---- text skill fallback --------------------------------------------------
SKILLS = [
    {"id": "s1", "name": "Economics"},
    {"id": "s2", "name": "Monitoring and Evaluation"},
    {"id": "s3", "name": "Kobo Toolbox"},
    {"id": "s4", "name": "Communication"},
    {"id": "s5", "name": "GIS"},
]
ALIASES = [{"alias": "M&E", "skill_id": "s2"}, {"alias": "kobo", "skill_id": "s3"}]


def test_vocabulary_excludes_generic_and_short():
    vocab = build_vocabulary(SKILLS + [{"id": "x", "name": "R"}], ALIASES)
    assert "communication" not in vocab and "r" not in vocab
    assert vocab["gis"] == "s5" and vocab["m e"] == "s2"


def test_extract_skill_ids_from_text():
    vocab = build_vocabulary(SKILLS, ALIASES)
    ids = extract_skill_ids(
        vocab,
        title="Monitoring and Evaluation Officer",
        description="Use Kobo for surveys and strong communication; economics degree.",
        requirements=["GIS mapping"],
    )
    assert set(ids) == {"s2", "s3", "s1", "s5"}
    assert extract_skill_ids(vocab, title="Procurement Coordinator", description="buy things") == []


def test_normalize_matches_sql_normaliser():
    assert normalize_text("  Data/Analysis, C++ & N8N! ") == "data analysis c++ n8n"


class _Res:
    def __init__(self, data):
        self.data = data


class _FakeSb:
    def __init__(self, existing):
        self.existing = existing
        self.inserted = []

    def table(self, name):
        self._t = name
        return self

    def select(self, *_):
        return self

    def eq(self, *_):
        return self

    def limit(self, *_):
        return self

    def insert(self, row):
        self.inserted.append(row)
        return self

    def execute(self):
        return _Res([] if self.inserted else self.existing)


def test_attach_fallback_inserts_when_no_links_and_skips_when_present():
    vocab = build_vocabulary(SKILLS, ALIASES)
    sb = _FakeSb(existing=[])
    n = attach_text_fallback_skills(sb, "j1", title="Economics Analyst", description="GIS and kobo", vocab=vocab)
    assert n == 3 and {r["skill_id"] for r in sb.inserted} == {"s1", "s5", "s3"}
    sb2 = _FakeSb(existing=[{"skill_id": "s1"}])
    assert attach_text_fallback_skills(sb2, "j1", title="Economics Analyst", description="GIS", vocab=vocab) == 0
    assert sb2.inserted == []


# ---- migration pins -------------------------------------------------------
def test_migration_188_pins():
    sql = MIGRATION.read_text()
    assert "CREATE FUNCTION public.match_jobs_for_user" in sql
    assert "is_non_job_title(j.title" in sql
    assert "us_terms" in sql and "skill_aliases" in sql
    assert "GREATEST(" in sql and "3.0::REAL" in sql
    assert "* 25" in sql and "* 50" in sql and "compute_experience_score" in sql
    assert "sem_score >= 10" in sql
    assert "GRANT EXECUTE ON FUNCTION public.match_jobs_for_user" in sql
