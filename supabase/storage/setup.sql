-- Storage setup: buckets and their policy (change deploy-supabase-euterpe;
-- design: Storage). Applied by scripts/deploy/migrate.py --storage after the
-- migrations, at every deploy, so it must stay idempotent. It is not a
-- migration because the storage schema exists only once the Storage service
-- has started (checked 2026-12-06).
--
-- The bucket list matches scripts/deploy/storage_buckets.py: one private
-- bucket per table whose image_path points into it, named with the table's
-- English glossary name: storage-api accepts only ASCII bucket names.

INSERT INTO storage.buckets (id, name, public) VALUES
    ('cover_image', 'cover_image', false),
    ('doujinshi_cover_image', 'doujinshi_cover_image', false),
    ('composite_mark', 'composite_mark', false)
ON CONFLICT (id) DO NOTHING;

-- Only the signed-in owner with a second factor (aal2) reaches the objects
-- (ADR-003 §2, amended). The claims are read directly: auth.jwt() exists only
-- after Auth has run its own migrations.
DROP POLICY IF EXISTS manga_megami_owner_aal2 ON storage.objects;

CREATE POLICY manga_megami_owner_aal2 ON storage.objects
FOR ALL TO authenticated
USING (
    bucket_id IN ('cover_image', 'doujinshi_cover_image', 'composite_mark')
    AND coalesce(
        nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'aal',
        ''
    ) = 'aal2'
)
WITH CHECK (
    bucket_id IN ('cover_image', 'doujinshi_cover_image', 'composite_mark')
    AND coalesce(
        nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'aal',
        ''
    ) = 'aal2'
);
