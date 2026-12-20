# Release Pending Copies Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Each daily run of the discovery worker moves every released,
discovered `pending` copy to `want` (when the nearest earlier 巻 of its edition
run is owned or on its way) or `queued`, without NDL, and lists each one in the
run's report.

**Architecture:** One migration adds `release_pending_copies()`, a SECURITY
DEFINER function owned by `postgres` and executable only by `discovery_worker`,
which selects the copies (D1), judges them one at a time in 巻次 order (D2) and
returns what it moved (D3). A new module `scripts/discover/release.py` calls it
after the run's NDL phases, whether or not the run got a turn (D4), and adds a
`pending-released` report line per copy (D5). ADR-003 §8 gains the amendment
(D6).

**Tech Stack:** PostgreSQL 17 (plpgsql, pgTAP), Python 3.14 (psycopg 3, pytest).

**Spec:** `openspec/changes/release-pending-copies/proposal.md` and the deltas
`specs/ingestion/discovery/spec.md` ("Released pending copies move on") and
`specs/platform/deployment/spec.md` ("Scheduled worker runs on euterpe"), which
are the authority; `design.md` D1–D12 and "Owner's answers to the design calls"
(all four as recommended, binding). Executors read the deltas and the design
beside this plan. Where this plan and a delta disagree, the delta wins: stop and
say so.

## Global Constraints

- **Which copies move (D1):** `status = 'pending'`; `item_origin.source` is
  `discovery`; no `ingest.load_source` row with `target_table` `個別資料` and
  `target_key` `{"id": <copy>}`, and none with `体現形` and `{"id": <体現形>}`;
  the 体現形's `release_date <= (now() AT TIME ZONE 'Asia/Tokyo')::date`. A
  同人誌 copy (no 体現形) never moves.
- **The rule (D2):** the nearest earlier 巻 is the 巻 of the same `表現形_id`
  and `edition_type` with the greatest 巻次 below this one's, under 巻次's own
  `natural_sort` collation (compare column to column, `k2.巻次 < k.巻次`). The
  copy becomes `want` when any copy of any 体現形 of that 巻 satisfies
  `is_owned(status) OR status IN ('want', 'in cart', 'proxy request', 'ordered')`;
  else `queued`. `duplicate` and `damaged` do not count.
- **Order (D2, design call 3):** copies are taken `ORDER BY` 表現形, edition
  run,
  巻次, copy id, and each is updated before the next is judged.
- **"Today"** is computed inside the function from the database clock in
  `Asia/Tokyo`, never `current_date` and never an argument (D2, D3).
- **The function (D3):**
  `release_pending_copies() RETURNS TABLE (個別資料_id integer, 著作の優先タイトル text, 巻次 text, release_date date, status item_status)`,
  `LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, ingest, pg_temp`,
  `OWNER TO postgres`; EXECUTE revoked from
  `PUBLIC, anon, authenticated, service_role` and granted to `discovery_worker`.
  The title is `著作.title`. The worker's policies and grants on 個別資料 are
  unchanged.
- **Report line (D5):** kind `Kind.PENDING_RELEASED = "pending-released"` (not
  in `report.FAILING`), `source_table` `runner.SOURCE` (`discover`),
  `source_record` the copy id as text, `target` `<著作の優先タイトル> <巻次>`,
  `detail` `released <YYYY-MM-DD>: pending -> <status>`. Stdout:
  `release: N moved (W want, Q queued)`, also when N is 0. No line in the report
  when nothing moved.
- **Placement (D4):** `release.run(conn, rep)` runs after the
  `with locks.ending_run(client):` block in `scripts/discover/__main__.py`,
  inside `with conn, lock_conn:`; never inside `runner.run`. A `psycopg.Error`
  raised by the NDL phases still ends the run (status 1) before it.
- **Schema snapshot:** `mise run db:dump` after the migration; never edit
  `manga.sql` by hand; never edit a deployed migration.
