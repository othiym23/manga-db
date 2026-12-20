BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(72);

-- apply_add, keep_add and the worker's grants on the add queue (migrations
-- 20261215000200 and 20261219000200; changes shopping-pwa and
-- receipt-details; specs catalog/volume-drafts, catalog/purchases,
-- catalog/provenance and platform/api-access). check_origin and
-- check_purchase_line run at commit; the last case fires them.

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

CREATE FUNCTION pg_temp.worker_keep(
    a integer, reason text, detail text DEFAULT NULL, publishers integer[] DEFAULT NULL,
    record_found jsonb DEFAULT NULL
)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_temp.as_role(
        'discovery_worker', '{"role":"discovery_worker"}',
        format('SELECT keep_add(%s, %L, %L, %L, %L)', a, reason, detail, publishers, record_found)
    );
END;
$$;

-- One of the owner's add functions, called as authenticated at aal2; its
-- text result comes back through a setting.
CREATE FUNCTION pg_temp.owner_call(call text)
RETURNS text
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM pg_temp.as_role(
        'authenticated', '{"role":"authenticated","aal":"aal2"}',
        format('SELECT set_config(%L, %s, true)', 'test.owner', call)
    );
    RETURN current_setting('test.owner');
END;
$$;

CREATE TEMP TABLE r (k text PRIMARY KEY, v integer);
CREATE TEMP TABLE res (k text PRIMARY KEY, v text);
CREATE TEMP TABLE pos (k text PRIMARY KEY, v tid);

-- Fixtures: a 出版社 with one シリーズ, a known 著作 with three 体現形:
--   31040 (ISBN X1 9784758000109): copy 31050 shelved
--   31041 (ISBN X2 9784758000116): copy 31051 damaged
--   31042 (ISBN X3 9784758000123): copy 31052 want
--   31043 (ISBN X4 9784758000185): copy 31053 out of print
--   31044 (ISBN X5 9784758000192): copy 31054 ordered
--   31045 (ISBN X6 9784758000208): copy 31055 out of print
--   31047 (ISBN X7 9784758000321): copy 31056 pending, both from discovery
-- a finished 著作 31011 (完結) with a ja 表現形, and 購入 31095, which bought
-- ten adds, and 31096, which bought one. No 体現形 has the other ISBNs.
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
(31035, 31020, '単行本', '12'),
(31036, 31020, '単行本', '13');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示) VALUES
(31040, 31030, '冊子', '9784758000109', 31000, '通常版'),
(31041, 31031, '冊子', '9784758000116', 31000, '通常版'),
(31042, 31032, '冊子', '9784758000123', 31000, '通常版'),
(31043, 31033, '冊子', '9784758000185', 31000, '通常版'),
(31044, 31034, '冊子', '9784758000192', 31000, '通常版'),
(31045, 31035, '冊子', '9784758000208', 31000, '通常版'),
(31047, 31036, '冊子', '9784758000321', 31000, '通常版');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(31050, 31040, 'shelved'),
(31051, 31041, 'damaged'),
(31052, 31042, 'want'),
(31053, 31043, 'out of print'),
(31054, 31044, 'ordered'),
(31055, 31045, 'out of print'),
(31056, 31047, 'pending');
INSERT INTO release_origin (体現形_id, source, originated_at) VALUES (31047, 'discovery', now());
INSERT INTO item_origin (個別資料_id, source, originated_at) VALUES (31056, 'discovery', now());
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント, 連載状況) VALUES (31011, '完結作品', '完結作品', '完結');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (31021, 31011, 'ja', true, '完結作品. ja');
INSERT INTO 小売店 (id, english_name) VALUES (31090, '試験書店');
INSERT INTO 購入 (id, 小売店_id, purchased_at, currency) VALUES
(31095, 31090, '2026-12-20 10:00+09', 'jpy'),
(31096, 31090, '2026-12-21 10:00+09', 'jpy');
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
(31110, '31000000-0000-4000-8000-000000000110', '9784758000208'),
(31111, '31000000-0000-4000-8000-000000000111', '9784758000307'),
(31112, '31000000-0000-4000-8000-000000000112', '9784758000314'),
(31113, '31000000-0000-4000-8000-000000000113', '9784758000321'),
(31114, '31000000-0000-4000-8000-000000000114', '9784758000338'),
(31115, '31000000-0000-4000-8000-000000000115', '9784758000338'),
(31116, '31000000-0000-4000-8000-000000000116', '9784758000130'),
(31117, '31000000-0000-4000-8000-000000000117', '9784758000130');
-- 31101 is for research and 31103 queued: the copy takes the add's status (D7).
UPDATE shop_add SET copy_status = 'research' WHERE id = 31101;
UPDATE shop_add SET copy_status = 'queued' WHERE id = 31103;
-- The bought adds' lines (record_purchase writes the line, then links the add).
INSERT INTO purchase_line (id, 購入_id, currency, line_number, price) VALUES
(31120, 31095, 'jpy', 1, 500),
(31121, 31095, 'jpy', 2, 500),
(31122, 31095, 'jpy', 3, 400),
(31123, 31095, 'jpy', 4, 300),
(31124, 31095, 'jpy', 5, 600),
(31125, 31095, 'jpy', 6, 700),
(31126, 31095, 'jpy', 7, 800),
(31127, 31095, 'jpy', 8, 660),
(31128, 31095, 'jpy', 9, 660),
(31129, 31095, 'jpy', 10, 500),
(31130, 31096, 'jpy', 1, 500);
INSERT INTO shop_add_purchase (shop_add_id, purchase_line_id) VALUES
(31104, 31120),
(31105, 31121),
(31108, 31122),
(31109, 31123),
(31111, 31124),
(31112, 31125),
(31113, 31126),
(31114, 31127),
(31115, 31128),
(31116, 31129),
(31117, 31130);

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
SELECT results_eq(
    $$ SELECT ro.source::text, ros.shop_add_id, io.source::text, ios.shop_add_id
       FROM 個別資料 AS c
       JOIN release_origin AS ro ON ro.体現形_id = c.体現形_id
       JOIN release_origin_shop_add AS ros ON ros.体現形_id = c.体現形_id
       JOIN item_origin AS io ON io.個別資料_id = c.id
       JOIN item_origin_shop_add AS ios ON ios.個別資料_id = c.id
       WHERE c.id = (SELECT v FROM r WHERE k = 'new') $$,
    $$ VALUES ('shop_add', 31100, 'shop_add', 31100) $$,
    'apply_add new work: Unknown work added, An add creates a volume: the 体現形 and copy have origin shop_add naming the add'
);

