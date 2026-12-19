BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(75);

-- Deferred domains (design: Existing tables): the old schema's remaining
-- tables, carried over with their names and their foreign keys re-pointed to
-- the new model; the superseded ones are gone.

--
-- Carried over
--

SELECT has_table('series_titles', 'series_titles is carried over');
SELECT has_table('series_scanlations', 'series_scanlations is carried over');
SELECT has_table('volume_titles', 'volume_titles is carried over');
SELECT has_table('physical_release_details', 'physical_release_details is carried over');
SELECT has_table('digital_release_details', 'digital_release_details is carried over');
SELECT has_table('physical_item_details', 'physical_item_details is carried over');
SELECT has_table('digital_item_details', 'digital_item_details is carried over');
SELECT has_table('stories', 'stories is carried over');
SELECT has_table('story_titles', 'story_titles is carried over');
SELECT has_table('story_creator', 'story_creator is carried over');
SELECT has_table('magazine_details', 'magazine_details is carried over');
SELECT has_table('同人誌_書影', '同人誌_書影 is carried over');
SELECT has_table('同人誌_関連', '同人誌_関連 is carried over');
SELECT has_table('devices', 'devices is carried over');
SELECT has_table('shipping_methods', 'shipping_methods is carried over');
SELECT has_table('trim_sizes', 'trim_sizes is carried over');
SELECT has_table('購入', '購入 is carried over (renamed from purchases)');
SELECT has_table('purchase_item', 'purchase_item is carried over');
SELECT has_table('publisher_relationships', 'publisher_relationships is carried over');

--
-- Not carried over: superseded by the new model, or renamed
--

SELECT hasnt_table('volume_creator', 'volume_creator is gone (credits are 関連; 巻 credits are derived)');
SELECT hasnt_table('volume_story', 'volume_story is gone (contents are 内容細目)');
SELECT hasnt_table('series_publisher', 'series_publisher is gone (体現形.出版社_id; discovery_source)');
SELECT hasnt_table('roles', 'roles is gone (関連指示子)');
SELECT hasnt_table('purchases', 'purchases is renamed 購入');
SELECT hasnt_table('series', 'series is renamed 著作');
SELECT hasnt_table('volumes', 'volumes is renamed 巻');
SELECT hasnt_table('releases', 'releases is renamed 体現形');
SELECT hasnt_table('release_covers', 'release_covers is renamed 書影');
SELECT hasnt_table('items', 'items is renamed 個別資料');
SELECT hasnt_table('creators', 'creators is renamed 個人');
SELECT hasnt_table('publishers', 'publishers is renamed 出版社');
SELECT hasnt_table('imprints', 'imprints is replaced by シリーズ');
SELECT hasnt_table('stores', 'stores is renamed 小売店');

--
-- Re-pointed foreign keys
--