- **Hard rules for every executor:** no NDL request of any kind (the tests use
  fake sessions); nothing on euterpe; no `deploy:*` task; never read `.env` or
  call `op`; no Airtable; no database but the local test containers. Docker
  (OrbStack, `orb start`) runs only those. Every agent brief repeats this.
- **Tests carry their weight** (`~/.claude/rules/tests-carry-their-weight.md`):
  one new pgTAP file with one world and one call of the function; one assertion
  in `350_purchase_facts.test.sql`; no new pytest test, assertions added to two
  existing ones.
- **Red checks** (`~/.claude/rules/red-check-disables-only-the-fix.md`): disable
  only the mechanism, marked `-- DISABLED FOR RED CHECK` (SQL) or
  `# DISABLED FOR RED CHECK` (Python); restore, then
  `grep -rn "DISABLED FOR RED CHECK" supabase scripts tests` (no output).
- **VCS:** jj only, in this change's implementation workspace. Per task: write
  the message to a file (`rm -f` it first: the shell has noclobber), then
  `timeout 60 jj commit -m "$(cat <file>)"`. Never
  `git commit`/`checkout`/`rebase`/`stash`/`worktree`. On a 1Password signing
  failure retry once, then stop and say so.
- **Markdown:** `mise run format`, then `mise run check:md-lint -- <file>` on
  each changed `.md`.

## Review Focus

1. **The database session's time zone is not Japan's.** The worker's session
   runs in UTC; for nine hours a day UTC's date is a day behind Japan's.
   Expected: a volume released today in Japan moves at 03:30 JST, and tomorrow's
   never does, whatever the session's `TimeZone`. Test: the 360 world sets the
   session to a zone whose date differs from Japan's now (`Etc/GMT+12` or
   `Etc/GMT-14`) before the call (Task 1).
2. **A series past 巻 9.** Text order puts `10` before `7`, so the "nearest
   earlier 巻" of 巻 10 would be 巻 1. Expected: 巻 10 after a wanted 巻 9 is
   `want`. Test: 360 `巻 10 follows 巻 9 in 巻次 order` (Task 1).
3. **An owned volume in another edition run** (a 新装版 beside the 単行本).
   Expected: it does not make the 単行本's next volume `want`. Test: 360's
   second 表現形 has a `shelved` 新装版 巻 7.5 beside its `queued` 単行本 巻 7
   (Task 1).
4. **A discovered copy from before origins** (no `item_origin` row) or made by
   hand. Expected: it stays `pending`, on the triage page (D1). Test: 360
   `A pending copy discovery did not create stays pending` (Task 1).
5. **A day when nothing is released.** Expected: the report keeps its present
   shape and the log still says the step ran. Test:
   `test_ndl_down_exits_zero_with_report` asserts no `pending-released` line and
   `release: 0 moved (0 want, 0 queued)` (Task 2).

---

## File Structure

| Path                                                            | Responsibility                                                           | Task |
| --------------------------------------------------------------- | ------------------------------------------------------------------------ | ---- |
| `supabase/migrations/20261220000200_release_pending_copies.sql` | `release_pending_copies()`, its comment, owner and grants (D1–D3)        | 1    |
| `supabase/tests/360_release_pending.test.sql`                   | new: one world, one call as `discovery_worker`, the grant                | 1    |
| `supabase/tests/350_purchase_facts.test.sql`                    | one moved copy bought: `on_list`                                         | 1    |
| `manga.sql`                                                     | regenerated (`mise run db:dump`)                                         | 1    |
| `scripts/load/report.py`                                        | `Kind.PENDING_RELEASED`                                                  | 2    |
| `scripts/discover/release.py`                                   | new: `run(conn, report)` (D5)                                            | 2    |
| `scripts/discover/__main__.py`                                  | the call after the NDL block; docstring and comment corrected (D4)       | 2    |
| `tests/discover/test_runner.py`                                 | `released_copy` helper; three existing tests extended or made date-proof | 2    |
| `docs/adrs/adr-003-manga-megami-architecture.md`                | header amendment line and §8 amendment (D6)                              | 3    |
| `deploy/README.md`                                              | step 12: one paragraph on the release step and its log line              | 3    |

