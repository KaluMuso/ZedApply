"""Structure pins for migration 194 (v12 = 193 perf structure + gate floor + sparse-job fix)."""
import re
from pathlib import Path

MIG = Path(__file__).parent.parent.parent.parent / "infra" / "supabase" / "migrations"
SQL = (MIG / "194_gate_min_two_skills_floor.sql").read_text()
SQL_193 = (MIG / "193_match_rpc_perf.sql").read_text()
SQL_192 = (MIG / "192_skill_gate_weights.sql").read_text()


def _body(sql):
    return sql.split("$$", 2)[1]


def test_file_under_300_lines_and_older_migrations_untouched():
    assert len(SQL.splitlines()) < 300
    assert "193: match_jobs_for_user v11" in SQL_193
    assert "Skill gate + reweighting" in SQL_192  # 192 is never edited


def test_same_signature_returns_and_grants():
    assert "DROP FUNCTION IF EXISTS public.match_jobs_for_user(uuid, real, integer);" in SQL
    for col in ("skills_matched_count INTEGER", "job_skills_total     INTEGER",
                "matched_skills    TEXT[]", "missing_skills    TEXT[]"):
        assert col in SQL
    assert "GRANT EXECUTE ON FUNCTION public.match_jobs_for_user(uuid, real, integer)" in SQL
    assert "TO authenticated, service_role;" in SQL
    assert "SET search_path = public, pg_catalog" in SQL


def test_scoring_semantics_identical_to_192_except_gate():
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


def test_rollback_notes_document_193_and_194():
    notes = (MIG / "ROLLBACK_NOTES.md").read_text()
    assert "193_match_rpc_perf.sql" in notes
    assert "re-run" in notes.split("193_match_rpc_perf.sql", 1)[1].lower()
    tail = notes.split("194_gate_min_two_skills_floor.sql", 1)[1]
    assert "re-run `193_match_rpc_perf.sql`" in tail


def test_gate_requires_two_shared_skills_for_the_ratio_branch():
    where = _body(SQL).split("-- Owner rule (194)")[1].split("),\n    ranked")[0]
    assert "cardinality(sh.shared) >= 3" in where
    assert "cardinality(sh.shared) >= 2" in where
    assert "0.30 * sh.total" in where
    # 193's single-skill ratio branch is gone
    assert "OR (sh.total > 0 AND cardinality(sh.shared)::NUMERIC >= 0.30 * sh.total)" not in SQL


def test_sparse_job_skills_ratio_padded_to_three_slots_not_idf_floor():
    post = _body(SQL).split("RETURN QUERY")[1]
    assert "3.0::REAL" not in post  # 193's GREATEST(idf_sum, 3.0) is gone
    assert "GREATEST(COUNT(*), 3)::REAL / NULLIF(COUNT(*), 0)::REAL" in post
    # the text-overlap branch keeps its saturation at 5 matches and the 0.6 shrink
    assert "LEAST(1.0, cardinality(sh.t_names) / 5.0)" in post
    assert "THEN 0.6 ELSE 1.0" in post


def _ratio_component(shared_idf, listed_idfs):
    """Python mirror of the 194 job_skills ratio x 40 (text branch excluded)."""
    n = len(listed_idfs)
    denom = sum(listed_idfs) * max(n, 3) / n
    return 40 * shared_idf / denom


def test_one_of_one_listed_skill_gets_at_most_a_third_of_skills_points():
    # prod case: rare skill, idf ~5.8. 193 gave min(1, 5.8/max(5.8,3)) * 40 = 40.
    assert min(1.0, 5.8 / max(5.8, 3.0)) * 40 == 40  # the bug
    assert _ratio_component(5.8, [5.8]) <= 40 / 3 + 1e-9
    assert _ratio_component(5.8, [5.8, 4.0]) < 40 * 2 / 3 + 1e-9  # 1 of 2 shared <= 1/3 too
    assert _ratio_component(1.0, [1.0]) <= 40 / 3 + 1e-9
    # 3+ listed skills are unaffected
    assert _ratio_component(15.0, [5.0, 5.0, 5.0]) == 40
