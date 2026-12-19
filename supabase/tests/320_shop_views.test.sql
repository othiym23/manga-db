BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(17);

-- shop_copy and isbn_holding, the shopping PWA's read views (migration
-- 20261215000300; change shopping-pwa D10; spec client/shopping-pwa), and
-- shop_pending_copy (migration 20261218000100; D17, #278).

-- book() makes the original ja 表現形, run and 巻 of a 著作 if needed, plus one
-- 体現形 (isbn optional), and records its シリーズ when one is given.
CREATE FUNCTION pg_temp.book(
    work integer, vol text, pub integer, series integer DEFAULT NULL, code text DEFAULT NULL
)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    e integer;
    v integer;
    t integer;
BEGIN
    SELECT id INTO e FROM 表現形 WHERE 著作_id = work AND is_original;
    IF e IS NULL THEN
        INSERT INTO 表現形 (著作_id, language, is_original, 典拠形アクセス・ポイント)
        SELECT work, 'ja', true, w.典拠形アクセス・ポイント || '. ja' FROM 著作 AS w WHERE w.id = work
        RETURNING id INTO e;
        INSERT INTO edition_run (表現形_id, edition_type) VALUES (e, '単行本');
    END IF;
    SELECT id INTO v FROM 巻 WHERE 表現形_id = e AND edition_type = '単行本' AND 巻次 = vol;
    IF v IS NULL THEN
        INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (e, '単行本', vol) RETURNING id INTO v;
    END IF;
    INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示, isbn)
    VALUES (v, '冊子', pub, '通常版', code) RETURNING id INTO t;
    IF series IS NOT NULL THEN
        INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (t, series);
    END IF;
    RETURN t;
END;
$$;

INSERT INTO 出版社 (id, native_name, english_name) VALUES
(1900, '一迅社', 'Ichijinsha'),
(1901, '集英社', 'Shueisha'),
(1902, '無印社', 'No Mark');

INSERT INTO シリーズ (id, 出版社_id, name, 読み) VALUES
(1910, 1900, '百合姫コミックス', 'ユリヒメコミックス'),
(1911, 1901, 'ジャンプコミックス', NULL);

INSERT INTO vocabulary (id, name, maintainer, authority_level, role) VALUES
(1920, 'Genre and form', 'owner', 'personal', '著作の形式');
INSERT INTO 統制語 (id, vocabulary_id, role, label) VALUES (1930, 1920, '著作の形式', '百合');

INSERT INTO 著作 (id, title, 読み, 典拠形アクセス・ポイント) VALUES
(1940, '百合 テスト', 'ユリ テスト', '百合 テスト'),
(1941, 'ジャンプ テスト', NULL, 'ジャンプ テスト'),
(1942, '百合なし', NULL, '百合なし'),
(1943, '印なし', NULL, '印なし');
INSERT INTO 付与 (統制語_id, 著作_id, source) VALUES (1930, 1940, '所有者');

-- 1940 vol 1: the same 版表示 in two copies' statuses; vols 2-5 differ in status.
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(4000, pg_temp.book(1940, '1', 1900, 1910, '9784758013024'), 'want'),
(4001, pg_temp.book(1940, '2', 1900, 1910), 'proxy request'),
(4002, pg_temp.book(1940, '3', 1900, 1910), 'ordered'),
(4003, pg_temp.book(1940, '4', 1900, 1910), 'pending'),
(4004, pg_temp.book(1940, '5', 1900, 1910), 'out of print'),
(4005, pg_temp.book(1940, '6', 1900, 1910), 'in cart'),
(4006, pg_temp.book(1941, '1', 1901, 1911), 'queued'),
(4007, pg_temp.book(1941, '2', 1901, NULL), 'research'),
(4008, pg_temp.book(1942, '1', 1901, NULL), 'want'),
(4009, pg_temp.book(1942, '2', 1901, NULL, '9784088820118'), 'shelved');

-- Parity cases. 4012: a sibling of 4006's 巻 and 版表示 from another 出版社, in
-- no シリーズ: it matches the section through the sibling's シリーズ. 4013: a
-- sibling of another 版表示: it does not. 4014: a 百合 volume whose 百合 term is
-- excluded on its 巻: it drops out.
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(4012, pg_temp.book(1941, '1', 1900), 'want'),
(4013, pg_temp.book(1941, '1', 1902), 'want'),
(4014, pg_temp.book(1940, '7', 1900, 1910), 'want');
UPDATE 体現形 SET 版表示 = '特装版' WHERE id = (SELECT 体現形_id FROM 個別資料 WHERE id = 4013);
INSERT INTO 付与 (統制語_id, 巻_id, source, excluded)
SELECT 1930, t.巻_id, '所有者', true
FROM 個別資料 AS c INNER JOIN 体現形 AS t ON c.体現形_id = t.id
WHERE c.id = 4014;

