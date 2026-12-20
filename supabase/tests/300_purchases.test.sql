BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(182);

-- record_purchase, the receipt's amounts, lines and stores, and the add queue
-- (migrations 20261215000100 and 20261219000200; changes shopping-pwa and
-- receipt-details; specs catalog/purchases and catalog/volume-drafts).
-- check_purchase_line and check_origin run from deferred constraint triggers
-- (purchase_line_check, origin_check): pg_temp.at_commit runs statements and
-- then fires them, as a commit would, so a write refused only at commit can be
-- tested.

-- postgres holds ADMIN on discovery_worker but not SET (see 060); granted
-- here, rolled back with the file.
GRANT discovery_worker TO postgres WITH INHERIT FALSE, SET TRUE;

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

-- Runs a statement and returns "SQLSTATE DETAIL | message" of the error it
-- raises, or 'ok'. The failed statement's writes are rolled back.
CREATE FUNCTION pg_temp.err(statement text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v_detail text;
    v_message text;
    v_state text;
BEGIN
    EXECUTE statement;
    RETURN 'ok';
EXCEPTION
    WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS
            v_detail = PG_EXCEPTION_DETAIL, v_message = MESSAGE_TEXT, v_state = RETURNED_SQLSTATE;
        RETURN v_state || ' ' || coalesce(v_detail, '') || ' | ' || v_message;
END;
$$;

-- Runs statements, then fires the pending purchase_line_check events as a
-- commit would, and defers the check again for the next case.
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

CREATE TEMP TABLE r (k text PRIMARY KEY, v integer);

-- Fixtures: stores, and 体現形 with ISBNs.
--   30040 (ISBN A): copies, in copy_number order, 30050 damaged, 30052 want,
--                   30051 want (so the lowest id is not the lowest number)
--   30041 (ISBN B): one damaged copy, 30053
--   30042 (ISBN F): one shelved copy, 30054
--   30200 + (copy - 30060), no ISBN: one 体現形 for each copy 30060 to 30084
--                   that the copy lines name, so no two are copies of one
--                   volume (D12)
--   30045 (ISBN G): one shelved copy, 30080 (a volume already owned)
--   30046 (ISBN H): one pending copy, 30081 (a discovered copy)
--   30047 (ISBN I): one pending copy, 30082, created 2026-12-15 (a late receipt)
-- and, for past receipts and duplicates (D12), 30140 to 30149 (ISBNs
-- 9784065310007 to …090, in order):
--   30140, 30141, 30142: one purchased copy each, 30150 to 30152, no line
--                   (30150 already dated 2025-12-01)
--   30143: one shelved copy, 30153, no line
--   30144: one queued copy, 30154
--   30145: one damaged copy, 30155
--   30146 (no ISBN): 30156 shelved and 30157 in cart
--   30147: one in cart copy, 30158 (bought, then reconciled late)
--   30148: one in cart copy, 30159 (left for the board)
--   30149: one in cart copy, 30160 (carted, and its ISBN scanned again)
--   30150 (ISBN 9784065310106): one in cart copy, 30161 (its ISBN scanned
--                   first, then the carted copy)
-- and 同人誌 30170 with a want copy, 30171.
-- ISBN C, D and U belong to no 体現形.
INSERT INTO 出版社 (id, native_name, english_name) VALUES (30000, '講談社', 'Kodansha');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (30010, '購入試験', '購入試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (30020, 30010, 'ja', true, '購入試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (30020, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(30030, 30020, '単行本', '1'),
(30031, 30020, '単行本', '2'),
(30032, 30020, '単行本', '3'),
(30035, 30020, '単行本', '5'),
(30036, 30020, '単行本', '6'),
(30037, 30020, '単行本', '7');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次)
SELECT 30130 + n, 30020, '単行本'::edition_type, (8 + n)::text FROM generate_series(0, 10) AS n
UNION ALL
SELECT 30200 + n, 30020, '単行本', (100 + n)::text FROM generate_series(0, 24) AS n;
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示) VALUES
(30040, 30030, '冊子', '9784065300008', 30000, '通常版'),
(30041, 30031, '冊子', '9784065301005', 30000, '通常版'),
(30042, 30032, '冊子', '9784065304006', 30000, '通常版'),
(30045, 30035, '冊子', '9784065305003', 30000, '通常版'),
(30046, 30036, '冊子', '9784065306000', 30000, '通常版'),
(30047, 30037, '冊子', '9784065307007', 30000, '通常版');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示)
SELECT 30200 + n, 30200 + n, '冊子', NULL, 30000, '通常版' FROM generate_series(0, 24) AS n;
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示) VALUES
(30140, 30130, '冊子', '9784065310007', 30000, '通常版'),
(30141, 30131, '冊子', '9784065310014', 30000, '通常版'),
(30142, 30132, '冊子', '9784065310021', 30000, '通常版'),
(30143, 30133, '冊子', '9784065310038', 30000, '通常版'),
(30144, 30134, '冊子', '9784065310045', 30000, '通常版'),
(30145, 30135, '冊子', '9784065310052', 30000, '通常版'),
(30146, 30136, '冊子', NULL, 30000, '通常版'),
(30147, 30137, '冊子', '9784065310076', 30000, '通常版'),
(30148, 30138, '冊子', '9784065310083', 30000, '通常版'),
(30149, 30139, '冊子', '9784065310090', 30000, '通常版'),
(30150, 30140, '冊子', '9784065310106', 30000, '通常版');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(30050, 30040, 'damaged'),
(30052, 30040, 'want'),
(30051, 30040, 'want'),
(30053, 30041, 'damaged'),
(30054, 30042, 'shelved'),
(30060, 30200, 'in cart'),
(30061, 30201, 'in cart'),
(30062, 30202, 'in cart'),
(30063, 30203, 'purchased'),
(30064, 30204, 'in cart'),
(30065, 30205, 'want'),
(30066, 30206, 'in cart'),
(30067, 30207, 'queued'),
(30068, 30208, 'queued'),
(30069, 30209, 'queued'),
(30070, 30210, 'want'),
(30071, 30211, 'want'),
(30072, 30212, 'want'),
(30073, 30213, 'want'),
(30074, 30214, 'want'),
(30075, 30215, 'want'),
(30076, 30216, 'want'),
(30077, 30217, 'want'),
(30078, 30218, 'want'),
(30079, 30219, 'want'),
(30083, 30223, 'want'),
(30084, 30224, 'want'),
(30080, 30045, 'shelved'),
(30081, 30046, 'pending');
INSERT INTO 個別資料 (id, 体現形_id, status, created_at) VALUES
(30082, 30047, 'pending', '2026-12-15 10:00+09');
INSERT INTO 個別資料 (id, 体現形_id, status, purchase_date) VALUES
(30150, 30140, 'purchased', '2025-12-01 10:00+09'),
(30151, 30141, 'purchased', NULL),
(30152, 30142, 'purchased', NULL),
(30153, 30143, 'shelved', NULL),
(30154, 30144, 'queued', NULL),
(30155, 30145, 'damaged', NULL),
(30156, 30146, 'shelved', NULL),
(30157, 30146, 'in cart', NULL),
(30158, 30147, 'in cart', NULL),
(30159, 30148, 'in cart', NULL),
(30160, 30149, 'in cart', NULL),
(30161, 30150, 'in cart', NULL);
INSERT INTO 同人誌 (id, title, 典拠形アクセス・ポイント, 成人指定)
VALUES (30170, '購入試験の同人誌', '購入試験. 購入試験の同人誌', '指定なし');
INSERT INTO 個別資料 (id, 同人誌_id, status) VALUES (30171, 30170, 'want');
INSERT INTO 小売店 (id, english_name) VALUES (30090, '試験書店');
INSERT INTO 小売店 (id, english_name, country) VALUES (30091, 'Kinokuniya SF', 'us');
INSERT INTO 小売店 (id, english_name, country) VALUES (30093, 'Kinokuniya San Jose', 'us');
INSERT INTO discount_program (id, name) VALUES (30095, 'Kinokuniya Rewards'), (30096, 'Book Club');
INSERT INTO discount_program_store (discount_program_id, 小売店_id) VALUES (30095, 30091);
-- The fixtures have no origin written: manual from here, as at a commit.
SELECT pg_temp.at_commit('SELECT 1');

--
-- The receipt's amounts
--

SELECT is(
    ARRAY(
        SELECT c.column_name::text FROM information_schema.columns AS c
        WHERE c.table_schema = 'public' AND c.table_name = '購入'
            AND c.column_name IN (
                'currency', 'total', 'shipping', 'duties', 'settled_amount', 'settled_currency',
                'prices_exclude_tax', 'tax_free', 'total_jpy', 'total_usd', 'tax_jpy', 'shipping_jpy', 'fees_jpy'
            )
        ORDER BY c.column_name
    ),
    ARRAY[
        'currency', 'duties', 'prices_exclude_tax', 'settled_amount', 'settled_currency', 'shipping',
        'tax_free', 'total'
    ],
    '購入 amounts: one currency and amounts in it; the _jpy and _usd columns are gone'
);

INSERT INTO r
SELECT 'bare', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000001', 小売店_id => 30090,
    purchased_at => '2026-12-20 09:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30065}]'
);
SELECT isnt((SELECT v FROM r WHERE k = 'bare'), NULL, 'purchase amounts optional: a call with no prices, total or tax returns an id');
SELECT is(
    (SELECT count(*)::integer FROM 購入 AS p
     WHERE p.id = (SELECT v FROM r WHERE k = 'bare') AND p.total IS NULL AND p.currency = 'jpy'
        AND NOT EXISTS (SELECT 1 FROM purchase_tax AS t WHERE t.購入_id = p.id)),
    1,
    'purchase amounts optional: the 購入 is jpy with total NULL and no tax row'
);
SELECT throws_ok(
    format(
        $$ INSERT INTO purchase_tax (購入_id, rate, currency, tax) VALUES (%s, 10, 'jpy', -1) $$,
        (SELECT v FROM r WHERE k = 'bare')
    ),
    '23514', NULL, 'negative tax rejected: INSERT'
);
SELECT throws_ok(
    $$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000002', 小売店_id => 30090, purchased_at => '2026-12-20 09:02+09', currency => 'jpy', lines => '[{"個別資料_id": 30060}]', taxes => '[{"rate": 10, "tax": -1}]') $$,
    '23514', NULL, 'negative tax rejected: record_purchase'
);
SELECT throws_ok(
    $$ INSERT INTO 購入 (小売店_id, purchased_at, currency, total) VALUES (30090, '2026-12-20 09:03+09', 'jpy', -1) $$,
    '23514', NULL, 'negative total rejected'
);

-- Receipt A (Kinokuniya SF, 2026-12-11 12:20 PST): five lines, each with a
-- 10% member discount, the tax added at 8.625%, under the member program
-- (discount-plan D6: the program once, discounts as amounts).
INSERT INTO r
SELECT 'receipt_a', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000300', 小売店_id => 30091,
    purchased_at => '2026-12-11 20:20+00', currency => 'usd',
    lines => '[
        {"個別資料_id": 30075, "price": 13.99, "discounts": [{"amount": 1.40}]},
        {"個別資料_id": 30076, "price": 26.99, "discounts": [{"amount": 2.70}]},
        {"個別資料_id": 30077, "price": 11.99, "discounts": [{"amount": 1.20}]},
        {"個別資料_id": 30078, "price": 13.99, "discounts": [{"amount": 1.40}]},
        {"個別資料_id": 30079, "price": 22.99, "discounts": [{"amount": 2.30}]}
    ]',
    total => 87.93, taxes => '[{"rate": 8.625, "tax": 6.98}]', prices_exclude_tax => true,
    discount_program_id => 30095
);
SELECT results_eq(
    $$ SELECT p.currency::text, p.total, p.prices_exclude_tax, t.rate, t.currency::text, t.tax
       FROM 購入 AS p JOIN purchase_tax AS t ON t.購入_id = p.id
       WHERE p.id = (SELECT v FROM r WHERE k = 'receipt_a') $$,
    $$ VALUES ('usd', 87.93::numeric, true, 8.625::numeric, 'usd', 6.98::numeric) $$,
    'Dollar receipt with tax apart: currency usd, total 87.93, one tax row 6.98'
);
-- A tax row's rate as printed, or calculated by the board from the tax and
-- the lines (migration 20261221000300; receipt-details design D23). Receipt A
-- was sent in the earlier shape, with no rate_calculated: the rate is the
-- printed one.
SELECT is(
    (SELECT row(
         format_type(a.atttypid, a.atttypmod), a.attnotnull, pg_get_expr(d.adbin, d.adrelid),
         (SELECT t.rate_calculated FROM purchase_tax AS t WHERE t.購入_id = (SELECT v FROM r WHERE k = 'receipt_a')),
         (SELECT p.status FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'receipt_a'))
     )::text
     FROM pg_attribute AS a
     LEFT JOIN pg_attrdef AS d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
     WHERE a.attrelid = 'public.purchase_tax'::regclass AND a.attname = 'rate_calculated'),
    '(boolean,t,false,f,"in luggage")',
    'An old queued purchase still records: rate_calculated is boolean NOT NULL DEFAULT false, a tax sent without it is printed, and with no brought_home the 購入 is in luggage'
);
-- The worked example (owner, 2026-12-20): lines $11.99 - $1.20 and
-- $8.99 - $0.90, net $18.88; tax $1.63, total $20.51; no rate printed, so the
-- board sends 1.63 / 18.88 = 8.633%, calculated.
INSERT INTO r
SELECT 'tax_calculated', record_purchase(
    op_id => '30000000-0000-4000-8000-0000000003e0', 小売店_id => 30091,
    purchased_at => '2026-12-19 20:00+00', currency => 'usd',
    lines => '[
        {"uncatalogued": {"kind": "unknown", "label": "BOOK"}, "price": 11.99, "discounts": [{"amount": 1.20}]},
        {"uncatalogued": {"kind": "unknown", "label": "BOOK"}, "price": 8.99, "discounts": [{"amount": 0.90}]}
    ]',
    total => 20.51, taxes => '[{"rate": 8.633, "tax": 1.63, "rate_calculated": true}]',
    prices_exclude_tax => true
);
SELECT results_eq(
    $$ SELECT t.rate, t.tax, t.rate_calculated, derived_total(p)
       FROM 購入 AS p JOIN purchase_tax AS t ON t.購入_id = p.id
       WHERE p.id = (SELECT v FROM r WHERE k = 'tax_calculated') $$,
    $$ VALUES (8.633::numeric, 1.63::numeric, true, 20.51::numeric) $$,
    'Rate calculated and flagged: tax 1.63 on 18.88 is recorded at 8.633, rate_calculated, and the derived total is 20.51'
);
-- Where the books are now (owner, 2026-12-20, D24): the board sends
-- brought_home, true for a purchase made at home. The 購入 is brought home,
-- and a copy it makes still comes from checkout, not reconciliation. 30260
-- (ISBN 9784065312001) has no copy, so its line makes one.
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES (30260, 30020, '単行本', '200');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示)
VALUES (30260, 30260, '冊子', '9784065312001', 30000, '通常版');
INSERT INTO r
SELECT 'home', record_purchase(
    op_id => '30000000-0000-4000-8000-0000000003e1', 小売店_id => 30091,
    purchased_at => '2026-12-18 20:00+00', currency => 'usd',
    lines => '[{"isbn": "9784065312001", "price": 11.99}]', brought_home => true
);
SELECT is(
    (SELECT row(p.status, c.status, o.source)::text
     FROM 購入 AS p
     JOIN purchase_line AS l ON l.購入_id = p.id
     JOIN purchase_item AS i ON i.purchase_line_id = l.id
     JOIN 個別資料 AS c ON c.id = i.個別資料_id
     JOIN item_origin AS o ON o.個別資料_id = c.id
     WHERE p.id = (SELECT v FROM r WHERE k = 'home')),
    '("brought home",purchased,checkout)',
    'Recorded as home: brought_home gives a 購入 brought home, its new copy purchased with origin checkout'
);
-- brought_home given false wins over a past receipt's brought home (D24).
INSERT INTO r
SELECT 'past_in_luggage', record_purchase(
    op_id => '30000000-0000-4000-8000-0000000003e2', 小売店_id => 30090,
    purchased_at => '2026-12-08 15:00+09', currency => 'jpy', past_receipt => true,
    brought_home => false,
    lines => '[{"uncatalogued": {"kind": "bag", "label": "レジ袋"}, "price": 5}]'
);
SELECT is(
    (SELECT p.status::text FROM 購入 AS p WHERE p.id = (SELECT v FROM r WHERE k = 'past_in_luggage')),
    'in luggage',
    'brought_home false on a past receipt: the 購入 is in luggage'
);
SELECT results_eq(
    $$ SELECT count(*)::integer, sum(l.price), sum((SELECT sum(d.amount) FROM purchase_line_discount AS d WHERE d.purchase_line_id = l.id)),
           (SELECT p.total FROM 購入 AS p WHERE p.id = l.購入_id),
           (SELECT t.tax FROM purchase_tax AS t WHERE t.購入_id = l.購入_id)
       FROM purchase_line AS l WHERE l.購入_id = (SELECT v FROM r WHERE k = 'receipt_a')
       GROUP BY l.購入_id $$,
    $$ VALUES (5, 89.95::numeric, 9.00::numeric, 87.93::numeric, 6.98::numeric) $$,
    'Dollar receipt recorded: receipt A''s five lines sum to 89.95 and 9.00 in discounts; total 87.93, tax 6.98'
);
SELECT results_eq(
    $$ SELECT l.currency::text, l.price, d.position::integer, d.currency::text, d.amount, pp.discount_program_id
       FROM purchase_line AS l
       JOIN purchase_line_discount AS d ON d.purchase_line_id = l.id
       LEFT JOIN purchase_discount_program AS pp ON pp.購入_id = l.購入_id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'receipt_a') AND l.line_number = 1 $$,
    $$ VALUES ('usd', 13.99::numeric, 1, 'usd', 1.40::numeric, 30095) $$,
    'Line with a member discount: price 13.99, one discount 1.40, the purchase under its program'
);

