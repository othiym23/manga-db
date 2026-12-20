BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(46);

-- The derived totals, a purchase's label, the why-bought views and what a
-- discount program saved (migration 20261219000300; change receipt-details,
-- design D2, D4, D5, D7, D8, D11; spec catalog/purchases, catalog/volume-drafts),
-- and the app's line view (migration 20261221000500; change
-- shop-purchase-list, design D2).
-- check_purchase_line and check_origin run from deferred constraint triggers:
-- pg_temp.at_commit fires them as a commit would.

-- Runs a statement as role r with the given JWT claims, as PostgREST would.
CREATE FUNCTION pg_temp.as_role(r text, claims text, statement text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM set_config('request.jwt.claims', claims, true);
    EXECUTE format('SET LOCAL ROLE %I', r);
    EXECUTE statement;
    RESET ROLE;
END;
$$;

-- Runs a statement and returns "SQLSTATE | message" of the error it raises,
-- or 'ok'.
CREATE FUNCTION pg_temp.err(statement text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v_message text;
    v_state text;
BEGIN
    EXECUTE statement;
    RETURN 'ok';
EXCEPTION
    WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS v_message = MESSAGE_TEXT, v_state = RETURNED_SQLSTATE;
        RETURN v_state || ' | ' || v_message;
END;
$$;

CREATE FUNCTION pg_temp.at_commit(statements text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    EXECUTE statements;
    SET CONSTRAINTS purchase_line_check, origin_check IMMEDIATE;
    SET CONSTRAINTS purchase_line_check, origin_check DEFERRED;
END;
$$;

-- Purchases by name; a line by its purchase's name and line number, and its
-- add.
CREATE TEMP TABLE r (k text PRIMARY KEY, v integer);

CREATE FUNCTION pg_temp.line(purchase text, n integer)
RETURNS integer
LANGUAGE sql
AS $$
    SELECT l.id FROM purchase_line AS l
    WHERE l.購入_id = (SELECT r.v FROM r WHERE r.k = purchase) AND l.line_number = n
$$;

CREATE FUNCTION pg_temp.add_of(purchase text, n integer)
RETURNS integer
LANGUAGE sql
AS $$
    SELECT a.shop_add_id FROM shop_add_purchase AS a WHERE a.purchase_line_id = pg_temp.line(purchase, n)
$$;

-- Fixtures. 著作 35010 is 連載中 (followed: a ja 表現形 with 体現形), 35011
-- 完結. 体現形, with their copies and origins:
--   35040 (K0, 35010): want 35100, airtable_load      receipt A line 1
--   35041 (K1, 35011): want 35101, airtable_load      receipt A line 2
--   35042 (K2, 35010): pending 35102, discovery 12-15 receipt A line 3
--   35043 (K3, 35010): pending 35103, discovery 12-15 receipt B line 1
--   35044 (K4, 35010): pending 35104, discovery 12-17 bought 12-18
--   35045 (K5, 35010): want 35105, discovery 12-01    bought 12-10
--   35046 (K6, 35010): want 35106, airtable_load      bought 12-20
--   35047 (K7, 35010): want 35107, airtable_load      two lines of one ISBN
--   35048 (K8, 35010): shelved 35108, airtable_load   a 複本 of an owned volume
--   35049 (35010): shelved 35109 and in cart 35110    the carted copy, a 複本
--   35050 (35011): purchased 35111, airtable_load     a past receipt of 2019
--   35051 (35010): want 35112, no origin
--   35052 (35010): want 35113, manual                 the bag receipt's book
--   35053 (35010): purchased 35114, manual            a line with no prior fact
-- U0 to U10 and the 979-8 ISBN belong to no 体現形. Discovery's earliest run
-- started 2026-12-16 03:30 JST.
INSERT INTO 出版社 (id, native_name, english_name) VALUES (35000, '小学館', 'Shogakukan');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント, 連載状況) VALUES
(35010, '購入事実・連載中', '購入事実・連載中', '連載中'),
(35011, '購入事実・完結', '購入事実・完結', '完結');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(35020, 35010, 'ja', true, '購入事実・連載中. ja'),
(35021, 35011, 'ja', true, '購入事実・完結. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (35020, '単行本'), (35021, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次)
SELECT 35040 + n, CASE WHEN n IN (1, 10) THEN 35021 ELSE 35020 END, '単行本'::edition_type, (n + 1)::text
FROM generate_series(0, 13) AS n;
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示)
SELECT 35040 + g.n, 35040 + g.n, '冊子', k.isbn, 35000, '通常版'
FROM generate_series(0, 13) AS g (n)
LEFT JOIN (VALUES
    (0, '9784093500005'), (1, '9784093500012'), (2, '9784093500029'), (3, '9784093500036'),
    (4, '9784093500043'), (5, '9784093500050'), (6, '9784093500067'), (7, '9784093500074'),
    (8, '9784093500081')
) AS k (n, isbn) ON k.n = g.n;
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(35100, 35040, 'want'),
(35101, 35041, 'want'),
(35102, 35042, 'pending'),
(35103, 35043, 'pending'),
(35104, 35044, 'pending'),
(35105, 35045, 'want'),
(35106, 35046, 'want'),
(35107, 35047, 'want'),
(35108, 35048, 'shelved'),
(35109, 35049, 'shelved'),
(35110, 35049, 'in cart'),
(35111, 35050, 'purchased'),
(35112, 35051, 'want'),
(35113, 35052, 'want'),
(35114, 35053, 'purchased');
INSERT INTO release_origin (体現形_id, source, originated_at) VALUES
(35040, 'airtable_load', '2025-06-01 12:00+09'),
(35041, 'airtable_load', '2025-06-01 12:00+09'),
(35042, 'discovery', '2026-12-15 03:40+09'),
(35043, 'discovery', '2026-12-15 03:40+09'),
(35044, 'discovery', '2026-12-17 03:40+09'),
(35045, 'discovery', '2026-12-01 03:40+09'),
(35046, 'airtable_load', '2025-06-01 12:00+09'),
(35047, 'airtable_load', '2025-06-01 12:00+09'),
(35048, 'airtable_load', '2025-06-01 12:00+09'),
(35050, 'airtable_load', '2019-01-01 12:00+09');
INSERT INTO release_origin_airtable (体現形_id, source_table, airtable_record)
SELECT o.体現形_id, '紙単行本', 'rec' || lpad(o.体現形_id::text, 14, '0')
FROM release_origin AS o
WHERE o.体現形_id BETWEEN 35040 AND 35053 AND o.source = 'airtable_load';
INSERT INTO 小売店 (id, english_name, country) VALUES (35090, 'Kinokuniya SF', 'us');
INSERT INTO 小売店 (id, english_name, japanese_name, country)
VALUES (35091, 'Kinokuniya Shinjuku Main Store', '紀伊國屋書店 新宿本店', 'jp');
INSERT INTO discount_program (id, name) VALUES (35095, 'Kinokuniya member');
INSERT INTO discount_program_store (discount_program_id, 小売店_id) VALUES (35095, 35090);
INSERT INTO discount_program_fee (discount_program_id, period_start, period_end, currency, amount)
VALUES (35095, '2026-01-01', '2026-12-31', 'usd', 20.00);
INSERT INTO ndl_run (client, started_at, options) VALUES ('discover', '2026-12-16 03:30+09', '{}');
-- Every other fixture row gets a manual origin, as at a commit; then 35051
-- loses its, like a row from before origins the backfill could not
-- attribute.
SELECT pg_temp.at_commit('SELECT 1');
DELETE FROM release_origin WHERE 体現形_id = 35051;

-- Receipts A (2026-12-11 12:20 PST) and B (2026-12-04 13:00 PST), recorded
-- now: 2 want lines, 2 pending lines and 11 unknown ISBNs. A is made
-- under the member program (discount-plan D1).
INSERT INTO r
SELECT 'A', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000001', 小売店_id => 35090,
    purchased_at => '2026-12-11 20:20+00', currency => 'usd',
    lines => '[
        {"isbn": "9784093500005", "price": 13.99, "discounts": [{"amount": 1.40}]},
        {"isbn": "9784093500012", "price": 26.99, "discounts": [{"amount": 2.70}]},
        {"isbn": "9784093500029", "price": 11.99, "discounts": [{"amount": 1.20}]},
        {"isbn": "9784093510004", "price": 13.99, "discounts": [{"amount": 1.40}]},
        {"isbn": "9798888430019", "price": 22.99, "discounts": [{"amount": 2.30}]}
    ]',
    total => 87.93, taxes => '[{"rate": 8.625, "tax": 6.98}]', prices_exclude_tax => true,
    discount_program_id => 35095
);
INSERT INTO r
SELECT 'B', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000002', 小売店_id => 35090,
    purchased_at => '2026-12-04 21:00+00', currency => 'usd',
    lines => '[
        {"isbn": "9784093500036"}, {"isbn": "9784093510011"}, {"isbn": "9784093510028"},
        {"isbn": "9784093510035"}, {"isbn": "9784093510042"}, {"isbn": "9784093510059"},
        {"isbn": "9784093510066"}, {"isbn": "9784093510073"}, {"isbn": "9784093510080"},
        {"isbn": "9784093510097"}
    ]'
);
-- C: after discovery began, an unknown ISBN and an Airtable-origin want copy.
INSERT INTO r
SELECT 'C', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000003', 小売店_id => 35090,
    purchased_at => '2026-12-20 20:00+00', currency => 'usd',
    lines => '[{"isbn": "9784093510103"}, {"isbn": "9784093500067"}]'
);
INSERT INTO r
SELECT 'found_first', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000004', 小売店_id => 35091,
    purchased_at => '2026-12-18 12:00+09', currency => 'jpy', lines => '[{"isbn": "9784093500043"}]'
);
INSERT INTO r
SELECT 'listed_found_first', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000005', 小売店_id => 35091,
    purchased_at => '2026-12-10 12:00+09', currency => 'jpy', lines => '[{"isbn": "9784093500050"}]'
);
-- Two lines of K7 (want), K8 (only a shelved copy), and the carted copy of
-- 35049, which has a shelved one.
INSERT INTO r
SELECT 'further', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000006', 小売店_id => 35091,
    purchased_at => '2026-12-19 12:00+09', currency => 'jpy',
    lines => '[{"isbn": "9784093500074"}, {"isbn": "9784093500074"}, {"isbn": "9784093500081"}, {"個別資料_id": 35110}]'
);
INSERT INTO r
SELECT 'past_2019', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000007', 小売店_id => 35091,
    purchased_at => '2019-05-03 12:00+09', currency => 'jpy', lines => '[{"個別資料_id": 35111}]',
    past_receipt => true
);
INSERT INTO r
SELECT 'no_origin', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000008', 小売店_id => 35091,
    purchased_at => '2026-12-17 12:00+09', currency => 'jpy', lines => '[{"個別資料_id": 35112}]'
);
INSERT INTO r
SELECT 'bag', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000009', 小売店_id => 35091,
    purchased_at => '2026-12-17 13:00+09', currency => 'jpy',
    lines => '[{"個別資料_id": 35113, "price": 660}, {"uncatalogued": {"kind": "bag", "label": "レジ袋（中）"}, "price": 11}]'
);
-- The receipts of the derived totals, as uncatalogued lines at their sums.
INSERT INTO r
SELECT 'shosen', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000010', 小売店_id => 35091,
    purchased_at => '2025-12-25 17:03+09', currency => 'jpy',
    lines => '[{"uncatalogued": {"kind": "unknown", "label": "コミック"}, "price": 56815}]',
    taxes => '[{"rate": 10, "tax": 5165, "base": 56815, "base_includes_tax": true}, {"rate": 8, "tax": 0, "base": 0, "base_includes_tax": true}]'
);
INSERT INTO r
SELECT 'tsutaya', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000011', 小売店_id => 35091,
    purchased_at => '2025-12-26 21:54+09', currency => 'jpy',
    lines => '[{"uncatalogued": {"kind": "unknown", "label": "書"}, "price": 6017}]',
    total => 6017, taxes => '[{"rate": 10, "tax": 547, "base": 5470}]'
);
INSERT INTO r
SELECT 'shinjuku', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000012', 小売店_id => 35091,
    purchased_at => '2025-12-27 15:20+09', currency => 'jpy',
    lines => '[{"uncatalogued": {"kind": "unknown", "label": "ｺﾐｯｸ"}, "price": 6870}]',
    total => 7557, taxes => '[{"rate": 10, "tax": 687}]', prices_exclude_tax => true
);
INSERT INTO r
SELECT 'shibuya', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000013', 小売店_id => 35091,
    purchased_at => '2026-01-01 12:43+09', currency => 'jpy',
    lines => '[{"uncatalogued": {"kind": "goods", "label": "グッズ"}, "price": 14382}]',
    taxes => '[{"rate": 10, "tax": 1307, "base": 13075}]', tax_free => true
);
INSERT INTO r
SELECT 'shipping', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000014', 小売店_id => 35091,
    purchased_at => '2026-12-11 13:00+09', currency => 'jpy',
    lines => '[{"uncatalogued": {"kind": "unknown", "label": "コミック"}, "price": 3300}]', total => 3700
);
INSERT INTO r
SELECT 'duties', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000015', 小売店_id => 35091,
    purchased_at => '2026-11-02 12:00+09', currency => 'jpy',
    lines => '[{"uncatalogued": {"kind": "unknown", "label": "コミック"}, "price": 6000}]'
);
INSERT INTO r
SELECT 'no_price', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000016', 小売店_id => 35091,
    purchased_at => '2026-12-11 09:00+09', currency => 'jpy',
    lines => '[{"uncatalogued": {"kind": "unknown", "label": "コミック"}, "price": 660}, {"uncatalogued": {"kind": "unknown", "label": "コミック"}}]',
    total => 1000
);
INSERT INTO r
SELECT 'magazine', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000017', 小売店_id => 35090,
    purchased_at => '2026-12-05 20:00+00', currency => 'usd',
    lines => '[{"uncatalogued": {"kind": "magazine", "label": "JAPANESE MAGAZINE", "code": "4912186330177"}, "price": 8.99, "discounts": [{"amount": 0.90}]}]'
);
INSERT INTO r
SELECT 'outside', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000018', 小売店_id => 35091,
    purchased_at => '2026-12-12 12:00+09', currency => 'jpy',
    lines => '[{"uncatalogued": {"kind": "goods", "label": "グッズ"}, "price": 1000, "discounts": [{"amount": 100}]}]'
);
-- Shipping, duties and the settled amounts are entered in Studio.
UPDATE 購入 SET shipping = 500 WHERE id = (SELECT v FROM r WHERE k = 'shipping');
UPDATE 購入 SET shipping = 1500, duties = 900 WHERE id = (SELECT v FROM r WHERE k = 'duties');
UPDATE 購入 SET settled_amount = 48.37, settled_currency = 'usd' WHERE id = (SELECT v FROM r WHERE k = 'shinjuku');
UPDATE 購入 SET settled_amount = 87.93, settled_currency = 'usd' WHERE id = (SELECT v FROM r WHERE k = 'A');
UPDATE 購入 SET settled_amount = 6017, settled_currency = 'jpy' WHERE id = (SELECT v FROM r WHERE k = 'tsutaya');
SELECT pg_temp.at_commit('SELECT 1');

