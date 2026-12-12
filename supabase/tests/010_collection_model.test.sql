BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(85);

-- Test helpers (temporary, rolled back with the file). fx keeps fixture ids by
-- label; release() makes a 巻 (and its run) if needed plus one 体現形.
CREATE TEMPORARY TABLE fx (
    label text PRIMARY KEY,
    id integer NOT NULL
);

CREATE FUNCTION pg_temp.fx(lbl text)
RETURNS integer
LANGUAGE sql
STABLE
AS $$ SELECT id FROM fx WHERE label = lbl $$;

CREATE FUNCTION pg_temp.release(
    lbl text,
    expr integer,
    ed edition_type,
    vol text,
    pub integer,
    carrier キャリア種別 DEFAULT '冊子',
    code text DEFAULT NULL
)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    v integer;
    r integer;
BEGIN
    INSERT INTO edition_run (表現形_id, edition_type) VALUES (expr, ed) ON CONFLICT DO NOTHING;
    SELECT id INTO v FROM 巻 WHERE 表現形_id = expr AND edition_type = ed AND 巻次 = vol;
    IF v IS NULL THEN
        INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (expr, ed, vol) RETURNING id INTO v;
    END IF;
    INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 出版社_id, 版表示)
    VALUES (v, carrier, code, pub, '通常版')
    RETURNING id INTO r;
    INSERT INTO fx (label, id) VALUES (lbl, r);
    RETURN r;
END;
$$;

