BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap WITH SCHEMA extensions;
SET search_path = public, extensions;
SELECT plan(59);

-- NDL runs, turns and the shared wait (migration 20261216000100; change
-- take-ndl-turns-and-resume-lookups, design D5 and D9; ADR-012 §4 and §6; spec
-- ingestion/discovery, NDL turns are recorded in the database). The five
-- tables, the two views, the grants and the worker's row-level security.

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

-- The same for a statement returning one integer column, as a set.
CREATE FUNCTION pg_temp.as_role_ints(r text, query text)
RETURNS SETOF integer
LANGUAGE plpgsql
AS $$
BEGIN
    EXECUTE format('SET LOCAL ROLE %I', r);
    RETURN QUERY EXECUTE query;
    RESET ROLE;
END;
$$;

--
-- Shape
--

SELECT has_table('ndl_pause', 'ndl_pause exists');
SELECT has_table('ndl_holder', 'ndl_holder exists');
SELECT has_table('ndl_run', 'ndl_run exists');
SELECT has_table('ndl_turn', 'ndl_turn exists');
SELECT has_table('ndl_run_end', 'ndl_run_end exists');
SELECT has_view('ndl_run_status', 'ndl_run_status exists');
SELECT has_view('ndl_lock_queue', 'ndl_lock_queue exists');

SELECT col_is_pk('ndl_pause', 'service', 'ndl_pause is keyed by service');
SELECT col_is_pk('ndl_holder', 'service', 'ndl_holder is keyed by service');
SELECT col_is_pk('ndl_run', 'id', 'ndl_run is keyed by id');
SELECT col_is_unique('ndl_run', ARRAY['client', 'started_at'], 'ndl_run''s natural key is (client, started_at)');
SELECT col_is_pk('ndl_turn', ARRAY['run_id', 'taken_at'], 'ndl_turn is keyed by (run_id, taken_at)');
SELECT col_is_pk('ndl_run_end', 'run_id', 'ndl_run_end is keyed by run_id');
SELECT fk_ok('ndl_turn', 'run_id', 'ndl_run', 'id', 'ndl_turn references ndl_run');
SELECT fk_ok('ndl_run_end', 'run_id', 'ndl_run', 'id', 'ndl_run_end references ndl_run');
SELECT fk_ok('ndl_holder', 'run_id', 'ndl_run', 'id', 'ndl_holder references ndl_run');

-- replies is derived from (requests, ended_by) in ndl_run_status, not stored
-- (BCNF; pre-flight ruling F5).
SELECT hasnt_column('ndl_turn', 'replies', 'ndl_turn stores no replies count');

SELECT has_trigger('ndl_pause', 'set_ndl_pause_modified_at', 'ndl_pause keeps modified_at');
SELECT has_trigger('ndl_holder', 'set_ndl_holder_modified_at', 'ndl_holder keeps modified_at');

--
-- ndl_pause: one row, seeded
--

SELECT results_eq(
    $$SELECT service, not_before, refusals_in_a_row, set_by, reason FROM ndl_pause$$,
    $$VALUES ('ndl', '2000-01-01Z'::timestamptz, 0, 'migration', 'none')$$,
    'The migration seeds the one ndl_pause row'
);

SELECT throws_ok(
    $$INSERT INTO ndl_pause (service, not_before, refusals_in_a_row, set_by, reason)
      VALUES ('cinii', now(), 0, 'migration', 'none')$$,
    '23514',
    NULL,
    'ndl_pause has no row but ndl'
);

SELECT throws_ok(
    $$UPDATE ndl_pause SET refusals_in_a_row = -1$$,
    '23514',
    NULL,
    'refusals_in_a_row is not negative'
);

SELECT throws_ok(
    $$UPDATE ndl_pause SET set_by = 'someone'$$,
    '23514',
    NULL,
    'set_by is a client or the migration'
);

--
-- Vocabularies and row checks
--

SELECT throws_ok(
    $$INSERT INTO ndl_run (client, started_at, options) VALUES ('load:other', now(), '{}')$$,
    '23514',
    NULL,
    'client is one of the NDL clients'
);

SELECT throws_ok(
    $$INSERT INTO ndl_run (client, started_at, options) VALUES ('discover', now(), '[]')$$,
    '23514',
    NULL,
    'options is a JSON object'
);

-- Fixture: one run, written as the loaders write it (postgres).
INSERT INTO ndl_run (id, client, started_at, options) VALUES
(33000, 'load:authority', '2026-12-16 10:00:00Z', '{"limit": 50, "all": false}');

