# Design: ndl-lock

**Gate 1 approved 2026-12-13** by the owner (proposal commit e88c28af), with all
three recommendations: the lock is `ndl`, separate from #193's run lock; the
loaders yield at a unit boundary and the worker queues with a blocking take; no
maximum wait for loaders, one hour for the worker, then a report line and
exit 0. Out of scope: #181, #179, #183 (see Non-goals).

This is the Gate 2 design (D1–D9). It changes the spec deltas in two places,
marked **Spec change** in D1 and D5.

## Context

- **Clients.** The discovery worker (`scripts/discover`, run daily by `schedule`
  inside the `worker` container, in-process, never exiting), `load:isbn`
  (`scripts/load/__main__.py` `run_isbn`, then `ndl.run`) and `load:authority`
  (`run_authority`, then `authority.run`). All three send NDL requests through
  one `ndl.Client` each. The client spaces requests 30 s apart within itself
  only (`Client.get`, `_last`).
- **Shared code.** The worker runs `ndl.run` (the ISBN lookup) as its last phase
  (`scripts/discover/runner.py`), the same function `load:isbn` runs.
- **How the worker gets loader code.** `scripts/discover/__main__.py` puts
  `scripts/load/` on `sys.path` and imports `db`, `ndl` and `report` from it.
  The image's build context is `deploy/worker/app/`, which
  `mise run deploy:worker-context` fills with the whole of `scripts/load/` and
  `scripts/discover/` (rsync, `deploy:sync` runs it first). The Dockerfile
  copies both folders. So any new module in `scripts/load/` reaches the worker
  with no change to the Dockerfile, compose or mise tasks.
- **The run lock.** `scripts/load/locks.py` has `try_lock(conn, name)` and
  `AUTHORITY = "load:authority"` (#193), taken on `run_authority`'s data
  connection.
- **Progress.** `scripts/load/progress.py` prints a line on stderr every five
  minutes from a timer thread, with "people" hard-coded. Only `load:authority`
  uses it.
- **#215** (PR #217, branch `fix-215`, open): `run_authority` catches
  `KeyboardInterrupt` (and SIGTERM, turned into `KeyboardInterrupt`), rolls back
  the data connection, writes the report and exits 130.
- **Database settings.** On `supabase/postgres:17.12.0.006`, `postgres` and
  `discovery_worker` have no `statement_timeout` or `lock_timeout`; only
  `authenticator`, `authenticated` and `anon` do (checked from `pg_roles` in a
  local container). No migration sets either.

## Probe results (Postgres 17.12, local container)

A throwaway script ran against a local `supabase/postgres:17.12.0.006`
container, with the migrations applied and `discovery_worker` given a login. It
used several connections on key `hashtextextended('ndl', 0)`
(2040047911316827745). Nothing was sent to euterpe, NDL or Airtable.

1. **Stacking.** Session locks stack in one connection: two takes need two
   releases. After one release another session's try fails; after the second it
   succeeds.
2. **A try while a waiter is queued.** With the lock held by A and W queued in
   `pg_advisory_lock`, a third session's `pg_try_advisory_lock` returns false.
3. **Hand-off order is FIFO.** With W1 then W2 queued, A's release granted W1 at
   once while W2 still waited; W1's release granted W2.
4. **Release and retake.** The holder A can retake its lock while W is queued
   (it stacks). Once A's count reaches zero, W is granted at once (0.05 s), and
   A's immediate try fails.
5. **`lock_timeout` bounds the blocking take.** With `lock_timeout = '2s'` the
   take failed with `LockNotAvailable` (SQLSTATE 55P03) after 2.0 s.
6. **`discovery_worker` may call the functions.** Try, blocking take and unlock
   all succeed as that role. `proacl` of `pg_advisory_lock(bigint)` is NULL, the
   built-in default (EXECUTE to PUBLIC).
7. **Rollback.** A session lock taken in a transaction that rolls back is still
   held afterwards.
8. **Crash.** When the holder's connection closes without unlocking, the lock is
   free at once.
9. **Ctrl-C.** SIGINT during a blocking take (psycopg 3.3.3) raised
   `KeyboardInterrupt` after 0.6 s. psycopg cancelled the server-side wait: no
   waiter was left in `pg_locks`, and the connection stayed open and idle.

The tests in D9 pin probes 2 to 6, 8 and 9. Probe 1 is not relied on (D3), so it
gets no test.

## Gate 2 design

### D1. Two keys: `ndl`, and `ndl:loaders` for fairness between loaders

The **NDL lock** is the session advisory lock `hashtextextended('ndl', 0)`. It
is held by whoever is sending NDL requests.

Loaders also queue on a second key, `ndl:loaders`, before they ask for `ndl`.
Without it, one loader can starve another. Loader L1 frees `ndl` and retakes it
in milliseconds, with no waiter queued, so L2 can never get in. A `load:isbn`
started beside a days-long `load:authority` would wait days. With the queue key,
each loader takes `ndl:loaders` with a blocking take, then `ndl`. After each
unit it releases `ndl`, then `ndl:loaders`. A loader that retakes `ndl:loaders`
is queued behind the loader already waiting for it, so loaders alternate unit by
unit (probe 3).

The worker never takes `ndl:loaders`. Only the loader holding `ndl:loaders` ever
asks for `ndl`, so the worker competes for `ndl` with at most one loader:

- If the loader holds `ndl`, the queued worker is granted it the moment the
  loader frees it, and the loader's next take queues behind the worker (probes 2
  and 4).