-- Returns 'SQLSTATE|DETAIL|HINT' raised by an isbn_lookup call.
CREATE FUNCTION pg_temp.lookup_error(code text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    st text;
    det text;
    hin text;
BEGIN
    PERFORM * FROM isbn_lookup(code);
    RETURN 'no error';
EXCEPTION WHEN OTHERS THEN
    GET STACKED DIAGNOSTICS st = RETURNED_SQLSTATE, det = PG_EXCEPTION_DETAIL, hin = PG_EXCEPTION_HINT;
    RETURN st || '|' || det || '|' || hin;
END;
$$;

-- Shared fixtures
INSERT INTO 出版社 (id, native_name, english_name) VALUES
(100, 'KADOKAWA', 'Kadokawa'),
(101, '一迅社', 'Ichijinsha'),
(102, '太田出版', 'Ohta Publishing'),
(103, '講談社', 'Kodansha'),
(104, '集英社', 'Shueisha');

INSERT INTO シリーズ (id, 出版社_id, name, 読み) VALUES
(200, 100, 'MFコミックス', 'エムエフコミックス'),
(201, 101, '百合姫コミックス', 'ユリヒメコミックス'),
(202, 100, '電撃コミックス', 'デンゲキコミックス'),
(203, 100, '電撃コミックスNEXT', 'デンゲキコミックスネクスト'),
(204, 100, 'カドカワコミックス・エース', 'カドカワコミックス・エース');

INSERT INTO 結合商標 (id, シリーズ_id, 出版社_id, image_path, image_mime, description, display_order) VALUES
(300, 201, NULL, 'marks/yurihime-old.png', 'image/png', '旧マーク', 2),
(301, 201, NULL, 'marks/yurihime-new.png', 'image/png', '新マーク', 1),
(302, 200, NULL, 'marks/mf-old.png', 'image/png', '旧マーク', 1),
(303, NULL, 103, 'marks/kodansha.png', 'image/png', NULL, 1),
(304, 202, NULL, 'marks/dengeki.png', 'image/png', NULL, 1);

INSERT INTO 著作 (id, title, 読み, 典拠形アクセス・ポイント) VALUES
(400, 'やがて君になる', 'ヤガテキミニナル', 'やがて君になる'),
(401, '雑誌の巻次', NULL, '雑誌の巻次'),
(402, '太田の本', NULL, '太田の本'),
(403, '所持テスト', NULL, '所持テスト'),
(404, '重複テスト', NULL, '重複テスト'),
(405, '文庫テスト', NULL, '文庫テスト'),
(406, '電撃テスト', NULL, '電撃テスト');

INSERT INTO 表現形 (id, 著作_id, language, is_original, title, 典拠形アクセス・ポイント) VALUES
(500, 400, 'ja', true, 'やがて君になる', 'やがて君になる. ja'),
(501, 400, 'en', false, 'Bloom Into You', 'やがて君になる. en'),
(502, 401, 'ja', true, NULL, '雑誌の巻次. ja'),
(503, 403, 'ja', true, NULL, '所持テスト. ja'),
(504, 404, 'ja', true, NULL, '重複テスト. ja'),
(505, 405, 'ja', true, NULL, '文庫テスト. ja'),
(506, 406, 'ja', true, NULL, '電撃テスト. ja'),
(507, 402, 'ja', true, NULL, '太田の本. ja');

-- Five-level collection hierarchy

SELECT throws_ok(
    $$ INSERT INTO 巻 (edition_type, 巻次) VALUES ('単行本', '1') $$,
    '23502',
    NULL,
    'A volume cannot exist without an expression'
);

INSERT INTO edition_run (表現形_id, edition_type) VALUES (500, '単行本'), (501, '単行本');
SELECT lives_ok(
    $$ INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (500, '単行本', '1'), (501, '単行本', '1') $$,
    'Japanese and English editions of one work: both 巻 1 accepted'
);
SELECT results_eq(
    $$
        SELECT h.language::text, k.巻次 COLLATE "default"
        FROM 表現形 AS h
        INNER JOIN 巻 AS k ON h.id = k.表現形_id
        WHERE h.著作_id = 400
        ORDER BY 1
    $$,
    $$ VALUES ('en', '1'), ('ja', '1') $$,
    'Japanese and English editions of one work: the 著作 returns both 表現形 with their volumes'
);

SELECT throws_ok(
    $$ INSERT INTO 表現形 (著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES (400, 'ko', true, 'やがて君になる. ko') $$,
    '23505',
    NULL,
    'Second original expression rejected'
);

-- Volume sequences

INSERT INTO edition_run (表現形_id, edition_type) VALUES (500, '文庫版');
SELECT lives_ok(
    $$ INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (500, '文庫版', '1') $$,
    'Bunko run renumbers'
);

SELECT throws_ok(
    $$ INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES (500, '単行本', '1') $$,
    '23505',
    NULL,
    'Duplicate volume rejected'
);

INSERT INTO edition_run (表現形_id, edition_type) VALUES (502, '単行本');
INSERT INTO 巻 (表現形_id, edition_type, 巻次) VALUES
(502, '単行本', '25.10'),
(502, '単行本', '25'),
(502, '単行本', '25.2'),
(502, '単行本', '26'),
(502, '単行本', '3');
SELECT is(
    (SELECT array_agg(巻次::text ORDER BY 巻次) FROM 巻 WHERE 表現形_id = 502),
    '{3,25,25.2,25.10,26}'::text[],
    'Decimal interstitial volumes'
);

-- ISBN identity

SELECT throws_ok(
    $$ SELECT pg_temp.release('badcheck', 500, '単行本', '2', 104, '冊子', '9784088820790') $$,
    '23514',
    NULL,
    'Invalid check digit rejected'
);

SELECT FROM pg_temp.release('isbn10', 500, '単行本', '2', 104, '冊子', '4-08-882079-7');
SELECT is(
    (SELECT isbn FROM 体現形 WHERE id = pg_temp.fx('isbn10')),
    '9784088820798',
    'ISBN-10 stored as ISBN-13'
);

SELECT FROM pg_temp.release('isbn10x', 500, '単行本', '3', 104, '冊子', '408882072X');
SELECT is(
    (SELECT isbn FROM 体現形 WHERE id = pg_temp.fx('isbn10x')),
    '9784088820729',
    'ISBN-10 stored as ISBN-13: check digit X'
);

SELECT FROM pg_temp.release('isbnupd', 500, '単行本', '4', 104);
UPDATE 体現形 SET isbn = '978-4-06-000001-9' WHERE id = pg_temp.fx('isbnupd');
SELECT is(
    (SELECT isbn FROM 体現形 WHERE id = pg_temp.fx('isbnupd')),
    '9784060000019',
    'ISBN-10 stored as ISBN-13: an update to a hyphenated form stores 13 digits'
);

SELECT throws_ok(
    $$ SELECT pg_temp.release('dup', 500, '単行本', '5', 104, '冊子', '978-4-08-882079-8') $$,
    '23505',
    NULL,
    'Barcode resolves to one product'
);

SELECT throws_ok(
    $$ SELECT pg_temp.release('bad10', 500, '単行本', '5', 104, '冊子', '4088820790') $$,
    '22023',
    NULL,
    'Bad ISBN-10 check digit rejected'
);

INSERT INTO 個別資料 (体現形_id, status) VALUES
(pg_temp.fx('isbn10'), 'shelved'),
(pg_temp.fx('isbn10'), 'duplicate');
SELECT is(
    (SELECT count(*) FROM isbn_lookup('9784088820798')),
    1::bigint,
    'Lookup by scanned ISBN: exactly one row'
);
SELECT results_eq(
    $$
        SELECT 体現形_id, 巻次::text, language::text, 著作の優先タイトル, item_statuses::text[]
        FROM isbn_lookup('9784088820798')
    $$,
    format(
        $$ VALUES (%s, '2', 'ja', 'やがて君になる', '{shelved,duplicate}'::text[]) $$,
        pg_temp.fx('isbn10')
    ),
    'Lookup by scanned ISBN: 巻, 表現形, 著作 and 個別資料 statuses'
);
SELECT is(
    (SELECT 個別資料_id FROM isbn_lookup('9784060000019')),
    '{}'::integer[],
    'Lookup by scanned ISBN: a 体現形 with no 個別資料 returns empty arrays'
);

SELECT is(
    (SELECT 体現形_id FROM isbn_lookup('978-4-08-882079-8')),
    pg_temp.fx('isbn10'),
    'Typed lookup in any form: hyphenated ISBN-13'
);
SELECT is(
    (SELECT 体現形_id FROM isbn_lookup('4088820797')),
    pg_temp.fx('isbn10'),
    'Typed lookup in any form: ISBN-10'
);
SELECT is(
    (SELECT 体現形_id FROM isbn_lookup('９７８－４－０８－８８２０７９－８')),
    pg_temp.fx('isbn10'),
    'Typed lookup in any form: full-width'
);

SELECT is(
    pg_temp.lookup_error('1920979004207'),
    '22023|price_barcode|上段のバーコードをスキャンしてください',
    'Price barcode scanned by mistake'
);

-- Publication statements

SELECT FROM pg_temp.release('mf', 500, '単行本', '6', 100);
UPDATE 体現形 SET 出版者 = 'メディアファクトリー', 頒布者 = 'KADOKAWA' WHERE id = pg_temp.fx('mf');
SELECT results_eq(
    $$ SELECT 出版者, 頒布者 FROM 体現形 WHERE id = pg_temp.fx('mf') $$,
    $$ VALUES ('メディアファクトリー', 'KADOKAWA') $$,
    'Brand company differs from label''s publisher'
);

INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (pg_temp.fx('mf'), 200);
INSERT INTO 個別資料 (体現形_id, status) VALUES (pg_temp.fx('mf'), 'want');
SELECT results_eq(
    $$ SELECT シリーズ, 出版社, 出版者 FROM purchase_list WHERE 出版社_id = 100 AND 体現形_id = pg_temp.fx('mf') $$,
    $$ VALUES ('MFコミックス', 'KADOKAWA', 'メディアファクトリー') $$,
    'Label that outlived its publisher'
);

SELECT throws_ok(
    format(
        $$ INSERT INTO 体現形 (巻_id, キャリア種別, 版表示) VALUES (%s, '冊子', '通常版') $$,
        (SELECT 巻_id FROM 体現形 WHERE id = pg_temp.fx('mf'))
    ),
    '23502',
    NULL,
    'Volume without a 出版社 rejected'
);

-- シリーズ membership

SELECT FROM pg_temp.release('ohta', 507, '単行本', '1', 102);
INSERT INTO 個別資料 (体現形_id, status) VALUES (pg_temp.fx('ohta'), 'want');
SELECT results_eq(
    $$ SELECT 体現形_id, シリーズ FROM purchase_list WHERE 出版社_id = 102 $$,
    format($$ VALUES (%s, NULL::text) $$, pg_temp.fx('ohta')),
    'Volume with no シリーズ in the publisher filter'
);
SELECT is(
    (SELECT count(*) FROM 紙単行本 WHERE 体現形_id = pg_temp.fx('ohta')),
    1::bigint,
    'Volume with no シリーズ in the publisher filter: also listed in 紙単行本'
);

SELECT FROM pg_temp.release('ichijin', 500, '単行本', '7', 101);
SELECT throws_ok(
    $$ INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (pg_temp.fx('ichijin'), 200) $$,
    '23514',
    NULL,
    'シリーズ of another publisher rejected'
);

INSERT INTO 体現形_結合商標 (体現形_id, 結合商標_id) VALUES (pg_temp.fx('mf'), 302);
SELECT throws_ok(
    $$ DELETE FROM 体現形_シリーズ WHERE 体現形_id = pg_temp.fx('mf') $$,
    '23514',
    NULL,
    'Membership removal stranding a mark rejected'
);

SELECT FROM pg_temp.release('review', 500, '単行本', '8', 101);
INSERT INTO 体現形_シリーズ_未確認 (体現形_id) VALUES (pg_temp.fx('review'));
SELECT is(
    (SELECT count(*) FROM 体現形_シリーズ_未確認_一覧 WHERE 体現形_id = pg_temp.fx('review')),
    1::bigint,
    'Unknown シリーズ awaits review: listed in the review queue'
);
SELECT throws_ok(
    $$ INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (pg_temp.fx('review'), 201) $$,
    '23514',
    NULL,
    'Unknown シリーズ awaits review: membership rejected while under review'
);
DELETE FROM 体現形_シリーズ_未確認 WHERE 体現形_id = pg_temp.fx('review');
SELECT lives_ok(
    $$ INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (pg_temp.fx('review'), 201) $$,
    'Unknown シリーズ awaits review: membership accepted once the review record is removed'
);
SELECT throws_ok(
    $$ INSERT INTO 体現形_シリーズ_未確認 (体現形_id) VALUES (pg_temp.fx('review')) $$,
    '23514',
    NULL,
    'Unknown シリーズ awaits review: a member cannot be put under review'
);

-- Marks

SELECT FROM pg_temp.release('yuri_a', 501, '単行本', '1', 101);
SELECT FROM pg_temp.release('yuri_b', 501, '単行本', '2', 101);
INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES
(pg_temp.fx('yuri_a'), 201),
(pg_temp.fx('yuri_b'), 201);
INSERT INTO 体現形_結合商標 (体現形_id, 結合商標_id) VALUES (pg_temp.fx('yuri_a'), 300);
SELECT is(
    (SELECT 結合商標_id FROM 体現形_実効_結合商標 WHERE 体現形_id = pg_temp.fx('yuri_a')),
    300,
    'One シリーズ, two marks: the 体現形 that records the older mark shows it'
);
SELECT is(
    (SELECT 結合商標_id FROM 体現形_実効_結合商標 WHERE 体現形_id = pg_temp.fx('yuri_b')),
    301,
    'One シリーズ, two marks: other 体現形 show the first by display order'
);

SELECT throws_ok(
    $$ INSERT INTO 体現形_結合商標 (体現形_id, 結合商標_id) VALUES (pg_temp.fx('yuri_b'), 302) $$,
    '23514',
    NULL,
    'Mark of another シリーズ rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 体現形_結合商標 (体現形_id, 結合商標_id) VALUES (pg_temp.fx('ohta'), 303) $$,
    '23514',
    NULL,
    'Mark of another シリーズ rejected: another 出版社''s mark on a volume with no シリーズ'
);

SELECT FROM pg_temp.release('kodansha', 500, '単行本', '9', 103);
SELECT is(
    (SELECT 結合商標_id FROM 体現形_実効_結合商標 WHERE 体現形_id = pg_temp.fx('kodansha')),
    303,
    'Publisher mark on a volume with no シリーズ'
);
SELECT lives_ok(
    $$ INSERT INTO 体現形_結合商標 (体現形_id, 結合商標_id) VALUES (pg_temp.fx('kodansha'), 303) $$,
    'Publisher mark on a volume with no シリーズ: it can be recorded'
);

-- Carrier type and adult mark

SELECT throws_ok(
    format(
        $$ INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示) VALUES (%s, '電子書籍', 104, '通常版') $$,
        (SELECT 巻_id FROM 体現形 WHERE id = pg_temp.fx('mf'))
    ),
    '22P02',
    NULL,
    'Unknown carrier type rejected'
);

SELECT FROM pg_temp.release('adult_p', 503, '単行本', '9', 104, '冊子');
SELECT FROM pg_temp.release('adult_d', 503, '単行本', '9', 104, 'オンライン資料');
UPDATE 体現形 SET 成年コミック = true WHERE id IN (pg_temp.fx('adult_p'), pg_temp.fx('adult_d'));
SELECT is(
    (SELECT 成年コミック FROM 体現形 WHERE id = pg_temp.fx('adult_p')),
    true,
    'Marked product: returned with the 体現形'
);
SELECT is(
    (SELECT 成年コミック FROM 紙単行本 WHERE 体現形_id = pg_temp.fx('adult_p')),
    true,
    'Marked product: returned in 紙単行本'
);
SELECT is(
    (SELECT 成年コミック FROM 電子単行本 WHERE 体現形_id = pg_temp.fx('adult_d')),
    true,
    'Marked product: returned in 電子単行本'
);
SELECT is(
    (SELECT 成年コミック FROM 体現形 WHERE id = pg_temp.fx('ohta')),
    false,
    'Marked product: defaults to false'
);

-- Format views

SELECT results_eq(
    format(
        $$ SELECT 体現形_id FROM 紙単行本 WHERE 巻_id = %s $$,
        (SELECT 巻_id FROM 体現形 WHERE id = pg_temp.fx('adult_p'))
    ),
    format($$ VALUES (%s) $$, pg_temp.fx('adult_p')),
    'Paper and digital releases of one volume: 紙単行本 returns only the 冊子'
);
SELECT results_eq(
    format(
        $$ SELECT 体現形_id FROM 電子単行本 WHERE 巻_id = %s $$,
        (SELECT 巻_id FROM 体現形 WHERE id = pg_temp.fx('adult_d'))
    ),
    format($$ VALUES (%s) $$, pg_temp.fx('adult_d')),
    'Paper and digital releases of one volume: 電子単行本 returns only the オンライン資料'
);
SELECT results_eq(
    format(
        $$ SELECT 巻次 COLLATE "default", language::text, 著作の優先タイトル, シリーズ, isbn FROM 紙単行本 WHERE 体現形_id = %s $$,
        pg_temp.fx('isbn10')
    ),
    $$ VALUES ('2', 'ja', 'やがて君になる', NULL::text, '9784088820798') $$,
    'Paper and digital releases of one volume: rows carry 巻次, language, 著作 title, シリーズ and ISBN'
);

SELECT results_eq(
    format(
        $$ SELECT 体現形_id FROM 体現形_冊子 WHERE 巻_id = %s $$,
        (SELECT 巻_id FROM 体現形 WHERE id = pg_temp.fx('adult_p'))
    ),
    format($$ VALUES (%s) $$, pg_temp.fx('adult_p')),
    'Paper and digital releases of one volume: 体現形_冊子 returns only the 冊子'
);
SELECT results_eq(
    format(
        $$ SELECT 体現形_id FROM 体現形_オンライン資料 WHERE 巻_id = %s $$,
        (SELECT 巻_id FROM 体現形 WHERE id = pg_temp.fx('adult_d'))
    ),
    format($$ VALUES (%s) $$, pg_temp.fx('adult_d')),
    'Paper and digital releases of one volume: 体現形_オンライン資料 returns only the オンライン資料'
);

-- Scenario: Other edition types only in the carrier views
SELECT FROM pg_temp.release('mag_d', 503, '雑誌', '1', 104, 'オンライン資料');
SELECT FROM pg_temp.release('bunko_d', 503, '文庫版', '1', 104, 'オンライン資料');
SELECT set_eq(
    format(
        $$ SELECT 体現形_id FROM 体現形_オンライン資料 WHERE 体現形_id IN (%s, %s) $$,
        pg_temp.fx('mag_d'), pg_temp.fx('bunko_d')
    ),
    format($$ VALUES (%s), (%s) $$, pg_temp.fx('mag_d'), pg_temp.fx('bunko_d')),
    'Other edition types only in the carrier views: 体現形_オンライン資料 returns both'
);
SELECT is_empty(
    format(
        $$ SELECT 1 FROM 電子単行本 WHERE 体現形_id IN (%s, %s) $$,
        pg_temp.fx('mag_d'), pg_temp.fx('bunko_d')
    ),
    'Other edition types only in the carrier views: 電子単行本 returns neither'
);

-- Published and owned counts

SELECT FROM pg_temp.release('own1', 503, '単行本', '1', 104);
SELECT FROM pg_temp.release('own2', 503, '単行本', '2', 104);
SELECT FROM pg_temp.release('own3', 503, '単行本', '3', 104);
INSERT INTO 個別資料 (体現形_id, status) VALUES
(pg_temp.fx('own1'), 'shelved'),
(pg_temp.fx('own2'), 'shelved'),
(pg_temp.fx('own3'), 'want');
SELECT is(
    (SELECT 所蔵 FROM edition_run_holdings WHERE 表現形_id = 503 AND edition_type = '単行本'),
    2::bigint,
    'Owned count derived from copies'
);

SELECT FROM pg_temp.release('dupcopy', 504, '単行本', '1', 104);
INSERT INTO 個別資料 (体現形_id, status) VALUES
(pg_temp.fx('dupcopy'), 'shelved'),
(pg_temp.fx('dupcopy'), 'shelved');
SELECT is(
    (SELECT 所蔵 FROM edition_run_holdings WHERE 表現形_id = 504 AND edition_type = '単行本'),
    1::bigint,
    'Duplicate copies count once'
);

SELECT FROM generate_series(1, 10) AS g (n), pg_temp.release('reg' || n, 505, '単行本', n::text, 104);
SELECT FROM generate_series(1, 2) AS g (n), pg_temp.release('bunko' || n, 505, '文庫版', n::text, 104);
INSERT INTO 個別資料 (体現形_id, status)
SELECT id, 'stored' FROM fx WHERE label LIKE 'reg%' OR label LIKE 'bunko%';
SELECT results_eq(
    $$ SELECT edition_type::text, 所蔵 FROM edition_run_holdings WHERE 表現形_id = 505 ORDER BY 1 $$,
    $$ VALUES ('単行本', 10::bigint), ('文庫版', 2::bigint) $$,
    'Runs counted separately'
);

-- Purchase list

SELECT FROM pg_temp.release('queued', 501, '単行本', '3', 101, '冊子', '9784060000026');
INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (pg_temp.fx('queued'), 201);
INSERT INTO 個別資料 (体現形_id, status) VALUES (pg_temp.fx('queued'), 'queued');
SELECT results_eq(
    $$
        SELECT isbn, 巻次 COLLATE "default", シリーズ, 出版社, 著作の優先タイトル, status::text
        FROM purchase_list
        WHERE status IN ('want', 'queued') AND 出版社_id = 101
    $$,
    $$ VALUES ('9784060000026', '3', '百合姫コミックス', '一迅社', 'やがて君になる', 'queued') $$,
    'Purchase list query'
);
SELECT is_empty(
    $$ SELECT 1 FROM purchase_list WHERE status::text IN ('shelved', 'purchased', 'boxed', 'stored') $$,
    'Purchase list query: owned copies are not listed'
);

-- Review Focus 2: one run spanning two シリーズ is one edition_run_holdings row
INSERT INTO edition_run (表現形_id, edition_type, 既刊) VALUES (506, '単行本', 8);
SELECT FROM generate_series(1, 8) AS g (n), pg_temp.release('dg' || n, 506, '単行本', n::text, 100);
INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id)
SELECT id, CASE WHEN label IN ('dg1', 'dg2', 'dg3') THEN 202 ELSE 203 END
FROM fx WHERE label LIKE 'dg%';
SELECT results_eq(
    $$ SELECT edition_type::text, 既刊 FROM edition_run_holdings WHERE 表現形_id = 506 $$,
    $$ VALUES ('単行本', 8) $$,
    'Runs counted separately: a run spanning two シリーズ is one row with its 既刊'
);

