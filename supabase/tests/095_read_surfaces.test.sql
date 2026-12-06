BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(24);

-- Read surfaces (migration 20261206000900): every read view and isbn_lookup
-- carry 版表示, so two wanted 体現形 of one 巻 (通常版 and 特装版) are told
-- apart in a shop; isbn_lookup returns the 巻, 表現形 and 著作 ids; and
-- section_purchase_list carries the section's 小売店 and place in the walking
-- order (spec catalog/collection-model, catalog/store-layout).

-- Fixtures: one 巻 issued as 通常版 and 特装版, both in one シリーズ that a
-- section lists, with a wanted copy of each.
INSERT INTO 出版社 (id, native_name, english_name) VALUES (9500, '一迅社', 'Ichijinsha');
INSERT INTO シリーズ (id, 出版社_id, name) VALUES (9510, 9500, '百合姫コミックス');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (9520, '版表示テスト', '版表示テスト');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (9530, 9520, 'ja', true, '版表示テスト. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (9530, 'tankoubon');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (9540, 9530, 'tankoubon', '3');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示) VALUES
(9550, 9540, '冊子', '9784088820798', 9500, '通常版'),
(9551, 9540, '冊子', '9784088820729', 9500, '特装版');
INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (9550, 9510), (9551, 9510);
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (9560, 9550, 'want'), (9561, 9551, 'want');
INSERT INTO 小売店 (id, title, store_location) VALUES (9570, 'まんだらけ', '中野');
INSERT INTO 小売店_section (id, 小売店_id, floor_label, name, display_order) VALUES
(9580, 9570, '8F', '百合', 2);
INSERT INTO section_シリーズ (section_id, シリーズ_id) VALUES (9580, 9510);

-- 版表示 on every read view
SELECT has_column('体現形_summary', '版表示', '体現形_summary returns 版表示');
SELECT has_column('紙単行本', '版表示', '紙単行本 returns 版表示');
SELECT has_column('電子単行本', '版表示', '電子単行本 returns 版表示');
SELECT has_column('シリーズ_review_queue', '版表示', 'シリーズ_review_queue returns 版表示');
SELECT has_column('purchase_list', '版表示', 'purchase_list returns 版表示');
SELECT has_column('purchase_list_terms', '版表示', 'purchase_list_terms returns 版表示');
SELECT has_column('section_purchase_list', '版表示', 'section_purchase_list returns 版表示');

-- section_purchase_list: where the section is
SELECT has_column('section_purchase_list', '小売店_id', 'section_purchase_list returns the section''s 小売店_id');
SELECT has_column('section_purchase_list', 'floor_label', 'section_purchase_list returns the floor label');
SELECT has_column('section_purchase_list', 'section_name', 'section_purchase_list returns the section name');
SELECT has_column('section_purchase_list', 'display_order', 'section_purchase_list returns the walking order');

SELECT results_eq(
    $$
        SELECT 個別資料_id, 版表示, 体現形_id
        FROM section_purchase_list WHERE section_id = 9580
        ORDER BY 個別資料_id
    $$,
    $$ VALUES (9560, '通常版'::text, 9550), (9561, '特装版'::text, 9551) $$,
    'A 通常版 and a 特装版 wanted copy of one 巻 are two rows told apart by 版表示'
);

SELECT results_eq(
    $$
        SELECT DISTINCT 小売店_id, floor_label, section_name, display_order
        FROM section_purchase_list WHERE section_id = 9580
    $$,
    $$ VALUES (9570, '8F'::text, '百合'::text, 2) $$,
    'section_purchase_list carries the section''s 小売店, floor, name and display order'
);

SELECT results_eq(
    $$ SELECT 個別資料_id, 版表示 FROM purchase_list WHERE 体現形_id IN (9550, 9551) ORDER BY 個別資料_id $$,
    $$ VALUES (9560, '通常版'::text), (9561, '特装版'::text) $$,
    'purchase_list tells the 通常版 and 特装版 wanted copies apart'
);

-- isbn_lookup
SELECT results_eq(
    $$ SELECT 体現形_id, 版表示, 巻_id, 表現形_id, 著作_id FROM isbn_lookup('978-4-08-882072-9') $$,
    $$ VALUES (9551, '特装版'::text, 9540, 9530, 9520) $$,
    'Lookup by scanned ISBN returns the 体現形 with its 版表示 and its 巻, 表現形 and 著作 ids'
);

SELECT is(
    (SELECT 版表示 FROM isbn_lookup('9784088820798')),
    '通常版',
    'isbn_lookup returns the 通常版 for the 通常版''s ISBN'
);

SELECT is(
    (SELECT count(*) FROM isbn_lookup(NULL)),
    0::bigint,
    'isbn_lookup(NULL) returns no rows (STRICT normalization yields NULL, which matches nothing)'
);

-- The recreated views keep running with the caller's rights.
SELECT is(
    (
        SELECT array_agg(c.relname::text ORDER BY c.relname)
        FROM pg_class AS c
        WHERE
            c.relnamespace = 'public'::regnamespace
            AND c.relname IN (
                '体現形_summary', '紙単行本', '電子単行本', 'シリーズ_review_queue',
                'purchase_list', 'purchase_list_terms', 'section_purchase_list'
            )
            AND 'security_invoker=true' = ANY(c.reloptions)
    ),
    (
        SELECT array_agg(v ORDER BY v)
        FROM unnest(ARRAY[
            '体現形_summary', '紙単行本', '電子単行本', 'シリーズ_review_queue',
            'purchase_list', 'purchase_list_terms', 'section_purchase_list'
        ]) AS t (v)
    ),
    'Every recreated read view is security_invoker'
);

-- The recreated objects keep their comments.
SELECT ok(obj_description('紙単行本'::regclass, 'pg_class') IS NOT NULL, '紙単行本 keeps its comment');
SELECT ok(obj_description('シリーズ_review_queue'::regclass, 'pg_class') IS NOT NULL, 'シリーズ_review_queue keeps its comment');
SELECT ok(obj_description('purchase_list'::regclass, 'pg_class') IS NOT NULL, 'purchase_list keeps its comment');
SELECT ok(obj_description('purchase_list_terms'::regclass, 'pg_class') IS NOT NULL, 'purchase_list_terms keeps its comment');
SELECT ok(
    obj_description('section_purchase_list'::regclass, 'pg_class') IS NOT NULL,
    'section_purchase_list keeps its comment'
);
SELECT ok(
    obj_description('isbn_lookup(text)'::regprocedure, 'pg_proc') LIKE '%著作%',
    'isbn_lookup''s comment names the ids it returns'
);

SELECT * FROM finish(true);
ROLLBACK;
