BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(29);

-- Natural keys behind the surrogate keys (ADR-006 §2). The catalog check in
-- 000_harness proves each table has one; these prove each behaves as a key.

INSERT INTO 出版社 (id, native_name, english_name) VALUES (9100, '鍵テスト社', 'Key Test');
INSERT INTO シリーズ (id, 出版社_id, name) VALUES (9200, 9100, '鍵テストコミックス');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (9400, '鍵', '鍵 / 鍵作家');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (9500, 9400, 'ja', true, '鍵 / 鍵作家. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (9500, 'tankoubon');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (9600, 9500, 'tankoubon', '1');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示) VALUES
(9700, 9600, '冊子', 9100, '通常版'),
(9701, 9600, 'オンライン資料', 9100, '通常版');
INSERT INTO doujinshi (id, title) VALUES (9800, '鍵本');

-- 典拠形アクセス・ポイント

SELECT throws_ok(
    $$ INSERT INTO 著作 (title) VALUES ('無名') $$,
    '23502',
    NULL,
    'A 著作 needs an authorized access point'
);
SELECT throws_ok(
    $$ INSERT INTO 著作 (title, 典拠形アクセス・ポイント) VALUES ('空', '  ') $$,
    '23514',
    NULL,
    'A blank 著作 access point is rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 著作 (title, 典拠形アクセス・ポイント) VALUES ('鍵', '鍵 / 鍵作家') $$,
    '23505',
    NULL,
    'Two 著作 cannot share an access point'
);
SELECT lives_ok(
    $$ INSERT INTO 著作 (title, 典拠形アクセス・ポイント) VALUES ('鍵', '鍵 / 鍵作家 (2)') $$,
    'A qualifier tells two 著作 of the same title apart'
);
SELECT throws_ok(
    $$
        INSERT INTO 表現形 (著作_id, language, 典拠形アクセス・ポイント)
        VALUES (9400, 'en', '鍵 / 鍵作家. ja')
    $$,
    '23505',
    NULL,
    'Two 表現形 cannot share an access point'
);
SELECT throws_ok(
    $$ INSERT INTO 表現形 (著作_id, language, 典拠形アクセス・ポイント) VALUES (9400, 'en', '') $$,
    '23514',
    NULL,
    'A blank 表現形 access point is rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 表現形 (著作_id, language) VALUES (9400, 'en') $$,
    '23502',
    NULL,
    'A 表現形 needs an authorized access point'
);
INSERT INTO 個人 (優先名称, 優先名称の読み, namae_romaji, 典拠形アクセス・ポイント)
VALUES ('鍵作家', 'カギサッカ', 'Kagi Sakka', '鍵作家');
SELECT throws_ok(
    $$
        INSERT INTO 個人 (優先名称, 優先名称の読み, namae_romaji, 典拠形アクセス・ポイント)
        VALUES ('鍵作家', 'カギサッカ', 'Kagi Sakka', '鍵作家')
    $$,
    '23505',
    NULL,
    'Two 個人 cannot share an access point'
);
SELECT throws_ok(
    $$
        INSERT INTO 個人 (優先名称, 優先名称の読み, namae_romaji, 典拠形アクセス・ポイント)
        VALUES ('鍵作家', 'カギサッカ', 'Kagi Sakka', ' ')
    $$,
    '23514',
    NULL,
    'A blank 個人 access point is rejected'
);

-- Keys from existing columns

SELECT throws_ok(
    $$ INSERT INTO 出版社 (native_name, english_name) VALUES ('鍵テスト社', 'Other') $$,
    '23505',
    NULL,
    'Two 出版社 cannot share a name'
);
SELECT throws_ok(
    $$ INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示) VALUES (9600, '冊子', 9100, '通常版') $$,
    '23505',
    NULL,
    'A second ISBN-less 通常版 of one 巻, carrier and 出版社 is rejected'
);
SELECT lives_ok(
    $$ INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示) VALUES (9600, '冊子', 9100, '特装版') $$,
    'An ISBN-less 特装版 beside the ISBN-less 通常版 of one 巻, carrier and 出版社 is accepted'
);
SELECT lives_ok(
    $$
        INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 出版社_id, 版表示)
        VALUES (9600, '冊子', '9784088820798', 9100, '通常版')
    $$,
    'A 体現形 of the same 巻 with its own ISBN is accepted'
);
SELECT throws_ok(
    $$ INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示) VALUES (9600, '冊子', 9100, ' ') $$,
    '23514',
    NULL,
    'A blank 版表示 is rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id) VALUES (9600, '冊子', 9100) $$,
    '23502',
    NULL,
    'A 体現形 needs a 版表示'
);
INSERT INTO 結合商標 (シリーズ_id, image_path, image_mime) VALUES (9200, 'marks/key.png', 'image/png');
SELECT throws_ok(
    $$ INSERT INTO 結合商標 (シリーズ_id, image_path, image_mime) VALUES (9200, 'marks/key2.png', 'image/png') $$,
    '23505',
    NULL,
    'Two marks of one owner cannot share a display order'
);
SELECT lives_ok(
    $$ INSERT INTO 結合商標 (出版社_id, image_path, image_mime) VALUES (9100, 'marks/key3.png', 'image/png') $$,
    'A 出版社 mark with the same display order as a シリーズ mark is accepted'
);
SELECT throws_ok(
    $$ INSERT INTO 結合商標 (シリーズ_id, image_path, image_mime, display_order) VALUES (9200, 'marks/key.png', 'image/png', 5) $$,
    '23505',
    NULL,
    'Two marks cannot share a Storage path'
);
INSERT INTO 結合商標 (シリーズ_id, image_path, image_mime, display_order)
VALUES (9200, 'marks/key4.png', 'image/png', 1);
SELECT lives_ok(
    $$
        UPDATE 結合商標 SET display_order = 1 - display_order
        WHERE シリーズ_id = 9200 AND display_order IN (0, 1)
    $$,
    'Two marks of one owner can swap display order in one statement'
);
INSERT INTO 書影 (体現形_id, image_path, image_mime) VALUES (9700, 'covers/key.png', 'image/png');
SELECT throws_ok(
    $$ INSERT INTO 書影 (体現形_id, image_path, image_mime) VALUES (9701, 'covers/key.png', 'image/png') $$,
    '23505',
    NULL,
    'Two 書影 cannot share a Storage path'
);

