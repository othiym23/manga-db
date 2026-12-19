BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(41);

-- dismiss_discovered and is_loaded_volume (migration 20261213000400; change
-- triage-page, design D5; spec platform/api-access, The owner can dismiss a
-- discovered copy). Dismissal deletes a discovered copy, then its 体現形 and
-- 巻 when nothing else holds them.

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

-- The HINT of the error dismissing a copy raises ('' when it has none).
CREATE FUNCTION pg_temp.dismiss_hint(copy_id integer)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v_hint text;
BEGIN
    PERFORM pg_temp.dismiss(copy_id);
    RETURN NULL;
EXCEPTION
    WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS v_hint = PG_EXCEPTION_HINT;
        RESET ROLE;
        RETURN coalesce(v_hint, '');
END;
$$;

-- Dismisses a copy as the signed-in owner (aal2) and returns the result.
CREATE FUNCTION pg_temp.dismiss(copy_id integer)
RETURNS jsonb
LANGUAGE plpgsql
AS $$
DECLARE
    v jsonb;
BEGIN
    PERFORM set_config('request.jwt.claims', '{"role":"authenticated","aal":"aal2"}', true);
    SET LOCAL ROLE authenticated;
    SELECT dismiss_discovered(copy_id) INTO v;
    RESET ROLE;
    RETURN v;
END;
$$;

-- Fixtures: one 表現形 with nine 巻, each a 体現形 with an ISBN and a
-- 体現形_シリーズ row. None has a ledger source unless said.
--   20030  plain discovery: one pending copy; its ISBN is in seen_identifier
--   20031  shared: two pending copies
--   20032  enriched: a pending copy, and a 書影
--   20033  its 巻 (not the 体現形) has a ledger source
--   20034  its 体現形 has a ledger source (loaded)
--   20035  a copy the owner wants
--   20036  enriched: a pending copy, and a 結合商標 mark of its シリーズ
--   20037  a pending copy, and a 内容細目 that refers to its 巻
--   20038  a pending copy with a physical_item_details row
--   (also a pending copy of a 同人誌, which has no 体現形)
INSERT INTO 出版社 (id, native_name, english_name) VALUES (20000, '講談社', 'Kodansha');
INSERT INTO シリーズ (id, 出版社_id, name) VALUES (20001, 20000, '講談社コミックス');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (20010, '却下試験', '却下試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (20020, 20010, 'ja', true, '却下試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (20020, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(20030, 20020, '単行本', '1'),
(20031, 20020, '単行本', '2'),
(20032, 20020, '単行本', '3'),
(20033, 20020, '単行本', '4'),
(20034, 20020, '単行本', '5'),
(20035, 20020, '単行本', '6'),
(20036, 20020, '単行本', '7'),
(20037, 20020, '単行本', '8'),
(20038, 20020, '単行本', '9');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示) VALUES
(20040, 20030, '冊子', '9784065460009', 20000, '通常版'),
(20041, 20031, '冊子', '9784065460016', 20000, '通常版'),
(20042, 20032, '冊子', '9784065460023', 20000, '通常版'),
(20043, 20033, '冊子', '9784065460030', 20000, '通常版'),
(20044, 20034, '冊子', '9784065460047', 20000, '通常版'),
(20045, 20035, '冊子', NULL, 20000, '通常版'),
(20046, 20036, '冊子', '9784065460054', 20000, '通常版'),
(20047, 20037, '冊子', '9784065460061', 20000, '通常版'),
(20048, 20038, '冊子', '9784065460078', 20000, '通常版');
INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id)
SELECT id, 20001 FROM 体現形 WHERE id BETWEEN 20040 AND 20048;
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(20050, 20040, 'pending'),
(20051, 20041, 'pending'),
(20052, 20041, 'pending'),
(20053, 20042, 'pending'),
(20054, 20043, 'pending'),
(20055, 20044, 'pending'),
(20056, 20045, 'want'),
(20057, 20046, 'pending'),
(20059, 20047, 'pending'),
(20061, 20048, 'pending');
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
VALUES (20070, '却下試験の同人誌', '却下試験. 却下試験の同人誌', '指定なし');
INSERT INTO 個別資料 (id, 同人誌_id, status) VALUES (20058, 20070, 'pending');
INSERT INTO 内容細目 (巻_id, position, first_chapter, last_chapter)
VALUES (20037, 1, 1, 9);
INSERT INTO physical_item_details (個別資料_id) VALUES (20061);
INSERT INTO 結合商標 (id, シリーズ_id, image_path, image_mime)
VALUES (20060, 20001, 'marks/20060.png', 'image/png');
INSERT INTO 体現形_結合商標 (体現形_id, 結合商標_id) VALUES (20046, 20060);
INSERT INTO seen_identifier (source_kind, identifier) VALUES ('ndl_search', '9784065460009');
-- 20040 and its copy were harvested: their origins (design D22).
INSERT INTO ndl_run (id, client, started_at, options) VALUES (20080, 'discover', now(), '{}');
INSERT INTO release_origin (体現形_id, source, originated_at) VALUES (20040, 'discovery', now());
INSERT INTO release_origin_harvest (体現形_id, ndl_run_id, record_identifier)
VALUES (20040, 20080, 'oai:ndlsearch.ndl.go.jp:R100000137-I9784065460009');
INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (20050, 'discovery', now());
INSERT INTO 書影 (体現形_id, image_path, image_mime) VALUES (20042, 'covers/20042.jpg', 'image/jpeg');
INSERT INTO ingest.load_target (target_table, target_key, from_source, written) VALUES
('巻', '{"id": 20033}', '{}', '{}'),
('体現形', '{"id": 20044}', '{}', '{}');
INSERT INTO ingest.load_source (source_table, source_record, target_table, target_key) VALUES
('漫画', 'recBBBBBBBBBBBBBB', '巻', '{"id": 20033}'),
('漫画', 'recCCCCCCCCCCCCCC', '体現形', '{"id": 20044}');

