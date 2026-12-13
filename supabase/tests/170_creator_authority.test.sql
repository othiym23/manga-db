BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(21);

-- Pen names (spec catalog/creator-authority: Pen names are linked 個人;
-- design decision 2).

SELECT has_table('個人と個人との関連', '個人と個人との関連 exists');
SELECT has_view('個人_別名', '個人_別名 exists');

INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント)
VALUES
('筆名甲', 'ヒツメイコウ', 'Hitsumei Kou', '筆名甲'),
('筆名乙', 'ヒツメイオツ', 'Hitsumei Otsu', '筆名乙');

INSERT INTO 個人と個人との関連 (個人_id, 関連先_個人_id, 関連指示子)
SELECT a.id, b.id, '別名'
FROM 個人 AS a, 個人 AS b
WHERE a.優先名称 = '筆名甲' AND b.優先名称 = '筆名乙';

SELECT results_eq(
    $$SELECT p.優先名称 FROM 個人_別名 AS v JOIN 個人 AS a ON a.id = v.個人_id
      JOIN 個人 AS p ON p.id = v.別名_個人_id WHERE a.優先名称 = '筆名甲'$$,
    $$VALUES ('筆名乙')$$,
    'listing A''s linked names returns B'
);
SELECT results_eq(
    $$SELECT p.優先名称 FROM 個人_別名 AS v JOIN 個人 AS a ON a.id = v.個人_id
      JOIN 個人 AS p ON p.id = v.別名_個人_id WHERE a.優先名称 = '筆名乙'$$,
    $$VALUES ('筆名甲')$$,
    'listing B''s linked names returns A'
);
SELECT results_eq(
    $$SELECT 関連指示子 FROM 個人_別名 WHERE 個人_id = (SELECT id FROM 個人 WHERE 優先名称 = '筆名甲')$$,
    $$VALUES ('別名')$$,
    'the view carries the 関連指示子'
);

SELECT throws_ok(
    $$INSERT INTO 個人と個人との関連 (個人_id, 関連先_個人_id, 関連指示子)
      SELECT b.id, a.id, '別名' FROM 個人 AS a, 個人 AS b
      WHERE a.優先名称 = '筆名甲' AND b.優先名称 = '筆名乙'$$,
    '23505',
    'duplicate key value violates unique constraint "個人と個人との関連_pair_key"',
    'the reversed pair is rejected by the least/greatest unique index'
);
SELECT throws_ok(
    $$INSERT INTO 個人と個人との関連 (個人_id, 関連先_個人_id, 関連指示子)
      SELECT a.id, a.id, '別名' FROM 個人 AS a WHERE a.優先名称 = '筆名甲'$$,
    '23514',
    'new row for relation "個人と個人との関連" violates check constraint "個人と個人との関連_distinct_check"',
    'a self-link is rejected by the distinct CHECK'
);
SELECT throws_ok(
    $$INSERT INTO 個人と個人との関連 (個人_id, 関連先_個人_id, 関連指示子)
      SELECT b.id, a.id, '本名' FROM 個人 AS a, 個人 AS b
      WHERE a.優先名称 = '筆名甲' AND b.優先名称 = '筆名乙'$$,
    '23514',
    'new row for relation "個人と個人との関連" violates check constraint "個人と個人との関連_関連指示子_check"',
    '本名 is rejected by the 関連指示子 CHECK'
);
SELECT throws_ok(
    $$DELETE FROM 個人 WHERE 優先名称 = '筆名甲'$$,
    '23503',
    'update or delete on table "個人" violates foreign key constraint "個人と個人との関連_個人_id_fkey" on table "個人と個人との関連"',
    'a linked 個人 cannot be deleted (RESTRICT)'
);

-- Circles (spec catalog/creator-authority: Circles have members; ADR-009 §5).

SELECT has_table('サークル', 'サークル exists');
SELECT has_table('個人_サークル', '個人_サークル exists');