### Task 1: The schema: `release_pending_copies()`

Size: 2.5 h.

**Files:**

- Create: `supabase/migrations/20261220000200_release_pending_copies.sql`,
  `supabase/tests/360_release_pending.test.sql`
- Modify: `supabase/tests/350_purchase_facts.test.sql`, `manga.sql` (generated)

**Interfaces:**

- Produces: `release_pending_copies()` as in Global Constraints. Each returned
  row is a copy it moved, with its new status; rows come back in the order the
  copies were judged.

- [ ] **Step 1: Write `360_release_pending.test.sql`** in the shape of
      `180_discovery_workers.test.sql` (`BEGIN`, pgTAP, `plan(12)`,
      `GRANT discovery_worker TO postgres WITH INHERIT FALSE, SET TRUE`,
      `ROLLBACK`). A header comment names the migration, the change, design
      D1–D3 and D9 and both specs. Fixture ids in the 36000s; copy id
      = 体現形 id + 1000; `J` below is
      `(now() AT TIME ZONE 'Asia/Tokyo')::date`, written out in each insert.
      One 出版社 36000; 著作 36010 `発売試験` (A) and 36011 `発売試験・別` (B),
      each with a `ja` 表現形 (36020, 36021); edition runs A
      単行本, B 単行本, B 新装版. Each 巻 has one 体現形 of the same id:

  | 巻 (id)              | release_date | copy (id), status | origin / ledger                                    | expected           |
  | -------------------- | ------------ | ----------------- | -------------------------------------------------- | ------------------ |
  | A 1 (36101)          | J − 1        | 37101 pending     | discovery                                          | `queued`, returned |
  | A 7 (36107)          | NULL         | 37107 shelved     | none                                               | unchanged          |
  | A 8 (36108)          | J − 1        | 37108 pending     | discovery                                          | `want`, returned   |
  | A 9 (36109)          | J − 1        | 37109 pending     | discovery                                          | `want`, returned   |
  | A 10 (36110)         | J            | 37110 pending     | discovery                                          | `want`, returned   |
  | A 11 (36111)         | J + 1        | 37111 pending     | discovery                                          | `pending`          |
  | A 12 (36112)         | NULL         | 37112 pending     | discovery                                          | `pending`          |
  | A 13 (36113)         | J − 365      | 37113 pending     | discovery; ledger row for 体現形 36113             | `pending`          |
  | A 14 (36114)         | J − 1        | 37114 pending     | discovery; ledger row for 個別資料 37114 only      | `pending`          |
  | A 15 (36115)         | J − 1        | 37115 research    | discovery                                          | `research`         |
  | A 16 (36116)         | J − 1        | 37116 pending     | release origin discovery; **no** `item_origin` row | `pending`          |
  | B 単行本 7 (36207)   | NULL         | 37207 queued      | none                                               | unchanged          |
  | B 新装版 7.5 (36275) | NULL         | 37275 shelved     | none                                               | unchanged          |
  | B 単行本 8 (36208)   | J            | 37208 pending     | discovery                                          | `queued`, returned |

  "discovery" means a `release_origin` row (`discovery`) for the 体現形 and an
  `item_origin` row (`discovery`) for the copy (check_origin requires the first
  for the second, but runs only at commit, which this file never reaches).
  Ledger rows need their `ingest.load_target` row first, as
  `180_discovery_workers.test.sql:75-78` does (`source_record` matches
  `^rec[A-Za-z0-9]{14}$`).

  Then, as postgres: pick the session zone whose date differs from Japan's now,
  `SELECT set_config('TimeZone', CASE WHEN (now() AT TIME ZONE 'Etc/GMT+12')::date <> (now() AT TIME ZONE 'Asia/Tokyo')::date THEN 'Etc/GMT+12' ELSE 'Etc/GMT-14' END, true);`
  with a comment: one of the two always differs, and either way a function that
  read `current_date` would fail an assertion below (Review Focus 1). Then one
  call as the worker, through a helper `pg_temp.release_as_worker()` that
  returns the function's table type (`SET LOCAL ROLE discovery_worker`,
  `RETURN QUERY SELECT * FROM release_pending_copies()`, `RESET ROLE`, as
  `180`'s `as_role_ints`), stored with
  `CREATE TEMP TABLE moved AS SELECT * FROM pg_temp.release_as_worker();`.

  Assertions (descriptions as named):
  - `release: the copies moved, as returned to the worker`: `results_eq` over
    `moved ORDER BY 個別資料_id` against 37101 (`発売試験`, `1`, J − 1,
    `queued`), 37108 (`8`, J − 1, `want`), 37109 (`9`, J − 1, `want`), 37110
    (`10`, J, `want`), 37208 (`発売試験・別`, `8`, J, `queued`).
  - `A released volume of a series being bought becomes wanted`: 37108 `want`.
  - `Consecutive released volumes`: 37109 `want`.
  - `巻 10 follows 巻 9 in 巻次 order, released today: want`: 37110 `want`.
  - `A released volume of a series bought later is queued`: 37208 `queued`.
  - `A first volume is queued`: 37101 `queued`.
  - `An unreleased volume stays pending`: 37111 `pending` (and absent from
    `moved`, by the first assertion).
  - `A volume without a release date stays pending`: 37112 `pending`.
  - `A loaded pending copy is left alone`: 37113 and 37114 both `pending`.
  - `The owner's decision stands`: 37115 `research`.
  - `A pending copy discovery did not create stays pending`: 37116 `pending`.
  - `release_pending_copies: EXECUTE for discovery_worker only`:
    `ARRAY[has_function_privilege(r, 'release_pending_copies()', 'EXECUTE')]`
    for `discovery_worker`, `authenticated`, `service_role`, `anon` is
    `{t,f,f,f}`.

