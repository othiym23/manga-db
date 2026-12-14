BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(6);

-- access_point_drift: 同人誌 whose stored access point its links no longer
-- give (migration 20261214000100; change doujinshi, design D3; spec
-- catalog/doujinshi, A 同人誌 is identified by its access point).

CREATE FUNCTION pg_temp.stand_in(k text)
RETURNS integer
LANGUAGE sql
AS $$ SELECT サークル_id FROM stand_in_circle WHERE kind = k $$;

-- A 同人誌 with id, title, stored access point and one circle link at 1.
CREATE FUNCTION pg_temp.doujinshi(d integer, title text, ap text, circle integer)
RETURNS void
LANGUAGE sql
AS $$
    INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
    VALUES (d, title, ap, '指定なし');
    INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)
    VALUES (d, circle, 1);
$$;

INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント) VALUES
(92601, 'ぱんだ亭', 'パンダテイ', 'ぱんだ亭'),
(92602, 'うさぎ堂', 'ウサギドウ', 'うさぎ堂');
INSERT INTO 即売会_回次 (id, 即売会_id, 回次)
SELECT 92601, id, 107 FROM 即売会 WHERE 優先名称 = 'コミックマーケット';

SELECT pg_temp.doujinshi(92601, '夏の本', 'ぱんだ亭. 夏の本 (コミックマーケット 107)', 92601);
INSERT INTO 同人誌_即売会_回次 (同人誌_id, 即売会_回次_id) VALUES (92601, 92601);
SELECT pg_temp.doujinshi(92602, '夏の本', 'ぱんだ亭. 夏の本 (コミックマーケット 107) (2)', 92601);
INSERT INTO 同人誌_即売会_回次 (同人誌_id, 即売会_回次_id) VALUES (92602, 92601);
SELECT pg_temp.doujinshi(92603, '冬の本', '[サークル不明]. 冬の本', pg_temp.stand_in('unknown'));
SELECT pg_temp.doujinshi(92604, 'a (b). [c]', 'ぱんだ亭. a (b). [c] (2)', 92601);
SELECT pg_temp.doujinshi(92605, '秋の本', 'ぱんだ亭. 秋の本', 92601);
SET CONSTRAINTS circle_link_check IMMEDIATE;
SET CONSTRAINTS circle_link_check DEFERRED;

SELECT is_empty(
    'SELECT 1 FROM access_point_drift',
    'stored access points equal to their base, or base plus a qualifier, are not drift'
);

-- Scenario: A swapped circle without a rebuilt key is listed.
UPDATE 同人誌_サークル SET サークル_id = 92602 WHERE 同人誌_id = 92605;
SELECT results_eq(
    'SELECT 同人誌_id, 典拠形アクセス・ポイント, expected_access_point FROM access_point_drift',
    $$VALUES (92605, 'ぱんだ亭. 秋の本'::text, 'うさぎ堂. 秋の本'::text)$$,
    'a swapped circle without a rebuilt access point is listed with stored and expected values'
);

-- Scenario: A qualified access point is not drift.
SELECT is_empty(
    'SELECT 1 FROM access_point_drift WHERE 同人誌_id = 92602',
    'a stored <base> (2) is not drift'
);

-- Review Focus 5: regex characters in the base are compared literally.
SELECT is_empty(
    'SELECT 1 FROM access_point_drift WHERE 同人誌_id = 92604',
    'a base holding ( [ . is compared as a string'
);

-- Scenario: Swapping unknown for the real circle succeeds (the drift half).
SELECT lives_ok(
    $$
    DELETE FROM 同人誌_サークル WHERE 同人誌_id = 92603;
    INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order) VALUES (92603, 92602, 1);
    UPDATE 同人誌 SET 典拠形アクセス・ポイント = 同人誌_典拠形アクセス・ポイント(title, 92602, NULL)
    WHERE id = 92603;
    SET CONSTRAINTS ALL IMMEDIATE;
    SET CONSTRAINTS ALL DEFERRED;
    $$,
    'the swap with a rebuilt access point commits'
);
SELECT is_empty(
    'SELECT 1 FROM access_point_drift WHERE 同人誌_id = 92603',
    'the swapped 同人誌 with a rebuilt access point is not drift'
);

SELECT * FROM finish(true);
ROLLBACK;
