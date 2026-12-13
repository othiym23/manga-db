BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(46);

-- Discovery workers (migration 20261213000100; change discovery-workers,
-- design D5 and D12; spec platform/deployment, Scheduled worker runs on
-- euterpe; spec ingestion/discovery). The worker's narrowed write grants and
-- row-level security, its bookkeeping tables, the two ledger functions it may
-- call in schema ingest, and the owner's triage view.

-- postgres holds ADMIN on discovery_worker but not SET (see 060); granted
-- here, rolled back with the file.
GRANT discovery_worker TO postgres WITH INHERIT FALSE, SET TRUE;

-- Runs one statement as role r. pgTAP keeps its state in temporary tables
-- owned by postgres, so the role is switched only around the statement under
-- test; on error the enclosing subtransaction undoes the SET LOCAL.
CREATE FUNCTION pg_temp.as_role(r text, statement text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    EXECUTE format('SET LOCAL ROLE %I', r);
    EXECUTE statement;
    RESET ROLE;
END;
$$;

-- The same for a query returning one integer column, as a set.
CREATE FUNCTION pg_temp.as_role_ints(r text, query text)
RETURNS SETOF integer
LANGUAGE plpgsql
AS $$
BEGIN
    EXECUTE format('SET LOCAL ROLE %I', r);
    RETURN QUERY EXECUTE query;
    RESET ROLE;
END;
$$;

-- The same for a query returning one row of two text columns.
CREATE FUNCTION pg_temp.as_role_pair(r text, query text)
RETURNS TABLE (a text, b text)
LANGUAGE plpgsql
AS $$
BEGIN
    EXECUTE format('SET LOCAL ROLE %I', r);
    RETURN QUERY EXECUTE query;
    RESET ROLE;
END;
$$;

-- Fixtures: one 著作/表現形/run, two 巻 with a 体現形 each in one シリーズ.
-- 18040 was loaded from Airtable (it has a ledger source); 18041 was found
-- by discovery (none). Each has a pending copy; 18040 also a wanted one.
INSERT INTO 出版社 (id, native_name, english_name) VALUES (18000, '秋田書店', 'Akita Shoten');
INSERT INTO シリーズ (id, 出版社_id, name) VALUES (18001, 18000, '少年チャンピオン・コミックス');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (18010, '発見試験', '発見試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (18020, 18010, 'ja', true, '発見試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (18020, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(18030, 18020, '単行本', '1'),
(18031, 18020, '単行本', '2');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示, release_date) VALUES
(18040, 18030, '冊子', 18000, '通常版', '2026-11-01'),
(18041, 18031, '冊子', 18000, '通常版', '2026-12-08');
INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (18040, 18001), (18041, 18001);
INSERT INTO 個別資料 (id, 体現形_id, status, created_at) VALUES
(18050, 18040, 'pending', '2026-12-01'),
(18051, 18041, 'pending', '2026-12-01'),
(18052, 18040, 'want', '2026-12-01');

INSERT INTO ingest.load_target (target_table, target_key, from_source, written)
VALUES ('体現形', '{"id": 18040}', '{"isbn": null}', '{"isbn": null}');
INSERT INTO ingest.load_source (source_table, source_record, target_table, target_key)
VALUES ('漫画', 'recAAAAAAAAAAAAAA', '体現形', '{"id": 18040}');

--
-- Bookkeeping tables (design D1, D5)
--

SELECT has_table('discovery_harvest', 'discovery_harvest exists');
SELECT col_is_pk('discovery_harvest', 'set_spec', 'discovery_harvest is keyed by set_spec');
SELECT has_table('isbn_lookup_attempt', 'isbn_lookup_attempt exists');
SELECT col_is_pk('isbn_lookup_attempt', '体現形_id', 'isbn_lookup_attempt is keyed by 体現形_id');
SELECT fk_ok('isbn_lookup_attempt', '体現形_id', '体現形', 'id', 'isbn_lookup_attempt references 体現形');

SELECT throws_ok(
    $$INSERT INTO isbn_lookup_attempt (体現形_id, attempted_at, outcome) VALUES (18040, now(), 'maybe')$$,
    '23514',
    NULL,
    'outcome is one of set, review, no-match, failed'
);

--
-- discovery_worker: what it may and may not write (spec platform/deployment)
--

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'INSERT INTO 個別資料 (体現形_id, status) VALUES (18041, ''want'')')$$,
    '42501',
    NULL,
    'The worker cannot want on the owner''s behalf'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'INSERT INTO 個別資料 (体現形_id, status) VALUES (18041, ''pending'')')$$,
    'The worker adds a pending copy'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        INSERT INTO discovery_source (表現形_id, kind, locator)
        VALUES (18020, 'publisher_series_page', 'https://example.jp/s/1')
    $sql$)$$,
    '42501',
    NULL,
    'The worker cannot add a publisher page source'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        INSERT INTO discovery_source (表現形_id, kind, locator)
        VALUES (18020, 'ndl_search', 'title=テスト&publisher=テスト社')
    $sql$)$$,
    'The worker adds an ndl_search source'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        UPDATE discovery_source SET last_checked_at = now() WHERE 表現形_id = 18020
    $sql$)$$,
    'The worker records when it checked a source (row-level security lets it see the row)'
);

