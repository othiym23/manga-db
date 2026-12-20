BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(12);

-- release_pending_copies() (migration 20261220000200; change
-- release-pending-copies, design D1 to D3 and D9; specs ingestion/discovery,
-- Released pending copies move on, and platform/deployment, the worker's
-- grants). One world, one call as discovery_worker; the returned rows and each
-- copy's status are the assertions. "J" in the fixture comments is the
-- date in Japan, (now() AT TIME ZONE 'Asia/Tokyo')::date.

-- postgres holds ADMIN on discovery_worker but not SET (see 060); granted
-- here, rolled back with the file.
GRANT discovery_worker TO postgres WITH INHERIT FALSE, SET TRUE;

-- The call under test, as the worker. pgTAP keeps its state in temporary
-- tables owned by postgres, so the role is switched only around the call.
CREATE FUNCTION pg_temp.release_as_worker()
RETURNS TABLE (個別資料_id integer, 著作の優先タイトル text, 巻次 text, release_date date, status item_status)
LANGUAGE plpgsql
AS $$
BEGIN
    SET LOCAL ROLE discovery_worker;
    RETURN QUERY SELECT * FROM release_pending_copies();
    RESET ROLE;
END;
$$;

-- Fixtures. Each 巻 has one 体現形 of the same id (36xxx); the copy's id is
-- the 体現形's plus 1000.
--   A 発売試験, one 単行本 run:
--     1 (36101) J-1, pending            -> queued (nothing before it)
--     7 (36107) no date, shelved        -> unchanged (owned)
--     8 (36108) J-1, pending            -> want (巻 7 is owned)
--     9 (36109) J-1, pending            -> want (巻 8, moved just before)
--     10 (36110) J, pending             -> want (after 9, not after 1: 巻次 order)
--     11 (36111) J+1, pending           -> stays (not yet released)
--     12 (36112) no date, pending       -> stays
--     13 (36113) J-365, pending, its 体現形 in the load ledger -> stays
--     14 (36114) J-1, pending, only its copy in the ledger     -> stays
--     15 (36115) J-1, research          -> stays (the owner decided)
--     16 (36116) J-1, pending, item_origin manual               -> stays
--   B 発売試験・別, a 単行本 run and a 新装版 run:
--     単行本 7 (36207) no date, queued  -> unchanged
--     新装版 7.5 (36275) no date, shelved -> unchanged (another edition run)
--     単行本 8 (36208) J, pending       -> queued (巻 7 is only queued)
INSERT INTO 出版社 (id, native_name, english_name) VALUES (36000, '発売出版社', 'Release Test Press');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(36010, '発売試験', '発売試験'),
(36011, '発売試験・別', '発売試験・別');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(36020, 36010, 'ja', true, '発売試験. ja'),
(36021, 36011, 'ja', true, '発売試験・別. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES
(36020, '単行本'), (36021, '単行本'), (36021, '新装版');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(36101, 36020, '単行本', '1'), (36107, 36020, '単行本', '7'), (36108, 36020, '単行本', '8'),
(36109, 36020, '単行本', '9'), (36110, 36020, '単行本', '10'), (36111, 36020, '単行本', '11'),
(36112, 36020, '単行本', '12'), (36113, 36020, '単行本', '13'), (36114, 36020, '単行本', '14'),
(36115, 36020, '単行本', '15'), (36116, 36020, '単行本', '16'),
(36207, 36021, '単行本', '7'), (36275, 36021, '新装版', '7.5'), (36208, 36021, '単行本', '8');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示, release_date) VALUES
(36101, 36101, '冊子', 36000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1),
(36107, 36107, '冊子', 36000, '通常版', NULL),
(36108, 36108, '冊子', 36000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1),
(36109, 36109, '冊子', 36000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1),
(36110, 36110, '冊子', 36000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date),
(36111, 36111, '冊子', 36000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date + 1),
(36112, 36112, '冊子', 36000, '通常版', NULL),
(36113, 36113, '冊子', 36000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 365),
(36114, 36114, '冊子', 36000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1),
(36115, 36115, '冊子', 36000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1),
(36116, 36116, '冊子', 36000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1),
(36207, 36207, '冊子', 36000, '通常版', NULL),
(36275, 36275, '冊子', 36000, '通常版', NULL),
(36208, 36208, '冊子', 36000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date);
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(37101, 36101, 'pending'), (37107, 36107, 'shelved'), (37108, 36108, 'pending'),
(37109, 36109, 'pending'), (37110, 36110, 'pending'), (37111, 36111, 'pending'),
(37112, 36112, 'pending'), (37113, 36113, 'pending'), (37114, 36114, 'pending'),
(37115, 36115, 'research'), (37116, 36116, 'pending'),
(37207, 36207, 'queued'), (37275, 36275, 'shelved'), (37208, 36208, 'pending');
-- Discovery made 36101 and 36108 to 36116, and their copies, except that
-- 37116 was made by hand (item_origin manual).
INSERT INTO release_origin (体現形_id, source, originated_at)
SELECT n, 'discovery', '2026-12-01 03:40+09' FROM unnest(ARRAY[36101, 36108, 36109, 36110, 36111, 36112, 36113, 36114, 36115, 36116, 36208]) AS n;
INSERT INTO item_origin (個別資料_id, source, originated_at)
SELECT n + 1000, 'discovery', '2026-12-01 03:40+09'
FROM unnest(ARRAY[36101, 36108, 36109, 36110, 36111, 36112, 36113, 36114, 36115, 36208]) AS n;
INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (37116, 'manual', '2026-12-01 03:40+09');
-- The loader took over 36113 (its 体現形) and 37114 (the copy alone).
INSERT INTO ingest.load_target (target_table, target_key, from_source, written) VALUES
('体現形', '{"id": 36113}', '{"isbn": null}', '{"isbn": null}'),
('個別資料', '{"id": 37114}', '{"status": "保留"}', '{"status": "pending"}');
INSERT INTO ingest.load_source (source_table, source_record, target_table, target_key) VALUES
('漫画', 'recBBBBBBBBBBBBBB', '体現形', '{"id": 36113}'),
('漫画', 'recCCCCCCCCCCCCCC', '個別資料', '{"id": 37114}');

