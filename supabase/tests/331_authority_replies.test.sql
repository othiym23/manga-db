BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(36);

-- Kept NDL authority replies, the authority run and the progress view
-- (migration 20261216000200; change take-ndl-turns-and-resume-lookups, design
-- D9; spec ingestion/airtable-loaders, An authority lookup resumes from the
-- replies already received, and An authority run is recorded in the database).

-- postgres holds ADMIN on discovery_worker but not SET (see 060); granted
-- here, rolled back with the file.
GRANT discovery_worker TO postgres WITH INHERIT FALSE, SET TRUE;

-- Runs one statement as role r. pgTAP keeps its state in temporary tables
-- owned by postgres, so the role is switched only around the statement under
-- test; on error the enclosing subtransaction undoes the SET LOCAL.
CREATE FUNCTION pg_temp.as_role(r text, statement text)
RETURNS void
LANGUAGE plpgsql
AS $$
BEGIN
    EXECUTE format('SET LOCAL ROLE %I', r);
    EXECUTE statement;
    RESET ROLE;
END;
$$;

-- Fixtures: a load:authority run; a 著作 with five 巻, each with one 体現形
-- and an ISBN; two 個人 credited on it, one with a 典拠ID, and the other also
-- credited on one 体現形.
INSERT INTO ndl_run (id, client, started_at, options)
VALUES (33100, 'load:authority', '2026-12-16 09:00:00Z', '{"limit": null, "all": false}');

INSERT INTO 出版社 (id, native_name, english_name) VALUES (33100, '試験出版', 'Shiken Shuppan');
INSERT INTO 著作 (id, title, 典拠形アクセス・ポイント, アンソロジー)
VALUES (33100, '試験の作品', '試験の作品', false);
INSERT INTO 表現形 (id, 著作_id, language, is_original, 典拠形アクセス・ポイント)
VALUES (33100, 33100, 'ja', true, '試験の作品. ja');
INSERT INTO edition_run (表現形_id, edition_type) VALUES (33100, '単行本');
INSERT INTO 巻 (id, 表現形_id, edition_type, 巻次)
SELECT 33100 + n, 33100, '単行本', n::text FROM generate_series(1, 5) AS g (n);
INSERT INTO 体現形 (巻_id, キャリア種別, 出版社_id, 版表示, isbn) VALUES
(33101, '冊子', 33100, '通常版', '9784253021012'),
(33102, '冊子', 33100, '通常版', '9784253021029'),
(33103, '冊子', 33100, '通常版', '9784253021036'),
(33104, '冊子', 33100, '通常版', '9784253021043'),
(33105, '冊子', 33100, '通常版', '9784253021050');

INSERT INTO 個人 (id, 優先名称, 優先名称の読み, 優先名称_ローマ字読み形, 典拠形アクセス・ポイント, "典拠ID") VALUES
(33101, '試験一郎', 'シケンイチロウ', 'Shiken Ichiro', '試験一郎', NULL),
(33102, '試験二郎', 'シケンジロウ', 'Shiken Jiro', '試験二郎', '00123456');
INSERT INTO 関連 (個人_id, 関連指示子, 著作_id) VALUES
(33101, '著者', 33100),
(33102, '著者', 33100);
-- A second credit for 33101, on one 体現形: its ISBN reaches the person twice,
-- and counts once.
INSERT INTO 関連 (個人_id, 関連指示子, 体現形_id)
SELECT 33101, '装丁者', id FROM 体現形 WHERE isbn = '9784253021012';

--
-- Shape
--

SELECT has_table('authority_reply', 'authority_reply exists');
SELECT has_table('authority_reply_creator', 'authority_reply_creator exists');
SELECT has_table('authority_run', 'authority_run exists');
SELECT has_view('authority_person_progress', 'authority_person_progress exists');

