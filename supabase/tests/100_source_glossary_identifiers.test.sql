BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(38);

-- Renamed identifiers (migration 20261206001000, change
-- source-glossary-identifiers): 付録 -> 付属・付加 with NCR2018 column names,
-- 個人.名前/名前カナ -> 優先名称/優先名称の読み, and the unsourced 連載状況 ->
-- serialization_status with Japanese labels in serialization_status_label.

-- The old names are gone
SELECT hasnt_table('付録', 'Table 付録 is renamed');
SELECT hasnt_column('個人', '名前', '個人.名前 is renamed');
SELECT hasnt_column('個人', '名前カナ', '個人.名前カナ is renamed');
SELECT hasnt_type('連載状況', 'Type 連載状況 is renamed');
SELECT hasnt_column('著作', '連載状況', '著作.連載状況 is renamed');

-- The new names exist
SELECT has_table('付属・付加', 'Table 付属・付加 exists');
SELECT has_column('付属・付加', '記述対象_体現形_id', '付属・付加 has 記述対象_体現形_id');
SELECT has_column('付属・付加', '関連先_体現形_id', '付属・付加 has 関連先_体現形_id');
SELECT col_is_fk('付属・付加', '記述対象_体現形_id', '記述対象_体現形_id is a foreign key');
SELECT col_is_fk('付属・付加', '関連先_体現形_id', '関連先_体現形_id is a foreign key');
SELECT has_index('付属・付加', '付属・付加_記述対象_体現形_id_idx', 'The 記述対象 index is renamed');
SELECT has_trigger('付属・付加', 'set_付属・付加_modified_at', 'The modified_at trigger is renamed');
SELECT bag_eq(
    $$
        SELECT conname::text FROM pg_constraint
        WHERE conrelid = '付属・付加'::regclass
    $$,
    $$
        VALUES ('付属・付加_pkey'), ('付属・付加_not_self_check'),
        ('付属・付加_記述対象_体現形_id_fkey'), ('付属・付加_関連先_体現形_id_fkey')
    $$,
    'Constraint names match the new table and column names'
);
SELECT has_column('個人', '優先名称', '個人 has 優先名称');
SELECT has_column('個人', '優先名称の読み', '個人 has 優先名称の読み');
SELECT has_column('unknown_関連', '優先名称', 'unknown_関連 exposes 優先名称');
SELECT hasnt_column('unknown_関連', '名前', 'unknown_関連 no longer exposes 名前');
SELECT has_type('serialization_status', 'Type serialization_status exists');
SELECT enum_has_labels(
    'serialization_status',
    ARRAY['ongoing', 'completed', 'cancelled', 'hiatus'],
    'serialization_status has the four English values in order'
);

-- Fixtures
INSERT INTO 出版社 (id, native_name, english_name) VALUES (1000, '一迅社', 'Ichijinsha');
INSERT INTO 著作 (id, title, serialization_status, 典拠形アクセス・ポイント) VALUES
(1001, '連載中の作品', 'ongoing', '連載中の作品'),
(1002, '完結した作品', 'completed', '完結した作品'),
(1003, '打ち切りの作品', 'cancelled', '打ち切りの作品');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(1001, 1001, 'ja', true, '連載中の作品. ja'),
(1002, 1002, 'ja', true, '完結した作品. ja'),
(1003, 1003, 'ja', true, '打ち切りの作品. ja');
INSERT INTO discovery_source (id, 表現形_id, kind, locator, enabled, needs_jp_egress) VALUES
(1011, 1001, 'ndl_search', 'title=連載中の作品', true, false),
(1012, 1002, 'ndl_search', 'title=完結した作品', true, false),
(1013, 1003, 'ndl_search', 'title=打ち切りの作品', true, false);
INSERT INTO edition_run (表現形_id, edition_type) VALUES (1001, 'tankoubon');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(1021, 1001, 'tankoubon', '1'),
(1022, 1001, 'tankoubon', '1特典');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示) VALUES
(1031, 1021, '冊子', 1000, '通常版'),
(1032, 1022, '冊子', 1000, 'アニメイト特典');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (1041, 1031, 'shelved');

-- Scenario: Invalid status rejected
SELECT throws_ok(
    $$ INSERT INTO 著作 (title, serialization_status, 典拠形アクセス・ポイント) VALUES ('x', '完結', 'x') $$,
    '22P02',
    NULL,
    'Invalid status rejected: the old Japanese value is not a serialization_status'
);

-- Scenario: New work defaults to ongoing
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (1004, '新作', '新作');
SELECT is(
    (SELECT serialization_status::text FROM 著作 WHERE id = 1004),
    'ongoing',
    'New work defaults to ongoing'
);