--
-- The derived totals (D4, D5)
--

SELECT results_eq(
    $$ SELECT derived_total(p), amount_paid(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'shosen') $$,
    $$ VALUES (56815::numeric, 56815::numeric) $$,
    'Tax-inclusive prices and base (書泉ブックタワー)'
);
SELECT results_eq(
    $$ SELECT derived_total(p), amount_paid(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'tsutaya') $$,
    $$ VALUES (6017::numeric, 6017::numeric) $$,
    'Tax-inclusive prices, tax-exclusive base (代官山 蔦屋書店)'
);
SELECT results_eq(
    $$ SELECT derived_total(p), amount_paid(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'shinjuku') $$,
    $$ VALUES (7557::numeric, 7557::numeric) $$,
    'Prices before tax (紀伊國屋書店 新宿本店)'
);
SELECT results_eq(
    $$ SELECT derived_total(p), amount_paid(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'shibuya') $$,
    $$ VALUES (14382::numeric, 13075::numeric) $$,
    'Tax-free sale (SHIBUYA TSUTAYA)'
);
SELECT results_eq(
    $$ SELECT derived_total(p), amount_paid(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'A') $$,
    $$ VALUES (87.93::numeric, 87.93::numeric) $$,
    'Dollar receipt with tax added'
);
SELECT results_eq(
    $$ SELECT l.price, net_price(l) FROM purchase_line AS l WHERE l.id = pg_temp.line('A', 1) $$,
    $$ VALUES (13.99::numeric, 12.59::numeric) $$,
    'Line with a member discount: net price 12.59'
);
SELECT results_eq(
    $$ SELECT derived_total(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'shipping') $$,
    $$ VALUES (3800::numeric) $$,
    'Shipping counts in the total'
);
SELECT results_eq(
    $$ SELECT derived_total(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'duties') $$,
    $$ VALUES (8400::numeric) $$,
    'Duties count in the total'
);
SELECT results_eq(
    $$ SELECT derived_total(p), amount_paid(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'no_price') $$,
    $$ VALUES (NULL::numeric, NULL::numeric) $$,
    'A line with no price'
);
SELECT results_eq(
    $$ SELECT derived_total(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'bag') $$,
    $$ VALUES (671::numeric) $$,
    'A bag on the receipt: derived total 671'
);
SELECT results_eq(
    $$ SELECT net_price(l), derived_total(p)
       FROM purchase_line AS l JOIN 購入 AS p ON p.id = l.購入_id
       WHERE p.id = (SELECT v FROM r WHERE k = 'magazine') $$,
    $$ VALUES (8.09::numeric, 8.09::numeric) $$,
    'A magazine by its code: net 8.09 in the total'
);

