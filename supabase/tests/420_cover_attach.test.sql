BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(31);

-- cover_fetch, cover_gaps and attach_main_cover (migration 20261223000300;
-- change cover-attach, design D2, D4 and D7). One world; fixtures are in the
-- 42000 block.

-- The login role is created by the migration; this transaction may switch to
-- it, rolled back with the file.
GRANT cover_fetcher TO postgres WITH INHERIT FALSE, SET TRUE;

-- Runs a statement as role r and returns 'ok', or the SQLSTATE it raised. The
-- failed statement's writes are rolled back.
CREATE FUNCTION pg_temp.err_state(r text, statement text)
RETURNS text
LANGUAGE plpgsql
AS $$
BEGIN
    EXECUTE format('SET LOCAL ROLE %I', r);
    EXECUTE statement;
    RESET ROLE;
    RETURN 'ok';
EXCEPTION
    WHEN OTHERS THEN
        RESET ROLE;
        RETURN SQLSTATE;
END;
$$;

-- 出版社 P; 著作 W with 巻 1 to 8 (巻 N is 体現形 4203N). Each volume's 個別資料
-- and 書影 are below.
INSERT INTO 出版社 (id, native_name, english_name) VALUES (42000, '試験出版', 'Test Pub');
INSERT INTO シリーズ (id, 出版社_id, name) VALUES (42001, 42000, '試験レーベル');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (42010, '表紙試験', '表紙試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (42011, 42010, 'ja', true, '表紙試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (42011, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次)
SELECT 42020 + n, 42011, '単行本', n::text FROM generate_series(1, 8) AS n;
INSERT INTO 体現形 (id, 巻_id, キャリア種別, 出版社_id, 版表示)
SELECT 42030 + n, 42020 + n, '冊子', 42000, '通常版' FROM generate_series(1, 8) AS n;
-- 巻 1 is in a シリーズ, and has three copies in three groups (one row, not three).
INSERT INTO 体現形_シリーズ (体現形_id, シリーズ_id) VALUES (42031, 42001);
INSERT INTO 個別資料 (体現形_id, status) VALUES
(42031, 'shelved'), (42031, 'want'), (42031, 'queued'),
-- 巻 2: want only, no cover. 巻 3: want, with a main 書影. 巻 4: in cart only.
-- 巻 5: digital-only. 巻 6: ordered only. 巻 7: want, with a 書影 that is not main.
-- 巻 8: out of print.
(42032, 'want'), (42033, 'want'), (42034, 'in cart'), (42035, 'digital-only'),
(42036, 'ordered'), (42037, 'want'), (42038, 'out of print');
INSERT INTO 書影 (体現形_id, image_path, image_mime, is_main) VALUES
(42033, '42033/old.jpg', 'image/jpeg', true),
(42037, '42037/side.jpg', 'image/jpeg', false);

-- cover_gaps

SELECT is(
    (
        SELECT array_agg(column_name::text ORDER BY ordinal_position)
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'cover_gaps'
    ),
    ARRAY[
        '体現形_id', '著作の優先タイトル', '巻次', '出版社', 'シリーズ', 'isbn', 'groups', 'amazon_url',
        'publisher_url', 'homepage_url'
    ],
    'cover_gaps: columns'
);
SELECT is(
    (SELECT groups FROM cover_gaps WHERE 体現形_id = 42032),
    ARRAY['wanted'],
    'cover_gaps lists a want-only volume with no cover'
);
SELECT is(
    (SELECT count(*)::integer FROM cover_gaps WHERE 体現形_id = 42033),
    0,
    'cover_gaps leaves out a volume with a main 書影'
);
SELECT is(
    (SELECT count(*)::integer FROM cover_gaps WHERE 体現形_id = 42037),
    1,
    'cover_gaps lists a volume whose 書影 is not main'
);
SELECT is(
    (SELECT count(*)::integer FROM cover_gaps WHERE 体現形_id IN (42034, 42036, 42038)),
    0,
    'cover_gaps leaves out an in-cart-only, an ordered-only and an out-of-print volume'
);
SELECT is(
    (SELECT groups FROM cover_gaps WHERE 体現形_id = 42035),
    ARRAY['digital'],
    'cover_gaps lists digital-only with groups {digital}'
);
SELECT is(
    (SELECT array_agg(groups::text) FROM cover_gaps WHERE 体現形_id = 42031),
    ARRAY['{owned,wanted,queued}'],
    'cover_gaps: one row per volume, groups in order, for three copies'
);

SELECT set_config('request.jwt.claims', '{"role":"authenticated","aal":"aal2"}', true);
SET LOCAL ROLE authenticated;
SELECT is(
    (SELECT count(*)::integer FROM cover_gaps WHERE 体現形_id = 42032),
    1,
    'cover_gaps: readable by authenticated at aal2'
);
RESET ROLE;

-- cover_fetch: checks

INSERT INTO cover_fetch (id, 体現形_id, url) OVERRIDING SYSTEM VALUE VALUES (42100, 42032, 'https://example.com/a.jpg');
SELECT is(
    (SELECT state::text || '|' || (requested_at IS NOT NULL)::text FROM cover_fetch WHERE id = 42100),
    'pending|true',
    'cover_fetch: a new request is pending and timed'
);
SELECT throws_ok(
    $$ UPDATE cover_fetch SET state = 'done' WHERE id = 42100 $$,
    '23514',
    NULL,
    'done without bytes fails'
);
SELECT throws_ok(
    $$ UPDATE cover_fetch SET bytes = '\x00', mime = 'image/png' WHERE id = 42100 $$,
    '23514',
    NULL,
    'pending with bytes fails'
);
SELECT throws_ok(
    $$ UPDATE cover_fetch SET state = 'refused' WHERE id = 42100 $$,
    '23514',
    NULL,
    'refused without a refusal fails'
);
SELECT throws_ok(
    $$ UPDATE cover_fetch SET state = 'done', bytes = '\x00', mime = 'image/gif' WHERE id = 42100 $$,
    '23514',
    NULL,
    'done with a mime outside png, jpeg and webp fails'
);
SELECT throws_ok(
    $$ INSERT INTO cover_fetch (体現形_id, url) VALUES (42032, 'ftp://example.com/a.jpg') $$,
    '23514',
    NULL,
    'a non-http url fails'
);
SELECT is(
    (SELECT confdeltype::text FROM pg_constraint WHERE conrelid = 'cover_fetch'::regclass AND contype = 'f'),
    'r',
    'cover_fetch: its 体現形 key is RESTRICT (a deviation from design D4''s CASCADE)'
);

-- cover_fetch: who may do what

SELECT is(
    pg_temp.err_state('authenticated', $$ INSERT INTO cover_fetch (体現形_id, url) VALUES (42032, 'http://example.com/b.png') $$),
    'ok',
    'authenticated can request a fetch with 体現形_id and url'
);
SELECT is(
    pg_temp.err_state('authenticated', $$ INSERT INTO cover_fetch (体現形_id, url, state) VALUES (42032, 'http://example.com/c.png', 'done') $$),
    '42501',
    'authenticated cannot insert state'
);
SELECT is(
    pg_temp.err_state('authenticated', $$ UPDATE cover_fetch SET url = 'http://example.com/d.png' $$),
    '42501',
    'authenticated cannot update a request'
);
SELECT is(
    pg_temp.err_state('cover_fetcher', $$ UPDATE cover_fetch SET state = 'fetching', claimed_at = now() WHERE id = 42100 $$),
    'ok',
    'cover_fetcher can claim a request'
);
SELECT is(
    pg_temp.err_state('cover_fetcher', $$ UPDATE cover_fetch SET url = 'http://example.com/e.png' $$),
    '42501',
    'cover_fetcher cannot update url'
);
SELECT is(
    has_table_privilege('cover_fetcher', '"体現形"', 'SELECT'),
    false,
    'cover_fetcher cannot select 体現形'
);
SELECT is_empty(
    $$
        SELECT c.oid::regclass || ' ' || p.priv
        FROM pg_class AS c
        CROSS JOIN unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER']) AS p (priv)
        WHERE
            c.relnamespace = 'public'::regnamespace
            AND c.relkind IN ('r', 'v', 'm', 'p', 'f')
            AND c.relname <> 'cover_fetch'
            AND (
                has_table_privilege('cover_fetcher', c.oid, p.priv)
                OR (
                    p.priv IN ('SELECT', 'INSERT', 'UPDATE', 'REFERENCES')
                    AND has_any_column_privilege('cover_fetcher', c.oid, p.priv)
                )
            )
        UNION ALL
        SELECT c.oid::regclass || ' USAGE'
        FROM pg_class AS c
        WHERE
            c.relnamespace = 'public'::regnamespace
            AND CASE
                WHEN c.relkind = 'S' THEN has_sequence_privilege('cover_fetcher', c.oid, 'USAGE')
                ELSE false
            END
    $$,
    'cover_fetcher has no privilege outside cover_fetch'
);

-- Every function in public, whoever owns it (D4: no function).
SELECT is_empty(
    $$
        SELECT f.oid::regprocedure::text
        FROM pg_proc AS f
        WHERE
            f.pronamespace = 'public'::regnamespace
            AND has_function_privilege('cover_fetcher', f.oid, 'EXECUTE')
    $$,
    'cover_fetcher cannot EXECUTE any function in public'
);
SELECT is(
    ARRAY[
        has_function_privilege('discovery_worker', 'attach_main_cover(integer, text, text)', 'EXECUTE'),
        has_function_privilege('discovery_worker', 'cover_fetch_notify()', 'EXECUTE')
    ],
    ARRAY[false, false],
    'discovery_worker cannot EXECUTE attach_main_cover or cover_fetch_notify'
);

-- insert notifies. pgTAP cannot see NOTIFY delivery inside one transaction;
-- delivery is tested with the fetcher (task 2).
SELECT has_trigger('cover_fetch', 'cover_fetch_notify', 'insert notifies: the trigger exists');
SELECT ok(
    EXISTS (
        SELECT 1
        FROM pg_trigger AS t
        INNER JOIN pg_proc AS f ON t.tgfoid = f.oid
        WHERE
            t.tgrelid = 'cover_fetch'::regclass
            AND t.tgname = 'cover_fetch_notify'
            AND (t.tgtype & 4) = 4 -- INSERT
            AND (t.tgtype & 2) = 0 -- AFTER
            AND f.prosrc LIKE '%pg_notify(''cover_fetch''%'
    ),
    'insert notifies: an AFTER INSERT trigger calls pg_notify(''cover_fetch'', ...)'
);

-- attach_main_cover, as the owner would call it

SELECT is(
    pg_temp.err_state('authenticated', $$ SELECT attach_main_cover(42033, '42033/new.png', 'image/png') $$),
    'ok',
    'attach_main_cover: authenticated may call it'
);
SELECT is(
    (SELECT array_agg(image_path || ':' || is_main::text ORDER BY image_path) FROM 書影 WHERE 体現形_id = 42033),
    ARRAY['42033/new.png:true', '42033/old.jpg:false'],
    'attach_main_cover makes the new row main and the old not'
);
CREATE TEMPORARY TABLE remark_result AS
SELECT
    (SELECT count(*)::integer FROM 書影 WHERE 体現形_id = 42033) AS before_count,
    attach_main_cover(42033, '42033/old.jpg', 'image/jpeg') AS returned;
SELECT is(
    (
        SELECT r.before_count || '|' || (r.returned = o.id)::text || '|'
            || (SELECT count(*) FROM 書影 WHERE 体現形_id = 42033) || '|'
            || (SELECT image_path FROM 書影 WHERE 体現形_id = 42033 AND is_main)
        FROM remark_result AS r, 書影 AS o WHERE o.体現形_id = 42033 AND o.image_path = '42033/old.jpg'
    ),
    '2|true|2|42033/old.jpg',
    'attach_main_cover re-marks an existing path'
);

-- twice: two paths, then exactly one main, the second, and both rows kept
DO $$
BEGIN
    PERFORM attach_main_cover(42032, '42032/a.jpg', 'image/jpeg');
    PERFORM attach_main_cover(42032, '42032/b.webp', 'image/webp');
END;
$$;
SELECT is(
    (SELECT array_agg(image_path || ':' || is_main::text ORDER BY image_path) FROM 書影 WHERE 体現形_id = 42032),
    ARRAY['42032/a.jpg:false', '42032/b.webp:true'],
    'attach_main_cover twice leaves exactly one main, the second, and both rows'
);
SELECT is(
    (SELECT count(*)::integer FROM cover_gaps WHERE 体現形_id = 42032),
    0,
    'cover_gaps: a volume leaves the list once it has a main 書影'
);

SELECT * FROM finish();
ROLLBACK;
