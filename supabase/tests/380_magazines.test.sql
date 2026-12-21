BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(13);

-- Magazines in the shop (migrations 20261221000900, 20261221001000; change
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
--   Kiss (38011, 02993, numbered by 通巻): 38111 613号
--   まんがタイムきららキャラット (38012, 18633): 38121 2026年4月号 4912186330467
INSERT INTO 出版社 (id, native_name, english_name) VALUES
(38000, '一迅社', 'Ichijinsha'),
(38001, '講談社', 'Kodansha'),
(38002, '芳文社', 'Houbunsha');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES
(38010, 'コミック百合姫', 'コミック百合姫'),
(38011, 'Kiss', 'Kiss'),
(38012, 'まんがタイムきららキャラット', 'まんがタイムきららキャラット');
INSERT INTO magazine_details (著作_id, schedule) VALUES
(38010, 'monthly'), (38011, 'monthly'), (38012, 'monthly');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント) VALUES
(38020, 38010, 'ja', true, 'コミック百合姫. ja'),
(38021, 38011, 'ja', true, 'Kiss. ja'),
(38022, 38012, 'ja', true, 'まんがタイムきららキャラット. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES
(38020, '雑誌'), (38021, '雑誌'), (38022, '雑誌');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(38101, 38020, '雑誌', '2026年4月号'),
(38102, 38020, '雑誌', '2026年5月号'),
(38103, 38020, '雑誌', '2025年12月号'),
(38104, 38020, '雑誌', '2015年6月号'),
(38105, 38020, '雑誌', '2014年3月号'),
(38106, 38020, '雑誌', '2024年3月号'),
(38107, 38020, '雑誌', '2026年11月号'),
(38111, 38021, '雑誌', '613号'),
(38121, 38022, '雑誌', '2026年4月号');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 出版者, 版表示, "書籍JANコード", release_date) VALUES
(38101, 38101, '冊子', 38000, '一迅社', '通常版', '4912137390465', '2026-02-18'),
(38102, 38102, '冊子', 38000, '一迅社', '通常版', '4912137390564', '2026-03-18'),
(38103, 38103, '冊子', 38000, '一迅社', '通常版', NULL, '2025-10-17'),
(38104, 38104, '冊子', 38000, '一迅社', '通常版', '4910137390652', '2015-04-18'),
(38105, 38105, '冊子', 38000, '一迅社', '通常版', '4910137390348', '2014-01-18'),
(38106, 38106, '冊子', 38000, '一迅社', '通常版', '4910137390348', '2024-01-18'),
(38107, 38107, '冊子', 38000, '一迅社', '通常版', NULL, '2026-09-18'),
(38111, 38111, '冊子', 38001, '講談社', '通常版', NULL, '2025-11-25'),
(38121, 38121, '冊子', 38002, '芳文社', '通常版', '4912186330467', '2026-02-28');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(39101, 38101, 'purchased'),
(39102, 38102, 'want');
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
INSERT INTO 著作_雑誌コード (著作_id, 雑誌コード) VALUES (38011, '02993'), (38012, '18633');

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
-- Grants (D2, D4): the owner reads and writes; anon and the worker nothing
--

SELECT is(
    (
        SELECT count(*) FROM unnest(ARRAY['anon', 'discovery_worker']) AS r (name)
        CROSS JOIN unnest(ARRAY[
            'read_magazine_code(text, date)', 'magazine_issue(体現形)'
        ]) AS f (sig)
        WHERE has_function_privilege(r.name, f.sig, 'EXECUTE')
    ) + (
        SELECT count(*) FROM unnest(ARRAY['anon', 'discovery_worker']) AS r (name)
        CROSS JOIN unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE']) AS p (priv)
        WHERE has_table_privilege(r.name, '著作_雑誌コード', p.priv)
    ) + (
        SELECT count(*) FROM unnest(ARRAY[
            'read_magazine_code(text, date)', 'magazine_issue(体現形)'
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
    'Grants: authenticated reads the reading and writes 著作_雑誌コード; anon and discovery_worker get nothing; no API role runs the guard'
);

SELECT * FROM finish();
ROLLBACK;