-- The effective rate (D2).
SELECT is(
    (SELECT effective_rate(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'shinjuku')),
    0.0064::numeric,
    'Yen receipt settled in dollars: effective rate 0.0064'
);
SELECT is(
    (SELECT effective_rate(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'A')),
    NULL,
    'Dollar receipt settled in dollars'
);
SELECT is(
    (SELECT effective_rate(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'tsutaya')),
    NULL,
    'Yen receipt settled in yen'
);

--
-- Labels (D11)
--

SELECT is(
    (SELECT label(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'A')),
    '2026-12-11 12:20 Kinokuniya SF',
    'A San Francisco receipt'
);
SELECT is(
    (SELECT label(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'shinjuku')),
    '2025-12-27 15:20 Kinokuniya Shinjuku Main Store',
    'A Tokyo receipt'
);
-- By instant the Tokyo 13:00 comes before San Francisco's 12:20; by label,
-- each on its own clock, after it.
SELECT results_eq(
    $$ SELECT label, total, derived_total, total_differs FROM purchase_summary
       WHERE label LIKE '2026-12-11 %' ORDER BY label $$,
    $$ VALUES
        ('2026-12-11 09:00 Kinokuniya Shinjuku Main Store', 1000::numeric, NULL::numeric, false),
        ('2026-12-11 12:20 Kinokuniya SF', 87.93, 87.93, false),
        ('2026-12-11 13:00 Kinokuniya Shinjuku Main Store', 3700, 3800, true) $$,
    'The list in label order'
);
SELECT results_eq(
    $$ SELECT local_purchased_at, status::text, currency::text, amount_paid, tax, discounts, settled_amount,
           settled_currency::text, effective_rate, line_count, unpriced_line_count
       FROM purchase_summary WHERE id IN (SELECT v FROM r WHERE k IN ('A', 'no_price')) ORDER BY label $$,
    $$ VALUES
        ('2026-12-11 09:00'::timestamp, 'in luggage', 'jpy', NULL::numeric, NULL::numeric, 0::numeric, NULL::numeric, NULL, NULL::numeric, 2, 1),
        ('2026-12-11 12:20', 'in luggage', 'usd', 87.93, 6.98, 9.00, 87.93, 'usd', NULL, 5, 0) $$,
    'purchase_summary: time on the store''s clock, amount paid, tax, discounts, settled amount, rate and line counts'
);