- [ ] **Step 2: Add the moved-and-bought case to `350_purchase_facts.test.sql`**
      just before its `-- Grants` section; `plan(41)` becomes `plan(42)`. A 巻
      35061 (表現形 35020, 単行本, 巻次 `22`) and 体現形 35061 (ISBN
      `9784093600019`, release date J − 1, `release_origin` discovery), copy
      35116 `pending` with `item_origin` discovery. 巻 21's copy 35115 is owned
      or on its way by then (it was bought at checkout above); if it is not,
      give 巻 21 a `shelved` copy so the move is `want`. Then
      `CREATE TEMP TABLE moved_350 AS SELECT * FROM release_pending_copies();`
      (as postgres) and `record_purchase` of `9784093600019` at store 35091 in
      `jpy` (a fresh op id in the file's `35000000-0000-4000-8000-…` series;
      grep that it is unused). Assertion
      `A moved copy, bought, was on the list`: `results_eq` of
      `(SELECT status::text FROM moved_350 WHERE 個別資料_id = 35116)` and that
      line's `purchase_line_listing.listing` = `('want', 'on_list')`. No other
      350 体現形 has a release date, so nothing else moves.
- [ ] **Step 3: Run red.** `mise run db:test`. Expected: FAIL; 360 and 350
      report `function release_pending_copies() does not exist`.
