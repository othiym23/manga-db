BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(28);

-- The reshaped 同人誌, its 成人指定 and its fanwork links (migration
-- 20261214000100; change doujinshi, design D2, D7, D8; spec catalog/doujinshi).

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

INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント)
VALUES (92001, 'ぱんだ亭', 'パンダテイ', 'ぱんだ亭');

-- D2: the columns after the reshape.
SELECT has_column('同人誌', 'id', '同人誌 keeps its surrogate id');
SELECT has_column('同人誌', 'title', '同人誌 has title');
SELECT has_column('同人誌', '典拠形アクセス・ポイント', '同人誌 has 典拠形アクセス・ポイント');
SELECT has_column('同人誌', '成人指定', '同人誌 has 成人指定');
SELECT has_column('同人誌', 'publication_date', '同人誌 has publication_date');
SELECT has_column('同人誌', 'purchase_url', '同人誌 has purchase_url');
SELECT has_column('同人誌', 'notes', '同人誌 has notes');
SELECT hasnt_column('同人誌', 'circle_name', 'circle_name is dropped');
SELECT hasnt_column('同人誌', 'event_name', 'event_name is dropped');
SELECT hasnt_column('同人誌', 'content_rating', 'content_rating is dropped');
SELECT hasnt_column('同人誌', '著作_id', '著作_id is dropped (fanwork links replace it)');
SELECT hasnt_table('events', 'events is dropped');

-- Scenario: A blank title is refused.
SELECT throws_ok(
    $$INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定)
      VALUES ('  ', 'x. blank', '指定なし')$$,
    '23514',
    NULL,
    'a blank title is refused'
);

-- Scenario: A duplicate access point is refused.
SELECT pg_temp.doujinshi('夏の本', 'ぱんだ亭. 夏の本', 92001);
SELECT throws_ok(
    $$INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定)
      VALUES ('夏の本', 'ぱんだ亭. 夏の本', '指定なし')$$,
    '23505',
    NULL,
    'a duplicate access point is refused'
);

-- Scenario: A value outside the vocabulary is refused.
SELECT throws_ok(
    $$INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント, 成人指定)
      VALUES ('冬の本', 'ぱんだ亭. 冬の本', 'R-18')$$,
    '23503',
    NULL,
    'a 成人指定 outside the vocabulary is refused'
);

-- Scenario: An omitted designation is refused.
SELECT throws_ok(
    $$INSERT INTO 同人誌 (title, 典拠形アクセス・ポイント)
      VALUES ('冬の本', 'ぱんだ亭. 冬の本')$$,
    '23502',
    NULL,
    'an omitted 成人指定 is refused (no default)'
);

-- Scenario: The four designations are seeded.
SELECT results_eq(
    'SELECT name, jpro_code, informal_name, source FROM 成人指定 ORDER BY name',
    $$VALUES
        ('成人向け（性）'::text, '03'::text, 'R-18'::text, 'JPRO'::text),
        ('成人向け（暴力）', '04', 'R-18G', 'JPRO'),
        ('指定なし', '00', 'All ages', 'JPRO'),
        ('指定なし（R-15）', '00', 'R-15', 'owner')$$,
    'the four 成人指定 are seeded with their JPRO codes and informal names'
);

-- Scenario: All ages and R-15 share a code but stay distinct.
SELECT pg_temp.doujinshi('秋の本', 'ぱんだ亭. 秋の本', 92001);
UPDATE 同人誌 SET 成人指定 = '指定なし（R-15）' WHERE title = '秋の本';
SELECT is(
    (
        SELECT array_agg(DISTINCT r.jpro_code)
        FROM 同人誌 AS d
        JOIN 成人指定 AS r ON r.name = d.成人指定
        WHERE d.title IN ('夏の本', '秋の本')
    ),
    ARRAY['00'],
    '指定なし and 指定なし（R-15） share JPRO code 00'
);
SELECT results_eq(
    $$SELECT d.title FROM 同人誌 AS d
      JOIN 成人指定 AS r ON r.name = d.成人指定
      WHERE r.informal_name = 'R-15'$$,
    ARRAY['秋の本'],
    'filtering on informal name R-15 returns only the R-15 同人誌'
);