--
-- Why each line was bought (D7, D8), before any add is processed
--

SELECT results_eq(
    $$ SELECT CASE WHEN w.購入_id = (SELECT v FROM r WHERE k = 'A') THEN 'A' ELSE 'B' END, w.line_number,
           w.listing::text, w.work::text, w.work_recorded_at = now(), w.discovery::text,
           EXISTS (SELECT 1 FROM purchase_line_unresolved AS u WHERE u.purchase_line_id = w.purchase_line_id)
       FROM purchase_line_why AS w
       WHERE w.購入_id IN (SELECT v FROM r WHERE k IN ('A', 'B'))
       ORDER BY 1, 2 $$,
    $$ VALUES
        ('A', 1, 'on_list', 'followed_series', true, NULL, false),
        ('A', 2, 'on_list', 'collected_work', true, NULL, false),
        ('A', 3, 'not_on_list', 'followed_series', true, 'not_found_before_purchase', false),
        ('A', 4, 'not_on_list', NULL, NULL, NULL, true),
        ('A', 5, 'not_on_list', NULL, NULL, NULL, true),
        ('B', 1, 'not_on_list', 'followed_series', true, 'not_found_before_purchase', false),
        ('B', 2, 'not_on_list', NULL, NULL, NULL, true),
        ('B', 3, 'not_on_list', NULL, NULL, NULL, true),
        ('B', 4, 'not_on_list', NULL, NULL, NULL, true),
        ('B', 5, 'not_on_list', NULL, NULL, NULL, true),
        ('B', 6, 'not_on_list', NULL, NULL, NULL, true),
        ('B', 7, 'not_on_list', NULL, NULL, NULL, true),
        ('B', 8, 'not_on_list', NULL, NULL, NULL, true),
        ('B', 9, 'not_on_list', NULL, NULL, NULL, true),
        ('B', 10, 'not_on_list', NULL, NULL, NULL, true) $$,
    'The two dollar receipts'
);
SELECT results_eq(
    $$ SELECT listing::text, discovery::text FROM purchase_line_why
       WHERE 購入_id = (SELECT v FROM r WHERE k = 'found_first') $$,
    $$ VALUES ('not_on_list', 'found_before_purchase') $$,
    'A discovered copy bought after it was found'
);
SELECT results_eq(
    $$ SELECT listing::text, discovery::text FROM purchase_line_why
       WHERE 購入_id = (SELECT v FROM r WHERE k = 'listed_found_first') $$,
    $$ VALUES ('on_list', 'found_before_purchase') $$,
    'A listed copy discovery found first'
);
SELECT results_eq(
    $$ SELECT listing::text, discovery::text, release_source::text FROM purchase_line_why
       WHERE purchase_line_id = pg_temp.line('A', 1) $$,
    $$ VALUES ('on_list', NULL, 'airtable_load') $$,
    'A listed copy the owner entered'
);
SELECT results_eq(
    $$ SELECT work::text, discovery::text, release_source::text FROM purchase_line_why
       WHERE 購入_id = (SELECT v FROM r WHERE k = 'past_2019') $$,
    $$ VALUES ('collected_work', NULL, 'airtable_load') $$,
    'An Airtable-origin volume bought in 2019'
);
SELECT results_eq(
    $$ SELECT listing::text, discovery::text, release_source::text FROM purchase_line_why
       WHERE purchase_line_id = pg_temp.line('C', 2) $$,
    $$ VALUES ('on_list', NULL, 'airtable_load') $$,
    'An Airtable-origin want copy bought after discovery began'
);
SELECT results_eq(
    $$ SELECT listing::text, discovery::text FROM purchase_line_why WHERE purchase_line_id = pg_temp.line('C', 1) $$,
    $$ VALUES ('not_on_list', 'not_found_before_purchase') $$,
    'An unknown ISBN bought after discovery began'
);
SELECT results_eq(
    $$ SELECT listing::text, discovery::text FROM purchase_line_why WHERE purchase_line_id = pg_temp.line('B', 2) $$,
    $$ VALUES ('not_on_list', NULL) $$,
    'An unknown ISBN bought before discovery began'
);
SELECT results_eq(
    $$ SELECT listing::text, discovery::text, release_source::text FROM purchase_line_why
       WHERE 購入_id = (SELECT v FROM r WHERE k = 'no_origin') $$,
    $$ VALUES ('on_list', NULL, NULL) $$,
    'A volume with no known origin'
);
SELECT results_eq(
    $$ SELECT 'why', line_number FROM purchase_line_why WHERE 購入_id = (SELECT v FROM r WHERE k = 'bag')
       UNION ALL
       SELECT 'listing', l.line_number FROM purchase_line_listing AS f JOIN purchase_line AS l ON l.id = f.purchase_line_id
       WHERE f.購入_id = (SELECT v FROM r WHERE k = 'bag')
       UNION ALL
       SELECT 'discovery', l.line_number FROM purchase_line_discovery AS f JOIN purchase_line AS l ON l.id = f.purchase_line_id
       WHERE f.購入_id = (SELECT v FROM r WHERE k = 'bag') $$,
    $$ VALUES ('why', 1), ('listing', 1) $$,
    'A bag is not covered'
);
-- The shelved-copy 複本 and the carted copy of an owned volume (D8), and two
-- lines of one ISBN whose first takes the want copy.
SELECT results_eq(
    $$ SELECT w.line_number, w.listing::text, c.status::text
       FROM purchase_line_why AS w JOIN 個別資料 AS c ON c.id = w.個別資料_id
       WHERE w.購入_id = (SELECT v FROM r WHERE k = 'further') ORDER BY w.line_number $$,
    $$ VALUES (1, 'on_list', 'purchased'), (2, 'not_on_list', 'duplicate'), (3, 'not_on_list', 'duplicate'),
              (4, 'on_list', 'duplicate') $$,
    'A further copy keeps its own facts'
);
SELECT results_eq(
    $$ SELECT work::text, listing::text, discovery::text FROM purchase_line_why
       WHERE 購入_id = (SELECT v FROM r WHERE k = 'past_2019') $$,
    $$ VALUES ('collected_work', NULL, NULL) $$,
    'A reconciled line: work, no listing, no discovery'
);
SELECT results_eq(
    $$ SELECT u.add_status, w.listing::text, w.work::text, w.discovery::text, u.label, u.小売店_id
       FROM purchase_line_unresolved AS u JOIN purchase_line_why AS w USING (purchase_line_id)
       WHERE u.purchase_line_id = pg_temp.line('C', 1) $$,
    $$ VALUES ('queued', 'not_on_list', NULL, 'not_found_before_purchase', '2026-12-20 12:00 Kinokuniya SF', 35090) $$,
    'A queued add has no work record'
);

