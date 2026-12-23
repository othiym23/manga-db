BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(32);

-- The doujinshi read surface and its API exposure (migration 20261214000100;
-- change doujinshi, design D9, D10; specs catalog/doujinshi, The owner can look
-- up a doujinshi and Wanted doujinshi have their own list, and
-- platform/api-access, Only the owner reads and keeps doujinshi).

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

-- Runs a query as the signed-in owner (aal2) and returns its first column as
-- text, rows joined with '|'.
CREATE FUNCTION pg_temp.as_owner(query text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v text;
BEGIN
    PERFORM set_config('request.jwt.claims', '{"role":"authenticated","aal":"aal2"}', true);
    SET LOCAL ROLE authenticated;
    EXECUTE format('SELECT string_agg(x::text, ''|'') FROM (%s) AS q (x)', query) INTO v;
    RESET ROLE;
    RETURN v;
END;
$$;

-- A 同人誌 with one circle link at position 1 (成人指定 指定なし), as in 211.
CREATE FUNCTION pg_temp.doujinshi(title text, ap text, circle integer)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    v_id integer;
BEGIN
    INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定)
    VALUES (title, ap, '指定なし')
    RETURNING id INTO v_id;
    INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)
    VALUES (v_id, circle, 1);
    RETURN v_id;
END;
$$;

CREATE FUNCTION pg_temp.stand_in(k text)
RETURNS integer
LANGUAGE sql
AS $$ SELECT サークル_id FROM stand_in_circle WHERE kind = k $$;

INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント, 優先名称_ローマ字読み形)
VALUES (92401, 'ぱんだ亭', 'パンダテイ', 'ぱんだ亭', 'Panda-tei');

SELECT pg_temp.doujinshi('ＮＥＷ ＧＡＭＥ本', 'ぱんだ亭. ＮＥＷ ＧＡＭＥ本', 92401);
SELECT pg_temp.doujinshi('所蔵本', 'ぱんだ亭. 所蔵本', 92401);
SELECT pg_temp.doujinshi('欲しい本', 'ぱんだ亭. 欲しい本', 92401);
SELECT pg_temp.doujinshi('謎の本甲', '[サークル不明]. 謎の本甲', pg_temp.stand_in('unknown'));
SELECT pg_temp.doujinshi('謎の本乙', '[サークル不明]. 謎の本乙', pg_temp.stand_in('unknown'));
SELECT pg_temp.doujinshi('100%本', 'ぱんだ亭. 100%本', 92401);
SELECT pg_temp.doujinshi('1000本', 'ぱんだ亭. 1000本', 92401);
SELECT pg_temp.doujinshi('C11', 'ぱんだ亭. C11', 92401);
INSERT INTO 個別資料 (同人誌_id, status, copy_number)
SELECT id, 'shelved', 1 FROM 同人誌 WHERE title = '所蔵本';
INSERT INTO 個別資料 (同人誌_id, status, copy_number)
SELECT id, 'want', 1 FROM 同人誌 WHERE title = '欲しい本';
SET CONSTRAINTS circle_link_check IMMEDIATE;
SET CONSTRAINTS circle_link_check DEFERRED;

-- Scenario: A half-width query finds a full-width title.
SELECT results_eq(
    $$SELECT title FROM circle_or_title_lookup('new game')$$,
    ARRAY['ＮＥＷ ＧＡＭＥ本'],
    'a half-width query finds a full-width title'
);

-- Scenario: A circle's romanized name finds its books.
SELECT ok(
    (SELECT bool_and(サークル = ARRAY['ぱんだ亭']) AND count(*) = 6 FROM circle_or_title_lookup('PANDA')),
    'the romanized name finds every book of the circle, with its 優先名称'
);

-- Scenario: An owned copy shows as owned.
SELECT results_eq(
    $$SELECT 所蔵, 個別資料_id = ARRAY[(SELECT id FROM 個別資料 WHERE 同人誌_id = l.同人誌_id)],
             item_statuses
      FROM circle_or_title_lookup('所蔵本') AS l$$,
    $$VALUES (true, true, '{shelved}'::item_status [])$$,
    'a shelved copy is owned, with its id and status'
);

-- Scenario: A wanted copy is not owned.
SELECT results_eq(
    $$SELECT 所蔵, item_statuses FROM circle_or_title_lookup('欲しい本')$$,
    $$VALUES (false, '{want}'::item_status [])$$,
    'a want copy is not owned'
);