SELECT is(
    (SELECT count(*)::integer FROM discovery_source WHERE 表現形_id = 18020 AND last_checked_at IS NOT NULL),
    1,
    'The worker''s last_checked_at update reached the row'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'UPDATE 体現形 SET 版表示 = ''特装版'' WHERE id = 18041')$$,
    '42501',
    NULL,
    'The worker cannot edit other columns'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'UPDATE 体現形 SET isbn = ''9784253021432'' WHERE id = 18041')$$,
    'The worker can fill an ISBN'
);

SELECT is(
    (SELECT isbn FROM 体現形 WHERE id = 18041),
    '9784253021432',
    'The ISBN update reached the row'
);

-- The guard (migration 20261213000200; design D5): the worker fills an ISBN,
-- and never changes or clears one that is set. 18041 now has one.
SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'UPDATE 体現形 SET isbn = ''9784253021425'' WHERE id = 18041')$$,
    '42501',
    'discovery_worker may only fill a missing ISBN: 体現形 18041 already has one',
    'The worker cannot change an ISBN that is set'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'UPDATE 体現形 SET isbn = NULL WHERE id = 18041')$$,
    '42501',
    'discovery_worker may only fill a missing ISBN: 体現形 18041 already has one',
    'The worker cannot clear an ISBN'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'UPDATE 体現形 SET isbn = ''9784253021432'' WHERE id = 18041')$$,
    'The worker can set the same ISBN again'
);

-- The ISBN-10 form of the same book normalizes to the stored value, so the
-- guard must compare after normalization.
SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'UPDATE 体現形 SET isbn = ''4253021433'' WHERE id = 18041')$$,
    'The worker can set the ISBN-10 form of the same ISBN'
);

SELECT lives_ok(
    $$UPDATE 体現形 SET isbn = '9784065000014' WHERE id = 18041$$,
    'The owner (postgres) can still change an ISBN'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'INSERT INTO discovery_harvest VALUES (''jpro-book'', now())')$$,
    'The worker records harvest progress'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'UPDATE discovery_harvest SET harvested_through = now()')$$,
    'The worker advances harvest progress'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        INSERT INTO isbn_lookup_attempt (体現形_id, attempted_at, outcome)
        VALUES (18040, now(), 'no-match')
        ON CONFLICT (体現形_id) DO UPDATE
        SET attempted_at = excluded.attempted_at, outcome = excluded.outcome
    $sql$)$$,
    'The worker records an ISBN lookup attempt (upsert)'
);

SELECT results_eq(
    $$SELECT * FROM pg_temp.as_role_ints('discovery_worker',
        'SELECT count(*)::int FROM 個別資料 WHERE status IN (''want'', ''queued'')')$$,
    ARRAY[1],
    'The worker reads 個別資料 status (row-level security lets it see every row)'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', 'SELECT notes FROM 個別資料')$$,
    '42501',
    NULL,
    'The worker reads only 体現形_id and status of 個別資料'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'UPDATE 個別資料 SET status = ''want'' WHERE id = 18051')$$,
    '42501',
    NULL,
    'The worker cannot change a copy''s status'
);

--
-- Row-level security on discovery_source
--

SELECT ok(
    (SELECT relrowsecurity FROM pg_class WHERE oid = 'discovery_source'::regclass),
    'discovery_source has row-level security enabled'
);

SELECT policies_are(
    'public',
    'discovery_source',
    ARRAY['owner_full_access', 'discovery_reads_sources', 'discovery_inserts_ndl_search',
          'discovery_updates_checked'],
    'discovery_source has the owner policy and the three worker policies'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', $sql$
        INSERT INTO discovery_source (表現形_id, kind, locator)
        VALUES (18020, 'publisher_series_page', 'https://example.jp/s/2')
    $sql$)$$,
    'The owner (authenticated) still adds any kind of source'
);

--
-- Schema ingest: two functions, no tables (design D5)
--

