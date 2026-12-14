BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(19);

-- 同人誌 circle links and the stand-in circles (migration 20261214000100;
-- change doujinshi, design D4, D5; spec catalog/doujinshi, Every 同人誌 links
-- at least one サークル and Stand-in circles stand for a missing circle).
--
-- circle_link_check is deferred to commit. Each case runs its statements and
-- SET CONSTRAINTS circle_link_check IMMEDIATE inside one throws_ok or lives_ok
-- string, so a failure rolls back with its own subtransaction.

-- A 同人誌 with one circle link at position 1 (成人指定 指定なし). Later test
-- files copy this helper.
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

INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント) VALUES
(92101, 'サークル甲', 'サークルコウ', 'サークル甲'),
(92102, 'サークル乙', 'サークルオツ', 'サークル乙');

-- Scenario: Both stand-ins exist after the migrations.
SELECT results_eq(
    $$SELECT kind, s.優先名称, english_name
      FROM stand_in_circle JOIN サークル AS s ON s.id = サークル_id
      ORDER BY kind$$,
    $$VALUES
        ('unknown'::text, '[サークル不明]'::text, '[unknown]'::text),
        ('unlisted', '[サークル名なし]', '[unlisted]')$$,
    'exactly the two stand-ins exist, with their names and English display names'
);
SELECT results_eq(
    $$SELECT s.優先名称の読み::text, s.典拠形アクセス・ポイント = s.優先名称
      FROM stand_in_circle JOIN サークル AS s ON s.id = サークル_id
      ORDER BY kind$$,
    $$VALUES ('サークルフメイ'::text, true), ('サークルメイナシ', true)$$,
    'the stand-ins'' readings, and access points equal to their 優先名称'
);

-- Scenario: A 合同誌 names two circles.
SELECT lives_ok(
    $$
    WITH d AS (
        INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定)
        VALUES ('合同本', 'サークル甲. 合同本', '指定なし') RETURNING id
    )
    INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)
    SELECT d.id, c.id, c.n FROM d, (VALUES (92101, 1), (92102, 2)) AS c (id, n);
    SET CONSTRAINTS circle_link_check IMMEDIATE;
    SET CONSTRAINTS circle_link_check DEFERRED;
    $$,
    'a 合同誌 linking circles A (1) and B (2) passes the commit check'
);
SELECT is(
    (
        SELECT count(*)::integer FROM 同人誌_サークル AS l
        JOIN 同人誌 AS d ON d.id = l.同人誌_id WHERE d.title = '合同本'
    ),
    2,
    'both links of the 合同誌 exist'
);

-- Scenario: A 同人誌 inserted without a circle fails at commit.
SELECT throws_ok(
    $$
    INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定)
    VALUES ('孤本', 'サークル甲. 孤本', '指定なし');
    SET CONSTRAINTS circle_link_check IMMEDIATE;
    SET CONSTRAINTS circle_link_check DEFERRED;
    $$,
    '23514',
    NULL,
    'a 同人誌 with no circle link fails at commit'
);

-- Scenario: Removing the last circle fails at commit.
SELECT pg_temp.doujinshi('単独本', 'サークル甲. 単独本', 92101);
SET CONSTRAINTS circle_link_check IMMEDIATE;
SET CONSTRAINTS circle_link_check DEFERRED;
SELECT throws_ok(
    $$
    DELETE FROM 同人誌_サークル
    WHERE 同人誌_id = (SELECT id FROM 同人誌 WHERE title = '単独本');
    SET CONSTRAINTS circle_link_check IMMEDIATE;
    SET CONSTRAINTS circle_link_check DEFERRED;
    $$,
    '23514',
    NULL,
    'deleting a 同人誌''s only circle link fails at commit'
);

-- Scenario: The same circle twice is refused.
SELECT throws_ok(
    $$INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)
      SELECT id, 92101, 2 FROM 同人誌 WHERE title = '単独本'$$,
    '23505',
    NULL,
    'the same circle twice is refused'
);

SELECT throws_ok(
    $$INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)
      SELECT id, 92102, 1 FROM 同人誌 WHERE title = '単独本'$$,
    '23505',
    NULL,
    'two links at one display_order are refused'
);