- A loader queues on `ndl` only while the worker holds it. Nothing else can hold
  it then, so no loader is ever queued ahead of the worker.

The worker therefore waits at most for the unit in flight (Gate 1,
recommendation 2). #193's `load:authority` key is unchanged and separate.

**Spec change.** The loader requirement gains "Loaders waiting for the lock
SHALL take it in turn", and the scenario "Two loaders take turns" now also says
the loaders alternate units. The proposal's non-goals already said "they take
turns, one unit at a time"; the scenario only required that they never overlap.

- Rejected: **loaders poll `ndl` with a non-waiting take every N seconds.** It
  keeps the worker first (probe 2), but gives loaders no order among themselves,
  which is the starvation above. It also adds up to N seconds of latency and a
  sleep loop to test.
- Rejected: **loaders block on `ndl` alone.** Loaders would then alternate, but
  a loader queued before the worker is served before it. The worker would wait
  for two loader units, against "ahead of any loader's next unit".

### D2. The lock lives on its own connection

Each client opens a second connection for the NDL lock, to the same DSN. It is
autocommit, its `default_transaction_isolation` is read committed, and nothing
is written through it. Closing it frees every key it holds, however the run ends
(probe 8). This matches the requirement "released when the holder's database
connection closes".

Taking the lock on the data connection, as #193 does, was rejected. The data
connections run SERIALIZABLE transactions whose first statement must be
`SET TRANSACTION` (`ndl._decide_one`, `authority._decide_one`), and that are
rolled back and retried on 40001. A blocking take there would sit for up to an
hour inside an open SERIALIZABLE transaction. And a take caught in a rollback
stays held (probe 7), which makes it harder to reason about. ADR-007 governs
writing transactions; the lock connection writes nothing, so read committed is
within it.

The cost is one more connection per client. `max_connections` is 100, and at
most four clients run at once.

### D3. Code layout

All lock code goes in `scripts/load/locks.py`. It reaches the worker image
through `deploy:worker-context` unchanged (Context). The module gains:

- `NDL = "ndl"` and `NDL_LOADERS = "ndl:loaders"`.
- `connect(dsn) -> psycopg.Connection`: the lock connection (D2).
- `lock(conn, name, timeout: float | None = None) -> bool`: a blocking
  `pg_advisory_lock`. With a timeout, it runs in one transaction that first sets
  `lock_timeout` to it and `statement_timeout` to 0 with `set_config(…, true)`.
  That bounds the wait (probe 5) even on a server with a role default. It
  returns False on `LockNotAvailable` (55P03). `KeyboardInterrupt` propagates;
  psycopg has already cancelled the server-side wait (probe 9).