--
-- Dismissal removes the discovered volume
--

SELECT is(
    pg_temp.dismiss(20050),
    '{"体現形": true, "巻": true}'::jsonb,
    'Dismissing a discovered copy reports the 体現形 and the 巻 deleted'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE id = 20050), 0,
    'The copy is gone'
);
SELECT is(
    (SELECT count(*)::integer FROM 体現形 WHERE id = 20040), 0,
    'The 体現形 is gone'
);
SELECT is(
    (SELECT count(*)::integer FROM 巻 WHERE id = 20030), 0,
    'The 巻 is gone'
);
SELECT is(
    (SELECT count(*)::integer FROM 体現形_シリーズ WHERE 体現形_id = 20040), 0,
    'The 体現形_シリーズ row is gone'
);
SELECT is(
    (SELECT count(*)::integer FROM item_origin WHERE 個別資料_id = 20050)
    + (SELECT count(*)::integer FROM release_origin WHERE 体現形_id = 20040)
    + (SELECT count(*)::integer FROM release_origin_harvest WHERE 体現形_id = 20040),
    0,
    'A dismissed candidate: the copy, the 体現形 and both origins are gone'
);
SELECT is(
    (SELECT count(*)::integer FROM seen_identifier WHERE identifier = '9784065460009'),
    1,
    'The ISBN is still seen'
);

--
-- A shared 体現形 is kept
--

SELECT is(
    pg_temp.dismiss(20051),
    '{"体現形": false, "巻": false}'::jsonb,
    'Dismissing one of two copies keeps the 体現形 and the 巻'
);
SELECT is(
    (SELECT array_agg(id ORDER BY id) FROM 個別資料 WHERE 体現形_id = 20041),
    ARRAY[20052],
    'Only the dismissed copy is gone'
);
SELECT is(
    (SELECT count(*)::integer FROM 体現形_シリーズ WHERE 体現形_id = 20041), 1,
    'The shared 体現形 keeps its series link'
);

--
-- An enriched 体現形 is kept (a 書影 refers to it: RESTRICT, sub-block rolls back)
--

SELECT is(
    pg_temp.dismiss(20053),
    '{"体現形": false, "巻": false}'::jsonb,
    'A 体現形 with a cover is kept, and so is its 巻'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE id = 20053), 0,
    'The copy of the enriched 体現形 is gone'
);
SELECT is(
    (SELECT count(*)::integer FROM 体現形 WHERE id = 20042)
    + (SELECT count(*)::integer FROM 体現形_シリーズ WHERE 体現形_id = 20042)
    + (SELECT count(*)::integer FROM 巻 WHERE id = 20032),
    3,
    'The enriched 体現形, its series row and its 巻 remain'
);

--
-- A 体現形 whose 結合商標 mark needs its series link is kept (the delete
-- trigger on 体現形_シリーズ raises 23514, not 23503)
--

SELECT is(
    pg_temp.dismiss(20057),
    '{"体現形": false, "巻": false}'::jsonb,
    'A 体現形 with a mark of its シリーズ is kept, and so is its 巻'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE id = 20057), 0,
    'The copy of the marked 体現形 is gone'
);
SELECT is(
    (SELECT count(*)::integer FROM 体現形_シリーズ WHERE 体現形_id = 20046)
    + (SELECT count(*)::integer FROM 体現形_結合商標 WHERE 体現形_id = 20046)
    + (SELECT count(*)::integer FROM 巻 WHERE id = 20036),
    3,
    'The series link, the mark and the 巻 remain'
);

--
-- A loaded 巻 is kept
--

SELECT is(
    pg_temp.dismiss(20054),
    '{"体現形": true, "巻": false}'::jsonb,
    'A 巻 with a ledger source is kept when its 体現形 goes'
);
SELECT is(
    (SELECT count(*)::integer FROM 体現形 WHERE id = 20043), 0,
    'The 体現形 of the loaded 巻 is gone'
);
SELECT is(
    (SELECT count(*)::integer FROM 巻 WHERE id = 20033), 1,
    'The loaded 巻 remains'
);

--
-- A 巻 that another row still refers to is kept (step 4's sub-block: a
-- 内容細目 refers to it with RESTRICT)
--

