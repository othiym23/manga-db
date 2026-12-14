BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(37);

-- Relations between 著作 (spec catalog/work-relations; ADR-011 §1).

SELECT has_table('著作間の関連', '著作間の関連 exists');
SELECT has_table('著作間の関連_関連指示子', '著作間の関連_関連指示子 exists');
SELECT has_view('著作_関連先', '著作_関連先 exists');

SELECT col_is_pk('著作間の関連', 'id', '著作間の関連 has a surrogate key');
SELECT col_is_pk('著作間の関連_関連指示子', 'name', 'the vocabulary is keyed by name');
SELECT fk_ok('著作間の関連', '記述対象_著作_id', '著作', 'id', '記述対象 references 著作');
SELECT fk_ok('著作間の関連', '関連先_著作_id', '著作', 'id', '関連先 references 著作');
SELECT fk_ok('著作間の関連', '関連指示子', '著作間の関連_関連指示子', 'name', '関連指示子 references the vocabulary');

SELECT col_type_is('著作間の関連', 'id', 'integer', 'id type');
SELECT col_type_is('著作間の関連', '記述対象_著作_id', 'integer', '記述対象_著作_id type');
SELECT col_type_is('著作間の関連', '関連先_著作_id', 'integer', '関連先_著作_id type');
SELECT col_type_is('著作間の関連', '関連指示子', 'text', '関連指示子 type');
SELECT col_type_is('著作間の関連', 'notes', 'text', 'notes type');
SELECT col_type_is('著作間の関連', 'created_at', 'timestamp with time zone', 'created_at type');
SELECT col_type_is('著作間の関連', 'modified_at', 'timestamp with time zone', 'modified_at type');
SELECT col_type_is('著作間の関連_関連指示子', 'name', 'text', 'name type');
SELECT col_type_is('著作間の関連_関連指示子', 'inverse', 'text', 'inverse type');
SELECT col_type_is('著作間の関連_関連指示子', 'english_label', 'text', 'english_label type');
SELECT col_type_is('著作間の関連_関連指示子', 'english_inverse_label', 'text', 'english_inverse_label type');
SELECT col_type_is('著作間の関連_関連指示子', 'source', 'text', 'source type');
SELECT col_type_is('著作間の関連_関連指示子', 'created_at', 'timestamp with time zone', 'vocabulary created_at type');
SELECT col_type_is('著作間の関連_関連指示子', 'modified_at', 'timestamp with time zone', 'vocabulary modified_at type');

INSERT INTO 著作 (title, 典拠形アクセス・ポイント)
VALUES
('関連テスト漫画', '関連テスト漫画'),
('関連テスト小説', '関連テスト小説'),
('関連テストアンソロジー', '関連テストアンソロジー');

-- A novelization relates to its manga.
SELECT lives_ok(
    $$INSERT INTO 著作間の関連 (記述対象_著作_id, 関連先_著作_id, 関連指示子)
      SELECT m.id, n.id, '小説化' FROM 著作 AS m, 著作 AS n
      WHERE m.title = '関連テスト漫画' AND n.title = '関連テスト小説'$$,
    'A novelization relates to its manga'
);
SELECT throws_ok(
    $$INSERT INTO 著作間の関連 (記述対象_著作_id, 関連先_著作_id, 関連指示子)
      SELECT n.id, m.id, '漫画化' FROM 著作 AS m, 著作 AS n
      WHERE m.title = '関連テスト漫画' AND n.title = '関連テスト小説'$$,
    '23505',
    'duplicate key value violates unique constraint "著作間の関連_pair_key"',
    'The reversed pair is rejected'
);
SELECT throws_ok(
    $$INSERT INTO 著作間の関連 (記述対象_著作_id, 関連先_著作_id, 関連指示子)
      SELECT m.id, m.id, '小説化' FROM 著作 AS m WHERE m.title = '関連テスト漫画'$$,
    '23514',
    'new row for relation "著作間の関連" violates check constraint "著作間の関連_distinct_check"',
    'A work cannot relate to itself'
);
SELECT throws_ok(
    $$INSERT INTO 著作間の関連 (記述対象_著作_id, 関連先_著作_id, 関連指示子)
      SELECT m.id, a.id, '映画化' FROM 著作 AS m, 著作 AS a
      WHERE m.title = '関連テスト漫画' AND a.title = '関連テストアンソロジー'$$,
    '23503',
    'insert or update on table "著作間の関連" violates foreign key constraint "著作間の関連_関連指示子_fkey"',
    'A designator outside the vocabulary is rejected'
);
SELECT throws_ok(
    $$DELETE FROM 著作 WHERE title = '関連テスト小説'$$,
    '23503',
    'update or delete on table "著作" violates foreign key constraint "著作間の関連_関連先_著作_id_fkey" on table "著作間の関連"',
    'A related work cannot be deleted'
);

