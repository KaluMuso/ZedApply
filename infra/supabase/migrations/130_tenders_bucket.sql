-- Migration: 130_tenders_bucket.sql
-- Description: Creates the tenders storage bucket for mirrored tender PDFs.

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'tenders',
    'tenders',
    TRUE,
    20971520, -- 20MB limit
    ARRAY['application/pdf']
)
ON CONFLICT (id) DO UPDATE SET
    public = EXCLUDED.public,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

-- ── Policies ───────────────────────────────────────────────────────────────

DROP POLICY IF EXISTS "Public can view tenders" ON storage.objects;
CREATE POLICY "Public can view tenders"
    ON storage.objects FOR SELECT
    TO public
    USING (bucket_id = 'tenders');

DROP POLICY IF EXISTS "Authenticated users can upload tenders" ON storage.objects;
CREATE POLICY "Authenticated users can upload tenders"
    ON storage.objects FOR INSERT
    TO authenticated
    WITH CHECK (bucket_id = 'tenders');

DROP POLICY IF EXISTS "Authenticated users can update tenders" ON storage.objects;
CREATE POLICY "Authenticated users can update tenders"
    ON storage.objects FOR UPDATE
    TO authenticated
    USING (bucket_id = 'tenders');