--
-- One discount program per purchase (discount-plan D1, D2, D3, D6)
--

SELECT is(
    ARRAY[
        to_regclass('purchase_line_discount_program') IS NULL,
        NOT EXISTS (
            SELECT 1 FROM information_schema.columns AS c
            WHERE c.table_schema = 'public' AND c.table_name = 'purchase_line_discount' AND c.column_name = 'name'
        ),
        coalesce(obj_description(to_regclass('purchase_discount_program'), 'pg_class') ~ 'FD: 購入_id -> discount_program_id', false),
        coalesce(obj_description(to_regclass('discount_program_rate'), 'pg_class') ~ 'FD: discount_program_id -> rate', false),
        coalesce(obj_description(to_regclass('purchase_line_discount'), 'pg_class') ~ 'FD: id -> purchase_line_id, position, currency, amount\n', false)
    ],
    ARRAY[true, true, true, true, true],
    'discount-plan tables: the link table and the discount''s name are gone; the purchase''s program and the rate have their FD: lines'
);
SELECT is(
    ARRAY(
        SELECT format('%s(%s)', c.conrelid::regclass, array_to_string(ARRAY(
            SELECT a.attname FROM pg_attribute AS a WHERE a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey) ORDER BY a.attnum
        ), ','))
        FROM pg_constraint AS c
        WHERE c.contype = 'p' AND c.conrelid IN (to_regclass('purchase_discount_program'), to_regclass('discount_program_rate'))
        ORDER BY 1
    )
    || ARRAY(
        SELECT t.tgname::text FROM pg_trigger AS t
        WHERE t.tgrelid IN (to_regclass('purchase_discount_program'), to_regclass('discount_program_rate'))
            AND NOT t.tgisinternal
        ORDER BY 1
    ),
    ARRAY[
        'discount_program_rate(discount_program_id)', 'purchase_discount_program(購入_id)',
        'set_discount_program_rate_modified_at', 'set_purchase_discount_program_modified_at'
    ],
    'discount-plan tables: keyed by their owner (one program per purchase, one rate per program), with audit triggers'
);

-- A call queued by the earlier app: named discounts with their program, no
-- program for the purchase.
INSERT INTO r
SELECT 'old_named', record_purchase(
    op_id => '30000000-0000-4000-8000-0000000003d0', 小売店_id => 30091,
    purchased_at => '2026-12-04 20:00+00', currency => 'usd',
    lines => '[
        {"uncatalogued": {"kind": "magazine", "label": "NEWTYPE"}, "price": 8.99,
         "discounts": [{"amount": 0.90, "name": "PROM DISC. 10%", "program_id": 30095}]},
        {"uncatalogued": {"kind": "magazine", "label": "ANIMAGE"}, "price": 9.99,
         "discounts": [{"amount": 1.00, "name": "PROM DISC. 10%", "program_id": 30095}]}
    ]'
);
SELECT results_eq(
    $$ SELECT (SELECT pp.discount_program_id FROM purchase_discount_program AS pp WHERE pp.購入_id = r.v),
           (SELECT count(*)::integer FROM purchase_line_discount AS d
            JOIN purchase_line AS l ON l.id = d.purchase_line_id WHERE l.購入_id = r.v)
       FROM r WHERE r.k = 'old_named' $$,
    $$ VALUES (30095, 2) $$,
    'A purchase queued by the earlier app, with named discounts: under their program, both discounts, names ignored'
);
SELECT matches(
    pg_temp.err($$ SELECT record_purchase(
        op_id => '30000000-0000-4000-8000-0000000003d1', 小売店_id => 30091,
        purchased_at => '2026-12-04 20:01+00', currency => 'usd',
        lines => '[
            {"uncatalogued": {"kind": "magazine", "label": "NEWTYPE"}, "price": 8.99,
             "discounts": [{"amount": 0.90, "name": "PROM DISC. 10%", "program_id": 30095}]},
            {"uncatalogued": {"kind": "magazine", "label": "ANIMAGE"}, "price": 9.99,
             "discounts": [{"amount": 1.00, "name": "BOOK CLUB", "program_id": 30096}]}
        ]'
    ) $$),
    '^22023 .*line 2',
    'Two programs in one purchase refused: 22023 naming line 2'
);
SELECT is(
    ARRAY[
        pg_temp.err($$ SELECT record_purchase(
            op_id => '30000000-0000-4000-8000-0000000003d2', 小売店_id => 30091,
            purchased_at => '2026-12-04 20:02+00', currency => 'usd',
            lines => '[{"uncatalogued": {"kind": "bag", "label": "BAG"}, "price": 1.00, "discounts": [{"amount": 0.10, "program_id": 30096}]}]',
            discount_program_id => 30095
        ) $$) ~ '^22023 .*line 1',
        pg_temp.err($$ SELECT record_purchase(
            op_id => '30000000-0000-4000-8000-0000000003d3', 小売店_id => 30091,
            purchased_at => '2026-12-04 20:03+00', currency => 'usd',
            lines => '[{"uncatalogued": {"kind": "bag", "label": "BAG"}, "price": 1.00}]',
            discount_program_id => 30999
        ) $$) ~ '^23503 '
    ],
    ARRAY[true, true],
    'record_purchase refuses a discount under another program than the purchase''s (22023, naming the line) and an unknown program (23503)'
);
SELECT is(
    (SELECT count(*)::integer FROM 購入 WHERE 小売店_id = 30091 AND purchased_at BETWEEN '2026-12-04 20:01+00' AND '2026-12-04 20:03+00'),
    0,
    'Two programs in one purchase refused: nothing written by the refused calls'
);

-- save_discount_program (D5)
INSERT INTO r
SELECT 'plan', save_discount_program(NULL, ' Kinokuniya member ', 10, ARRAY[30091, 30093]);
SELECT results_eq(
    $$ SELECT p.name, (SELECT x.rate FROM discount_program_rate AS x WHERE x.discount_program_id = p.id),
           ARRAY(SELECT s.小売店_id FROM discount_program_store AS s WHERE s.discount_program_id = p.id ORDER BY 1)
       FROM discount_program AS p WHERE p.id = (SELECT v FROM r WHERE k = 'plan') $$,
    $$ VALUES ('Kinokuniya member', 10::numeric, ARRAY[30091, 30093]) $$,
    'A program created with its rate and stores: the name trimmed, 10%, exactly the two stores'
);
INSERT INTO r
SELECT 'under_plan', record_purchase(
    op_id => '30000000-0000-4000-8000-0000000003d4', 小売店_id => 30093,
    purchased_at => '2026-12-05 20:00+00', currency => 'usd',
    lines => '[{"uncatalogued": {"kind": "magazine", "label": "NEWTYPE"}, "price": 10.00, "discounts": [{"amount": 1.00}]}]',
    discount_program_id => (SELECT v FROM r WHERE k = 'plan')
);
CREATE TEMP TABLE plan_rows AS
SELECT p.ctid::text AS c FROM discount_program AS p WHERE p.id = (SELECT v FROM r WHERE k = 'plan')
UNION ALL
SELECT x.ctid::text FROM discount_program_rate AS x WHERE x.discount_program_id = (SELECT v FROM r WHERE k = 'plan')
UNION ALL
SELECT s.ctid::text FROM discount_program_store AS s WHERE s.discount_program_id = (SELECT v FROM r WHERE k = 'plan');
SELECT is(
    save_discount_program((SELECT v FROM r WHERE k = 'plan'), 'Kinokuniya member', 10.0, ARRAY[30093, 30091]),
    (SELECT v FROM r WHERE k = 'plan'),
    'save_discount_program saved again with the same values: returns the program'
);
SELECT set_eq(
    $$ SELECT p.ctid::text AS c FROM discount_program AS p WHERE p.id = (SELECT v FROM r WHERE k = 'plan')
       UNION ALL
       SELECT x.ctid::text FROM discount_program_rate AS x WHERE x.discount_program_id = (SELECT v FROM r WHERE k = 'plan')
       UNION ALL
       SELECT s.ctid::text FROM discount_program_store AS s WHERE s.discount_program_id = (SELECT v FROM r WHERE k = 'plan') $$,
    $$ SELECT c FROM plan_rows $$,
    'save_discount_program saved again with the same values: no row written'
);
SELECT save_discount_program((SELECT v FROM r WHERE k = 'plan'), 'Kinokuniya member', NULL, ARRAY[30091]);
SELECT results_eq(
    $$ SELECT (SELECT count(*)::integer FROM discount_program_rate AS x WHERE x.discount_program_id = r.v),
           ARRAY(SELECT s.小売店_id FROM discount_program_store AS s WHERE s.discount_program_id = r.v ORDER BY 1),
           (SELECT pp.discount_program_id FROM purchase_discount_program AS pp
            WHERE pp.購入_id = (SELECT u.v FROM r AS u WHERE u.k = 'under_plan')) = r.v
       FROM r WHERE r.k = 'plan' $$,
    $$ VALUES (0, ARRAY[30091], true) $$,
    'A program''s stores replaced and its rate removed: no rate, only Kinokuniya SF, its purchase still under it'
);
CREATE TEMP TABLE program_count AS SELECT count(*) AS programs FROM discount_program;
SELECT is(
    ARRAY[
        pg_temp.err($$ SELECT save_discount_program(NULL, 'Kinokuniya Rewards', NULL, ARRAY[30091]) $$) ~ '^23505 ',
        pg_temp.err(format($$ SELECT save_discount_program(%s, 'Kinokuniya Rewards', 5, ARRAY[30090]) $$, (SELECT v FROM r WHERE k = 'plan'))) ~ '^23505 ',
        pg_temp.err($$ SELECT save_discount_program(NULL, '　', NULL, NULL) $$) ~ '^22023 ',
        pg_temp.err($$ SELECT save_discount_program(NULL, 'Zero', 0, NULL) $$) ~ '^23514 ',
        pg_temp.err($$ SELECT save_discount_program(NULL, 'Too much', 120, NULL) $$) ~ '^23514 ',
        pg_temp.err($$ SELECT save_discount_program(30999, 'Nobody', NULL, NULL) $$) ~ '^22023 '
    ],
    ARRAY[true, true, true, true, true, true],
    'save_discount_program refuses a taken name (23505, new or renamed), a blank name (22023), a rate of 0% or 120% (23514), an unknown program (22023)'
);
SELECT results_eq(
    $$ SELECT (SELECT count(*) FROM discount_program) = (SELECT programs FROM program_count),
           (SELECT count(*)::integer FROM discount_program_rate AS x WHERE x.discount_program_id = r.v),
           ARRAY(SELECT s.小売店_id FROM discount_program_store AS s WHERE s.discount_program_id = r.v ORDER BY 1)
       FROM r WHERE r.k = 'plan' $$,
    $$ VALUES (true, 0, ARRAY[30091]) $$,
    'A program name already used, a rate out of range: nothing is written'
);
SELECT results_eq(
    $$ SELECT l.line_number,
           (SELECT count(*)::integer FROM purchase_line_prior_status AS s WHERE s.purchase_line_id = l.id)
           + (SELECT count(*)::integer FROM purchase_line_prior_kind AS k WHERE k.purchase_line_id = l.id),
           (SELECT count(*)::integer FROM purchase_line_work AS w WHERE w.purchase_line_id = l.id)
       FROM purchase_line AS l WHERE l.購入_id = (SELECT v FROM r WHERE k = 'receipt_a') ORDER BY l.line_number $$,
    $$ VALUES (1, 1, 1), (2, 1, 1), (3, 1, 1), (4, 1, 1), (5, 1, 1) $$,
    'record_purchase writes exactly one prior fact and at most one work row per catalogued line: receipt A, one of each per line'
);

