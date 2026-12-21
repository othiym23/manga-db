BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(44);

-- Magazines in the shop (migrations 20261222000200, 20261222000300; change
-- shop-magazines, design D2 to D9; specs catalog/magazines,
-- catalog/purchases, catalog/provenance). One world; the reading of a 491
-- code itself is tests/magazine_code_cases.json's (tests/load/
-- test_magazine_codes.py runs it through read_magazine_code).

-- The SQLSTATE and DETAIL a statement raises, or 'no error'. The statement
-- runs in a subtransaction that is always rolled back, so it may drop a
-- constraint or write rows the error check needs.
CREATE FUNCTION pg_temp.error_of(statement text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v_state text;
    v_detail text;
BEGIN
    BEGIN
        EXECUTE statement;
        RAISE EXCEPTION 'no error' USING ERRCODE = 'P0001';
    EXCEPTION WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS v_state = RETURNED_SQLSTATE, v_detail = PG_EXCEPTION_DETAIL;
    END;
    IF v_state = 'P0001' THEN
        RETURN 'no error';
    END IF;
    RETURN v_state || ': ' || coalesce(v_detail, '');
END;
$$;

-- Fires the pending deferred checks, as a commit would, then defers
-- origin_check (check_origin's triggers) and purchase_line_check again, as
-- 340_provenance does. Run after the fixtures, so the guard's case can alter
-- 体現形 (no pending trigger events), and around each commit-time check.
CREATE FUNCTION pg_temp.flush()
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    SET CONSTRAINTS ALL IMMEDIATE;
    SET CONSTRAINTS origin_check, purchase_line_check DEFERRED;
END;
$$;

CREATE FUNCTION pg_temp.at_commit(statements text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    EXECUTE statements;
    PERFORM pg_temp.flush();
END;
$$;

-- Runs a statement as authenticated, as PostgREST would for the owner.
CREATE FUNCTION pg_temp.as_authenticated(statement text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM set_config('request.jwt.claims', '{"role":"authenticated","aal":"aal2"}', true);
    SET LOCAL ROLE authenticated;
    EXECUTE statement;
    RESET ROLE;
END;
$$;

-- magazine_code_lookup's rows as text, in its order: 体現形_id, catalogued,
-- 書籍JANコード, 個別資料_id, item_statuses, 著作_id, 月号, year, creatable.
CREATE FUNCTION pg_temp.lookup(code text)
RETURNS text[]
LANGUAGE sql
AS $$
    SELECT coalesce(array_agg(row(
        l.体現形_id, l.catalogued, l."書籍JANコード", l.個別資料_id, l.item_statuses, l.著作_id,
        l.月号, l.year, l.creatable
    )::text ORDER BY l.ordinality), '{}')
    FROM magazine_code_lookup(code) WITH ORDINALITY AS l
$$;

-- A purchase of the given lines at store 38090, in yen, with a receipt
-- number (another number makes another 購入); returns the 購入 id.
CREATE FUNCTION pg_temp.buy(lines jsonb, receipt text DEFAULT NULL)
RETURNS integer
LANGUAGE sql
AS $$
    SELECT record_purchase(
        op_id => gen_random_uuid(), 小売店_id => 38090, purchased_at => '2026-12-26 14:00+09',
        currency => 'jpy', lines => lines, store_transaction_id => receipt
    )
$$;

-- A purchase line's copy, as text: 体現形_id, 巻次, 書籍JANコード, the
-- 体現形's origin, the copy's status and origin, and its prior fact.
CREATE FUNCTION pg_temp.bought(purchase integer, n integer)
RETURNS text
LANGUAGE sql
AS $$
    SELECT row(
        t.id, k.巻次, t."書籍JANコード", ro.source, c.status, io.source, coalesce(ps.status::text, pk.kind::text)
    )::text
    FROM purchase_line AS l
    INNER JOIN purchase_item AS pi ON l.id = pi.purchase_line_id
    INNER JOIN 個別資料 AS c ON pi.個別資料_id = c.id
    INNER JOIN 体現形 AS t ON c.体現形_id = t.id
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    LEFT JOIN release_origin AS ro ON t.id = ro.体現形_id
    LEFT JOIN item_origin AS io ON c.id = io.個別資料_id
    LEFT JOIN purchase_line_prior_status AS ps ON l.id = ps.purchase_line_id
    LEFT JOIN purchase_line_prior_kind AS pk ON l.id = pk.purchase_line_id
    WHERE l.購入_id = purchase AND l.line_number = n
$$;

-- The world. Each 巻 has one 冊子 体現形 of the same id (381xx); a copy's id
-- is its 体現形's plus 1000.
--   コミック百合姫 (38010, 雑誌コード 13739, numbered by 年月次):
--     38101 2026年4月号   4912137390465, a purchased copy (owned)
--     38102 2026年5月号   4912137390564, a want copy
--     38103 2025年12月号  no code (the loader withheld it)
--     38104 2015年6月号   4910137390652 (2025年6月号's code, ten years older)
--     38105 2014年3月号   4910137390348  } one pre-2026 code,
--     38106 2024年3月号   4910137390348  } ten years apart
--     38107 2026年11月号  no code
--     38108 2026年6月号   4912186330665 (キャラット's code, typed in error)
--   Kiss (38011, 02993, numbered by 通巻): 38111 613号
--   まんがタイムきららキャラット (38012, 18633): 38121 2026年4月号 4912186330467,
--     a copy in cart (39121)
--   月刊テスト誌 (38013, 12347, numbered by 年月次): 巻 38131 2026年4月号 and no
--     体現形, so no 出版社 to copy
INSERT INTO 出版社 (id, native_name, english_name) VALUES
(38000, '一迅社', 'Ichijinsha'),
(38001, '講談社', 'Kodansha'),
(38002, '芳文社', 'Houbunsha');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(38010, 'コミック百合姫', 'コミック百合姫'),
(38011, 'Kiss', 'Kiss'),
(38012, 'まんがタイムきららキャラット', 'まんがタイムきららキャラット'),
(38013, '月刊テスト誌', '月刊テスト誌');
INSERT INTO magazine_details (著作_id, schedule) VALUES
(38010, 'monthly'), (38011, 'monthly'), (38012, 'monthly'), (38013, 'monthly');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(38020, 38010, 'ja', true, 'コミック百合姫. ja'),
(38021, 38011, 'ja', true, 'Kiss. ja'),
(38022, 38012, 'ja', true, 'まんがタイムきららキャラット. ja'),
(38023, 38013, 'ja', true, '月刊テスト誌. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES
(38020, '雑誌'), (38021, '雑誌'), (38022, '雑誌'), (38023, '雑誌');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(38101, 38020, '雑誌', '2026年4月号'),
(38102, 38020, '雑誌', '2026年5月号'),
(38103, 38020, '雑誌', '2025年12月号'),
(38104, 38020, '雑誌', '2015年6月号'),
(38105, 38020, '雑誌', '2014年3月号'),
(38106, 38020, '雑誌', '2024年3月号'),
(38107, 38020, '雑誌', '2026年11月号'),
(38108, 38020, '雑誌', '2026年6月号'),
(38111, 38021, '雑誌', '613号'),
(38121, 38022, '雑誌', '2026年4月号'),
(38131, 38023, '雑誌', '2026年4月号');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 出版者, 版表示, "書籍JANコード", release_date) VALUES
(38101, 38101, '冊子', 38000, '一迅社', '通常版', '4912137390465', '2026-02-18'),
(38102, 38102, '冊子', 38000, '一迅社', '通常版', '4912137390564', '2026-03-18'),
(38103, 38103, '冊子', 38000, '一迅社', '通常版', NULL, '2025-10-17'),
(38104, 38104, '冊子', 38000, '一迅社', '通常版', '4910137390652', '2015-04-18'),
(38105, 38105, '冊子', 38000, '一迅社', '通常版', '4910137390348', '2014-01-18'),
(38106, 38106, '冊子', 38000, '一迅社', '通常版', '4910137390348', '2024-01-18'),
(38107, 38107, '冊子', 38000, '一迅社', '通常版', NULL, '2026-09-18'),
(38108, 38108, '冊子', 38000, '一迅社', '通常版', '4912186330665', '2026-04-18'),
(38111, 38111, '冊子', 38001, '講談社', '通常版', NULL, '2025-11-25'),
(38121, 38121, '冊子', 38002, '芳文社', '通常版', '4912186330467', '2026-02-28');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(39101, 38101, 'purchased'),
(39102, 38102, 'want'),
(39121, 38121, 'in cart');
INSERT INTO 小売店 (id, english_name, japanese_name, country) VALUES (38090, 'Toranoana Akihabara', 'とらのあな秋葉原', 'jp');
SELECT pg_temp.flush();

--
-- 著作_雑誌コード (D2; "A magazine records its 雑誌コード")
--

INSERT INTO 著作_雑誌コード (著作_id, 雑誌コード) VALUES (38010, '13739');
SELECT is(
    (SELECT 雑誌コード FROM 著作_雑誌コード WHERE 著作_id = 38010),
    '13739',
    'A magazine''s code is recorded: 13739 reads back for コミック百合姫'
);
SELECT throws_ok(
    $$INSERT INTO 著作_雑誌コード (著作_id, 雑誌コード) VALUES (38011, '1373')$$,
    '23514',
    NULL,
    'Malformed code refused: a 4-digit 雑誌コード is 23514'
);
SELECT throws_ok(
    $$INSERT INTO 著作_雑誌コード (著作_id, 雑誌コード) VALUES (38011, '1373A')$$,
    '23514',
    NULL,
    'Malformed code refused: 1373A is 23514'
);
SELECT throws_ok(
    $$INSERT INTO 著作_雑誌コード (著作_id, 雑誌コード) VALUES (38011, '13739')$$,
    '23505',
    NULL,
    'One code, one magazine: 13739 for a second magazine is 23505'
);
INSERT INTO 著作_雑誌コード (著作_id, 雑誌コード) VALUES (38011, '02993'), (38012, '18633'), (38013, '12347');

--
-- The check on 書籍JANコード (D3; "A 書籍JANコード has a valid check digit")
--

SELECT throws_ok(
    $$UPDATE 体現形 SET "書籍JANコード" = '4919137391253' WHERE id = 38103$$,
    '23514',
    NULL,
    'Bad check digit refused: 4919137391253 on a 体現形 is 23514'
);
SELECT throws_ok(
    $$UPDATE 体現形 SET "書籍JANコード" = '1920079006003' WHERE id = 38103$$,
    '23514',
    NULL,
    'A 192 code with a bad check digit is refused as well'
);
SELECT is(
    (SELECT "書籍JANコード" FROM 体現形 WHERE id = 38101),
    '4912137390465',
    'Valid magazine code stored: 4912137390465 reads back'
);
SELECT is(
    (SELECT count(*) FROM 体現形 WHERE "書籍JANコード" = '4910137390348'),
    2::bigint,
    'A repeated pre-2026 code is allowed: two issues ten years apart hold 4910137390348'
);
SELECT is(
    pg_temp.error_of($$
        ALTER TABLE 体現形 DROP CONSTRAINT "体現形_書籍JANコード_check";
        UPDATE 体現形 SET "書籍JANコード" = '4919137391253' WHERE id IN (38103, 38107);
        SELECT check_jan_codes()
    $$),
    '55000: 体現形_id: 38103, 38107',
    'The migration''s guard: 体現形 whose 書籍JANコード fails the check digit stop it with 55000, naming them'
);
SELECT is(
    pg_temp.error_of('SELECT check_jan_codes()'),
    'no error',
    'The guard passes when every code is valid'
);

--
-- magazine_issue (D4): a stored code read in the decade of the issue's date
--

SELECT is(
    (SELECT row((magazine_issue(t)).月号, (magazine_issue(t)).year)::text FROM 体現形 AS t WHERE t.id = 38104),
    '(6,2015)',
    'A stored pre-2026 code is read in the issue''s own decade: 2015年6月号, not 2025'
);
SELECT is(
    (
        SELECT array_agg((magazine_issue(t)).year ORDER BY t.id) FROM 体現形 AS t
        WHERE t.id IN (38105, 38106)
    ),
    ARRAY[2014, 2024],
    'Two issues sharing a pre-2026 code each read their own year'
);

--
-- magazine_code_lookup (D5; "Lookup by magazine code")
--

SELECT is(
    pg_temp.lookup('4912137390465'),
    ARRAY['(38101,t,4912137390465,{39101},{purchased},38010,4,2026,f)'],
    'Catalogued issue found: 2026年4月号 with its purchased copy'
);
SELECT is(
    pg_temp.lookup('4912137391165'),
    ARRAY['(38107,t,,{},{},38010,11,2026,f)'],
    'A catalogued issue with no stored code: 2026年11月号 found by its 巻次, catalogued'
);
SELECT is(
    pg_temp.lookup('4912186330177'),
    ARRAY['(,f,,{},{},38012,1,2027,t)'],
    'An issue of a known magazine, not catalogued: キャラット 2027年1月号, creatable, no 体現形'
);
SELECT is(
    pg_temp.lookup('4912029930175') || pg_temp.lookup('4912137390663') || pg_temp.lookup('4912123470560'),
    ARRAY['(,f,,{},{},38011,1,2027,f)', '(,f,,{},{},38010,6,2026,f)', '(,f,,{},{},38013,5,2026,f)'],
    'Not catalogued and not creatable, as ensure_magazine_issue refuses them: an issue of a magazine numbered by 通巻 (Kiss 2027年1月号), a 巻 whose 体現形 holds another code (百合姫 2026年6月号), a magazine with no 体現形 to copy a 出版社 from'
);
SELECT is(
    pg_temp.lookup('4912099710165') || pg_temp.lookup('4912137400560') || pg_temp.lookup(NULL),
    '{}'::text[],
    'Unknown code, a 増刊 code and NULL return no rows'
);
SELECT is(
    ARRAY[
        pg_temp.error_of($$SELECT magazine_code_lookup('1920079006002')$$),
        pg_temp.error_of($$SELECT magazine_code_lookup('4919137391253')$$)
    ],
    ARRAY['22023: price_barcode', '22023: invalid_code'],
    'Bad check digit refused as invalid (22023); a 192 code is still the price barcode'
);
SELECT is(
    pg_temp.lookup('4910137390348'),
    ARRAY['(38105,t,4910137390348,{},{},38010,3,2014,f)', '(38106,t,4910137390348,{},{},38010,3,2024,f)'],
    'Two issues share a pre-2026 code: both returned, each with its own year, and nothing uncatalogued'
);
SELECT is(
    pg_temp.lookup('4910137390652'),
    ARRAY['(38104,t,4910137390652,{},{},38010,6,2015,f)', '(,f,,{},{},38010,6,2025,t)'],
    'An older catalogued issue shares the code: 2015年6月号, and 2025年6月号 named as not catalogued'
);

--
-- numbered_by_date and ensure_magazine_issue (D6)
--

SELECT is(
    (SELECT array_agg(numbered_by_date(m) ORDER BY m.著作_id) FROM magazine_details AS m WHERE m.著作_id BETWEEN 38010 AND 38012),
    ARRAY[true, false, true],
    'numbered_by_date: 百合姫 and キャラット by 年月次, Kiss (613号) not'
);
SELECT pg_temp.as_authenticated($$SELECT ensure_magazine_issue('4912186330177')$$);
SELECT is(
    (
        SELECT row(k.edition_type, k.巻次, t.キャリア種別, t.版表示, t."書籍JANコード", t.出版社_id, t.出版者, o.source)::text
        FROM 体現形 AS t
        INNER JOIN 巻 AS k ON t.巻_id = k.id
        INNER JOIN 表現形 AS e ON k.表現形_id = e.id
        LEFT JOIN release_origin AS o ON t.id = o.体現形_id
        WHERE e.著作_id = 38012 AND k.巻次 = '2027年1月号'
    ),
    '(雑誌,2027年1月号,冊子,通常版,4912186330177,38002,芳文社,shop_issue)',
    'ensure_magazine_issue (as authenticated) creates the 巻 and a 冊子 体現形 with the code, the latest issue''s 出版社, origin shop_issue'
);
SELECT is(
    (
        SELECT row(ensure_magazine_issue('4912186330177') = max(t.id), count(*))::text
        FROM 体現形 AS t INNER JOIN 巻 AS k ON t.巻_id = k.id
        WHERE k.表現形_id = 38022 AND k.巻次 = '2027年1月号'
    ),
    '(t,1)',
    'ensure_magazine_issue again returns the same 体現形 and makes nothing more'
);
SELECT pg_temp.as_authenticated($$SELECT ensure_magazine_issue('4910137391253')$$);
SELECT is(
    (
        SELECT row(t."書籍JANコード", (SELECT count(*) FROM 巻 AS k WHERE k.表現形_id = 38020 AND k.巻次 = '2025年12月号'))::text
        FROM 体現形 AS t WHERE t.id = 38103
    ),
    '(4910137391253,1)',
    'ensure_magazine_issue reuses a codeless 巻 (2025年12月号) and stores the code on its 体現形'
);
SELECT is(
    ARRAY[
        pg_temp.error_of($$SELECT ensure_magazine_issue('4912029930175')$$),
        pg_temp.error_of($$SELECT ensure_magazine_issue('4912099710165')$$),
        pg_temp.error_of($$SELECT ensure_magazine_issue('4912137400560')$$),
        pg_temp.error_of($$SELECT ensure_magazine_issue('4912137390663')$$),
        pg_temp.error_of($$SELECT ensure_magazine_issue('4912137391363')$$),
        pg_temp.error_of($$SELECT ensure_magazine_issue('4912123470560')$$)
    ],
    ARRAY[
        '22023: not_numbered_by_date', '22023: unknown_magazine', '22023: 増刊', '22023: code_mismatch',
        '22023: not_an_issue', '22023: no_publisher'
    ],
    'ensure_magazine_issue refuses: A 通巻 magazine''s issue, Unknown magazine, a 増刊, a 巻 holding another code, 月号 13, no 体現形 to copy a 出版社 from'
);

--
-- want_magazine_issue (D6; catalog/magazines, "Acting on an uncatalogued
-- issue creates it"; catalog/provenance, "Wanting an uncatalogued issue")
--

SELECT pg_temp.as_authenticated($$SELECT want_magazine_issue('4912186330276')$$);
SELECT is(
    (
        SELECT array_agg(row(k.edition_type, k.巻次, t."書籍JANコード", ro.source, c.status, io.source)::text)
        FROM 体現形 AS t
        INNER JOIN 巻 AS k ON t.巻_id = k.id
        LEFT JOIN release_origin AS ro ON t.id = ro.体現形_id
        LEFT JOIN 個別資料 AS c ON t.id = c.体現形_id
        LEFT JOIN item_origin AS io ON c.id = io.個別資料_id
        WHERE k.表現形_id = 38022 AND k.巻次 = '2027年2月号'
    ),
    ARRAY['(雑誌,2027年2月号,4912186330276,shop_issue,want,shop_issue)'],
    'Wanting an uncatalogued issue (as authenticated): キャラット 2027年2月号''s 巻, a 体現形 with the code and one want copy, both of origin shop_issue'
);
SELECT is(
    (
        SELECT row(
            want_magazine_issue('4912186330276') = min(c.id), count(DISTINCT k.id), count(DISTINCT t.id), count(c.id)
        )::text
        FROM 巻 AS k
        INNER JOIN 体現形 AS t ON k.id = t.巻_id
        INNER JOIN 個別資料 AS c ON t.id = c.体現形_id
        WHERE k.表現形_id = 38022 AND k.巻次 = '2027年2月号'
    ),
    '(t,1,1,1)',
    'Repeated operation: the want again returns the same copy, and there is still one 巻, one 体現形 and one copy'
);
SELECT is(
    ARRAY[want_magazine_issue('4912137390564'), want_magazine_issue('4912186330467')],
    ARRAY[39102, 39121],
    'An issue already listed: want_magazine_issue returns its want copy, or its copy in cart'
);
SELECT is(
    (SELECT string_agg(c.id || ':' || c.status, ',' ORDER BY c.id) FROM 個別資料 AS c WHERE c.体現形_id IN (38102, 38121)),
    '39102:want,39121:in cart',
    'An issue already listed: its copies are unchanged, and no copy is added'
);
SELECT is(
    ARRAY[
        pg_temp.error_of($$SELECT want_magazine_issue('4912029930175')$$),
        pg_temp.error_of($$SELECT want_magazine_issue('4912099710165')$$)
    ],
    ARRAY['22023: not_numbered_by_date', '22023: unknown_magazine'],
    'want_magazine_issue refuses A 通巻 magazine''s issue (Kiss) and Unknown magazine, as ensure_magazine_issue does'
);

-- An issue whose only copy is damaged gets a new want: the copies that stop
-- a want are apply_add's tracked set, not NOT is_owned (controller ruling,
-- group 9 review). キャラット 2027年3月号, wanted, its copy damaged, wanted again.
SELECT want_magazine_issue('4912186330375');
UPDATE 個別資料 AS c SET status = 'damaged'
FROM 体現形 AS t
WHERE c.体現形_id = t.id AND t."書籍JANコード" = '4912186330375';
SELECT want_magazine_issue('4912186330375');
SELECT is(
    (
        SELECT string_agg(c.status || ':' || io.source, ',' ORDER BY c.copy_number)
        FROM 個別資料 AS c
        INNER JOIN 体現形 AS t ON c.体現形_id = t.id
        LEFT JOIN item_origin AS io ON c.id = io.個別資料_id
        WHERE t."書籍JANコード" = '4912186330375'
    ),
    'damaged:shop_issue,want:shop_issue',
    'An issue whose only copy is damaged: a want adds a want copy beside it (キャラット 2027年3月号)'
);

--
-- check_origin's shop_issue rule (D7; "Shop issue without a code refused")
--

SELECT throws_ok(
    $$SELECT pg_temp.at_commit($s$
        INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示) VALUES (38190, 38111, '冊子', 38001, '特装版');
        INSERT INTO release_origin (体現形_id, source, originated_at) VALUES (38190, 'shop_issue', now())
    $s$)$$,
    '23514',
    NULL,
    'Shop issue without a code refused: a shop_issue 体現形 with no 491 書籍JANコード is 23514 at commit'
);
SELECT throws_ok(
    $$SELECT pg_temp.at_commit($s$
        INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (39190, 38111, 'want');
        INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (39190, 'shop_issue', now())
    $s$)$$,
    '23514',
    NULL,
    'A shop_issue copy of a 体現形 with no 491 code is 23514 at commit'
);
SELECT lives_ok(
    $$SELECT pg_temp.at_commit($s$
        INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (39191, 38101, 'want');
        INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (39191, 'shop_issue', now())
    $s$)$$,
    'A shop_issue copy of a 体現形 with a 491 code commits'
);

--
-- record_purchase: jan lines (D8; catalog/purchases, "Lines that give a
-- magazine code"; catalog/provenance, "Buying an uncatalogued issue")
--

SELECT is(
    (SELECT count(*) FROM 巻 WHERE 表現形_id = 38020 AND 巻次 = '2027年1月号'),
    0::bigint,
    'Before the purchase, 百合姫 2027年1月号 has no row'
);
SELECT pg_temp.as_authenticated($$SELECT pg_temp.buy('[
    {"jan": "4912137390175", "price": 750},
    {"jan": "4912186330467", "price": 680},
    {"jan": "4912137390465", "price": 750},
    {"jan": "4912137391165", "price": 750},
    {"jan": "4912186330276", "price": 750}
]')$$);
SELECT is(
    pg_temp.bought((SELECT id FROM 購入 WHERE 小売店_id = 38090), 1),
    (
        SELECT row(t.id, '2027年1月号', '4912137390175', 'shop_issue', 'purchased', 'checkout', 'no_copy_to_attach')::text
        FROM 体現形 AS t INNER JOIN 巻 AS k ON t.巻_id = k.id
        WHERE k.表現形_id = 38020 AND k.巻次 = '2027年1月号'
    ),
    'An uncatalogued issue bought by its code: 2027年1月号 created (origin shop_issue) with the code, its one copy purchased (origin checkout, no_copy_to_attach)'
);
SELECT is(
    ARRAY[
        pg_temp.bought((SELECT id FROM 購入 WHERE 小売店_id = 38090), 2),
        pg_temp.bought((SELECT id FROM 購入 WHERE 小売店_id = 38090), 3),
        pg_temp.bought((SELECT id FROM 購入 WHERE 小売店_id = 38090), 4)
    ],
    ARRAY[
        '(38121,2026年4月号,4912186330467,manual,purchased,manual,"in cart")',
        '(38101,2026年4月号,4912137390465,manual,duplicate,shop_issue,want)',
        '(38107,2026年11月号,4912137391165,manual,purchased,checkout,no_copy_to_attach)'
    ],
    'A catalogued issue''s copy in cart is taken; an owned issue bought again takes its want copy as a duplicate; a catalogued issue with no code is given the line''s code and a new copy'
);
SELECT is(
    pg_temp.bought((SELECT id FROM 購入 WHERE 小売店_id = 38090), 5),
    (
        SELECT row(t.id, '2027年2月号', '4912186330276', 'shop_issue', 'purchased', 'shop_issue', 'want')::text
        FROM 体現形 AS t INNER JOIN 巻 AS k ON t.巻_id = k.id
        WHERE k.表現形_id = 38022 AND k.巻次 = '2027年2月号'
    ),
    'A wanted issue bought by its code: the want copy want_magazine_issue made (キャラット 2027年2月号) is purchased by the line'
);
SELECT is(
    ARRAY[
        pg_temp.error_of($$SELECT pg_temp.buy('[{"jan": "4912137390465", "price": 1}, {"jan": "4910137390348", "price": 1}]', 'R')$$),
        pg_temp.error_of($$SELECT pg_temp.buy('[{"jan": "4912099710165", "price": 1}]', 'R')$$),
        pg_temp.error_of($$SELECT pg_temp.buy('[{"jan": "4912029930175", "price": 1}]', 'R')$$),
        pg_temp.error_of($$SELECT pg_temp.buy('[{"jan": "4919137391253", "price": 1}]', 'R')$$),
        pg_temp.error_of($$SELECT pg_temp.buy('[{"jan": "1920079006002", "price": 1}]', 'R')$$),
        pg_temp.error_of($$SELECT pg_temp.buy('[{"jan": "4912137390663", "price": 1}]', 'R')$$),
        pg_temp.error_of($$SELECT pg_temp.buy('[{"jan": "4912123470560", "price": 1}]', 'R')$$)
    ],
    ARRAY[
        '22023: not_placeable line=2', '22023: not_placeable line=1', '22023: not_placeable line=1',
        '22023: invalid_code line=1', '22023: price_barcode', '22023: not_placeable line=1',
        '22023: not_placeable line=1'
    ],
    'Refused, naming the line: Issues sharing a code, Unknown magazine code, a 通巻 magazine''s issue, Bad check digit, a 192 code, a 巻 whose 体現形 holds another code, a magazine with no 体現形 to copy a 出版社 from'
);
SELECT is(
    (SELECT count(*) FROM 購入 WHERE 小売店_id = 38090) + (SELECT count(*) FROM shop_add WHERE isbn LIKE '491%'),
    1::bigint,
    'The refusals leave no 購入 and queue no add: only purchase P is recorded'
);

--
-- The snapshot views (D9)
--

SELECT is(
    (
        SELECT array_agg(row(h.体現形_id, h."書籍JANコード", h.issue_year, h.著作_id, h.item_statuses)::text ORDER BY h.体現形_id)
        FROM isbn_holding AS h WHERE h.体現形_id IN (38101, 38104)
    ),
    ARRAY[
        '(38101,4912137390465,2026,38010,"{purchased,duplicate}")',
        '(38104,4910137390652,2015,38010,{})'
    ],
    'isbn_holding carries 書籍JANコード, issue_year and 著作_id, and keeps a catalogued issue with no copy'
);
SELECT is(
    (SELECT "書籍JANコード" FROM shop_copy WHERE 個別資料_id = 39102),
    '4912137390564',
    'shop_copy carries 書籍JANコード, so a wanted issue''s card is found by its code'
);
SELECT is(
    (SELECT array_agg(row(m.著作_id, m.著作の優先タイトル, m.雑誌コード, m.numbered_by_date)::text ORDER BY m.著作_id) FROM shop_magazine AS m),
    ARRAY[
        '(38010,コミック百合姫,13739,t)', '(38011,Kiss,02993,f)', '(38012,まんがタイムきららキャラット,18633,t)',
        '(38013,月刊テスト誌,12347,t)'
    ],
    'shop_magazine: one row per magazine with a 雑誌コード'
);

--
-- Grants (D2, D4): the owner reads and writes; anon and the worker nothing
--

SELECT is(
    (
        SELECT count(*) FROM unnest(ARRAY['anon', 'discovery_worker']) AS r (name)
        CROSS JOIN unnest(ARRAY[
            'read_magazine_code(text, date)', 'magazine_issue(体現形)', 'numbered_by_date(magazine_details)',
            'magazine_code_lookup(text)', 'ensure_magazine_issue(text)', 'want_magazine_issue(text)'
        ]) AS f (sig)
        WHERE has_function_privilege(r.name, f.sig, 'EXECUTE')
    ) + (
        SELECT count(*) FROM unnest(ARRAY['anon', 'discovery_worker']) AS r (name)
        CROSS JOIN unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']) AS p (priv)
        CROSS JOIN unnest(ARRAY['著作_雑誌コード', 'shop_magazine']) AS v (name)
        WHERE has_table_privilege(r.name, v.name, p.priv)
    ) + (
        SELECT count(*) FROM unnest(ARRAY['INSERT', 'UPDATE', 'DELETE']) AS p (priv)
        WHERE has_table_privilege('authenticated', 'shop_magazine', p.priv)
    ) + (
        SELECT count(*) WHERE NOT has_table_privilege('authenticated', 'shop_magazine', 'SELECT')
    ) + (
        SELECT count(*) FROM unnest(ARRAY[
            'read_magazine_code(text, date)', 'magazine_issue(体現形)', 'numbered_by_date(magazine_details)',
            'magazine_code_lookup(text)', 'ensure_magazine_issue(text)', 'want_magazine_issue(text)'
        ]) AS f (sig)
        WHERE NOT has_function_privilege('authenticated', f.sig, 'EXECUTE')
    ) + (
        SELECT count(*) FROM unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']) AS p (priv)
        WHERE NOT has_table_privilege('authenticated', '著作_雑誌コード', p.priv)
    ) + (
        SELECT count(*) FROM unnest(ARRAY['anon', 'authenticated', 'discovery_worker']) AS r (name)
        WHERE has_function_privilege(r.name, 'check_jan_codes()', 'EXECUTE')
    ),
    0::bigint,
    'Grants: authenticated runs the new functions, writes 著作_雑誌コード and reads shop_magazine; anon and discovery_worker get nothing; no API role runs the guard'
);

SELECT * FROM finish();
ROLLBACK;
