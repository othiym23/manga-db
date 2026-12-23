BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(12);

-- A 同人誌's credits, in order (migration 20261224000100; change
-- doujinshi-loads, design D2 and D9; spec catalog/doujinshi, A 同人誌 credits
-- the people who made it).

-- One 同人誌 with one circle link, as 216 builds one, and three 個人 A, B and
-- E, as 010 inserts them. None is a member of any サークル.
INSERT INTO サークル (id, 優先名称, 優先名称の読み, 典拠形アクセス・ポイント, 優先名称_ローマ字読み形)
VALUES (94301, 'ぱんだ亭', 'パンダテイ', 'ぱんだ亭', 'Panda-tei');
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
VALUES (94301, '夏の本', 'ぱんだ亭. 夏の本', '指定なし');
INSERT INTO 同人誌_サークル (同人誌_id, サークル_id, display_order)
VALUES (94301, 94301, 1);
INSERT INTO 個人 (id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント)
VALUES
    (94301, '山田, 太郎', 'ヤマダ, タロウ', 'Yamada, Tarō', '山田, 太郎'),
    (94302, '鈴木, 花子', 'スズキ, ハナコ', 'Suzuki, Hanako', '鈴木, 花子'),
    (94303, '佐藤, 一郎', 'サトウ, イチロウ', 'Satō, Ichirō', '佐藤, 一郎');

SELECT col_type_is('同人誌_関連', 'display_order', 'integer', 'display_order is integer');
SELECT col_not_null('同人誌_関連', 'display_order', 'display_order is not null');
SELECT ok(
    (SELECT condeferrable FROM pg_constraint
      WHERE conname = '同人誌_関連_同人誌_id_display_order_key'
        AND conrelid = '同人誌_関連'::regclass),
    'display_order key is deferrable'
);

-- Scenario: Two credits in order
INSERT INTO 同人誌_関連 (同人誌_id, 個人_id, display_order)
VALUES (94301, 94301, 1), (94301, 94302, 2);
SELECT results_eq(
    $$ SELECT 個人_id FROM 同人誌_関連 WHERE 同人誌_id = 94301 ORDER BY display_order $$,
    $$ VALUES (94301), (94302) $$,
    'two credits in order'
);

-- Scenario: The same person twice is refused
SELECT throws_ok(
    $$ INSERT INTO 同人誌_関連 (同人誌_id, 個人_id, display_order) VALUES (94301, 94301, 3) $$,
    '23505',
    NULL,
    'the same person twice is refused'
);

-- Scenario: A shared position is refused
SELECT throws_ok(
    $$ INSERT INTO 同人誌_関連 (同人誌_id, 個人_id, display_order) VALUES (94301, 94303, 1) $$,
    '23505',
    NULL,
    'a shared position is refused'
);

SELECT throws_ok(
    $$ INSERT INTO 同人誌_関連 (同人誌_id, 個人_id, display_order) VALUES (94301, 94303, 0) $$,
    '23514',
    NULL,
    'position 0 is refused'
);

-- Scenario: A credited person outside the circle
SELECT lives_ok(
    $$ INSERT INTO 同人誌_関連 (同人誌_id, 個人_id, display_order) VALUES (94301, 94303, 3) $$,
    'a credited person outside the circle'
);

-- Scenario: A credited person cannot be deleted
SELECT throws_ok(
    $$ DELETE FROM 個人 WHERE id = 94301 $$,
    '23503',
    NULL,
    'a credited person cannot be deleted'
);

-- The key is DEFERRABLE, so a transaction can rewrite the order: checked once
-- the swap is done.
SET CONSTRAINTS "同人誌_関連_同人誌_id_display_order_key" DEFERRED;
SELECT lives_ok(
    $$ UPDATE 同人誌_関連 SET display_order = 2 WHERE 同人誌_id = 94301 AND 個人_id = 94301 $$,
    'swapping two positions commits: A to 2'
);
SELECT lives_ok(
    $$ UPDATE 同人誌_関連 SET display_order = 1 WHERE 同人誌_id = 94301 AND 個人_id = 94302 $$,
    'swapping two positions commits: B to 1'
);
SELECT lives_ok(
    $$ SET CONSTRAINTS "同人誌_関連_同人誌_id_display_order_key" IMMEDIATE $$,
    'swapping two positions commits'
);

SELECT * FROM finish();
ROLLBACK;