-- Publisher re-checks (ADR-006)
SELECT throws_ok(
    $$ UPDATE 体現形 SET 出版社_id = 101 WHERE id = pg_temp.fx('dg1') $$,
    '23514',
    NULL,
    'シリーズ of another publisher rejected: changing the 体現形''s 出版社 away from its シリーズ''s'
);
SELECT throws_ok(
    $$ UPDATE シリーズ SET 出版社_id = 101 WHERE id = 202 $$,
    '23514',
    NULL,
    'シリーズ of another publisher rejected: moving a シリーズ with members to another 出版社'
);
SELECT throws_ok(
    $$ UPDATE 体現形 SET 出版社_id = 101 WHERE id = pg_temp.fx('kodansha') $$,
    '23514',
    NULL,
    'Mark of another シリーズ rejected: changing the 出版社 of a volume that records its publisher''s mark'
);
SELECT throws_ok(
    $$ INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (pg_temp.fx('kodansha'), 200) $$,
    '23514',
    NULL,
    'Mark of another シリーズ rejected: joining a シリーズ while recording a publisher mark'
);

-- Review Focus 5
SELECT throws_ok(
    $$ DELETE FROM シリーズ WHERE id = 202 $$,
    '23503',
    NULL,
    'Label that outlived its publisher: a シリーズ with 体現形 cannot be deleted'
);
SELECT lives_ok(
    $$ UPDATE 体現形_シリーズ SET シリーズ_id = 204 WHERE 体現形_id = pg_temp.fx('dg1') $$,
    'Membership removal stranding a mark rejected: changing a membership''s シリーズ by UPDATE succeeds'
);
SELECT is(
    (SELECT count(*) FROM 体現形_シリーズ WHERE 体現形_id IN (SELECT id FROM fx WHERE label LIKE 'dg%')),
    8::bigint,
    'Membership removal stranding a mark rejected: the UPDATE removes no membership'
);
INSERT INTO 体現形_結合商標 (体現形_id, 結合商標_id) VALUES (pg_temp.fx('dg2'), 304);
SELECT throws_ok(
    $$ UPDATE 体現形_シリーズ SET シリーズ_id = 204 WHERE 体現形_id = pg_temp.fx('dg2') $$,
    '23514',
    NULL,
    'Membership removal stranding a mark rejected: changing the シリーズ of a volume recording the old mark'
);