- [ ] **Step 4: Write the migration** as Global Constraints and D3: header
      comment (change, design D1–D4, both specs, ADR-003 §8 as amended,
      ADR-007); the function; `ALTER FUNCTION … OWNER TO postgres`;
      `COMMENT ON FUNCTION` saying what it moves, to what, that "today" is
      Japan's, that it is the worker's only status change (spec
      platform/deployment), and citing `(ADR-003 §8)` and ADR-007 (the caller
      retries 40001); the REVOKE and GRANT as
      `20261215000200_shop_add_processing.sql:252-261`. The body: one
      `FOR … IN SELECT … ORDER BY … FOR UPDATE OF c LOOP`, carrying the copy's
      巻 id; per row, the D2 test as one `EXISTS` whose nearest-earlier subquery
      joins `巻 AS k` on that id (column-to-column comparison, so the collation
      is the column's), one `UPDATE 個別資料`, one `RETURN NEXT`. Qualify every
      column with a table alias: the output columns share names with table
      columns. Run
      `mise run check:sql -- supabase/migrations/20261220000200_release_pending_copies.sql`.
- [ ] **Step 5: Regenerate the snapshot:** `mise run db:dump`.
- [ ] **Step 6: Run green:** `mise run db:test` — PASS, every file, snapshot
      current. Then `mise run db:test -- --reverse` — PASS.
- [ ] **Step 7: Red check (Japan's date):** in the migration, replace the Japan
      date expression with `current_date` (`-- DISABLED FOR RED CHECK`).
      `mise run db:test` — FAIL in 360: 37110 and 37208 stay `pending` (session
      zone `Etc/GMT+12`) or 37111 moves (`Etc/GMT-14`). Restore; grep for the
      marker; `mise run db:test` — PASS.
- [ ] **Step 8: Red check (a copy taken over on its own, D1):** comment out the
      `個別資料` ledger test (`-- DISABLED FOR RED CHECK`). `mise run db:test` —
      FAIL: `A loaded pending copy is left alone` (37114 moved). Restore; grep;
      `mise run db:test` — PASS.
- [ ] **Step 9: Commit**
      `feat(schema): release_pending_copies moves released discovered copies to want or queued (#282, #17)`.

### Task 2: The worker: the release step and its report

Size: 1 h.

**Files:**

- Create: `scripts/discover/release.py`
- Modify: `scripts/load/report.py`, `scripts/discover/__main__.py`,
  `tests/discover/test_runner.py`

**Interfaces:**

- Consumes: `release_pending_copies()` (Task 1); `db.retry_serializable`;
  `report.Report`, `runner.SOURCE`.
- Produces:
  - `Kind.PENDING_RELEASED = "pending-released"`, after `ADD_KEPT`, commented
    `# a released discovered copy moved to want or queued (#282)`.
  - `release.run(conn: psycopg.Connection, report: Report) -> None`: under
    `db.retry_serializable(work, on_retry=conn.rollback)`, `work` runs
    `SELECT * FROM release_pending_copies()`, fetches all rows and commits; only
    after it succeeds are the report lines added (a retry adds none twice) and
    the stdout line printed (`flush=True`). Module docstring: what it moves,
    that it sends no NDL request and holds no lock (ADR-012 untouched), spec
    ingestion/discovery, design D4–D5.

- [ ] **Step 1: Write the failing tests** in `test_runner.py`:
  - Helper `released_copy(db, run) -> int`: as postgres, gives the seed's 巻 1
    体現形 (`run.latest_manifestation_id`) a `shelved` copy, then, in **one
    transaction** (a non-autocommit `psycopg.connect(db)`: check_origin writes a
    `manual` origin at commit for a copy without one), adds 巻 `2` of
    `run.expression_id` / `run.edition_type`, its 体現形 (`冊子`,
    `run.publisher_id`, `通常版`, ISBN `9784063600025`, release date J − 1), a
    `release_origin` `discovery` row, a `pending` copy and its `item_origin`
    `discovery` row. Returns the pending copy's id. The ISBN keeps the 体現形
    out of part (2)'s ISBN lookup phase, so that part's request counts are
    unchanged.
  - `test_turn_waits_expire` part (1) (spec "Released copies move without NDL"):
    `run = seed(...)`, then `copy = released_copy(migrated_db, run)` before the
    CLI call. Read `capsys.readouterr().out` once into `out`. The kinds become
    `["ndl-lock-held", "pending-released"]`; `rows[1]` has `source_table`
    `discover`, `source_record` `str(copy)`, `target` `冷たくて 柔らか 2`,
    `detail` `released <J − 1>: pending -> want` (J − 1 read from the database
    as text); `session.urls == []` (kept); `"ndl-lock-held: 1"`,
    `"pending-released: 1"` and `"release: 1 moved (1 want, 0 queued)"` are in
    `out`; the copy's status in the database is `want`.
  - `test_ndl_down_exits_zero_with_report` (Review Focus 5): takes `capsys`; no
    CSV row has kind `pending-released`, and
    `"release: 0 moved (0 want, 0 queued)"` is in stdout.
  - `test_long_named_wait_stops_the_run`, the `again` run (line 625): compare
    kinds with `pending-released` filtered out, with a comment: the OAI
    fixtures' `dcterms:issued` dates (2027-01-02 to 2027-01-23) pass soon, after
    which a harvested copy is released and moved in a later run.
- [ ] **Step 2: Run red:**
      `uv run --locked pytest tests/discover/test_runner.py -q -k "turn_waits_expire or ndl_down or long_named_wait"`
      (Docker up). Expected: FAIL: part (1)'s kinds are `["ndl-lock-held"]`,
      `test_ndl_down` finds no `release:` line. `long_named_wait` passes (it
      pins the fixture dates for later).
- [ ] **Step 3: Implement** as Interfaces, and in `__main__.py`:
      `import release` beside the other script modules; the call after the
      `with locks.ending_run(client):` block, with the comment
      `# No NDL request and no lock: runs whether or not the run got a turn (design D4).`;
      the module docstring's "(a first turn not obtained skips the run)" becomes
      "(a first turn not obtained skips the NDL phases; the release of pending
      copies still runs)"; the `except` comment at `:162-163` says the NDL
      phases are skipped, not "the database-only phases".
- [ ] **Step 4: Run green:** `uv run --locked pytest tests/discover -q` and
      `mise run check:py` — PASS.
- [ ] **Step 5: Red check (D4, outside the turn):** move the call into the
      `else:` branch after `runner.run(...)` (`# DISABLED FOR RED CHECK`).
      `test_turn_waits_expire` — FAIL (kinds `["ndl-lock-held"]`). Restore;
      grep.
- [ ] **Step 6: Commit**
      `feat(discover): the daily run moves released pending copies on, with or without an NDL turn (#282, #17)`.

### Task 3: ADR-003 amendment, the deploy note, and verification

Size: 30 min, plus one `check:stack` run, and the owner's Gate 4.

**Files:**

- Modify: `docs/adrs/adr-003-manga-megami-architecture.md`, `deploy/README.md`,
  `openspec/changes/release-pending-copies/tasks.md` (ticks)

- [ ] **Step 1: ADR-003.** In the header, after the 2026-12-13 amendment, add
      the paragraph below. Under §8, add D6's amendment paragraph verbatim. Both
      dates are the day this task is done; the Status line stays "Accepted (in
      progress)".

  > **Amended 2026-12-NN** (owner, at the `release-pending-copies` Gate 1,
  > 2026-12-19) (§8). Released discovered copies move on by the owner's rule;
  > see §8.