SELECT col_is_pk('authority_reply', 'isbn', 'authority_reply is keyed by isbn');
SELECT col_is_pk(
    'authority_reply_creator', ARRAY['isbn', 'record_no', 'position'],
    'authority_reply_creator is keyed by (isbn, record_no, position)'
);
SELECT col_is_pk('authority_run', 'run_id', 'authority_run is keyed by run_id');
SELECT fk_ok('authority_reply_creator', 'isbn', 'authority_reply', 'isbn', 'A creator references its reply');
SELECT fk_ok('authority_run', 'run_id', 'ndl_run', 'id', 'authority_run references ndl_run');
SELECT col_is_null('authority_reply_creator', 'reading', 'A creator''s reading may be absent');

--
-- Kept replies
--

SELECT throws_ok(
    $$INSERT INTO authority_reply (isbn, fetched_at, record_count) VALUES ('9784253021013', now(), 1)$$,
    '23514',
    NULL,
    'A reply''s ISBN has a valid check digit'
);

SELECT throws_ok(
    $$INSERT INTO authority_reply (isbn, fetched_at, record_count) VALUES ('9771234567003', now(), 1)$$,
    '23514',
    NULL,
    'A reply''s ISBN starts 978 or 979'
);

SELECT throws_ok(
    $$INSERT INTO authority_reply (isbn, fetched_at, record_count) VALUES ('9784253021012', now(), -1)$$,
    '23514',
    NULL,
    'A reply''s record_count is not negative'
);

-- Replies for the five ISBNs: two fetched yesterday, one 31 days ago, two
-- never (the progress fixture below).
INSERT INTO authority_reply (isbn, fetched_at, record_count) VALUES
('9784253021012', now() - interval '1 day', 1),
('9784253021029', now() - interval '1 day', 0),
('9784253021036', now() - interval '31 days', 2);

SELECT lives_ok(
    $$INSERT INTO authority_reply_creator (isbn, record_no, position, authority_id, name, reading)
      VALUES ('9784253021012', 0, 0, '00123456', '試験二郎', NULL),
             ('9784253021012', 0, 1, '00123457', '試験三郎', 'シケンサブロウ')$$,
    'A creator with or without a reading is kept'
);

SELECT throws_ok(
    $$INSERT INTO authority_reply_creator (isbn, record_no, position, authority_id, name)
      VALUES ('9784253021012', 0, 2, '0012345X', '試験四郎')$$,
    '23514',
    NULL,
    'A creator''s authority_id is digits'
);

SELECT throws_ok(
    $$INSERT INTO authority_reply_creator (isbn, record_no, position, authority_id, name)
      VALUES ('9784253021012', 0, 2, '00123458', '')$$,
    '23514',
    NULL,
    'A creator''s name is not empty'
);

SELECT throws_ok(
    $$INSERT INTO authority_reply_creator (isbn, record_no, position, authority_id, name, reading)
      VALUES ('9784253021012', 0, 2, '00123458', '試験四郎', '')$$,
    '23514',
    NULL,
    'An absent reading is NULL, never empty'
);

SELECT throws_ok(
    $$INSERT INTO authority_reply_creator (isbn, record_no, position, authority_id, name)
      VALUES ('9784253021012', -1, 2, '00123458', '試験四郎')$$,
    '23514',
    NULL,
    'A creator''s record_no is not negative'
);

SELECT throws_ok(
    $$INSERT INTO authority_reply_creator (isbn, record_no, position, authority_id, name)
      VALUES ('9784253021012', 0, -1, '00123458', '試験四郎')$$,
    '23514',
    NULL,
    'A creator''s position is not negative'
);

SELECT throws_ok(
    $$INSERT INTO authority_reply_creator (isbn, record_no, position, authority_id, name)
      VALUES ('9784253021050', 0, 0, '00123458', '試験四郎')$$,
    '23503',
    NULL,
    'A creator belongs to a kept reply'
);

