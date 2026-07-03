"""Merge-only metadata writes for content_posts (no read-modify-write).

The admin review PATCH, asset generation, the asset-status poller and the
channel publisher all write to content_posts.metadata. Overwriting the whole
jsonb column from a copy fetched earlier in the request silently drops keys
written concurrently by the others (e.g. losing seedance_task_id makes a
generating video untrackable). All metadata writes go through this helper,
which merges the patch server-side in a single UPDATE via the
merge_content_post_metadata RPC (migration 170: metadata = metadata || patch).

If the RPC is not deployed (phantom-migration risk — see the ledger audit),
it falls back to re-read-and-merge immediately before the write: still a
race window, but a far smaller one than patching a stale fetched copy.
"""
from __future__ import annotations

import logging
from typing import Any

from supabase import Client

logger = logging.getLogger(__name__)


def merge_content_post_metadata(
    supabase: Client,
    post_id: str,
    patch: dict[str, Any],
) -> None:
    """Merge ``patch`` into content_posts.metadata without clobbering other keys."""
    if not patch:
        return
    try:
        supabase.rpc(
            "merge_content_post_metadata",
            {"p_post_id": post_id, "p_patch": patch},
        ).execute()
        return
    except Exception:
        logger.warning(
            "merge_content_post_metadata RPC failed; falling back to "
            "read-merge-write post_id=%s",
            post_id,
            exc_info=True,
        )
    res = (
        supabase.table("content_posts")
        .select("metadata")
        .eq("id", post_id)
        .limit(1)
        .execute()
    )
    current = dict((res.data[0].get("metadata") or {}) if res.data else {})
    current.update(patch)
    supabase.table("content_posts").update({"metadata": current}).eq(
        "id", post_id
    ).execute()