-- Schema-wide rules for this migration
SELECT is_empty(
    $$
        SELECT c.conrelid::regclass::text || '.' || c.conname
        FROM pg_constraint AS c
        WHERE
            c.contype = 'f'
            AND c.connamespace = 'public'::regnamespace
            AND NOT EXISTS (
                SELECT 1 FROM pg_index AS i
                WHERE
                    i.indrelid = c.conrelid
                    AND i.indpred IS NULL
                    AND (i.indkey::smallint[])[0:cardinality(c.conkey) - 1] @> c.conkey
                    AND (i.indkey::smallint[])[0:cardinality(c.conkey) - 1] <@ c.conkey
            )
    $$,
    'Every foreign key column is indexed'
);
SELECT is_empty(
    $$
        SELECT t.table_name::text
        FROM information_schema.columns AS t
        WHERE
            t.table_schema = 'public'
            AND t.column_name = 'modified_at'
            AND t.table_name IN (
                SELECT table_name FROM information_schema.tables
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
            )
            AND NOT EXISTS (
                SELECT 1 FROM pg_trigger AS g
                WHERE
                    g.tgrelid = format('public.%I', t.table_name)::regclass
                    AND g.tgfoid = 'update_modified_at'::regproc
            )
    $$,
    'Every entity table refreshes modified_at on update'
);
SELECT is_empty(
    $$
        SELECT c.relname::text
        FROM pg_class AS c
        WHERE
            c.relnamespace = 'public'::regnamespace
            AND c.relkind = 'r'
            AND (
                SELECT count(*) FROM pg_attribute AS a
                WHERE a.attrelid = c.oid AND a.attname IN ('created_at', 'modified_at')
            ) < 2
    $$,
    'Every table has created_at and modified_at'
);