-- The settled amount, beside the receipt's (D2). The rate is 350's.
INSERT INTO 購入 (id, 小売店_id, purchased_at, currency, total, settled_amount, settled_currency) VALUES
(30100, 30090, '2025-12-27 15:20+09', 'jpy', 7557, 48.37, 'usd'),
(30101, 30091, '2026-12-12 12:20-08', 'usd', 87.93, 87.93, 'usd'),
(30102, 30090, '2025-12-26 12:00+09', 'jpy', 6017, 6017, 'jpy');
SELECT results_eq(
    $$ SELECT id, currency::text, total, settled_amount, settled_currency::text FROM 購入
       WHERE id BETWEEN 30100 AND 30102 ORDER BY id $$,
    $$ VALUES (30100, 'jpy', 7557::numeric, 48.37::numeric, 'usd'),
              (30101, 'usd', 87.93::numeric, 87.93::numeric, 'usd'),
              (30102, 'jpy', 6017::numeric, 6017::numeric, 'jpy') $$,
    'Yen receipt settled in dollars / Dollar receipt settled in dollars / Yen receipt settled in yen: settled amount and currency stored'
);
SELECT throws_ok(
    $$ INSERT INTO 購入 (小売店_id, purchased_at, currency, total, settled_currency) VALUES (30090, '2025-12-28 12:00+09', 'jpy', 100, 'usd') $$,
    '23514', NULL, 'Settled currency without an amount rejected: 23514'
);
INSERT INTO 購入 (id, 小売店_id, purchased_at, currency, shipping) VALUES
(30103, 30091, '2026-11-01 12:00-07', 'usd', 15.00);
SELECT results_eq(
    $$ SELECT currency::text, shipping FROM 購入 WHERE id = 30103 $$,
    $$ VALUES ('usd', 15.00::numeric) $$,
    'An online order''s shipping in the receipt''s currency: shipping 15.00 on a usd 購入'
);
INSERT INTO 購入 (id, 小売店_id, purchased_at, currency, total, duties) VALUES
(30104, 30090, '2026-11-02 12:00+09', 'jpy', 8800, 1200);
SELECT results_eq(
    $$ SELECT currency::text, total, duties FROM 購入 WHERE id = 30104 $$,
    $$ VALUES ('jpy', 8800::numeric, 1200::numeric) $$,
    'Duties on an overseas order: duties 1200 on a jpy 購入'
);
SELECT throws_ok(
    $$ INSERT INTO 購入 (小売店_id, purchased_at, currency, duties) VALUES (30090, '2026-11-03 12:00+09', 'jpy', -1) $$,
    '23514', NULL, 'Negative duties rejected: 23514'
);
SELECT is(
    ARRAY[
        left(pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000003', 小売店_id => 30090, purchased_at => '2026-12-20 09:04+09', currency => 'jpy', lines => '[{"個別資料_id": 30067, "price": 660.50}]') $$), 5),
        left(pg_temp.err(format(
            $$ INSERT INTO purchase_line (購入_id, currency, line_number, price) VALUES (%s, 'jpy', 97, 660.50) $$,
            (SELECT v FROM r WHERE k = 'bare')
        )), 5)
    ],
    ARRAY['22023', '23514'],
    'Fractional yen rejected: a line at 660.50 on a jpy 購入 is 22023 from record_purchase and 23514 by INSERT'
);
SELECT throws_ok(
    format(
        $$ INSERT INTO purchase_line (購入_id, currency, line_number, price) VALUES (%s, 'usd', 98, 1.00) $$,
        (SELECT v FROM r WHERE k = 'bare')
    ),
    '23503', NULL, 'A line in another currency rejected: a usd purchase_line on a jpy 購入 is 23503'
);

-- Discounts are checked at commit (check_purchase_line), on lines written
-- directly: an uncatalogued line of receipt A's 購入.
SELECT matches(
    pg_temp.err(format(
        $$ SELECT pg_temp.at_commit($s$
            INSERT INTO purchase_line (id, 購入_id, currency, line_number, price) VALUES (30500, %1$s, 'usd', 90, 8.99);
            INSERT INTO purchase_line_uncatalogued (purchase_line_id, kind, label) VALUES (30500, 'magazine', 'NEWTYPE');
            INSERT INTO purchase_line_discount (purchase_line_id, position, currency, amount) VALUES (30500, 1, 'usd', 9.00);
        $s$) $$,
        (SELECT v FROM r WHERE k = 'receipt_a')
    )),
    '^23514 .*purchase_line 30500',
    'Discount larger than the price rejected: 23514 naming the line'
);
SELECT matches(
    pg_temp.err(format(
        $$ SELECT pg_temp.at_commit($s$
            INSERT INTO purchase_line (id, 購入_id, currency, line_number) VALUES (30501, %1$s, 'usd', 91);
            INSERT INTO purchase_line_uncatalogued (purchase_line_id, kind, label) VALUES (30501, 'magazine', 'NEWTYPE');
            INSERT INTO purchase_line_discount (purchase_line_id, position, currency, amount) VALUES (30501, 1, 'usd', 1.40);
        $s$) $$,
        (SELECT v FROM r WHERE k = 'receipt_a')
    )),
    '^23514 .*purchase_line 30501',
    'Discount on a line with no price rejected: 23514'
);

--
-- Copy lines
--

INSERT INTO r
SELECT 'two', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000010', 小売店_id => 30090,
    purchased_at => '2026-12-20 10:00+09', currency => 'jpy',
    lines => '[{"個別資料_id": 30060, "price": 660}, {"個別資料_id": 30061, "price": null}]'
);
SELECT is(
    (SELECT status::text FROM 購入 WHERE id = (SELECT v FROM r WHERE k = 'two')),
    'in luggage',
    'record_purchase two copies: one 購入, in luggage'
);
SELECT results_eq(
    $$ SELECT l.line_number, l.price, i.個別資料_id FROM purchase_line AS l
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'two') ORDER BY l.line_number $$,
    $$ VALUES (1, 660::numeric, 30060), (2, NULL::numeric, 30061) $$,
    'record_purchase two copies: two lines, priced 660 and NULL, one per copy'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE id IN (30060, 30061) AND status = 'purchased' AND purchase_date = '2026-12-20 10:00+09'),
    2,
    'record_purchase two copies: both copies purchased, dated at the purchase'
);
SELECT is(
    (SELECT s.status::text FROM purchase_line_prior_status AS s
     JOIN purchase_item AS i ON i.purchase_line_id = s.purchase_line_id
     WHERE i.個別資料_id = 30060),
    'in cart',
    'A copy from the cart: in cart, the status before the purchase'
);
SELECT is(
    (SELECT w.work::text FROM purchase_line_work AS w
     JOIN purchase_item AS i ON i.purchase_line_id = w.purchase_line_id
     WHERE i.個別資料_id = 30060),
    'followed_series',
    'A bought copy records its work: followed_series (購入試験 is 連載中, with a ja 体現形)'
);

CREATE TEMP TABLE snap AS
SELECT
    (SELECT count(*) FROM 購入) AS purchases,
    (SELECT count(*) FROM purchase_line) AS lines,
    (SELECT count(*) FROM purchase_op) AS ops,
    (SELECT count(*) FROM shop_add) AS adds;

SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000020', 小売店_id => 30090, purchased_at => '2026-12-20 11:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30062}, {"個別資料_id": 30063}]') $$),
    '55000 個別資料_id=30063 status=purchased | copy 30063 cannot be bought from status purchased',
    'A copy already bought: still refused off a past receipt, 55000 naming the second copy'
);
SELECT is(
    ROW(
        (SELECT count(*) FROM 購入), (SELECT count(*) FROM purchase_line),
        (SELECT count(*) FROM purchase_op), (SELECT count(*) FROM shop_add)
    )::text,
    (SELECT ROW(purchases, lines, ops, adds)::text FROM snap),
    'record_purchase refuses bought copy: nothing written'
);
SELECT is(
    (SELECT status::text FROM 個別資料 WHERE id = 30062),
    'in cart',
    'record_purchase refuses bought copy: the first copy is still in cart'
);

INSERT INTO r
SELECT 'idem1', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000030', 小売店_id => 30090,
    purchased_at => '2026-12-20 12:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30064}]'
);
INSERT INTO r
SELECT 'idem2', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000030', 小売店_id => 30090,
    purchased_at => '2026-12-20 12:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30064}]'
);
SELECT is(
    (SELECT v FROM r WHERE k = 'idem2'), (SELECT v FROM r WHERE k = 'idem1'),
    'record_purchase idempotent: both calls return the same id'
);
SELECT is(
    (SELECT count(*)::integer FROM purchase_op AS o JOIN 購入 AS p ON o.購入_id = p.id
     WHERE o.op_id = '30000000-0000-4000-8000-000000000030' AND p.purchased_at = '2026-12-20 12:00+09'),
    1,
    'record_purchase idempotent: one 購入, one purchase_op row'
);

--
-- ISBN lines
--

INSERT INTO r
SELECT 'wanted', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000040', 小売店_id => 30090,
    purchased_at => '2026-12-20 13:00+09', currency => 'jpy',
    lines => '[{"isbn": "9784065300008", "price": 660}]'
);
SELECT is(
    (SELECT array_agg(i.個別資料_id) FROM purchase_item AS i JOIN purchase_line AS l ON l.id = i.purchase_line_id
     WHERE l.購入_id = (SELECT v FROM r WHERE k = 'wanted')),
    ARRAY[30052],
    'isbn line wanted: the line is for the lowest-numbered wanted copy'
);
SELECT is(
    (SELECT array_agg(status::text ORDER BY id) FROM 個別資料 WHERE 体現形_id = 30040),
    ARRAY['damaged', 'want', 'purchased'],
    'isbn line wanted: that copy is purchased, the other want copy untouched'
);
SELECT is(
    (SELECT s.status::text FROM purchase_line_prior_status AS s
     JOIN purchase_line AS l ON l.id = s.purchase_line_id
     WHERE l.購入_id = (SELECT v FROM r WHERE k = 'wanted')),
    'want',
    'A wanted copy: want, the status before the purchase'
);

INSERT INTO r
SELECT 'newcopy', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000050', 小売店_id => 30090,
    purchased_at => '2026-12-20 14:00+09', currency => 'jpy', lines => '[{"isbn": "978-4-06-530100-5"}]'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 AS c
     JOIN purchase_item AS i ON i.個別資料_id = c.id
     JOIN purchase_line AS l ON l.id = i.purchase_line_id
     WHERE c.体現形_id = 30041 AND c.copy_number = 2 AND c.status = 'purchased'
        AND l.購入_id = (SELECT v FROM r WHERE k = 'newcopy')),
    1,
    'ISBN of a known volume with no wanted copy: only copy damaged, new copy purchased (copy 2, with the line)'
);

-- Two lines of one ISBN whose only copy is damaged: each its own new copy,
-- the first purchased, the second a duplicate (D12).
INSERT INTO r
SELECT 'two_of_one', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000054', 小売店_id => 30090,
    purchased_at => '2026-12-20 14:30+09', currency => 'jpy',
    lines => '[{"isbn": "9784065310052", "price": 660}, {"isbn": "9784065310052", "price": 660}]'
);
SELECT results_eq(
    $$ SELECT l.line_number, l.price, c.status::text, c.id <> 30155, k.kind::text
       FROM purchase_line AS l
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       JOIN 個別資料 AS c ON c.id = i.個別資料_id
       JOIN purchase_line_prior_kind AS k ON k.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'two_of_one') ORDER BY l.line_number $$,
    $$ VALUES (1, 660::numeric, 'purchased', true, 'no_copy_to_attach'),
              (2, 660::numeric, 'duplicate', true, 'no_copy_to_attach') $$,
    'Two copies of one ISBN in one purchase: damaged only copy, two new copies, purchased then duplicate'
);

-- A volume already owned: the ISBN line finds no copy to attach to, and gets
-- a new copy (D6), a duplicate (D12); the shelved copy is not touched.
INSERT INTO r
SELECT 'owned', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000051', 小売店_id => 30090,
    purchased_at => '2026-12-20 14:10+09', currency => 'jpy', lines => '[{"isbn": "9784065305003", "price": 660}]'
);
SELECT results_eq(
    $$ SELECT k.kind::text, c.id <> 30080, c.体現形_id, c.status::text,
           (SELECT row(o.status, o.purchase_date)::text FROM 個別資料 AS o WHERE o.id = 30080)
       FROM purchase_line AS l
       JOIN purchase_line_prior_kind AS k ON k.purchase_line_id = l.id
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       JOIN 個別資料 AS c ON c.id = i.個別資料_id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'owned') $$,
    $$ VALUES ('no_copy_to_attach', true, 30045, 'duplicate', '(shelved,)') $$,
    'A volume already owned is recorded as 複本: new copy duplicate, no_copy_to_attach, shelved copy unchanged'
);

INSERT INTO r
SELECT 'discovered', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000052', 小売店_id => 30090,
    purchased_at => '2026-12-20 14:20+09', currency => 'jpy', lines => '[{"isbn": "9784065306000"}]'
);
SELECT results_eq(
    $$ SELECT s.status::text, i.個別資料_id FROM purchase_line AS l
       JOIN purchase_line_prior_status AS s ON s.purchase_line_id = l.id
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'discovered') $$,
    $$ VALUES ('pending', 30081) $$,
    'A discovered copy: pending, the status before the purchase'
);

-- Entered on the day of the call, dated 2026-12-04, for a copy created on
-- 2026-12-15: the status recorded is the one at the call.
INSERT INTO r
SELECT 'late', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000053', 小売店_id => 30090,
    purchased_at => '2026-12-04 13:00+09', currency => 'jpy', lines => '[{"isbn": "9784065307007"}]'
);
SELECT results_eq(
    $$ SELECT s.status::text, i.個別資料_id FROM purchase_line AS l
       JOIN purchase_line_prior_status AS s ON s.purchase_line_id = l.id
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'late') $$,
    $$ VALUES ('pending', 30082) $$,
    'Receipt entered after the fact: pending, the status at the call'
);

