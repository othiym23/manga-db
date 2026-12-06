-- Discovery bookkeeping: the sources discovery polls for each followed
-- 表現形 and the external identifiers it has already seen (spec
-- catalog/discovery-bookkeeping); the discovery_worker role, which adds
-- discovered volumes as pending and nothing else; SERIALIZABLE by default for
-- every writing role (ADR-007); and the cross-table rule functions hardened so
-- row-level security can neither block nor skip them.

--
-- Tables
--

-- Kinds of source a worker knows how to read. An enum: each kind needs worker
-- code, so a new kind is a code change anyway.
CREATE TYPE discovery_source_kind AS ENUM (
    'publisher_series_page',
    'ndl_search',
    'openbd'
);

CREATE TABLE discovery_source (
    id serial PRIMARY KEY,
    表現形_id integer NOT NULL REFERENCES 表現形 (id) ON DELETE RESTRICT,
    kind discovery_source_kind NOT NULL,
    locator text NOT NULL,
    enabled boolean NOT NULL DEFAULT true,
    needs_jp_egress boolean NOT NULL DEFAULT false,
    last_checked_at timestamptz,
    notes text,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT discovery_source_locator_check CHECK (btrim(locator) <> ''),
    CONSTRAINT discovery_source_natural_key UNIQUE (表現形_id, kind, locator)
);

-- 表現形_id is indexed by the leading column of discovery_source_natural_key.

COMMENT ON TABLE discovery_source IS
'A place discovery checks for new 巻 of one 表現形: a publisher series page, an NDL Search '
'query, an openBD lookup (spec catalog/discovery-bookkeeping)';
COMMENT ON COLUMN discovery_source.locator IS 'URL or query, as the worker for this kind reads it';
COMMENT ON COLUMN discovery_source.enabled IS
'Routine discovery skips a disabled source. Defaults to true, unlike the false default for '
'other booleans: a source is added to be checked';
COMMENT ON COLUMN discovery_source.needs_jp_egress IS
'Requests must leave through the Japanese exit (gluetun), because the site blocks non-JP '
'addresses (ADR-003 §4)';
COMMENT ON COLUMN discovery_source.last_checked_at IS
'When discovery last read this source; NULL until the first check';
COMMENT ON CONSTRAINT discovery_source_natural_key ON discovery_source IS
'Natural key: a kind and locator at most once per 表現形 (ADR-006 §2)';

CREATE TABLE seen_identifier (
    source_kind discovery_source_kind NOT NULL,
    identifier text NOT NULL,
    first_seen_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT seen_identifier_identifier_check CHECK (btrim(identifier) <> ''),
    PRIMARY KEY (source_kind, identifier)
);

COMMENT ON TABLE seen_identifier IS
'An external identifier (ISBN or publisher product code) a source kind has already returned, '
'so discovery adds only new volumes. Per kind, so openBD and NDL can each record one ISBN. '
'Record with INSERT … ON CONFLICT DO NOTHING';
COMMENT ON COLUMN seen_identifier.identifier IS
'As the worker normalizes it: an ISBN as 13 digits, a product code as the source prints it';

CREATE TRIGGER set_discovery_source_modified_at BEFORE UPDATE ON discovery_source
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_seen_identifier_modified_at BEFORE UPDATE ON seen_identifier
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

-- Sources routine discovery checks: enabled, and the 著作 still running
-- (連載中 or 休載). Least recently checked first.
CREATE VIEW due_discovery_source WITH (security_invoker = true) AS
SELECT
    s.id,
    s.表現形_id,
    e.著作_id,
    s.kind,
    s.locator,
    s.needs_jp_egress,
    s.last_checked_at
FROM discovery_source AS s
INNER JOIN 表現形 AS e ON s.表現形_id = e.id
INNER JOIN 著作 AS w ON e.著作_id = w.id
WHERE s.enabled AND w.連載状況 NOT IN ('完結', '打ち切り')
ORDER BY s.last_checked_at NULLS FIRST, s.id;

COMMENT ON VIEW due_discovery_source IS
'Routine discovery''s source list: enabled sources of 表現形 whose 著作 is not 完結 or '
'打ち切り, least recently checked first (spec catalog/discovery-bookkeeping)';

--
-- discovery_worker: adds discovered volumes, never as anything but pending.
-- NOLOGIN here; the deployment change gives it a login. Roles are
-- cluster-wide, so it may already exist.
--

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'discovery_worker') THEN
        CREATE ROLE discovery_worker NOLOGIN;
    END IF;
END;
$$;

COMMENT ON ROLE discovery_worker IS
'Discovery worker: reads the catalogue, adds 巻, 体現形 and pending 個別資料, records seen '
'identifiers and when it checked a source (spec catalog/discovery-bookkeeping)';

