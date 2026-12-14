# ndl-lock Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** The discovery worker, `load:isbn` and `load:authority` coordinate
their NDL requests through one Postgres advisory lock, so a days-long loader run
can cross the worker's 03:30 JST window.

**Architecture:** All lock code lives in `scripts/load/locks.py`: a separate
autocommit lock connection per client, a blocking take with an optional server
side timeout, and `Turns`, the loaders' per-unit gate over the keys
`ndl:loaders` then `ndl`. The worker takes `ndl` once per run (waiting at most
an hour, then skipping with a report line); loaders take a turn per 個人 or per
search. Every first take in a run, and every take that waited, resets the
client's spacing so the next request starts 30 s later.

**Tech Stack:** Python 3.14, psycopg 3, PostgreSQL 17 advisory locks, pytest
(docker tests on `migrated_db`).

**Spec:** `openspec/changes/ndl-lock/proposal.md`, the spec deltas
`openspec/changes/ndl-lock/specs/ingestion/discovery/spec.md` and
`openspec/changes/ndl-lock/specs/ingestion/airtable-loaders/spec.md`, and
`openspec/changes/ndl-lock/design.md` (D1–D9, Gate 2 approved 2026-12-13). The
spec deltas are the authority.

## Global Constraints

- Lock keys: `hashtextextended('ndl', 0)` (`locks.NDL = "ndl"`) and
  `hashtextextended('ndl:loaders', 0)` (`locks.NDL_LOADERS = "ndl:loaders"`).
  The #193 key `load:authority` is unchanged and separate.
- Session-level advisory locks only, on a lock connection separate from the data
  connection (D2). The lock connection writes nothing.
- Request spacing stays 30 s (`ndl.Client.min_interval`). Back-off, budget (90)
  and the worker's schedule are unchanged.
- Worker wait: `WAIT = 3600.0` seconds, a module constant in
  `scripts/discover/__main__.py`. Loaders: no limit.
- Exact text:
  - worker stdout: `discover: waiting for the NDL lock (up to 60 min)`
  - worker report: kind `ndl-lock-held` (`Kind.NDL_LOCK_HELD`), source
    `discover`, detail
    `the NDL lock was held for 60 min by another NDL client; nothing was requested`
  - loader INFO line:
    `<stamp> INFO <name>: waiting for the NDL lock (another NDL client holds it or is waiting for it)`
  - progress suffix while waiting:
    `; waiting for the NDL lock since <HH:MM>Z (<n> min)`
  - progress unit nouns: `people` (`load:authority`), `volumes` (`load:isbn`).
- No NDL or Airtable request and nothing sent to euterpe during implementation:
  every test uses fake sessions or fake clients. Never read `.env`.
- jj only (`jj commit`), in `/Users/ogd/projects/manga-db-workspaces/ndl-lock`;
  never push without the owner's OK.
- Test helpers are imported as `from tests.load.<module> import …` (#214).
- No schema change, no migration.

## Adjustments after rebasing onto main (33abb4e)

- **#215 is merged** (`run_authority` catches `KeyboardInterrupt`, turns SIGTERM
  into it, rolls back, writes the report, exits 130). The design fits it as
  written (D8). Concretely: the lock connection is opened **after** the #193
  `try_lock(conn, locks.AUTHORITY)` succeeds, so a refused second run still
  opens nothing more and exits 3; and it joins the existing
  `with (conn, progress.Progress(...))` tuple, so the Ctrl-C, SIGTERM and
  `psycopg.Error` paths all close it. A Ctrl-C during a lock wait raises inside
  `authority.run` (in `Turns.__call__`), where the existing
  `except KeyboardInterrupt` already catches it.
- **Test placement.** D9 names `tests/load/test_isbn.py` for the `load:isbn`
  test, but that file covers `isbn.py` (ISBN normalization). `ndl.run`'s tests
  live in `tests/load/test_ndl.py`, with the `Timeline` and `FakeSession` fakes
  this test needs, so it goes there.
