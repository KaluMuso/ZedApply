-- Migration: 155_student_ids_storage_bucket.sql
-- Private bucket for student ID verification photos (PR U1/U2).

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
  'student-ids',
  'student-ids',
  false,
  5242880,
  ARRAY['image/jpeg', 'image/png', 'image/webp']
)
ON CONFLICT (id) DO NOTHING;
