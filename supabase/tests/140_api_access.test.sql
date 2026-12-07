BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(16);

-- API access (migration 20261206001400; spec platform/api-access). anon gets
-- nothing; the owner works as authenticated, and only with a second factor
-- (aal2), which PostgREST checks by calling require_second_factor() before
-- every request.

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

-- The same, returning the query's first column of its first row as text.
CREATE FUNCTION pg_temp.as_role_value(r text, claims text, query text)
RETURNS text
LANGUAGE plpgsql
AS $$
DECLARE
    v text;
BEGIN
    PERFORM set_config('request.jwt.claims', claims, true);
    EXECUTE format('SET LOCAL ROLE %I', r);
    EXECUTE query INTO v;
    RESET ROLE;
    RETURN v;
END;
$$;

-- Fixtures: one owned 体現形 with a wanted copy and a pending one.
INSERT INTO 出版社 (id, native_name, english_name) VALUES (14000, '一迅社', 'Ichijinsha');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント) VALUES (14010, 'API試験', 'API試験');
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (14020, 14010, 'ja', true, 'API試験. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (14020, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次) VALUES
(14030, 14020, '単行本', '1'),
(14031, 14020, '単行本', '2');
INSERT INTO 体現形 (id, 巻_id, キャリア種別, isbn, 出版社_id, 版表示) VALUES
(14040, 14030, '冊子', '9784088820798', 14000, '通常版');
INSERT INTO 個別資料 (id, 体現形_id, status) VALUES
(14050, 14040, 'want'),
(14051, 14040, 'pending');

-- anon: refused everywhere (the harness checks the grants themselves).
SELECT throws_ok(
    $$SELECT pg_temp.as_role_value('anon', '{"role":"anon"}', 'SELECT count(*) FROM 体現形')$$,
    '42501',
    NULL,
    'anon cannot read 体現形'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role_value('anon', '{"role":"anon"}',
        'SELECT count(*) FROM isbn_lookup(''9784088820798'')')$$,
    '42501',
    NULL,
    'anon cannot run isbn_lookup'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('anon', '{"role":"anon"}', 'SELECT public.require_second_factor()')$$,
    '42501',
    NULL,
    'anon cannot run require_second_factor: its requests stop at the pre-request'
);

-- authenticated at aal2: works with the collection.
SELECT is(
    pg_temp.as_role_value('authenticated', '{"role":"authenticated","aal":"aal2"}',
        'SELECT count(*) FROM purchase_list WHERE 個別資料_id = 14050'),
    '1',
    'A signed-in owner (aal2) sees a wanted copy in purchase_list'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
        'UPDATE 個別資料 SET status = ''want'' WHERE id = 14051')$$,
    'A signed-in owner (aal2) triages a pending copy to want'
);

SELECT is(
    (SELECT status::text FROM 個別資料 WHERE id = 14051),
    'want',
    'The triage reached the row'
);

SELECT is(
    pg_temp.as_role_value('authenticated', '{"role":"authenticated","aal":"aal2"}',
        'SELECT 個別資料_id::text FROM isbn_lookup(''9784088820798'')'),
    '{14050,14051}',
    'isbn_lookup shows a signed-in owner the copies of an owned 体現形'
);

-- CHECK and trigger functions run with the caller's EXECUTE privilege, and
-- the id comes from a sequence: an insert exercises both.
SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
        'INSERT INTO 体現形 (巻_id, キャリア種別, isbn, 出版社_id, 版表示) VALUES (14031, ''冊子'', ''978-4-08-882072-9'', 14000, ''通常版'')')$$,
    'A signed-in owner inserts a 体現形 with a hyphenated ISBN (CHECK functions and sequences usable)'
);

SELECT ok(
    NOT has_table_privilege('authenticated', '体現形', 'TRUNCATE'),
    'authenticated cannot TRUNCATE'
);

-- The second factor.
SELECT throws_ok(
    $$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal1"}',
        'SELECT public.require_second_factor()')$$,
    '42501',
    'second factor required',
    'A password-only (aal1) session is refused'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', '{"role":"authenticated","aal":"aal2"}',
        'SELECT public.require_second_factor()')$$,
    'An aal2 session passes the check'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('authenticated', '', 'SELECT public.require_second_factor()')$$,
    '42501',
    'second factor required',
    'An authenticated session with no claims is refused, not a JSON error'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('service_role', '', 'SELECT public.require_second_factor()')$$,
    'service_role with no claims passes'
);

-- Isolation and the worker.
SELECT is(
    pg_temp.as_role_value('authenticated', '{"role":"authenticated","aal":"aal2"}',
        'SELECT public.transaction_isolation()'),
    'serializable',
    'transaction_isolation() reports the request''s isolation'
);

SELECT ok(
    (SELECT rolcanlogin FROM pg_roles WHERE rolname = 'discovery_worker'),
    'discovery_worker can log in'
);

SELECT ok(
    EXISTS (
        SELECT FROM pg_db_role_setting AS s
        WHERE
            s.setrole = 'discovery_worker'::regrole
            AND 'default_transaction_isolation=serializable' = ANY(s.setconfig)
    ),
    'discovery_worker sessions default to serializable'
);

SELECT * FROM finish(true);
ROLLBACK;
