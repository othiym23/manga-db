BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(12);

-- discovery_candidates, isbn_holding and shop_add_state with columns appended,
-- and isbn_lookup re-created with three more (migration 20261223000200; change
-- triage-layout, design D3 and D8; specs client/triage-page and
-- client/shopping-pwa). One world; fixtures are in the 41000 block.

-- Runs a query as role r with the given JWT claims and returns its one value.
CREATE FUNCTION pg_temp.as_role_value(r text, claims text, query text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v text;
BEGIN
    PERFORM set_config('request.jwt.claims', claims, true);
    EXECUTE format('SET LOCAL ROLE %I', r);
    EXECUTE query INTO v;
    RESET ROLE;
    RETURN v;
END;
$$;

-- 出版社 P with two marks; シリーズ S of P with a mark and the default term 百合.
INSERT INTO 出版社 (id, native_name, english_name) VALUES (41000, '試験出版', 'Test Pub');
INSERT INTO シリーズ (id, 出版社_id, name) VALUES (41001, 41000, '試験レーベル');
INSERT INTO 結合商標 (id, 出版社_id, image_path, image_mime, display_order) VALUES
(41002, 41000, 'mark/p2.png', 'image/png', 2),
(41003, 41000, 'mark/p1.png', 'image/png', 1);
INSERT INTO 結合商標 (id, シリーズ_id, image_path, image_mime) VALUES
(41004, 41001, 'mark/s.webp', 'image/webp');
INSERT INTO vocabulary (id, name, maintainer, authority_level, role) VALUES
(41005, 'Genre and form 410', 'owner', 'personal', '著作の形式');
INSERT INTO 統制語 (id, vocabulary_id, role, label) VALUES (41006, 41005, '著作の形式', '百合');
INSERT INTO シリーズ_統制語 (シリーズ_id, 統制語_id) VALUES (41001, 41006);

-- 著作 W: 巻 1 and 2 pending in S (1 with a main 書影), 4 shelved in S with a
-- main 書影 and an ISBN. 著作 W2: 巻 1 pending with no シリーズ (its own 著作,
-- because a シリーズ default applies to the whole 著作, as 巻_実効_統制語 has it).
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(41010, '配置試験', '配置試験'),
(41012, '配置試験二', '配置試験二');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(41011, 41010, 'ja', true, '配置試験. ja'),
(41013, 41012, 'ja', true, '配置試験二. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (41011, '単行本'), (41013, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(41021, 41011, '単行本', '1'),
(41022, 41011, '単行本', '2'),
(41023, 41013, '単行本', '1'),
(41024, 41011, '単行本', '4');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示, isbn) VALUES
(41031, 41021, '冊子', 41000, '通常版', NULL),
(41032, 41022, '冊子', 41000, '通常版', NULL),
(41033, 41023, '冊子', 41000, '通常版', NULL),
(41034, 41024, '冊子', 41000, '通常版', '9784758013024');
INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (41031, 41001), (41032, 41001), (41034, 41001);
INSERT INTO 書影 (体現形_id, image_path, image_mime, is_main) VALUES
(41031, 'cover/41031-other.jpg', 'image/jpeg', false),
(41031, 'cover/41031.jpg', 'image/jpeg', true),
(41034, 'cover/41034.jpg', 'image/jpeg', true);
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(41041, 41031, 'pending'),
(41042, 41032, 'pending'),
(41043, 41033, 'pending'),
(41044, 41034, 'shelved');

-- Five adds: added 3 days ago, withdrawn, queued, kept as already tracked
-- (登録済み), kept as not found.
INSERT INTO shop_add (id, op_id, isbn, title) VALUES
(41051, '00000000-0000-0000-0000-000000041051', NULL, '追加済み'),
(41052, '00000000-0000-0000-0000-000000041052', NULL, '取り下げ'),
(41053, '00000000-0000-0000-0000-000000041053', NULL, '待ち'),
(41054, '00000000-0000-0000-0000-000000041054', NULL, '登録済み'),
(41055, '00000000-0000-0000-0000-000000041055', NULL, '該当なし');
INSERT INTO shop_add_added (shop_add_id, 個別資料_id, created_at, modified_at)
VALUES (41051, 41044, now() - interval '3 days', now() - interval '3 days');
INSERT INTO shop_add_withdrawn (shop_add_id, kept_reason, created_at, modified_at)
VALUES (41052, 'not_found', now() - interval '2 days', now() - interval '2 days');
INSERT INTO shop_add_kept (shop_add_id, reason, created_at, modified_at) VALUES
(41054, 'already_tracked', now() - interval '5 days', now() - interval '5 days'),
(41055, 'not_found', now() - interval '1 day', now() - interval '1 day');

-- Later changes that must not move settled_at: an update to the added row (its
-- trigger moves modified_at), a warning, and an update to the kept row.
UPDATE shop_add_added SET 個別資料_id = 個別資料_id WHERE shop_add_id = 41051;
INSERT INTO shop_add_warning (shop_add_id, kind, detail) VALUES (41051, 'publisher_differs', '別の出版社');
UPDATE shop_add_kept SET detail = 'later' WHERE shop_add_id = 41054;

-- discovery_candidates

SELECT is(
    (
        SELECT array_agg(column_name::text ORDER BY ordinal_position)
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'discovery_candidates'
    ),
    ARRAY[
        '個別資料_id', '体現形_id', '著作の優先タイトル', 'edition_type', '巻次', 'release_date', '出版社',
        'isbn', 'created_at', '著作_id', 'シリーズ_id', 'シリーズ', 'cover_path', 'mark_path', 'mark_mime',
        'term_ids', 'creators'
    ],
    'discovery_candidates: old columns keep their places'
);

SELECT is(
    (
        SELECT concat_ws('|', 著作_id, シリーズ_id, シリーズ, cover_path, mark_path, mark_mime)
        FROM discovery_candidates WHERE 個別資料_id = 41041
    ),
    '41010|41001|試験レーベル|cover/41031.jpg|mark/s.webp|image/webp',
    'discovery_candidates: 著作, シリーズ, cover and the シリーズ mark'
);

SELECT is(
    (
        SELECT concat_ws('|', coalesce(シリーズ, 'none'), coalesce(cover_path, 'none'), mark_path)
        FROM discovery_candidates WHERE 個別資料_id = 41043
    ),
    'none|none|mark/p1.png',
    'discovery_candidates: the 出版社''s first mark without a シリーズ'
);

SELECT is(
    (
        SELECT array_agg((41006 = ANY(term_ids))::text || ':' || cardinality(term_ids) ORDER BY 個別資料_id)
        FROM discovery_candidates WHERE 個別資料_id BETWEEN 41041 AND 41043
    ),
    ARRAY['true:1', 'true:1', 'false:0'],
    'discovery_candidates: term_ids carry the シリーズ default'
);

-- isbn_holding

SELECT is(
    (
        SELECT
            array_agg(column_name::text ORDER BY ordinal_position)
            || ARRAY[(
                SELECT concat_ws('|', cover_path, mark_path, mark_mime)
                FROM isbn_holding WHERE 体現形_id = 41034
            )]
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'isbn_holding'
    ),
    ARRAY[
        'isbn', '体現形_id', '著作の優先タイトル', '巻次', '版表示', '出版社', 'item_statuses', '書籍JANコード',
        'issue_year', '著作_id', 'cover_path', 'mark_path', 'mark_mime', 'creators',
        'cover/41034.jpg|mark/s.webp|image/webp'
    ],
    'isbn_holding: old columns keep their places; cover and mark'
);

-- isbn_lookup

SELECT is(
    pg_temp.as_role_value(
        'authenticated', '{"role":"authenticated","aal":"aal2"}',
        $$SELECT concat_ws('|', cover_path, mark_path, mark_mime) FROM isbn_lookup('9784758013024')$$
    ),
    'cover/41034.jpg|mark/s.webp|image/webp',
    'isbn_lookup: cover and mark, at aal2'
);

SELECT is(
    (SELECT proargnames::text[] FROM pg_proc WHERE proname = 'isbn_lookup'),
    ARRAY[
        'isbn', '体現形_id', 'normalized_isbn', '巻_id', '巻次', '版表示', 'edition_type', '表現形_id',
        'language', '著作_id', '著作の優先タイトル', 'シリーズ', 'シリーズ内番号', '出版社', '出版者',
        'キャリア種別', '成年コミック', '個別資料_id', 'item_statuses', 'cover_path', 'mark_path', 'mark_mime', 'creators'
    ],
    'isbn_lookup: OUT columns appended'
);

SELECT is(
    ARRAY[
        has_function_privilege('anon', 'isbn_lookup(text)', 'EXECUTE'),
        has_function_privilege('authenticated', 'isbn_lookup(text)', 'EXECUTE'),
        has_function_privilege('service_role', 'isbn_lookup(text)', 'EXECUTE'),
        has_function_privilege('discovery_worker', 'isbn_lookup(text)', 'EXECUTE')
    ],
    ARRAY[false, true, true, true],
    'isbn_lookup: grants'
);

-- shop_add_state

SELECT is(
    (SELECT settled_at FROM shop_add_state WHERE shop_add_id = 41051),
    (SELECT created_at FROM shop_add_added WHERE shop_add_id = 41051),
    'shop_add_state: settled_at from the added row, not later changes'
);

SELECT is(
    (
        SELECT array_agg(coalesce((s.settled_at = w.created_at)::text, 'null') ORDER BY s.shop_add_id)
        FROM shop_add_state AS s
        LEFT JOIN shop_add_withdrawn AS w ON s.shop_add_id = w.shop_add_id
        WHERE s.shop_add_id IN (41052, 41053)
    ),
    ARRAY['true', 'null'],
    'shop_add_state: settled_at for withdrawn; NULL while queued'
);

SELECT is(
    (
        SELECT array_agg(coalesce((s.settled_at = k.created_at)::text, 'null') ORDER BY s.shop_add_id)
        FROM shop_add_state AS s
        INNER JOIN shop_add_kept AS k ON s.shop_add_id = k.shop_add_id
        WHERE s.shop_add_id IN (41054, 41055)
    ),
    ARRAY['true', 'null'],
    'shop_add_state: settled_at for 登録済み, not for 該当なし'
);

SELECT is(
    (
        SELECT array_agg(column_name::text ORDER BY ordinal_position DESC)
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'shop_add_state' AND ordinal_position >= (
            SELECT max(ordinal_position) - 1 FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = 'shop_add_state'
        )
    ),
    ARRAY['settled_at', 'warnings'],
    'shop_add_state: settled_at appended after warnings'
);

SELECT * FROM finish();
ROLLBACK;
