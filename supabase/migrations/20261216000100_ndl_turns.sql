-- take-ndl-turns-and-resume-lookups: every NDL client takes short turns at the
-- NDL lock and records its runs and turns here; a refusal sets one wait that
-- every client honours (ADR-012 §4, §6; design D5, D9; spec
-- ingestion/discovery, NDL turns are recorded in the database).

--
-- The shared wait after a refusal
--

CREATE TABLE ndl_pause (
    service text PRIMARY KEY,
    not_before timestamptz NOT NULL,
    refusals_in_a_row integer NOT NULL,
    set_by text NOT NULL,
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ndl_pause_service_check CHECK (service = 'ndl'),
    CONSTRAINT ndl_pause_refusals_in_a_row_check CHECK (refusals_in_a_row >= 0),
    CONSTRAINT ndl_pause_set_by_check
    CHECK (set_by IN ('discover', 'adds', 'load:isbn', 'load:authority', 'migration'))
);

COMMENT ON TABLE ndl_pause IS
'One row: no NDL request before not_before, whoever sends it. A refusal (429,
another status, no reply) moves it to the later of itself and now plus the
longer of the back-off step (60, 120, 240 s by refusals_in_a_row) and
Retry-After; any successful reply resets refusals_in_a_row. Written only by
the lock holder (ADR-012 §4; design D5)
FD: service -> not_before, refusals_in_a_row, set_by, reason';
COMMENT ON COLUMN ndl_pause.not_before IS
'No request to NDL before this time, read against the database clock (ADR-012
§4; design D5)';
COMMENT ON COLUMN ndl_pause.refusals_in_a_row IS
'Refusals since the last successful reply, counted across clients; picks the
back-off step (ADR-012 §4; design D5)';
COMMENT ON COLUMN ndl_pause.set_by IS
'The client whose refusal set the wait, or migration for the seed (design D5)';
COMMENT ON COLUMN ndl_pause.reason IS
'What set the wait, such as 429, Retry-After 120 (design D5)';

INSERT INTO ndl_pause (service, not_before, refusals_in_a_row, set_by, reason)
VALUES ('ndl', '2000-01-01Z', 0, 'migration', 'none');

CREATE TRIGGER set_ndl_pause_modified_at BEFORE UPDATE ON ndl_pause
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- Runs, turns and run ends: each row is written once and never updated, but
-- carries the audit columns and trigger that every table has (checked in 010).
--

CREATE TABLE ndl_run (
    id serial PRIMARY KEY,
    client text NOT NULL,
    started_at timestamptz NOT NULL,
    options jsonb NOT NULL,  -- noqa: RF04
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ndl_run_client_started_at_key UNIQUE (client, started_at),
    CONSTRAINT ndl_run_client_check
    CHECK (client IN ('discover', 'adds', 'load:isbn', 'load:authority')),
    CONSTRAINT ndl_run_options_check CHECK (jsonb_typeof(options) = 'object')
);

COMMENT ON TABLE ndl_run IS
'One run of an NDL client, written no later than its first take of the NDL
lock. While it runs, its lock connection holds the advisory key
hashtextextended(''ndl:run:'' || id, 0), which ndl_run_status reads (ADR-012
§6; design D9)
FD: id -> client, started_at, options';
COMMENT ON COLUMN ndl_run.client IS
'discover: the worker''s daily run; adds: its add tick; load:isbn and
load:authority: the loaders (design D9)';
COMMENT ON COLUMN ndl_run.options IS
'What the run was asked to do, as the client names its options, such as
{"limit": 50, "all": false}: a record, not joined on (design D9)';