SELECT throws_ok(
    $$INSERT INTO 成人指定 (name, jpro_code, informal_name, source)
      VALUES ('成人向け（その他）', '07', 'R-18X', 'owner')$$,
    '23514',
    NULL,
    'a JPRO code outside 00–06 is refused'
);

-- Scenario: A crossover links two works.
INSERT INTO 著作 (title, 典拠形アクセス・ポイント)
VALUES ('作品甲', 'テスト. 作品甲'), ('作品乙', 'テスト. 作品乙');
INSERT INTO 同人誌_著作 (同人誌_id, 著作_id)
SELECT d.id, w.id
FROM 同人誌 AS d, 著作 AS w
WHERE d.title = '夏の本' AND w.title IN ('作品甲', '作品乙');
SELECT is(
    (
        SELECT count(*)::integer
        FROM 同人誌_著作 AS l
        JOIN 同人誌 AS d ON d.id = l.同人誌_id
        WHERE d.title = '夏の本'
    ),
    2,
    'a crossover 同人誌 links two 著作'
);

-- Scenario: The same work twice is refused.
SELECT throws_ok(
    $$INSERT INTO 同人誌_著作 (同人誌_id, 著作_id)
      SELECT d.id, w.id FROM 同人誌 AS d, 著作 AS w
      WHERE d.title = '夏の本' AND w.title = '作品甲'$$,
    '23505',
    NULL,
    'the same 著作 twice is refused'
);

SELECT has_table('同人誌_著作', 'the fanwork link table exists');

-- The unchecked-designation mark (design D13).
SELECT pg_temp.doujinshi('印本甲', 'ぱんだ亭. 印本甲', 92001);
SELECT pg_temp.doujinshi('印本乙', 'ぱんだ亭. 印本乙', 92001);
SELECT pg_temp.doujinshi('印本丙', 'ぱんだ亭. 印本丙', 92001);
SELECT pg_temp.doujinshi('印本丁', 'ぱんだ亭. 印本丁', 92001);
UPDATE 同人誌 SET 成人指定 = '成人向け（性）' WHERE title LIKE '印本%';
INSERT INTO 同人誌_成人指定_未確認 (同人誌_id)
SELECT id FROM 同人誌 WHERE title LIKE '印本%';

-- Scenario: Setting the designation clears the unchecked mark.
UPDATE 同人誌 SET 成人指定 = '指定なし' WHERE title = '印本甲';
SELECT is_empty(
    $$SELECT 1 FROM 同人誌_成人指定_未確認 AS m JOIN 同人誌 AS d ON d.id = m.同人誌_id
      WHERE d.title = '印本甲'$$,
    'setting the 成人指定 clears the unchecked mark'
);

-- Scenario: Confirming the same designation clears the mark.
UPDATE 同人誌 SET 成人指定 = '成人向け（性）' WHERE title = '印本乙';
SELECT is_empty(
    $$SELECT 1 FROM 同人誌_成人指定_未確認 AS m JOIN 同人誌 AS d ON d.id = m.同人誌_id
      WHERE d.title = '印本乙'$$,
    'setting the same 成人指定 again clears the unchecked mark'
);
SELECT is(
    (SELECT 成人指定 FROM 同人誌 WHERE title = '印本乙'),
    '成人向け（性）',
    'confirming leaves the 成人指定 unchanged'
);

-- Scenario: Other updates keep the mark.
UPDATE 同人誌 SET notes = 'メモ' WHERE title = '印本丙';
SELECT isnt_empty(
    $$SELECT 1 FROM 同人誌_成人指定_未確認 AS m JOIN 同人誌 AS d ON d.id = m.同人誌_id
      WHERE d.title = '印本丙'$$,
    'an update of notes keeps the unchecked mark'
);

SELECT lives_ok(
    $$DELETE FROM 同人誌_成人指定_未確認
      WHERE 同人誌_id = (SELECT id FROM 同人誌 WHERE title = '印本丁')$$,
    'deleting the mark clears it'
);

SELECT * FROM finish(true);
ROLLBACK;