INSERT INTO r
SELECT 'queue', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000060', 小売店_id => 30090,
    purchased_at => '2026-12-20 15:00+09', currency => 'jpy', lines => '[{"isbn": "9784065302002", "price": 500}]'
);
SELECT is(
    (SELECT count(*)::integer FROM shop_add_state WHERE isbn = '9784065302002' AND state = 'queued'),
    1,
    'isbn line queues add: one queued shop_add for the ISBN'
);
SELECT is(
    (SELECT count(*)::integer FROM shop_add_purchase AS p
     JOIN shop_add AS a ON a.id = p.shop_add_id
     JOIN purchase_line AS l ON l.id = p.purchase_line_id
     WHERE a.isbn = '9784065302002' AND l.price = 500 AND l.購入_id = (SELECT v FROM r WHERE k = 'queue')),
    1,
    'isbn line queues add: linked to the 購入 at 500'
);
SELECT is(
    (SELECT k.kind::text FROM purchase_line_prior_kind AS k
     JOIN purchase_line AS l ON l.id = k.purchase_line_id
     WHERE l.購入_id = (SELECT v FROM r WHERE k = 'queue')),
    'isbn_not_in_database',
    'An unknown ISBN: isbn_not_in_database, on the add''s line'
);

-- An unknown ISBN and a magazine on a dollar receipt.
INSERT INTO r
SELECT 'dollar_add', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000061', 小売店_id => 30091,
    purchased_at => '2026-12-04 21:00+00', currency => 'usd',
    lines => '[
        {"isbn": "9784065308004", "price": 44.99, "discounts": [{"amount": 4.50}]},
        {"uncatalogued": {"kind": "magazine", "label": "NEWTYPE", "code": "4912186330177"}, "price": 8.99,
         "discounts": [{"amount": 0.90}]}
    ]'
);
SELECT results_eq(
    $$ SELECT a.isbn, l.currency::text, l.price, d.amount
       FROM shop_add AS a
       JOIN shop_add_purchase AS p ON p.shop_add_id = a.id
       JOIN purchase_line AS l ON l.id = p.purchase_line_id
       JOIN purchase_line_discount AS d ON d.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'dollar_add') $$,
    $$ VALUES ('9784065308004', 'usd', 44.99::numeric, 4.50::numeric) $$,
    'Unknown ISBN on a dollar receipt: the add''s line is usd 44.99 with its discount'
);
SELECT results_eq(
    $$ SELECT u.kind::text, u.label, u.code, u.quantity, l.price, d.amount
       FROM purchase_line AS l
       JOIN purchase_line_uncatalogued AS u ON u.purchase_line_id = l.id
       JOIN purchase_line_discount AS d ON d.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'dollar_add') $$,
    $$ VALUES ('magazine', 'NEWTYPE', '4912186330177', 1, 8.99::numeric, 0.90::numeric) $$,
    'A magazine by its code: kind magazine, code 4912186330177, 8.99 less 0.90'
);

-- Uncatalogued lines beside books (a bag; goods, three of one item) and a
-- used copy with a price only.
CREATE TEMP TABLE copy_count AS SELECT count(*) AS copies FROM 個別資料;
INSERT INTO r
SELECT 'bag', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000062', 小売店_id => 30090,
    purchased_at => '2026-12-20 15:10+09', currency => 'jpy',
    lines => '[
        {"個別資料_id": 30084, "price": 660},
        {"uncatalogued": {"kind": "bag", "label": "レジ袋（中）"}, "price": 11},
        {"uncatalogued": {"kind": "goods", "label": "アクリルスタンド", "code": "2510000123456", "quantity": 3}, "price": 2640},
        {"個別資料_id": 30083, "price": 440}
    ]'
);
SELECT results_eq(
    $$ SELECT u.kind::text, u.label, u.code, u.quantity, l.price,
           (SELECT count(*)::integer FROM 個別資料) - (SELECT copies::integer FROM copy_count),
           (SELECT count(*)::integer FROM purchase_item AS i JOIN purchase_line AS m ON m.id = i.purchase_line_id
            WHERE m.購入_id = l.購入_id)
       FROM purchase_line AS l JOIN purchase_line_uncatalogued AS u ON u.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'bag') AND l.line_number = 2 $$,
    $$ VALUES ('bag', 'レジ袋（中）', NULL::text, 1, 11::numeric, 0, 2) $$,
    'A bag on the receipt: kind bag, its label, quantity 1, 11; no copy created, the two books only are copies'
);
SELECT results_eq(
    $$ SELECT u.kind::text, u.label, u.code, u.quantity, l.price
       FROM purchase_line AS l JOIN purchase_line_uncatalogued AS u ON u.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'bag') AND l.line_number = 3 $$,
    $$ VALUES ('goods', 'アクリルスタンド', '2510000123456', 3, 2640::numeric) $$,
    'Several of one item: code 251…, quantity 3, price 2640 for all of them'
);
SELECT results_eq(
    $$ SELECT l.price, (SELECT count(*)::integer FROM purchase_line_discount AS d WHERE d.purchase_line_id = l.id)
       FROM purchase_line AS l JOIN purchase_item AS i ON i.purchase_line_id = l.id
       WHERE i.個別資料_id = 30083 $$,
    $$ VALUES (440::numeric, 0) $$,
    'Used copy with a price only: 440 with no discount row'
);

SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000070', 小売店_id => 30090, purchased_at => '2026-12-20 16:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30067}, {"isbn": "1923456789012"}]') $$),
    '22023 price_barcode | price barcode, not an ISBN: 1923456789012',
    'isbn line 192 refused: 22023, DETAIL price_barcode'
);
SELECT is(
    (SELECT count(*)::integer FROM 購入 WHERE purchased_at = '2026-12-20 16:00+09')
        + (SELECT count(*)::integer FROM 個別資料 WHERE id = 30067 AND status <> 'queued'),
    0,
    'isbn line 192 refused: nothing written'
);

SELECT throws_ok(
    $$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000071', 小売店_id => 30090, purchased_at => '2026-12-20 16:01+09', currency => 'jpy', lines => '[]') $$,
    '22023', NULL, 'empty lines refused'
);
SELECT throws_ok(
    $$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000072', 小売店_id => 39999, purchased_at => '2026-12-20 16:02+09', currency => 'jpy', lines => '[{"個別資料_id": 30067}]') $$,
    '23503', NULL, 'unknown 小売店 refused'
);

SELECT throws_ok(
    $$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000073', 小売店_id => 30090, purchased_at => '2026-12-20 16:03+09', currency => 'jpy', lines => '[{"isbn": null}]') $$,
    '22023', NULL, 'a null ISBN line refused'
);
SELECT throws_ok(
    $$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000074', 小売店_id => 30090, purchased_at => '2026-12-20 16:04+09', currency => 'jpy', lines => '[{"個別資料_id": null}]') $$,
    '22023', NULL, 'a null 個別資料_id line refused'
);
SELECT throws_ok(
    $$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000075', 小売店_id => 30090, purchased_at => '2026-12-20 16:05+09', currency => 'jpy', lines => '[{"個別資料_id": 30067, "price": -1}]') $$,
    '22023', NULL, 'a negative line price refused'
);
SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000076', 小売店_id => 30090, purchased_at => '2026-12-20 16:06+09', currency => 'jpy', lines => '[{"個別資料_id": 30067, "price_jpy": 660}]') $$),
    '22023  | line 1 has a key record_purchase does not take: price_jpy',
    'a line with an unknown key refused, naming it: an old payload''s price_jpy is not dropped silently'
);
SELECT throws_ok(
    $$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000077', 小売店_id => 30090, purchased_at => NULL, currency => 'jpy', lines => '[{"個別資料_id": 30067}]') $$,
    '22023', NULL, 'a purchase without a time refused'
);
SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000078', 小売店_id => 30090, purchased_at => '2026-12-20 16:07+09', currency => NULL, lines => '[{"個別資料_id": 30067}]') $$)
        || ' / ' || (SELECT count(*) FROM 購入 WHERE purchased_at = '2026-12-20 16:07+09'),
    '22023  | a purchase needs its currency, jpy or usd / 0',
    'Currency given once: NULL currency is 22023; nothing written'
);

-- Review Focus 1: the same store and time under another op id is the natural
-- key's 23505, not a silent second 購入.
SELECT record_purchase(
    op_id => '30000000-0000-4000-8000-000000000080', 小売店_id => 30090,
    purchased_at => '2026-12-20 17:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30068}]'
);
SELECT matches(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000081', 小売店_id => 30090, purchased_at => '2026-12-20 17:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30069}]') $$),
    '^23505 .*購入_natural_key',
    'record_purchase: same store and time is 23505 on 購入_natural_key'
);

--
-- Past receipts (D12)
--

-- アニメイト梅田店, 2026-01-08 16:29: three copies already marked purchased,
-- with no line; the first already has a purchase date.
INSERT INTO r
SELECT 'umeda', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000310', 小売店_id => 30090,
    purchased_at => '2026-01-08 16:29+09', currency => 'jpy', past_receipt => true,
    lines => '[{"isbn": "9784065310007", "price": 748}, {"isbn": "9784065310014", "price": 748}, {"isbn": "9784065310021", "price": 792}]'
);
SELECT results_eq(
    $$ SELECT p.status::text, l.line_number, c.id, c.status::text, c.purchase_date, s.status::text
       FROM 購入 AS p
       JOIN purchase_line AS l ON l.購入_id = p.id
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       JOIN 個別資料 AS c ON c.id = i.個別資料_id
       JOIN purchase_line_prior_status AS s ON s.purchase_line_id = l.id
       WHERE p.id = (SELECT v FROM r WHERE k = 'umeda') ORDER BY l.line_number $$,
    $$ VALUES ('brought home', 1, 30150, 'purchased', '2025-12-01 10:00+09'::timestamptz, 'purchased'),
              ('brought home', 2, 30151, 'purchased', '2026-01-08 16:29+09'::timestamptz, 'purchased'),
              ('brought home', 3, 30152, 'purchased', '2026-01-08 16:29+09'::timestamptz, 'purchased') $$,
    'Copies already marked purchased (アニメイト梅田店): past receipt, three purchased copies, one 購入 brought home, statuses kept (a purchase date kept, a missing one set)'
);
SELECT results_eq(
    $$ SELECT w.work::text, w.created_at = transaction_timestamp(), count(*)::integer
       FROM purchase_line_work AS w JOIN purchase_line AS l ON l.id = w.purchase_line_id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'umeda')
       GROUP BY 1, 2 $$,
    $$ VALUES ('followed_series', true, 3) $$,
    'A past receipt keeps its work fact, dated: followed_series, created_at the call''s time, not the receipt''s'
);

-- 代官山 蔦屋書店: a shelved copy with no line, and a queued copy.
INSERT INTO r
SELECT 'daikanyama', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000311', 小売店_id => 30090,
    purchased_at => '2026-12-06 15:00+09', currency => 'jpy', past_receipt => true,
    lines => '[{"isbn": "9784065310038", "price": 1650}, {"isbn": "9784065310045", "price": 1320},
               {"個別資料_id": 30062, "price": 660}, {"個別資料_id": 30171, "price": 500}]'
);
SELECT results_eq(
    $$ SELECT i.個別資料_id, c.status::text, (SELECT count(*)::integer FROM 個別資料 AS o WHERE o.体現形_id = 30143)
       FROM purchase_line AS l
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       JOIN 個別資料 AS c ON c.id = i.個別資料_id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'daikanyama') AND l.line_number = 1 $$,
    $$ VALUES (30153, 'shelved', 1) $$,
    'A shelved copy keeps its status (代官山 蔦屋書店): the line is the shelved copy''s, no copy created'
);
SELECT results_eq(
    $$ SELECT i.個別資料_id, c.status::text, s.status::text
       FROM purchase_line AS l
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       JOIN 個別資料 AS c ON c.id = i.個別資料_id
       JOIN purchase_line_prior_status AS s ON s.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'daikanyama') AND l.line_number = 2 $$,
    $$ VALUES (30154, 'purchased', 'queued') $$,
    'A queued copy that was bought: purchased, prior status queued'
);
SELECT results_eq(
    $$ SELECT l.line_number, c.status::text, s.status::text,
           (SELECT count(*)::integer FROM purchase_line_work AS w WHERE w.purchase_line_id = l.id)
       FROM purchase_line AS l
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       JOIN 個別資料 AS c ON c.id = i.個別資料_id
       JOIN purchase_line_prior_status AS s ON s.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'daikanyama') AND l.line_number IN (3, 4)
       ORDER BY l.line_number $$,
    $$ VALUES (3, 'purchased', 'in cart', 1), (4, 'purchased', 'want', 0) $$,
    'record_purchase on a past receipt: a named in cart copy is taken (purchased, prior in cart); a 同人誌 copy line gets no work row'
);

DROP TABLE snap;
CREATE TEMP TABLE snap AS
SELECT
    (SELECT count(*) FROM 購入) AS purchases,
    (SELECT count(*) FROM purchase_line) AS lines,
    (SELECT count(*) FROM purchase_op) AS ops,
    (SELECT count(*) FROM shop_add) AS adds;
SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000312', 小売店_id => 30090, purchased_at => '2026-12-07 15:00+09', currency => 'jpy', past_receipt => true, lines => '[{"個別資料_id": 30153}]') $$)
        || ' / ' || (
            SELECT ROW(
                (SELECT count(*) FROM 購入), (SELECT count(*) FROM purchase_line),
                (SELECT count(*) FROM purchase_op), (SELECT count(*) FROM shop_add)
            )::text = (SELECT ROW(purchases, lines, ops, adds)::text FROM snap)
        ),
    '55000 個別資料_id=30153 has a purchase line | copy 30153 is already on a purchase line / true',
    'A copy already on another receipt: 55000, nothing written'
);

--
-- Duplicates (D12)
--