- **`locks.lock` always sets both timeouts.** D3 sets `lock_timeout` only when a
  timeout is given. The plan runs every take in one transaction that sets
  `lock_timeout` (the timeout, or `0`) and `statement_timeout` to `0`, so a role
  default can never cut a loader's unbounded wait.

## Review Focus

1. **Ctrl-C or SIGTERM while `load:authority` waits for a turn:** it exits 130
   with its report, and both keys are free afterwards. Pinned by an assertion
   added to `test_interrupt_writes_the_report` (Task 4) and the probe-9 phase of
   `test_ndl_lock_queue` (Task 1).
2. **The lock connection fails to open** (the tunnel drops between the two
   connects): `load:isbn` prints `cannot connect …`, exits 1 and sends nothing.
   Pinned by `test_isbn_lock_connection_failure_exits_1` (Task 3). The worker
   reuses its tested connect-failure path (Task 5).
3. **A 個人 who sends nothing takes no turn** (all ISBNs already fetched this
   run, skipped as recent, or no ISBN): otherwise each such person costs a 30 s
   wait. Pinned by a third person in `test_authority_yields_between_people`
   (Task 4).
4. **The worker's hold ends with each run, not with the process** (under
   `schedule` the process never exits). Pinned by the final `try_lock` in
   `test_run_holds_the_lock_and_spaces_its_first_request` (Task 5).
5. **Existing tests start sleeping 30 s for real:** `space_from_now` on a
   `Client` built with the real `time.sleep`. Existing CLI tests patch
   `Client.get` or the client, but the verify task checks
   `pytest --durations=15` shows no test over 10 s that wasn't there before
   (Task 6).

---

### Task 1: Lock primitives and `Turns` (`locks.py`)

**Files:**

- Modify: `scripts/load/locks.py`
- Create: `tests/load/test_locks.py`

**Interfaces:**

- Consumes: `locks.try_lock(conn, name) -> bool` (exists).
- Produces:
  - `NDL = "ndl"`, `NDL_LOADERS = "ndl:loaders"`.
  - `connect(dsn: str) -> psycopg.Connection`: `autocommit=True`, then
    `SET default_transaction_isolation = 'read committed'`.
  - `lock(conn, name: str, timeout: float | None = None) -> bool`: one
    transaction (`with conn.transaction():`) that runs
    `SELECT set_config('lock_timeout', %s, true), set_config('statement_timeout', '0', true)`
    (`f"{round(timeout * 1000)}ms"`, or `'0'` when None), then
    `SELECT pg_advisory_lock(hashtextextended(%s, 0))`. Returns False on
    `psycopg.errors.LockNotAvailable`; True otherwise. `KeyboardInterrupt`
    propagates.
  - `unlock(conn, name: str) -> bool`: `pg_advisory_unlock`.
  - `class Turns(conn, client, progress=None)`: `client` needs only
    `space_from_now()`; `progress` needs `begin_wait()` and `end_wait()`.
    `with turns():` enters one unit (`__call__` is a
    `contextlib.contextmanager`). Entry, for each key in `(NDL_LOADERS, NDL)`:
    `try_lock`; on failure call `progress.begin_wait()` the first time in this
    entry, then `lock(conn, key)` with no timeout. After both:
    `progress.end_wait()` if it waited; `client.space_from_now()` if it waited
    or this is the first entry of this `Turns`. Exit, in a `finally`:
    `unlock(NDL)`, then `unlock(NDL_LOADERS)`.
  - Test helpers in `tests/load/test_locks.py`, used by Tasks 3–5:
    `holder_pid(observer, name) -> int | None` (the pid holding the key, from
    `pg_locks` with `locktype = 'advisory'`, `objsubid = 1`, `granted`, and
    `classid`/`objid` the high and low 32 bits of `hashtextextended(name, 0)`)
    and `wait_for_waiters(observer, n, timeout=5.0)` (polls until `n` advisory
    rows are `NOT granted`; fails the test on timeout).

