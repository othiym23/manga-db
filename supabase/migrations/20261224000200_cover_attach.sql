-- cover_attach: the fetch queue, the list of volumes without a cover, and the
-- function that makes an uploaded image a volume's main cover (change
-- cover-attach, design D2, D4 and D7; ADR-006, ADR-007).

--
-- cover_fetcher: the role the fetcher service connects as. LOGIN, with no
-- password here: the owner sets it by hand on euterpe, as for the worker.
-- Roles are cluster-wide, so it may already exist.
--

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'cover_fetcher') THEN
        CREATE ROLE cover_fetcher LOGIN NOINHERIT;
    END IF;
END;
$$;

COMMENT ON ROLE cover_fetcher IS
'Cover fetcher: claims cover_fetch requests, downloads the image at the url and records the bytes or
the refusal. Reads and writes cover_fetch only (cover-attach D4; ADR-003 §2)';

ALTER ROLE cover_fetcher SET default_transaction_isolation = 'serializable';

--
-- cover_fetch
--

CREATE TYPE cover_fetch_state AS ENUM ('pending', 'fetching', 'done', 'refused');

COMMENT ON TYPE cover_fetch_state IS
'Where a cover_fetch request stands: pending (asked), fetching (claimed by the fetcher), done (bytes
kept) or refused (see cover_fetch_refusal) (cover-attach D4)';

CREATE TYPE cover_fetch_refusal AS ENUM (
    'bad_scheme',
    'private_address',
    'not_found',
    'not_image',
    'too_large',
    'timeout',
    'network'
);

COMMENT ON TYPE cover_fetch_refusal IS
'Why the fetcher refused a request: bad_scheme, private_address, not_found (any HTTP error; the
status is beside it), not_image, too_large, timeout or network (cover-attach D4)';

CREATE TABLE cover_fetch (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    体現形_id integer NOT NULL REFERENCES 体現形 (id) ON DELETE RESTRICT,
    -- Design D4 says ON DELETE CASCADE; RESTRICT is used instead (coordinator ruling, 2026-12-22), so no
    -- harness exemption is needed: a 体現形 with a request under a day old cannot be deleted until it goes.
    url text NOT NULL CHECK (url ~ '^https?://'),
    state cover_fetch_state NOT NULL DEFAULT 'pending',
    refusal cover_fetch_refusal,
    http_status integer,
    bytes bytea,
    mime text CHECK (mime IN ('image/png', 'image/jpeg', 'image/webp')),
    byte_size integer,
    final_url text,
    requested_at timestamptz NOT NULL DEFAULT now(),
    claimed_at timestamptz,
    finished_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT cover_fetch_done_check CHECK (state <> 'done' OR (bytes IS NOT NULL AND mime IS NOT NULL)),
    CONSTRAINT cover_fetch_refused_check CHECK (state <> 'refused' OR refusal IS NOT NULL),
    CONSTRAINT cover_fetch_pending_check CHECK (state <> 'pending' OR (bytes IS NULL AND refusal IS NULL)),
    UNIQUE (体現形_id, url, requested_at)
);

CREATE INDEX cover_fetch_体現形_id_idx ON cover_fetch (体現形_id);

COMMENT ON TABLE cover_fetch IS
'A request to fetch the image at a url as a cover for a 体現形, and the fetcher''s answer: the bytes,
or the reason it refused. The page inserts the request and polls state; the fetcher service claims
pending rows, and the page deletes its row once the cover is saved (cover-attach D4). The bytes live
only until then: rows finished more than a day ago are deleted. The key is the volume, the url and
the time of the request, since the same url may be asked again after a refusal. It is the app''s own
bookkeeping, so it has an English name; its key to 体現形 is RESTRICT like every other, so a volume with a
request under a day old cannot be deleted. Grants: authenticated may SELECT, DELETE and INSERT
(体現形_id, url) only; cover_fetcher may SELECT, DELETE and UPDATE the answer columns only (ADR-003 §2)
FD: id -> 体現形_id, url, state, refusal, http_status, bytes, mime, byte_size, final_url, requested_at, claimed_at, finished_at';

CREATE TRIGGER set_cover_fetch_modified_at BEFORE UPDATE ON cover_fetch
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

CREATE FUNCTION cover_fetch_notify() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_notify('cover_fetch', NEW.id::text);
    RETURN NULL;
END;
$$;

CREATE TRIGGER cover_fetch_notify AFTER INSERT ON cover_fetch
FOR EACH ROW EXECUTE FUNCTION cover_fetch_notify();

COMMENT ON FUNCTION cover_fetch_notify() IS
'Wakes the fetcher: notifies channel cover_fetch with the new request''s id (cover-attach D4)';