SELECT throws_ok(
    $$DELETE FROM authority_reply WHERE isbn = '9784253021012'$$,
    '23503',
    NULL,
    'A reply with creators cannot be deleted (RESTRICT)'
);

--
-- The authority run
--

INSERT INTO authority_run (run_id) VALUES (33100);

SELECT results_eq(
    $$SELECT people_found, people_skipped, people_looked_up, people_set, people_set_with_differences,
             people_review, people_no_isbn, people_failed, review_lines
      FROM authority_run WHERE run_id = 33100$$,
    $$VALUES (0, 0, 0, 0, 0, 0, 0, 0, 0)$$,
    'A new authority run''s counts start at 0'
);

SELECT throws_ok(
    $$UPDATE authority_run SET people_failed = -1 WHERE run_id = 33100$$,
    '23514',
    NULL,
    'A count is not negative'
);

SELECT throws_ok(
    $$UPDATE authority_run SET people_set = 1, people_set_with_differences = 2 WHERE run_id = 33100$$,
    '23514',
    NULL,
    'No more people set with differences than people set'
);

SELECT lives_ok(
    $$UPDATE authority_run SET people_set = 2, people_set_with_differences = 2 WHERE run_id = 33100$$,
    'Every person set may have had differences'
);

-- The run has only its authority_run row, so the RESTRICT is that FK's.
SELECT throws_ok(
    $$DELETE FROM ndl_run WHERE id = 33100$$,
    '23503',
    NULL,
    'A run with an authority_run row cannot be deleted (RESTRICT)'
);

--
-- Progress
--

SELECT results_eq(
    $$SELECT isbns, answered FROM authority_person_progress WHERE 個人_id = 33101$$,
    $$VALUES (5::bigint, 2::bigint)$$,
    'Five distinct ISBNs (one credited twice), two with a reply under 30 days old: the one 31 days old does not count'
);

SELECT is_empty(
    $$SELECT 1 FROM authority_person_progress WHERE 個人_id = 33102$$,
    'A 個人 with a 典拠ID has no progress row'
);

--
-- Grants
--

SELECT results_eq(
    $$SELECT r.rolname, c.oid::regclass::text, p.priv
      FROM pg_class AS c
      CROSS JOIN (VALUES ('anon'), ('authenticated'), ('discovery_worker')) AS r (rolname)
      CROSS JOIN unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER'])
          AS p (priv)
      WHERE c.relnamespace = 'public'::regnamespace
        AND c.relname IN ('authority_reply', 'authority_reply_creator', 'authority_run',
                          'authority_person_progress')
        AND has_table_privilege(r.rolname, c.oid, p.priv)
      ORDER BY 1, 2, 3$$,
    $$VALUES
      ('authenticated', 'authority_person_progress', 'SELECT'),
      ('authenticated', 'authority_reply', 'SELECT'),
      ('authenticated', 'authority_reply_creator', 'SELECT'),
      ('authenticated', 'authority_run', 'SELECT')$$,
    'The owner reads all four; anon and the worker have nothing'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', 'SELECT * FROM authority_run')$$,
    'The owner reads authority_run'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', 'SELECT * FROM authority_reply_creator')$$,
    'The owner reads authority_reply_creator'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('authenticated', 'SELECT * FROM authority_person_progress')$$,
    'The owner reads authority_person_progress'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('authenticated', 'UPDATE authority_run SET people_found = 1')$$,
    '42501',
    NULL,
    'The owner cannot change an authority run'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('authenticated', 'DELETE FROM authority_reply_creator')$$,
    '42501',
    NULL,
    'The owner cannot delete a kept creator'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', 'SELECT * FROM authority_run')$$,
    '42501',
    NULL,
    'The worker cannot read authority_run'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', 'SELECT * FROM authority_reply')$$,
    '42501',
    NULL,
    'The worker cannot read authority_reply'
);

SELECT * FROM finish(true);
ROLLBACK;