- [ ] **Step 1: Write the failing tests** (both `@pytest.mark.docker`). The
      worker side connects as `discovery_worker` through
      `tests.discover.test_create.worker_dsn` (pins probe 6). Fakes: a `Spacer`
      client counting `space_from_now` calls.

  `test_ndl_lock_queue(migrated_db)`, one world, phases in order:
  - A: holder `H` (postgres) takes `ndl`; worker `W`'s
    `lock(W, NDL, timeout=0.5)` returns False in about 0.5 s. `W` then queues
    with `lock(W, NDL)` in a thread; `wait_for_waiters(obs, 1)`. A `Turns` on a
    third lock connection enters in another thread; after 0.3 s its body has not
    run, and `wait_for_waiters(obs, 2)`.
  - B: `unlock(H, NDL)`; `W`'s thread returns within 1 s;
    `try_lock(H, NDL) is False`; the `Turns` body still has not run.
  - C: `unlock(W, NDL)`; the `Turns` body runs within 1 s, and
    `Spacer.spaced == 1` (first entry); the thread exits and both keys are free
    (`holder_pid` is None).
  - D: `X` takes `ndl`; a fresh worker connection runs `lock(…, timeout=5)` in a
    thread; `wait_for_waiters(obs, 1)`; `X.close()` without unlocking; the
    thread's result is True within 1 s.
  - E: with `ndl` held by another session, a `SIGALRM` handler that raises
    `KeyboardInterrupt` is armed with `signal.setitimer(ITIMER_REAL, 0.3)`;
    `pytest.raises(KeyboardInterrupt)` around `lock(Y, NDL)`. Then no advisory
    row is `NOT granted`, and `Y.execute("SELECT 1")` answers. Restore the
    handler and timer in a `finally`.

  `test_loaders_alternate(migrated_db)`: two `Turns`, each on its own lock
  connection with its own `Spacer`. Two threads start on a `threading.Barrier`,
  each runs three units of
  `with turns(): log("in", name); sleep(0.1); log("out", name)`. Assert: the log
  is strict `in`/`out` pairs of one name (no overlap), and the names of the `in`
  entries alternate (`ABABAB` or `BABABA`). Each `Spacer.spaced == 1`.

- [ ] **Step 2: Run them to verify they fail.** Run:
      `uv run --locked pytest tests/load/test_locks.py -v` Expected: FAIL with
      `AttributeError: module 'locks' has no attribute 'connect'` (or `NDL`).

- [ ] **Step 3: Implement** the Produces block in `scripts/load/locks.py`, and
      update its docstring: `ndl` replaces "#182 will widen this" (cite
      ingestion/discovery and D1–D3).

