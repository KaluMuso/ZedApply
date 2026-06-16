-- Migration: 128_cv_template_preferences.sql
-- Description: Adds CV template preferences, photo visibility toggle, and photo storage path to users table.
-- Creates the cv-photos storage bucket.

BEGIN;

-- ── 1. User preferences for CV styling ──────────────────────────────────
ALTER TABLE public.users
  ADD COLUMN IF NOT EXISTS cv_template_preference TEXT NOT NULL DEFAULT 'classic',
  ADD COLUMN IF NOT EXISTS cv_show_photo BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS cv_photo_storage_path TEXT;

-- Constraint to enforce valid template IDs: classic, modern, compact, executive, creative.
ALTER TABLE public.users
  DROP CONSTRAINT IF EXISTS users_cv_template_preference_check;

ALTER TABLE public.users
  ADD CONSTRAINT users_cv_template_preference_check
  CHECK (cv_template_preference IN ('classic', 'modern', 'compact', 'executive', 'creative'));

-- ── 2. Create cv-photos private storage bucket ─────────────────────────
-- 5 MB limit (5242880 bytes), allows only jpeg/png/webp
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES ('cv-photos', 'cv-photos', false, 5242880, ARRAY['image/jpeg', 'image/png', 'image/webp'])
ON CONFLICT (id) DO NOTHING;

COMMIT;
