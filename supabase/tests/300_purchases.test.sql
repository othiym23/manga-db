BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(57);

-- record_purchase, tax_jpy and the add queue (migration 20261215000100; change
-- shopping-pwa; specs catalog/purchases and catalog/volume-drafts).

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

CREATE TEMP TABLE r (k text PRIMARY KEY, v integer);

-- Fixtures: a store, and 体現形 with ISBNs.
--   30040 (ISBN A): copies, in copy_number order, 30050 shelved, 30052 want,
--                   30051 want (so the lowest id is not the lowest number)
--   30041 (ISBN B): one shelved copy, 30053
--   30042 (ISBN F): one shelved copy, 30054
--   30044 (no ISBN): the copies the other lines name
-- ISBN C and D belong to no 体現形.
INSERT INTO 出版社 (id, native_name, english_name) VALUES (30000, '講談社', 'Kodansha');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (30010, '購入試験', '購入試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (30020, 30010, 'ja', true, '購入試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (30020, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(30030, 30020, '単行本', '1'),
(30031, 30020, '単行本', '2'),
(30032, 30020, '単行本', '3'),
(30034, 30020, '単行本', '4');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示) VALUES
(30040, 30030, '冊子', '9784065300008', 30000, '通常版'),
(30041, 30031, '冊子', '9784065301005', 30000, '通常版'),
(30042, 30032, '冊子', '9784065304006', 30000, '通常版'),
(30044, 30034, '冊子', NULL, 30000, '通常版');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(30050, 30040, 'shelved'),
(30052, 30040, 'want'),
(30051, 30040, 'want'),
(30053, 30041, 'shelved'),
(30054, 30042, 'shelved'),
(30060, 30044, 'in cart'),
(30061, 30044, 'in cart'),
(30062, 30044, 'in cart'),
(30063, 30044, 'purchased'),
(30064, 30044, 'in cart'),
(30065, 30044, 'want'),
(30066, 30044, 'in cart'),
(30067, 30044, 'queued'),
(30068, 30044, 'queued'),
(30069, 30044, 'queued'),
(30070, 30044, 'want'),
(30071, 30044, 'want'),
(30072, 30044, 'want'),
(30073, 30044, 'want'),
(30074, 30044, 'want');
INSERT INTO 小売店 (id, title) VALUES (30090, '試験書店');

--
-- tax_jpy and amounts
--

SELECT col_type_is('購入', 'tax_jpy', 'numeric(10,0)', 'tax_jpy: column numeric(10,0)');
SELECT col_is_null('購入', 'tax_jpy', 'tax_jpy: nullable');

INSERT INTO r
SELECT 'bare', record_purchase(
    '30000000-0000-4000-8000-000000000001', 30090, '2026-12-20 09:00+09',
    '[{"個別資料_id": 30065}]'
);
SELECT isnt((SELECT v FROM r WHERE k = 'bare'), NULL, 'purchase amounts optional: a call with no prices, total or tax returns an id');
SELECT is(
    (SELECT count(*)::integer FROM 購入 WHERE id = (SELECT v FROM r WHERE k = 'bare') AND total_jpy IS NULL AND tax_jpy IS NULL),
    1,
    'purchase amounts optional: the 購入 has total_jpy and tax_jpy NULL'
);
SELECT throws_ok(
    $$ INSERT INTO 購入 (小売店_id, purchased_at, tax_jpy) VALUES (30090, '2026-12-20 09:01+09', -1) $$,
    '23514', NULL, 'negative tax rejected: INSERT'
);
SELECT throws_ok(
    $$ SELECT record_purchase('30000000-0000-4000-8000-000000000002', 30090, '2026-12-20 09:02+09', '[{"個別資料_id": 30060}]', NULL, -1) $$,
    '23514', NULL, 'negative tax rejected: record_purchase'
);
SELECT throws_ok(
    $$ INSERT INTO 購入 (小売店_id, purchased_at, total_jpy) VALUES (30090, '2026-12-20 09:03+09', -1) $$,
    '23514', NULL, 'negative total rejected'
);

--
-- Copy lines
--

INSERT INTO r
SELECT 'two', record_purchase(
    '30000000-0000-4000-8000-000000000010', 30090, '2026-12-20 10:00+09',
    '[{"個別資料_id": 30060, "price_jpy": 660}, {"個別資料_id": 30061, "price_jpy": null}]'
);
SELECT is(
    (SELECT status::text FROM 購入 WHERE id = (SELECT v FROM r WHERE k = 'two')),
    'in luggage',
    'record_purchase two copies: one 購入, in luggage'
);
SELECT is(
    (SELECT array_agg(price_jpy ORDER BY 個別資料_id) FROM purchase_item WHERE 購入_id = (SELECT v FROM r WHERE k = 'two')),
    ARRAY[660, NULL]::numeric[],
    'record_purchase two copies: two purchase_item rows, priced 660 and NULL'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE id IN (30060, 30061) AND status = 'purchased' AND purchase_date = '2026-12-20 10:00+09'),
    2,
    'record_purchase two copies: both copies purchased, dated at the purchase'
);