- `unlock(conn, name)`.
- `class Turns`: the loaders' per-unit gate, used as `with turns():` around one
  unit. It holds the lock connection, the client and the `Progress`.
  - **On entry:** try `ndl:loaders`, then `ndl`, with `try_lock`. If either try
    fails, it calls `progress.begin_wait()` (D7), once per wait, and takes that
    key with `lock`, no timeout. Once both are held, it calls
    `progress.end_wait()`. It then calls `progress.lock_taken()` and
    `client.space_from_now()` on every take (D5). On exit it calls
    `progress.lock_released()`.
  - **On exit:** `unlock(ndl)`, then `unlock(ndl:loaders)`, even when the unit
    raised. An unlock error is dropped if an exception is already propagating,
    so a Ctrl-C is not replaced (the connection's close frees the locks).

`ndl.Client` gains `space_from_now()`, which sets `_last` to the client's clock
now. The next `get` then waits `min_interval` (30 s) through the client's own
pacing and its injectable `sleep` and `clock`.

**Re-entry (stub question 1).** The worker does not use `Turns`. `ndl.run` gains
`turns: Callable[[], ContextManager] = contextlib.nullcontext` and wraps each
`client.search(title, publisher)` in `with turns():`. `load:isbn` passes its
`Turns`; the worker passes nothing, because it already holds `ndl` for the whole
run. Session locks do stack (probe 1), so taking the lock per search inside the
worker's hold would also work. It was rejected: it adds two round trips per
search, and a release that ever ran unbalanced would drop the worker's outer
hold with no error.

### D4. Units

- **`load:authority`: one 個人.** `authority.run` gains
  `turns=contextlib.nullcontext` and enters it around a person's ISBN loop. It
  does so only when at least one of that person's ISBNs is not yet in the
  `_Lookup` cache. A person skipped as recent, one with no ISBN, or one whose
  ISBNs were all fetched earlier in the run sends nothing and takes nothing. The
  lock is released before the decision transaction, so the database write does
  not hold up the worker.
- **`load:isbn`: one `Client.search`**, with all of its pages (D3).

### D5. Spacing after a hand-off: 30 s from every take that may follow another client

`space_from_now()` is called:

- **by the worker,** after it takes `ndl`, always. A run takes the lock once, so
  this is its first take.
- **by a loader,** after every take.

A take that did not wait still needs it. Another client may have taken `ndl`,
sent its last request and freed it while this loader was between units, so the
loader's own `_last` can be long past. Every client's last request ended before
it freed the lock, which is before this take, so spacing from the take spaces
the next request from theirs. The cost is small: `_last` is set when a request
ends, so the extra wait is only about the time spent outside the lock (well
under a second between back-to-back units).

**Spec change.** The proposal spaced only "a client that had to wait". That
misses a lock that is free at the take but was freed seconds earlier by a client
that has since exited. Examples are a loader whose run ended at 03:29, or a
loader started just after the worker's run. Spacing every first take closes this
for one 30 s wait per run. The discovery requirement now reads "A run SHALL
start its first request at least 30 seconds after it took the lock", and its
spacing scenario no longer needs a wait. The loader requirement adds "and after
its first take in a run", with a new scenario, "A loader's first request is
spaced from its first take".

### D6. The worker: queue for an hour, then skip

In `scripts/discover/__main__.py` `run_discover`, after the data connection
opens and before `runner.run`:

1. **Open the lock connection** (`locks.connect(dsn)`). A failure takes the
   existing database-failure path (report line, exit 1).
2. **Try `ndl`.** If the try fails, print
   `discover: waiting for the NDL lock (up to 60 min)` to stdout, which goes to
   the container log. Then call `lock(NDL, timeout=WAIT)`, where `WAIT = 3600.0`
   is a module constant that tests patch.
3. **Timed out:** add one report line of the new kind `Kind.NDL_LOCK_HELD`
   (`ndl-lock-held`), source `discover`, with the detail
   `waited 60 min for the NDL lock held by another NDL client; nothing was requested`.
   `runner.run` is not called. No request is sent, and the database-only phases
   are skipped too; the next run does them. The CSV is written, the counts print
   `ndl-lock-held: 1`, and the status stays 0.
4. **Taken:** call `client.space_from_now()`, then
   `runner.run(conn, client, rep)`. The hold ends when the lock connection
   closes at the end of the run, right after the last request and the summary
   lines. The lock connection is a `with` block inside each run. That matters
   under `schedule`, where the process never exits.

The skip gets a new `Kind` rather than a `summary` line, so the counts printed
in the container log name it.

- Rejected: a Python-side timer around the take. `lock_timeout` does it in the
  server (probe 5), and the session is left clean.

### D7. Progress: a unit noun and a wait

`Progress(name, client, unit, total=None, …)`, with `unit` required (`"people"`,
`"volumes"`), replaces the hard-coded "people" in `line()`.

- `begin_wait()` records the start time and prints nothing.
- `lock_taken()` and `lock_released()` each print one line,
  `<stamp> INFO <name>: took the NDL lock` and
  `<stamp> INFO <name>: released the NDL lock`. The owner chose this over a
  per-wait announcement, which would print a line every unit while two loaders
  alternate. The worker prints `discover: took the NDL lock` and
  `discover: released the NDL lock` to stdout around its run.
- While the wait lasts, `line()` ends with
  `; waiting for the NDL lock since <HH:MM>Z (<n> min)`. `end_wait()` clears it.

So the log shows every take and release, and the progress lines show a wait
until it ends.

`load:isbn` gets a progress line: `run_isbn` wraps `ndl.run` in
`Progress("load:isbn", client, "volumes")`. `ndl.run` gains `progress=None`. It
sets `progress.total` to the number of volumes after `--limit` and updates
`done` per volume, as `authority.run` does for people. The worker passes no
progress, so it prints nothing new.

### D8. Ctrl-C and #215

Every wait is a psycopg call blocked in the server. Ctrl-C raises
`KeyboardInterrupt` there within a second, and psycopg cancels the server-side
wait (probe 9). Nothing in `Turns` catches `KeyboardInterrupt`, so it reaches
#215's handler in `run_authority`. That handler rolls back the data connection,
writes the report and exits 130. On the way out, the lock connection's `with`
block closes it, which frees whatever it held. SIGTERM takes the same path,
because #215 turns it into `KeyboardInterrupt`.

`load:isbn` has no #215 handler. Ctrl-C there ends the process with a traceback,
as today, and the closed connection frees the lock.

Implementation starts from `main` after PR #217 merges. If it hasn't merged by
Gate 3, the plan rebases onto it, since both edit `run_authority`.

### D9. Tests

Lock behaviour needs a real Postgres, so the lock tests are `docker` tests on
the `migrated_db` fixture. Where a test already builds a scenario's world, the
scenario's assertions join that test. Scenarios are grouped by spec; D (the
`ingestion/discovery` delta) and L (the `ingestion/airtable-loaders` delta).

