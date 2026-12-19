BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(25);

-- Origin records for 体現形 and 個別資料 (migration 20261219000100; change
-- receipt-details, design D22; spec catalog/provenance). check_origin runs
-- from deferred constraint triggers (origin_check): pg_temp.flush fires them
-- as a commit would, and pg_temp.at_commit runs statements and then flushes,
-- so a statement that is refused only at commit can be tested (its writes
-- roll back with the error).

-- postgres holds ADMIN on discovery_worker but not SET (see 060); granted
-- here, rolled back with the file.
GRANT discovery_worker TO postgres WITH INHERIT FALSE, SET TRUE;

-- Runs a statement as role r with the given JWT claims, as PostgREST would.
CREATE FUNCTION pg_temp.as_role(r text, claims text, statement text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM set_config('request.jwt.claims', claims, true);
    EXECUTE format('SET LOCAL ROLE %I', r);
    EXECUTE statement;
    RESET ROLE;
END;
$$;

-- Fires the pending deferred checks, as a commit would, then defers
-- origin_check (check_origin's triggers) and purchase_line_check
-- (check_purchase_line's) again for the next case.
CREATE FUNCTION pg_temp.flush()
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    SET CONSTRAINTS ALL IMMEDIATE;
    SET CONSTRAINTS origin_check, purchase_line_check DEFERRED;
END;
$$;

CREATE FUNCTION pg_temp.at_commit(statements text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    EXECUTE statements;
    PERFORM pg_temp.flush();
END;
$$;

-- Fixtures: one 著作's 巻 1 to 8; 巻 1 to 6 each with a 体現形 (巻 7's and 8's
-- come later: 34046 for the grants, 34047 for the lane row).
--   34040  harvested: discovery, with a harvest row naming run 34090
--   34041  manual, written a day ago (the correction case)
--   34042  manual, written a day ago (the correction missing its side row)
--   34043, 34045  no origin written: manual at the first flush
--   34044  airtable_load (紙単行本)
INSERT INTO 出版社 (id, native_name, english_name) VALUES (34000, '角川', 'Kadokawa');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (34010, '由来試験', '由来試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (34020, 34010, 'ja', true, '由来試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (34020, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次)
SELECT 34030 + n, 34020, '単行本', (n + 1)::text FROM generate_series(0, 7) AS n;
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示)
SELECT 34040 + n, 34030 + n, '冊子', NULL, 34000, '通常版' FROM generate_series(0, 5) AS n;
INSERT INTO ndl_run (id, client, started_at, options) VALUES (34090, 'discover', now(), '{}');
INSERT INTO discovery_source (id, 表現形_id, kind, locator) VALUES (34091, 34020, 'ndl_search', '由来試験');
INSERT INTO release_origin (体現形_id, source, originated_at) VALUES
(34040, 'discovery', now()),
(34044, 'airtable_load', now());
INSERT INTO release_origin_harvest (体現形_id, ndl_run_id, record_identifier)
VALUES (34040, 34090, 'oai:ndlsearch.ndl.go.jp:R100000137-I9784049525755');
INSERT INTO release_origin_airtable (体現形_id, source_table, airtable_record)
VALUES (34044, '紙単行本', 'recAAAAAAAAAAAAAA');
-- 34041's created_by is not the session's, so "created_by unchanged" below
-- can fail.
INSERT INTO release_origin (体現形_id, source, originated_at, created_by, created_at, modified_at)
SELECT
    id, 'manual', now() - interval '1 day', CASE WHEN id = 34041 THEN 'discovery_worker' ELSE 'postgres' END,
    now() - interval '1 day', now() - interval '1 day'
FROM 体現形 WHERE id IN (34041, 34042);
-- A copy made by hand of the harvested 体現形, with no origin written.
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (34050, 34040, 'shelved');
SELECT pg_temp.flush();

SELECT set_eq(
    $$SELECT c.conrelid::regclass::text || ':' || array_to_string(array(
            SELECT a.attname::text
            FROM unnest(c.conkey) WITH ORDINALITY AS k (attnum, n)
            INNER JOIN pg_attribute AS a ON a.attrelid = c.conrelid AND a.attnum = k.attnum
            ORDER BY k.n
        ), ',')
      FROM pg_constraint AS c
      WHERE c.contype = 'p' AND c.connamespace = 'public'::regnamespace
        AND c.conrelid::regclass::text LIKE '%origin%'$$,
    ARRAY[
        'release_origin:体現形_id', 'item_origin:個別資料_id',
        'release_origin_airtable:体現形_id,source_table,airtable_record',
        'item_origin_airtable:個別資料_id,source_table,airtable_record',
        'release_origin_harvest:体現形_id', 'release_origin_search:体現形_id',
        'release_origin_shop_add:体現形_id', 'item_origin_shop_add:個別資料_id'
    ],
    'origin tables: release_origin and item_origin keyed by their row; side tables exist'
);

--
-- A row made by hand, and a forgotten writer
--

SELECT is(
    (
        SELECT row(o.source, o.originated_at = c.created_at, o.created_by)::text
        FROM item_origin AS o
        INNER JOIN 個別資料 AS c ON o.個別資料_id = c.id
        WHERE o.個別資料_id = 34050
    ),
    '(manual,t,postgres)',
    'A row made by hand: a 個別資料 inserted with no origin is manual at commit, at its created_at, created_by postgres'
);
SELECT is(
    (SELECT source::text FROM release_origin WHERE 体現形_id = 34043),
    'manual',
    'A 体現形 inserted with no origin is manual at commit too'
);

SELECT pg_temp.as_role(
    'discovery_worker', '{"role":"discovery_worker"}',
    $$INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (34051, 34043, 'pending');
      SET CONSTRAINTS ALL IMMEDIATE$$
);
SET CONSTRAINTS origin_check DEFERRED;
SELECT is(
    (SELECT row(source, created_by)::text FROM item_origin WHERE 個別資料_id = 34051),
    '(manual,discovery_worker)',
    'A forgotten writer can be found: a copy inserted as discovery_worker with no origin is manual, created_by discovery_worker'
);

--
-- One origin, and the side rows its source needs
--

SELECT throws_ok(
    $$INSERT INTO release_origin (体現形_id, source, originated_at) VALUES (34040, 'manual', now())$$,
    '23505',
    NULL,
    'Two origins rejected: a second release_origin for one 体現形 is 23505'
);
SELECT throws_ok(
    $$SELECT pg_temp.at_commit($s$
        INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (34052, 34044, 'want');
        INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (34052, 'shop_add', now())
    $s$)$$,
    '23514',
    NULL,
    'A shop-add origin without its add rejected: item_origin shop_add with no side row is 23514 at commit'
);
SELECT throws_ok(
    $$SELECT pg_temp.at_commit($s$
        INSERT INTO release_origin_harvest (体現形_id, ndl_run_id) VALUES (34044, 34090)
    $s$)$$,
    '23514',
    NULL,
    'side row under another source rejected: a harvest row under airtable_load is 23514'
);
SELECT throws_ok(
    $$SELECT pg_temp.at_commit($s$
        INSERT INTO release_origin_search (体現形_id, ndl_run_id, discovery_source_id)
        VALUES (34040, 34090, 34091)
    $s$)$$,
    '23514',
    NULL,
    'A discovery 体現形 with both a harvest and a search row is 23514'
);

SELECT lives_ok(
    $$SELECT pg_temp.at_commit($s$
        INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示)
        VALUES (34047, 34037, '冊子', 34000, '通常版');
        INSERT INTO release_origin (体現形_id, source, originated_at) VALUES (34047, 'discovery', now());
        INSERT INTO release_origin_harvest (体現形_id, ndl_run_id, record_identifier)
        VALUES (34047, 34090, NULL)
    $s$)$$,
    'A lane row without a record id: a release_origin_harvest row with NULL record_identifier commits (run kept)'
);
SELECT throws_ok(
    $$UPDATE release_origin_harvest SET record_identifier = ' ' WHERE 体現形_id = 34047$$,
    '23514',
    NULL,
    'A lane row without a record id: a blank record_identifier is 23514'
);

SELECT throws_ok(
    $$SELECT pg_temp.at_commit($s$
        INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (34053, 34044, 'pending');
        INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (34053, 'discovery', now())
    $s$)$$,
    '23514',
    NULL,
    'discovery copy needs a discovery 体現形: 23514'
);
SELECT throws_ok(
    $$SELECT pg_temp.at_commit($s$
        INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (34054, 34044, 'purchased');
        INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (34054, 'checkout', now())
    $s$)$$,
    '23514',
    NULL,
    'A checkout copy with no purchase_item row is 23514'
);
SELECT throws_ok(
    $$UPDATE release_origin SET source = 'checkout' WHERE 体現形_id = 34045$$,
    '23514',
    NULL,
    'A 体現形 cannot have checkout as its source'
);

--
-- shop_add_added: two adds can be added onto one copy (C10)
--

INSERT INTO shop_add (id, op_id, isbn) VALUES
(34060, gen_random_uuid(), '9784049525755'),
(34061, gen_random_uuid(), '9784049525755');
SELECT lives_ok(
    $$INSERT INTO shop_add_added (shop_add_id, 個別資料_id) VALUES (34060, 34050), (34061, 34050)$$,
    'shop_add_added key: two adds on one copy are two rows'
);
SELECT throws_ok(
    $$INSERT INTO shop_add_added (shop_add_id, 個別資料_id) VALUES (34060, 34050)$$,
    '23505',
    NULL,
    'shop_add_added key: the same add and copy twice is 23505'
);

--
-- An origin can be corrected
--

SELECT lives_ok(
    $$SELECT pg_temp.at_commit($s$
        UPDATE release_origin SET source = 'airtable_load' WHERE 体現形_id = 34041;
        INSERT INTO release_origin_airtable (体現形_id, source_table, airtable_record)
        VALUES (34041, '紙単行本', 'recBBBBBBBBBBBBBB')
    $s$)$$,
    'A manual origin corrected: UPDATE to airtable_load plus a release_origin_airtable row commits'
);
SELECT is(
    (
        SELECT row(source, modified_at > created_at, created_by)::text
        FROM release_origin WHERE 体現形_id = 34041
    ),
    '(airtable_load,t,discovery_worker)',
    'A manual origin corrected: modified_at > created_at; created_by unchanged (discovery_worker, written by postgres)'
);
SELECT throws_ok(
    $$SELECT pg_temp.at_commit($s$
        UPDATE release_origin SET source = 'airtable_load' WHERE 体現形_id = 34042
    $s$)$$,
    '23514',
    NULL,
    'A correction missing its side row: the same UPDATE alone is 23514 at commit'
);
-- A side row's old parent is checked too (issue #302): deleting it, or
-- moving it to another parent that accepts it, leaves 34044's airtable_load
-- origin with no Airtable row.
SELECT throws_ok(
    $$SELECT pg_temp.at_commit($s$
        DELETE FROM release_origin_airtable WHERE 体現形_id = 34044
    $s$)$$,
    '23514',
    NULL,
    'An Airtable side row deleted under an airtable_load origin is 23514 at commit'
);
SELECT throws_ok(
    $$SELECT pg_temp.at_commit($s$
        UPDATE release_origin_airtable SET 体現形_id = 34041 WHERE 体現形_id = 34044
    $s$)$$,
    '23514',
    NULL,
    'An Airtable side row moved to another airtable_load 体現形 is 23514 at commit for the one it left'
);

--
-- A volume can be traced to its origin
--

SELECT is(
    (
        SELECT row(
            item_source, release_source, ndl_run_id, record_identifier, lane, airtable_records
        )::text
        FROM item_provenance WHERE 個別資料_id = 34050
    ),
    row(
        'manual', 'discovery', 34090, 'oai:ndlsearch.ndl.go.jp:R100000137-I9784049525755',
        'harvest', '{}'::text[]
    )::text,
    'item_provenance: a hand-made copy of a harvested 体現形 shows both origins, the run, the record and lane harvest'
);

-- The harvested 体現形 gets its ISBN; a purchase line for it finds only the
-- shelved hand-made copy, so it makes a copy at checkout.
UPDATE 体現形 SET isbn = '9784049525755' WHERE id = 34040;
INSERT INTO 小売店 (id, english_name) VALUES (34095, '由来書店');
CREATE TEMP TABLE bought AS
SELECT record_purchase(
    op_id => '34000000-0000-4000-8000-000000000001', 小売店_id => 34095,
    purchased_at => '2026-12-20 10:00+09', currency => 'jpy', lines => '[{"isbn": "9784049525755", "price": 858}]'
) AS 購入_id;
SELECT pg_temp.flush();
SELECT is(
    (
        SELECT row(
            p.item_source, p.購入_id = b.購入_id, p.purchase_line_id = l.id, p.release_source, p.ndl_run_id,
            p.record_identifier, p.lane
        )::text
        FROM item_provenance AS p
        CROSS JOIN bought AS b
        INNER JOIN purchase_line AS l ON l.購入_id = b.購入_id AND l.line_number = 1
        WHERE p.体現形_id = 34040 AND p.個別資料_id <> 34050
    ),
    row(
        'checkout', true, true, 'discovery', 34090, 'oai:ndlsearch.ndl.go.jp:R100000137-I9784049525755', 'harvest'
    )::text,
    'A copy bought at checkout of a discovered volume: item_provenance gives the line, the 購入, the run and the record'
);
--
-- Grants
--

INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示)
VALUES (34046, 34036, '冊子', 34000, '通常版');

SELECT lives_ok(
    $$SELECT pg_temp.as_role(
        'discovery_worker', '{"role":"discovery_worker"}',
        'INSERT INTO release_origin (体現形_id, source, originated_at) VALUES (34046, ''manual'', now())'
    )$$,
    'grants: discovery_worker inserts release_origin'
);
SELECT throws_ok(
    $$SELECT pg_temp.as_role(
        'authenticated', '{"role":"authenticated","aal":"aal2"}',
        'INSERT INTO release_origin (体現形_id, source, originated_at) VALUES (34045, ''manual'', now())'
    )$$,
    '42501',
    NULL,
    'grants: authenticated cannot insert release_origin (42501)'
);
SELECT ok(
    has_table_privilege('authenticated', 'item_provenance', 'SELECT')
    AND has_table_privilege('authenticated', 'item_origin', 'INSERT')
    AND NOT has_table_privilege('authenticated', 'release_origin', 'UPDATE')
    AND NOT has_table_privilege('discovery_worker', 'release_origin', 'SELECT')
    AND NOT has_table_privilege('anon', 'item_origin', 'SELECT'),
    'grants: authenticated reads the view and inserts item_origin; the worker only inserts'
);

SELECT * FROM finish();
ROLLBACK;