SELECT throws_ok(
    $$INSERT INTO ndl_turn (run_id, wait_began_at, taken_at, released_at, requests, ended_by)
      VALUES (33000, '2026-12-16 09:00:00Z', '2026-12-16 09:00:00Z', '2026-12-16 09:01:00Z', 1, 'tired')$$,
    '23514',
    NULL,
    'ended_by is one of the ways a turn ends'
);

SELECT throws_ok(
    $$INSERT INTO ndl_turn (run_id, wait_began_at, taken_at, released_at, requests, ended_by)
      VALUES (33000, '2026-12-16 09:00:00Z', '2026-12-16 09:00:10Z', '2026-12-16 09:00:05Z', 1, 'done')$$,
    '23514',
    NULL,
    'A turn is not released before it is taken'
);

SELECT throws_ok(
    $$INSERT INTO ndl_turn (run_id, wait_began_at, taken_at, released_at, requests, ended_by)
      VALUES (33000, '2026-12-16 09:00:10Z', '2026-12-16 09:00:00Z', '2026-12-16 09:01:00Z', 1, 'done')$$,
    '23514',
    NULL,
    'A turn is not taken before its wait began'
);

SELECT throws_ok(
    $$INSERT INTO ndl_turn (run_id, wait_began_at, taken_at, released_at, requests, ended_by)
      VALUES (33000, '2026-12-16 09:00:00Z', '2026-12-16 09:00:00Z', '2026-12-16 09:01:00Z', -1, 'done')$$,
    '23514',
    NULL,
    'requests is not negative'
);

SELECT throws_ok(
    $$INSERT INTO ndl_turn (run_id, wait_began_at, taken_at, released_at, requests, ended_by)
      VALUES (33000, '2026-12-16 09:00:00Z', '2026-12-16 09:00:00Z', '2026-12-16 09:01:00Z', 0, '429')$$,
    '23514',
    NULL,
    'A turn ended by a refusal sent the refused request'
);

SELECT throws_ok(
    $$INSERT INTO ndl_run_end (run_id, ended_at, how) VALUES (33000, now(), 'vanished')$$,
    '23514',
    NULL,
    'how is one of the ways a run ends'
);

SELECT throws_ok(
    $$INSERT INTO ndl_holder (service, run_id, wait_began_at, taken_at)
      VALUES ('ndl', 33000, '2026-12-16 09:00:10Z', '2026-12-16 09:00:00Z')$$,
    '23514',
    NULL,
    'The holder did not take the lock before its wait began'
);

--
-- ndl_run_status: a quota turn (3 requests, 3 replies) and a 429 turn (2
-- requests, 1 reply)
--

INSERT INTO ndl_turn (run_id, wait_began_at, taken_at, released_at, requests, ended_by) VALUES
(33000, '2026-12-16 10:00:00Z', '2026-12-16 10:00:10Z', '2026-12-16 10:01:40Z', 3, 'quota'),
(33000, '2026-12-16 10:01:40Z', '2026-12-16 10:02:00Z', '2026-12-16 10:02:40Z', 2, '429');

SELECT results_eq(
    $$SELECT id, client, options, turns, requests, replies, refused_429, refused_status,
             no_reply, unreadable, waited, held
      FROM ndl_run_status WHERE id = 33000$$,
    $$VALUES (33000, 'load:authority', '{"all": false, "limit": 50}'::jsonb, 2::bigint, 5::bigint,
              4::bigint, 1::bigint, 0::bigint, 0::bigint, 0::bigint,
              interval '30 seconds', interval '130 seconds')$$,
    'ndl_run_status sums the run''s turns, deriving replies from what ended each turn'
);

SELECT is(
    (SELECT state FROM ndl_run_status WHERE id = 33000),
    'died',
    'A run with no end whose key nobody holds has died'
);

DO $$ BEGIN PERFORM pg_advisory_lock(hashtextextended('ndl:run:' || 33000, 0)); END $$;

SELECT is(
    (SELECT state FROM ndl_run_status WHERE id = 33000),
    'running',
    'A run whose key a live session holds is running'
);

-- The queue: this session holds ndl as run 33000, which ndl_holder records.
DO $$ BEGIN PERFORM pg_advisory_lock(hashtextextended('ndl', 0)); END $$;
INSERT INTO ndl_holder (service, run_id, wait_began_at, taken_at)
VALUES ('ndl', 33000, '2026-12-16 10:05:00Z', '2026-12-16 10:05:30Z');

