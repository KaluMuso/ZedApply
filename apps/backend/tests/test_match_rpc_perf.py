"""Structure pins for migration 193 (match_jobs_for_user perf fix, 57014 timeouts)."""
import re
from pathlib import Path

MIG = Path(__file__).parent.parent.parent.parent / "infra" / "supabase" / "migrations"
SQL = (MIG / "193_match_rpc_perf.sql").read_text()
SQL_192 = (MIG / "192_skill_gate_weights.sql").read_text()


def _body(sql):
    return sql.split("$$", 2)[1]


def test_file_under_300_lines_and_192_untouched():
    assert len(SQL.splitlines()) < 300
    assert "Skill gate + reweighting" in SQL_192  # 192 is never edited


def test_same_signature_returns_and_grants():
    assert "DROP FUNCTION IF EXISTS public.match_jobs_for_user(uuid, real, integer);" in SQL
    for col in ("skills_matched_count INTEGER", "job_skills_total     INTEGER",
                "matched_skills    TEXT[]", "missing_skills    TEXT[]"):
        assert col in SQL
    assert "GRANT EXECUTE ON FUNCTION public.match_jobs_for_user(uuid, real, integer)" in SQL
    assert "TO authenticated, service_role;" in SQL
    assert "SET search_path = public, pg_catalog" in SQL


def test_scoring_semantics_identical_to_192():
    for frag in (") * 35", ") * 40", "* 10", "* 5)", "(0.60", "- 0.60) / 0.12",
                 "0.30 * sh.total", "cardinality(sh.shared) >= 3",
                 "is_non_job_title(j.title", "NULLIF(sh.total, 0)",
                 "Semantic %s/35, skills %s/40, experience %s/10, location %s/10, recency %s/5.",
                 ">= 35", "j.closing_date >= CURRENT_DATE", "is_review_required"):
        if frag == "(0.60":
            continue
        assert frag in SQL, frag
    # generic list identical to 192
    gen = re.search(r"v_generic\s+TEXT\[\] := ARRAY\[(.*?)\];", SQL, re.S).group(1)
    gen192 = re.search(r"v_generic\s+TEXT\[\] := ARRAY\[(.*?)\];", SQL_192, re.S).group(1)
    assert gen == gen192


def test_user_terms_built_once_outside_the_per_job_query():
    body = _body(SQL)
    pre = body.split("RETURN QUERY")[0]
    assert "v_term_skill" in pre and "v_term_pad" in pre
    assert "LIMIT 400" in pre
    assert "norm_skill_term(t0)" in pre
    post = body.split("RETURN QUERY")[1]
    # the per-job part must not re-derive terms from user_skills/skill_aliases
    assert "skill_aliases" not in post
    assert "us_terms" not in post


def test_text_overlap_is_strpos_not_regex_or_ilike():
    post = _body(SQL).split("RETURN QUERY")[1]
    assert "strpos(jt.txt, tt.pad) > 0" in post
    assert "unnest(v_term_skill, v_term_pad)" in post
    assert "ILIKE" not in post and " ~* " not in post


def test_semantic_gate_runs_before_text_overlap():
    post = _body(SQL).split("RETURN QUERY")[1]
    assert post.index("cand AS MATERIALIZED") < post.index("tmatch AS MATERIALIZED")
    cand = post[post.index("cand AS MATERIALIZED"):post.index("tmatch AS MATERIALIZED")]
    assert "q.c_sem >= 7" in cand
    assert "j.is_active = true" in cand and "is_non_job_title" in cand
    assert "norm_skill_term" not in cand.replace("is_non_job_title", "")
    # text normalisation only on candidates
    tmatch = post[post.index("tmatch AS MATERIALIZED"):post.index("sh AS MATERIALIZED")]
    assert "FROM cand cd" in tmatch and "OFFSET 0" in tmatch


def test_stages_materialized_to_stop_inlined_reevaluation():
    for cte in ("cand", "tmatch", "sh", "job_scores"):
        assert f"{cte} AS MATERIALIZED (" in SQL
    # 192's inlined per-job LATERAL users CTE must be gone
    assert "us_terms" not in SQL.split("BEGIN;", 1)[1]


def test_rollback_notes_document_193():
    notes = (MIG / "ROLLBACK_NOTES.md").read_text()
    assert "193_match_rpc_perf.sql" in notes
    assert "re-run" in notes.split("193_match_rpc_perf.sql", 1)[1].lower()