- [ ] **Step 2: `deploy/README.md` step 12:** after the paragraph on turns at
      the NDL lock, one paragraph: each run then moves released discovered
      `pending` copies to `want` or `queued` (ADR-003 §8), with no NDL request
      and whether or not it got a turn; the report has a `pending-released` line
      per copy, and the log `release: N moved (W want, Q queued)`.
      `mise run format`;
      `mise run check:md-lint -- docs/adrs/adr-003-manga-megami-architecture.md deploy/README.md`.
- [ ] **Step 3:** `mise run check`; `mise run db:test`;
      `uv run --locked pytest -q` (the non-stack suite, as CI runs it);
      `mise run check:stack` (the migration goes through `deploy:migrate`'s
      path); `mise exec -- openspec validate release-pending-copies --strict`.
      All pass.
- [ ] **Step 4:** `grep -rn "DISABLED FOR RED CHECK" supabase scripts tests`
      shows nothing. Every row of the Scenario → test table has a passing test;
      paste the table into the completion report with the stack run's summary
      line. No glossary row is added
      (`jj diff --from main --stat -- docs/domain/` is empty).
- [ ] **Step 5:** anything found and not fixed becomes a sub-issue of #282
      (search first); #310 and #178 stay open.
- [ ] **Step 6: Commit**
      `docs(adr): ADR-003 §8 amended: released discovered copies move on (#282)`.