-- The vocabulary.
SELECT results_eq(
    $$SELECT name FROM 著作間の関連_関連指示子 ORDER BY name COLLATE "C"$$,
    $$SELECT n FROM unnest(ARRAY[
        'アンソロジー', 'スピンオフ', 'ガイド', '図版', '外伝', '小説化', '漫画化',
        '増補', '付属', '続編', '過去編'
    ]) AS n ORDER BY n COLLATE "C"$$,
    'Every seeded designator is present (11, no unknown)'
);
SELECT is(
    (SELECT count(*) FROM 著作間の関連_関連指示子
     WHERE btrim(inverse) = '' OR btrim(english_label) = ''
         OR btrim(english_inverse_label) = '' OR btrim(source) = ''),
    0::bigint,
    'Every designator has an inverse, English labels and a source'
);
SELECT is(
    (SELECT inverse FROM 著作間の関連_関連指示子 WHERE name = '外伝'),
    '本編',
    '外伝''s inverse is 本編'
);
SELECT is(
    (SELECT count(*) FROM 著作間の関連_関連指示子
     WHERE name IN ('アンソロジー', 'スピンオフ', '外伝')
         AND source LIKE '%#C.1.0%' AND source LIKE '%派生%'),
    3::bigint,
    'A local designator names its broader term'
);

-- A series lists its anthology, and the anthology its series.
INSERT INTO 著作間の関連 (記述対象_著作_id, 関連先_著作_id, 関連指示子)
SELECT m.id, a.id, 'アンソロジー' FROM 著作 AS m, 著作 AS a
WHERE m.title = '関連テスト漫画' AND a.title = '関連テストアンソロジー';

SELECT results_eq(
    $$SELECT v.関連指示子, v.english_label, v.title FROM 著作_関連先 AS v
      WHERE v.著作_id = (SELECT id FROM 著作 WHERE title = '関連テスト漫画')
          AND v.関連先_著作_id = (SELECT id FROM 著作 WHERE title = '関連テストアンソロジー')$$,
    $$VALUES ('アンソロジー', 'anthology', '関連テストアンソロジー')$$,
    'The series lists its anthology under アンソロジー'
);
SELECT results_eq(
    $$SELECT v.関連指示子, v.english_label, v.典拠形アクセス・ポイント FROM 著作_関連先 AS v
      WHERE v.著作_id = (SELECT id FROM 著作 WHERE title = '関連テストアンソロジー')$$,
    $$VALUES ('原作', 'anthology of', '関連テスト漫画')$$,
    'The anthology lists its series under 原作'
);

-- The anthology flag (ADR-011 §2).
SELECT is(
    (SELECT アンソロジー FROM 著作 WHERE title = '関連テスト漫画'),
    false,
    'A new work is not an anthology'
);
UPDATE 著作 SET アンソロジー = true WHERE title = '関連テストアンソロジー';
SELECT is(
    (SELECT アンソロジー FROM 著作 WHERE title = '関連テストアンソロジー'),
    true,
    'An anthology is marked'
);

-- modified_at is maintained on both tables.
UPDATE 著作間の関連 SET modified_at = '2000-01-01', notes = 'x' WHERE 関連指示子 = 'アンソロジー';
SELECT cmp_ok(
    (SELECT modified_at FROM 著作間の関連 WHERE 関連指示子 = 'アンソロジー'),
    '>',
    '2000-01-01'::timestamptz,
    '著作間の関連.modified_at is refreshed on update'
);
UPDATE 著作間の関連_関連指示子 SET modified_at = '2000-01-01', source = source WHERE name = '外伝';
SELECT cmp_ok(
    (SELECT modified_at FROM 著作間の関連_関連指示子 WHERE name = '外伝'),
    '>',
    '2000-01-01'::timestamptz,
    '著作間の関連_関連指示子.modified_at is refreshed on update'
);

SELECT * FROM finish();
ROLLBACK;