-- creator names (adopt-creator-authority)
-- Scenario: Reading may keep Latin letters and digits
SELECT lives_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('山田, J太', 'ヤマダ, Jタ', 'Yamada, Jta', '山田, J太') $$,
    'Reading may keep Latin letters and digits: ヤマダ, Jタ is accepted'
);
SELECT lives_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('マポロ3号', 'マポロ 3ゴウ', 'Maporo 3-go', 'マポロ3号') $$,
    'Reading may keep Latin letters and digits: マポロ 3ゴウ is accepted'
);
-- Scenario: Reading needs a katakana character
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('FLOWERCHILD', 'FLOWERCHILD', 'Flowerchild', 'FLOWERCHILD') $$,
    '23514',
    'value for domain name_reading violates check constraint "name_reading_has_katakana"',
    'Reading needs a katakana character: FLOWERCHILD is rejected'
);
SELECT lives_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('FLOWERCHILD', 'フラワーチャイルド', 'Flowerchild', 'FLOWERCHILD') $$,
    'Reading needs a katakana character: フラワーチャイルド is accepted'
);
-- Scenario: Reading must be katakana
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('藤田', 'ふじタ', 'Fujita', '藤田') $$,
    '23514',
    'value for domain name_reading violates check constraint "name_reading_script"',
    'Reading must be katakana: hiragana is rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('藤田', '藤タ', 'Fujita', '藤田') $$,
    '23514',
    'value for domain name_reading violates check constraint "name_reading_script"',
    'Reading must be katakana: kanji is rejected'
);
-- Scenario: Name and reading are required
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('フジタ', 'Fujita', '藤田') $$,
    '23502',
    NULL,
    'Name and reading are required: 優先名称'
);
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('藤田', 'Fujita', '藤田') $$,
    '23502',
    NULL,
    'Name and reading are required: 優先名称の読み'
);
-- Scenario: Comma form must be consistent
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('龍, 幸伸', 'タツユキノブ', 'Tatsu, Yukinobu', '龍, 幸伸') $$,
    '23514',
    'new row for relation "個人" violates check constraint "個人_comma_form_check"',
    'Comma form must be consistent: a reading without 「, 」 beside two with one is rejected'
);
-- Scenario: Malformed separators are rejected
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('山田J太', 'ヤマダ,Jタ', 'Yamada Jta', '山田J太') $$,
    '23514',
    'value for domain name_reading violates check constraint "name_reading_comma"',
    'Malformed separators: a comma without a following space is rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('山田J太', 'ヤマダ，Jタ', 'Yamada Jta', '山田J太') $$,
    '23514',
    'value for domain name_reading violates check constraint "name_reading_script"',
    'Malformed separators: a full-width comma is rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 個人 (優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES ('山田J太', 'ヤマダ, J, タ', 'Yamada Jta', '山田J太') $$,
    '23514',
    'value for domain name_reading violates check constraint "name_reading_comma"',
    'Malformed separators: two 「, 」 are rejected'
);
-- Scenario: Title readings stay katakana only
SELECT throws_ok(
    $$ INSERT INTO 著作 (title, 読み, 典拠形アクセス・ポイント) VALUES ('題', 'ABC', '題読み1') $$,
    '23514',
    NULL,
    'Title readings stay katakana only: a Latin letter is rejected'
);
SELECT throws_ok(
    $$ INSERT INTO 著作 (title, 読み, 典拠形アクセス・ポイント) VALUES ('題', 'ア, イ', '題読み2') $$,
    '23514',
    NULL,
    'Title readings stay katakana only: a comma is rejected'
);
-- Scenarios: Surname in capitals; One-word name unchanged
INSERT INTO 個人 (id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント) VALUES
(7001, '桂木, 始', 'カツラギ, ハジメ', 'Katsuragi, Hajime', '桂木, 始'),
(7002, 'くずしろ', 'クズシロ', 'Kuzushiro', 'くずしろ');
SELECT is(
    (SELECT romaji_display(p) FROM 個人 AS p WHERE p.id = 7001),
    'KATSURAGI Hajime',
    'Surname in capitals: Katsuragi, Hajime displays as KATSURAGI Hajime'
);
SELECT is(
    (SELECT romaji_display(p) FROM 個人 AS p WHERE p.id = 7002),
    'Kuzushiro',
    'One-word name unchanged: Kuzushiro displays as Kuzushiro'
);
-- Scenarios: 典拠ID is unique; 典拠ID is malformed
SELECT throws_ok(
    $$ UPDATE 個人 SET "典拠ID" = 'auth/00960195' WHERE id = 7001 $$,
    '23514',
    NULL,
    '典拠ID malformed: a prefixed value is rejected'
);
SELECT lives_ok(
    $$ UPDATE 個人 SET "典拠ID" = '00960195' WHERE id = 7001 $$,
    '典拠ID: the bare 8-digit value is accepted'
);
SELECT throws_ok(
    $$ UPDATE 個人 SET "典拠ID" = '00960195' WHERE id = 7002 $$,
    '23505',
    NULL,
    '典拠ID is unique: a duplicate is rejected'
);

SELECT * FROM finish(true);
ROLLBACK;
