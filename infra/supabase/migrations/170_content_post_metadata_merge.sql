-- 170_content_post_metadata_merge.sql
--
-- PURPOSE (PR #419 bug-review follow-up — metadata read-modify-write key loss)
-- ---------------------------------------------------------------------------
-- Four backend writers touch public.content_posts.metadata: the admin review
-- PATCH (review_status/reviewed_at), generate-asset (seedance_task_id /
-- canva_design_id / asset_status), the asset-status poller, and the channel
-- publisher (channel_published_at / channel_publish_results). Each used to
-- fetch the row, mutate the dict in Python, and overwrite the whole jsonb
-- column — so concurrent writers silently dropped each other's keys (a lost
-- seedance_task_id makes a generating video untrackable; a lost reviewed_at
-- loses audit info).
--
-- This RPC makes metadata writes merge-only and atomic: a single UPDATE
-- using jsonb concatenation, so only the keys in p_patch are touched.
-- Backend callers go through app/services/content_post_metadata.py, which
-- falls back to read-merge-write if this function is not deployed yet.
--
-- Note: this does NOT guard against duplicate channel publishing — that is
-- the platform-column compare-and-swap in content_channel_publisher.py.

CREATE OR REPLACE FUNCTION public.merge_content_post_metadata(
    p_post_id UUID,
    p_patch JSONB
) RETURNS JSONB
LANGUAGE sql
SECURITY DEFINER
SET search_path = public
AS $$
    UPDATE public.content_posts
    SET metadata = COALESCE(metadata, '{}'::jsonb) || COALESCE(p_patch, '{}'::jsonb)
    WHERE id = p_post_id
    RETURNING metadata;
$$;

REVOKE ALL ON FUNCTION public.merge_content_post_metadata(UUID, JSONB) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.merge_content_post_metadata(UUID, JSONB) FROM anon;
REVOKE ALL ON FUNCTION public.merge_content_post_metadata(UUID, JSONB) FROM authenticated;
GRANT EXECUTE ON FUNCTION public.merge_content_post_metadata(UUID, JSONB) TO service_role;