-- 個別資料 copy numbers

INSERT INTO 個別資料 (体現形_id, status) VALUES (9700, 'shelved');
INSERT INTO 個別資料 (体現形_id, status) VALUES (9700, 'want'), (9700, 'want');
INSERT INTO 個別資料 (体現形_id, status) VALUES (9701, 'purchased');
INSERT INTO 個別資料 (doujinshi_id, status) VALUES (9800, 'shelved');
SELECT is(
    (SELECT array_agg(copy_number ORDER BY id) FROM 個別資料 WHERE 体現形_id = 9700),
    ARRAY[1, 2, 3],
    'Copies are numbered in turn within their 体現形, also within one multi-row insert'
);
SELECT is(
    (SELECT copy_number FROM 個別資料 WHERE 体現形_id = 9701),
    1,
    'Each 体現形 numbers its copies from 1'
);
SELECT is(
    (SELECT copy_number FROM 個別資料 WHERE doujinshi_id = 9800),
    1,
    'A doujinshi numbers its copies from 1'
);
SELECT lives_ok(
    $$ INSERT INTO 個別資料 (体現形_id, status, copy_number) VALUES (9701, 'want', 7) $$,
    'A given copy number is kept'
);
SELECT is(
    (SELECT copy_number FROM 個別資料 WHERE 体現形_id = 9701 ORDER BY id DESC LIMIT 1),
    7,
    'The given copy number is stored'
);
SELECT throws_ok(
    $$ INSERT INTO 個別資料 (体現形_id, status, copy_number) VALUES (9700, 'want', 2) $$,
    '23505',
    NULL,
    'Two copies of one 体現形 cannot share a copy number'
);
SELECT throws_ok(
    $$ INSERT INTO 個別資料 (doujinshi_id, status, copy_number) VALUES (9800, 'want', 0) $$,
    '23514',
    NULL,
    'A copy number is positive'
);

-- Trigger functions run with a fixed search_path.
SELECT is(
    (SELECT proconfig FROM pg_proc WHERE oid = 'assign_個別資料_copy_number'::regproc),
    ARRAY['search_path=public, pg_temp'],
    'assign_個別資料_copy_number has a fixed search_path'
);
SELECT is(
    (SELECT proconfig FROM pg_proc WHERE oid = 'update_modified_at'::regproc),
    ARRAY['search_path=public, pg_temp'],
    'update_modified_at has a fixed search_path'
);

SELECT * FROM finish(true);
ROLLBACK;