INSERT INTO r
SELECT 'carted_owned', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000320', 小売店_id => 30090,
    purchased_at => '2026-12-20 17:10+09', currency => 'jpy', lines => '[{"個別資料_id": 30157, "price": 660}]'
);
SELECT results_eq(
    $$ SELECT c.status::text, s.status::text, (SELECT status::text FROM 個別資料 WHERE id = 30156)
       FROM purchase_line AS l
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       JOIN 個別資料 AS c ON c.id = i.個別資料_id
       JOIN purchase_line_prior_status AS s ON s.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'carted_owned') $$,
    $$ VALUES ('duplicate', 'in cart', 'shelved') $$,
    'An owned volume''s carted copy is a duplicate: in cart copy duplicate, prior in cart, the shelved copy unchanged'
);

-- Bought on 2026-12-18, then a receipt of 2026-12-11 reconciled.
INSERT INTO r
SELECT 'newer', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000321', 小売店_id => 30090,
    purchased_at => '2026-12-18 12:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30158, "price": 660}]'
);
INSERT INTO r
SELECT 'older', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000322', 小売店_id => 30090,
    purchased_at => '2026-12-11 12:00+09', currency => 'jpy', past_receipt => true,
    lines => '[{"isbn": "9784065310076", "price": 660}]'
);
SELECT results_eq(
    $$ SELECT l.購入_id, c.id = 30158, c.status::text
       FROM 個別資料 AS c
       JOIN purchase_item AS i ON i.個別資料_id = c.id
       JOIN purchase_line AS l ON l.id = i.purchase_line_id
       WHERE c.体現形_id = 30147 ORDER BY c.id = 30158 DESC $$,
    $$ VALUES ((SELECT v FROM r WHERE k = 'newer'), true, 'purchased'),
              ((SELECT v FROM r WHERE k = 'older'), false, 'duplicate') $$,
    'A later-reconciled receipt doesn''t take a copy bought on a newer purchase: new copy duplicate, the first copy keeps its line'
);

INSERT INTO r
SELECT 'board_cart', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000323', 小売店_id => 30090,
    purchased_at => '2026-12-12 12:00+09', currency => 'jpy', past_receipt => true,
    lines => '[{"isbn": "9784065310083", "price": 660}]'
);
SELECT results_eq(
    $$ SELECT c.id <> 30159, c.status::text, (SELECT status::text FROM 個別資料 WHERE id = 30159)
       FROM purchase_line AS l
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       JOIN 個別資料 AS c ON c.id = i.個別資料_id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'board_cart') $$,
    $$ VALUES (true, 'purchased', 'in cart') $$,
    'A past receipt leaves a carted copy for the board: new copy purchased, carted copy still in cart'
);
SELECT is(
    (SELECT o.source::text FROM item_origin AS o
     JOIN purchase_item AS i ON i.個別資料_id = o.個別資料_id
     JOIN purchase_line AS l ON l.id = i.purchase_line_id
     WHERE l.購入_id = (SELECT v FROM r WHERE k = 'board_cart')),
    'reconciliation',
    'A copy made by reconciliation: item_origin reconciliation'
);

INSERT INTO r
SELECT 'carted_and_scanned', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000324', 小売店_id => 30090,
    purchased_at => '2026-12-20 17:20+09', currency => 'jpy',
    lines => '[{"個別資料_id": 30160, "price": 660}, {"isbn": "9784065310090", "price": 660}]'
);
SELECT results_eq(
    $$ SELECT l.line_number, c.id = 30160, c.status::text
       FROM purchase_line AS l
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       JOIN 個別資料 AS c ON c.id = i.個別資料_id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'carted_and_scanned') ORDER BY l.line_number $$,
    $$ VALUES (1, true, 'purchased'), (2, false, 'duplicate') $$,
    'A carted copy and a second copy of its ISBN: carted purchased, second new copy duplicate'
);

-- The other order: the ISBN line first. The carted copy is reserved for its
-- own line, so the ISBN line makes a new copy, the first of the 体現形
-- (D12).
INSERT INTO r
SELECT 'scanned_then_carted', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000325', 小売店_id => 30090,
    purchased_at => '2026-12-20 17:30+09', currency => 'jpy',
    lines => '[{"isbn": "9784065310106", "price": 660}, {"個別資料_id": 30161, "price": 660}]'
);
SELECT results_eq(
    $$ SELECT l.line_number, c.id = 30161, c.status::text, s.status::text, k.kind::text
       FROM purchase_line AS l
       JOIN purchase_item AS i ON i.purchase_line_id = l.id
       JOIN 個別資料 AS c ON c.id = i.個別資料_id
       LEFT JOIN purchase_line_prior_status AS s ON s.purchase_line_id = l.id
       LEFT JOIN purchase_line_prior_kind AS k ON k.purchase_line_id = l.id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'scanned_then_carted') ORDER BY l.line_number $$,
    $$ VALUES (1, false, 'purchased', NULL::text, 'no_copy_to_attach'), (2, true, 'duplicate', 'in cart', NULL) $$,
    'Lines that name a copy take it first: ISBN line first gets a new copy, purchased; the carted copy, line 2, duplicate with prior in cart'
);
SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000326', 小売店_id => 30090, purchased_at => '2026-12-20 17:40+09', currency => 'jpy', lines => '[{"個別資料_id": 30067}, {"個別資料_id": 30067}]') $$),
    '22023 個別資料_id=30067 | line 2: copy 30067 is on an earlier line of this purchase',
    'a copy named on two lines of one purchase is refused: 22023'
);

--
-- shop_add
--

INSERT INTO shop_add (op_id, isbn) VALUES ('30000000-0000-4000-8000-000000000100', '4-08-882079-7');
SELECT is(
    (SELECT isbn FROM shop_add WHERE op_id = '30000000-0000-4000-8000-000000000100'),
    '9784088820798',
    'shop_add isbn only: an ISBN-10 is stored as its ISBN-13'
);
SELECT results_eq(
    $$ SELECT state, copy_status::text FROM shop_add_state WHERE op_id = '30000000-0000-4000-8000-000000000100' $$,
    $$ VALUES ('queued', 'want') $$,
    'shop_add isbn only: state is queued, copy_status want'
);
INSERT INTO shop_add (op_id, title, copy_status) VALUES ('30000000-0000-4000-8000-000000000106', '調査対象', 'research');
SELECT results_eq(
    $$ SELECT state, copy_status::text FROM shop_add_state WHERE op_id = '30000000-0000-4000-8000-000000000106' $$,
    $$ VALUES ('queued', 'research') $$,
    'shop_add for research: accepted, queued, copy_status research'
);
SELECT throws_ok(
    $$ INSERT INTO shop_add (op_id, title, copy_status) VALUES ('30000000-0000-4000-8000-000000000107', 'カート', 'in cart') $$,
    '23514', NULL, 'shop_add status outside the choices rejected (23514)'
);
SELECT throws_ok(
    $$ INSERT INTO shop_add (op_id) VALUES ('30000000-0000-4000-8000-000000000101') $$,
    '23514', NULL, 'shop_add empty rejected: neither ISBN nor title'
);
SELECT throws_ok(
    $$ INSERT INTO shop_add (op_id, title) VALUES ('30000000-0000-4000-8000-000000000102', '  ') $$,
    '23514', NULL, 'shop_add empty rejected: blank title'
);
SELECT throws_ok(
    $$ INSERT INTO shop_add (op_id, isbn) VALUES ('30000000-0000-4000-8000-000000000103', '1923456789012') $$,
    '22023', NULL, 'shop_add 192 rejected'
);
-- PostgREST's resolution=ignore-duplicates is ON CONFLICT (op_id) DO NOTHING.
INSERT INTO shop_add (op_id, title) VALUES ('30000000-0000-4000-8000-000000000104', '二度送信')
ON CONFLICT (op_id) DO NOTHING;
INSERT INTO shop_add (op_id, title) VALUES ('30000000-0000-4000-8000-000000000104', '二度送信')
ON CONFLICT (op_id) DO NOTHING;
SELECT is(
    (SELECT count(*)::integer FROM shop_add WHERE op_id = '30000000-0000-4000-8000-000000000104'),
    1,
    'shop_add op_id ignore-duplicates: a replayed insert writes one row'
);
SELECT throws_ok(
    $$
    INSERT INTO shop_add (id, op_id, title) VALUES (30110, '30000000-0000-4000-8000-000000000105', '両方');
    INSERT INTO shop_add_added (shop_add_id, 個別資料_id) VALUES (30110, 30053);
    INSERT INTO shop_add_kept (shop_add_id, reason) VALUES (30110, 'not_found');
    SET CONSTRAINTS ALL IMMEDIATE;
    $$,
    '23514', NULL, 'shop_add outcome exclusive: added and kept together fail at commit'
);
SELECT throws_ok(
    $$
    INSERT INTO shop_add (id, op_id, title) VALUES (30111, '30000000-0000-4000-8000-000000000108', '取下と保留');
    INSERT INTO shop_add_withdrawn (shop_add_id, kept_reason) VALUES (30111, 'not_found');
    INSERT INTO shop_add_kept (shop_add_id, reason) VALUES (30111, 'not_found');
    SET CONSTRAINTS ALL IMMEDIATE;
    $$,
    '23514', NULL, 'shop_add outcome exclusive: withdrawn and kept together fail at commit'
);

--
-- A new store, created with the purchase (owner decision 2026-12-14, design
-- D16 of shopping-pwa; its names, D9, and zone, D10, of receipt-details)
--

CREATE TEMP TABLE store_snap AS SELECT count(*) AS stores FROM 小売店;

INSERT INTO r
SELECT 'newstore', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000090', 小売店_id => NULL,
    purchased_at => '2026-12-21 10:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30070}]',
    new_store_english_name => '  Manga Shinten  ',
    new_store_japanese_name => chr(12288) || 'まんが新店' || chr(12288),
    new_store_location => ' 神保町 '
);
SELECT results_eq(
    $$ SELECT s.english_name, s.japanese_name, s.store_location, s.country::text, s.time_zone
       FROM 購入 AS p JOIN 小売店 AS s ON s.id = p.小売店_id
       WHERE p.id = (SELECT v FROM r WHERE k = 'newstore') $$,
    $$ VALUES ('Manga Shinten', 'まんが新店', '神保町', 'jp', 'Asia/Tokyo') $$,
    'New store created with the purchase: Manga Shinten (まんが新店) at 神保町, country jp, time zone Asia/Tokyo, names trimmed'
);
SELECT is(
    (SELECT count(*)::integer FROM 小売店) - (SELECT stores::integer FROM store_snap),
    1,
    'New store created with the purchase: one 小売店 row created'
);

INSERT INTO r
SELECT 'samestore', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000091', 小売店_id => NULL,
    purchased_at => '2026-12-21 11:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30071}]',
    new_store_english_name => 'Manga Shinten', new_store_location => '神保町'
);
INSERT INTO r
SELECT 'samestore-replay', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000091', 小売店_id => NULL,
    purchased_at => '2026-12-21 11:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30071}]',
    new_store_english_name => 'Manga Shinten', new_store_location => '神保町'
);
SELECT is(
    (SELECT count(DISTINCT 小売店_id)::integer FROM 購入
     WHERE id IN ((SELECT v FROM r WHERE k = 'newstore'), (SELECT v FROM r WHERE k = 'samestore'))),
    1,
    'Same new store twice reuses the row: both 購入 are at one 小売店'
);
SELECT is(
    (SELECT count(*)::integer FROM 小売店) - (SELECT stores::integer FROM store_snap),
    1,
    'Same new store twice reuses the row: no second 小売店, and the replay made none'
);

-- No location: the NULL-safe match finds the fixture store 試験書店 (30090),
-- and a blank location counts as none.
INSERT INTO r
SELECT 'nolocation', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000092', 小売店_id => NULL,
    purchased_at => '2026-12-21 12:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30072}]',
    new_store_english_name => '試験書店', new_store_location => '  '
);
SELECT is(
    (SELECT 小売店_id FROM 購入 WHERE id = (SELECT v FROM r WHERE k = 'nolocation')),
    30090,
    'Same new store twice reuses the row: a name with no location reuses the row with none'
);
-- The same name at another location is another store.
INSERT INTO r
SELECT 'otherbranch', record_purchase(
    op_id => '30000000-0000-4000-8000-000000000093', 小売店_id => NULL,
    purchased_at => '2026-12-21 13:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30073}]',
    new_store_english_name => 'Manga Shinten', new_store_location => '秋葉原'
);
SELECT is(
    (SELECT count(*)::integer FROM 小売店 WHERE english_name = 'Manga Shinten'),
    2,
    'new store: the same name at another location is a second 小売店'
);

SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000094', 小売店_id => NULL, purchased_at => '2026-12-21 14:00+09', currency => 'jpy', lines => '[{"個別資料_id": 30074}]') $$),
    '22023  | a purchase names its store: a 小売店_id or a new store''s English name, not neither',
    'new store: neither a 小売店_id nor a new store is refused, naming the problem'
);
SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000095', 小売店_id => 30090, purchased_at => '2026-12-21 14:01+09', currency => 'jpy', lines => '[{"個別資料_id": 30074}]', new_store_english_name => '別の店') $$),
    '22023  | a purchase names its store: a 小売店_id or a new store''s English name, not both',
    'new store: both a 小売店_id and a new store are refused, naming the problem'
);
SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000096', 小売店_id => 30090, purchased_at => '2026-12-21 14:02+09', currency => 'jpy', lines => '[{"個別資料_id": 30074}]', new_store_location => '中野') $$),
    '22023  | a new store''s Japanese name, location and country need its English name, and a 小売店_id takes none',
    'new store: a location with a 小売店_id is refused'
);
SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000097', 小売店_id => NULL, purchased_at => '2026-12-21 14:03+09', currency => 'jpy', lines => '[{"個別資料_id": 30074}]', new_store_english_name => '   ') $$),
    '22023  | a new store needs an English name: the one given is blank',
    'new store: a blank name is refused'
);
SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000098', 小売店_id => NULL, purchased_at => '2026-12-21 14:04+09', currency => 'jpy', lines => '[{"個別資料_id": 30074}]', new_store_english_name => chr(12288) || chr(12288)) $$),
    '22023  | a new store needs an English name: the one given is blank',
    'New store name of full-width spaces: 22023, says blank (#246)'
);
SELECT is(
    (SELECT count(*)::integer FROM 購入 WHERE purchased_at BETWEEN '2026-12-21 14:00+09' AND '2026-12-21 14:04+09')
        + (SELECT count(*)::integer FROM 小売店 WHERE english_name = '別の店'),
    0,
    'new store: a refused call writes no 購入 and no 小売店'
);

--
-- Stores: names and time zones (D9, D10)
--