-- The session's zone is one whose date differs from Japan's now: one of the
-- two always does, and either way a function that read current_date would fail
-- an assertion below (a volume released today in Japan stays pending, or one
-- released tomorrow moves).
SELECT set_config(
    'TimeZone',
    CASE
        WHEN (now() AT TIME ZONE 'Etc/GMT+12')::date <> (now() AT TIME ZONE 'Asia/Tokyo')::date THEN 'Etc/GMT+12'
        ELSE 'Etc/GMT-14'
    END,
    true
);
CREATE TEMP TABLE moved AS SELECT * FROM pg_temp.release_as_worker();

-- No ORDER BY: the rows are compared in the order the function judged them.
SELECT results_eq(
    $$ SELECT * FROM moved $$,
    $$ VALUES
        (37101, '発売試験', '1', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1, 'queued'::item_status),
        (37108, '発売試験', '8', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1, 'want'),
        (37109, '発売試験', '9', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1, 'want'),
        (37110, '発売試験', '10', (now() AT TIME ZONE 'Asia/Tokyo')::date, 'want'),
        (37208, '発売試験・別', '8', (now() AT TIME ZONE 'Asia/Tokyo')::date, 'queued') $$,
    'release: the copies moved, as returned to the worker'
);

SELECT is((SELECT status::text FROM 個別資料 WHERE id = 37108), 'want', 'A released volume of a series being bought becomes wanted');
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 37109), 'want', 'Consecutive released volumes');
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 37110), 'want', '巻 10 follows 巻 9 in 巻次 order, released today: want');
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 37208), 'queued', 'A released volume of a series bought later is queued');
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 37101), 'queued', 'A first volume is queued');
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 37111), 'pending', 'An unreleased volume stays pending');
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 37112), 'pending', 'A volume without a release date stays pending');
SELECT is(
    ARRAY(SELECT status::text FROM 個別資料 WHERE id IN (37113, 37114) ORDER BY id),
    ARRAY['pending', 'pending'],
    'A loaded pending copy is left alone'
);
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 37115), 'research', 'The owner''s decision stands');
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 37116), 'pending', 'A pending copy discovery did not create stays pending');

SELECT is(
    ARRAY(
        SELECT has_function_privilege(r, 'release_pending_copies()', 'EXECUTE')
        FROM unnest(ARRAY['discovery_worker', 'authenticated', 'service_role', 'anon']) AS r
    ),
    ARRAY[true, false, false, false],
    'release_pending_copies: EXECUTE for discovery_worker only'
);

SELECT * FROM finish();
ROLLBACK;