-- A line written with no prior fact, as one carried over from before
-- purchases kept it.
INSERT INTO purchase_line (id, 購入_id, currency, line_number)
SELECT 35300, v, 'jpy', 2 FROM r WHERE k = 'no_origin';
INSERT INTO purchase_item (purchase_line_id, 個別資料_id) VALUES (35300, 35114);
SELECT pg_temp.at_commit('SELECT 1');
SELECT results_eq(
    $$ SELECT (SELECT count(*)::integer FROM purchase_line_listing WHERE purchase_line_id = 35300),
           (SELECT listing::text FROM purchase_line_why WHERE purchase_line_id = 35300) $$,
    $$ VALUES (0, NULL) $$,
    'A line from before the fact was kept: no listing row'
);

--
-- Adds kept and processed
--

SELECT keep_add(pg_temp.add_of('A', 5), 'not_found');
SELECT results_eq(
    $$ SELECT u.add_status, w.listing::text, w.work::text
       FROM purchase_line_unresolved AS u JOIN purchase_line_why AS w USING (purchase_line_id)
       WHERE u.purchase_line_id = pg_temp.line('A', 5) $$,
    $$ VALUES ('kept', 'not_on_list', NULL) $$,
    'A kept add awaits resolution'
);

-- From the receipts: one add to the 連載中 著作, one to the 完結 著作, one to
-- a 著作 the processor creates. And C's: discovery creates its 体現形 on
-- 2026-12-22, after the purchase, and the processor then finds it, so both
-- discovery rules give a row and the origin rule's is the one.
SELECT apply_add(pg_temp.add_of('A', 4), '{"著作_id": 35010, "巻次": "20", "出版社_id": 35000}');
SELECT apply_add(pg_temp.add_of('B', 2), '{"著作_id": 35011, "巻次": "20", "出版社_id": 35000}');
SELECT apply_add(pg_temp.add_of('B', 3), '{
    "著作_id": null, "title": "購入事実・新規", "著作_ap": "購入事実・新規", "表現形_ap": "購入事実・新規. ja",
    "巻次": "1", "出版社_id": 35000
}');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (35060, 35020, '単行本', '21');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示)
VALUES (35060, 35060, '冊子', '9784093510103', 35000, '通常版');
INSERT INTO release_origin (体現形_id, source, originated_at) VALUES (35060, 'discovery', '2026-12-22 03:40+09');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (35115, 35060, 'pending');
INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (35115, 'discovery', '2026-12-22 03:40+09');
SELECT apply_add(pg_temp.add_of('C', 1));
SELECT pg_temp.at_commit('SELECT 1');
SELECT results_eq(
    $$ SELECT w.listing::text, w.work::text, w.discovery::text, w.個別資料_id IS NOT NULL,
           EXISTS (SELECT 1 FROM purchase_line_unresolved AS u WHERE u.purchase_line_id = w.purchase_line_id)
       FROM purchase_line_why AS w
       JOIN (VALUES (1, pg_temp.line('A', 4)), (2, pg_temp.line('B', 2)), (3, pg_temp.line('B', 3)),
                    (4, pg_temp.line('C', 1))) AS o (n, line) ON o.line = w.purchase_line_id
       ORDER BY o.n $$,
    $$ VALUES
        ('not_on_list', 'followed_series', NULL, true, false),
        ('not_on_list', 'collected_work', NULL, true, false),
        ('not_on_list', 'new_work', NULL, true, false),
        ('not_on_list', 'followed_series', 'not_found_before_purchase', true, false) $$,
    'A processed add of each work kind'
);