SELECT throws_ok(
    $$ INSERT INTO 小売店 (english_name) VALUES ('試験書店') $$,
    '23505', NULL, 'Same English name and location rejected: 23505'
);
SELECT is(
    (SELECT time_zone FROM 小売店 WHERE id = 30090),
    'Asia/Tokyo',
    'Japanese store: Asia/Tokyo, from its country'
);
SELECT is(
    (SELECT time_zone FROM 小売店 WHERE id = 30091),
    'America/Los_Angeles',
    'American store: America/Los_Angeles, from its country'
);
INSERT INTO 小売店 (id, english_name, store_location, country, time_zone)
VALUES (30092, 'Kinokuniya', 'New York', 'us', 'America/New_York');
SELECT is(
    (SELECT time_zone FROM 小売店 WHERE id = 30092),
    'America/New_York',
    'Zone set by hand: America/New_York'
);
SELECT throws_ok(
    $$ UPDATE 小売店 SET time_zone = 'Pacific Time' WHERE id = 30091 $$,
    '22023', NULL, 'Not a time zone: 22023'
);
SELECT matches(
    pg_temp.err($$ INSERT INTO 小売店 (english_name, country) VALUES ('Toronto Books', 'ca') $$),
    '^23502 .*Toronto Books',
    'A country with several zones: 23502 naming the store'
);

--
-- is_followed: discovery's followed-series rule (D8)
--

INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント, 連載状況) VALUES
(30401, '完結試験', '完結試験', '完結'),
(30402, '打切試験', '打切試験', '打ち切り'),
(30403, '英語試験', '英語試験', '連載中'),
(30404, '未刊試験', '未刊試験', '連載中');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(30421, 30401, 'ja', true, '完結試験. ja'),
(30422, 30402, 'ja', true, '打切試験. ja'),
(30423, 30403, 'en', true, '英語試験. en'),
(30424, 30404, 'ja', true, '未刊試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES
(30421, '単行本'), (30422, '単行本'), (30423, '単行本'), (30424, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(30431, 30421, '単行本', '1'),
(30432, 30422, '単行本', '1'),
(30433, 30423, '単行本', '1'),
(30434, 30424, '単行本', '1');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示) VALUES
(30441, 30431, '冊子', 30000, '通常版'),
(30442, 30432, '冊子', 30000, '通常版'),
(30443, 30433, '冊子', 30000, '通常版');
SELECT results_eq(
    $$ SELECT w.id, is_followed(w) FROM 著作 AS w
       WHERE w.id IN (30010, 30401, 30402, 30403, 30404) ORDER BY w.id $$,
    $$ VALUES (30010, true), (30401, false), (30402, false), (30403, false), (30404, false) $$,
    'is_followed: ongoing, finished (完結), cancelled (打ち切り), no ja 表現形, no 体現形'
);

--
-- Grants
--

SELECT pg_temp.as_role(
    'authenticated', '{"role":"authenticated","aal":"aal2"}',
    $q$ SELECT record_purchase(
        op_id => '30000000-0000-4000-8000-000000000200', 小売店_id => 30090,
        purchased_at => '2026-12-20 18:00+09', currency => 'jpy',
        lines => '[
            {"個別資料_id": 30066, "price": 300, "discounts": [{"amount": 30}]},
            {"isbn": "9784065304006"},
            {"isbn": "9784065303009", "price": 400},
            {"uncatalogued": {"kind": "bag", "label": "レジ袋"}, "price": 5}
        ]',
        taxes => '[{"rate": 10, "tax": 64, "base": 705, "base_includes_tax": true}]',
        discount_program_id => 30095
    ) $q$
);
SELECT results_eq(
    $$ SELECT
           (SELECT count(*)::integer FROM purchase_item AS i JOIN purchase_line AS l ON l.id = i.purchase_line_id WHERE l.購入_id = o.購入_id),
           (SELECT count(*)::integer FROM purchase_discount_program AS pp WHERE pp.購入_id = o.購入_id),
           (SELECT count(*)::integer FROM purchase_line_uncatalogued AS u JOIN purchase_line AS l ON l.id = u.purchase_line_id WHERE l.購入_id = o.購入_id),
           (SELECT row(b.base, b.base_includes_tax)::text FROM purchase_tax_base AS b WHERE b.購入_id = o.購入_id)
       FROM purchase_op AS o WHERE o.op_id = '30000000-0000-4000-8000-000000000200' $$,
    $$ VALUES (2, 1, 1, '(705.00,t)') $$,
    'grants record_purchase: Owner records a purchase (aal2): a copy line and a new copy, a program discount, a bag, a tax base'
);
SELECT is(
    (SELECT count(*)::integer FROM shop_add_state WHERE isbn = '9784065303009' AND state = 'queued'),
    1,
    'grants record_purchase: the owner''s unknown-ISBN line queued an add'
);
SELECT is(
    (SELECT row(io.source, io.created_by, c.status, ro.source, ro.originated_at = t.created_at)::text
     FROM 個別資料 AS c
     JOIN item_origin AS io ON io.個別資料_id = c.id
     JOIN 体現形 AS t ON t.id = c.体現形_id
     JOIN release_origin AS ro ON ro.体現形_id = t.id
     WHERE c.体現形_id = 30042 AND c.id <> 30054),
    '(checkout,authenticated,duplicate,manual,t)',
    'A second copy at checkout: item_origin checkout, created_by authenticated; 体現形 origin unchanged (manual)'
);
SELECT is(
    ARRAY[
        has_table_privilege('authenticated', 'discount_program', 'SELECT'),
        has_table_privilege('authenticated', 'discount_program_store', 'SELECT'),
        has_table_privilege('authenticated', 'purchase_line', 'INSERT'),
        has_table_privilege('authenticated', 'purchase_line', 'UPDATE'),
        has_table_privilege('authenticated', 'discount_program', 'INSERT'),
        has_table_privilege('discovery_worker', 'purchase_line', 'SELECT'),
        has_table_privilege('discovery_worker', 'purchase_line', 'INSERT'),
        -- discount-plan D5: programs saved in the app, through
        -- save_discount_program, which runs as the caller.
        has_table_privilege('authenticated', 'discount_program', 'UPDATE'),
        has_table_privilege('authenticated', 'discount_program', 'DELETE'),
        -- (has_table_privilege with a list is true if any one is held.)
        has_table_privilege('authenticated', 'discount_program_rate', 'SELECT')
        AND has_table_privilege('authenticated', 'discount_program_rate', 'INSERT')
        AND has_table_privilege('authenticated', 'discount_program_rate', 'UPDATE')
        AND has_table_privilege('authenticated', 'discount_program_rate', 'DELETE'),
        has_table_privilege('authenticated', 'discount_program_store', 'INSERT')
        AND has_table_privilege('authenticated', 'discount_program_store', 'DELETE'),
        has_table_privilege('authenticated', 'discount_program_store', 'UPDATE'),
        has_table_privilege('authenticated', 'purchase_discount_program', 'SELECT')
        AND has_table_privilege('authenticated', 'purchase_discount_program', 'INSERT'),
        has_table_privilege('authenticated', 'purchase_discount_program', 'UPDATE'),
        has_table_privilege('discovery_worker', 'discount_program_rate', 'SELECT'),
        -- By name, so the check holds across purchase-transaction-number's
        -- added argument.
        has_function_privilege('authenticated', 'save_discount_program'::regproc, 'EXECUTE'),
        has_function_privilege('discovery_worker', 'save_discount_program'::regproc, 'EXECUTE')
    ],
    ARRAY[true, true, true, false, true, true, false, true, false, true, true, false, true, false, false, true, false],
    'grants: the owner reads and saves programs and inserts lines; the worker reads lines only'
);
SELECT pg_temp.as_role(
    'authenticated', '{"role":"authenticated","aal":"aal2"}',
    $q$ SELECT save_discount_program(NULL, 'Owner''s plan', 5, ARRAY[30090]) $q$
);
SELECT results_eq(
    $$ SELECT x.rate, ARRAY(SELECT s.小売店_id FROM discount_program_store AS s WHERE s.discount_program_id = p.id)
       FROM discount_program AS p JOIN discount_program_rate AS x ON x.discount_program_id = p.id
       WHERE p.name = 'Owner''s plan' $$,
    $$ VALUES (5::numeric, ARRAY[30090]) $$,
    'grants save_discount_program: the owner (aal2) saves a plan with its rate and store'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('anon', '{"role":"anon"}', $q$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000201', 小売店_id => 30090, purchased_at => '2026-12-20 18:01+09', currency => 'jpy', lines => '[{"個別資料_id": 30067}]') $q$) $$) ~ '^42501 ',
    true,
    'grants record_purchase: anon is refused (42501)'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}', $q$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000202', 小売店_id => 30090, purchased_at => '2026-12-20 18:02+09', currency => 'jpy', lines => '[{"個別資料_id": 30067}]') $q$) $$) ~ '^42501 ',
    true,
    'grants record_purchase: discovery_worker is refused (42501)'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal1"}', $q$ SELECT require_second_factor(); SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000203', 小売店_id => 30090, purchased_at => '2026-12-20 18:03+09', currency => 'jpy', lines => '[{"個別資料_id": 30067}]') $q$) $$) ~ '^42501 ',
    true,
    'grants record_purchase: Other roles cannot record a purchase (aal1 is refused, 42501)'
);
SELECT is(
    (SELECT count(*)::integer FROM 購入 WHERE purchased_at BETWEEN '2026-12-20 18:01+09' AND '2026-12-20 18:03+09'),
    0,
    'grants record_purchase: no 購入 written by a refused call'
);

SELECT pg_temp.as_role(
    'authenticated', '{"role":"authenticated","aal":"aal2"}',
    $q$ SELECT record_purchase(
        op_id => '30000000-0000-4000-8000-000000000204', 小売店_id => NULL,
        purchased_at => '2026-12-20 18:04+09', currency => 'jpy', lines => '[{"個別資料_id": 30074}]',
        new_store_english_name => 'Owner''s New Store', new_store_country => 'us'
    ) $q$
);
SELECT is(
    (SELECT count(*)::integer FROM 購入 AS p JOIN 小売店 AS s ON s.id = p.小売店_id
     WHERE p.purchased_at = '2026-12-20 18:04+09' AND s.english_name = 'Owner''s New Store'
        AND s.store_location IS NULL AND s.time_zone = 'America/Los_Angeles'),
    1,
    'grants record_purchase: the owner (aal2) records a purchase at a new store, in its country''s zone'
);

SELECT pg_temp.as_role(
    'authenticated', '{"role":"authenticated","aal":"aal2"}',
    $q$ INSERT INTO shop_add (op_id, title) VALUES ('30000000-0000-4000-8000-000000000210', '購入試験 2') $q$
);
SELECT is(
    (SELECT state FROM shop_add_state WHERE op_id = '30000000-0000-4000-8000-000000000210'),
    'queued',
    'grants shop_add: Owner queues an add'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}', $q$ INSERT INTO shop_add (op_id, title) VALUES ('30000000-0000-4000-8000-000000000211', 'x') $q$) $$) ~ '^42501 ',
    true,
    'grants shop_add: Worker cannot queue an add (42501)'
);
SELECT is(
    ARRAY[
        has_table_privilege('authenticated', 'shop_add', 'UPDATE'),
        has_table_privilege('authenticated', 'shop_add', 'DELETE'),
        has_table_privilege('authenticated', 'shop_add_kept', 'UPDATE'),
        has_table_privilege('authenticated', 'shop_add_kept', 'DELETE'),
        has_table_privilege('authenticated', 'shop_add_added', 'UPDATE'),
        has_table_privilege('authenticated', 'shop_add_added', 'DELETE'),
        has_table_privilege('authenticated', 'shop_add_purchase', 'UPDATE'),
        has_table_privilege('authenticated', 'shop_add_purchase', 'DELETE'),
        has_table_privilege('authenticated', 'shop_add', 'INSERT'),
        has_table_privilege('authenticated', 'shop_add_purchase', 'INSERT'),
        has_table_privilege('authenticated', 'shop_add_kept', 'INSERT'),
        has_table_privilege('authenticated', 'shop_add_withdrawn', 'SELECT'),
        has_table_privilege('authenticated', 'shop_add_withdrawn', 'INSERT'),
        has_table_privilege('authenticated', 'shop_add_kept_publisher', 'SELECT'),
        has_table_privilege('authenticated', 'shop_add_kept_publisher', 'INSERT'),
        has_table_privilege('authenticated', 'shop_add_publisher_choice', 'SELECT'),
        has_table_privilege('authenticated', 'shop_add_publisher_choice', 'INSERT'),
        has_table_privilege('discovery_worker', 'shop_add_withdrawn', 'SELECT'),
        has_table_privilege('discovery_worker', 'shop_add_kept_publisher', 'SELECT'),
        has_table_privilege('discovery_worker', 'shop_add_publisher_choice', 'SELECT')
    ],
    ARRAY[
        false, false, false, false, false, false, false, false,
        true, true, false,
        true, false, true, false, true, false,
        true, true, true
    ],
    'grants: the owner inserts adds and purchases and changes nothing after; reads the new tables; the worker reads them'
);
SELECT pg_temp.as_role(
    'authenticated', '{"role":"authenticated","aal":"aal2"}',
    $q$ INSERT INTO shop_add (op_id, title) VALUES ('30000000-0000-4000-8000-000000000212', '二度送信 owner')
        ON CONFLICT (op_id) DO NOTHING $q$
);
SELECT pg_temp.as_role(
    'authenticated', '{"role":"authenticated","aal":"aal2"}',
    $q$ INSERT INTO shop_add (op_id, title) VALUES ('30000000-0000-4000-8000-000000000212', '二度送信 owner')
        ON CONFLICT (op_id) DO NOTHING $q$
);
SELECT is(
    (SELECT count(*)::integer FROM shop_add WHERE op_id = '30000000-0000-4000-8000-000000000212'),
    1,
    'grants shop_add: the owner''s replayed add writes once at aal2'
);

--
-- Transaction numbers (purchase-transaction-number D1, D2, D4, D6, D12)
--

-- Runs a statement that returns an integer, or NULL when it raises, so a
-- call this file's migration hasn't made possible fails its assertion
-- rather than the file.
CREATE FUNCTION pg_temp.try_int(statement text)
RETURNS integer
LANGUAGE plpgsql
AS $$
DECLARE
    v integer;
BEGIN
    EXECUTE statement INTO v;
    RETURN v;
EXCEPTION
    WHEN OTHERS THEN
        RETURN NULL;
END;
$$;