CREATE TABLE ndl_turn (
    run_id integer NOT NULL REFERENCES ndl_run (id) ON DELETE RESTRICT,
    wait_began_at timestamptz NOT NULL,
    taken_at timestamptz NOT NULL,
    released_at timestamptz NOT NULL,
    requests integer NOT NULL,
    ended_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, taken_at),
    CONSTRAINT ndl_turn_times_check
    CHECK (wait_began_at <= taken_at AND taken_at <= released_at),
    CONSTRAINT ndl_turn_ended_by_check
    CHECK (
        ended_by IN (
            'quota', '429', 'status', 'no-reply', 'unreadable', 'done', 'interrupted', 'error'
        )
    ),
    -- A refusal ends the turn at the refused request, so such a turn sent at
    -- least one; ndl_run_status counts it as requests - 1 replies.
    CONSTRAINT ndl_turn_requests_check
    CHECK (
        requests >= CASE WHEN ended_by IN ('429', 'status', 'no-reply', 'unreadable') THEN 1 ELSE 0 END
    )
);

COMMENT ON TABLE ndl_turn IS
'One turn at the NDL lock, written when it ends: the wait, the take, the
release, the requests sent and what ended it. Replies read are not stored:
every request was read except the last of a turn ended by a refusal (429,
status, no-reply, unreadable), so ndl_run_status derives them. RESTRICT:
delete the turns before their run (ADR-012 §2, §6; design D9)
FD: run_id, taken_at -> wait_began_at, released_at, requests, ended_by';
COMMENT ON COLUMN ndl_turn.ended_by IS
'quota: its third successful request; 429, status (another non-200), no-reply,
unreadable (a 200 it could not read): a refusal or failure; done: nothing left
to send; interrupted; error (ADR-012 §2; design D9)';

CREATE TABLE ndl_run_end (
    run_id integer PRIMARY KEY REFERENCES ndl_run (id) ON DELETE RESTRICT,
    ended_at timestamptz NOT NULL,
    how text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ndl_run_end_how_check
    CHECK (
        how IN (
            'finished', 'interrupted', 'gave-up', 'lock-wait-expired', 'ndl-wait-too-long', 'failed'
        )
    )
);

COMMENT ON TABLE ndl_run_end IS
'How and when a run ended. A run with no row here either still runs or died
without saying so; ndl_run_status tells which (ADR-012 §6; design D9)
FD: run_id -> ended_at, how';
COMMENT ON COLUMN ndl_run_end.how IS
'finished; interrupted; gave-up: NDL was not answering; lock-wait-expired: it
waited too long for the lock; ndl-wait-too-long: NDL''s named wait was past its
bound; failed: a database error (design D9)';

CREATE TRIGGER set_ndl_run_modified_at BEFORE UPDATE ON ndl_run
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_ndl_turn_modified_at BEFORE UPDATE ON ndl_turn
FOR EACH ROW EXECUTE FUNCTION update_modified_at();
CREATE TRIGGER set_ndl_run_end_modified_at BEFORE UPDATE ON ndl_run_end
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- The holder
--

CREATE TABLE ndl_holder (
    service text PRIMARY KEY,
    run_id integer NOT NULL REFERENCES ndl_run (id) ON DELETE RESTRICT,
    wait_began_at timestamptz NOT NULL,
    taken_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ndl_holder_service_check CHECK (service = 'ndl'),
    CONSTRAINT ndl_holder_times_check CHECK (wait_began_at <= taken_at)
);

COMMENT ON TABLE ndl_holder IS
'The last take of the NDL lock, upserted by the taker: pg_locks shows who holds
it but not since when. Current only while the same run still holds ndl, which
ndl_lock_queue checks (ADR-012 §6; plan.md, Adjustments to the design; spec
ingestion/discovery, The holder and the waiters can be read)
FD: service -> run_id, wait_began_at, taken_at';

CREATE INDEX ndl_holder_run_id_idx ON ndl_holder (run_id);

CREATE TRIGGER set_ndl_holder_modified_at BEFORE UPDATE ON ndl_holder
FOR EACH ROW EXECUTE FUNCTION update_modified_at();

--
-- Views. Both read advisory locks the way scripts/load/locks.py takes them
-- (a bigint key, so objsubid = 1, split into classid and objid) in this
-- database only: every test database on a cluster holds the same keys.
--

CREATE VIEW ndl_run_status WITH (security_invoker = true) AS
WITH here AS (
    SELECT d.oid AS db
    FROM pg_database AS d
    WHERE d.datname = current_database()
),

run_key AS (
    SELECT
        r.id,
        hashtextextended('ndl:run:' || r.id, 0) AS h
    FROM ndl_run AS r
),

