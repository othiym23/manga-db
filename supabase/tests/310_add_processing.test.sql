BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(35);

-- apply_add, keep_add and the worker's grants on the add queue (migration
-- 20261215000200; change shopping-pwa; specs catalog/volume-drafts and
-- platform/api-access).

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

-- apply_add as discovery_worker; the result comes back through a setting,
-- since the worker cannot write a table of the test's.
CREATE FUNCTION pg_temp.worker_apply(a integer, v jsonb DEFAULT NULL)
RETURNS integer
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_temp.as_role(
        'discovery_worker', '{"role":"discovery_worker"}',
        format(
            'SELECT set_config(%L, coalesce(apply_add(%s, %L::jsonb)::text, %L), true)',
            'test.result', a, v, ''
        )
    );
    RETURN nullif(current_setting('test.result'), '')::integer;
END;
$$;

CREATE FUNCTION pg_temp.worker_keep(a integer, reason text, detail text DEFAULT NULL)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_temp.as_role(
        'discovery_worker', '{"role":"discovery_worker"}',
        format('SELECT keep_add(%s, %L, %L)', a, reason, detail)
    );
END;
$$;

CREATE TEMP TABLE r (k text PRIMARY KEY, v integer);

-- Fixtures: a 出版社 with one シリーズ, a known 著作 with three 体現形:
--   31040 (ISBN X1 9784758000109): copy 31050 shelved
--   31041 (ISBN X2 9784758000116): copy 31051 damaged
--   31042 (ISBN X3 9784758000123): copy 31052 want
--   31043 (ISBN X4 9784758000185): copy 31053 out of print
--   31044 (ISBN X5 9784758000192): copy 31054 ordered
--   31045 (ISBN X6 9784758000208): copy 31055 out of print
-- and a 購入 that bought four adds. No 体現形 has the other ISBNs.
INSERT INTO 出版社 (id, native_name, english_name) VALUES (31000, '一迅社', 'Ichijinsha');
INSERT INTO シリーズ (id, 出版社_id, name) VALUES (31005, 31000, '百合姫コミックス');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (31010, '既知作品', '既知作品');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (31020, 31010, 'ja', true, '既知作品. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (31020, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(31030, 31020, '単行本', '1'),
(31031, 31020, '単行本', '2'),
(31032, 31020, '単行本', '3'),
(31033, 31020, '単行本', '10'),
(31034, 31020, '単行本', '11'),
(31035, 31020, '単行本', '12');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示) VALUES
(31040, 31030, '冊子', '9784758000109', 31000, '通常版'),
(31041, 31031, '冊子', '9784758000116', 31000, '通常版'),
(31042, 31032, '冊子', '9784758000123', 31000, '通常版'),
(31043, 31033, '冊子', '9784758000185', 31000, '通常版'),
(31044, 31034, '冊子', '9784758000192', 31000, '通常版'),
(31045, 31035, '冊子', '9784758000208', 31000, '通常版');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(31050, 31040, 'shelved'),
(31051, 31041, 'damaged'),
(31052, 31042, 'want'),
(31053, 31043, 'out of print'),
(31054, 31044, 'ordered'),
(31055, 31045, 'out of print');
INSERT INTO 小売店 (id, english_name) VALUES (31090, '試験書店');
INSERT INTO 購入 (id, 小売店_id, purchased_at, currency) VALUES (31095, 31090, '2026-12-20 10:00+09', 'jpy');
INSERT INTO shop_add (id, op_id, isbn) VALUES
(31100, '31000000-0000-4000-8000-000000000100', '9784758000130'),
(31101, '31000000-0000-4000-8000-000000000101', '9784758000147'),
(31102, '31000000-0000-4000-8000-000000000102', '9784758000109'),
(31103, '31000000-0000-4000-8000-000000000103', '9784758000116'),
(31104, '31000000-0000-4000-8000-000000000104', '9784758000154'),
(31105, '31000000-0000-4000-8000-000000000105', '9784758000123'),
(31106, '31000000-0000-4000-8000-000000000106', '9784758000161'),
(31107, '31000000-0000-4000-8000-000000000107', '9784758000178'),
(31108, '31000000-0000-4000-8000-000000000108', '9784758000185'),
(31109, '31000000-0000-4000-8000-000000000109', '9784758000192'),
(31110, '31000000-0000-4000-8000-000000000110', '9784758000208');
-- The bought adds' lines (record_purchase writes the line, then links the add).
INSERT INTO purchase_line (id, 購入_id, currency, line_number, price) VALUES
(31120, 31095, 'jpy', 1, 500),
(31121, 31095, 'jpy', 2, 500),
(31122, 31095, 'jpy', 3, 400),
(31123, 31095, 'jpy', 4, 300);
INSERT INTO shop_add_purchase (shop_add_id, purchase_line_id) VALUES
(31104, 31120),
(31105, 31121),
(31108, 31122),
(31109, 31123);

