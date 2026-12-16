# take-ndl-turns-and-resume-lookups Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every NDL client (the worker's daily run and add tick, `load:isbn`,
`load:authority`) sends requests in turns of at most three successful requests,
served in queue order, behind one shared wait after a refusal, with its runs and
turns recorded in the database; and `load:authority` keeps each ISBN's reply, so
a failed or interrupted 個人 resumes where it stopped.

**Architecture:** `ndl.Client` asks a gate before every request and reports
every outcome to it. `locks.Gate` holds the advisory lock `ndl` on its own
connection for one turn, keeps the shared wait in `ndl_pause`, and writes the
run, turn and end records there in short SERIALIZABLE transactions;
`locks.LocalGate` is the in-memory default for code and tests without a
database. `load:authority` stores each reply's creators in
`authority_reply`/`authority_reply_creator` on its data connection and counts
people in `authority_run`.

**Tech Stack:** Python 3.14, psycopg 3, PostgreSQL 17 advisory locks, pgTAP,
pytest (docker tests on `migrated_db`, the stack's own Postgres image).

**Spec:** `openspec/changes/take-ndl-turns-and-resume-lookups/proposal.md`, the
spec deltas `specs/ingestion/discovery/spec.md` and
`specs/ingestion/airtable-loaders/spec.md` in that folder, and `design.md`
(D1–D14, Gate 2 approved 2026-12-14). The spec deltas are the authority. ADR-012
(`docs/adrs/adr-012-ndl-shared-resource.md`, Proposed) states the rules every
NDL client follows.

**Size:** about 500 lines of Python, 250 of SQL, 550 of tests (new and
rewritten). Two or three implementation sessions; one `deploy:migrate` and one
worker rebuild.

**Gate 3 approved 2026-12-14** (owner, #237), with the planner's two
recommendations: `discover capture-isbn` stays outside the turns (its single
owner-approved take of at most 3 requests, no run records), and the worker's
row-level security on its own run records is kept.

## Global Constraints

- **Keys.** `ndl` (`locks.NDL`) for turns; `ndl:run:<id>` (`locks.run_key(id)`)
  held by each run's lock connection for its whole life; `load:authority` (#193)
  unchanged. `ndl:loaders` and `locks.Turns` are removed.
- **Turns.** `locks.TURN = 3` successful requests. Failure kinds end a turn at
  once. Only an OAI-PMH list (first page plus `resumptionToken` pages) is one
  turn whatever its length.
- **Shared wait.** `locks.PAUSE_STEPS = (60.0, 120.0, 240.0)`, indexed by the
  shared streak;
  `not_before = greatest(not_before, clock_timestamp() + max(step, Retry-After))`.
  Any `ok` sets the streak to 0. A 200 that cannot be read sets no wait. Times
  come from the database clock.
- **Bounds.** Worker daily run: `WAIT = 3600.0` per turn and
  `max_retry_after = 3600.0`. Add tick: `adds.LOCK_TIMEOUT = 300` for both.
  Loaders: no lock bound, `max_retry_after=None` (wait out any named wait).
- **Vocabularies** (CHECKs and Python constants must match):
  - `ndl_run.client`: `discover`, `adds`, `load:isbn`, `load:authority`;
  - `ndl_turn.ended_by`: `quota`, `429`, `status`, `no-reply`, `unreadable`,
    `done`, `interrupted`, `error`;
  - `ndl_run_end.how`: `finished`, `interrupted`, `gave-up`,
    `lock-wait-expired`, `ndl-wait-too-long`, `failed`.
- **Exact text.**
  - take after a wait, loaders (stderr, through `Progress`):
    `<stamp> INFO <name>: took the NDL lock after <span>`; worker and add tick
    (stdout): `discover: took the NDL lock after <span>`,
    `adds: took the NDL lock after <span>`. `<span>` is `<n> s` under 90 s, else
    `<n> min`, rounded. Nothing for a take without a wait or a release.
  - progress suffixes: `; waiting for the NDL lock since <HH:MM>Z (<n> min)`
    (unchanged) and `; NDL asked to wait until <HH:MM>Z`.
  - worker report, first turn not obtained (unchanged): kind `ndl-lock-held`,
    `waited 60 min for the NDL lock held by another NDL client; nothing was requested`.
  - worker report, later turn not obtained: kind `ndl-lock-held`,
    `waited 60 min for a turn at the NDL lock after <n> requests; no further requests`.
  - worker report, NDL's wait too long: kind `request-failed`, target
    `ndl.ENDPOINT`,
    `NDL asked every client to wait until <YYYY-MM-DDTHH:MM>Z (<n> min), longer than the run's 60 min; no further requests`.
  - add tick report: kind `ndl-lock-held`, source `shop_add`,
    `waited 300 s for a turn at the NDL lock; adds that need NDL stay queued`.
  - `load:authority` review detail for a failed 個人:
    `NDL lookup failed with <a> of <n> ISBNs answered; left for the next run`.
  - `load:authority` summary (stdout, also when interrupted):
    `authority: <l> people looked up: <s> set (<d> with differences), <r> for review, <i> without an ISBN, <f> failed; <k> skipped (looked up recently); <v> review lines`.
- **Schema.** Two new migrations after main's newest (today
  `20261215000300_shop_views.sql`): `<ts>_ndl_turns.sql` and
  `<ts+1>_authority_replies.sql`, e.g. `20261216000100`/`20261216000200`. pgTAP
  files `supabase/tests/330_ndl_turns.test.sql` and
  `331_authority_replies.test.sql` (300 is `300_purchases`). English names
  (ADR-008), all NOT NULL except `authority_reply_creator.reading`, every FK
  `ON DELETE RESTRICT`, `FD:` lines for non-key dependencies, views
  `security_invoker`. Tables updated in place (`ndl_pause`, `ndl_holder`,
  `authority_run`, `authority_reply`) get `created_at`/`modified_at` and the
  `update_modified_at` trigger; insert-only records (`ndl_run`, `ndl_turn`,
  `ndl_run_end`, `authority_reply_creator`) carry their own timestamps only.
  `manga.sql` only through `mise run db:dump`.
- **Bookkeeping writes** on the lock connection: each its own `SERIALIZABLE`
  transaction (`SET TRANSACTION ISOLATION LEVEL SERIALIZABLE` first), retried
  with `db.retry_serializable`; never inside a lock wait, and never while a take
  is in progress (ADR-007; design D8).
- **No NDL, Airtable or euterpe request** during implementation, read-only or
  not: every test uses fake sessions. Never read `.env`. Say so in every agent
  brief.
- jj only, in `/Users/ogd/projects/manga-db-workspaces/authority-resume`:
  `jj commit -m "$(cat <file>)"` with the message written to a new scratch file,
  ending in the `Co-Authored-By` line; never `git commit`, `checkout`, `rebase`,
  `stash` or `worktree`; never push without the owner's OK.
- Test helpers are imported as `from tests.load.<module> import …` (#214).
- Markdown: `mise run format` before a commit that touches it.

## Adjustments to the design

- **Rebased onto main `9610eb8`** (the shopping app, #242). The add tick is on
  main, so Task 7 converts it here, with `LOCK_TIMEOUT` 300 s (Gate 2 question
  4). Its spec requirement ("taking its turn through the NDL lock like the other
  NDL clients", `shopping-pwa` delta `catalog/volume-drafts`) already fits
  turns; its runs are recorded as client `adds`. The discovery delta's
  "discovery worker" covers both of the worker's NDL tasks.
- **`ndl_holder`, a one-row table** (`service`, `run_id`, `wait_began_at`,
  `taken_at`), upserted at each take. The scenario "The holder and the waiters
  can be read" asks for the holder's take time, which `pg_locks` does not keep.
  One write per turn, by the holder only; D9 rejected only a write per request.
- **The run row is written lazily by the gate** at its first take
  (`NdlRun.ensure()`); `load:isbn`, `load:authority` and the daily run call
  `ensure()` at start, so their runs show while they wait. The add tick does
  not, so a tick that sends nothing writes nothing.
- **A bounded client reads the pause before it queues** and stops at once if the
  wait is past its bound, so the add tick does not take a turn a minute just to
  find NDL's wait too long.
- **Row-level security** on `ndl_run`, `ndl_turn` and `ndl_run_end` for
  `discovery_worker` (INSERT only for runs whose client is `discover` or
  `adds`): the delta says the worker adds the records of its own runs.
- **`locks.LocalGate`**, the in-memory gate every `ndl.Client` gets by default.
  It keeps the back-off semantics for code and tests without a database (the
  existing `test_ndl.py` client tests), using the client's own clock and its
  `backoff` as the steps.
- **Counter columns are `people_*`** (`people_set`, not `set`, a keyword).
- **`discover capture-isbn` is unchanged.** It is the owner's capture tool,
  sends at most three requests (one turn's worth) under one take, needs the
  owner's OK each time, and is not in the delta's client list.
- **#247 and the #237 comment on the add tick are fixed here** (Task 7): the
  client is built inside the `try`, so the lock connection always closes; a pass
  whose NDL lookups stop still settles the adds that need no request; the
  `Retry-After` memory of `NdlCooldown` goes to `ndl_pause`.
- **The worker's wiring test** (D12, "one client's runner is the real
  `run_discover` path") is its own test in `test_runner.py` (Task 6), so the
  three-client alternation test stays in `test_locks.py` with plain clients.

## Review Focus

1. **A session holding `ndl` twice jumps the queue** (session locks stack):
   `end_turn` unlocks until `pg_advisory_unlock` returns false. Pinned by the
   "releaser holds no count" assertion after every release in
   `test_turns_alternate_in_queue_order` (Task 4).
2. **A kept reply with no records, or a record with no creators,** must come
   back as the same `books` (`[]` against `[[]]`), or the decision changes ("no
   NDL record" against "no creator named …"). Pinned by
   `test_reply_store_round_trips_empty_records` (Task 8).
3. **Ctrl-C or SIGTERM during the shared wait, while holding the lock:** the
   turn is written `interrupted`, the run ends `interrupted`, both keys are
   free, exit 130. Pinned by a pause in `test_interrupt_writes_the_report`'s
   world (Task 5).
4. **A bookkeeping write that fails while an exception is already propagating**
   (the connection dropped under a Ctrl-C) must not replace it. Pinned by
   `test_record_error_does_not_replace_keyboard_interrupt` (Task 4).
5. **Existing tests start sleeping for real** (a gate built with `time.sleep`, a
   real pause left in `ndl_pause`): Task 11 checks `pytest --durations=15` shows
   no test over 10 s that was not on main.

---

### Task 1: Schema for turns, runs and the shared wait

**Files:**

- Create: `supabase/migrations/<ts>_ndl_turns.sql`,
  `supabase/tests/330_ndl_turns.test.sql`
- Modify: `manga.sql` (`mise run db:dump`)

**Interfaces:**

- Produces (all in `public`):
  - `ndl_pause` (`service text PK CHECK (service = 'ndl')`,
    `not_before timestamptz`, `refusals_in_a_row integer CHECK (>= 0)`,
    `set_by text`, `reason text`, audit columns), seeded with
    `('ndl', '2000-01-01Z', 0, 'migration', 'none')`. `set_by` CHECK: a client
    name or `migration`.
  - `ndl_run` (`id serial PK`, `client text` CHECK vocabulary,
    `started_at timestamptz`,
    `options jsonb CHECK (jsonb_typeof(options) = 'object')`, UNIQUE
    `(client, started_at)`).
  - `ndl_turn` (`run_id` FK, `wait_began_at`, `taken_at`, `released_at`
    timestamptz, `requests`, `replies` integer, `ended_by` CHECK vocabulary; PK
    `(run_id, taken_at)`; CHECKs `wait_began_at <= taken_at <= released_at`,
    `0 <= replies`,
    `replies = requests - (ended_by IN ('429','status','no-reply','unreadable'))::int`).
  - `ndl_run_end` (`run_id` PK FK, `ended_at`, `how` CHECK vocabulary).
  - `ndl_holder` (`service text PK CHECK (service = 'ndl')`, `run_id` FK,
    `wait_began_at`, `taken_at`, audit columns; CHECK
    `wait_began_at <= taken_at`).
  - view `ndl_run_status`: per run `id`, `client`, `started_at`, `options`,
    `turns`, `requests`, `replies`, `refused_429`, `refused_status`, `no_reply`,
    `unreadable` (counts of `ended_by`), `waited` and `held` (interval sums),
    `ended_at`, `state` (`how`; else `running` while a granted advisory row in
    `pg_locks` has the key `hashtextextended('ndl:run:' || id, 0)`, split into
    `classid`/`objid` as `tests/load/test_locks.py`'s `_HOLDER` does; else
    `died`).
  - view `ndl_lock_queue`: one row per `pg_locks` row on `ndl`: `pid`,
    `granted`, `run_id`, `client` (the run whose key the same `pid` holds),
    `since` (`ndl_holder.taken_at` for the holder when `ndl_holder.run_id`
    matches, else `pg_locks.waitstart`).
  - Grants: `anon` nothing; `authenticated` SELECT on all five tables and both
    views; `discovery_worker` INSERT on `ndl_run` (with the sequence),
    `ndl_turn`, `ndl_run_end`, SELECT on `ndl_run`, SELECT/INSERT/UPDATE on
    `ndl_pause` and `ndl_holder`, nothing else, never DELETE. RLS on the three
    record tables: `authenticated` SELECT all; `discovery_worker` INSERT only
    where the run's client is `discover` or `adds`, SELECT its own runs (for
    `RETURNING id`).
  - `COMMENT ON` each table and view, citing ADR-012 §N and design D5/D9.

- [ ] **Step 0: Preconditions.** `authority-lookup-attempts` (#62) is archived
      (Gate 1 decision 1): `ls openspec/changes` no longer lists it. Then
      `jj git fetch && jj rebase -b @ -d main@origin`, and re-check both spec
      deltas against `openspec/specs/ingestion/` (tasks 1.2). Stop and report if
      #62 is still open.
- [ ] **Step 1: Write the failing pgTAP file** `330_ndl_turns.test.sql`
      (`BEGIN; … ROLLBACK;`, `plan(N)`), asserting:
  - tables, keys, FKs (RESTRICT: deleting a run with a turn fails 23503), the
    seeded `ndl_pause` row, and a second `ndl_pause` row refused (23514);
  - each vocabulary CHECK refuses one bad value; `ndl_turn` refuses
    `released_at < taken_at`, a `quota` turn with `replies <> requests`, and a
    `429` turn with `replies = requests`;
  - `ndl_run_status`: a run with turns (`quota` 3/3, `429` 2/1) sums to
    `turns 2, requests 5, replies 4, refused_429 1`; with no end and no lock its
    state is `died`; after
    `SELECT pg_advisory_lock(hashtextextended('ndl:run:' || id, 0))` it is
    `running`; with an end row, its `how`;
  - as `authenticated`: SELECT works; UPDATE `ndl_turn` and DELETE `ndl_run`
    fail with 42501;
  - as `discovery_worker`: INSERT a `discover` run, its turn and its end, and
    UPDATE `ndl_pause` work; INSERT a `load:authority` run fails (42501, RLS);
    DELETE `ndl_turn` fails 42501;
  - as `anon`: SELECT `ndl_run` fails 42501.
- [ ] **Step 2: Run to verify it fails.** `mise run db:test` Expected: FAIL in
      `330_ndl_turns` (`relation "ndl_pause" does not exist`).
- [ ] **Step 3: Write the migration** (the Produces block), then
      `mise run db:dump`.
- [ ] **Step 4: Run to verify it passes.** `mise run db:test` and
      `mise run check:sql` Expected: PASS, including `000_harness` (keys, `FD:`
      lines, `security_invoker`).
- [ ] **Step 5: Commit**
      `feat(schema): NDL runs, turns and the shared wait (#237)`.

### Task 2: Schema for kept replies and the authority run

**Files:**

- Create: `supabase/migrations/<ts+1>_authority_replies.sql`,
  `supabase/tests/331_authority_replies.test.sql`
- Modify: `manga.sql`

**Interfaces:**

- Consumes: `ndl_run` (Task 1).
- Produces:
  - `authority_reply` (`isbn text PK CHECK (isbn13_is_valid(isbn))`,
    `fetched_at timestamptz`, `record_count integer CHECK (>= 0)`, audit
    columns).
  - `authority_reply_creator` (`isbn` FK → `authority_reply`, `record_no`,
    `position` integer `>= 0`, `authority_id text CHECK (~ '^[0-9]+$')`,
    `name text CHECK (name <> '')`, `reading text` nullable; PK
    `(isbn, record_no, position)`).
  - `authority_run` (`run_id` PK FK → `ndl_run`; integer counters, all
    `NOT NULL DEFAULT 0 CHECK (>= 0)`: `people_found`, `people_skipped`,
    `people_looked_up`, `people_set`, `people_set_with_differences`,
    `people_review`, `people_no_isbn`, `people_failed`, `review_lines`; CHECK
    `people_set_with_differences <= people_set`; audit columns).
  - view `authority_person_progress` (`個人_id`, `isbns`, `answered`): for each
    個人 whose 典拠ID is NULL, the distinct ISBNs of its 体現形 through
    `体現形_関連` (as `authority._ISBNS`), and how many have an
    `authority_reply` with `fetched_at > now() - interval '30 days'` (comment:
    the same 30 days as `ndl.RETRY_AFTER`).
  - Grants: `authenticated` SELECT on all four; `anon` and `discovery_worker`
    nothing (REVOKE the default privileges, as `authority_lookup_attempt`'s
    migration does). The loader writes as `postgres`.
- [ ] **Step 1: Write the failing pgTAP file** `331_authority_replies.test.sql`:
      keys and FKs (deleting a reply with creators fails 23503); an invalid
      ISBN, a negative counter and `people_set_with_differences > people_set`
      refused (23514); `reading` NULL accepted; **progress:** a 個人 with five
      ISBN'd 体現形, replies for two fetched yesterday and one fetched 31 days
      ago, gives `isbns 5, answered 2`; as `authenticated` SELECT works and
      UPDATE `authority_run` fails 42501; as `discovery_worker` SELECT
      `authority_run` and `authority_reply` fail 42501.
- [ ] **Step 2: Run to verify it fails.** `mise run db:test` Expected: FAIL in
      `331_authority_replies`.
- [ ] **Step 3: Write the migration**, then `mise run db:dump`.
- [ ] **Step 4: Run to verify it passes.** `mise run db:test`,
      `mise run check:sql` Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(schema): kept NDL authority replies and the authority run (#237)`.

### Task 3: The client asks a gate; the in-memory gate; progress

**Files:**

- Modify: `scripts/load/ndl.py` (`Client`), `scripts/load/locks.py`
  (`LocalGate`, exceptions, constants), `scripts/load/progress.py`
- Test: `tests/load/test_ndl.py`, `tests/load/test_progress.py`

**Interfaces:**

- Produces:
  - `locks.TURN = 3`, `locks.PAUSE_STEPS`,
    `locks.Outcome = Literal["ok", "429", "status", "no-reply", "unreadable"]`.
  - `class locks.LockWaitExpired(Exception)` (`.waited: float`) and
    `class locks.NdlWaitTooLong(Exception)` (`.until: datetime`,
    `.seconds: float`).
  - The gate protocol, implemented by `LocalGate` here and `Gate` in Task 4:
    - `before_request(client) -> None`: may raise either exception;
    - `after_request(client, outcome: Outcome, retry_after: float | None = None) -> float`:
      the seconds of shared wait now in force (0.0 for `ok`/`unreadable`);
    - `whole() -> AbstractContextManager[None]`;
    - `close(ended_by: str = "done") -> None`.
  - `class locks.LocalGate`: no lock, no records; its pause is
    `not_before`/streak in memory on `client._clock`, steps `client.backoff`
    (the last step repeats; no steps means no wait beyond `Retry-After`);
    `before_request` sleeps `not_before - clock()` through `client._sleep`, or
    raises `NdlWaitTooLong` when that exceeds a non-None
    `client.max_retry_after`.
  - `ndl.Client(..., max_retry_after: float | None = 3600.0, ..., gate: Any = None)`;
    `client.gate` (assignable; default `LocalGate()`);
    `client.stopped: Exception | None`; `gave_up` is also True once `stopped` is
    set; `client.whole()` returns `self.gate.whole()`.
  - `Client.get`: tries = `len(backoff) + 1`. Before each try:
    `gate.before_request(self)` (on `LockWaitExpired`/`NdlWaitTooLong`: set
    `stopped`, return None), then the spacing wait from `_last` (every try). A
    200 returns the body unjudged; the caller's `succeeded()`/`failed()` reports
    it to the gate as `ok`/`unreadable`, once; an unjudged 200 is reported `ok`
    at the next `get` or `close`. A refusal is reported with its kind and
    `Retry-After` seconds; it is retried when a try is left, the budget is not
    spent and the returned wait is within `max_retry_after`; a wait past it sets
    `stopped = NdlWaitTooLong(...)`. `on_refusal(refusal, wait)` hears the
    returned wait, or None when no retry follows. `get` itself never sleeps a
    back-off.
  - `Progress`: remove `lock_taken`/`lock_released`; add
    `took(waited: float) -> None` (the take-after-wait INFO line) and
    `pausing(until: datetime | None) -> None` (sets or clears the pause suffix).
    `begin_wait`/`end_wait` unchanged.
- [ ] **Step 1: Write the failing tests.** In `test_ndl.py`, switch the back-off
      tests that use the constant clock (`client(...)`) to `timed(...)` so the
      fake sleep advances the clock, keeping their assertions
      (`sleeps == [60, 120]`, Retry-After wins, HTTP-date honoured, retries
      count against the budget, five failed in a row give up). Rewrite:
  - `test_retry_after_beyond_the_cap_is_not_waited_for` →
    `test_named_wait_past_the_limit_stops_the_client`:
    `Reply(429, headers={"Retry-After": "7200"})` then a 200; `get` returns
    None, `c.stopped` is an `NdlWaitTooLong`, `c.gave_up`, one call sent, and a
    second `get` sends nothing;
  - same for the HTTP-date variant;
  - add `test_unbounded_client_waits_out_a_long_named_wait`
    (`max_retry_after=None`): the sleeps include 7200 and the 200 is returned.
  - In `test_progress.py`, rewrite
    `test_wait_is_shown_and_lock_changes_are_logged` →
    `test_wait_pause_and_take_are_shown`: `begin_wait()` at 09:00Z prints
    nothing; at 09:05Z `line()` ends with the waiting suffix; `end_wait()`,
    `took(300.0)` prints exactly one line ending
    `INFO load:isbn: took the NDL lock after 5 min`; `took(42.0)` ends
    `after 42 s`; `pausing(<09:12Z>)` makes `line()` end with
    `; NDL asked to wait until 09:12Z`; `pausing(None)` clears it.
- [ ] **Step 2: Run to verify they fail.**
      `uv run --locked pytest tests/load/test_ndl.py tests/load/test_progress.py -v`
      Expected: FAIL (`stopped`, `took`, `pausing` missing).
- [ ] **Step 3: Implement** the Produces block. `Turns` stays until Task 5.
- [ ] **Step 4: Run to verify they pass.**
      `uv run --locked pytest tests/load tests/discover -m "not docker" -v`
      Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(load): the NDL client asks a gate before each request (#237)`.

### Task 4: The database gate, its records and its views

**Files:**

- Modify: `scripts/load/locks.py`
- Test: `tests/load/test_locks.py`

**Interfaces:**

- Consumes: Task 1's tables and views; Task 3's protocol and exceptions;
  `locks.lock`, `unlock`, `try_lock`, `connect`; `db.retry_serializable`.
- Produces:
  - `locks.run_key(run_id: int) -> str` (`f"ndl:run:{run_id}"`).
  - `class locks.NdlRun(lock_conn, client: str, options: dict[str, Any])`:
    `id: int | None`; `ensure() -> int` inserts `ndl_run`
    (`started_at = clock_timestamp()`) once, then `try_lock(run_key(id))`;
    `end(how: str) -> None` inserts `ndl_run_end` if ensured (no-op otherwise,
    and once only).
  - `locks.how_ended(client, exc: BaseException | None) -> str`:
    `KeyboardInterrupt` → `interrupted`; `psycopg.Error` → `failed`;
    `client.stopped` → `lock-wait-expired` or `ndl-wait-too-long`;
    `client.failures >= client.give_up_after` → `gave-up`; else `finished`.
  - `class locks.Gate(lock_conn, run: NdlRun, *, wait: float | None = None, progress: Any = None, steps: tuple[float, ...] = PAUSE_STEPS, sleep: Callable[[float], None] | None = None)`,
    the Task 3 protocol plus `take(client) -> None` and
    `end_turn(ended_by: str) -> None`:
    - `take`: if not held: when `client.max_retry_after` is set and the pause is
      further off, raise `NdlWaitTooLong` without queueing; `run.ensure()`;
      `try_lock(NDL)`, else note `clock_timestamp()`, call
      `progress.begin_wait()`, `lock(NDL, timeout=wait)` (False →
      `LockWaitExpired`), `progress.end_wait()`, `progress.took(seconds)`;
      upsert `ndl_holder`; `client.space_from_now()`; read the streak.
    - `before_request`: `take`, then the pause: past the bound →
      `end_turn("done")` and `NdlWaitTooLong`; else `progress.pausing(until)`,
      `sleep(seconds)`, `progress.pausing(None)`.
    - `after_request`: counts the request; `ok` counts a reply, resets the
      streak only if it was above 0, and ends the turn `quota` at the third
      reply outside `whole()`; a refusal updates `ndl_pause` in one
      `UPDATE … RETURNING` (Global Constraints) with `set_by` = the run's client
      and `reason` like `429, Retry-After 120`, ends the turn with its kind and
      returns the seconds to `not_before`; `unreadable` ends the turn.
    - `whole()`: suspends the `quota` end; on exit, a turn at or past `TURN`
      replies ends `quota`.
    - `end_turn`: `unlock(NDL)` until it returns False, then inserts the
      `ndl_turn` row; a no-op when not held. `close(ended_by)` = `end_turn` plus
      judging an unjudged 200. When an exception is propagating
      (`close("interrupted")`/`close("error")`), a `psycopg.Error` from the
      unlock or the write is dropped, as `_unlock_all` does today.
  - `class locks.PrintWaits(prefix: str)`: the progress protocol for the worker
    and the add tick; only `took` prints (stdout, flushed).
  - Test helpers in `tests/load/test_locks.py`, used by Tasks 5–8:
    `gate_client(dsn, name, session, client="load:isbn", **kw) -> tuple[ndl.Client, locks.Gate, psycopg.Connection]`
    (a real `ndl.Client` on a `Timeline`, `min_interval=30`, a real `Gate` on
    its own lock connection with the fake sleep, its run ensured) and
    `ScriptedSession(name, replies, events, on_get=None)` (appends `(name, n)`
    to the shared `events` before replying; `on_get(n)` runs first, for fences).
- [ ] **Step 1: Write the failing tests** (docker unless noted).
  - `test_ndl_lock_queue`: keep phases A–E (timeout, FIFO hand-off, no barging,
    crash, Ctrl-C while queued), with a `Gate` in place of `Turns` in phases
    A–C; phase C asserts its client's first request was spaced 30 s from the
    take.
  - `test_turns_alternate_in_queue_order`: clients A (`discover`), B
    (`load:isbn`), C (`load:authority`), nine `ok` requests each, in threads. A
    takes first; its first `get` holds until `wait_for_waiters(obs, 1)` after B
    starts, then `wait_for_waiters(obs, 2)` after C starts. On each client's
    third reply its session waits for `wait_for_waiters(obs, 2)`. Assert
    `[e[0] for e in events] == list("AAABBBCCC" * 3)`; after every release (a
    wrapper around `end_turn`), the releasing backend holds no count on `ndl`
    (`holder_pid` is not its pid and `pg_locks` has no granted row for it); each
    turn's first request followed a 30 s spacing sleep.
  - `test_refusal_ends_the_turn_and_pauses_all`: A (`load:authority`) sends
    `ok`, then `Reply(429, headers={"Retry-After": "120"})` with B (`discover`)
    queued. Assert: A's turn row is `requests 2, replies 1, ended_by '429'`; B
    takes the next turn; B's first fake sleep is at least 115 s, and
    `ndl_pause.not_before >= ndl_pause.modified_at + 120 s`, streak
    1. B's request is refused with no reply (`requests.Timeout`); the
       `not_before` written is at least 120 s after that refusal, streak 2. The
       next `ok` (either client) sets the streak to 0.
  - `test_turn_records_and_views`: A alone sends five `ok` requests then
    `close()`: two turns, `quota` 3/3 then `done` 2/2, and `ndl_run_status`
    gives `turns 2, requests 5, replies 5`. Then A holds `ndl` (mid-turn) while
    B queues: `ndl_lock_queue` shows A's run granted with `since` = its
    `ndl_holder.taken_at`, and B's run waiting with `since` = `waitstart`. Then
    B's lock connection is closed without `end()`: B's state is `died`, A's
    `running`; after `A.run.end("finished")`, `finished`.
  - `test_record_error_does_not_replace_keyboard_interrupt` (no docker): a held
    `Gate` whose `unlock` and record write raise `psycopg.OperationalError`;
    `close("interrupted")` inside a `KeyboardInterrupt` handler re-raises the
    `KeyboardInterrupt`. Replaces
    `test_unlock_error_does_not_replace_keyboard_interrupt`.
  - Delete `test_loaders_alternate` (D1 removes that rule).
- [ ] **Step 2: Run to verify they fail.**
      `uv run --locked pytest tests/load/test_locks.py -v` Expected: FAIL
      (`locks` has no `Gate`).
- [ ] **Step 3: Implement** the Produces block. Docstring: replace the
      worker-first paragraph with turns, queue order and the shared wait, citing
      ADR-012 and spec ingestion/discovery.
- [ ] **Step 4: Run to verify they pass.**
      `uv run --locked pytest tests/load/test_locks.py -v` Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(load): turns at the NDL lock, the shared wait and their records (#237)`.

### Task 5: The loaders send in turns

**Files:**

- Modify: `scripts/load/__main__.py` (`run_isbn`, `run_authority`),
  `scripts/load/ndl.py` (`run`: drop `turns`), `scripts/load/authority.py`
  (`run`: drop `turns`), `scripts/load/locks.py` (remove `Turns`, `NDL_LOADERS`,
  `_unlock_all` if unused), `deploy/README.md` step 11
- Test: `tests/load/test_ndl.py`, `tests/load/test_authority.py`

**Interfaces:**

- Consumes: `NdlRun`, `Gate`, `how_ended` (Task 4); `Progress.took`/`pausing`
  (Task 3).
- Produces:
  - `ndl.run(conn, client, report, limit, skip_recent=False, progress=None)`;
    `authority.run(conn, client, report, limit, *, all_people=False, progress=None)`
    (Task 9 adds `run_id`).
  - `run_isbn`/`run_authority`: after the lock connection opens, build the
    client with `max_retry_after=None`, then
    `run = locks.NdlRun(lock_conn, "load:isbn" | "load:authority", options)` and
    `run.ensure()` before any data is read (options `{"limit": args.limit}` /
    `{"limit": args.limit, "all": args.all}`), then the `Progress`, then
    `client.gate = locks.Gate(lock_conn, run, progress=prog)`. On the way out,
    in a `finally`: `client.gate.close(<ended_by>)` and
    `run.end(locks.how_ended(client, exc))`, `ended_by` being `done`,
    `interrupted` or `error`. Exit statuses unchanged (0, 1, 3, 130).
- [ ] **Step 1: Write the failing tests.**
  - `test_ndl.py::test_isbn_takes_turns_per_search` →
    `test_long_search_is_split_between_turns`: series A's search spans four
    pages (`totalResults` 700), series B one page; the worker (a `Gate` as
    `discover`) queues during A's first page. Assert the event order
    `sleep 30, A p1, A p2, A p3, worker-granted, worker-released, sleep 30, A p4, B p1`;
    A's 体現形 is decided from all four pages (its ISBN, present only on page 4,
    is set); the progress output says `volumes`.
  - `test_authority.py::test_authority_yields_between_people` →
    `test_authority_yields_within_a_person`: 山田 has five ISBNs, 深沢 one; the
    worker queues during 山田's first request. Assert
    `events == [i1, i2, i3, "worker-granted", "worker-released", i4, i5, i6]`;
    山田's 典拠ID is set once all five replies arrived; exactly one
    `took the NDL lock after` line and no `released` line; at least two progress
    lines with the waiting suffix (interval 0.05 s); for the loader's run,
    `ndl_run_status` gives `turns 2`, `waited > 0`, `held > 0`.
  - `test_interrupt_writes_the_report`: instead of patching `Client.get`,
    深沢's request is answered 429, and the gate's sleep raises
    `KeyboardInterrupt` when asked to sleep the pause (the test patches
    `locks.time.sleep`; `Gate` resolves `time.sleep` at call time when its
    `sleep` is None), so the run stops inside the shared wait, holding the lock.
    Besides the existing assertions: `ndl_run_end.how = 'interrupted'`; its
    turns are `429` (1 request) then `interrupted` (0 requests); a fresh
    connection can `try_lock` `ndl` and the run's key.
- [ ] **Step 2: Run to verify they fail.**
      `uv run --locked pytest tests/load/test_ndl.py tests/load/test_authority.py -k "split or yields or interrupt" -v`
      Expected: FAIL.
- [ ] **Step 3: Implement** the Produces block. `deploy/README.md` step 11: both
      loaders take turns of at most three successful requests with every other
      NDL client, in the order they waited, and may stop inside a 個人
      or a search; one INFO line when a take followed a wait; a refusal makes
      every client wait, and the progress line says until when; read the runs
      with `SELECT * FROM ndl_run_status ORDER BY started_at DESC LIMIT 5;` and
      the queue with `SELECT * FROM ndl_lock_queue;`.
- [ ] **Step 4: Run to verify they pass.**
      `uv run --locked pytest tests/load -v` Expected: PASS, including
      `test_second_run_exits_while_one_is_in_progress`,
      `test_lock_is_released_when_the_run_ends` and the `test_cli.py`
      lock-connection failure tests.
- [ ] **Step 5: Commit**
      `feat(load): load:isbn and load:authority send in turns (#237)`.

### Task 6: The worker's daily run sends in turns

**Files:**

- Modify: `scripts/discover/__main__.py` (`run_discover`; `take_ndl_lock` goes),
  `scripts/discover/harvest.py` (`_Walk.window`), `scripts/discover/runner.py`
  (`summarize`: the stop lines), `CLAUDE.md` § Deployment and `Last verified`,
  `deploy/README.md` step 12
- Test: `tests/discover/test_runner.py`, `tests/discover/test_harvest.py`

**Interfaces:**

- Consumes: Tasks 3–4; `gate_client`, `ScriptedSession`, `wait_for_waiters`
  (Task 4).
- Produces:
  - `run_discover`:
    `client = ndl.Client(requests.Session(), budget=args.budget)`; after the
    connections open,
    `run = NdlRun(lock_conn, "discover", {"budget": args.budget})`,
    `run.ensure()`,
    `client.gate = Gate(lock_conn, run, wait=WAIT, progress=PrintWaits("discover"))`.
    `gate.take(client)`; on `LockWaitExpired` the first-turn report line and
    nothing else runs. Then `runner.run`; then `gate.close(...)`,
    `run.end(how_ended(client, exc))`.
  - `runner.summarize` adds, from `client.stopped`, the later-turn
    `ndl-lock-held` line or the `request-failed` NDL-wait line (Global
    Constraints), with `<n> = client.requests_made`.
  - `_Walk.window`: the first fetch through the last `resumptionToken` page runs
    inside `self.client.whole()`; for an oversized window the context is left
    before the halves recurse (`contextlib.ExitStack`).
- [ ] **Step 1: Write the failing tests** (docker).
  - `test_lock_held_skips_the_run` → `test_turn_waits_expire`, two runs with
    `cli.WAIT = 1.0`: (1) another session holds `ndl` from the start: CSV kinds
    `["ndl-lock-held"]` with `nothing was requested`, no request sent, exit 0,
    `ndl_run_end.how = 'lock-wait-expired'`; (2) during the ninth request
    another connection queues for `ndl` (granted when the worker's third turn
    ends) and holds it: exactly nine requests sent (the scenario's ten, at a
    turn boundary), the CSV detail contains
    `for a turn at the NDL lock after 9 requests; no further requests`, exit 0.
  - `test_run_holds_the_lock_and_spaces_its_first_request` →
    `test_run_alone_takes_turns_and_keeps_its_pace`: seven `ok` requests, nobody
    else: three `ndl_turn` rows (`quota`, `quota`, `done`); every request starts
    at least 30 s after the previous one ended or after the take (`Timeline`);
    every request's `ndl` holder is a `discovery_worker` backend; afterwards
    `ndl` and the run key are free.
  - `test_worker_and_loader_alternate` (new): `cli.main(["run", ...])` in a
    thread with a scripted session, and a `load:authority` client from
    `gate_client` in another, each with nine `ok` requests, fenced as in
    `test_turns_alternate_in_queue_order`: the request names alternate in blocks
    of three, and no turn row of either has `replies > 3`.
  - `test_long_named_wait_stops_the_run` (new): the run's second request gets
    `Reply(429, headers={"Retry-After": "7200"})`: two requests sent, the CSV
    has the NDL-wait `request-failed` line, exit 0,
    `ndl_run_end.how = 'ndl-wait-too-long'`, `ndl_pause.not_before` at least
    7200 s after the refusal; then a loader client (`max_retry_after=None`)
    sends one request only after a fake sleep of at least 7195 s.
  - `test_harvest.py::test_harvest_list_is_one_turn` (new): a window whose list
    has four pages (three `resumptionToken`s, from the existing fixtures), with
    a loader queued from the first page: all four pages come before the loader's
    first request, and the worker's first turn row has
    `requests 4, replies 4, ended_by 'quota'`.
- [ ] **Step 2: Run to verify they fail.**
      `uv run --locked pytest tests/discover/test_runner.py tests/discover/test_harvest.py -v`
      Expected: FAIL.
- [ ] **Step 3: Implement** the Produces block. Remove the
      `took/released the     NDL lock` prints and the module docstring's "waits
      up to WAIT seconds for a loader's unit in flight". `CLAUDE.md` §
      Deployment: every NDL client (the worker's daily run and add tick,
      `load:isbn`, `load:authority`) takes turns of at most three successful
      requests at the NDL lock, in the order they waited, and honours one shared
      wait after a refusal (ADR-012); `ndl_run_status` and `ndl_lock_queue` show
      runs and the queue. `deploy/README.md` step 12: a daily run takes about
      twice as long while a loader runs, and its report says when it stopped for
      a wait.
- [ ] **Step 4: Run to verify they pass.**
      `uv run --locked pytest tests/discover -v` Expected: PASS, including
      `test_ndl_down_exits_zero_with_report`,
      `test_report_written_when_database_fails` and the login-failure tests.
- [ ] **Step 5: Commit** `feat(discover): the daily run sends in turns (#237)`.

### Task 7: The add tick sends in turns (fixes #247)

**Files:**

- Modify: `scripts/discover/adds.py` (`LOCK_TIMEOUT = 300`, `process`, `settle`,
  `NdlCooldown`), `scripts/discover/__main__.py` (`run_adds`, `adds_client`),
  `deploy/README.md` step 15
- Test: `tests/discover/test_adds.py`, `tests/discover/test_adds_command.py`

**Interfaces:**

- Consumes: Tasks 3–4.
- Produces:
  - `adds.process(conn, client, report, limit=LIMIT) -> dict[str, int]`: no lock
    code; the client's gate takes a turn at the first request. After the first
    `stopped` outcome, later adds that need a request are counted `stopped`
    without one (they stay queued) and the rest still settle
    (`settle(..., offline=True)`). When `client.stopped` is a `LockWaitExpired`,
    one `ndl-lock-held` line (Global Constraints) and
    `adds: NDL lock held; adds that need NDL stay queued` on stdout.
  - `adds.NdlCooldown(clock=time.monotonic)`: only the `COOLDOWN` steps after a
    tick whose requests all failed; the `Retry-After` part and `now` go.
  - `run_adds`: inside the `try`, `with lock_connect(dsn) as lock_conn:` builds
    `run = NdlRun(lock_conn, "adds", {"limit": args.limit, "budget": budget})`
    (not ensured), the client (`make_client(budget)`,
    `max_retry_after = adds.LOCK_TIMEOUT`) and
    `Gate(lock_conn, run, wait=adds.LOCK_TIMEOUT, progress=PrintWaits("adds"))`;
    `process`, then `gate.close`, `run.end` (a no-op if no take),
    `cooldown.record(client)`.
- [ ] **Step 1: Write the failing tests.**
  - `test_adds.py::test_adds_skips_when_lock_held` →
    `test_adds_lock_wait_leaves_ndl_adds_queued` (docker): `LOCK_TIMEOUT`
    patched to 1, another session holds `ndl`; adds: ONESHOT (needs NDL), then a
    title-only add. Result `{"stopped": 1, "title_only": 1}`; the ONESHOT add is
    still `queued`; report kinds `[NDL_LOCK_HELD, ADD_KEPT]`; no request.
  - `test_adds_no_reply_stays_queued`: add a title-only add after the ONESHOT
    one; it settles `title_only` (#237 comment, point 2).
  - `test_adds_command.py::test_ndl_refusals_are_remembered_across_ticks` →
    `test_failed_ticks_cool_down`: keeps the 15 min → 1 h → reset assertions,
    drops the Retry-After ones.
  - `test_adds_command.py::test_client_failure_closes_the_lock_connection` (new,
    no docker, #247): `make_client` raises `RuntimeError`; the lock connection
    the world opened is closed, and `run_adds` raises.
- [ ] **Step 2: Run to verify they fail.**
      `uv run --locked pytest tests/discover/test_adds.py tests/discover/test_adds_command.py -v`
      Expected: FAIL.
- [ ] **Step 3: Implement** the Produces block. `deploy/README.md` step 15: the
      tick waits up to 5 min for a turn; while NDL is unavailable it still
      settles adds that need no lookup.
- [ ] **Step 4: Run to verify they pass.**
      `uv run --locked pytest tests/discover -v` Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(discover): the add tick sends in turns (#237, fixes #247)`.

### Task 8: `load:authority` keeps replies and resumes

**Files:**

- Modify: `scripts/load/authority.py` (`_Lookup`, `run`)
- Test: `tests/load/test_authority.py`

**Interfaces:**

- Consumes: Task 2's tables.
- Produces:
  - `authority.store_reply(conn, isbn: str, books: list[list[Agent]]) -> None`:
    one committed transaction, retried on 40001: delete the ISBN's creators,
    upsert `authority_reply` (`fetched_at = now()`,
    `record_count = len(books)`), insert one creator row per agent (`record_no`,
    `position` in reply order).
  - `authority.kept_replies(conn, isbns: list[str], within: timedelta = ndl.RETRY_AFTER) -> dict[str, list[list[Agent]]]`:
    the fresh replies rebuilt in order, records without creators as `[]`.
  - `_Lookup(client, conn, *, use_kept: bool)`: `get(isbn)` answers from the
    run's cache, then (when `use_kept`) a kept reply, then a request; a read
    reply is stored before it is returned. `authority.run` passes
    `use_kept=not all_people`.
  - A failed 個人: `record_attempt(..., "failed", looked)` as today, review
    detail
    `NDL lookup failed with <a> of <n> ISBNs answered; left for the next run` (a
    = ISBNs with a reply, kept or new; n = all the 個人's ISBNs); `failed` is
    now counted for a gave-up 個人 too.
- [ ] **Step 1: Write the failing tests** (docker).
  - `test_failed_lookup_resumes_from_kept_replies`: 山田 has four ISBNs; i4's
    record names 山田 with a different 典拠ID; 吉田 is credited on i1 only. Run
    1 (`backoff=()`, `give_up_after=5`): i1, i2 answered, i3 503 → review detail
    `NDL lookup failed with 2 of 4 ISBNs answered; left for the next run`;
    `authority_person_progress` gives 山田 `(4, 2)`. Run 2: requests are exactly
    `[i3, i4]` (吉田 asks nothing: i1 is kept); 山田's 典拠ID stays NULL; the
    review line equals the one `authority.decide` gives for the same four
    replies in one run, and names both IDs with their ISBNs. Run 3 (only 吉田's
    attempt aged past 30 days, so only 吉田 is due): no request, no `ndl_turn`
    row for the run, and `holder_pid(obs, NDL)` is never the run's lock pid.
  - `test_kept_reply_age_and_all`: 深沢's one ISBN has a kept reply; aged to 31
    days (`UPDATE authority_reply SET fetched_at = now() - interval '31 days'`)
    it is requested again and the row's `fetched_at` is today; with a kept reply
    from yesterday and `all_people=True`, it is requested again.
  - `test_reply_store_round_trips_empty_records`: `store_reply` of `[]`, of
    `[[]]` and of `[[a, b], [], [c]]` comes back equal from `kept_replies`.
  - `test_interrupt_writes_the_report`'s world becomes: 山田 with no book, 吉田
    with one ISBN (answered, set), 深沢 with five ISBNs, the third answered 429
    (the Task 5 interrupt in the pause); the next run (`authority.run` with an
    `ok` session) requests exactly 深沢's last three ISBNs; before it, the
    progress view gives 深沢
    `(5, 2)`.
- [ ] **Step 2: Run to verify they fail.**
      `uv run --locked pytest tests/load/test_authority.py -k "kept or resumes or round_trips or interrupt" -v`
      Expected: FAIL.
- [ ] **Step 3: Implement** the Produces block; update the module and `run`
      docstrings (replies kept 30 days, ADR-009 §6 unchanged).
- [ ] **Step 4: Run to verify they pass.**
      `uv run --locked pytest tests/load/test_authority.py -v` Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(load): load:authority keeps NDL replies and resumes a failed person (#237)`.

### Task 9: The authority run record and the summary by outcome (fixes #187)

**Files:**

- Modify: `scripts/load/authority.py`, `scripts/load/__main__.py`
  (`run_authority`), `deploy/README.md` step 11 (the summary and the queries)
- Test: `tests/load/test_authority.py`

**Interfaces:**

- Consumes: Tasks 2, 5, 8.
- Produces:
  - `authority.start_run(conn, run_id: int) -> None` inserts `authority_run`.
  - `authority.run(..., run_id: int | None = None)`: with a `run_id`, sets
    `people_found` after reading the people, and in each 個人's transaction (the
    decision, or its `no-isbn`/`failed` attempt; a small one for a skipped 個人)
    adds one to its counters: `people_looked_up` and one of `people_set` (and
    `people_set_with_differences` when lines were listed), `people_review`,
    `people_no_isbn`, `people_failed`; `review_lines` by the lines added. An
    interrupted 個人 counts nothing. The old summary `print` goes.
  - `authority.summary(conn, run_id: int) -> str`: the summary line (Global
    Constraints) from `authority_run`.
  - `run_authority`: `start_run` right after `run.ensure()`; prints
    `authority.summary(...)` after the report lines, on a normal end and on an
    interrupt.
- [ ] **Step 1: Write the failing tests** (docker).
  - `test_run_record_while_running`: four 個人, one ISBN each: the first set,
    the next two to review, the fourth's ISBN answered 429, 429, timeout, 200
    (`backoff=(0, 0, 0)`, a gate on a fake sleep). In the session's first call
    for the fourth ISBN: `authority_run` shows
    `people_looked_up 3, people_set 1, people_review 2`, `ndl_run_status` has no
    `ended_at` and `requests 3` (the first turn, ended `quota`). After the run:
    `refused_429 2`, `no_reply 1`, and `requests 7` (3 + 4).
  - `test_summary_counts` (rewrite, through `cli.main(["authority"])`): two set
    (one with a name difference), one review, one without an ISBN; stdout has
    `authority: 4 people looked up: 2 set (1 with differences), 1 for review, 1 without an ISBN, 0 failed; 0 skipped (looked up recently); 3 review lines`
    (the set with a difference, the review and the no-ISBN 個人 each add a
    line).
  - `test_interrupt_writes_the_report`: stdout also has
    `authority: 2 people looked up: 1 set (0 with differences), 0 for review, 1 without an ISBN, 0 failed;`
    and `authority_run.people_looked_up = 2`.
  - The owner's and the worker's access are pinned in Task 2's pgTAP.
- [ ] **Step 2: Run to verify they fail.**
      `uv run --locked pytest tests/load/test_authority.py -k "record or summary or interrupt" -v`
      Expected: FAIL.
- [ ] **Step 3: Implement** the Produces block. `deploy/README.md` step 11: the
      summary line, printed also on Ctrl-C, and the progress queries:
      `SELECT r.*, a.* FROM ndl_run_status r JOIN authority_run a ON a.run_id = r.id ORDER BY r.started_at DESC LIMIT 1;`
      and
      `SELECT * FROM authority_person_progress WHERE answered < isbns ORDER BY 1;`.
- [ ] **Step 4: Run to verify they pass.**
      `uv run --locked pytest tests/load -v` Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(load): record load:authority runs; summary by outcome (#237, fixes #187)`.

### Task 10: Stack test

**Files:**

- Modify: `tests/deploy/test_stack.py` (`test_worker_starts`)

- [ ] **Step 1: Add the assertion.** In `test_worker_starts`, run the worker
      container's Python as `discovery_worker` (the container's own DSN) on a
      script passed on stdin that, in one transaction it rolls back, inserts a
      `discover` `ndl_run` row (`RETURNING id`), its `ndl_turn` and
      `ndl_run_end`, updates `ndl_pause`, reads `ndl_run_status` for the id, and
      prints `ok <state>`. Assert the output is `ok finished`.
- [ ] **Step 2: Run it.** `orb start`, then `mise run check:stack` Expected:
      PASS (minutes). On failure, read the worker's grants first.
- [ ] **Step 3: Commit**
      `test(deploy): the worker can write its NDL records in the stack (#237)`.

### Task 11: Verify, review, PR

**Files:** `openspec/changes/take-ndl-turns-and-resume-lookups/tasks.md` (ticks
only).

- [ ] **Step 1: Full checks.** `uv run --locked pytest` (PASS),
      `mise run db:test` (PASS), `mise run check` (exit 0),
      `mise exec -- openspec validate take-ndl-turns-and-resume-lookups --strict`
      (valid).
- [ ] **Step 2: Durations.**
      `uv run --locked pytest --durations=15 tests/load tests/discover`
      Expected: no test over 10 s that was not over 10 s on main (Review Focus
      5).
- [ ] **Step 3: Scenario map.** Every row below names a passing test; put the
      table in the completion report.
- [ ] **Step 4: Whole-branch review** (`superpowers:requesting-code-review`) on
      a snapshot of the branch (`git archive <sha> | tar -x -C <scratch>`); fix
      findings, rerun Step 1.
- [ ] **Step 5: Gate 4.** Stop for the owner. After approval, and only when the
      owner asks: rebase onto `main@origin`, bookmark
      `rei/take-ndl-turns-and-resume-lookups`, `jj git push`, PR with
      `Part of #237`, `Fixes #187`, `Fixes #247` in the body (never a closing
      word next to #62, #75, #154, #199), watch CI including `stack`,
      squash-merge with `--subject` and `--body-file`, then check #187 and #247
      are closed.

### Task 12: OWNER: deploy

The schema first, then the worker image. Old and new clients exclude each other
during the switch (design D13). Every command is one line; the Mac ones need
`mise run deploy:tunnel` running in another terminal, outside the worker's 03:30
JST window.

- [ ] **Step 1: Mac, dry run:**
      `env MIGRATE_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run deploy:migrate -- --dry-run`
      Expected: the two new migrations listed, nothing applied.
- [ ] **Step 2: Mac, apply:**
      `env MIGRATE_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run deploy:migrate`
- [ ] **Step 3: Mac:** `mise run deploy:sync`
- [ ] **Step 4: OWNER, on euterpe:**
      `cd /volume1/docker/manga-megami && sudo /usr/local/bin/docker compose build worker`
      then
      `cd /volume1/docker/manga-megami && sudo /usr/local/bin/docker compose up -d worker`
      then
      `cd /volume1/docker/manga-megami && sudo /usr/local/bin/docker compose logs --tail 20 worker`
      Expected: `schedule: next run <date>T03:30:00+09:00`.
- [ ] **Step 5: OWNER, the live check** (sends NDL requests; the owner's run): a
      `load:authority` run that crosses the worker's next window, e.g.
      `caffeinate -i env LOAD_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run load:authority`.
      Expected, read-only, during or after the window:
      `env PGPASSWORD="$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)" PGOPTIONS='-c default_transaction_read_only=on' psql "postgresql://postgres@127.0.0.1:15432/postgres" -c "SELECT client, taken_at, requests, ended_by FROM ndl_turn JOIN ndl_run ON ndl_run.id = run_id WHERE taken_at > now() - interval '3 hours' ORDER BY taken_at"`
      shows `discover` and `load:authority` turns alternating, no
      `load:authority` turn with more than four requests (three answered, and a
      refused one that ended it; a `discover` turn holding a whole harvest list
      may have more); a 個人 that failed before (e.g. 個人 195) has `answered`
      rising in `authority_person_progress`; the worker's report for that run
      has a `summary` line.

## Scenario → test map

| Spec delta                 | Scenario                                                 | Test                                                                                                                                            |
| -------------------------- | -------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| ingestion/discovery        | Turns are recorded                                       | `tests/load/test_locks.py::test_turn_records_and_views`                                                                                         |
| ingestion/discovery        | A refusal is recorded by kind                            | `tests/load/test_locks.py::test_refusal_ends_the_turn_and_pauses_all`                                                                           |
| ingestion/discovery        | The holder and the waiters can be read                   | `tests/load/test_locks.py::test_turn_records_and_views`                                                                                         |
| ingestion/discovery        | A dead run is told from a live one                       | `tests/load/test_locks.py::test_turn_records_and_views`; `supabase/tests/330_ndl_turns.test.sql`                                                |
| ingestion/discovery        | The records are read-only to the owner                   | `supabase/tests/330_ndl_turns.test.sql`                                                                                                         |
| ingestion/discovery        | Requests are spaced                                      | `tests/load/test_ndl.py::test_requests_start_30s_after_previous_ended` (existing)                                                               |
| ingestion/discovery        | A named wait is honoured                                 | `tests/load/test_ndl.py::test_retry_after_seconds_longer_than_backoff_wins`                                                                     |
| ingestion/discovery        | A refusal pauses every client                            | `tests/load/test_locks.py::test_refusal_ends_the_turn_and_pauses_all`                                                                           |
| ingestion/discovery        | Refusals in a row lengthen the wait                      | `tests/load/test_locks.py::test_refusal_ends_the_turn_and_pauses_all`                                                                           |
| ingestion/discovery        | A long named wait ends the run's requests                | `tests/discover/test_runner.py::test_long_named_wait_stops_the_run`                                                                             |
| ingestion/discovery        | Repeated failure ends the requests                       | `tests/discover/test_runner.py::test_ndl_down_exits_zero_with_report` (existing)                                                                |
| ingestion/discovery        | The worker and a loader alternate                        | `tests/discover/test_runner.py::test_worker_and_loader_alternate`; `tests/load/test_locks.py::test_turns_alternate_in_queue_order`              |
| ingestion/discovery        | A loader cannot start while the worker holds the lock    | `tests/load/test_locks.py::test_ndl_lock_queue` (phases A–C); `tests/load/test_ndl.py::test_long_search_is_split_between_turns`                 |
| ingestion/discovery        | The worker waits for the unit in flight, then goes first | `tests/load/test_authority.py::test_authority_yields_within_a_person`                                                                           |
| ingestion/discovery        | A client that ends its turn goes behind the waiters      | `tests/load/test_locks.py::test_turns_alternate_in_queue_order`                                                                                 |
| ingestion/discovery        | A failed request ends the turn                           | `tests/load/test_locks.py::test_refusal_ends_the_turn_and_pauses_all`                                                                           |
| ingestion/discovery        | A client alone keeps its pace                            | `tests/discover/test_runner.py::test_run_alone_takes_turns_and_keeps_its_pace`                                                                  |
| ingestion/discovery        | A harvest list is not split                              | `tests/discover/test_harvest.py::test_harvest_list_is_one_turn`                                                                                 |
| ingestion/discovery        | Spacing holds across the hand-off                        | `tests/discover/test_runner.py::test_run_alone_takes_turns_and_keeps_its_pace`; `tests/load/test_locks.py::test_turns_alternate_in_queue_order` |
| ingestion/discovery        | A lock held too long skips the day's run                 | `tests/discover/test_runner.py::test_turn_waits_expire` (run 1)                                                                                 |
| ingestion/discovery        | A later turn that does not come ends the run's requests  | `tests/discover/test_runner.py::test_turn_waits_expire` (run 2)                                                                                 |
| ingestion/discovery        | A crashed holder frees the lock                          | `tests/load/test_locks.py::test_ndl_lock_queue` (phase D)                                                                                       |
| ingestion/airtable-loaders | A failed lookup resumes where it stopped                 | `tests/load/test_authority.py::test_failed_lookup_resumes_from_kept_replies`                                                                    |
| ingestion/airtable-loaders | An interrupted run keeps its replies                     | `tests/load/test_authority.py::test_interrupt_writes_the_report`                                                                                |
| ingestion/airtable-loaders | People who share a book share its request                | `tests/load/test_authority.py::test_failed_lookup_resumes_from_kept_replies` (吉田)                                                             |
| ingestion/airtable-loaders | An old reply is requested again                          | `tests/load/test_authority.py::test_kept_reply_age_and_all`                                                                                     |
| ingestion/airtable-loaders | Kept replies give the same decision                      | `tests/load/test_authority.py::test_failed_lookup_resumes_from_kept_replies`                                                                    |
| ingestion/airtable-loaders | The option ignores kept replies                          | `tests/load/test_authority.py::test_kept_reply_age_and_all`                                                                                     |
| ingestion/airtable-loaders | A failed lookup reports its progress                     | `tests/load/test_authority.py::test_failed_lookup_resumes_from_kept_replies`                                                                    |
| ingestion/airtable-loaders | A run in progress can be read                            | `tests/load/test_authority.py::test_run_record_while_running`                                                                                   |
| ingestion/airtable-loaders | Refusals are counted by kind                             | `tests/load/test_authority.py::test_run_record_while_running`                                                                                   |
| ingestion/airtable-loaders | Turns at the lock are counted                            | `tests/load/test_authority.py::test_authority_yields_within_a_person`                                                                           |
| ingestion/airtable-loaders | An interrupted run is recorded and summarized            | `tests/load/test_authority.py::test_interrupt_writes_the_report`                                                                                |
| ingestion/airtable-loaders | The summary counts people, not review lines              | `tests/load/test_authority.py::test_summary_counts`                                                                                             |
| ingestion/airtable-loaders | Per-person progress can be read                          | `supabase/tests/331_authority_replies.test.sql`; `tests/load/test_authority.py::test_interrupt_writes_the_report`                               |
| ingestion/airtable-loaders | The owner reads the records but cannot change them       | `supabase/tests/331_authority_replies.test.sql`                                                                                                 |
| ingestion/airtable-loaders | An authority lookup yields within a person               | `tests/load/test_authority.py::test_authority_yields_within_a_person`                                                                           |
| ingestion/airtable-loaders | A kept reply takes no turn                               | `tests/load/test_authority.py::test_failed_lookup_resumes_from_kept_replies` (run 3)                                                            |
| ingestion/airtable-loaders | A long search is split between turns                     | `tests/load/test_ndl.py::test_long_search_is_split_between_turns`                                                                               |
| ingestion/airtable-loaders | The wait is shown and logged once                        | `tests/load/test_authority.py::test_authority_yields_within_a_person`; `tests/load/test_progress.py::test_wait_pause_and_take_are_shown`        |
| ingestion/airtable-loaders | A loader resumes after the worker                        | `tests/load/test_ndl.py::test_long_search_is_split_between_turns`                                                                               |
| ingestion/airtable-loaders | A loader's first request is spaced from its first take   | `tests/load/test_ndl.py::test_long_search_is_split_between_turns`                                                                               |
| ingestion/airtable-loaders | Two loaders take turns                                   | `tests/load/test_locks.py::test_turns_alternate_in_queue_order` (B `load:isbn`, C `load:authority`)                                             |
| ingestion/airtable-loaders | A second authority run still exits                       | `tests/load/test_authority.py::test_second_run_exits_while_one_is_in_progress` (existing)                                                       |

## Merge order and conflicts

`authority-lookup-attempts` (#62) archives first (Gate 1 decision 1; Task 1 Step
0); its archive touches only `openspec/`. `shopping-pwa` (#83) is merged and not
yet archived; its archive touches only `openspec/` too, and its add-tick
requirement already reads "taking its turn through the NDL lock". No other open
change edits `locks.py`, `ndl.py`, `authority.py`, `progress.py`,
`scripts/discover/` or the migrations. If a migration lands on main first, take
the next timestamps after it and rerun `mise run db:dump`. Rebase with
`jj git fetch && jj rebase -b @ -d main@origin`, then
`uv run --locked pytest tests/load tests/discover` and `mise run check`.