UPDATE 著作 SET 連載状況 = '連載中' WHERE id = 35011;
SELECT results_eq(
    $$ SELECT w.work::text, (SELECT is_followed(t) FROM 著作 AS t WHERE t.id = 35011)
       FROM purchase_line_why AS w WHERE w.purchase_line_id = pg_temp.line('B', 2) $$,
    $$ VALUES ('collected_work', true) $$,
    'Collected work later followed'
);

--
-- Discount programs (D4)
--

SELECT results_eq(
    $$ SELECT year, currency::text, discounts, fees FROM discount_program_savings WHERE discount_program_id = 35095 $$,
    $$ VALUES (2026, 'usd', 9.00::numeric, 20.00::numeric) $$,
    'A year''s savings against the fee: 2026, usd, discounts 9.00, fees 20.00'
);
SELECT results_eq(
    $$ SELECT net_price(l), derived_total(p),
           (SELECT count(*)::integer FROM discount_program_savings AS s WHERE s.currency = 'jpy')
       FROM purchase_line AS l JOIN 購入 AS p ON p.id = l.購入_id
       WHERE p.id = (SELECT v FROM r WHERE k = 'outside') $$,
    $$ VALUES (900::numeric, 900::numeric, 0) $$,
    'Discount outside any program: counted in net_price, in no program''s row'
);
-- A year with a fee and no discounts still shows.
INSERT INTO discount_program_fee (discount_program_id, period_start, period_end, currency, amount)
VALUES (35095, '2027-01-01', '2027-12-31', 'usd', 20.00);
SELECT results_eq(
    $$ SELECT year, discounts, fees FROM discount_program_savings WHERE discount_program_id = 35095 ORDER BY year $$,
    $$ VALUES (2026, 9.00::numeric, 20.00::numeric), (2027, 0, 20.00) $$,
    'discount_program_savings: a year with fees and no discounts shows, with discounts 0'
);