SELECT lives_ok(
    $$
    SET CONSTRAINTS 同人誌_サークル_同人誌_id_display_order_key DEFERRED;
    UPDATE 同人誌_サークル SET display_order = 3 - display_order
    WHERE 同人誌_id = (SELECT id FROM 同人誌 WHERE title = '合同本');
    SET CONSTRAINTS 同人誌_サークル_同人誌_id_display_order_key IMMEDIATE;
    SET CONSTRAINTS circle_link_check IMMEDIATE;
    SET CONSTRAINTS circle_link_check DEFERRED;
    $$,
    'swapping two positions in one transaction succeeds with the order key deferred'
);

SELECT lives_ok(
    $$
    UPDATE 同人誌_サークル SET display_order = 5
    WHERE 同人誌_id = (SELECT id FROM 同人誌 WHERE title = '単独本');
    SET CONSTRAINTS circle_link_check IMMEDIATE;
    SET CONSTRAINTS circle_link_check DEFERRED;
    $$,
    'an update of display_order alone passes the commit check'
);

-- Scenario: A stand-in with another circle fails at commit.
SELECT throws_ok(
    $$
    WITH d AS (
        INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定)
        VALUES ('混在本', '[サークル不明]. 混在本', '指定なし') RETURNING id
    )
    INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)
    SELECT d.id, c.id, c.n
    FROM d, (VALUES (pg_temp.stand_in('unknown'), 1), (92101, 2)) AS c (id, n);
    SET CONSTRAINTS circle_link_check IMMEDIATE;
    SET CONSTRAINTS circle_link_check DEFERRED;
    $$,
    '23514',
    NULL,
    'a stand-in linked together with a real circle fails at commit'
);

-- Scenario: A stand-in cannot have members.
INSERT INTO 個人 (id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント)
VALUES (92101, '会員甲', 'カイインコウ', 'Kaiin Kou', '会員甲');
SELECT throws_ok(
    $$INSERT INTO 個人_サークル (個人_id, サークル_id)
      VALUES (92101, pg_temp.stand_in('unlisted'))$$,
    '23514',
    NULL,
    'a 個人 cannot be a member of a stand-in'
);
SELECT lives_ok(
    $$INSERT INTO 個人_サークル (個人_id, サークル_id) VALUES (92101, 92101)$$,
    'a 個人 can still be a member of a real circle'
);

-- Scenario: A stand-in cannot be renamed.
SELECT throws_ok(
    $$UPDATE サークル SET 優先名称 = '不明' WHERE id = pg_temp.stand_in('unknown')$$,
    '23514',
    NULL,
    'a stand-in''s 優先名称 cannot change'
);
SELECT throws_ok(
    $$UPDATE サークル SET 優先名称の読み = 'フメイ' WHERE id = pg_temp.stand_in('unknown')$$,
    '23514',
    NULL,
    'a stand-in''s reading cannot change'
);
SELECT throws_ok(
    $$UPDATE サークル SET 典拠形アクセス・ポイント = '不明' WHERE id = pg_temp.stand_in('unknown')$$,
    '23514',
    NULL,
    'a stand-in''s access point cannot change'
);
SELECT lives_ok(
    $$UPDATE サークル SET notes = 'メモ' WHERE id = pg_temp.stand_in('unknown')$$,
    'a stand-in''s notes can change'
);

-- Scenario: A stand-in cannot be deleted.
SELECT throws_ok(
    $$DELETE FROM サークル WHERE id = pg_temp.stand_in('unknown')$$,
    '23503',
    NULL,
    'the unknown stand-in サークル cannot be deleted'
);

-- Swap: replace the unknown link with a real circle in one transaction. Task 4
-- (213) adds the access-point half, and 215 the drift half.
SELECT pg_temp.doujinshi('不明本', '[サークル不明]. 不明本', pg_temp.stand_in('unknown'));
SET CONSTRAINTS circle_link_check IMMEDIATE;
SET CONSTRAINTS circle_link_check DEFERRED;
SELECT lives_ok(
    $$
    DELETE FROM 同人誌_サークル
    WHERE 同人誌_id = (SELECT id FROM 同人誌 WHERE title = '不明本');
    INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)
    SELECT id, 92102, 1 FROM 同人誌 WHERE title = '不明本';
    SET CONSTRAINTS circle_link_check IMMEDIATE;
    SET CONSTRAINTS circle_link_check DEFERRED;
    $$,
    'swapping the unknown link for a real circle passes the commit check'
);

SELECT * FROM finish(true);
ROLLBACK;