- [ ] **Step 4: Run them to verify they pass.** Run:
      `uv run --locked pytest tests/load/test_locks.py tests/load/test_authority.py -k "lock or second_run" -v`
      Expected: PASS (the #193 tests still pass).

- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): NDL lock and loader turns (#216)"`

### Task 2: Progress gets a unit noun and a wait (`progress.py`)

**Files:**

- Modify: `scripts/load/progress.py`, `scripts/load/__main__.py:244` (the one
  caller: add `"people"`)
- Test: `tests/load/test_progress.py`

**Interfaces:**

- Produces:
  `Progress(name, client, unit: str, total=None, interval=INTERVAL, out=None, now=…)`;
  `line()` says `{done}/{total} {unit}` (or `{done} {unit}`);
  `begin_wait() -> None` prints the loader INFO line (Global Constraints) at
  once and records `now()`; `end_wait() -> None` clears it. While a wait is
  recorded, `line()` ends with
  `; waiting for the NDL lock since {start:%H:%M}Z ({minutes} min)`, minutes
  being whole minutes from the start to `now()`.

- [ ] **Step 1: Write the failing test**
      `test_wait_is_shown_and_lock_changes_are_logged` (no Docker), with a `now`
      that the test advances:

  ```python
  p = progress.Progress("load:isbn", FakeClient(), "volumes", total=3, out=out, now=clock)
  assert "0/3 volumes" in p.line()
  p.begin_wait()  # at 09:00Z
  assert out.getvalue().count("INFO load:isbn: waiting for the NDL lock (another NDL client holds it or is waiting for it)") == 1
  # clock moves to 09:05Z
  assert p.line().endswith("; waiting for the NDL lock since 09:00Z (5 min)")
  p.end_wait()
  assert "waiting" not in p.line()
  ```

  Add `"people"` to every existing `Progress(...)` call in the file.

- [ ] **Step 2: Run to verify it fails.** Run:
      `uv run --locked pytest tests/load/test_progress.py -v` Expected: FAIL
      (`begin_wait` missing; the old calls fail on the positional `unit`).

- [ ] **Step 3: Implement** in `scripts/load/progress.py`; pass `"people"` in
      `run_authority`.

- [ ] **Step 4: Run to verify it passes.** Run:
      `uv run --locked pytest tests/load/test_progress.py tests/load/test_authority.py -v`
      Expected: PASS.

- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): progress line names its unit and shows an NDL lock wait (#216)"`

### Task 3: `load:isbn` takes a turn per search

**Files:**

- Modify: `scripts/load/ndl.py` (`Client.space_from_now`, `run`),
  `scripts/load/__main__.py` (`run_isbn`), `deploy/README.md` step 11 (the
  `load:isbn` paragraph)
- Test: `tests/load/test_ndl.py`, `tests/load/test_cli.py`

**Interfaces:**

- Consumes: `locks.connect`, `locks.Turns`, `progress.Progress` (Tasks 1–2);
  `holder_pid`, `wait_for_waiters` (Task 1).
- Produces:
  - `ndl.Client.space_from_now() -> None`: `self._last = self._clock()`.
  - `ndl.run(conn, client, report, limit, skip_recent=False, turns: Callable[[], ContextManager[object]] = contextlib.nullcontext, progress: Any = None)`:
    each `client.search(title, publisher)` runs inside `with turns():`; with a
    progress, `total` is the row count after `--limit` and `done` is set to the
    number of rows finished, as `authority.run` does for people. The worker
    passes neither, so its behaviour is unchanged.
  - `run_isbn` opens `locks.connect(dsn)` after the data connection (an
    `OperationalError` takes the `cannot connect to the database at …` path,
    closing the data connection, exit 1), builds the client, and runs `ndl.run`
    inside
    `with conn, lock_conn, progress.Progress("load:isbn", client, "volumes") as prog:`
    with `turns=locks.Turns(lock_conn, client, prog)` and `progress=prog`.

- [ ] **Step 1: Write the failing tests.**

  `test_isbn_takes_turns_per_search(migrated_db)` (docker). World: two series
  without ISBNs, A (searched first) and B (`load` with `work`/`manga`, as
  `test_single_match_sets_isbn_in_db`). Client: `timed(...)`-style real
  `ndl.Client` with a `Timeline` (`min_interval=30`), and a session whose `get`
  appends `("get", title, idx)` to a shared `events` list and asserts
  `holder_pid(obs, "ndl") == lock_conn.info.backend_pid`. A's replies are two
  pages (`totalResults` above `PAGE`), B's one. On A's first `get`, a worker
  thread connects as `discovery_worker`, runs `lock(w, NDL)`, appends
  `"worker-granted"`, advances the `Timeline` by 1000 s (a long worker run),
  appends `"worker-released"` and unlocks; the `get` waits for
  `wait_for_waiters(obs, 1)` before returning. `Timeline.sleep` also appends
  `("sleep", s)`. Run
  `ndl.run(..., turns=locks.Turns(lock_conn, c, prog), progress=prog)` with
  `prog = Progress("load:isbn", c, "volumes", out=io.StringIO())`. Assert:

  ```python
  assert events == [
      ("sleep", 30.0), ("get", "A", 1),       # first take spaced
      ("sleep", 30.0), ("get", "A", 1 + ndl.PAGE),  # page 2 before the worker
      "worker-granted", "worker-released",
      ("sleep", 30.0), ("get", "B", 1),       # 30 s after the take, not after A
  ]
  assert "volumes" in prog.out.getvalue()
  ```

  `test_isbn_lock_connection_failure_exits_1` (no Docker, in `test_cli.py`):
  `db.connect` patched to return a `_FakeConn` (give it a `close()` that records
  the call), `locks.connect` patched to raise `psycopg.OperationalError`,
  `requests.Session` patched to a session that fails the test if called;
  `main(["isbn"]) == 1`, the fake connection was closed, and stderr has
  `cannot connect to the database at`.

- [ ] **Step 2: Run to verify they fail.** Run:
      `uv run --locked pytest tests/load/test_ndl.py::test_isbn_takes_turns_per_search tests/load/test_cli.py::test_isbn_lock_connection_failure_exits_1 -v`
      Expected: FAIL (`run()` has no `turns`; `run_isbn` opens no lock
      connection).

- [ ] **Step 3: Implement** the Produces block. In `deploy/README.md` step 11,
      say `load:isbn` now prints the same progress line (in volumes) and, like
      `load:authority`, waits its turn for the NDL lock.

- [ ] **Step 4: Run to verify they pass.** Run:
      `uv run --locked pytest tests/load/test_ndl.py tests/load/test_cli.py tests/discover -v`
      Expected: PASS (the worker calls `ndl.run` without `turns`).

- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): load:isbn takes the NDL lock per search and prints progress (#216)"`

### Task 4: `load:authority` takes a turn per 個人

**Files:**

- Modify: `scripts/load/authority.py` (`run`), `scripts/load/__main__.py`
  (`run_authority`), `deploy/README.md` step 11 (the `load:authority` paragraph)
- Test: `tests/load/test_authority.py`

**Interfaces:**

- Consumes: `locks.connect`, `locks.Turns`, `Progress.begin_wait` (Tasks 1–2),
  `Client.space_from_now` (Task 3).
- Produces:
  - `authority.run(conn, client, report, limit, *, all_people=False, progress=None, turns: Callable[[], ContextManager[object]] = contextlib.nullcontext)`:
    the ISBN loop of one person runs inside `with turns():` only when
    `any(n not in lookup.cache for n in isbns)`; the turn ends before the
    decision transaction.
  - `run_authority`: after `try_lock(conn, locks.AUTHORITY)` succeeds, open
    `lock_conn = locks.connect(dsn)` (an `OperationalError`: close `conn`, print
    `cannot connect to the database at …`, return 1), and add it to the
    `with (conn, lock_conn, progress.Progress("load:authority", client, "people", total=args.limit) as prog)`
    tuple; pass `turns=locks.Turns(lock_conn, client, prog)`.

- [ ] **Step 1: Write the failing tests.**

  `test_authority_yields_between_people(migrated_db)` (docker). World: person 1
  with three books (three ISBNs), person 2 with one book, person 3 whose only
  book is one of person 1's ISBNs (in `id` order 1, 2, 3; use `base`, `work`,
  `volume`, `isbn13`). Client: `client(SruSession(...))` whose `get` appends the
  ISBN to `events`. On person 1's first ISBN, a worker thread queues for `ndl`
  as `discovery_worker` (the `get` returns after `wait_for_waiters(obs, 1)`),
  appends `"worker-granted"`, holds the lock for 0.4 s, appends
  `"worker-released"` and unlocks.
  `prog = Progress("load:authority", c, "people", interval=0.05, out=out)`
  entered around `authority.run(..., progress=prog, turns=counting)`, where
  `counting` wraps `locks.Turns(lock_conn, c, prog)` and counts entries. Assert:
  - `events[:5] == [i1, i2, i3, "worker-granted", "worker-released"]` and
    `events[5] == i4` (person 2), and nothing follows (person 3 is cached);
  - entries `== 2` (person 3 took no turn);
  - `out` has exactly one line containing
    `waiting for the NDL lock (another NDL client holds it or is waiting for it)`,
    and at least two lines ending in `min)` that contain
    `; waiting for the NDL lock since`.

  Add to the existing `test_interrupt_writes_the_report`, after `main` returns:
  a fresh connection can `try_lock` both `locks.NDL` and `locks.NDL_LOADERS`.