--
-- A moved copy, bought (design D9 of release-pending-copies)
--

-- 巻 22 follows 巻 21, whose copy 35115 receipt C bought; discovery made 35116
-- after its release, and release_pending_copies() moves it to want before the
-- purchase. No other 体現形 here has a release date, so nothing else moves.
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (35061, 35020, '単行本', '22');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示, release_date)
VALUES (35061, 35061, '冊子', '9784093600019', 35000, '通常版', (now() AT TIME ZONE 'Asia/Tokyo')::date - 1);
INSERT INTO release_origin (体現形_id, source, originated_at) VALUES (35061, 'discovery', '2026-12-22 03:40+09');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (35116, 35061, 'pending');
INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (35116, 'discovery', '2026-12-22 03:40+09');
CREATE TEMP TABLE moved_350 AS SELECT * FROM release_pending_copies();
INSERT INTO r
SELECT 'moved', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000019', 小売店_id => 35091,
    purchased_at => '2026-12-21 12:00+09', currency => 'jpy', lines => '[{"isbn": "9784093600019"}]'
);
SELECT results_eq(
    $$ SELECT (SELECT status::text FROM moved_350 WHERE 個別資料_id = 35116), l.listing::text
       FROM purchase_line_listing AS l WHERE l.purchase_line_id = pg_temp.line('moved', 1) $$,
    $$ VALUES ('want', 'on_list') $$,
    'A moved copy, bought, was on the list'
);