-- A copy whose 出版社 and シリーズ have no mark.
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (4011, pg_temp.book(1943, '1', 1902), 'want');

-- A pending copy with an ISBN (4003 is one with none).
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(4015, pg_temp.book(1940, '8', 1900, 1910, '9784758013109'), 'pending');

-- A 体現形 with no ISBN and one shelved copy, and one with an ISBN and no copy.
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (4010, pg_temp.book(1942, '3', 1901), 'shelved');
SELECT pg_temp.book(1942, '4', 1901, NULL, '9784088820125');
-- A 体現形 with neither is absent.
SELECT pg_temp.book(1942, '5', 1901);

INSERT INTO 書影 (体現形_id, image_path, image_mime, is_main)
SELECT 体現形_id, 'cover/' || id || '-other.jpg', 'image/jpeg', false FROM 個別資料 WHERE id = 4000;
INSERT INTO 書影 (体現形_id, image_path, image_mime, is_main)
SELECT 体現形_id, 'cover/' || id || '.jpg', 'image/jpeg', true FROM 個別資料 WHERE id = 4000;

-- 出版社 mark for 集英社; a シリーズ mark for 百合姫コミックス.
INSERT INTO 結合商標 (id, シリーズ_id, image_path, image_mime) VALUES (1950, 1910, 'mark/yurihime.png', 'image/png');
INSERT INTO 結合商標 (id, 出版社_id, image_path, image_mime) VALUES (1951, 1901, 'mark/shueisha.svg', 'image/svg+xml');

SELECT is(
    (SELECT array_agg(個別資料_id ORDER BY 個別資料_id) FROM shop_copy WHERE 個別資料_id BETWEEN 4000 AND 4003),
    ARRAY[4000],
    'shop_copy excludes proxy request, ordered and pending'
);

SELECT is(
    (SELECT array_agg(status::text ORDER BY status::text) FROM shop_copy WHERE 個別資料_id IN (4004, 4005, 4006, 4007)),
    ARRAY['in cart', 'out of print', 'queued', 'research'],
    'shop_copy includes research, queued, in cart and out of print'
);

SELECT is_empty(
    $$ SELECT 1 FROM shop_copy WHERE 個別資料_id IN (4009, 4010) $$,
    'shop_copy leaves out shelved copies'
);

SELECT is(
    (SELECT work_reading || '/' || series_reading FROM shop_copy WHERE 個別資料_id = 4000),
    'ユリ テスト/ユリヒメコミックス',
    'shop_copy carries the 著作 and シリーズ readings'
);

SELECT is(
    (SELECT cover_path FROM shop_copy WHERE 個別資料_id = 4000),
    'cover/4000.jpg',
    'shop_copy cover_path is the main 書影'
);

SELECT is(
    (SELECT cover_path FROM shop_copy WHERE 個別資料_id = 4001) IS NULL
    AND (SELECT cover_path FROM shop_copy WHERE 個別資料_id = 4005) IS NULL,
    true,
    'shop_copy cover_path is NULL with no 書影'
);

SELECT results_eq(
    $$ SELECT 個別資料_id, mark_path, mark_mime FROM shop_copy WHERE 個別資料_id IN (4000, 4006, 4008, 4011) ORDER BY 1 $$,
    $$ VALUES
        (4000, 'mark/yurihime.png', 'image/png'),
        (4006, 'mark/shueisha.svg', 'image/svg+xml'),
        (4008, 'mark/shueisha.svg', 'image/svg+xml'),
        (4011, NULL, NULL) $$,
    'shop_copy mark: the シリーズ mark, else the 出版社 mark (also for a シリーズ with none or no シリーズ), NULL only when neither exists'
);

SELECT is(
    (SELECT term_ids || series_ids FROM shop_copy WHERE 個別資料_id = 4000),
    ARRAY[1930, 1910],
    'shop_copy term_ids and series_ids carry the effective terms and シリーズ'
);

SELECT is(
    (SELECT term_ids = '{}' AND series_ids = '{}' FROM shop_copy WHERE 個別資料_id = 4007),
    true,
    'shop_copy arrays are empty, not NULL, when there is none'
);

