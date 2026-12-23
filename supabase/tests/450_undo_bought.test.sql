BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(14);

-- undo-bought (#482): unmark_doujinshi_bought, which puts a 同人誌 copy
-- marked bought back to want (migration 20261224000500; design D4; specs
-- catalog/doujinshi and platform/api-access). One world; fixtures are in the
-- 45000 block.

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

-- unmark_doujinshi_bought as the signed-in owner (aal2), returning its
-- result.
CREATE FUNCTION pg_temp.unmark(copy integer)
RETURNS jsonb
LANGUAGE plpgsql
AS $$
DECLARE
    v jsonb;
BEGIN
    PERFORM set_config('request.jwt.claims', '{"role":"authenticated","aal":"aal2"}', true);
    SET LOCAL ROLE authenticated;
    SELECT unmark_doujinshi_bought(copy) INTO v;
    RESET ROLE;
    RETURN v;
END;
$$;

-- Runs a statement and returns 'ok', or "SQLSTATE|HINT|DETAIL" of the error
-- it raises. The failed statement's writes are rolled back.
CREATE FUNCTION pg_temp.refusal(statement text)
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
        RETURN concat_ws('|', v_state, nullif(v_hint, ''), nullif(v_detail, ''));
END;
$$;

-- Fixtures: サークル 45001; 同人誌 45100–45104 with copies 45200 (purchased),
-- 45201 (want, then bought at 会計 below), 45202 (shelved), 45204
-- (purchased, for the roles); a 体現形 45030 with purchased copy 45203; the
-- 小売店 45050.
INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント)
VALUES (45001, '戻し亭', 'モドシテイ', '戻し亭');
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定) VALUES
(45100, '冬の本', '戻し亭. 冬の本', '指定なし'),
(45101, '会計の本', '戻し亭. 会計の本', '指定なし'),
(45102, '本棚の本', '戻し亭. 本棚の本', '指定なし'),
(45104, '役割の本', '戻し亭. 役割の本', '指定なし');
INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order) VALUES
(45100, 45001, 1), (45101, 45001, 1), (45102, 45001, 1), (45104, 45001, 1);
INSERT INTO 個別資料 (id, 同人誌_id, status, purchase_date) VALUES
(45200, 45100, 'purchased', '2026-12-30 12:00+09'),
(45201, 45101, 'want', NULL),
(45202, 45102, 'shelved', NULL),
(45204, 45104, 'purchased', '2026-12-30 12:00+09');
INSERT INTO 出版社 (id, native_name, english_name) VALUES (45000, '戻し出版社', 'Undo Test Press');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (45010, '戻し試験', '戻し試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (45020, 45010, 'ja', true, '戻し試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (45020, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (45025, 45020, '単行本', '1');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示)
VALUES (45030, 45025, '冊子', NULL, 45000, '通常版');
INSERT INTO 個別資料 (id, 体現形_id, status, purchase_date)
VALUES (45203, 45030, 'purchased', '2026-12-30 12:00+09');
INSERT INTO 小売店 (id, english_name, store_location) VALUES (45050, 'とらのあな', '秋葉原');

-- 45201 bought at 会計: a 購入 with its line.
CREATE TEMP TABLE bought_at_till AS
SELECT record_purchase(
    op_id => '45000000-0000-4000-8000-000000000001', 小売店_id => 45050,
    purchased_at => '2026-12-30 13:00+09', currency => 'jpy',
    lines => '[{"個別資料_id": 45201, "price": 500}]'
) AS id;

-- catalog/doujinshi: A 同人誌 copy's purchase status is undone in one call

SELECT is(
    pg_temp.unmark(45200),
    '{"個別資料_id": 45200, "replayed": false}'::jsonb,
    'A purchased 同人誌 copy is put back (not a repeat)'
);
SELECT results_eq(
    $$ SELECT status::text, purchase_date FROM 個別資料 WHERE id = 45200 $$,
    $$ VALUES ('want', NULL::timestamptz) $$,
    'A purchased 同人誌 copy is put back (want, no purchase date)'
);

-- The file is one transaction, so now() never moves, and a second write
-- would leave modified_at as it is; the row's ctid, which any UPDATE moves,
-- shows that nothing was written.
CREATE TEMP TABLE first_call AS
SELECT ctid::text AS at, modified_at FROM 個別資料 WHERE id = 45200;
SELECT is(
    pg_temp.unmark(45200),
    '{"個別資料_id": 45200, "replayed": true}'::jsonb,
    'A repeat changes nothing (a repeat)'
);
SELECT results_eq(
    $$ SELECT ctid::text, modified_at FROM 個別資料 WHERE id = 45200 $$,
    $$ SELECT at, modified_at FROM first_call $$,
    'A repeat changes nothing (no write: the row and its modified time as the first call left them)'
);

SELECT is(
    pg_temp.refusal('SELECT pg_temp.unmark(45201)'),
    '55000|on_purchase|copy 45201 has a purchase line',
    'Refused for a copy on a 購入'
);
SELECT results_eq(
    $$ SELECT c.status::text, c.purchase_date IS NOT NULL,
           (SELECT count(*)::integer FROM purchase_item AS i
            JOIN purchase_line AS l ON l.id = i.purchase_line_id
            WHERE i.個別資料_id = c.id AND l.購入_id = (SELECT id FROM bought_at_till))
       FROM 個別資料 AS c WHERE c.id = 45201 $$,
    $$ VALUES ('purchased', true, 1) $$,
    'Refused for a copy on a 購入 (the copy and its line unchanged)'
);

SELECT is(
    pg_temp.refusal('SELECT pg_temp.unmark(45202)'),
    '55000|changed_elsewhere|shelved',
    'Refused for a copy changed elsewhere (naming shelved)'
);
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 45202), 'shelved', 'Refused for a copy changed elsewhere (unchanged)');