## Owner steps (deploy)

After the PR merges (confirm `gh pr view <N> --json state` reads `MERGED` and
`git log origin/main` has the squash commit). The schema goes first: the new
worker calls `release_pending_copies()`, and against the old schema its run
would end with status 1 after the NDL phases; the old worker runs fine on the
new schema. Do it away from the daily run (03:30 JST, 10:30 PST). Every command
is one line.

1. **OWNER, Studio, before `deploy:migrate`:** run design D7's read-only count
   and note the result in #282. The `moves` total is what the first run will
   move (fewer if you triage some meanwhile, more if more are released by then);
   `moves: want` is a floor (D7); `stays: origin none` is how many older
   discovered copies stay on the triage page.
2. **Mac:** `mise run deploy:tunnel` in one terminal; in another, the
   `deploy:migrate -- --dry-run` and then `deploy:migrate` lines of step 16
   (`MIGRATE_DSN` set by `env` from `op`). Expected:
   `20261220000200_release_pending_copies.sql` listed, then `applied` (with
   `20261220000100_settle_kept_adds.sql` before it if that change merged and is
   not yet deployed).
3. **Mac:** `mise run deploy:sync` (the worker's build context gains
   `release.py`).
4. **OWNER, on euterpe** (step 12):
   `cd /volume1/docker/manga-megami && sudo /usr/local/bin/docker compose build worker && sudo /usr/local/bin/docker compose up -d worker`,
   then `sudo /usr/local/bin/docker compose logs --tail 20 worker`. Expected:
   `schedule: next run <date>T03:30:00+09:00`.
5. **OWNER, after the next 03:30 JST run:**
   `sudo /usr/local/bin/docker compose logs --tail 40 worker` shows
   `release: N moved (W want, Q queued)` and
   `schedule: run finished with status 0`; N is close to step 1's `moves` total.
   The newest `discover-*.csv` in `volumes/worker-reports/` has N
   `pending-released` lines. The moved copies are on the shop app's
   買いたい and 購入保留中 lists, and gone from the triage page.

## Scenario → test

Key: `360:` / `350:` / `180:` / `060:` the pgTAP file; `py:`
`tests/discover/test_runner.py`.