SELECT results_eq(
    $$SELECT 所蔵, 個別資料_id, item_statuses, 著作_id FROM 同人誌_一覧 WHERE title = 'C11'$$,
    $$VALUES (false, '{}'::integer [], '{}'::item_status [], '{}'::integer [])$$,
    'a 同人誌 with no copies or works has empty arrays, not NULL'
);

-- Scenario: A stand-in's name does not match.
SELECT is_empty(
    $$SELECT 1 FROM circle_or_title_lookup('不明')$$,
    'a stand-in''s name does not match the lookup'
);

-- Scenario: A blank query returns nothing.
SELECT is_empty(
    $$SELECT 1 FROM circle_or_title_lookup('  ')$$,
    'a blank query returns no rows'
);

-- Review Focus 4: LIKE wildcards in a query match literally.
SELECT results_eq(
    $$SELECT title FROM circle_or_title_lookup('100%')$$,
    ARRAY['100%本'],
    '% in a query matches literally'
);
SELECT is_empty(
    $$SELECT 1 FROM circle_or_title_lookup('C_1')$$,
    '_ in a query matches literally'
);

SELECT results_eq(
    $$SELECT 即売会, 回次, 成人指定, informal_name, 成人指定_未確認
      FROM 同人誌_一覧 WHERE title = '所蔵本'$$,
    $$VALUES (NULL::text, NULL::integer, '指定なし'::text, 'All ages'::text, false)$$,
    'the list gives the designation, its informal name and the unchecked flag'
);

-- Scenario: A wanted doujinshi is on its own list.
SELECT results_eq(
    $$SELECT title, status FROM doujinshi_purchase_list$$,
    $$VALUES ('欲しい本'::text, 'want'::item_status)$$,
    'the want copy is on doujinshi_purchase_list'
);
SELECT is_empty(
    $$SELECT 1 FROM purchase_list
      WHERE 個別資料_id IN (SELECT 個別資料_id FROM doujinshi_purchase_list)$$,
    'purchase_list does not list the 同人誌 copy'
);

-- Scenario: An owned doujinshi is not on the list.
SELECT is_empty(
    $$SELECT 1 FROM doujinshi_purchase_list WHERE title = '所蔵本'$$,
    'a shelved 同人誌 is not on the wanted list'
);

-- Scenario: The two lists use the same statuses.
SELECT set_eq(
    $$SELECT unnest(regexp_matches(pg_get_viewdef('doujinshi_purchase_list'::regclass),
                                    '''([a-z ]+)''::item_status', 'g'))$$,
    $$SELECT unnest(regexp_matches(pg_get_viewdef('purchase_list'::regclass),
                                    '''([a-z ]+)''::item_status', 'g'))$$,
    'doujinshi_purchase_list and purchase_list use the same statuses'
);

-- Scenario: The owner looks up a doujinshi.
SELECT is(
    pg_temp.as_owner($$SELECT 所蔵 FROM circle_or_title_lookup('所蔵')$$),
    'true',
    'aal2: the lookup returns an owned 同人誌, shown as owned'
);

-- Scenario: The owner adds a wanted doujinshi.
SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}', $s$
        WITH d AS (
            INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定)
            VALUES ('新刊', 'ぱんだ亭. 新刊', '成人向け（性）') RETURNING id
        ), l AS (
            INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)
            SELECT id, 92401, 1 FROM d
        )
        INSERT INTO 個別資料 (同人誌_id, status) SELECT id, 'want' FROM d;
        SET CONSTRAINTS ALL IMMEDIATE;
        SET CONSTRAINTS ALL DEFERRED;
    $s$)$$,
    'aal2: inserting a 同人誌, its circle link and a want copy commits'
);
SELECT is(
    pg_temp.as_owner($$SELECT status FROM doujinshi_purchase_list WHERE title = '新刊'$$),
    'want',
    'aal2: the new want copy is on the wanted list'
);

-- Scenario: The owner clears an unchecked designation.
INSERT INTO 同人誌_成人指定_未確認 (同人誌_id) SELECT id FROM 同人誌 WHERE title = '新刊';
SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
        'DELETE FROM 同人誌_成人指定_未確認')$$,
    'aal2: deleting an unchecked mark succeeds'
);
SELECT is_empty('SELECT 1 FROM 同人誌_成人指定_未確認', 'the mark is gone');