--
-- apply_add: a new 著作
--

INSERT INTO r
SELECT 'new', pg_temp.worker_apply(31100, '{
    "著作_id": null, "title": "新規作品", "読み": "シンキサクヒン",
    "著作_ap": "新規作品", "表現形_ap": "新規作品. ja",
    "巻次": "1", "出版社_id": 31000, "出版者": "一迅社",
    "release_date": "2026-12-18", "シリーズ_id": 31005
}');
SELECT results_eq(
    $$
    SELECT w.title, w.読み::text, h.language::text, h.is_original, h.典拠形アクセス・ポイント
    FROM 著作 AS w JOIN 表現形 AS h ON h.著作_id = w.id
    WHERE w.典拠形アクセス・ポイント = '新規作品'
    $$,
    $$ VALUES ('新規作品', 'シンキサクヒン', 'ja', true, '新規作品. ja') $$,
    'apply_add new work: one new 著作 (title, 読み, access point) and its original ja 表現形'
);
SELECT results_eq(
    $$
    SELECT k.edition_type::text, (k.巻次 COLLATE "default"), t.キャリア種別::text, t.版表示, t.出版社_id, t.出版者,
        t.release_date, m.シリーズ_id
    FROM 体現形 AS t
    JOIN 巻 AS k ON t.巻_id = k.id
    JOIN edition_run AS e ON (k.表現形_id, k.edition_type) = (e.表現形_id, e.edition_type)
    JOIN 体現形_シリーズ AS m ON m.体現形_id = t.id
    WHERE t.isbn = '9784758000130'
    $$,
    $$ VALUES ('単行本', '1', '冊子', '通常版', 31000, '一迅社', '2026-12-18'::date, 31005) $$,
    'apply_add new work: edition_run, 巻 and 体現形 (冊子, 通常版, 出版社, 出版者, release date) in the シリーズ'
);
SELECT results_eq(
    $$ SELECT 個別資料_id, status::text FROM purchase_list WHERE isbn = '9784758000130' $$,
    $$ SELECT v, 'want' FROM r WHERE k = 'new' $$,
    'apply_add new work: returns the want copy, on purchase_list'
);
SELECT is(
    (SELECT count(*)::integer FROM seen_identifier WHERE source_kind = 'ndl_search' AND identifier = '9784758000130'),
    1,
    'apply_add new work: the ISBN is recorded as seen by ndl_search'
);
SELECT results_eq(
    $$ SELECT state, 個別資料_id FROM shop_add_state WHERE shop_add_id = 31100 $$,
    $$ SELECT 'added', v FROM r WHERE k = 'new' $$,
    'apply_add new work: the add is added, with that copy'
);

--
-- apply_add: a known 著作, no シリーズ
--