-- Scenario: Shop bonus wanted separately
SELECT lives_ok(
    $$ INSERT INTO 付属・付加 (記述対象_体現形_id, 関連先_体現形_id) VALUES (1031, 1032) $$,
    'Shop bonus wanted separately: the 小冊子 is recorded as 付属・付加 of the release'
);
SELECT lives_ok(
    $$ INSERT INTO 個別資料 (体現形_id, status) VALUES (1032, 'want') $$,
    'Shop bonus wanted separately: the 小冊子 carries its own want 個別資料'
);
SELECT results_eq(
    $$ SELECT 体現形_id, status::text FROM 個別資料 WHERE 体現形_id IN (1031, 1032) ORDER BY 体現形_id $$,
    $$ VALUES (1031, 'shelved'), (1032, 'want') $$,
    'Shop bonus wanted separately: the main 体現形''s ownership is unaffected'
);

-- Scenario: A 体現形 does not accompany itself
SELECT throws_ok(
    $$ INSERT INTO 付属・付加 (記述対象_体現形_id, 関連先_体現形_id) VALUES (1031, 1031) $$,
    '23514',
    'new row for relation "付属・付加" violates check constraint "付属・付加_not_self_check"',
    'A 体現形 does not accompany itself'
);

-- Scenario: Completed work skipped
SELECT ok(
    NOT EXISTS (SELECT 1 FROM due_discovery_source WHERE id = 1012),
    'Completed work skipped: a completed 著作''s sources are not due'
);

-- Scenario: Cancelled work skipped
SELECT ok(
    NOT EXISTS (SELECT 1 FROM due_discovery_source WHERE id = 1013),
    'Cancelled work skipped: a cancelled 著作''s sources are not due'
);
SELECT ok(
    EXISTS (SELECT 1 FROM due_discovery_source WHERE id = 1011),
    'An ongoing 著作''s enabled source is still due'
);

-- Scenario: Reading must be katakana
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, namae_romaji, 典拠形アクセス・ポイント)
       VALUES ('藤田', 'ふじた', 'Fujita', '藤田') $$,
    '23514',
    NULL,
    'Reading must be katakana: hiragana is rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, namae_romaji, 典拠形アクセス・ポイント)
       VALUES ('藤田', 'Fujita', 'Fujita', '藤田') $$,
    '23514',
    NULL,
    'Reading must be katakana: rōmaji is rejected'
);

-- Scenario: Name and reading are required
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称の読み, namae_romaji, 典拠形アクセス・ポイント)
       VALUES ('フジタ', 'Fujita', '藤田') $$,
    '23502',
    NULL,
    'Name and reading are required: 優先名称'
);
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称, namae_romaji, 典拠形アクセス・ポイント)
       VALUES ('藤田', 'Fujita', '藤田') $$,
    '23502',
    NULL,
    'Name and reading are required: 優先名称の読み'
);
SELECT lives_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, namae_romaji, 典拠形アクセス・ポイント)
       VALUES ('藤田', 'フジタ', 'Fujita', '藤田') $$,
    'A 個人 with a 優先名称 and a katakana reading is accepted'
);

-- Labels
SELECT has_table('serialization_status_label', 'serialization_status_label exists');
SELECT results_eq(
    $$
        SELECT l.serialization_status::text, l.label_ja, l.label_en
        FROM serialization_status_label AS l ORDER BY l.serialization_status
    $$,
    $$
        VALUES ('ongoing', '連載中', 'ongoing'), ('completed', '完結', 'completed'),
        ('cancelled', '打ち切り', 'cancelled'), ('hiatus', '休載', 'on hiatus')
    $$,
    'serialization_status_label holds the four labels'
);
SELECT set_eq(
    $$ SELECT unnest(enum_range(NULL::serialization_status)) $$,
    $$ SELECT serialization_status FROM serialization_status_label $$,
    'Every serialization_status value has a label row'
);
SELECT throws_ok(
    $$ INSERT INTO serialization_status_label (serialization_status, label_ja, label_en)
       VALUES ('hiatus', '休載中', 'paused') $$,
    '23505',
    NULL,
    'A value has at most one label row'
);
UPDATE serialization_status_label SET modified_at = '2000-01-01', label_en = 'on break'
WHERE serialization_status = 'hiatus';
SELECT cmp_ok(
    (SELECT modified_at FROM serialization_status_label WHERE serialization_status = 'hiatus'),
    '>',
    '2000-01-01'::timestamptz,
    'serialization_status_label.modified_at is refreshed on update'
);

SELECT * FROM finish(true);
ROLLBACK;