live_run AS (
    SELECT DISTINCT k.id
    FROM run_key AS k
    INNER JOIN pg_locks AS l
        ON
            l.classid::bigint = (k.h >> 32) & 4294967295
            AND l.objid::bigint = k.h & 4294967295
    CROSS JOIN here
    WHERE
        l.locktype = 'advisory'
        AND l.objsubid = 1
        AND l.granted
        AND l.database = here.db
)

SELECT
    r.id,
    r.client,
    r.started_at,
    r.options,
    count(t.run_id) AS turns,
    coalesce(sum(t.requests), 0) AS requests,
    coalesce(
        sum(t.requests - (t.ended_by IN ('429', 'status', 'no-reply', 'unreadable'))::integer), 0
    ) AS replies,
    count(*) FILTER (WHERE t.ended_by = '429') AS refused_429,
    count(*) FILTER (WHERE t.ended_by = 'status') AS refused_status,
    count(*) FILTER (WHERE t.ended_by = 'no-reply') AS no_reply,
    count(*) FILTER (WHERE t.ended_by = 'unreadable') AS unreadable,
    coalesce(sum(t.taken_at - t.wait_began_at), interval '0') AS waited,
    coalesce(sum(t.released_at - t.taken_at), interval '0') AS held,
    e.ended_at,
    coalesce(e.how, CASE WHEN lr.id IS NULL THEN 'died' ELSE 'running' END) AS state
FROM ndl_run AS r
LEFT JOIN ndl_turn AS t ON r.id = t.run_id
LEFT JOIN ndl_run_end AS e ON r.id = e.run_id
LEFT JOIN live_run AS lr ON r.id = lr.id
GROUP BY r.id, e.run_id, lr.id;

COMMENT ON VIEW ndl_run_status IS
'Each NDL run with its turns summed: requests, replies read (requests less one
for each turn a refusal ended), refusals by kind, time waited for and holding
the lock. state is how it ended; else running while a live session holds the
run''s key, else died (ADR-012 §6; design D9)';

CREATE VIEW ndl_lock_queue WITH (security_invoker = true) AS
WITH here AS (
    SELECT d.oid AS db
    FROM pg_database AS d
    WHERE d.datname = current_database()
),

ndl_key AS (
    SELECT hashtextextended('ndl', 0) AS h
),

run_key AS (
    SELECT
        r.id,
        r.client,
        hashtextextended('ndl:run:' || r.id, 0) AS h
    FROM ndl_run AS r
),

ndl AS (
    SELECT
        l.pid,
        l.granted,
        l.waitstart
    FROM pg_locks AS l
    CROSS JOIN here
    CROSS JOIN ndl_key AS k
    WHERE
        l.locktype = 'advisory'
        AND l.objsubid = 1
        AND l.database = here.db
        AND l.classid::bigint = (k.h >> 32) & 4294967295
        AND l.objid::bigint = k.h & 4294967295
),

run_holder AS (
    SELECT
        l.pid,
        k.id AS run_id,
        k.client
    FROM run_key AS k
    INNER JOIN pg_locks AS l
        ON
            l.classid::bigint = (k.h >> 32) & 4294967295
            AND l.objid::bigint = k.h & 4294967295
    CROSS JOIN here
    WHERE
        l.locktype = 'advisory'
        AND l.objsubid = 1
        AND l.granted
        AND l.database = here.db
)

SELECT
    n.pid,
    n.granted,
    rh.run_id,
    rh.client,
    CASE
        WHEN n.granted AND h.run_id = rh.run_id THEN h.taken_at
        ELSE n.waitstart
    END AS since
FROM ndl AS n
LEFT JOIN run_holder AS rh ON n.pid = rh.pid
LEFT JOIN ndl_holder AS h ON h.service = 'ndl';

COMMENT ON VIEW ndl_lock_queue IS
'Who holds the NDL lock and who waits: one row per session on ndl, with the run
whose key the same session holds (a client''s run key and its takes share the
lock connection). since is the holder''s take, from ndl_holder, or when a waiter
began to wait. It is NULL for a holder with no matching ndl_holder row: a
session holding ndl without a run key (such as discover capture-isbn), or a
take not yet recorded (ADR-012 §3, §6; design D9)';