SELECT fk_ok('series_titles', ARRAY['著作_id'], '著作', ARRAY['id'], 'series_titles → 著作');
SELECT fk_ok(
    'series_scanlations', ARRAY['著作_id', 'title_language', 'title'],
    'series_titles', ARRAY['著作_id', 'title_language', 'title'],
    'series_scanlations → series_titles (the 著作''s title in that language)'
);
SELECT fk_ok('volume_titles', ARRAY['巻_id'], '巻', ARRAY['id'], 'volume_titles → 巻');
SELECT fk_ok('physical_release_details', ARRAY['体現形_id'], '体現形', ARRAY['id'], 'physical_release_details → 体現形');
SELECT fk_ok(
    'physical_release_details', ARRAY['trim_size'], 'trim_sizes', ARRAY['trim_size'],
    'physical_release_details → trim_sizes'
);
SELECT fk_ok('digital_release_details', ARRAY['体現形_id'], '体現形', ARRAY['id'], 'digital_release_details → 体現形');
SELECT fk_ok('physical_item_details', ARRAY['個別資料_id'], '個別資料', ARRAY['id'], 'physical_item_details → 個別資料');
SELECT fk_ok('digital_item_details', ARRAY['個別資料_id'], '個別資料', ARRAY['id'], 'digital_item_details → 個別資料');
SELECT fk_ok(
    'digital_item_details', ARRAY['device_name'], 'devices', ARRAY['device_name'],
    'digital_item_details → devices'
);
SELECT fk_ok('stories', ARRAY['著作_id'], '著作', ARRAY['id'], 'stories → 著作');
SELECT fk_ok('story_titles', ARRAY['story_id'], 'stories', ARRAY['id'], 'story_titles → stories');
SELECT fk_ok('story_creator', ARRAY['story_id'], 'stories', ARRAY['id'], 'story_creator → stories');
SELECT fk_ok('story_creator', ARRAY['個人_id'], '個人', ARRAY['id'], 'story_creator → 個人');
SELECT fk_ok(
    'story_creator', ARRAY['関連指示子', 'level'], '関連指示子', ARRAY['name', 'level'],
    'story_creator → 関連指示子 (replaces roles)'
);
SELECT fk_ok('magazine_details', ARRAY['著作_id'], '著作', ARRAY['id'], 'magazine_details → 著作');
SELECT fk_ok('同人誌_書影', ARRAY['同人誌_id'], '同人誌', ARRAY['id'], '同人誌_書影 → 同人誌');
SELECT fk_ok('同人誌_関連', ARRAY['同人誌_id'], '同人誌', ARRAY['id'], '同人誌_関連 → 同人誌');
SELECT fk_ok('同人誌_関連', ARRAY['個人_id'], '個人', ARRAY['id'], '同人誌_関連 → 個人');
SELECT fk_ok('購入', ARRAY['小売店_id'], '小売店', ARRAY['id'], '購入 → 小売店');
SELECT fk_ok(
    '購入', ARRAY['shipping_method'], 'shipping_methods', ARRAY['method_name'],
    '購入 → shipping_methods'
);
SELECT fk_ok('purchase_item', ARRAY['purchase_line_id'], 'purchase_line', ARRAY['id'], 'purchase_item → purchase_line (receipt-details D3)');
SELECT fk_ok('purchase_item', ARRAY['個別資料_id'], '個別資料', ARRAY['id'], 'purchase_item → 個別資料');
SELECT fk_ok('publisher_relationships', ARRAY['出版社_id'], '出版社', ARRAY['id'], 'publisher_relationships → 出版社');
SELECT fk_ok(
    'publisher_relationships', ARRAY['関連先_出版社_id'], '出版社', ARRAY['id'],
    'publisher_relationships → 出版社 (the related house)'
);

-- Every foreign key of a carried-over table is indexed by its leading columns
-- (CLAUDE.md: index FK columns).
SELECT is_empty(
    $$
        SELECT c.conrelid::regclass::text, c.conname::text
        FROM pg_constraint AS c
        WHERE
            c.contype = 'f'
            AND c.conrelid = ANY(ARRAY[
                'series_titles', 'series_scanlations', 'volume_titles', 'physical_release_details',
                'digital_release_details', 'physical_item_details', 'digital_item_details', 'stories',
                'story_titles', 'story_creator', 'magazine_details', '同人誌_書影',
                '同人誌_関連', '購入', 'purchase_item', 'publisher_relationships'
            ]::regclass [])
            AND NOT EXISTS (
                SELECT 1 FROM pg_index AS i
                WHERE
                    i.indrelid = c.conrelid
                    AND (i.indkey::int2 [])[0:cardinality(c.conkey) - 1] @> c.conkey
                    AND (i.indkey::int2 [])[0:cardinality(c.conkey) - 1] <@ c.conkey
            )
        ORDER BY 1, 2
    $$,
    'Every foreign key of a carried-over table is indexed'
);

--
-- Behaviour carried over, and the decisions made in carrying it
--

-- Lookup seeds survive.
SELECT results_eq(
    $$ SELECT count(*)::integer FROM devices WHERE device_name IN ('NAS', 'iPad', 'Kindle', 'online-only') $$,
    ARRAY[4],
    'devices are seeded'
);