-- The client's array rule gives section_purchase_list's rows for statuses both
-- views cover. Section 1 lists 百合 and ジャンプコミックス.
INSERT INTO 小売店 (id, english_name) VALUES (1960, '店');
INSERT INTO 小売店_売場 (id, 小売店_id, floor_label, name, display_order) VALUES (1961, 1960, '1F', '棚', 1);
INSERT INTO 売場_統制語 (売場_id, 統制語_id, role) VALUES (1961, 1930, '著作の形式');
INSERT INTO 売場_シリーズ (売場_id, シリーズ_id) VALUES (1961, 1911);

SELECT set_eq(
    $$
        SELECT c.個別資料_id FROM shop_copy AS c
        WHERE
            c.status IN ('research', 'queued', 'want', 'in cart')
            AND (c.term_ids && ARRAY(SELECT 統制語_id FROM 売場_統制語 WHERE 売場_id = 1961)
                OR c.series_ids && ARRAY(SELECT シリーズ_id FROM 売場_シリーズ WHERE 売場_id = 1961))
    $$,
    $$
        SELECT 個別資料_id FROM section_purchase_list
        WHERE section_id = 1961 AND status IN ('research', 'queued', 'want', 'in cart')
    $$,
    'shop_copy arrays reproduce section_purchase_list, including sibling editions and 巻 exclusions'
);

-- set_eq ignores duplicates: the row counts must agree too. 4012 matches only
-- through its sibling, 4013 and 4014 do not match.
SELECT is(
    (
        SELECT count(*) FROM shop_copy AS c
        WHERE
            c.status IN ('research', 'queued', 'want', 'in cart')
            AND (c.term_ids && ARRAY(SELECT 統制語_id FROM 売場_統制語 WHERE 売場_id = 1961)
                OR c.series_ids && ARRAY(SELECT シリーズ_id FROM 売場_シリーズ WHERE 売場_id = 1961))
    ),
    (
        SELECT count(*) FROM section_purchase_list
        WHERE section_id = 1961 AND status IN ('research', 'queued', 'want', 'in cart')
    ),
    'shop_copy and section_purchase_list return the same number of rows'
);

SELECT results_eq(
    $$ SELECT isbn, item_statuses::text[] FROM isbn_holding WHERE 体現形_id = (SELECT 体現形_id FROM 個別資料 WHERE id = 4010) $$,
    $$ VALUES (NULL::text, ARRAY['shelved']) $$,
    'isbn_holding lists an owned 体現形 with no ISBN'
);

SELECT results_eq(
    $$ SELECT isbn, item_statuses::text[] FROM isbn_holding WHERE isbn IN ('9784088820118', '9784088820125') ORDER BY isbn $$,
    $$ VALUES ('9784088820118', ARRAY['shelved']), ('9784088820125', ARRAY[]::text[]) $$,
    'isbn_holding lists a 体現形 with an ISBN and no copy, with no statuses'
);

SELECT is(
    (SELECT count(*) FROM isbn_holding WHERE 著作の優先タイトル = '百合なし' AND 巻次 = '5'),
    0::bigint,
    'isbn_holding omits a 体現形 with neither ISBN nor copy'
);

SELECT is(
    (SELECT array_agg(個別資料_id ORDER BY 個別資料_id) FROM shop_pending_copy WHERE 個別資料_id BETWEEN 4000 AND 4015),
    ARRAY[4015],
    'shop_pending_copy holds the pending copies with an ISBN, and no other status'
);

SELECT results_eq(
    $$ SELECT column_name::text, data_type::text FROM information_schema.columns
       WHERE table_schema = 'public' AND table_name = 'shop_pending_copy' ORDER BY ordinal_position $$,
    $$ SELECT column_name::text, data_type::text FROM information_schema.columns
       WHERE table_schema = 'public' AND table_name = 'shop_copy' ORDER BY ordinal_position $$,
    'shop_pending_copy has shop_copy''s columns, in order'
);

SELECT is(
    (
        SELECT count(*) FROM unnest(ARRAY['shop_copy', 'isbn_holding', 'shop_pending_copy']) AS v (name)
        CROSS JOIN unnest(ARRAY['anon', 'discovery_worker']) AS r (name)
        CROSS JOIN unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']) AS p (priv)
        WHERE has_table_privilege(r.name, v.name, p.priv)
    ) + (
        SELECT count(*) FROM unnest(ARRAY['shop_copy', 'isbn_holding', 'shop_pending_copy']) AS v (name)
        CROSS JOIN unnest(ARRAY['INSERT', 'UPDATE', 'DELETE']) AS p (priv)
        WHERE has_table_privilege('authenticated', v.name, p.priv)
    ),
    0::bigint,
    'The views grant authenticated SELECT only, and nothing to anon or discovery_worker'
);

SELECT * FROM finish();
ROLLBACK;