**New `tests/load/test_locks.py::test_ndl_lock_queue`** (docker). The worker
side connects as `discovery_worker`, which also pins its permission (probe 6).

- D, "A loader cannot start while the worker holds the lock": while `postgres`
  holds `ndl`, a worker `lock` with a 0.5 s timeout returns False (probe 5). The
  worker then queues in a thread, and a `Turns` entry from a third session waits
  without taking the lock (probe 2).
- D, "The worker waits for the unit in flight, then goes first": the holder's
  unlock grants the queued worker at once, and the holder's immediate retake
  waits (probe 4).
- D, "A crashed holder frees the lock": the worker's connection is closed
  without unlocking, and the next take succeeds (probe 8).
- Ctrl-C (D8): a `SIGALRM` handler raises `KeyboardInterrupt` 0.3 s into a
  blocked `lock`. The test asserts the exception, that `pg_locks` shows no
  waiter, and that the connection still answers (probe 9). This is also the path
  #215's SIGTERM handler takes.

**New `tests/load/test_locks.py::test_loaders_alternate`** (docker): L, "Two
loaders take turns". Two `Turns`, each with its own lock connection and a fake
client, run three units each in two threads and record entry and exit. The units
never overlap, and they alternate A, B, A, B.

**New `tests/discover/test_runner.py::test_lock_held_skips_the_run`** (docker):
D, "A lock held too long skips the day's run". Another session holds `ndl`, and
`WAIT` is patched to 1 s. `run_discover` returns 0, the CSV has one
`ndl-lock-held` line, and the fake session got no request.

