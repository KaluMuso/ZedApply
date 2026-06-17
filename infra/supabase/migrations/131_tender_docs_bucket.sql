-- Migration 130: tender-docs storage bucket for tender PDF scraping

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES ('tender-docs', 'tender-docs', false, 26214400, ARRAY['application/pdf'])
ON CONFLICT (id) DO NOTHING;