--
-- apply_add: a known 著作, no シリーズ
--

INSERT INTO r SELECT 'work_rows', count(*) FROM purchase_line_work;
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
    (SELECT c.status::text FROM 個別資料 AS c WHERE c.id = (SELECT v FROM r WHERE k = 'known')),
    'research',
    'apply_add known work: the copy takes the add''s status (research)'
);
SELECT is(
    (SELECT count(*)::integer FROM 著作 WHERE title = '既知作品'),
    1,
    'apply_add known work: no new 著作'
);
SELECT results_eq(
    $$ SELECT (SELECT count(*)::integer FROM purchase_line_work) - (SELECT v FROM r WHERE k = 'work_rows'),
           ro.source::text, ros.shop_add_id, io.source::text, ios.shop_add_id
       FROM 個別資料 AS c
       JOIN release_origin AS ro ON ro.体現形_id = c.体現形_id
       JOIN release_origin_shop_add AS ros ON ros.体現形_id = c.体現形_id
       JOIN item_origin AS io ON io.個別資料_id = c.id
       JOIN item_origin_shop_add AS ios ON ios.個別資料_id = c.id
       WHERE c.id = (SELECT v FROM r WHERE k = 'known') $$,
    $$ VALUES (0, 'shop_add', 31101, 'shop_add', 31101) $$,
    'An add that is not bought records no work: no work row; origins shop_add'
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
    $$ SELECT v, 'queued', 'added' FROM r WHERE k = 'damaged' $$,
    'apply_add known ISBN with no listed or owned copy: a copy with the add''s status (queued), and the add is added'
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

-- Where each bought add's work stands (D8): 31104 went to 既知作品 (連載中,
-- with ja 体現形), 31111 goes to 完結作品, and 31112 to a new 著作.
INSERT INTO r
SELECT 'collected', pg_temp.worker_apply(31111, '{
    "著作_id": 31011, "title": "完結作品",
    "著作_ap": "完結作品", "表現形_ap": "完結作品. ja",
    "巻次": "1", "出版社_id": 31000
}');
INSERT INTO r
SELECT 'new_work', pg_temp.worker_apply(31112, '{
    "著作_id": null, "title": "新作品", "著作_ap": "新作品", "表現形_ap": "新作品. ja",
    "巻次": "1", "出版社_id": 31000
}');
SELECT results_eq(
    $$ SELECT w.purchase_line_id, w.work::text FROM purchase_line_work AS w
       WHERE w.purchase_line_id IN (31120, 31124, 31125) ORDER BY w.purchase_line_id $$,
    $$ VALUES (31120, 'followed_series'), (31124, 'collected_work'), (31125, 'new_work') $$,
    'A processed add records where its work stands: followed_series, collected_work, new_work'
);