INSERT INTO r
SELECT 'known', pg_temp.worker_apply(31101, '{
    "著作_id": 31010, "title": "既知作品", "読み": null,
    "著作_ap": "既知作品", "表現形_ap": "既知作品. ja",
    "巻次": "4", "出版社_id": 31000, "出版者": null,
    "release_date": null, "シリーズ_id": null
}');
SELECT results_eq(
    $$
    SELECT k.表現形_id, (k.巻次 COLLATE "default")
    FROM 体現形 AS t JOIN 巻 AS k ON t.巻_id = k.id
    WHERE t.isbn = '9784758000147'
    $$,
    $$ VALUES (31020, '4') $$,
    'apply_add known work: the 巻 belongs to the 著作''s ja 表現形'
);
SELECT is(
    (SELECT count(*)::integer FROM 著作 WHERE title = '既知作品'),
    1,
    'apply_add known work: no new 著作'
);
SELECT is(
    (SELECT count(*)::integer FROM 体現形_シリーズ_未確認 AS u JOIN 体現形 AS t ON u.体現形_id = t.id
     WHERE t.isbn = '9784758000147'),
    1,
    'apply_add no series match: a 体現形_シリーズ_未確認 row'
);
SELECT is(
    (SELECT count(*)::integer FROM 体現形_シリーズ AS m JOIN 体現形 AS t ON m.体現形_id = t.id
     WHERE t.isbn = '9784758000147'),
    0,
    'apply_add no series match: no 体現形_シリーズ row'
);

--
-- apply_add: the ISBN is on a 体現形 already
--

SELECT is(pg_temp.worker_apply(31102), NULL, 'apply_add already tracked: returns NULL');
SELECT is(
    (SELECT count(*)::integer FROM 個別資料 WHERE 体現形_id = 31040),
    1,
    'apply_add already tracked: no copy created'
);
SELECT results_eq(
    $$ SELECT state, reason::text FROM shop_add_state WHERE shop_add_id = 31102 $$,
    $$ VALUES ('kept', 'already_tracked') $$,
    'apply_add already tracked: kept, reason already_tracked'
);

SELECT is(pg_temp.worker_apply(31110), NULL, 'apply_add already tracked: an out of print copy counts as tracked');
SELECT results_eq(
    $$ SELECT state, reason::text, (SELECT count(*)::integer FROM 個別資料 WHERE 体現形_id = 31045)
       FROM shop_add_state WHERE shop_add_id = 31110 $$,
    $$ VALUES ('kept', 'already_tracked', 1) $$,
    'apply_add already tracked: out of print only, kept as already_tracked, no copy created'
);

INSERT INTO r SELECT 'damaged', pg_temp.worker_apply(31103);
SELECT results_eq(
    $$ SELECT c.id, c.status::text, s.state FROM 個別資料 AS c JOIN shop_add_state AS s ON s.個別資料_id = c.id
       WHERE c.体現形_id = 31041 AND c.id <> 31051 $$,
    $$ SELECT v, 'want', 'added' FROM r WHERE k = 'damaged' $$,
    'apply_add known ISBN with no listed or owned copy: a want copy, and the add is added'
);

--
-- apply_add: bought adds
--

INSERT INTO r
SELECT 'bought', pg_temp.worker_apply(31104, '{
    "著作_id": 31010, "title": "既知作品",
    "著作_ap": "既知作品", "表現形_ap": "既知作品. ja",
    "巻次": "5", "出版社_id": 31000, "シリーズ_id": 31005
}');
SELECT results_eq(
    $$ SELECT c.status::text, c.purchase_date, i.purchase_line_id, l.購入_id, l.price, s.state, s.購入_id
       FROM 個別資料 AS c
       JOIN purchase_item AS i ON i.個別資料_id = c.id
       JOIN purchase_line AS l ON l.id = i.purchase_line_id
       JOIN shop_add_state AS s ON s.個別資料_id = c.id
       WHERE c.id = (SELECT v FROM r WHERE k = 'bought') $$,
    $$ VALUES ('purchased', '2026-12-20 10:00+09'::timestamptz, 31120, 31095, 500::numeric, 'added', 31095) $$,
    'apply_add purchased with line: Bought add processed (copy purchased at the 購入''s time, on the add''s own line at 500, added)'
);

