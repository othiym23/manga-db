BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(38);

-- decide_candidate, candidate_decision, copy_release, and the re-created
-- release_pending_copies (migration 20261223000100; change unified-app, design
-- D10 and D18; spec client/triage-page, "A candidate can be kept or
-- dismissed"). One world; fixtures are in the 40000 block.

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

-- Runs a statement and returns 'ok', or "SQLSTATE|HINT|DETAIL" of the error
-- it raises. The failed statement's writes are rolled back.
CREATE FUNCTION pg_temp.err_hint(statement text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v_state text;
    v_hint text;
    v_detail text;
BEGIN
    EXECUTE statement;
    RETURN 'ok';
EXCEPTION
    WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS
            v_state = RETURNED_SQLSTATE, v_hint = PG_EXCEPTION_HINT, v_detail = PG_EXCEPTION_DETAIL;
        RESET ROLE;
        RETURN v_state || '|' || coalesce(v_hint, '') || '|' || coalesce(v_detail, '');
END;
$$;

-- decide_candidate as the signed-in owner (aal2), returning its result.
CREATE FUNCTION pg_temp.decide(op uuid, copy integer, decision text)
RETURNS jsonb
LANGUAGE plpgsql
AS $$
DECLARE
    v jsonb;
BEGIN
    PERFORM set_config('request.jwt.claims', '{"role":"authenticated","aal":"aal2"}', true);
    SET LOCAL ROLE authenticated;
    SELECT decide_candidate(op, copy, decision) INTO v;
    RESET ROLE;
    RETURN v;
END;
$$;

-- Fixtures. Each 巻 401NN has one 体現形 402NN and one copy 403NN.
--   1 (40301) pending: want, replay, conflict, bad input
--   2 (40302) pending, its ISBN in seen_identifier: dismiss
--   3 (40303) pending, with a physical_item_details row: has_records
--   4 (40304) pending, set to want below: already there
--   5 (40305) pending, its 体現形 in the load ledger: loaded
--   10 (40310) shelved: owned, so the released copies after it become want
--   11 to 15 (40311 to 40315) pending, discovered, released yesterday in Japan
--   and a pending copy 40306 of the 同人誌 40400, which has no 体現形
INSERT INTO 出版社 (id, native_name, english_name) VALUES (40000, '判断出版社', 'Decision Test Press');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (40010, '判断試験', '判断試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (40020, 40010, 'ja', true, '判断試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (40020, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次)
SELECT 40100 + n, 40020, '単行本', n::text
FROM unnest(ARRAY[1, 2, 3, 4, 5, 10, 11, 12, 13, 14, 15]) AS n;
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示, release_date) VALUES
(40201, 40101, '冊子', '9784065400012', 40000, '通常版', NULL),
(40202, 40102, '冊子', '9784065400029', 40000, '通常版', NULL),
(40203, 40103, '冊子', '9784065400036', 40000, '通常版', NULL),
(40204, 40104, '冊子', NULL, 40000, '通常版', NULL),
(40205, 40105, '冊子', NULL, 40000, '通常版', NULL),
(40210, 40110, '冊子', NULL, 40000, '通常版', NULL),
(40211, 40111, '冊子', NULL, 40000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1),
(40212, 40112, '冊子', NULL, 40000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1),
(40213, 40113, '冊子', NULL, 40000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1),
(40214, 40114, '冊子', NULL, 40000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1),
(40215, 40115, '冊子', NULL, 40000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1);
INSERT INTO 個別資料 (id, 体現形_id, status)
SELECT 40300 + n, 40200 + n, CASE WHEN n = 10 THEN 'shelved' ELSE 'pending' END::item_status
FROM unnest(ARRAY[1, 2, 3, 4, 5, 10, 11, 12, 13, 14, 15]) AS n;
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
VALUES (40400, '判断試験の同人誌', '判断試験. 判断試験の同人誌', '指定なし');
INSERT INTO 個別資料 (id, 同人誌_id, status) VALUES (40306, 40400, 'pending');
INSERT INTO seen_identifier (source_kind, identifier) VALUES ('ndl_search', '9784065400029');
INSERT INTO physical_item_details (個別資料_id) VALUES (40303);
INSERT INTO item_origin (個別資料_id, source, originated_at)
SELECT n, 'discovery', '2026-12-01 03:40+09' FROM unnest(ARRAY[40311, 40312, 40313, 40314, 40315]) AS n;
INSERT INTO ingest.load_target (target_table, target_key, from_source, written) VALUES
('体現形', '{"id": 40205}', '{"isbn": null}', '{"isbn": null}');
INSERT INTO ingest.load_source (source_table, source_record, target_table, target_key) VALUES
('漫画', 'recDDDDDDDDDDDDDD', '体現形', '{"id": 40205}');

-- grants

SELECT is(
    ARRAY(
        SELECT has_function_privilege(r, 'decide_candidate(uuid, integer, text)', 'EXECUTE')
        FROM unnest(ARRAY['anon', 'service_role', 'discovery_worker', 'authenticated']) AS r
    ),
    ARRAY[false, false, false, true],
    'grants: decide_candidate'
);
SELECT is(
    ARRAY(
        SELECT has_table_privilege('authenticated', 'candidate_decision', p)
        FROM unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']) AS p
    ),
    ARRAY[true, true, false, false],
    'grants: candidate_decision'
);
SELECT is(
    ARRAY(
        SELECT has_table_privilege(r, 'copy_release', p)
        FROM
            unnest(ARRAY['authenticated', 'discovery_worker']) WITH ORDINALITY AS rr (r, i),
            unnest(ARRAY['SELECT', 'DELETE', 'INSERT', 'UPDATE']) WITH ORDINALITY AS pp (p, j)
        ORDER BY i, j
    ),
    ARRAY[true, true, false, false, false, false, false, false],
    'grants: copy_release'
);

-- want, replay, conflict

SELECT is(
    pg_temp.decide('40000000-0000-4000-8000-000000000001', 40301, 'want'),
    '{"decision": "want", "replayed": false}'::jsonb,
    'want: sets the status and records the op (result)'
);
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 40301), 'want', 'want: sets the status and records the op (status)');
SELECT is(
    (SELECT count(*)::integer FROM candidate_decision WHERE op_id = '40000000-0000-4000-8000-000000000001' AND copy_id = 40301),
    1,
    'want: sets the status and records the op (row)'
);