SELECT is(
    ARRAY[pg_temp.refusal('SELECT pg_temp.unmark(45203)'), pg_temp.refusal('SELECT pg_temp.unmark(45299)')],
    ARRAY['22023|copy_id', '22023|copy_id'],
    'Refused for a book copy (and for no copy)'
);
SELECT results_eq(
    $$ SELECT status::text, purchase_date IS NOT NULL FROM 個別資料 WHERE id = 45203 $$,
    $$ VALUES ('purchased', true) $$,
    'Refused for a book copy (unchanged)'
);

-- platform/api-access: Only the owner undoes a 同人誌 bought

SELECT is(
    ARRAY[
        pg_temp.refusal($q$SELECT pg_temp.as_role('anon', '{"role":"anon"}',
            'SELECT unmark_doujinshi_bought(45204)')$q$),
        pg_temp.refusal($q$SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
            'SELECT unmark_doujinshi_bought(45204)')$q$),
        pg_temp.refusal($q$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal1"}',
            'SELECT public.require_second_factor(); SELECT unmark_doujinshi_bought(45204)')$q$)
    ]
    || ARRAY[(SELECT status::text FROM 個別資料 WHERE id = 45204)],
    ARRAY['42501', '42501', '42501', 'purchased'],
    'Other roles cannot undo a 同人誌 bought'
);
SELECT is(
    pg_temp.unmark(45204) ->> 'replayed',
    'false',
    'The owner undoes a 同人誌 bought (the call succeeds)'
);
SELECT is((SELECT status::text FROM 個別資料 WHERE id = 45204), 'want', 'The owner undoes a 同人誌 bought (want)');
SELECT is(
    ARRAY(
        SELECT has_function_privilege(r, 'unmark_doujinshi_bought(integer)', 'EXECUTE')
        FROM unnest(ARRAY['anon', 'service_role', 'discovery_worker', 'authenticated']) AS r
    ),
    ARRAY[false, false, false, true],
    'grants: unmark_doujinshi_bought'
);

SELECT * FROM finish();
ROLLBACK;