-- 購入.effective_rate is computed, not stored (ADR-006 §6).
SELECT hasnt_column('購入', 'effective_rate', '購入 stores no effective_rate column');
INSERT INTO 小売店 (id, english_name) VALUES (900, 'CDJapan');
INSERT INTO 購入 (id, 小売店_id, purchased_at, currency, total, settled_amount, settled_currency) VALUES
(900, 900, '2026-12-01 11:05+09', 'jpy', 7557, 48.37, 'usd'),
(901, 900, '2026-12-01 14:30+09', 'jpy', 10000, 10000, 'jpy');
-- 購入 records the time of purchase: one shopping day visits several stores.
SELECT hasnt_column('購入', 'purchase_date', '購入 has no purchase_date (renamed purchased_at)');
SELECT col_type_is('購入', 'purchased_at', 'timestamp with time zone', '購入.purchased_at is a timestamptz');
SELECT lives_ok(
    $$ INSERT INTO 購入 (小売店_id, purchased_at, currency) VALUES (900, '2026-12-01 16:45+09', 'jpy') $$,
    'Several purchases at one 小売店 on one day, at different times'
);
SELECT throws_ok(
    $$ INSERT INTO 購入 (小売店_id, purchased_at, currency) VALUES (900, '2026-12-01 11:05+09', 'jpy') $$,
    '23505',
    NULL,
    'A second purchase at the same 小売店 and time, with no transaction id, is rejected'
);
INSERT INTO 購入 (小売店_id, currency) VALUES (900, 'jpy');
SELECT throws_ok(
    $$ INSERT INTO 購入 (小売店_id, currency) VALUES (900, 'jpy') $$,
    '23505',
    NULL,
    'At most one open cart (no time, no transaction id) per 小売店'
);
SELECT is(
    (SELECT p.effective_rate FROM 購入 AS p WHERE p.id = 900),
    0.0064::numeric(12, 4),
    'effective_rate(購入) is the settled amount per receipt unit, settled_amount / total (receipt-details D2)'
);
SELECT is(
    (SELECT p.effective_rate FROM 購入 AS p WHERE p.id = 901),
    NULL::numeric,
    'effective_rate(購入) is NULL when the receipt and settled currencies are one'
);

-- story_creator roles are 著作-level 関連指示子.
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (900, '作品', '作品');
INSERT INTO 個人 (id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES
(900, '作者', 'サクシャ', 'Sakusha', '作者');
INSERT INTO stories (id, 著作_id, story_type, chapter_number) VALUES (900, 900, 'chapter', 1);
SELECT lives_ok(
    $$ INSERT INTO story_creator (story_id, 個人_id, 関連指示子) VALUES (900, 900, '著者') $$,
    'story_creator accepts a 著作-level designator'
);
SELECT throws_ok(
    $$ INSERT INTO story_creator (story_id, 個人_id, 関連指示子) VALUES (900, 900, '訳者') $$,
    '23503',
    NULL,
    'story_creator rejects a 表現形-level designator'
);

-- stories has no natural key (owner-approved exemption): pieces of one 著作
-- of the same type are allowed.
INSERT INTO stories (著作_id, story_type) VALUES (900, 'afterword');
SELECT lives_ok(
    $$ INSERT INTO stories (著作_id, story_type) VALUES (900, 'afterword') $$,
    'A 著作 can have several afterwords'
);

-- A chapter needs its number; other story types have none.
SELECT throws_ok(
    $$ INSERT INTO stories (著作_id, story_type) VALUES (900, 'chapter') $$,
    '23514',
    NULL,
    'A chapter story needs a chapter number'
);

-- Scanlation title language must suit the scanlation language.
INSERT INTO series_titles (著作_id, title_language, title) VALUES (900, 'rj', 'Sakuhin');
SELECT lives_ok(
    $$ INSERT INTO series_scanlations (scanlation_url, 著作_id, title_language, title, scanlation_language)
       VALUES ('https://example.org/a', 900, 'rj', 'Sakuhin', 'en') $$,
    'A romaji title can name an English scanlation'
);
SELECT throws_ok(
    $$ INSERT INTO series_scanlations (scanlation_url, 著作_id, title_language, title, scanlation_language)
       VALUES ('https://example.org/b', 900, 'rj', 'Sakuhin', 'ko') $$,
    '23514',
    NULL,
    'A romaji title cannot name a Korean scanlation'
);

-- A 同人誌 has at most one main cover.
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
VALUES (900, '本', '試験. 本', '指定なし');
INSERT INTO 同人誌_書影 (同人誌_id, image_path, image_mime, is_main) VALUES
(900, '同人誌/900/a.jpg', 'image/jpeg', true);
SELECT throws_ok(
    $$ INSERT INTO 同人誌_書影 (同人誌_id, image_path, image_mime, is_main)
       VALUES (900, '同人誌/900/b.jpg', 'image/jpeg', true) $$,
    '23505',
    NULL,
    'A 同人誌 has at most one main cover'
);

-- A house is not related to itself.
INSERT INTO 出版社 (id, native_name, english_name) VALUES (900, '角川書店', 'Kadokawa Shoten');
SELECT throws_ok(
    $$ INSERT INTO publisher_relationships (出版社_id, 関連先_出版社_id) VALUES (900, 900) $$,
    '23514',
    NULL,
    'A 出版社 is not related to itself'
);

SELECT * FROM finish(true);
ROLLBACK;