-- supabase/postgres's default privileges grant anon, authenticated and
-- service_role everything on new objects: revoke it all, then grant what D4
-- names. The identity column needs no sequence grant.
REVOKE ALL ON cover_fetch FROM anon, authenticated, service_role, discovery_worker, cover_fetcher;
REVOKE ALL ON FUNCTION cover_fetch_notify() FROM PUBLIC, anon, authenticated, service_role, discovery_worker;
GRANT SELECT, DELETE ON cover_fetch TO authenticated, cover_fetcher;
GRANT INSERT (体現形_id, url) ON cover_fetch TO authenticated;
GRANT UPDATE (
    state, refusal, http_status, bytes, mime, byte_size, final_url, claimed_at, finished_at
) ON cover_fetch TO cover_fetcher;

--
-- cover_gaps: volumes with no main 書影 and a copy the owner has, wants, has
-- queued, or holds digitally. One row per 体現形, though it may have copies in
-- several groups.
--

CREATE VIEW cover_gaps WITH (security_invoker = true) AS
SELECT
    s.体現形_id,
    s.著作の優先タイトル,
    s.巻次,
    s.出版社,
    s.シリーズ,
    s.isbn,
    g.groups,
    t.amazon_url,
    t.publisher_url,
    p.homepage_url
FROM 体現形 AS t
INNER JOIN LATERAL (
    SELECT
        array_remove(ARRAY[
            CASE WHEN bool_or(c.status IN ('purchased', 'shelved', 'boxed', 'stored')) THEN 'owned' END,
            CASE WHEN bool_or(c.status = 'want') THEN 'wanted' END,
            CASE WHEN bool_or(c.status = 'queued') THEN 'queued' END,
            CASE WHEN bool_or(c.status = 'digital-only') THEN 'digital' END
        ], NULL) AS groups -- noqa: RF04
    FROM 個別資料 AS c
    WHERE
        c.体現形_id = t.id
        AND c.status IN ('purchased', 'shelved', 'boxed', 'stored', 'want', 'queued', 'digital-only')
) AS g ON cardinality(g.groups) > 0
INNER JOIN 体現形_一覧 AS s ON t.id = s.体現形_id
INNER JOIN 出版社 AS p ON t.出版社_id = p.id
WHERE NOT EXISTS (
    SELECT 1 FROM 書影 AS cv
    WHERE cv.体現形_id = t.id AND cv.is_main
);

COMMENT ON VIEW cover_gaps IS
'One row per 体現形 with no main 書影 and at least one 個別資料 that is owned (purchased, shelved,
boxed, stored), want, queued or digital-only. groups lists which, in the order owned, wanted,
queued, digital; the links are the 体現形''s amazon_url and publisher_url and the 出版社''s
homepage_url, and the page falls back from them (cover-attach D2)';

REVOKE ALL ON cover_gaps FROM anon, authenticated, service_role, discovery_worker;
GRANT SELECT ON cover_gaps TO authenticated;

--
-- attach_main_cover
--

CREATE FUNCTION attach_main_cover("体現形_id" integer, image_path text, image_mime text)
RETURNS integer
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_id integer;
BEGIN
    SELECT cv.id INTO v_id
    FROM 書影 AS cv
    WHERE cv.体現形_id = attach_main_cover."体現形_id" AND cv.image_path = attach_main_cover.image_path;

    UPDATE 書影 AS cv SET is_main = false
    WHERE cv.体現形_id = attach_main_cover."体現形_id" AND cv.is_main AND cv.id IS DISTINCT FROM v_id;

    IF v_id IS NULL THEN
        INSERT INTO 書影 (体現形_id, image_path, image_mime, is_main)
        VALUES (attach_main_cover."体現形_id", attach_main_cover.image_path, attach_main_cover.image_mime, true)
        RETURNING id INTO v_id;
    ELSE
        UPDATE 書影 AS cv SET is_main = true WHERE cv.id = v_id;
    END IF;
    RETURN v_id;
END;
$$;

COMMENT ON FUNCTION attach_main_cover(integer, text, text) IS
'Makes image_path the 体現形''s main 書影 in one transaction: the old main is unmarked, and the new
row is inserted, or the volume''s existing row with that path is marked. Returns its id. Runs as
the caller, for authenticated only (cover-attach D7; ADR-003 §2)';

REVOKE ALL ON FUNCTION attach_main_cover(integer, text, text) FROM PUBLIC, anon, service_role, discovery_worker;
GRANT EXECUTE ON FUNCTION attach_main_cover(integer, text, text) TO authenticated;