**New
`tests/discover/test_runner.py::test_run_holds_the_lock_and_spaces_its_first_request`**
(docker): D, "Spacing holds across the hand-off". The fake session's first
request sees, through `pg_locks`, that the run's session holds `ndl`. The
client's fake `sleep` recorded 30 s before that request.

**New `tests/load/test_authority.py::test_authority_yields_between_people`**
(docker). A person with three ISBNs comes first, then a second person. A worker
thread queues for `ndl` after the first ISBN is requested.

- L, "A loader waits between people, not within one": all three ISBNs are
  requested before the worker is granted the lock. The second person's first
  request comes after the worker releases it.
- L, "The wait is shown and each take and release is logged": the progress
  interval is 0.05 s. stderr has as many `released the NDL lock` INFO lines as
  `took the NDL lock` lines, no `waiting` INFO line, and at least two progress
  lines during the wait end with the waiting text.

**New `tests/load/test_isbn.py::test_isbn_takes_turns_per_search`** (docker).
Series A's search spans two pages, then series B is searched. A worker thread
queues after A's first page.

- L, "A search's pages are not split": page 2 is fetched before the worker is
  granted the lock.
- L, "A loader resumes after the worker": B's search comes after the worker's
  release, with a 30 s fake sleep before it.
- L, "A loader's first request is spaced from its first take" (new): a 30 s fake
  sleep comes before A's first page.
- L, "Two loaders take turns", second half: every fake request checks that its
  session holds `ndl`.
- stderr has a progress line with "volumes" (D7).

**Existing test, unchanged:** L, "A second authority run still exits", is
`test_authority.py::test_second_run_exits_while_one_is_in_progress`.

**New `tests/load/test_progress.py` test** (no Docker): the unit noun,
`begin_wait` printing nothing, the waiting suffix, `end_wait` clearing it, and
the take and release lines.

In all: six new docker tests and one plain one. Existing tests that build
`Progress` need the new `unit` argument; the other new parameters default. Probe
1 (stacking) is not tested, because nothing relies on it.

### Docs (in the implementation PR)

- **CLAUDE.md § Deployment:** replace "don't run those across the worker's
  window" with: the loaders yield to the worker through the NDL lock, so they
  may run at any time against euterpe.
- **`deploy/README.md` step 11:** say the same, and what the wait looks like.
  Step 12 is unchanged, but the worker image must be rebuilt for this change.

## Size

About 180 lines of code:

| File                   | Lines |
| ---------------------- | ----- |
| `locks.py`             | 80    |
| `discover/__main__.py` | 30    |
| `progress.py`          | 25    |
| `ndl.py`               | 15    |
| `load/__main__.py`     | 15    |
| `authority.py`         | 10    |
| `report.py`            | 1     |

Add about 250 lines of tests and 15 lines of docs. That is five plan tasks:
locks and `Turns`, progress, the loaders, the worker, and docs. It is one
implementation session, about two to three hours of agent time with reviews.
Deploying it is `deploy:sync` plus the owner's `build worker` and
`up -d worker`. There is no migration.

## Non-goals

- **#181** (jittered back-off, timeouts): the back-off and the 60 s timeout are
  unchanged.
- **#179** (worker start time): it stays at 03:30 JST.
- **#183** (a request log): this change prints no per-request record.
- **Naming the holder in the INFO line** (through `application_name` and
  `pg_stat_activity`). It is easy to add later, and nobody asked for it.
- **Coordinating clients of different databases**, and Ctrl-C handling for
  `load:isbn`.

## Risks

- **A dropped tunnel mid-unit.** Suppose `deploy:tunnel` drops while a loader
  holds `ndl`. euterpe's sshd closes the forwarded socket, and Postgres frees
  the lock at once. The loader notices only at its next database call. The rest
  of a `load:authority` person's lookups, at most minutes, could then overlap a
  worker run that starts in that window. The data connection drops at the same
  moment, so the run fails at its next write. This is rare (a drop inside the
  03:30 window) and short. Checking the lock connection before every request
  would close the gap, but is not built.
- **A stuck loader blocks the worker for an hour a day.** That is the designed
  bound, and the report's skip line shows it.
- **A worker started by hand (`discover run`) during the scheduled one** queues
  behind it (FIFO) for up to an hour. That is harmless.