UPDATE 個別資料 SET status = 'in cart' WHERE id = 40301;
SELECT is(
    pg_temp.decide('40000000-0000-4000-8000-000000000001', 40301, 'want'),
    '{"decision": "want", "replayed": true}'::jsonb,
    'replay: the same op after the copy moved (result)'
);
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 40301), 'in cart', 'replay: the same op after the copy moved (status)');
SELECT is(
    (SELECT count(*)::integer FROM candidate_decision WHERE copy_id = 40301),
    1,
    'replay: the same op after the copy moved (still one row)'
);

SELECT is(
    pg_temp.err_hint($$ SELECT pg_temp.decide('40000000-0000-4000-8000-000000000002', 40301, 'queued') $$),
    '55000|handled_elsewhere|in cart',
    'conflict: another op'
);
SELECT is(
    (SELECT count(*)::integer FROM candidate_decision WHERE op_id = '40000000-0000-4000-8000-000000000002'),
    0,
    'conflict: another op records nothing'
);

-- dismiss

SELECT is(
    pg_temp.decide('40000000-0000-4000-8000-000000000003', 40302, 'dismiss'),
    '{"decision": "dismiss", "replayed": false}'::jsonb,
    'dismiss: deletes the copy, keeps the ISBN seen (result)'
);
SELECT is((SELECT count(*)::integer FROM 個別資料 WHERE id = 40302), 0, 'dismiss: deletes the copy, keeps the ISBN seen (copy)');
SELECT ok(
    EXISTS (SELECT 1 FROM seen_identifier WHERE identifier = '9784065400029'),
    'dismiss: deletes the copy, keeps the ISBN seen (seen_identifier)'
);
SELECT is(
    pg_temp.decide('40000000-0000-4000-8000-000000000003', 40302, 'dismiss'),
    '{"decision": "dismiss", "replayed": true}'::jsonb,
    'dismiss: replay'
);
SELECT is(
    pg_temp.err_hint($$ SELECT pg_temp.decide('40000000-0000-4000-8000-000000000004', 40302, 'dismiss') $$),
    'P0002|handled_elsewhere|',
    'dismiss: gone'
);

-- has_records

SELECT is(
    pg_temp.err_hint($$ SELECT pg_temp.decide('40000000-0000-4000-8000-000000000005', 40303, 'dismiss') $$),
    '55000|has_records|',
    'has_records: refused'
);
SELECT is(
    (SELECT count(*)::integer FROM candidate_decision WHERE copy_id = 40303),
    0,
    'has_records: nothing recorded'
);
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 40303), 'pending', 'has_records: the copy is still pending');

-- already there

UPDATE 個別資料 SET status = 'want' WHERE id = 40304;
SELECT is(
    pg_temp.decide('40000000-0000-4000-8000-000000000006', 40304, 'want'),
    '{"decision": "want", "replayed": false}'::jsonb,
    'already there: want on a wanted copy (result)'
);
SELECT is(
    (SELECT count(*)::integer FROM candidate_decision WHERE op_id = '40000000-0000-4000-8000-000000000006'),
    1,
    'already there: want on a wanted copy (records the op)'
);

-- loaded: not a candidate