SELECT results_eq(
    $$SELECT pid, granted, run_id, client, since FROM ndl_lock_queue$$,
    $$VALUES (pg_backend_pid(), true, 33000, 'load:authority', '2026-12-16 10:05:30Z'::timestamptz)$$,
    'ndl_lock_queue shows the holder''s run since its take'
);

DO $$ BEGIN PERFORM pg_advisory_unlock(hashtextextended('ndl', 0)); END $$;

SELECT is_empty(
    $$SELECT 1 FROM ndl_lock_queue$$,
    'ndl_lock_queue is empty when nobody holds or waits for ndl'
);

INSERT INTO ndl_run_end (run_id, ended_at, how) VALUES (33000, '2026-12-16 10:10:00Z', 'interrupted');

SELECT results_eq(
    $$SELECT ended_at, state FROM ndl_run_status WHERE id = 33000$$,
    $$VALUES ('2026-12-16 10:10:00Z'::timestamptz, 'interrupted')$$,
    'A run with an end row is in the state it recorded'
);

DO $$ BEGIN PERFORM pg_advisory_unlock(hashtextextended('ndl:run:' || 33000, 0)); END $$;

-- Run 33000 is referenced by its turns, its end and ndl_holder, so a DELETE
-- would fail on any one of them: each FK's own action is checked instead.
SELECT results_eq(
    $$SELECT conrelid::regclass::text, confdeltype::text
      FROM pg_constraint
      WHERE contype = 'f' AND confrelid = 'ndl_run'::regclass
        AND conrelid IN ('ndl_turn'::regclass, 'ndl_run_end'::regclass, 'ndl_holder'::regclass)
      ORDER BY 1$$,
    $$VALUES ('ndl_holder', 'r'), ('ndl_run_end', 'r'), ('ndl_turn', 'r')$$,
    'A run''s turns, end and holder row each restrict its deletion (RESTRICT)'
);

--
-- Grants and row-level security
--

SELECT results_eq(
    $$SELECT r.rolname, c.oid::regclass::text, p.priv
      FROM pg_class AS c
      CROSS JOIN (VALUES ('authenticated'), ('discovery_worker')) AS r (rolname)
      CROSS JOIN unnest(ARRAY['SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES', 'TRIGGER'])
          AS p (priv)
      WHERE c.relnamespace = 'public'::regnamespace
        AND c.relname IN ('ndl_pause', 'ndl_holder', 'ndl_run', 'ndl_turn', 'ndl_run_end',
                          'ndl_run_status', 'ndl_lock_queue')
        AND has_table_privilege(r.rolname, c.oid, p.priv)
      ORDER BY 1, 2, 3$$,
    $$VALUES
      ('authenticated', 'ndl_holder', 'SELECT'),
      ('authenticated', 'ndl_lock_queue', 'SELECT'),
      ('authenticated', 'ndl_pause', 'SELECT'),
      ('authenticated', 'ndl_run', 'SELECT'),
      ('authenticated', 'ndl_run_end', 'SELECT'),
      ('authenticated', 'ndl_run_status', 'SELECT'),
      ('authenticated', 'ndl_turn', 'SELECT'),
      ('discovery_worker', 'ndl_holder', 'INSERT'),
      ('discovery_worker', 'ndl_holder', 'SELECT'),
      ('discovery_worker', 'ndl_holder', 'UPDATE'),
      ('discovery_worker', 'ndl_pause', 'SELECT'),
      ('discovery_worker', 'ndl_pause', 'UPDATE'),
      ('discovery_worker', 'ndl_run', 'INSERT'),
      ('discovery_worker', 'ndl_run', 'SELECT'),
      ('discovery_worker', 'ndl_run_end', 'INSERT'),
      ('discovery_worker', 'ndl_turn', 'INSERT')$$,
    'The owner reads everything; the worker writes its records and the shared wait, never DELETE'
);

SELECT ok(
    has_sequence_privilege('discovery_worker', 'ndl_run_id_seq', 'USAGE')
    AND NOT has_sequence_privilege('authenticated', 'ndl_run_id_seq', 'USAGE'),
    'The worker may draw run ids; the owner, who only reads, may not'
);

SELECT ok(
    (SELECT bool_and(relrowsecurity) FROM pg_class
     WHERE oid IN ('ndl_run'::regclass, 'ndl_turn'::regclass, 'ndl_run_end'::regclass)),
    'ndl_run, ndl_turn and ndl_run_end have row-level security enabled'
);

SELECT policies_are('public', 'ndl_run', ARRAY['owner_reads', 'worker_reads_own_runs', 'worker_adds_own_runs'],
    'ndl_run has the owner''s read policy and the worker''s two');