--
-- The app's line view (shop-purchase-list D2)
--

-- One receipt with a copy bought from want, an unknown ISBN with a discount
-- (an add) and a bag. 巻 23 is the copy's.
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (35062, 35020, '単行本', '23');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示)
VALUES (35062, 35062, '冊子', '9784093600026', 35000, '通常版');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES (35117, 35062, 'want');
SELECT pg_temp.at_commit('SELECT 1');
INSERT INTO r
SELECT 'review', record_purchase(
    op_id => '35000000-0000-4000-8000-000000000020', 小売店_id => 35091,
    purchased_at => '2026-12-22 15:00+09', currency => 'jpy',
    lines => '[
        {"個別資料_id": 35117, "price": 748},
        {"isbn": "9784093510110", "price": 990, "discounts": [{"amount": 99}]},
        {"uncatalogued": {"kind": "bag", "label": "レジ袋（小）"}, "price": 5}
    ]'
);
SELECT pg_temp.at_commit('SELECT 1');
SELECT results_eq(
    $$ SELECT line_number, kind, title, 巻次 COLLATE "default", 出版社, price, discount, isbn, 個別資料_id,
           status::text, prior_status::text, quantity
       FROM shop_purchase_line WHERE 購入_id = (SELECT v FROM r WHERE k = 'review')
       ORDER BY line_number $$,
    $$ VALUES
        (1, 'copy', '購入事実・連載中', '23', '小学館', 748.00::numeric, 0::numeric, '9784093600026', 35117,
            'purchased', 'want', NULL::integer),
        (2, 'add', NULL, NULL, NULL, 990.00, 99.00, '9784093510110', NULL, NULL, NULL, NULL),
        (3, 'bag', 'レジ袋（小）', NULL, NULL, 5.00, 0, NULL, NULL, NULL, NULL, 1) $$,
    'shop_purchase_line: a copy with its title, 巻次, ISBN and statuses; an add with its discount; a bag'
);
SELECT is(
    (SELECT count(*) FROM shop_purchase_line),
    (SELECT count(*) FROM purchase_line),
    'shop_purchase_line: one row per purchase_line'
);

--
-- Grants
--

SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}', $q$
        SELECT (SELECT count(*) FROM purchase_line_listing) + (SELECT count(*) FROM purchase_line_discovery)
            + (SELECT count(*) FROM purchase_line_why) + (SELECT count(*) FROM purchase_line_unresolved)
            + (SELECT count(*) FROM purchase_summary) + (SELECT count(*) FROM discount_program_savings)
            + (SELECT count(*) FROM shop_purchase_line)
    $q$) $$),
    'ok',
    'authenticated reads the seven views, and the functions they call'
);
SELECT matches(
    pg_temp.err($$ SELECT pg_temp.as_role('anon', '{"role":"anon"}', 'SELECT count(*) FROM shop_purchase_line') $$),
    '^42501 ',
    'anon cannot read shop_purchase_line'
);
SELECT matches(
    pg_temp.err($$ SELECT pg_temp.as_role('anon', '{"role":"anon"}', 'SELECT count(*) FROM purchase_summary') $$),
    '^42501 ',
    'anon cannot read purchase_summary'
);
SELECT is(
    ARRAY(
        SELECT p.oid::regprocedure::text FROM pg_proc AS p
        WHERE p.proname IN ('net_price', 'tax', 'derived_total', 'amount_paid', 'local_purchased_at', 'label', 'discovery_began_at', 'effective_rate')
            AND p.pronamespace = 'public'::regnamespace
            AND NOT (has_function_privilege('service_role', p.oid, 'EXECUTE')
                AND NOT has_function_privilege('discovery_worker', p.oid, 'EXECUTE'))
    ),
    '{}'::text[],
    'the derived functions: service_role executes them, discovery_worker does not'
);

--
-- Last: the zone corrected moves the label
--

UPDATE 小売店 SET time_zone = 'America/New_York' WHERE id = 35090;
SELECT is(
    (SELECT label(p) FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'A')),
    '2026-12-11 15:20 Kinokuniya SF',
    'The zone corrected'
);

SELECT * FROM finish();
ROLLBACK;