--
-- Grants. Default privileges gave authenticated SELECT, INSERT, UPDATE and
-- DELETE, and USAGE on the sequence (service_role everything; anon and
-- discovery_worker nothing). The owner reads; the loaders write as postgres;
-- the worker writes its own records and the shared wait, never DELETE (design
-- D9).
--

REVOKE ALL ON ndl_pause, ndl_holder, ndl_run, ndl_turn, ndl_run_end, ndl_run_status, ndl_lock_queue
FROM anon, authenticated;
REVOKE ALL ON SEQUENCE ndl_run_id_seq FROM anon, authenticated;
GRANT SELECT ON ndl_pause, ndl_holder, ndl_run, ndl_turn, ndl_run_end, ndl_run_status, ndl_lock_queue
TO authenticated;

GRANT SELECT, UPDATE ON ndl_pause TO discovery_worker;
GRANT SELECT, INSERT, UPDATE ON ndl_holder TO discovery_worker;
GRANT SELECT, INSERT ON ndl_run TO discovery_worker;
GRANT USAGE ON SEQUENCE ndl_run_id_seq TO discovery_worker;
GRANT INSERT ON ndl_turn, ndl_run_end TO discovery_worker;

--
-- Row-level security: the worker adds the records of its own runs (discover,
-- adds) only. postgres owns the tables and is not subject to it.
--

ALTER TABLE ndl_run ENABLE ROW LEVEL SECURITY;
ALTER TABLE ndl_turn ENABLE ROW LEVEL SECURITY;
ALTER TABLE ndl_run_end ENABLE ROW LEVEL SECURITY;

CREATE POLICY owner_reads ON ndl_run
FOR SELECT TO authenticated
USING (true);

CREATE POLICY worker_reads_own_runs ON ndl_run
FOR SELECT TO discovery_worker
USING (client IN ('discover', 'adds'));

CREATE POLICY worker_adds_own_runs ON ndl_run
FOR INSERT TO discovery_worker
WITH CHECK (client IN ('discover', 'adds'));

CREATE POLICY owner_reads ON ndl_turn
FOR SELECT TO authenticated
USING (true);

CREATE POLICY worker_adds_own_turns ON ndl_turn
FOR INSERT TO discovery_worker
WITH CHECK (
    EXISTS (
        SELECT 1 FROM ndl_run AS r
        WHERE r.id = ndl_turn.run_id AND r.client IN ('discover', 'adds')
    )
);

CREATE POLICY owner_reads ON ndl_run_end
FOR SELECT TO authenticated
USING (true);

CREATE POLICY worker_ends_own_runs ON ndl_run_end
FOR INSERT TO discovery_worker
WITH CHECK (
    EXISTS (
        SELECT 1 FROM ndl_run AS r
        WHERE r.id = ndl_run_end.run_id AND r.client IN ('discover', 'adds')
    )
);

COMMENT ON POLICY owner_reads ON ndl_run IS
'The owner reads every run (spec ingestion/discovery; design D9)';
COMMENT ON POLICY worker_reads_own_runs ON ndl_run IS
'The worker sees its own runs, so INSERT … RETURNING id works (design D9)';
COMMENT ON POLICY worker_adds_own_runs ON ndl_run IS
'The worker adds discover and adds runs only, never a loader''s (spec
ingestion/discovery; design D9)';
COMMENT ON POLICY owner_reads ON ndl_turn IS
'The owner reads every turn (spec ingestion/discovery; design D9)';
COMMENT ON POLICY worker_adds_own_turns ON ndl_turn IS
'The worker adds turns to its own runs only (spec ingestion/discovery; design
D9)';
COMMENT ON POLICY owner_reads ON ndl_run_end IS
'The owner reads every run end (spec ingestion/discovery; design D9)';
COMMENT ON POLICY worker_ends_own_runs ON ndl_run_end IS
'The worker ends its own runs only (spec ingestion/discovery; design D9)';