- [ ] **Step 2: Run to verify they fail.** Run:
      `uv run --locked pytest tests/load/test_authority.py -k "yields or interrupt" -v`
      Expected: FAIL (`run()` has no `turns`).

- [ ] **Step 3: Implement** the Produces block. In `deploy/README.md` step 11,
      replace "keep it clear of the worker's 03:30 JST run" with: the run yields
      to the worker between people through the NDL lock, printing one
      `waiting for the NDL lock` line and showing the wait on the progress line;
      a second loader takes turns with it.

- [ ] **Step 4: Run to verify they pass.** Run:
      `uv run --locked pytest tests/load/test_authority.py tests/load/test_progress.py -v`
      Expected: PASS, including `test_second_run_exits_while_one_is_in_progress`
      and `test_lock_is_released_when_the_run_ends`.

- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): load:authority takes the NDL lock per person (#216)"`

### Task 5: The worker holds `ndl` for its run, or skips after an hour

**Files:**

- Modify: `scripts/load/report.py` (`Kind`), `scripts/discover/__main__.py`
  (`run_discover`, `WAIT`, `import locks`), `CLAUDE.md` § Deployment and its
  `Last verified` date
- Test: `tests/discover/test_runner.py`

**Interfaces:**

- Consumes: `locks.connect`, `locks.try_lock`, `locks.lock`, `locks.NDL`,
  `Client.space_from_now`; `holder_pid` (Task 1).
- Produces:
  - `Kind.NDL_LOCK_HELD = "ndl-lock-held"`.
  - `WAIT = 3600.0` and
    `take_ndl_lock(lock_conn: psycopg.Connection, rep: report_mod.Report) -> bool`
    in `scripts/discover/__main__.py`: `try_lock(NDL)`; else print the worker
    stdout line (flushed) and `lock(lock_conn, NDL, timeout=WAIT)`; on False add
    the `ndl-lock-held` line (source `runner.SOURCE`, detail from Global
    Constraints, with `60` computed as `round(WAIT / 60)`) and return False.
  - `run_discover`: open `lock_conn = locks.connect(dsn)` right after
    `db.connect(dsn)`, inside the same `try`, so a failure takes the existing
    connect-failure branch (closing `conn` if it opened). Then
    `with conn, lock_conn:` and, only if `take_ndl_lock(...)`,
    `client.space_from_now()` and `runner.run(conn, client, rep)`. The lock
    connection closes at the end of each run.

- [ ] **Step 1: Write the failing tests** (both docker, in
      `tests/discover/test_runner.py`).

  `test_lock_held_skips_the_run(migrated_db, tmp_path, monkeypatch, capsys)`:
  `seed`; another lock connection holds `ndl`; `cli.WAIT = 1.0`; `Session`
  patched to `FakeSession()`, `Client` to the module's `client(...)`.
  `cli.main(["run", "--report-dir", str(tmp_path)]) == 0`; the CSV's kinds are
  exactly `["ndl-lock-held"]`, its detail contains `NDL lock was held`;
  `session.urls == []`; stdout has
  `discover: waiting for the NDL lock (up to 60 min)` and `ndl-lock-held: 1`.

  `test_run_holds_the_lock_and_spaces_its_first_request(migrated_db, tmp_path, monkeypatch)`:
  `seed`; the client is
  `REAL_CLIENT(session, min_interval=30, backoff=(0, 0, 0), budget=…, sleep=…, clock=lambda: 0.0)`
  with sleep and session both appending to `events`; the session's `get` also
  records `holder_pid(obs, "ndl")` and the role of that pid
  (`pg_stat_activity.usename`). Assert: `events[0] == ("sleep", 30.0)` and
  `events[1]` is a get; every recorded holder's role is `discovery_worker`;
  after `main` returns, `try_lock(obs, NDL)` is True.

- [ ] **Step 2: Run to verify they fail.** Run:
      `uv run --locked pytest tests/discover/test_runner.py -k "lock" -v`
      Expected: FAIL (no `WAIT`; the run never takes the lock).

- [ ] **Step 3: Implement** the Produces block. In `CLAUDE.md` § Deployment,
      replace "don't run those across the worker's window" with: the loaders
      take turns with the worker through the NDL lock (ndl-lock), so they may
      run across its window once the worker image includes it
      (`deploy/README.md` step 12). Set `Last verified` to the commit date.

- [ ] **Step 4: Run to verify they pass.** Run:
      `uv run --locked pytest tests/discover tests/load/test_report.py -v`
      Expected: PASS, including `test_ndl_down_exits_zero_with_report`,
      `test_report_written_when_database_fails` and the login-failure tests.

- [ ] **Step 5: Commit.**
      `jj commit -m "feat(discover): the worker holds the NDL lock for its run (#216)"`

### Task 6: Verify, review, PR

**Files:** `openspec/changes/ndl-lock/tasks.md` (ticks only).

- [ ] **Step 1: Full checks.** Run `uv run --locked pytest` (expected: PASS),
      `mise run check` (expected: exit 0), and
      `mise exec -- openspec validate ndl-lock --strict` (expected: valid).
- [ ] **Step 2: Durations.** Run
      `uv run --locked pytest --durations=15 tests/load tests/discover`.
      Expected: no test over 10 s that was not over 10 s on main (Review Focus
      5).
- [ ] **Step 3: Scenario map.** Confirm every row of the scenario → test table
      below names a passing test; put the table in the completion report.
- [ ] **Step 4: Whole-branch review** (`superpowers:requesting-code-review`) on
      a `git archive <sha> | tar -x -C <scratch>` snapshot; fix findings, rerun
      Step 1.
- [ ] **Step 5: Gate 4.** Stop for the owner. After approval, and only when the
      owner asks: rebase onto `main` (see Merge order), bookmark `rei/ndl-lock`,
      `jj git push`, PR with "Part of #216", watch CI, squash-merge.

### Task 7: OWNER: deploy the worker

No migration. The new code reaches the worker only through a rebuilt image.

- [ ] **Step 1: Mac** (after the PR has merged, from an up-to-date `main`):
      `mise run deploy:sync` (copies `scripts/load/` with the new `locks.py` and
      `scripts/discover/` into the worker's build context).
- [ ] **Step 2: OWNER, on euterpe** (`cd /volume1/docker/manga-megami`):
      `sudo /usr/local/bin/docker compose build worker`, then
      `sudo /usr/local/bin/docker compose up -d worker`, then
      `sudo /usr/local/bin/docker compose logs worker`. Expected:
      `schedule: next run <date>T03:30:00+09:00`.
- [ ] **Step 3: Check after the next 03:30 JST run** (read-only): the newest
      `volumes/worker-reports/discover-*.csv` has a `summary` line and no
      `ndl-lock-held` line (or, if a loader was running, the log shows
      `discover: waiting for the NDL lock` followed by a normal run). Only then
      may loaders run across the worker's window.

## Scenario → test map

| Spec delta                 | Scenario                                                 | Test                                                                                                                                                |
| -------------------------- | -------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| ingestion/discovery        | A loader cannot start while the worker holds the lock    | `tests/load/test_locks.py::test_ndl_lock_queue` (phases A–C)                                                                                        |
| ingestion/discovery        | The worker waits for the unit in flight, then goes first | `tests/load/test_locks.py::test_ndl_lock_queue` (phase B); `tests/load/test_authority.py::test_authority_yields_between_people`                     |
| ingestion/discovery        | Spacing holds across the hand-off                        | `tests/discover/test_runner.py::test_run_holds_the_lock_and_spaces_its_first_request`                                                               |
| ingestion/discovery        | A lock held too long skips the day's run                 | `tests/discover/test_runner.py::test_lock_held_skips_the_run`                                                                                       |
| ingestion/discovery        | A crashed holder frees the lock                          | `tests/load/test_locks.py::test_ndl_lock_queue` (phase D)                                                                                           |
| ingestion/airtable-loaders | A loader waits between people, not within one            | `tests/load/test_authority.py::test_authority_yields_between_people`                                                                                |
| ingestion/airtable-loaders | A search's pages are not split                           | `tests/load/test_ndl.py::test_isbn_takes_turns_per_search`                                                                                          |
| ingestion/airtable-loaders | The wait is shown and each take and release is logged    | `tests/load/test_authority.py::test_authority_yields_between_people`; `tests/load/test_progress.py::test_wait_is_shown_and_lock_changes_are_logged` |
| ingestion/airtable-loaders | A loader resumes after the worker                        | `tests/load/test_ndl.py::test_isbn_takes_turns_per_search`                                                                                          |
| ingestion/airtable-loaders | A loader's first request is spaced from its first take   | `tests/load/test_ndl.py::test_isbn_takes_turns_per_search`                                                                                          |
| ingestion/airtable-loaders | Two loaders take turns                                   | `tests/load/test_locks.py::test_loaders_alternate`; `tests/load/test_ndl.py::test_isbn_takes_turns_per_search` (each request holds `ndl`)           |
| ingestion/airtable-loaders | A second authority run still exits                       | `tests/load/test_authority.py::test_second_run_exits_while_one_is_in_progress` (existing, unchanged)                                                |

## Merge order and conflicts

Board order (Project 8, pre-trip) is #75, #200 (related-works, implementing),
#66 (doujinshi, implementing), then #216. ndl-lock adds no migration, so it
doesn't constrain the migration order those two settle between themselves
(related-works first, per its plan). Recommended order: **related-works, then
doujinshi, then ndl-lock**, in board order. #75's unbounded `load:authority` run
needs ndl-lock deployed (Task 7) before it crosses a worker window; if the owner
wants #75 started before #66 is ready, ndl-lock can merge first: its conflicts
are small either way.

Whichever merges later rebases with
`jj git fetch && jj rebase -b @ -d main@origin`, resolves, then runs
`uv run --locked pytest tests/load tests/discover` and `mise run check`.

| File                            | ndl-lock                                                                       | related-works (#200)                                            | doujinshi (#66)                                                 | Resolution                                                                                       |
| ------------------------------- | ------------------------------------------------------------------------------ | --------------------------------------------------------------- | --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `scripts/load/__main__.py`      | `run_isbn`, `run_authority` (lock connection, `Turns`, `"people"`/`"volumes"`) | `access-points` subparser; Task 19 (cut line A) adds `--person` | docstring, imports, `STEPS`, `run_remove_moved`, `build_parser` | keep both: theirs adds subcommands and parser code, ours changes only the two NDL `run_*` bodies |
| `scripts/load/authority.py`     | `run(…, turns=…)`, turn around the ISBN loop                                   | Task 19: `run(…, people=…)` (cut line A only)                   | none                                                            | keep both keyword parameters; the turn wraps the ISBN loop whatever selects the people           |
| `scripts/load/report.py`        | `NDL_LOCK_HELD`                                                                | `RELATION_KEPT`                                                 | five new kinds, `FAILING` gains `EVENT_UNPARSED`                | keep every new kind; `NDL_LOCK_HELD` is not in `FAILING`                                         |
| `scripts/load/progress.py`      | `unit`, `begin_wait`, `end_wait`                                               | none                                                            | none                                                            | no conflict; a later caller of `Progress` must pass `unit`                                       |
| `scripts/load/ndl.py`           | `Client.space_from_now`, `run(…, turns, progress)`                             | none planned                                                    | none                                                            | no conflict expected                                                                             |
| `tests/load/test_cli.py`        | `test_isbn_lock_connection_failure_exits_1`                                    | Task 19 tests                                                   | `remove-moved` tests                                            | keep all                                                                                         |
| `tests/load/test_authority.py`  | new test, one assertion in `test_interrupt_writes_the_report`                  | Task 19 tests                                                   | none                                                            | keep all                                                                                         |
| `deploy/README.md`, `CLAUDE.md` | step 11 wording, § Deployment line                                             | may edit step 11 (access-points repair)                         | may edit step 11 (`remove-moved`)                               | keep both; run `mise run format`                                                                 |
