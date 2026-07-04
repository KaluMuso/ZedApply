-- Migration: 174_social_cards_bucket.sql
-- Public bucket for locally-rendered social job-card images (Pillow renderer).
-- Replaces the Enterprise-only Canva autofill path for affordable plans:
-- app/services/job_card_renderer.py writes 1080x1080 PNGs here and serves the
-- public URL back to the admin Social page.

BEGIN;

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
    'social-cards',
    'social-cards',
    TRUE,
    5242880, -- 5 MB
    ARRAY['image/png', 'image/jpeg', 'image/webp']
)
ON CONFLICT (id) DO UPDATE SET
    public = EXCLUDED.public,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

DROP POLICY IF EXISTS "Public can view social cards" ON storage.objects;
CREATE POLICY "Public can view social cards"
    ON storage.objects FOR SELECT
    TO public
    USING (bucket_id = 'social-cards');

COMMIT;