CREATE TEMP TABLE snap AS
SELECT
    (SELECT count(*) FROM 購入) AS purchases,
    (SELECT count(*) FROM purchase_item) AS items,
    (SELECT count(*) FROM purchase_op) AS ops,
    (SELECT count(*) FROM shop_add) AS adds;

SELECT is(
    pg_temp.err($$ SELECT record_purchase('30000000-0000-4000-8000-000000000020', 30090, '2026-12-20 11:00+09', '[{"個別資料_id": 30062}, {"個別資料_id": 30063}]') $$),
    '55000 個別資料_id=30063 status=purchased | copy 30063 cannot be bought from status purchased',
    'record_purchase refuses bought copy: 55000 naming the second copy'
);
SELECT is(
    ROW(
        (SELECT count(*) FROM 購入), (SELECT count(*) FROM purchase_item),
        (SELECT count(*) FROM purchase_op), (SELECT count(*) FROM shop_add)
    )::text,
    (SELECT ROW(purchases, items, ops, adds)::text FROM snap),
    'record_purchase refuses bought copy: nothing written'
);
SELECT is(
    (SELECT status::text FROM 個別資料 WHERE id = 30062),
    'in cart',
    'record_purchase refuses bought copy: the first copy is still in cart'
);

INSERT INTO r
SELECT 'idem1', record_purchase(
    '30000000-0000-4000-8000-000000000030', 30090, '2026-12-20 12:00+09', '[{"個別資料_id": 30064}]'
);
INSERT INTO r
SELECT 'idem2', record_purchase(
    '30000000-0000-4000-8000-000000000030', 30090, '2026-12-20 12:00+09', '[{"個別資料_id": 30064}]'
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
    '30000000-0000-4000-8000-000000000040', 30090, '2026-12-20 13:00+09', '[{"isbn": "9784065300008", "price_jpy": 660}]'
);
SELECT is(
    (SELECT array_agg(個別資料_id) FROM purchase_item WHERE 購入_id = (SELECT v FROM r WHERE k = 'wanted')),
    ARRAY[30052],
    'isbn line wanted: the line is for the lowest-numbered wanted copy'
);
SELECT is(
    (SELECT array_agg(status::text ORDER BY id) FROM 個別資料 WHERE 体現形_id = 30040),
    ARRAY['shelved', 'want', 'purchased'],
    'isbn line wanted: that copy is purchased, the other want copy untouched'
);

INSERT INTO r
SELECT 'newcopy', record_purchase(
    '30000000-0000-4000-8000-000000000050', 30090, '2026-12-20 14:00+09', '[{"isbn": "978-4-06-530100-5"}]'
);
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 AS c JOIN purchase_item AS i ON i.個別資料_id = c.id
     WHERE c.体現形_id = 30041 AND c.copy_number = 2 AND c.status = 'purchased'
        AND i.購入_id = (SELECT v FROM r WHERE k = 'newcopy')),
    1,
    'isbn line new copy: a purchased copy 2 is created, with the line'
);

INSERT INTO r
SELECT 'queue', record_purchase(
    '30000000-0000-4000-8000-000000000060', 30090, '2026-12-20 15:00+09', '[{"isbn": "9784065302002", "price_jpy": 500}]'
);
SELECT is(
    (SELECT count(*)::integer FROM shop_add_state WHERE isbn = '9784065302002' AND state = 'queued'),
    1,
    'isbn line queues add: one queued shop_add for the ISBN'
);
SELECT is(
    (SELECT count(*)::integer FROM shop_add_purchase AS p JOIN shop_add AS a ON a.id = p.shop_add_id
     WHERE a.isbn = '9784065302002' AND p.price_jpy = 500 AND p.購入_id = (SELECT v FROM r WHERE k = 'queue')),
    1,
    'isbn line queues add: linked to the 購入 at 500'
);

SELECT is(
    pg_temp.err($$ SELECT record_purchase('30000000-0000-4000-8000-000000000070', 30090, '2026-12-20 16:00+09', '[{"個別資料_id": 30067}, {"isbn": "1923456789012"}]') $$),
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
    $$ SELECT record_purchase('30000000-0000-4000-8000-000000000071', 30090, '2026-12-20 16:01+09', '[]') $$,
    '22023', NULL, 'empty lines refused'
);
SELECT throws_ok(
    $$ SELECT record_purchase('30000000-0000-4000-8000-000000000072', 39999, '2026-12-20 16:02+09', '[{"個別資料_id": 30067}]') $$,
    '23503', NULL, 'unknown 小売店 refused'
);