GRANT SELECT ON 著作, 表現形, edition_run, 巻, 体現形, 出版社, シリーズ, 結合商標,
体現形_シリーズ, 体現形_シリーズ_review, 体現形_結合商標,
discovery_source, seen_identifier, due_discovery_source TO discovery_worker;
GRANT INSERT ON 巻, 体現形, 体現形_シリーズ, 体現形_シリーズ_review, 個別資料, seen_identifier
TO discovery_worker;
GRANT UPDATE (last_checked_at) ON discovery_source TO discovery_worker;
GRANT USAGE ON SEQUENCE 巻_id_seq, 体現形_id_seq, 個別資料_id_seq TO discovery_worker;

-- supabase/postgres's default privileges grant anon, authenticated and
-- service_role everything on new tables. anon's access is the deployment
-- change's to decide (ADR-003), so it gets none here; authenticated and
-- service_role keep the same rights as on every other table: revoking them
-- here alone would be inconsistent, and the deployment change owns grants.
REVOKE ALL ON discovery_source, seen_identifier, due_discovery_source FROM anon;
REVOKE ALL ON SEQUENCE discovery_source_id_seq FROM anon;

--
-- 個別資料: discovery inserts pending copies only. A CHECK cannot tell who
-- inserts a row, so a row-level-security policy on discovery_worker does
-- (design: Discovery bookkeeping). The table's owner (postgres, which also has
-- BYPASSRLS here) and service_role (BYPASSRLS) are unaffected. Authenticated
-- sessions keep full access through owner_full_access. The PWA runs as anon
-- without user auth (ADR-003); anon has no policy, so no access, until the
-- deployment change adds its policies (design: Security). Migration
-- 20261206000900 corrects the policy's COMMENT to match.
--

ALTER TABLE 個別資料 ENABLE ROW LEVEL SECURITY;

CREATE POLICY discovery_inserts_pending ON 個別資料
FOR INSERT TO discovery_worker
WITH CHECK (status = 'pending');

CREATE POLICY owner_full_access ON 個別資料
FOR ALL TO authenticated
USING (true)
WITH CHECK (true);

COMMENT ON POLICY discovery_inserts_pending ON 個別資料 IS
'Discovery cannot want on the owner''s behalf: its copies enter as pending (ADR-003 §8)';
COMMENT ON POLICY owner_full_access ON 個別資料 IS
'Minimal: keeps the owner''s app (authenticated) as it was before row-level security. The '
'deployment change owns the app''s policies';

--
-- The cross-table rule functions (migration 20261206000100) and copy
-- numbering run with their owner's rights and a fixed search_path, so
-- row-level security or a caller's missing SELECT grant can neither block nor
-- silently skip a check.
--

CREATE OR REPLACE FUNCTION assert_体現形_シリーズ_rules(target integer)
RETURNS void
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    pub integer;
    member_series integer;
    member_pub integer;
    is_member boolean;
    mark_series integer;
    mark_pub integer;
BEGIN
    -- Row locks make a concurrent writer of any row read here wait, then
    -- re-check against committed state. The 体現形 row is locked FOR NO KEY
    -- UPDATE so two side-table writes for one 体現形 also serialize.
    SELECT t.出版社_id INTO pub FROM 体現形 AS t WHERE t.id = target FOR NO KEY UPDATE;
    IF NOT FOUND THEN
        -- Fail closed: a rule that cannot see its 体現形 must not pass.
        RAISE EXCEPTION 'シリーズ rules: 体現形 % not found', target
            USING ERRCODE = '23514';
    END IF;

    SELECT m.シリーズ_id, s.出版社_id
    INTO member_series, member_pub
    FROM 体現形_シリーズ AS m
    INNER JOIN シリーズ AS s ON m.シリーズ_id = s.id
    WHERE m.体現形_id = target
    FOR SHARE OF s;
    is_member := FOUND;

    IF is_member AND member_pub <> pub THEN
        RAISE EXCEPTION
            'シリーズ membership: シリーズ % belongs to 出版社 %, but 体現形 % links to 出版社 %',
            member_series, member_pub, target, pub
            USING ERRCODE = '23514';
    END IF;

    IF is_member AND EXISTS (SELECT 1 FROM 体現形_シリーズ_review AS r WHERE r.体現形_id = target) THEN
        RAISE EXCEPTION
            'シリーズ review: 体現形 % cannot be both a シリーズ member and awaiting シリーズ review',
            target
            USING ERRCODE = '23514';
    END IF;

    SELECT k.シリーズ_id, k.出版社_id
    INTO mark_series, mark_pub
    FROM 体現形_結合商標 AS r
    INNER JOIN 結合商標 AS k ON r.結合商標_id = k.id
    WHERE r.体現形_id = target
    FOR SHARE OF k;
    IF FOUND THEN
        IF is_member AND mark_series IS DISTINCT FROM member_series THEN
            RAISE EXCEPTION
                'recorded mark: the mark of 体現形 % must belong to its シリーズ %',
                target, member_series
                USING ERRCODE = '23514';
        ELSIF NOT is_member AND mark_pub IS DISTINCT FROM pub THEN
            RAISE EXCEPTION
                'recorded mark: 体現形 % has no シリーズ, so its mark must belong to its 出版社 %',
                target, pub
                USING ERRCODE = '23514';
        END IF;
    END IF;