INSERT INTO サークル (優先名称, 優先名称の読み, 典拠形アクセス・ポイント, 優先名称_ローマ字読み形)
VALUES
('円甲', 'エンコウ', '円甲', 'En Kou'),
('円乙', 'エンオツ', '円乙', NULL);

INSERT INTO 個人_サークル (個人_id, サークル_id)
SELECT p.id, c.id FROM 個人 AS p, サークル AS c
WHERE p.優先名称 = '筆名甲' AND c.優先名称 IN ('円甲', '円乙');

SELECT results_eq(
    $$SELECT p.優先名称 FROM 個人_サークル AS m JOIN サークル AS c ON c.id = m.サークル_id
      JOIN 個人 AS p ON p.id = m.個人_id WHERE c.優先名称 = '円甲'$$,
    $$VALUES ('筆名甲')$$,
    'the first circle lists the 個人 as a member'
);
SELECT results_eq(
    $$SELECT p.優先名称 FROM 個人_サークル AS m JOIN サークル AS c ON c.id = m.サークル_id
      JOIN 個人 AS p ON p.id = m.個人_id WHERE c.優先名称 = '円乙'$$,
    $$VALUES ('筆名甲')$$,
    'the second circle lists the same 個人 as a member'
);

SELECT lives_ok(
    $$INSERT INTO サークル (優先名称, 優先名称の読み, 典拠形アクセス・ポイント)
      VALUES ('円独', 'エンドク', '円独')$$,
    'a サークル with no members and no 同人誌 is accepted'
);
SELECT lives_ok(
    $$DELETE FROM サークル WHERE 優先名称 = '円独'$$,
    'a サークル with no members can be deleted'
);

SELECT throws_ok(
    $$INSERT INTO サークル (優先名称, 優先名称の読み, 典拠形アクセス・ポイント)
      VALUES ('円丙', '', '円丙')$$,
    '23514',
    'value for domain name_reading violates check constraint "name_reading_has_katakana"',
    'an empty circle reading is rejected'
);
SELECT throws_ok(
    $$INSERT INTO サークル (優先名称, 優先名称の読み, 典拠形アクセス・ポイント)
      VALUES ('円丙', 'ABC', '円丙')$$,
    '23514',
    'value for domain name_reading violates check constraint "name_reading_has_katakana"',
    'a circle reading without katakana is rejected'
);
SELECT throws_ok(
    $$INSERT INTO サークル (優先名称, 優先名称の読み, 典拠形アクセス・ポイント)
      VALUES (' ', 'エンヘイ', '円丙')$$,
    '23514',
    'new row for relation "サークル" violates check constraint "サークル_優先名称_check"',
    'a blank circle name is rejected'
);
SELECT throws_ok(
    $$INSERT INTO サークル (優先名称, 優先名称の読み, 典拠形アクセス・ポイント)
      VALUES ('円丙', 'エンヘイ', '円甲')$$,
    '23505',
    'duplicate key value violates unique constraint "サークル_典拠形アクセス・ポイント_key"',
    'a duplicate circle access point is rejected'
);
SELECT throws_ok(
    $$INSERT INTO 個人_サークル (個人_id, サークル_id)
      SELECT p.id, c.id FROM 個人 AS p, サークル AS c
      WHERE p.優先名称 = '筆名甲' AND c.優先名称 = '円甲'$$,
    '23505',
    'duplicate key value violates unique constraint "個人_サークル_pkey"',
    'a duplicate membership is rejected'
);
SELECT throws_ok(
    $$DELETE FROM サークル WHERE 優先名称 = '円甲'$$,
    '23503',
    'update or delete on table "サークル" violates foreign key constraint "個人_サークル_サークル_id_fkey" on table "個人_サークル"',
    'a circle with members cannot be deleted (RESTRICT)'
);

SELECT * FROM finish();
ROLLBACK;