-- Scenario: The owner cannot change the fixed vocabularies.
SELECT throws_ok(
    $$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
        'DELETE FROM 成人指定 WHERE name = ''成人向け（暴力）''')$$,
    '42501',
    NULL,
    'aal2: deleting a 成人指定 is refused'
);
SELECT throws_ok(
    $$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
        'DELETE FROM stand_in_circle')$$,
    '42501',
    NULL,
    'aal2: deleting a stand-in marking is refused'
);
SELECT throws_ok(
    $$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
        'INSERT INTO 成人指定 (name, jpro_code, informal_name, source) VALUES (''x'', ''01'', ''x'', ''owner'')')$$,
    '42501',
    NULL,
    'aal2: inserting a 成人指定 is refused'
);

-- Scenario: The discovery worker cannot read doujinshi.
SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}', 'SELECT 1 FROM 同人誌')$$,
    '42501',
    NULL,
    'discovery_worker cannot read 同人誌'
);
SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}',
        'SELECT 1 FROM circle_or_title_lookup(''x'')')$$,
    '42501',
    NULL,
    'discovery_worker cannot call the lookup'
);
SELECT is_empty(
    $$SELECT c.relname, p.privilege_type
      FROM pg_class AS c,
           LATERAL (SELECT unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']) AS privilege_type) AS p
      WHERE c.relnamespace = 'public'::regnamespace
        AND c.relname IN ('同人誌', '成人指定', '同人誌_サークル', 'stand_in_circle',
                          '同人誌_成人指定_未確認', '即売会', '即売会_回次', '同人誌_即売会_回次',
                          '同人誌_著作', '同人誌_一覧', 'doujinshi_purchase_list', '即売会_回次_開催', 'access_point_drift',
                          '同人誌_関連', '同人誌_書影')
        AND has_table_privilege('discovery_worker', c.oid, p.privilege_type)$$,
    'discovery_worker has no privilege on the doujinshi tables and views'
);

-- Scenario: A password-only session cannot look up doujinshi (the API runs
-- require_second_factor before every request; the smoke check tests the API).
SELECT throws_ok(
    $$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal1"}',
        'SELECT public.require_second_factor()')$$,
    '42501',
    'second factor required',
    'aal1: the pre-request check refuses the session'
);

-- Function privileges.
SELECT ok(
    has_function_privilege('authenticated', 'circle_or_title_lookup(text)', 'EXECUTE')
    AND has_function_privilege('authenticated', '同人誌_典拠形アクセス・ポイント(text, integer, integer)', 'EXECUTE'),
    'authenticated may execute the lookup and the access-point function'
);
SELECT ok(
    NOT has_function_privilege('anon', 'circle_or_title_lookup(text)', 'EXECUTE')
    AND NOT has_function_privilege('discovery_worker', 'circle_or_title_lookup(text)', 'EXECUTE'),
    'anon and discovery_worker may not execute the lookup'
);
SELECT ok(
    NOT has_function_privilege('anon', '同人誌_典拠形アクセス・ポイント(text, integer, integer)', 'EXECUTE')
    AND NOT has_function_privilege(
        'discovery_worker', '同人誌_典拠形アクセス・ポイント(text, integer, integer)', 'EXECUTE'
    ),
    'anon and discovery_worker may not execute the access-point function'
);
SELECT is_empty(
    $$SELECT r, f FROM unnest(ARRAY['anon', 'authenticated', 'discovery_worker', 'service_role']) AS r,
             unnest(ARRAY['check_circle_links()', 'check_stand_in_circle()', 'clear_unchecked_rating()']) AS f
      WHERE has_function_privilege(r, f, 'EXECUTE')$$,
    'no API role may execute the three trigger functions'
);

SELECT has_view('同人誌_一覧', 'the list view exists');
SELECT is(
    ARRAY(
        SELECT attname::text FROM pg_attribute
        WHERE attrelid = '同人誌_一覧'::regclass AND attnum > 0 ORDER BY attnum
    ),
    ARRAY[
        '同人誌_id', 'title', '典拠形アクセス・ポイント', 'サークル_id', 'サークル',
        '即売会_回次_id', '即売会', '回次', '成人指定', 'informal_name', '成人指定_未確認',
        'publication_date', 'purchase_url', '著作_id', '所蔵', '個別資料_id', 'item_statuses'
    ],
    '同人誌_一覧 has the D9 columns, in order'
);

SELECT * FROM finish(true);
ROLLBACK;
