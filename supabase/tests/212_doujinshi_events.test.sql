BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(7);

-- 即売会, their numbered iterations and the 同人誌 event link (migration
-- 20261214000100; change doujinshi, design D6; spec catalog/doujinshi, A 同人誌
-- links at most one event iteration).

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

-- Scenario: The seeded events exist.
SELECT results_eq(
    'SELECT 優先名称 FROM 即売会 ORDER BY 優先名称 COLLATE "C"',
    ARRAY[
        'COMIC1☆', 'GirlsLoveFestival', 'こみっくトレジャー', 'ふたけっと', 'コミックマーケット', 'コミティア',
        '秋葉原超同人祭＋', '関西コミティア'
    ],
    'コミックマーケット, コミティア, こみっくトレジャー, 関西コミティア, 秋葉原超同人祭＋, ふたけっと, '
    'GirlsLoveFestival and COMIC1☆ are seeded'
);

-- Scenario: An iteration is recorded once.
INSERT INTO 即売会_回次 (id, 即売会_id, 回次)
SELECT 92201, id, 107 FROM 即売会 WHERE 優先名称 = 'コミックマーケット';
INSERT INTO 即売会_回次 (id, 即売会_id, 回次)
SELECT 92202, id, 108 FROM 即売会 WHERE 優先名称 = 'コミックマーケット';
SELECT throws_ok(
    $$INSERT INTO 即売会_回次 (即売会_id, 回次)
      SELECT id, 107 FROM 即売会 WHERE 優先名称 = 'コミックマーケット'$$,
    '23505',
    NULL,
    'a second コミックマーケット 107 is refused'
);

-- Scenario: A zero 回次 is refused.
SELECT throws_ok(
    $$INSERT INTO 即売会_回次 (即売会_id, 回次)
      SELECT id, 0 FROM 即売会 WHERE 優先名称 = 'コミティア'$$,
    '23514',
    NULL,
    'a 回次 of 0 is refused'
);

SELECT throws_ok(
    $$INSERT INTO 即売会 (優先名称, 優先名称の読み) VALUES ('  ', 'ソクバイカイ')$$,
    '23514',
    NULL,
    'a blank 即売会 優先名称 is refused'
);

-- Scenario: A second event for one 同人誌 is refused.
INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント)
VALUES (92201, 'ぱんだ亭', 'パンダテイ', 'ぱんだ亭');
SELECT pg_temp.doujinshi('夏の本', 'ぱんだ亭. 夏の本 (コミックマーケット 107)', 92201);
INSERT INTO 同人誌_即売会_回次 (同人誌_id, 即売会_回次_id)
SELECT id, 92201 FROM 同人誌 WHERE title = '夏の本';
SELECT is(
    (
        SELECT r.回次 FROM 同人誌_即売会_回次 AS l
        JOIN 即売会_回次 AS r ON r.id = l.即売会_回次_id
        JOIN 同人誌 AS d ON d.id = l.同人誌_id
        WHERE d.title = '夏の本'
    ),
    107,
    'a 同人誌 links one iteration'
);
SELECT throws_ok(
    $$INSERT INTO 同人誌_即売会_回次 (同人誌_id, 即売会_回次_id)
      SELECT id, 92202 FROM 同人誌 WHERE title = '夏の本'$$,
    '23505',
    NULL,
    'a second iteration for one 同人誌 is refused'
);

SELECT hasnt_column('同人誌', 'event_name', 'no 同人誌 column stands for a missing event link');

SELECT * FROM finish(true);
ROLLBACK;
