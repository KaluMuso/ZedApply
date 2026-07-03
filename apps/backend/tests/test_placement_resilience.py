"""Placement boost must never break core matching.

Regression tests for the 2026-06-25 → 2026-07-02 outage: prod was missing the
institution_members table (skills-pipeline migrations marked applied but never
executed), so user_is_institution_student raised inside run_matching_for_user
and every nightly batch user errored (match_batch_runs.error_count 11-12,
matches_created 0).
"""

from __future__ import annotations

import asyncio

from app.services.placement_matching import user_is_institution_student


class _RaisingTable:
    def select(self, *args, **kwargs):
        return self

    def eq(self, *args, **kwargs):
        return self

    def limit(self, *args, **kwargs):
        return self

    def execute(self):
        raise RuntimeError("relation \"public.institution_members\" does not exist")


class _RaisingSupabase:
    def table(self, name):
        assert name == "institution_members"
        return _RaisingTable()


class _EmptyTable(_RaisingTable):
    def execute(self):
        class _Res:
            data: list = []

        return _Res()


class _EmptySupabase:
    def table(self, name):
        return _EmptyTable()


def test_missing_institution_table_returns_false_instead_of_raising():
    result = asyncio.run(user_is_institution_student("user-1", _RaisingSupabase()))
    assert result is False


def test_no_membership_returns_false():
    result = asyncio.run(user_is_institution_student("user-1", _EmptySupabase()))
    assert result is False
