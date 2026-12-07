-- Storage setup: buckets and their policy (change deploy-supabase-euterpe;
-- design: Storage). Applied by scripts/deploy/migrate.py --storage after the
-- migrations, at every deploy, so it must stay idempotent. It is not a
-- migration because the storage schema exists only once the Storage service
-- has started (checked 2026-12-06).
--
-- The bucket list matches scripts/deploy/storage_buckets.py: one private
-- bucket per table whose image_path points into it.

INSERT INTO storage.buckets (id, name, public) VALUES
    ('書影', '書影', false),
    ('同人誌_書影', '同人誌_書影', false),
    ('結合商標', '結合商標', false)
ON CONFLICT (id) DO NOTHING;

-- Only the signed-in owner with a second factor (aal2) reaches the objects
-- (ADR-003 §2, amended). The claims are read directly: auth.jwt() exists only
-- after Auth has run its own migrations.
DROP POLICY IF EXISTS manga_megami_owner_aal2 ON storage.objects;

CREATE POLICY manga_megami_owner_aal2 ON storage.objects
FOR ALL TO authenticated
USING (
    bucket_id IN ('書影', '同人誌_書影', '結合商標')
    AND coalesce(
        nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'aal',
        ''
    ) = 'aal2'
)
WITH CHECK (
    bucket_id IN ('書影', '同人誌_書影', '結合商標')
    AND coalesce(
        nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'aal',
        ''
    ) = 'aal2'
);