INSERT INTO r SELECT 'matched', pg_temp.worker_apply(31113);
SELECT results_eq(
    $$ SELECT c.id, c.status::text, i.purchase_line_id, o.source::text,
           (SELECT count(*)::integer FROM item_origin_shop_add AS s WHERE s.個別資料_id = c.id)
       FROM 個別資料 AS c
       JOIN purchase_item AS i ON i.個別資料_id = c.id
       JOIN item_origin AS o ON o.個別資料_id = c.id
       WHERE c.id = (SELECT v FROM r WHERE k = 'matched') $$,
    $$ VALUES (31056, 'purchased', 31126, 'discovery', 0) $$,
    'A matched copy keeps its origin: the pending copy keeps discovery'
);

-- Two lines of one unknown ISBN; the second line's add is processed first,
-- and makes the 体現形.
INSERT INTO r
SELECT 'second_line', pg_temp.worker_apply(31115, '{
    "著作_id": 31010, "title": "既知作品",
    "著作_ap": "既知作品", "表現形_ap": "既知作品. ja",
    "巻次": "14", "出版社_id": 31000
}');
INSERT INTO r SELECT 'first_line', pg_temp.worker_apply(31114);
SELECT results_eq(
    $$ SELECT i.purchase_line_id, c.status::text
       FROM 個別資料 AS c JOIN purchase_item AS i ON i.個別資料_id = c.id
       WHERE c.id IN ((SELECT v FROM r WHERE k = 'first_line'), (SELECT v FROM r WHERE k = 'second_line'))
       ORDER BY i.purchase_line_id $$,
    $$ VALUES (31127, 'purchased'), (31128, 'duplicate') $$,
    'Two bought adds of one ISBN: purchased then duplicate, by line number (the second line''s add processed first)'
);

-- 31100 (not bought) made a want copy of its ISBN; 31116 bought it.
INSERT INTO r SELECT 'took_want', pg_temp.worker_apply(31116);
SELECT results_eq(
    $$ SELECT c.id = (SELECT v FROM r WHERE k = 'new'), c.status::text,
           array(SELECT d.shop_add_id FROM shop_add_added AS d WHERE d.個別資料_id = c.id ORDER BY 1),
           array(SELECT i.purchase_line_id FROM purchase_item AS i WHERE i.個別資料_id = c.id)
       FROM 個別資料 AS c WHERE c.id = (SELECT v FROM r WHERE k = 'took_want') $$,
    $$ VALUES (true, 'purchased', ARRAY[31100, 31116], ARRAY[31129]) $$,
    'A bought add takes the want copy an earlier add made: two shop_add_added rows for one copy, one purchase line'
);

-- 31117, on another 購入, of the ISBN 31116 has just bought.
INSERT INTO r SELECT 'owned_add', pg_temp.worker_apply(31117);
SELECT results_eq(
    $$ SELECT c.id <> (SELECT v FROM r WHERE k = 'took_want'), c.status::text, i.purchase_line_id
       FROM 個別資料 AS c JOIN purchase_item AS i ON i.個別資料_id = c.id
       WHERE c.id = (SELECT v FROM r WHERE k = 'owned_add') $$,
    $$ VALUES (true, 'duplicate', 31130) $$,
    'A bought add of a volume already owned: new copy duplicate, the line is that copy''s'
);