SELECT has_function(
    'public', 'record_purchase',
    ARRAY[
        'uuid', 'integer', 'timestamp with time zone', 'currency', 'jsonb', 'numeric', 'jsonb', 'boolean',
        'boolean', 'boolean', 'text', 'text', 'text', 'territory', 'integer', 'boolean', 'text'
    ],
    'record_purchase takes store_transaction_id, last'
);
SELECT hasnt_function(
    'public', 'record_purchase',
    ARRAY[
        'uuid', 'integer', 'timestamp with time zone', 'currency', 'jsonb', 'numeric', 'jsonb', 'boolean',
        'boolean', 'boolean', 'text', 'text', 'text', 'territory', 'integer', 'boolean'
    ],
    'record_purchase without store_transaction_id is dropped (no overload)'
);
SELECT has_function(
    'public', 'save_discount_program', ARRAY['integer', 'text', 'numeric', 'integer[]', 'text', 'text', 'jsonb'],
    'save_discount_program takes member_number, then notes and fee_changes, last (plan-fees D1)'
);
SELECT hasnt_function(
    'public', 'save_discount_program', ARRAY['integer', 'text', 'numeric', 'integer[]', 'text'],
    'save_discount_program without notes and fee_changes is dropped (no overload)'
);
SELECT is(
    (SELECT array_agg(p.proname::text || '=' || has_function_privilege('anon', p.oid, 'EXECUTE') ORDER BY p.proname)
     FROM pg_proc AS p
     WHERE p.proname IN ('record_purchase', 'save_discount_program', 'clean_printed_number')),
    ARRAY['clean_printed_number=false', 'record_purchase=false', 'save_discount_program=false'],
    'grants: anon executes none of record_purchase, save_discount_program and clean_printed_number'
);

-- Two receipts in one second, numbered.
SELECT is(
    ARRAY[
        pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000500', 小売店_id => 30090, purchased_at => '2026-12-28 14:05:09+09', currency => 'jpy', lines => '[{"uncatalogued": {"kind": "goods", "label": "しおり"}, "price": 100}]', store_transaction_id => '0123') $$),
        pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000501', 小売店_id => 30090, purchased_at => '2026-12-28 14:05:09+09', currency => 'jpy', lines => '[{"uncatalogued": {"kind": "goods", "label": "しおり"}, "price": 100}]', store_transaction_id => '0124') $$)
    ],
    ARRAY['ok', 'ok'],
    'Two receipts in one second, numbered 0123 and 0124: both calls succeed'
);
SELECT results_eq(
    $$ SELECT store_transaction_id FROM 購入 WHERE 小売店_id = 30090 AND purchased_at = '2026-12-28 14:05:09+09' ORDER BY 1 $$,
    $$ VALUES ('0123'), ('0124') $$,
    'Two receipts in one second, numbered: two 購入, numbered 0123 and 0124'
);

-- One numbered, one not.
SELECT is(
    ARRAY[
        pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000502', 小売店_id => 30090, purchased_at => '2026-12-28 14:06:00+09', currency => 'jpy', lines => '[{"uncatalogued": {"kind": "goods", "label": "しおり"}, "price": 100}]') $$),
        pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000503', 小売店_id => 30090, purchased_at => '2026-12-28 14:06:00+09', currency => 'jpy', lines => '[{"uncatalogued": {"kind": "goods", "label": "しおり"}, "price": 100}]', store_transaction_id => '0124') $$)
    ],
    ARRAY['ok', 'ok'],
    'One numbered, one not: both calls succeed'
);
SELECT results_eq(
    $$ SELECT store_transaction_id FROM 購入 WHERE 小売店_id = 30090 AND purchased_at = '2026-12-28 14:06:00+09' ORDER BY 1 NULLS FIRST $$,
    $$ VALUES (NULL::text), ('0124') $$,
    'One numbered, one not: both recorded, the first with no number'
);

-- The same number twice: the natural key's 23505, nothing written.
SELECT matches(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000504', 小売店_id => 30090, purchased_at => '2026-12-28 14:05:09+09', currency => 'jpy', lines => '[{"uncatalogued": {"kind": "goods", "label": "しおり"}, "price": 100}]', store_transaction_id => '0123') $$),
    '^23505 .*購入_natural_key',
    'The same number twice at one store and second: 23505 on 購入_natural_key'
);
SELECT is(
    (SELECT count(*)::integer FROM purchase_op WHERE op_id = '30000000-0000-4000-8000-000000000504')
    + (SELECT count(*)::integer FROM 購入 WHERE 小売店_id = 30090 AND purchased_at = '2026-12-28 14:05:09+09'),
    2,
    'The same number twice: nothing of the second written (no op, still two 購入)'
);