SELECT policies_are('public', 'ndl_turn', ARRAY['owner_reads', 'worker_adds_own_turns'],
    'ndl_turn has the owner''s read policy and the worker''s insert policy');
SELECT policies_are('public', 'ndl_run_end', ARRAY['owner_reads', 'worker_ends_own_runs'],
    'ndl_run_end has the owner''s read policy and the worker''s insert policy');

-- authenticated (the owner) reads and changes nothing.
SELECT is(
    (SELECT count(*)::integer FROM pg_temp.as_role_ints('authenticated', 'SELECT turns::integer FROM ndl_run_status')),
    1,
    'The owner reads ndl_run_status'
);

SELECT is(
    (SELECT count(*)::integer FROM pg_temp.as_role_ints('authenticated', 'SELECT run_id FROM ndl_turn')),
    2,
    'The owner reads every turn'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('authenticated', 'UPDATE ndl_turn SET requests = 0')$$,
    '42501',
    NULL,
    'The owner cannot change a turn'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('authenticated', 'DELETE FROM ndl_run WHERE id = 33000')$$,
    '42501',
    NULL,
    'The owner cannot delete a run'
);

-- discovery_worker adds the records of its own runs.
SELECT results_eq(
    $$SELECT * FROM pg_temp.as_role_ints('discovery_worker', $sql$
        INSERT INTO ndl_run (id, client, started_at, options)
        VALUES (33010, 'discover', '2026-12-16 10:30:00Z', '{"budget": 100}')
        RETURNING id
    $sql$)$$,
    $$VALUES (33010)$$,
    'The worker adds a discover run and reads its id back'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        INSERT INTO ndl_turn (run_id, wait_began_at, taken_at, released_at, requests, ended_by)
        VALUES (33010, '2026-12-16 10:30:00Z', '2026-12-16 10:30:00Z', '2026-12-16 10:31:30Z', 3, 'quota')
    $sql$)$$,
    'The worker adds a turn of its run'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        INSERT INTO ndl_run_end (run_id, ended_at, how) VALUES (33010, '2026-12-16 10:35:00Z', 'finished')
    $sql$)$$,
    'The worker ends its run'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        UPDATE ndl_pause
        SET not_before = greatest(not_before, clock_timestamp() + interval '120 seconds'),
            refusals_in_a_row = refusals_in_a_row + 1,
            set_by = 'discover',
            reason = '429, Retry-After 120'
        WHERE service = 'ndl'
        RETURNING not_before
    $sql$)$$,
    'The worker updates the shared wait'
);

SELECT lives_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        INSERT INTO ndl_holder (service, run_id, wait_began_at, taken_at)
        VALUES ('ndl', 33010, '2026-12-16 10:31:30Z', '2026-12-16 10:32:00Z')
        ON CONFLICT (service) DO UPDATE
        SET run_id = excluded.run_id, wait_began_at = excluded.wait_began_at, taken_at = excluded.taken_at
    $sql$)$$,
    'The worker records itself as the holder'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        INSERT INTO ndl_pause (service, not_before, refusals_in_a_row, set_by, reason)
        VALUES ('ndl', now(), 0, 'discover', 'none')
    $sql$)$$,
    '42501',
    NULL,
    'The worker cannot add a pause row'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        INSERT INTO ndl_run (client, started_at, options) VALUES ('load:authority', now(), '{}')
    $sql$)$$,
    '42501',
    NULL,
    'The worker cannot add a loader''s run (row-level security)'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', $sql$
        INSERT INTO ndl_turn (run_id, wait_began_at, taken_at, released_at, requests, ended_by)
        VALUES (33000, '2026-12-16 11:00:00Z', '2026-12-16 11:00:00Z', '2026-12-16 11:01:00Z', 1, 'done')
    $sql$)$$,
    '42501',
    NULL,
    'The worker cannot add a turn to a loader''s run (row-level security)'
);

SELECT throws_ok(
    $$SELECT pg_temp.as_role('discovery_worker', 'DELETE FROM ndl_turn WHERE run_id = 33010')$$,
    '42501',
    NULL,
    'The worker cannot delete a turn'
);

-- anon: nothing (the harness checks the grants themselves).
SELECT throws_ok(
    $$SELECT pg_temp.as_role('anon', 'SELECT 1 FROM ndl_run')$$,
    '42501',
    NULL,
    'anon cannot read ndl_run'
);

SELECT * FROM finish(true);
ROLLBACK;