SELECT is(
    pg_temp.dismiss(20059),
    '{"体現形": true, "巻": false}'::jsonb,
    'A 巻 that a 内容細目 refers to is kept when its 体現形 goes'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE id = 20059)
    + (SELECT count(*)::integer FROM 体現形 WHERE id = 20047),
    0,
    'The copy and its 体現形 are gone'
);
SELECT is(
    (SELECT count(*)::integer FROM 巻 WHERE id = 20037), 1,
    'The 巻 that is still referred to remains'
);

--
-- A loaded copy cannot be dismissed
--

SELECT throws_ok(
    $$SELECT pg_temp.dismiss(20055)$$,
    '55000',
    NULL,
    'A copy of a loaded 体現形 is refused'
);
SELECT throws_ok(
    $$SELECT pg_temp.dismiss(20056)$$,
    '55000',
    NULL,
    'A wanted copy is refused'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE id IN (20055, 20056))
    + (SELECT count(*)::integer FROM 体現形 WHERE id IN (20044, 20045))
    + (SELECT count(*)::integer FROM 巻 WHERE id IN (20034, 20035))
    + (SELECT count(*)::integer FROM 体現形_シリーズ WHERE 体現形_id IN (20044, 20045)),
    8,
    'The refused copies and everything under them are untouched'
);
SELECT throws_ok(
    $$SELECT pg_temp.dismiss(20058)$$,
    '55000',
    NULL,
    'A copy with no 体現形 (a 同人誌 copy) is refused'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE id = 20058)
    + (SELECT count(*)::integer FROM 同人誌 WHERE id = 20070),
    2,
    'The 同人誌 copy and its 同人誌 are untouched'
);
SELECT throws_ok(
    $$SELECT pg_temp.dismiss(20061)$$,
    '55000',
    NULL,
    'A copy with a physical_item_details row is refused with 55000, not 23503'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE id = 20061)
    + (SELECT count(*)::integer FROM physical_item_details WHERE 個別資料_id = 20061)
    + (SELECT count(*)::integer FROM 体現形 WHERE id = 20048)
    + (SELECT count(*)::integer FROM 巻 WHERE id = 20038),
    4,
    'The copy, its details, its 体現形 and its 巻 are untouched'
);
SELECT is(
    pg_temp.dismiss_hint(20061),
    'has_records',
    'The refusal for a copy with purchase or details rows carries the hint has_records'
);
SELECT is(
    pg_temp.dismiss_hint(20056),
    '',
    'The refusal for a copy that is not pending carries no hint'
);
SELECT throws_ok(
    $$SELECT pg_temp.dismiss(2147483000)$$,
    'P0002',
    NULL,
    'A missing copy is refused with P0002'
);

--
-- Other roles cannot dismiss
--

SELECT function_privs_are(
    'public', 'dismiss_discovered', ARRAY['integer'], 'authenticated', ARRAY['EXECUTE'],
    'authenticated may execute dismiss_discovered'
);
SELECT function_privs_are(
    'public', 'dismiss_discovered', ARRAY['integer'], 'anon', ARRAY[]::text[],
    'anon may not execute dismiss_discovered'
);
SELECT function_privs_are(
    'public', 'dismiss_discovered', ARRAY['integer'], 'discovery_worker', ARRAY[]::text[],
    'discovery_worker may not execute dismiss_discovered'
);
SELECT function_privs_are(
    'public', 'dismiss_discovered', ARRAY['integer'], 'service_role', ARRAY[]::text[],
    'service_role may not execute dismiss_discovered'
);
SELECT throws_ok(
    $$SELECT pg_temp.as_role('anon', '{"role":"anon"}', 'SELECT dismiss_discovered(20052)')$$,
    '42501',
    NULL,
    'anon calling dismiss_discovered is refused'
);
SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', '{}', 'SELECT dismiss_discovered(20052)')$$,
    '42501',
    NULL,
    'discovery_worker calling dismiss_discovered is refused'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE id = 20052), 1,
    'The refused calls deleted nothing'
);

--
-- is_loaded_volume follows is_loaded_manifestation's grants
--

SELECT is(
    (SELECT proacl::text FROM pg_proc WHERE oid = 'is_loaded_volume(integer)'::regprocedure),
    (SELECT proacl::text FROM pg_proc WHERE oid = 'is_loaded_manifestation(integer)'::regprocedure),
    'is_loaded_volume has the same grants as is_loaded_manifestation'
);
SELECT ok(
    has_function_privilege('authenticated', 'is_loaded_volume(integer)', 'EXECUTE')
    AND has_function_privilege('discovery_worker', 'is_loaded_volume(integer)', 'EXECUTE')
    AND NOT has_function_privilege('anon', 'is_loaded_volume(integer)', 'EXECUTE')
    AND NOT has_function_privilege('service_role', 'is_loaded_volume(integer)', 'EXECUTE'),
    'is_loaded_volume is executable by authenticated and discovery_worker only'
);

SELECT * FROM finish();
ROLLBACK;