-- Cleaning: a blank number is none; full-width digits with U+3000 around.
SELECT is(
    ARRAY[
        pg_temp.err(format($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000505', 小売店_id => 30090, purchased_at => '2026-12-28 15:00:00+09', currency => 'jpy', lines => '[{"uncatalogued": {"kind": "goods", "label": "しおり"}, "price": 100}]', store_transaction_id => %L) $$, chr(12288) || chr(12288))),
        pg_temp.err(format($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000506', 小売店_id => 30090, purchased_at => '2026-12-28 15:01:00+09', currency => 'jpy', lines => '[{"uncatalogued": {"kind": "goods", "label": "しおり"}, "price": 100}]', store_transaction_id => %L) $$, chr(12288) || '０１２３' || chr(12288)))
    ],
    ARRAY['ok', 'ok'],
    'A blank number and a full-width one: both calls succeed'
);
SELECT results_eq(
    $$ SELECT store_transaction_id FROM 購入 WHERE 小売店_id = 30090 AND purchased_at IN ('2026-12-28 15:00:00+09', '2026-12-28 15:01:00+09') ORDER BY purchased_at $$,
    $$ VALUES (NULL::text), ('0123') $$,
    'Two full-width spaces are no number; 「　０１２３　」 is stored as 0123'
);

-- A number longer than the board's 40 characters is refused (23514).
SELECT matches(
    pg_temp.err(format($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000509', 小売店_id => 30090, purchased_at => '2026-12-28 15:02:00+09', currency => 'jpy', lines => '[{"uncatalogued": {"kind": "goods", "label": "しおり"}, "price": 100}]', store_transaction_id => %L) $$, repeat('1', 41))),
    '^23514 .*購入_store_transaction_id_length',
    'A receipt number of 41 characters: 23514 on 購入_store_transaction_id_length'
);

-- The same number on another day.
SELECT is(
    pg_temp.err($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000507', 小売店_id => 30090, purchased_at => '2026-12-27 14:05:09+09', currency => 'jpy', lines => '[{"uncatalogued": {"kind": "goods", "label": "しおり"}, "price": 100}]', store_transaction_id => '0123') $$),
    'ok',
    'The same number on another day: the call succeeds'
);
SELECT results_eq(
    $$ SELECT purchased_at FROM 購入
       WHERE 小売店_id = 30090 AND store_transaction_id = '0123'
           AND purchased_at IN ('2026-12-27 14:05:09+09', '2026-12-28 14:05:09+09')
       ORDER BY 1 $$,
    $$ VALUES ('2026-12-27 14:05:09+09'::timestamptz), ('2026-12-28 14:05:09+09'::timestamptz) $$,
    'The same number on another day: both recorded'
);

-- Replayed with a number: one 購入, both calls return its id.
INSERT INTO r
SELECT 'num_replay', pg_temp.try_int($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000508', 小売店_id => 30090, purchased_at => '2026-12-29 10:00:00+09', currency => 'jpy', lines => '[{"uncatalogued": {"kind": "goods", "label": "しおり"}, "price": 100}]', store_transaction_id => '0125') $$);
SELECT ok(
    pg_temp.try_int($$ SELECT record_purchase(op_id => '30000000-0000-4000-8000-000000000508', 小売店_id => 30090, purchased_at => '2026-12-29 10:00:00+09', currency => 'jpy', lines => '[{"uncatalogued": {"kind": "goods", "label": "しおり"}, "price": 100}]', store_transaction_id => '0125') $$)
        = (SELECT v FROM r WHERE k = 'num_replay')
    AND (SELECT array_agg(id) FROM 購入 WHERE 小売店_id = 30090 AND store_transaction_id = '0125')
        = ARRAY[(SELECT v FROM r WHERE k = 'num_replay')],
    'Replayed with a number: one 購入 numbered 0125, and both calls return its id'
);

-- A discount program's member number, saved with the program (D4, D6).
INSERT INTO r
SELECT 'member_plan', pg_temp.try_int(format(
    $$ SELECT save_discount_program(NULL, 'Member card plan', 10, ARRAY[30093], member_number => %L) $$,
    '１２３４' || chr(12288) || '５６７８'
));
SELECT isnt((SELECT v FROM r WHERE k = 'member_plan'), NULL, 'save_discount_program with a member number succeeds');
SELECT is(
    (SELECT m.member_number FROM discount_program_member_number AS m
     WHERE m.discount_program_id = (SELECT v FROM r WHERE k = 'member_plan')),
    '1234 5678',
    'A member number is recorded: 「１２３４　５６７８」 reads 1234 5678'
);
CREATE TEMP TABLE member_rows AS
SELECT m.ctid::text AS c FROM discount_program_member_number AS m
WHERE m.discount_program_id = (SELECT v FROM r WHERE k = 'member_plan');
SELECT pg_temp.try_int(format(
    $$ SELECT save_discount_program(%s, 'Member card plan', 10, ARRAY[30093], member_number => '1234 5678') $$,
    (SELECT v FROM r WHERE k = 'member_plan')
));
SELECT set_eq(
    $$ SELECT m.ctid::text AS c FROM discount_program_member_number AS m
       WHERE m.discount_program_id = (SELECT v FROM r WHERE k = 'member_plan') $$,
    $$ SELECT c FROM member_rows $$,
    'The same member number saved again: no row written'
);
SELECT pg_temp.try_int(format(
    $$ SELECT save_discount_program(%s, 'Member card plan', 10, ARRAY[30093], member_number => NULL) $$,
    (SELECT v FROM r WHERE k = 'member_plan')
));
SELECT is(
    (SELECT count(*)::integer FROM discount_program_member_number AS m
     WHERE m.discount_program_id = (SELECT v FROM r WHERE k = 'member_plan')),
    0,
    'A blank member number removes it: saved with none, the program has no member-number row'
);
SELECT is(
    (SELECT count(*)::integer FROM discount_program_member_number AS m
     WHERE m.discount_program_id = (SELECT v FROM r WHERE k = 'plan')),
    0,
    'A program without a member number: no row (saved by four arguments, as the earlier app does)'
);
SELECT pg_temp.err(format(
    $$ INSERT INTO discount_program_member_number (discount_program_id, member_number) VALUES (%s, '０００１－２３') $$,
    (SELECT v FROM r WHERE k = 'plan')
));
SELECT is(
    (SELECT m.member_number FROM discount_program_member_number AS m
     WHERE m.discount_program_id = (SELECT v FROM r WHERE k = 'plan')),
    '0001-23',
    'A member number written directly is cleaned by the trigger: full-width digits and hyphen read 0001-23'
);
SELECT matches(
    pg_temp.err(format(
        $$ INSERT INTO discount_program_member_number (discount_program_id, member_number) VALUES (%s, %L) $$,
        (SELECT v FROM r WHERE k = 'member_plan'), chr(12288)
    )),
    '^23502 ',
    'A blank member number written directly is refused (NOT NULL after cleaning)'
);
SELECT matches(
    pg_temp.err(format(
        $$ SELECT save_discount_program(%s, 'Member card plan', 10, ARRAY[30093], member_number => %L) $$,
        (SELECT v FROM r WHERE k = 'member_plan'), repeat('1', 41)
    )),
    '^23514 .*discount_program_member_number_member_number_length',
    'A member number of 41 characters: 23514 on discount_program_member_number_member_number_length'
);

--
-- Plan fees: a program's paid periods and notes, saved by
-- save_discount_program (plan-fees D1, D2, D8)
--

-- Runs a statement and returns "SQLSTATE HINT | message" of the error it
-- raises, or 'ok': the HINT names the fee_changes entry refused.
CREATE FUNCTION pg_temp.err_hint(statement text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v_hint text;
    v_message text;
    v_state text;
BEGIN
    EXECUTE statement;
    RETURN 'ok';
EXCEPTION
    WHEN OTHERS THEN
        GET STACKED DIAGNOSTICS
            v_hint = PG_EXCEPTION_HINT, v_message = MESSAGE_TEXT, v_state = RETURNED_SQLSTATE;
        RETURN v_state || ' ' || coalesce(v_hint, '') || ' | ' || v_message;
END;
$$;

-- Saves the Kinokuniya member program as it stands (no rate, Kinokuniya SF,
-- member number 0001-23) with the given fee changes and notes; returns
-- pg_temp.err_hint's result.
CREATE FUNCTION pg_temp.save_plan(fee_changes text, notes text DEFAULT NULL)
RETURNS text
LANGUAGE sql
AS $$
    SELECT pg_temp.err_hint(format(
        $f$ SELECT save_discount_program(%s, 'Kinokuniya member', NULL, ARRAY[30091],
                member_number => '0001-23', notes => %L, fee_changes => %L::jsonb) $f$,
        (SELECT v FROM r WHERE k = 'plan'), notes, fee_changes
    ));
$$;

-- The program's periods, oldest first, as text.
CREATE FUNCTION pg_temp.plan_fees()
RETURNS text
LANGUAGE sql
AS $$
    SELECT coalesce(string_agg(
        format('%s..%s %s %s%s', f.period_start, f.period_end, f.currency, f.amount, coalesce(' ' || f.notes, '')),
        '; ' ORDER BY f.period_start
    ), '')
    FROM discount_program_fee AS f
    WHERE f.discount_program_id = (SELECT v FROM r WHERE k = 'plan');
$$;

-- F1: a year's membership recorded.
SELECT is(
    pg_temp.save_plan($$ [{"period_start": "2026-12-19", "period_end": "2027-12-18", "currency": "usd",
                          "amount": 25.00, "notes": "renewed at SF"}] $$),
    'ok',
    'F1: a period added to the Kinokuniya member program: the call succeeds'
);
SELECT is(
    pg_temp.plan_fees(),
    '2026-12-19..2027-12-18 usd 25.00 renewed at SF',
    'F1: the program has the period 2026-12-19 to 2027-12-18, $25.00, with its notes'
);
SELECT is(
    (SELECT s.fees FROM discount_program_savings AS s
     WHERE s.discount_program_id = (SELECT v FROM r WHERE k = 'plan') AND s.year = 2026 AND s.currency = 'usd'),
    25.00,
    'F1: discount_program_savings gives fees of 25.00 for the program in 2026 in usd'
);

-- F2: the next year renewed.
SELECT is(
    pg_temp.save_plan($$ [{"period_start": "2027-12-19", "period_end": "2028-12-18", "currency": "usd",
                          "amount": 25.00}] $$),
    'ok',
    'F2: the next year added: the call succeeds'
);
SELECT is(
    pg_temp.plan_fees(),
    '2026-12-19..2027-12-18 usd 25.00 renewed at SF; 2027-12-19..2028-12-18 usd 25.00',
    'F2: the program has both periods'
);

-- F3: an overlapping period refused, by the function and by the constraint.
SELECT matches(
    pg_temp.save_plan($$ [{"period_start": "2027-06-01", "period_end": "2028-05-31", "currency": "usd",
                          "amount": 25.00}] $$),
    '^23P01 fee_changes\[0\] ',
    'F3: a period overlapping another: 23P01, HINT fee_changes[0]'
);
SELECT matches(
    pg_temp.err(format(
        $$ INSERT INTO discount_program_fee (discount_program_id, period_start, period_end, currency, amount)
           VALUES (%s, '2027-06-01', '2028-05-31', 'usd', 25.00) $$,
        (SELECT v FROM r WHERE k = 'plan')
    )),
    '^23P01 .*discount_program_fee_no_overlap',
    'F3: an overlapping period inserted directly: 23P01 on discount_program_fee_no_overlap'
);
SELECT is(
    pg_temp.plan_fees(),
    '2026-12-19..2027-12-18 usd 25.00 renewed at SF; 2027-12-19..2028-12-18 usd 25.00',
    'F3: an overlapping period refused: nothing written'
);

-- F4: a period that ends before it starts, or costs nothing, or a fraction of
-- a yen.
SELECT is(
    ARRAY[
        pg_temp.save_plan($$ [{"period_start": "2027-01-01", "period_end": "2026-12-31", "currency": "usd",
                              "amount": 25.00}] $$) ~ '^23514 fee_changes\[0\] ',
        pg_temp.save_plan($$ [{"period_start": "2030-02-01", "period_end": "2031-01-31", "currency": "usd",
                              "amount": 0}] $$) ~ '^23514 fee_changes\[0\] ',
        pg_temp.save_plan($$ [{"period_start": "2030-02-01", "period_end": "2031-01-31", "currency": "jpy",
                              "amount": 1000.50}] $$) ~ '^23514 fee_changes\[0\] ',
        pg_temp.save_plan($$ [{"period_start": "2030-02-01", "period_end": "2031-01-31", "currency": "usd",
                              "amount": 0.004}] $$) ~ '^23514 fee_changes\[0\] '
    ],
    ARRAY[true, true, true, true],
    'F4: a period ending before it starts, an amount of 0, ¥1000.50, $0.004 (0.00 to the cent): each 23514, HINT fee_changes[0]'
);
SELECT is(
    pg_temp.plan_fees(),
    '2026-12-19..2027-12-18 usd 25.00 renewed at SF; 2027-12-19..2028-12-18 usd 25.00',
    'F4: those periods refused: nothing written'
);

-- F5: a mistaken period corrected, its start included; then, in one call, a
-- period changed onto the days of one deleted after it in the list.
SELECT is(
    ARRAY[
        pg_temp.save_plan($$ [{"original_start": "2026-12-19", "period_start": "2026-12-19", "period_end": "2027-12-18",
                              "currency": "usd", "amount": 52.00, "notes": "renewed at SF"}] $$),
        pg_temp.save_plan($$ [{"original_start": "2026-12-19", "period_start": "2026-12-11", "period_end": "2027-12-10",
                              "currency": "usd", "amount": 25.00}] $$)
    ],
    ARRAY['ok', 'ok'],
    'F5: a period changed to $52.00, then to start 2026-12-11, end 2027-12-10, $25.00: both calls succeed'
);
SELECT is(
    pg_temp.plan_fees(),
    '2026-12-11..2027-12-10 usd 25.00; 2027-12-19..2028-12-18 usd 25.00',
    'F5: the corrected period is the only one in its place, at $25.00; the next year untouched'
);
SELECT is(
    pg_temp.save_plan($$ [{"original_start": "2026-12-11", "period_start": "2026-12-11", "period_end": "2028-01-31",
                          "currency": "usd", "amount": 25.00},
                         {"original_start": "2027-12-19", "delete": true}] $$),
    'ok',
    'F5: in one call, a period extended over the days of one deleted: the call succeeds (the final set is checked)'
);
SELECT is(
    pg_temp.plan_fees(),
    '2026-12-11..2028-01-31 usd 25.00',
    'F5: the extended period alone remains'
);

-- F6: a period deleted; the others and the program's purchases unchanged.
SELECT is(
    pg_temp.save_plan($$ [{"period_start": "2028-02-01", "period_end": "2029-01-31", "currency": "usd", "amount": 25.00},
                         {"period_start": "2029-02-01", "period_end": "2030-01-31", "currency": "usd", "amount": 25.00}] $$),
    'ok',
    'F6: two periods added in one call'
);
CREATE TEMP TABLE fee_kept AS
SELECT f.ctid::text || ' ' || f.xmin::text AS c FROM discount_program_fee AS f
WHERE f.discount_program_id = (SELECT v FROM r WHERE k = 'plan') AND f.period_start <> '2028-02-01'
UNION ALL
SELECT pp.ctid::text || ' ' || pp.xmin::text FROM purchase_discount_program AS pp
WHERE pp.discount_program_id = (SELECT v FROM r WHERE k = 'plan');
SELECT is(
    pg_temp.save_plan($$ [{"original_start": "2028-02-01", "delete": true}] $$),
    'ok',
    'F6: the period starting 2028-02-01 deleted: the call succeeds'
);
SELECT set_eq(
    $$ SELECT f.ctid::text || ' ' || f.xmin::text AS c FROM discount_program_fee AS f
       WHERE f.discount_program_id = (SELECT v FROM r WHERE k = 'plan')
       UNION ALL
       SELECT pp.ctid::text || ' ' || pp.xmin::text FROM purchase_discount_program AS pp
       WHERE pp.discount_program_id = (SELECT v FROM r WHERE k = 'plan') $$,
    $$ SELECT c FROM fee_kept $$,
    'F6: the deleted period is gone; the other periods and the program''s purchases are the same rows, unwritten'
);

-- F7: an unknown program, an unknown period, an entry repeated or malformed.
SELECT is(
    ARRAY[
        pg_temp.err_hint($$ SELECT save_discount_program(30999, 'Nobody', NULL, NULL, NULL, NULL,
            '[{"period_start": "2031-01-01", "period_end": "2031-12-31", "currency": "usd", "amount": 25.00}]') $$)
        ~ '^22023 ',
        pg_temp.save_plan($$ [{"original_start": "2020-01-01", "period_start": "2020-01-01", "period_end": "2020-12-31",
                              "currency": "usd", "amount": 25.00}] $$) ~ '^22023 fee_changes\[0\] ',
        pg_temp.save_plan($$ [{"original_start": "2020-01-01", "delete": true}] $$) ~ '^22023 fee_changes\[0\] ',
        pg_temp.save_plan($$ [{"original_start": "2026-12-11", "delete": true},
                             {"original_start": "2026-12-11", "delete": true}] $$) ~ '^22023 fee_changes\[1\] ',
        pg_temp.save_plan($$ [{"period_start": "2031-01-01", "currency": "usd", "amount": 25.00}] $$)
        ~ '^22023 fee_changes\[0\] '
    ],
    ARRAY[true, true, true, true, true],
    'F7: an unknown program, a change or delete of a period the program lacks, one original_start twice, an entry with no end: each 22023, HINT the entry'
);
SELECT is(
    pg_temp.plan_fees(),
    '2026-12-11..2028-01-31 usd 25.00; 2029-02-01..2030-01-31 usd 25.00',
    'F7: those calls refused: nothing written'
);

-- F8: the same change sent twice writes nothing the second time.
SELECT is(
    pg_temp.save_plan($$ [{"original_start": "2029-02-01", "period_start": "2029-02-01", "period_end": "2030-01-31",
                          "currency": "usd", "amount": 25, "notes": "renewed online"}] $$),
    'ok',
    'F8: a period''s notes changed: the call succeeds'
);
CREATE TEMP TABLE fee_rows AS
SELECT f.ctid::text || ' ' || f.xmin::text AS c FROM discount_program_fee AS f
WHERE f.discount_program_id = (SELECT v FROM r WHERE k = 'plan');
SELECT is(
    pg_temp.save_plan($$ [{"original_start": "2029-02-01", "period_start": "2029-02-01", "period_end": "2030-01-31",
                          "currency": "usd", "amount": 25.00, "notes": "renewed online"}] $$),
    'ok',
    'F8: the same change sent again: the call succeeds'
);
SELECT set_eq(
    $$ SELECT f.ctid::text || ' ' || f.xmin::text AS c FROM discount_program_fee AS f
       WHERE f.discount_program_id = (SELECT v FROM r WHERE k = 'plan') $$,
    $$ SELECT c FROM fee_rows $$,
    'F8: the same change sent again: no period row written (ctid and xmin unchanged)'
);

-- N1: notes saved, trimmed, and removed by a blank.
SELECT pg_temp.save_plan(NULL, chr(12288) || 'card in wallet ');
SELECT is(
    (SELECT p.notes FROM discount_program AS p WHERE p.id = (SELECT v FROM r WHERE k = 'plan')),
    'card in wallet',
    'N1: a program''s notes saved, trimmed of white space'
);
SELECT pg_temp.save_plan(NULL, chr(12288));
SELECT is(
    (SELECT p.notes FROM discount_program AS p WHERE p.id = (SELECT v FROM r WHERE k = 'plan')),
    NULL,
    'N1: notes saved as U+3000 alone are removed (NULL)'
);

-- N2: the earlier app's five-argument call leaves notes and periods alone.
SELECT pg_temp.save_plan(NULL, 'card in wallet');
CREATE TEMP TABLE fee_rows_n2 AS
SELECT f.ctid::text || ' ' || f.xmin::text AS c FROM discount_program_fee AS f
WHERE f.discount_program_id = (SELECT v FROM r WHERE k = 'plan');
-- The call's result is kept in its own statement: read in the assertion's,
-- the notes and periods would be read from a snapshot taken before the call.
CREATE TEMP TABLE n2_call AS
SELECT pg_temp.err(format(
    $$ SELECT save_discount_program(%s, 'Kinokuniya member', NULL, ARRAY[30091], '0001-23') $$,
    (SELECT v FROM r WHERE k = 'plan')
)) AS result;
SELECT is(
    ARRAY[
        (SELECT p.notes FROM discount_program AS p WHERE p.id = (SELECT v FROM r WHERE k = 'plan')),
        (SELECT string_agg(x.c, ',' ORDER BY x.c) FROM (
            SELECT f.ctid::text || ' ' || f.xmin::text AS c FROM discount_program_fee AS f
            WHERE f.discount_program_id = (SELECT v FROM r WHERE k = 'plan')
        ) AS x),
        (SELECT result FROM n2_call)
    ],
    ARRAY['card in wallet', (SELECT string_agg(c, ',' ORDER BY c) FROM fee_rows_n2), 'ok'],
    'N2: saved by five arguments, as the earlier app does: the call succeeds, and the notes and periods are unchanged'
);

-- Grants: the owner's role writes periods only through inserts and deletes.
SELECT is(
    ARRAY[
        has_table_privilege('authenticated', 'discount_program_fee', 'INSERT'),
        has_table_privilege('authenticated', 'discount_program_fee', 'DELETE'),
        has_table_privilege('authenticated', 'discount_program_fee', 'UPDATE'),
        has_table_privilege('anon', 'discount_program_fee', 'SELECT'),
        has_table_privilege('anon', 'discount_program_fee', 'INSERT'),
        has_table_privilege('anon', 'discount_program_fee', 'DELETE'),
        has_table_privilege('anon', 'discount_program_fee', 'UPDATE'),
        (SELECT bool_and(has_function_privilege('authenticated', p.oid, 'EXECUTE'))
         FROM pg_proc AS p WHERE p.proname = 'save_discount_program' AND p.pronargs = 7)
    ],
    ARRAY[true, true, false, false, false, false, false, true],
    'grants: authenticated inserts and deletes discount_program_fee but does not update it, and executes the seven-argument save_discount_program; anon has none'
);
SELECT is(
    pg_temp.err(format(
        $$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}', %L) $$,
        format(
            $q$ SELECT save_discount_program(%s, 'Kinokuniya member', NULL, ARRAY[30091], member_number => '0001-23',
                   notes => 'card in wallet',
                   fee_changes => '[{"original_start": "2029-02-01", "period_start": "2029-02-01", "period_end": "2030-01-31", "currency": "usd", "amount": 30.00}]') $q$,
            (SELECT v FROM r WHERE k = 'plan')
        )
    )),
    'ok',
    'grants: as authenticated, a period changed (deleted and inserted) through save_discount_program'
);

--
-- Every line record_purchase wrote, at commit
--

SELECT is_empty(
    $$ SELECT l.id FROM purchase_line AS l JOIN purchase_op AS o ON o.購入_id = l.購入_id
       WHERE (EXISTS (SELECT 1 FROM purchase_item AS i WHERE i.purchase_line_id = l.id)
              OR EXISTS (SELECT 1 FROM shop_add_purchase AS a WHERE a.purchase_line_id = l.id))
           AND (SELECT count(*) FROM purchase_line_prior_status AS s WHERE s.purchase_line_id = l.id)
               + (SELECT count(*) FROM purchase_line_prior_kind AS k WHERE k.purchase_line_id = l.id) <> 1
       UNION ALL
       SELECT l.id FROM purchase_line AS l JOIN purchase_line_uncatalogued AS u ON u.purchase_line_id = l.id
       WHERE EXISTS (SELECT 1 FROM purchase_line_prior_status AS s WHERE s.purchase_line_id = l.id)
           OR EXISTS (SELECT 1 FROM purchase_line_prior_kind AS k WHERE k.purchase_line_id = l.id) $$,
    'one prior fact per copy or ISBN line, none on an uncatalogued line'
);
SELECT lives_ok(
    $$ SELECT pg_temp.at_commit('SELECT 1') $$,
    'check_purchase_line passes every line record_purchase wrote, at commit'
);

SELECT * FROM finish();
ROLLBACK;