| Spec       | Scenario                                                  | Test                                                                                                                                                                 | Task |
| ---------- | --------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- |
| discovery  | A released volume of a series being bought becomes wanted | `360: A released volume of a series being bought becomes wanted`; `360: release: the copies moved, as returned…`; `py: test_turn_waits_expire` (1) (the report line) | 1, 2 |
| discovery  | Consecutive released volumes                              | `360: Consecutive released volumes`                                                                                                                                  | 1    |
| discovery  | A released volume of a series bought later is queued      | `360: A released volume of a series bought later is queued`                                                                                                          | 1    |
| discovery  | A moved copy, bought, was on the list                     | `350: A moved copy, bought, was on the list`                                                                                                                         | 1    |
| discovery  | A first volume is queued                                  | `360: A first volume is queued`                                                                                                                                      | 1    |
| discovery  | An unreleased volume stays pending                        | `360: An unreleased volume stays pending`; `360: release: the copies moved…` (not listed)                                                                            | 1    |
| discovery  | A volume without a release date stays pending             | `360: A volume without a release date stays pending`                                                                                                                 | 1    |
| discovery  | A loaded pending copy is left alone                       | `360: A loaded pending copy is left alone`                                                                                                                           | 1    |
| discovery  | The owner's decision stands                               | `360: The owner's decision stands`                                                                                                                                   | 1    |
| discovery  | Released copies move without NDL                          | `py: test_turn_waits_expire` part (1)                                                                                                                                | 2    |
| deployment | The worker cannot want on the owner's behalf              | `180: The worker cannot want on the owner's behalf` (existing)                                                                                                       | —    |
| deployment | The worker cannot add a publisher page source             | `180: The worker cannot add a publisher page source` (existing)                                                                                                      | —    |
| deployment | The worker cannot edit other columns                      | `180: The worker cannot edit other columns` (existing)                                                                                                               | —    |
| deployment | The worker can fill an ISBN                               | `180: The worker can fill an ISBN` (existing)                                                                                                                        | —    |
| deployment | The worker cannot change or clear an ISBN                 | `180: The worker cannot change an ISBN that is set`, `… cannot clear an ISBN` (existing)                                                                             | —    |
| deployment | The worker cannot set a copy's status directly            | `060: discovery_worker cannot change a 個別資料's status` (existing; ruling R2)                                                                                      | —    |
| deployment | The worker cannot move an unreleased copy                 | `360: An unreleased volume stays pending` (the call is made as `discovery_worker`; ruling R3)                                                                        | 1    |

17 scenarios, every one with a test: 10 in `ingestion/discovery`, 7 in
`platform/deployment`. Six are covered by existing tests unchanged.

## Rulings

Where this plan reads the design one way among several:

- **R1.** The report line is pinned in `test_turn_waits_expire` part (1), not in
  `test_report_lists_checked_failed_created` (D9): that test calls `runner.run`
  directly, and D4 puts the release step outside `runner.run`, so it could never
  see the line. `test_ndl_down_exits_zero_with_report` instead pins the
  nothing-moved day (Review Focus 5).
- **R2.** "The worker cannot set a copy's status directly" maps to the existing
  `060` assertion (an UPDATE of a `pending` copy's status as `discovery_worker`,
  42501 `permission denied for table 個別資料`). The privilege is the table's,
  so a discovered copy would fail the same way; D9's extra 360 assertion would
  catch nothing new.
- **R3.** "The worker cannot move an unreleased copy" says next week; the 360
  copy is released tomorrow in Japan, the nearer edge, judged by the same call
  as `discovery_worker`. A later date takes the same branch.
- **R4.** The 360 world adds three copies to D9's: 巻 10 released today (the
  `<=` edge and 巻次 order), B's 新装版 巻 7.5 (edition run), and 巻 16 without
  an origin (D1's "falls out"). It also sets the session zone. One world and one
  call still.
- **R5.** B's 単行本 巻 7 has only a `queued` copy, as the scenario says; the
  owned copy is in another edition run (巻 7.5, 新装版), which the rule must
  ignore.
- **R6.** `test_long_named_wait_stops_the_run`'s exact kind list is made
  date-proof now: from 2027-01-02 the OAI fixtures' volumes are released, and a
  CLI run that follows a harvest may move them.
- **R7.** `deploy/README.md` step 12 gains one paragraph on the release step and
  its log line, so the log reads clearly later. The D7 count stays out of it
  (D7: run once).
- **R8.** Migration `20261220000200`: `settle-kept-adds` plans `20261220000100`.

## Other open changes

- **settle-kept-adds (#281)**, migration `20261220000100`: no shared file but
  `manga.sql` (always regenerated) and the `scripts/discover/` folder (`adds.py`
  there, `release.py` and `__main__.py` here). Whichever merges second rebases,
  reruns `mise run db:dump` and `mise run db:test`, and its migration must sort
  after every migration already merged: if `settle-kept-adds` merges second, it
  renames its migration past `20261220000200` (its plan's own rule); if any
  other migration timestamped after `20261220000200` merges first, rename this
  one past it before merging (it is not deployed until then).
- **pwa-theme-and-icons (PR #317):** app files, `mise.toml` and
  `.github/workflows/stack.yml`; no file in common. If it merges first, rebase
  and wait for CI on the rebased branch.
- **receipt-details:** either order (proposal); this change reads its origins
  and purchase facts and changes neither.

## Sizing

| Task                                        | Size    |
| ------------------------------------------- | ------- |
| 1. Function, pgTAP 360 and 350, `manga.sql` | 2.5 h   |
| 2. `release.py`, the call, the runner tests | 1 h     |
| 3. ADR-003, README note, verification       | 30 min  |
| **Total**                                   | **4 h** |

The design's 3.75 h, plus verification. The owner's deploy steps are not in it.