SELECT throws_ok(
    $$ SELECT record_purchase('30000000-0000-4000-8000-000000000073', 30090, '2026-12-20 16:03+09', '[{"isbn": null}]') $$,
    '22023', NULL, 'a null ISBN line refused'
);
SELECT throws_ok(
    $$ SELECT record_purchase('30000000-0000-4000-8000-000000000074', 30090, '2026-12-20 16:04+09', '[{"個別資料_id": null}]') $$,
    '22023', NULL, 'a null 個別資料_id line refused'
);
SELECT throws_ok(
    $$ SELECT record_purchase('30000000-0000-4000-8000-000000000075', 30090, '2026-12-20 16:05+09', '[{"個別資料_id": 30067, "price_jpy": -1}]') $$,
    '22023', NULL, 'a negative line price refused'
);
SELECT throws_ok(
    $$ SELECT record_purchase('30000000-0000-4000-8000-000000000076', 30090, '2026-12-20 16:06+09', '[{"個別資料_id": 30067, "price_jpy": 660.5}]') $$,
    '22023', NULL, 'a fractional line price refused'
);
SELECT throws_ok(
    $$ SELECT record_purchase('30000000-0000-4000-8000-000000000077', 30090, NULL, '[{"個別資料_id": 30067}]') $$,
    '22023', NULL, 'a purchase without a time refused'
);