INSERT INTO r SELECT 'arrived', pg_temp.worker_apply(31105);
SELECT is(
    (SELECT v FROM r WHERE k = 'arrived'),
    31052,
    'apply_add: bought add with a known ISBN records the line (Bought add whose volume arrived first: the want copy)'
);
SELECT results_eq(
    $$ SELECT c.status::text, i.purchase_line_id, l.price, s.state, s.reason::text
       FROM 個別資料 AS c
       JOIN purchase_item AS i ON i.個別資料_id = c.id
       JOIN purchase_line AS l ON l.id = i.purchase_line_id
       JOIN shop_add_state AS s ON s.shop_add_id = 31105
       WHERE c.id = 31052 $$,
    $$ VALUES ('purchased', 31121, 500::numeric, 'added', NULL::text) $$,
    'apply_add: bought add with a known ISBN records the line (purchased, line at 500, added, not already_tracked)'
);

-- The copy a bought add takes is one record_purchase's ISBN line would take
-- (is_buyable): out of print, yes; ordered, no.
INSERT INTO r SELECT 'out_of_print', pg_temp.worker_apply(31108);
SELECT results_eq(
    $$ SELECT c.id, c.status::text, l.price, s.state
       FROM 個別資料 AS c
       JOIN purchase_item AS i ON i.個別資料_id = c.id
       JOIN purchase_line AS l ON l.id = i.purchase_line_id
       JOIN shop_add_state AS s ON s.個別資料_id = c.id
       WHERE c.id = (SELECT v FROM r WHERE k = 'out_of_print') $$,
    $$ VALUES (31053, 'purchased', 400::numeric, 'added') $$,
    'apply_add: a bought add takes an out of print copy, as record_purchase would'
);
INSERT INTO r SELECT 'ordered', pg_temp.worker_apply(31109);
SELECT results_eq(
    $$ SELECT c.status::text, l.price, (SELECT status::text FROM 個別資料 WHERE id = 31054)
       FROM 個別資料 AS c JOIN purchase_item AS i ON i.個別資料_id = c.id
       JOIN purchase_line AS l ON l.id = i.purchase_line_id
       WHERE c.id = (SELECT v FROM r WHERE k = 'ordered') AND c.体現形_id = 31044 AND c.id <> 31054 $$,
    $$ VALUES ('purchased', 300::numeric, 'ordered') $$,
    'apply_add: a bought add leaves an ordered copy alone and gets a new purchased copy'
);

--
-- apply_add: repeats, retries and refusals
--

INSERT INTO r
SELECT 'counts', (SELECT count(*) FROM 著作) + (SELECT count(*) FROM 巻) + (SELECT count(*) FROM 体現形)
    + (SELECT count(*) FROM 個別資料) + (SELECT count(*) FROM purchase_item);
SELECT is(pg_temp.worker_apply(31102), NULL, 'apply_add second call is a no-op: a kept add returns NULL');
SELECT is(
    pg_temp.worker_apply(31100, '{
        "title": "新規作品", "著作_ap": "新規作品 2", "表現形_ap": "新規作品 2. ja",
        "巻次": "1", "出版社_id": 31000
    }'),
    NULL,
    'apply_add second call is a no-op: a settled add returns NULL'
);
SELECT is(
    ((SELECT count(*) FROM 著作) + (SELECT count(*) FROM 巻) + (SELECT count(*) FROM 体現形)
    + (SELECT count(*) FROM 個別資料) + (SELECT count(*) FROM purchase_item))::integer,
    (SELECT v FROM r WHERE k = 'counts'),
    'apply_add second call is a no-op: row counts unchanged'
);