SELECT ok(has_schema_privilege('discovery_worker', 'ingest', 'USAGE'), 'discovery_worker has USAGE on ingest');
SELECT ok(
    has_function_privilege('discovery_worker', 'ingest.note_isbn_set(integer, text)', 'EXECUTE'),
    'discovery_worker may run ingest.note_isbn_set'
);
SELECT ok(
    has_function_privilege('discovery_worker', 'ingest.source_of(text, integer)', 'EXECUTE'),
    'discovery_worker may run ingest.source_of'
);
SELECT set_eq(
    $$SELECT p.oid::regprocedure::text
      FROM pg_proc AS p
      WHERE p.pronamespace = 'ingest'::regnamespace
        AND has_function_privilege('discovery_worker', p.oid, 'EXECUTE')$$,
    ARRAY['ingest.note_isbn_set(integer,text)', 'ingest.source_of(text,integer)'],
    'discovery_worker may run exactly the two D5 functions in ingest'
);
SELECT ok(
    NOT has_function_privilege('authenticated', 'ingest.note_isbn_set(integer, text)', 'EXECUTE'),
    'authenticated may not run ingest.note_isbn_set'
);
SELECT ok(
    NOT has_function_privilege('authenticated', 'ingest.source_of(text, integer)', 'EXECUTE'),
    'authenticated may not run ingest.source_of'
);
SELECT is_empty(
    $$SELECT r.rolname || ' ' || p.oid::regprocedure
      FROM pg_proc AS p, pg_roles AS r
      WHERE p.pronamespace = 'ingest'::regnamespace
        AND r.rolname IN ('anon', 'authenticated', 'service_role')
        AND has_function_privilege(r.oid, p.oid, 'EXECUTE')$$,
    'No API role may run any function in ingest'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', 'SELECT * FROM ingest.load_source')$$,
    '42501',
    NULL,
    'discovery_worker still cannot read ingest.load_source'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', 'SELECT * FROM ingest.load_target')$$,
    '42501',
    NULL,
    'discovery_worker still cannot read ingest.load_target'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker',
        'SELECT ingest.note_isbn_set(18040, ''9784253021425'')')$$,
    'discovery_worker records an ISBN it set in the ledger'
);

SELECT is(
    (SELECT written ->> 'isbn' FROM ingest.load_target WHERE target_table = '体現形' AND target_key = '{"id": 18040}'),
    '9784253021425',
    'note_isbn_set writes the ISBN into the ledger''s written values'
);

SELECT results_eq(
    $$SELECT * FROM pg_temp.as_role_pair('discovery_worker',
        'SELECT * FROM ingest.source_of(''体現形'', 18040)')$$,
    $$VALUES ('漫画'::text, 'recAAAAAAAAAAAAAA'::text)$$,
    'source_of returns the Airtable table and record of a loaded row'
);

SELECT is_empty(
    $$SELECT * FROM pg_temp.as_role_pair('discovery_worker',
        'SELECT * FROM ingest.source_of(''体現形'', 18041)')$$,
    'source_of returns no row for a row with no ledger source'
);

SELECT ok(
    NOT has_function_privilege('anon', 'is_loaded_manifestation(integer)', 'EXECUTE')
    AND NOT has_function_privilege('service_role', 'is_loaded_manifestation(integer)', 'EXECUTE')
    AND has_function_privilege('authenticated', 'is_loaded_manifestation(integer)', 'EXECUTE')
    AND has_function_privilege('discovery_worker', 'is_loaded_manifestation(integer)', 'EXECUTE'),
    'is_loaded_manifestation is executable by authenticated and discovery_worker only'
);

--
-- The triage view (design D12)
--

SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', 'SELECT * FROM discovery_candidates')$$,
    'The owner (authenticated) reads discovery_candidates'
);

-- The worker's pending copy of 18041 (created now) and then 18051 (created
-- 2026-12-01, with a larger id): newest first by created_at, not by id. Not
-- 18050 (its 体現形 18040 was loaded) nor 18052 (want).
SELECT results_eq(
    $$SELECT * FROM pg_temp.as_role_ints('authenticated',
        'SELECT 個別資料_id FROM discovery_candidates WHERE 体現形_id IN (18040, 18041)')$$,
    ARRAY[
        (SELECT id FROM 個別資料 WHERE 体現形_id = 18041 AND status = 'pending' AND id <> 18051),
        18051
    ],
    'discovery_candidates lists pending copies with no ledger source, newest first'
);

SELECT unalike(
    col_description(
        'edition_run'::regclass,
        (SELECT attnum FROM pg_attribute WHERE attrelid = 'edition_run'::regclass AND attname = '既刊')
    ),
    '%by discovery%',
    'edition_run.既刊 no longer claims discovery maintains it'
);

SELECT * FROM finish(true);
ROLLBACK;