-- Review Focus 1: the same store and time under another op id is the natural
-- key's 23505, not a silent second 購入.
SELECT record_purchase(
    '30000000-0000-4000-8000-000000000080', 30090, '2026-12-20 17:00+09', '[{"個別資料_id": 30068}]'
);
SELECT matches(
    pg_temp.err($$ SELECT record_purchase('30000000-0000-4000-8000-000000000081', 30090, '2026-12-20 17:00+09', '[{"個別資料_id": 30069}]') $$),
    '^23505 .*購入_natural_key',
    'record_purchase: same store and time is 23505 on 購入_natural_key'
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
SELECT is(
    (SELECT state FROM shop_add_state WHERE op_id = '30000000-0000-4000-8000-000000000100'),
    'queued',
    'shop_add isbn only: state is queued'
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

--
-- A new store, created with the purchase (owner decision 2026-12-14, design D16)
--

CREATE TEMP TABLE store_snap AS SELECT count(*) AS stores FROM 小売店;

INSERT INTO r
SELECT 'newstore', record_purchase(
    '30000000-0000-4000-8000-000000000090', NULL, '2026-12-21 10:00+09',
    '[{"個別資料_id": 30070}]', NULL, NULL, '  まんが新店  ', ' 神保町 '
);
SELECT is(
    (SELECT s.title || '/' || s.store_location FROM 購入 AS p JOIN 小売店 AS s ON s.id = p.小売店_id
     WHERE p.id = (SELECT v FROM r WHERE k = 'newstore')),
    'まんが新店/神保町',
    'New store created with the purchase: the 購入 is at a new 小売店, its name and location trimmed'
);
SELECT is(
    (SELECT count(*)::integer FROM 小売店) - (SELECT stores::integer FROM store_snap),
    1,
    'New store created with the purchase: one 小売店 row created'
);

INSERT INTO r
SELECT 'samestore', record_purchase(
    '30000000-0000-4000-8000-000000000091', NULL, '2026-12-21 11:00+09',
    '[{"個別資料_id": 30071}]', NULL, NULL, 'まんが新店', '神保町'
);
INSERT INTO r
SELECT 'samestore-replay', record_purchase(
    '30000000-0000-4000-8000-000000000091', NULL, '2026-12-21 11:00+09',
    '[{"個別資料_id": 30071}]', NULL, NULL, 'まんが新店', '神保町'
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
    '30000000-0000-4000-8000-000000000092', NULL, '2026-12-21 12:00+09',
    '[{"個別資料_id": 30072}]', NULL, NULL, '試験書店', '  '
);
SELECT is(
    (SELECT 小売店_id FROM 購入 WHERE id = (SELECT v FROM r WHERE k = 'nolocation')),
    30090,
    'Same new store twice reuses the row: a name with no location reuses the row with none'
);
-- The same name at another location is another store.
INSERT INTO r
SELECT 'otherbranch', record_purchase(
    '30000000-0000-4000-8000-000000000093', NULL, '2026-12-21 13:00+09',
    '[{"個別資料_id": 30073}]', NULL, NULL, 'まんが新店', '秋葉原'
);
SELECT is(
    (SELECT count(*)::integer FROM 小売店 WHERE title = 'まんが新店'),
    2,
    'new store: the same name at another location is a second 小売店'
);

SELECT is(
    pg_temp.err($$ SELECT record_purchase('30000000-0000-4000-8000-000000000094', NULL, '2026-12-21 14:00+09', '[{"個別資料_id": 30074}]') $$),
    '22023  | a purchase names its store: a 小売店_id or a new store''s title, not neither',
    'new store: neither a 小売店_id nor a new store is refused, naming the problem'
);
SELECT is(
    pg_temp.err($$ SELECT record_purchase('30000000-0000-4000-8000-000000000095', 30090, '2026-12-21 14:01+09', '[{"個別資料_id": 30074}]', NULL, NULL, '別の店') $$),
    '22023  | a purchase names its store: a 小売店_id or a new store''s title, not both',
    'new store: both a 小売店_id and a new store are refused, naming the problem'
);
SELECT is(
    pg_temp.err($$ SELECT record_purchase('30000000-0000-4000-8000-000000000096', 30090, '2026-12-21 14:02+09', '[{"個別資料_id": 30074}]', NULL, NULL, NULL, '中野') $$),
    '22023  | a new store''s location needs its title, and a 小売店_id takes neither',
    'new store: a location with a 小売店_id is refused'
);
SELECT is(
    pg_temp.err($$ SELECT record_purchase('30000000-0000-4000-8000-000000000097', NULL, '2026-12-21 14:03+09', '[{"個別資料_id": 30074}]', NULL, NULL, '   ') $$),
    '22023  | a new store needs a name',
    'new store: a blank name is refused'
);
SELECT is(
    (SELECT count(*)::integer FROM 購入 WHERE purchased_at BETWEEN '2026-12-21 14:00+09' AND '2026-12-21 14:03+09')
        + (SELECT count(*)::integer FROM 小売店 WHERE title = '別の店'),
    0,
    'new store: a refused call writes no 購入 and no 小売店'
);

--
-- Grants
--

SELECT pg_temp.as_role(
    'authenticated', '{"role":"authenticated","aal":"aal2"}',
    $q$ SELECT record_purchase(
        '30000000-0000-4000-8000-000000000200', 30090, '2026-12-20 18:00+09',
        '[{"個別資料_id": 30066, "price_jpy": 300}, {"isbn": "9784065304006"}, {"isbn": "9784065303009", "price_jpy": 400}]'
    ) $q$
);
SELECT is(
    (SELECT count(*)::integer FROM purchase_op AS o JOIN purchase_item AS i ON i.購入_id = o.購入_id
     WHERE o.op_id = '30000000-0000-4000-8000-000000000200'),
    2,
    'grants record_purchase: Owner records a purchase (aal2): a copy line and a new copy'
);
SELECT is(
    (SELECT count(*)::integer FROM shop_add_state WHERE isbn = '9784065303009' AND state = 'queued'),
    1,
    'grants record_purchase: the owner''s unknown-ISBN line queued an add'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('anon', '{"role":"anon"}', $q$ SELECT record_purchase('30000000-0000-4000-8000-000000000201', 30090, '2026-12-20 18:01+09', '[{"個別資料_id": 30067}]') $q$) $$) ~ '^42501 ',
    true,
    'grants record_purchase: anon is refused (42501)'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}', $q$ SELECT record_purchase('30000000-0000-4000-8000-000000000202', 30090, '2026-12-20 18:02+09', '[{"個別資料_id": 30067}]') $q$) $$) ~ '^42501 ',
    true,
    'grants record_purchase: discovery_worker is refused (42501)'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal1"}', $q$ SELECT require_second_factor(); SELECT record_purchase('30000000-0000-4000-8000-000000000203', 30090, '2026-12-20 18:03+09', '[{"個別資料_id": 30067}]') $q$) $$) ~ '^42501 ',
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
        '30000000-0000-4000-8000-000000000204', NULL, '2026-12-20 18:04+09',
        '[{"個別資料_id": 30074}]', NULL, NULL, '持ち主の新店', NULL
    ) $q$
);
SELECT is(
    (SELECT count(*)::integer FROM 購入 AS p JOIN 小売店 AS s ON s.id = p.小売店_id
     WHERE p.purchased_at = '2026-12-20 18:04+09' AND s.title = '持ち主の新店' AND s.store_location IS NULL),
    1,
    'grants record_purchase: the owner (aal2) records a purchase at a new store'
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

SELECT * FROM finish();
ROLLBACK;