DO $$ BEGIN PERFORM pg_temp.worker_keep(31106, 'not_found'); END $$;
INSERT INTO r
SELECT 'retried', pg_temp.worker_apply(31106, '{
    "著作_id": 31010, "title": "既知作品",
    "著作_ap": "既知作品", "表現形_ap": "既知作品. ja",
    "巻次": "6", "出版社_id": 31000
}');
SELECT results_eq(
    $$ SELECT state, 個別資料_id, (SELECT count(*)::integer FROM shop_add_kept WHERE shop_add_id = 31106)
       FROM shop_add_state WHERE shop_add_id = 31106 $$,
    $$ SELECT 'added', v, 0 FROM r WHERE k = 'retried' $$,
    'apply_add replaces not_found: the add is added, with no shop_add_kept row'
);

SELECT is(
    pg_temp.err($$ SELECT pg_temp.worker_apply(31107) $$) ~ '^22023 ',
    true,
    'apply_add refused: an ISBN no 体現形 has, with no volume (22023)'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.worker_apply(31999) $$) ~ '^P0002 ',
    true,
    'apply_add refused: no such add (P0002)'
);

--
-- keep_add
--

DO $$ BEGIN PERFORM pg_temp.worker_keep(31107, 'ambiguous', 'two 著作 share the title'); END $$;
SELECT results_eq(
    $$ SELECT state, reason::text, detail FROM shop_add_state WHERE shop_add_id = 31107 $$,
    $$ VALUES ('kept', 'ambiguous', 'two 著作 share the title') $$,
    'keep_add: Worker settles an add (kept, with reason and detail)'
);
UPDATE shop_add_kept SET modified_at = now() - interval '8 days' WHERE shop_add_id = 31107;
DO $$ BEGIN PERFORM pg_temp.worker_keep(31107, 'not_found'); END $$;
SELECT results_eq(
    $$ SELECT reason::text, detail, modified_at > now() - interval '1 day'
       FROM shop_add_kept WHERE shop_add_id = 31107 $$,
    $$ VALUES ('not_found', NULL::text, true) $$,
    'keep_add: a repeat replaces the reason and advances modified_at'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.worker_keep(31100, 'ambiguous') $$) ~ '^55000 ',
    true,
    'keep_add: an added add is refused (55000)'
);

--
-- Grants
--

SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}', $q$ SELECT keep_add(31101, 'ambiguous') $q$) $$) ~ '^42501 ',
    true,
    'grants keep_add: authenticated at aal2 is refused (42501)'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}', $q$ SELECT apply_add(31107) $q$) $$) ~ '^42501 ',
    true,
    'grants apply_add: authenticated at aal2 is refused (42501)'
);
SELECT is(
    ARRAY[
        has_function_privilege('service_role', 'apply_add(integer, jsonb)', 'EXECUTE'),
        has_function_privilege('service_role', 'keep_add(integer, shop_add_kept_reason, text)', 'EXECUTE'),
        has_function_privilege('discovery_worker', 'apply_add(integer, jsonb)', 'EXECUTE'),
        has_function_privilege('discovery_worker', 'keep_add(integer, shop_add_kept_reason, text)', 'EXECUTE')
    ],
    ARRAY[false, false, true, true],
    'grants: EXECUTE on apply_add and keep_add for discovery_worker only'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}', $q$ UPDATE shop_add SET isbn = '9784758000185' WHERE id = 31107 $q$) $$) ~ '^42501 ',
    true,
    'worker cannot update shop_add: Worker cannot rewrite an add (42501)'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}', $q$ DELETE FROM shop_add WHERE id = 31107 $q$) $$) ~ '^42501 ',
    true,
    'worker cannot update shop_add: delete refused (42501)'
);
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}', $q$ SELECT count(*) FROM shop_add_state $q$) $$),
    'ok',
    'worker reads shop_add_state'
);

SELECT * FROM finish();
ROLLBACK;