SELECT is(
    pg_temp.err_hint($$ SELECT pg_temp.decide('40000000-0000-4000-8000-000000000007', 40305, 'want') $$),
    '55000||',
    'loaded: not a candidate'
);
SELECT is(
    pg_temp.err_hint($$ SELECT pg_temp.decide('40000000-0000-4000-8000-000000000008', 40306, 'want') $$),
    '55000||',
    'loaded: not a candidate (a 同人誌 copy, no 体現形)'
);

-- bad input

SELECT is(
    left(pg_temp.err_hint($$ SELECT pg_temp.decide('40000000-0000-4000-8000-000000000009', 40304, 'shelved') $$), 5),
    '22023',
    'bad input: unknown decision'
);
SELECT is(
    left(pg_temp.err_hint($$ SELECT pg_temp.decide('40000000-0000-4000-8000-000000000001', 40301, 'queued') $$), 5),
    '22023',
    'bad input: op reused'
);

-- release (D18). Copies 11 to 15 follow the owned 巻 10, so each becomes want.

DO $$
BEGIN
    PERFORM pg_temp.as_role(
        'discovery_worker', '{"role":"discovery_worker"}', 'SELECT count(*) FROM release_pending_copies()'
    );
END;
$$;
SELECT results_eq(
    $$
        SELECT r.個別資料_id, r.status, r.status = c.status, r.released_at = c.modified_at
        FROM copy_release AS r
        INNER JOIN 個別資料 AS c ON r.個別資料_id = c.id
        ORDER BY r.個別資料_id
    $$,
    $$ VALUES
        (40311, 'want'::item_status, true, true),
        (40312, 'want'::item_status, true, true),
        (40313, 'want'::item_status, true, true),
        (40314, 'want'::item_status, true, true),
        (40315, 'want'::item_status, true, true) $$,
    'release: one copy_release row per moved copy'
);

SELECT is(
    pg_temp.decide('40000000-0000-4000-8000-000000000011', 40311, 'queued'),
    '{"decision": "queued", "replayed": false}'::jsonb,
    'release then decide: the owner''s choice applies (result)'
);
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 40311), 'queued', 'release then decide: the owner''s choice applies (status)');
SELECT is(
    (SELECT count(*)::integer FROM copy_release WHERE 個別資料_id = 40311),
    0,
    'release then decide: the owner''s choice applies (release row gone)'
);

SELECT is(
    pg_temp.decide('40000000-0000-4000-8000-000000000012', 40312, 'dismiss'),
    '{"decision": "dismiss", "replayed": false}'::jsonb,
    'release then dismiss: the owner''s choice applies (result)'
);
SELECT is((SELECT count(*)::integer FROM 個別資料 WHERE id = 40312), 0, 'release then dismiss: the owner''s choice applies (deleted)');

-- The file is one transaction, so now() never moves, and the UPDATE below
-- would leave modified_at equal to released_at (D18's pgTAP trap). Moving
-- released_at back one second stands for "another device, in a later
-- transaction".
UPDATE copy_release SET released_at = released_at - interval '1 second' WHERE 個別資料_id = 40313;
UPDATE 個別資料 SET notes = 'another device' WHERE id = 40313;
SELECT is(
    pg_temp.err_hint($$ SELECT pg_temp.decide('40000000-0000-4000-8000-000000000013', 40313, 'queued') $$),
    '55000|handled_elsewhere|want',
    'release then another device: refused'
);
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 40313), 'want', 'release then another device: the status stands');

SELECT is(
    pg_temp.decide('40000000-0000-4000-8000-000000000011', 40311, 'queued'),
    '{"decision": "queued", "replayed": true}'::jsonb,
    'release then replay: replayed'
);

-- A release the owner's decision matched (step 5) counts for that decision
-- only: a second device's decision is handled elsewhere, not applied over it.
SELECT is(
    pg_temp.decide('40000000-0000-4000-8000-000000000015', 40315, 'want'),
    '{"decision": "want", "replayed": false}'::jsonb,
    'release then the same decision: recorded'
);
SELECT is(
    pg_temp.err_hint($$ SELECT pg_temp.decide('40000000-0000-4000-8000-000000000016', 40315, 'queued') $$),
    '55000|handled_elsewhere|want',
    'release then the same decision, then another device: refused'
);

-- A copy released, then reset to pending by hand (in a later transaction, as
-- above): its copy_release row is stale, and must not block the dismissal.
UPDATE copy_release SET released_at = released_at - interval '1 second' WHERE 個別資料_id = 40314;
UPDATE 個別資料 SET status = 'pending' WHERE id = 40314;
SELECT is(
    pg_temp.err_hint($$ SELECT pg_temp.decide('40000000-0000-4000-8000-000000000014', 40314, 'dismiss') $$),
    'ok',
    'stale release row: the dismissal applies (no has_records)'
);
SELECT is((SELECT count(*)::integer FROM 個別資料 WHERE id = 40314), 0, 'stale release row: the dismissal applies (deleted)');

SELECT * FROM finish();
ROLLBACK;