-- A dollar receipt's unknown ISBN, recorded by record_purchase, then
-- processed.
INSERT INTO r
SELECT 'usd_purchase', record_purchase(
    op_id => '31000000-0000-4000-8000-000000000300', 小売店_id => 31090,
    purchased_at => '2026-12-11 12:20-08', currency => 'usd',
    lines => '[{"isbn": "9784758000345", "price": 44.99, "discounts": [{"amount": 4.50, "name": "PROM DISC. 10%"}]}]'
);
INSERT INTO r
SELECT 'usd_line_work', count(*) FROM purchase_line_work AS w
JOIN purchase_line AS l ON l.id = w.purchase_line_id
WHERE l.購入_id = (SELECT v FROM r WHERE k = 'usd_purchase');
INSERT INTO r
SELECT 'usd_copy', pg_temp.worker_apply(
    (SELECT id FROM shop_add WHERE isbn = '9784758000345'),
    '{"著作_id": 31010, "title": "既知作品", "著作_ap": "既知作品", "表現形_ap": "既知作品. ja",
      "巻次": "20", "出版社_id": 31000}'
);
SELECT results_eq(
    $$ SELECT c.status::text, l.currency::text, l.price, d.amount, d.name, k.kind::text
       FROM 個別資料 AS c
       JOIN purchase_item AS i ON i.個別資料_id = c.id
       JOIN purchase_line AS l ON l.id = i.purchase_line_id
       JOIN purchase_line_discount AS d ON d.purchase_line_id = l.id
       JOIN purchase_line_prior_kind AS k ON k.purchase_line_id = l.id
       WHERE c.id = (SELECT v FROM r WHERE k = 'usd_copy') $$,
    $$ VALUES ('purchased', 'usd', 44.99::numeric, 4.50::numeric, 'PROM DISC. 10%', 'isbn_not_in_database') $$,
    'Bought add on a dollar receipt processed: the line keeps usd 44.99 and its discount, prior isbn_not_in_database'
);
SELECT results_eq(
    $$ SELECT (SELECT v FROM r WHERE k = 'usd_line_work'), count(*)::integer, min(w.work::text)
       FROM purchase_line_work AS w
       JOIN purchase_line AS l ON l.id = w.purchase_line_id
       WHERE l.購入_id = (SELECT v FROM r WHERE k = 'usd_purchase') $$,
    $$ VALUES (0, 1, 'followed_series') $$,
    'One work fact per line: one row, written by apply_add (record_purchase wrote none)'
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
-- The owner settles a kept add (settle-kept-adds)
--
-- Fixtures: 出版社 31001 and 31002; adds
--   31140 (ISBN 9784758000406): kept not_found 2 days ago
--   31141 (ISBN 9784758000413): kept ambiguous, naming 31000 and 31001
--   31142 (ISBN 9784758000420): kept ambiguous, naming none
--   31143 (ISBN 9784758000437): kept not_found, bought on line 31131
INSERT INTO 出版社 (id, native_name, english_name) VALUES
(31001, '一迅社別館', 'Ichijinsha Annex'),
(31002, '第三出版', 'Third Press');
INSERT INTO shop_add (id, op_id, isbn) VALUES
(31140, '31000000-0000-4000-8000-000000000140', '9784758000406'),
(31141, '31000000-0000-4000-8000-000000000141', '9784758000413'),
(31142, '31000000-0000-4000-8000-000000000142', '9784758000420'),
(31143, '31000000-0000-4000-8000-000000000143', '9784758000437');
INSERT INTO purchase_line (id, 購入_id, currency, line_number, price) VALUES (31131, 31096, 'jpy', 2, 500);
INSERT INTO shop_add_purchase (shop_add_id, purchase_line_id) VALUES (31143, 31131);
INSERT INTO shop_add_kept (shop_add_id, reason, modified_at)
VALUES (31140, 'not_found', now() - interval '2 days');
DO $$ BEGIN PERFORM pg_temp.worker_keep(31141, 'ambiguous', '2 publishers', ARRAY[31000, 31001]); END $$;
DO $$ BEGIN PERFORM pg_temp.worker_keep(31142, 'ambiguous', NULL, NULL, '{"title": "保持作品 1", "creators": [], "出版者": "第三出版"}'); END $$;
DO $$ BEGIN PERFORM pg_temp.worker_keep(31143, 'not_found'); END $$;

SELECT is(add_retry_interval(), interval '7 days', 'add_retry_interval is 7 days');
SELECT results_eq(
    $$ SELECT s.next_retry_at = k.modified_at + interval '7 days',
           s.next_retry_at BETWEEN now() + interval '4 days 23 hours' AND now() + interval '5 days 1 hour'
       FROM shop_add_state AS s JOIN shop_add_kept AS k ON k.shop_add_id = s.shop_add_id
       WHERE s.shop_add_id = 31140 $$,
    $$ VALUES (true, true) $$,
    'next_retry_at: a not_found add kept 2 days ago is next looked up 5 days from now'
);
SELECT is(
    (SELECT next_retry_at FROM shop_add_state WHERE shop_add_id = 31142),
    NULL::timestamptz,
    'next_retry_at: NULL for an ambiguous add'
);
SELECT is(
    (SELECT publishers FROM shop_add_state WHERE shop_add_id = 31141),
    '[{"出版社_id": 31000, "native_name": "一迅社"}, {"出版社_id": 31001, "native_name": "一迅社別館"}]'::jsonb,
    'keep_add names the matching 出版社: publishers lists both, by name'
);
DO $$ BEGIN PERFORM pg_temp.worker_keep(31141, 'ambiguous', '2 publishers', ARRAY[31001, 31002]); END $$;
SELECT results_eq(
    $$ SELECT 出版社_id FROM shop_add_kept_publisher WHERE shop_add_id = 31141 ORDER BY 出版社_id $$,
    $$ VALUES (31001), (31002) $$,
    'keep_add again replaces the named 出版社'
);
DO $$ BEGIN PERFORM pg_temp.worker_keep(31141, 'ambiguous', '2 publishers', ARRAY[31000, 31001]); END $$;

-- keep_add stores the record it found (shop-adds-polish D1)
DO $$ BEGIN PERFORM pg_temp.worker_keep(31141, 'ambiguous', '2 publishers', ARRAY[31000, 31001],
    '{"title": "試験 1", "creators": ["試験, 次郎"], "出版者": "一迅社"}'); END $$;
DO $$ BEGIN PERFORM pg_temp.worker_keep(31141, 'ambiguous', '2 publishers', ARRAY[31000, 31001],
    '{"title": "試験 2", "creators": ["試験, 太郎"], "出版者": "一迅社 / 一迅社別館"}'); END $$;
SELECT results_eq(
    $$ SELECT s.found, f.title, f.creators, f.出版者
       FROM shop_add_state AS s JOIN shop_add_found AS f ON f.shop_add_id = s.shop_add_id
       WHERE s.shop_add_id = 31141 $$,
    $$ VALUES ('{"title": "試験 2", "creators": ["試験, 太郎"], "出版者": "一迅社 / 一迅社別館"}'::jsonb,
               '試験 2', ARRAY['試験, 太郎'], '一迅社 / 一迅社別館') $$,
    'Two 出版社 matched: keep_add writes shop_add_found, a repeat replaces it, and shop_add_state.found shows it'
);
DO $$ BEGIN PERFORM pg_temp.worker_keep(31141, 'not_found'); END $$;
SELECT results_eq(
    $$ SELECT s.found, (SELECT count(*)::integer FROM shop_add_found WHERE shop_add_id = 31141)
       FROM shop_add_state AS s WHERE s.shop_add_id = 31141 $$,
    $$ VALUES (NULL::jsonb, 0) $$,
    'Kept again without a record: keep_add with found NULL removes it'
);
DO $$ BEGIN PERFORM pg_temp.worker_keep(31141, 'ambiguous', '2 publishers', ARRAY[31000, 31001],
    '{"title": "試験 2", "creators": ["試験, 太郎"], "出版者": "一迅社 / 一迅社別館"}'); END $$;
SELECT is(
    ARRAY[
        pg_temp.err($$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}', $q$ INSERT INTO shop_add_found (shop_add_id, title, 出版者) VALUES (31140, '偽', '偽') $q$) $$) ~ '^42501 ',
        pg_temp.err($$ SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}', $q$ UPDATE shop_add_found SET title = '偽' WHERE shop_add_id = 31141 $q$) $$) ~ '^42501 '
    ],
    ARRAY[true, true],
    'Only the processor writes it: authenticated INSERT and UPDATE on shop_add_found are refused (42501)'
);

-- set_add_status
INSERT INTO res SELECT 'status1', pg_temp.owner_call($$ set_add_status('31000000-0000-4000-8000-000000000140', 'research') $$);
INSERT INTO pos SELECT 'status', ctid FROM shop_add WHERE id = 31140;
INSERT INTO res SELECT 'status2', set_add_status('31000000-0000-4000-8000-000000000140', 'research');
SELECT results_eq(
    $$ SELECT s.state, s.copy_status::text, (SELECT v FROM res WHERE k = 'status1'),
           (SELECT v FROM res WHERE k = 'status2'),
           a.ctid = (SELECT v FROM pos WHERE k = 'status')
       FROM shop_add_state AS s JOIN shop_add AS a ON a.id = s.shop_add_id
       WHERE s.shop_add_id = 31140 $$,
    $$ VALUES ('kept', 'research', 'kept', 'kept', true) $$,
    'set_add_status: Status of a kept add changed; a repeat returns kept and writes nothing'
);
INSERT INTO res
SELECT 'added_status', a.copy_status || '/' || c.status
FROM shop_add AS a JOIN shop_add_added AS d ON d.shop_add_id = a.id JOIN 個別資料 AS c ON c.id = d.個別資料_id
WHERE a.id = 31100;
SELECT is(
    pg_temp.err($$ SELECT set_add_status('31000000-0000-4000-8000-000000000100', 'research') $$) ~ '^55000 '
    AND (SELECT a.copy_status || '/' || c.status = (SELECT v FROM res WHERE k = 'added_status')
         FROM shop_add AS a JOIN shop_add_added AS d ON d.shop_add_id = a.id JOIN 個別資料 AS c ON c.id = d.個別資料_id
         WHERE a.id = 31100),
    true,
    'set_add_status: Status of an added add is fixed (55000)'
);
SELECT is(
    pg_temp.err($$ SELECT set_add_status('31000000-0000-4000-8000-000000000143', 'research') $$) ~ '^55000 '
    AND (SELECT copy_status = 'want' FROM shop_add WHERE id = 31143),
    true,
    'set_add_status: Status of a bought add is fixed (55000)'
);

-- choose_add_publisher
INSERT INTO res SELECT 'bad_choice', pg_temp.err($$ SELECT choose_add_publisher('31000000-0000-4000-8000-000000000141', 31002) $$);
SELECT results_eq(
    $$ SELECT (SELECT v ~ '^22023 ' FROM res WHERE k = 'bad_choice'), s.state,
           (SELECT count(*)::integer FROM shop_add_publisher_choice WHERE shop_add_id = 31141)
       FROM shop_add_state AS s WHERE s.shop_add_id = 31141 $$,
    $$ VALUES (true, 'kept', 0) $$,
    'choose_add_publisher: A 出版社 the add does not name is refused (22023)'
);
INSERT INTO res SELECT 'choice1', pg_temp.owner_call($$ choose_add_publisher('31000000-0000-4000-8000-000000000141', 31000) $$);
SELECT results_eq(
    $$ SELECT s.state, (SELECT v FROM res WHERE k = 'choice1'),
           (SELECT array_agg(出版社_id) FROM shop_add_publisher_choice WHERE shop_add_id = 31141),
           (SELECT count(*)::integer FROM shop_add_kept WHERE shop_add_id = 31141),
           (SELECT count(*)::integer FROM shop_add_kept_publisher WHERE shop_add_id = 31141)
       FROM shop_add_state AS s WHERE s.shop_add_id = 31141 $$,
    $$ VALUES ('queued', 'queued', ARRAY[31000], 0, 0) $$,
    'choose_add_publisher: queued with the choice'
);
SELECT is(
    (SELECT found ->> 'title' FROM shop_add_state WHERE shop_add_id = 31141),
    '試験 2',
    'choose_add_publisher leaves the record found'
);
INSERT INTO pos SELECT 'choice', ctid FROM shop_add_publisher_choice WHERE shop_add_id = 31141;
INSERT INTO res SELECT 'choice2', choose_add_publisher('31000000-0000-4000-8000-000000000141', 31000);
INSERT INTO res SELECT 'choice3', pg_temp.err($$ SELECT choose_add_publisher('31000000-0000-4000-8000-000000000141', 31001) $$);
SELECT results_eq(
    $$ SELECT (SELECT v FROM res WHERE k = 'choice2'), (SELECT v ~ '^55000 ' FROM res WHERE k = 'choice3'),
           (SELECT ctid = (SELECT v FROM pos WHERE k = 'choice') FROM shop_add_publisher_choice WHERE shop_add_id = 31141),
           (SELECT array_agg(出版社_id) FROM shop_add_publisher_choice WHERE shop_add_id = 31141) $$,
    $$ VALUES ('queued', true, true, ARRAY[31000]) $$,
    'choose_add_publisher: a repeat returns queued and writes nothing; another choice on a queued add is refused (55000)'
);

-- retry_add
INSERT INTO res SELECT 'retry1', pg_temp.owner_call($$ retry_add('31000000-0000-4000-8000-000000000142') $$);
INSERT INTO res SELECT 'retry2', retry_add('31000000-0000-4000-8000-000000000142');
SELECT results_eq(
    $$ SELECT s.state, (SELECT v FROM res WHERE k = 'retry1'), (SELECT v FROM res WHERE k = 'retry2'),
           (SELECT count(*)::integer FROM shop_add_kept WHERE shop_add_id = 31142)
       FROM shop_add_state AS s WHERE s.shop_add_id = 31142 $$,
    $$ VALUES ('queued', 'queued', 'queued', 0) $$,
    'retry_add: A kept ambiguous add is retried; a repeat returns queued'
);
SELECT is(
    (SELECT found FROM shop_add_state WHERE shop_add_id = 31142),
    '{"title": "保持作品 1", "creators": [], "出版者": "第三出版"}'::jsonb,
    'Kept with the record through a retry: retry_add leaves it'
);

-- withdraw_add
SELECT is(
    pg_temp.err($$ SELECT withdraw_add('31000000-0000-4000-8000-000000000100') $$) ~ '^55000 '
    AND (SELECT state = 'added' FROM shop_add_state WHERE shop_add_id = 31100),
    true,
    'withdraw_add: An added add cannot be withdrawn (55000)'
);
SELECT is(
    pg_temp.err($$ SELECT withdraw_add('31000000-0000-4000-8000-000000000143') $$) ~ '^55000 '
    AND (SELECT state = 'kept' FROM shop_add_state WHERE shop_add_id = 31143),
    true,
    'withdraw_add: A bought add cannot be withdrawn (55000)'
);
INSERT INTO res SELECT 'withdraw1', pg_temp.owner_call($$ withdraw_add('31000000-0000-4000-8000-000000000140') $$);
INSERT INTO res SELECT 'withdraw2', withdraw_add('31000000-0000-4000-8000-000000000140');
SELECT results_eq(
    $$ SELECT (SELECT v FROM res WHERE k = 'withdraw1'), (SELECT v FROM res WHERE k = 'withdraw2'),
           (SELECT count(*)::integer FROM shop_add_withdrawn WHERE shop_add_id = 31140),
           (SELECT kept_reason::text FROM shop_add_withdrawn WHERE shop_add_id = 31140),
           s.state, s.reason::text, s.next_retry_at
       FROM shop_add_state AS s WHERE s.shop_add_id = 31140 $$,
    $$ VALUES ('withdrawn', 'withdrawn', 1, 'not_found', 'withdrawn', 'not_found', NULL::timestamptz) $$,
    'withdraw_add: Withdrawing twice'
);

-- A withdrawn add is the worker's no longer
DO $$ BEGIN PERFORM pg_temp.worker_keep(31140, 'not_found'); END $$;
SELECT results_eq(
    $$ SELECT s.state, (SELECT count(*)::integer FROM shop_add_kept WHERE shop_add_id = 31140)
       FROM shop_add_state AS s WHERE s.shop_add_id = 31140 $$,
    $$ VALUES ('withdrawn', 0) $$,
    'a withdrawn add stays withdrawn: keep_add writes nothing'
);
SELECT results_eq(
    $$ SELECT pg_temp.worker_apply(31140, '{
           "title": "取下作品", "著作_ap": "取下作品", "表現形_ap": "取下作品. ja",
           "巻次": "1", "出版社_id": 31000
       }'), (SELECT count(*)::integer FROM 体現形 WHERE isbn = '9784758000406') $$,
    $$ VALUES (NULL::integer, 0) $$,
    'apply_add on a withdrawn add returns NULL and writes no copy'
);

-- A withdrawn add cannot be bought, whatever the order of the writes
INSERT INTO purchase_line (id, 購入_id, currency, line_number, price) VALUES (31132, 31096, 'jpy', 3, 500);
SELECT throws_ok(
    $$
    INSERT INTO shop_add_purchase (shop_add_id, purchase_line_id) VALUES (31140, 31132);
    SET CONSTRAINTS shop_add_outcome_exclusive IMMEDIATE;
    $$,
    '23514', NULL, 'shop_add_purchase: a withdrawn add cannot be bought (23514 at commit)'
);
DELETE FROM purchase_line WHERE id = 31132;
SELECT is(
    pg_temp.err($$ SELECT set_add_status('31000000-0000-4000-8000-000000000142', NULL) $$) ~ '^22004 ',
    true,
    'set_add_status: a NULL status is refused (22004)'
);

-- Who may call them
SELECT is(
    pg_temp.err($$ SELECT pg_temp.as_role('discovery_worker', '{"role":"discovery_worker"}', $q$ SELECT withdraw_add('31000000-0000-4000-8000-000000000143') $q$) $$) ~ '^42501 ',
    true,
    'withdraw_add: The worker cannot withdraw (42501)'
);
SELECT is(
    ARRAY[
        has_function_privilege('authenticated', 'set_add_status(uuid, item_status)', 'EXECUTE'),
        has_function_privilege('authenticated', 'retry_add(uuid)', 'EXECUTE'),
        has_function_privilege('authenticated', 'choose_add_publisher(uuid, integer)', 'EXECUTE'),
        has_function_privilege('authenticated', 'withdraw_add(uuid)', 'EXECUTE'),
        has_function_privilege('discovery_worker', 'set_add_status(uuid, item_status)', 'EXECUTE'),
        has_function_privilege('discovery_worker', 'retry_add(uuid)', 'EXECUTE'),
        has_function_privilege('discovery_worker', 'choose_add_publisher(uuid, integer)', 'EXECUTE'),
        has_function_privilege('discovery_worker', 'withdraw_add(uuid)', 'EXECUTE'),
        has_function_privilege('service_role', 'set_add_status(uuid, item_status)', 'EXECUTE'),
        has_function_privilege('service_role', 'retry_add(uuid)', 'EXECUTE'),
        has_function_privilege('service_role', 'choose_add_publisher(uuid, integer)', 'EXECUTE'),
        has_function_privilege('service_role', 'withdraw_add(uuid)', 'EXECUTE'),
        has_function_privilege('anon', 'set_add_status(uuid, item_status)', 'EXECUTE'),
        has_function_privilege('anon', 'retry_add(uuid)', 'EXECUTE'),
        has_function_privilege('anon', 'choose_add_publisher(uuid, integer)', 'EXECUTE'),
        has_function_privilege('anon', 'withdraw_add(uuid)', 'EXECUTE')
    ],
    ARRAY[true, true, true, true, false, false, false, false, false, false, false, false, false, false, false, false],
    'grants: EXECUTE on the owner''s add functions for authenticated only'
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
        has_function_privilege('service_role', 'keep_add(integer, shop_add_kept_reason, text, integer[], jsonb)', 'EXECUTE'),
        has_function_privilege('discovery_worker', 'apply_add(integer, jsonb)', 'EXECUTE'),
        has_function_privilege('discovery_worker', 'keep_add(integer, shop_add_kept_reason, text, integer[], jsonb)', 'EXECUTE')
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

SELECT lives_ok(
    $$ SET CONSTRAINTS ALL IMMEDIATE $$,
    'apply_add''s rows pass check_origin and check_purchase_line at commit'
);

SELECT * FROM finish();
ROLLBACK;