END;
$$;

COMMENT ON FUNCTION assert_体現形_シリーズ_rules(integer) IS
'Raises 23514 unless 体現形 target meets the side-table rules: its シリーズ belongs to its '
'出版社; it is not both a member and under review; its recorded mark belongs to its シリーズ '
'or, with no シリーズ, to its 出版社 (ADR-006). Also raises 23514 when target is not found '
'(fail closed). SECURITY DEFINER, so row-level security cannot hide a row from it';

-- The trigger wrappers below are constraint triggers that a client may defer
-- to COMMIT. By then the transaction may have deleted the 体現形 a queued
-- check names. They run as the owner, which nothing is hidden from (postgres
-- has BYPASSRLS), so a missing row was deleted, and there is nothing left to
-- check: they skip it. Only the assert, called with a target that should
-- exist, fails closed.

CREATE OR REPLACE FUNCTION check_体現形_シリーズ()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = NEW.体現形_id) THEN
        PERFORM assert_体現形_シリーズ_rules(NEW.体現形_id);
    END IF;
    IF TG_OP = 'UPDATE' AND OLD.体現形_id <> NEW.体現形_id
        AND EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = OLD.体現形_id) THEN
        PERFORM assert_体現形_シリーズ_rules(OLD.体現形_id);
    END IF;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION check_体現形_シリーズ_review()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = NEW.体現形_id) THEN
        PERFORM assert_体現形_シリーズ_rules(NEW.体現形_id);
    END IF;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION check_体現形_結合商標()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = NEW.体現形_id) THEN
        PERFORM assert_体現形_シリーズ_rules(NEW.体現形_id);
    END IF;
    IF TG_OP = 'UPDATE' AND OLD.体現形_id <> NEW.体現形_id
        AND EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = OLD.体現形_id) THEN
        PERFORM assert_体現形_シリーズ_rules(OLD.体現形_id);
    END IF;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION check_体現形_出版社()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM 体現形 AS t WHERE t.id = NEW.id) THEN
        PERFORM assert_体現形_シリーズ_rules(NEW.id);
    END IF;
    RETURN NULL;
END;
$$;

-- check_体現形_シリーズ_delete is a BEFORE trigger and never deferred.
-- check_シリーズ_出版社 and check_結合商標_owner check only 体現形 still named
-- by a membership or mark row, which ON DELETE RESTRICT keeps alive.
ALTER FUNCTION check_体現形_シリーズ_delete() SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION check_シリーズ_出版社() SECURITY DEFINER SET search_path = public, pg_temp;
ALTER FUNCTION check_結合商標_owner() SECURITY DEFINER SET search_path = public, pg_temp;

-- Copy numbering (migration 20261206000350) reads the other copies of the
-- 体現形. Run as the caller, discovery_worker could not read them, and a
-- caller under a narrower policy would see too few and pick a taken number.
ALTER FUNCTION assign_個別資料_copy_number() SECURITY DEFINER;

-- Triggers invoke these regardless of EXECUTE; nobody else needs to call them.
-- supabase/postgres grants EXECUTE on new functions to anon, authenticated and
-- service_role explicitly, so revoke from them as well as from PUBLIC.
REVOKE EXECUTE ON FUNCTION
assert_体現形_シリーズ_rules(integer),
check_体現形_シリーズ(),
check_体現形_シリーズ_review(),
check_体現形_結合商標(),
check_体現形_シリーズ_delete(),
check_体現形_出版社(),
check_シリーズ_出版社(),
check_結合商標_owner(),
assign_個別資料_copy_number()
FROM PUBLIC, anon, authenticated, service_role;

--
-- Serializable by default for every writing role (ADR-007 §1). Role settings
-- are cluster-level: pg_dump --schema-only does not capture them, so manga.sql
-- does not show them. In supabase/postgres, postgres is not a superuser but
-- holds ADMIN OPTION on authenticator and authenticated, which is what these
-- statements need.
--

ALTER ROLE postgres SET default_transaction_isolation = 'serializable';
ALTER ROLE authenticator SET default_transaction_isolation = 'serializable';
ALTER ROLE authenticated SET default_transaction_isolation = 'serializable';
ALTER ROLE discovery_worker SET default_transaction_isolation = 'serializable';
