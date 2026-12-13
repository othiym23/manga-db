# authority-lookup-attempts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** `load:authority` remembers each 個人's last lookup and skips people
settled in the last 30 days, so the #75 backfill can run in chunks without
repeating work, and a 典拠ID taken mid-run becomes a review line (via the
SERIALIZABLE retry, with a defensive 23505 branch), not exit 1.

**Architecture:** A new table `authority_lookup_attempt`, one row per 個人,
holds the time, the outcome and the covered ISBNs. The run reads it to decide
whom to skip, and writes it in the same transaction as each decision (design
D1–D5).

**Tech Stack:** PostgreSQL 17 (Supabase), pgTAP, Python 3.14, psycopg 3, pytest.

**Spec:**
`openspec/changes/authority-lookup-attempts/specs/ingestion/airtable-loaders/spec.md`
(binding), `design.md` (D1–D7) and `proposal.md`.

## Global Constraints

- **Migrations:** a new migration only (ADR-005); never edit one that has been
  deployed. Regenerate `manga.sql` with `mise run db:dump`, never by hand.
- **Foreign keys** are `ON DELETE RESTRICT` (ADR-001). The table comment carries
  an `FD:` line (`supabase/tests/000_harness.test.sql`). Names are all-English,
  like `isbn_lookup_attempt` (ADR-008).
- **Wait:** 30 days, `ndl.RETRY_AFTER`. A `failed` outcome is always retried.
- **Outcome values:** `set`, `review`, `no-isbn`, `failed`.
- **Writes** run SERIALIZABLE and are retried on 40001 (ADR-007,
  `db.retry_serializable`).
- **Secrets:** no live NDL requests in tests. Never read `.env` or print a DSN
  with a password.
- **VCS:** commit with jj only. If `jj commit` hasn't finished after about a
  minute, stop and report "not committed". Format Markdown with
  `mise run format`.

## Review Focus

1. **A person whose ISBN set shrank** (a book deleted) stays skipped. The spec
   says a new ISBN brings someone back; a removed one must not. Test:
   `test_removed_isbn_keeps_the_skip` (Task 2).
2. **A failed run mid-person.** When the client gives up on person B's second
   ISBN, B is recorded `failed`, with only the ISBNs read before the failure,
   and the people after B are untouched. Test:
   `test_give_up_records_failed_and_leaves_the_rest` (Task 2).
3. **The person who got an ID from someone else** during the run
   (`decided is None`) gets no attempt row and no review line. Test:
   `test_person_given_an_id_meanwhile_writes_no_attempt` (Task 2).
4. **`--limit` with every candidate skipped** makes no request and still prints
   the summary with the skipped count. Test:
   `test_limit_with_everyone_skipped_makes_no_request` (Task 2).
5. **Rerunning the race's review.** The person recorded `review` after the race
   is skipped next run, like any other review. Test: assert it inside
   `test_id_taken_meanwhile_goes_to_review` (Task 3).

---

### Task 1: The table

**Files:**

- Create: `supabase/migrations/20261213000300_authority_lookup_attempts.sql`
- Create: `supabase/tests/190_authority_lookup_attempts.test.sql`
- Modify: `manga.sql` (via `mise run db:dump`)

**Interfaces:**

- Produces: table `authority_lookup_attempt`
  (`個人_id integer PK FK→個人 RESTRICT`, `attempted_at timestamptz NOT NULL`,
  `outcome text NOT NULL`, `isbns text[] NOT NULL DEFAULT '{}'`, `created_at`,
  `modified_at`), exactly as in design D1.

- [ ] **Step 1: Write `190_authority_lookup_attempts.test.sql`** (one
      transaction, `BEGIN; … ROLLBACK;`, following `180_discovery_workers`):
  - `has_table`, plus `col_type_is` for each column;
  - `fk_ok` to 個人;
  - `throws_ok` 23514 for outcome `'maybe'`, for `isbns = '{""}'` and for
    `isbns = '{NULL}'`;
  - `throws_ok` 23503 when deleting a 個人 that has an attempt (RESTRICT);
  - `table_privs_are` for `authenticated` `{SELECT}`, `discovery_worker` `{}`
    and `anon` `{}`;
  - `lives_ok` for an upsert as postgres, and that `modified_at` changes on
    update.
- [ ] **Step 2: Run `mise run db:test`.** Expected: 190 fails (no such table).
- [ ] **Step 3: Write the migration** per design D1: CHECKs, the
      `update_modified_at` trigger `set_authority_lookup_attempt_modified_at`,
      the comments with `FD: 個人_id -> attempted_at, outcome, isbns` citing
      "spec ingestion/airtable-loaders; design D1", REVOKE ALL from `anon` and
      `authenticated`, and GRANT SELECT to `authenticated`. Then run
      `mise run db:dump`.
- [ ] **Step 4: Run `mise run db:test`, then `mise run check:sql`.** Expected:
      everything passes, including the 000 harness.
- [ ] **Step 5: Commit:** `feat(schema): authority_lookup_attempt`.

### Task 2: Remember and skip

**Files:**

- Modify: `scripts/load/authority.py` (`run`, `_decide_one`, new helpers)
- Modify: `scripts/load/__main__.py` (`--all`, usage text)
- Test: `tests/load/test_authority.py`

**Interfaces:**

- Consumes: the Task 1 table; `ndl.RETRY_AFTER: timedelta`.
- Produces:
  - `authority.run(conn, client, report, limit: int | None, *, all_people: bool = False) -> None`;
  - `authority.record_attempt(conn, row_id: int, outcome: str, isbns: list[str]) -> None`,
    an upsert that doesn't commit;
  - summary line
    `authority: {set} set, {review} for review, {skipped} skipped (looked up recently)`.

Test helpers, added to `test_authority.py`:

- `attempt(dsn, name, outcome, days_ago, isbns)` inserts a row for the 個人
  with that 優先名称 at `now() - days_ago days`;
- `attempts(dsn)` returns `{優先名称: (outcome, sorted isbns)}`.

Each test asserts which ISBNs were requested with `SruSession.isbns()`.

- [ ] **Step 1: Write the failing tests:**
  - `test_recent_review_is_skipped` (scenario "A person looked up recently is
    skipped"): attempt `review` 10 days ago covering the person's only ISBN →
    `session.isbns() == []`, and the summary on stdout contains `1 skipped`.
  - `test_failed_lookup_is_retried`: attempt `failed` 1 day ago → the ISBN is
    requested.
  - `test_new_book_brings_person_back`: attempt `review` 10 days ago covering
    ISBN 1; the person has ISBNs 1 and 2 → both requested.
  - `test_old_attempt_is_looked_up_again`: attempt `review` 31 days ago →
    requested.
  - `test_all_ignores_history`: as the first test with `all_people=True` →
    requested.
  - `test_limit_counts_lookups`: three people, the first with a 10-day `review`
    attempt, `limit=2` → the second's and third's ISBNs are requested, the
    first's aren't.
  - `test_attempt_recorded_per_outcome`, covering design D3's table: after one
    run, `attempts()` shows `set` with its ISBN, `review` with its ISBNs,
    `no-isbn` with `[]`, and `failed` (status 500 for that ISBN, with retries
    exhausted) with the ISBN.
  - The Review Focus tests 1–4.
- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_authority.py -q`.
      Expected: the new tests fail. A test that tries to insert into the table
      won't fail, because Task 1 created it.
- [ ] **Step 3: Implement it** per design D2, D3 and D5:
  - Read the attempts once at the start into a dict. Decide each skip after
    reading the person's ISBNs; the condition is in design D2.
  - Count `limit` against people actually looked up.
  - Write `set` and `review` with `record_attempt` inside `_decide_one`'s
    transaction. Write `no-isbn` and `failed` in their own short transactions.
  - Add `--all` to the `authority` subparser, passed as `all_people`.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load/test_authority.py -q`.
      Expected: everything passes, including the existing tests.
- [ ] **Step 5: Commit:**
      `feat(load): load:authority remembers lookups and     skips recent ones`.

### Task 3: The race

**Files:**

- Modify: `scripts/load/authority.py` (`_decide_one`)
- Test: `tests/load/test_authority.py`

**Interfaces:**

- Consumes: Task 2's `record_attempt`.

- [ ] **Step 1: Write `test_id_taken_meanwhile_goes_to_review`** (scenario "A
      典拠ID taken meanwhile goes to review"):
  - Set-up: two people, A credited on the fixture ISBN, which gives `00960195`,
    and B with no books. Monkeypatch `authority.decide` with a wrapper that
    first commits `UPDATE 個人 SET 典拠ID = '00960195'` for B on a second
    connection, then returns the real result.
  - Assert: A's 典拠ID is NULL, B's is `00960195`, and `review(report)` has one
    line containing `00960195 is already on another 個人`.
  - Assert: `attempts()` shows A as `review`, and `lookup` returns normally (no
    exception, so the command's exit status is unaffected).
  - Assert: a second `lookup` makes no request (Review Focus 5).
- [ ] **Step 2: Run it.** Expected: it fails with `UniqueViolation`.
- [ ] **Step 3: Implement it** per design D4: a nested
      `with conn.transaction():` around the UPDATE. Catch
      `psycopg.errors.UniqueViolation`, and return
      `(None, [f"典拠ID {found} is already on another 個人: …"])`, the same
      wording as `decide`'s in-use line (reuse its formatting). Record the
      attempt as `review`.
- [ ] **Step 4: Run** the whole `uv run --locked pytest -q -m "not stack"` and
      `mise run check`. Expected: everything passes.
- [ ] **Step 5: Commit:**
      `fix(load): a 典拠ID taken meanwhile goes to     review`.

### Task 4: Deploy and the first chunks (owner present)

- [ ] **Step 1:** Over the tunnel, run `deploy:migrate -- --dry-run`. It should
      list only `20261213000300_authority_lookup_attempts.sql`. Then apply it.
- [ ] **Step 2:** From the main checkout, after merge (or this workspace before
      merge), run `env LOAD_DSN=… mise run load:authority -- --limit 40` at
      least an hour before 10:30 PST. Review the report.
- [ ] **Step 3:** Run a second chunk. Its summary counts the first chunk's
      unsettled people as skipped, and it requests no ISBN the first chunk
      covered (check `authority_lookup_attempt` read-only).
- [ ] **Step 4:** Update #75 with the chunk procedure, and file a follow-up
      issue for anything the run reveals.

## Scenario → test mapping

| Spec scenario                                      | Test                                                                                                                                 |
| -------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| A person looked up recently is skipped             | `test_authority.py::test_recent_review_is_skipped`                                                                                   |
| A failed lookup is retried                         | `test_authority.py::test_failed_lookup_is_retried`                                                                                   |
| A new book brings a person back                    | `test_authority.py::test_new_book_brings_person_back`                                                                                |
| A person looked up long ago is looked up again     | `test_authority.py::test_old_attempt_is_looked_up_again`                                                                             |
| The option ignores the history                     | `test_authority.py::test_all_ignores_history`                                                                                        |
| The limit counts lookups                           | `test_authority.py::test_limit_counts_lookups`                                                                                       |
| A 典拠ID taken meanwhile goes to review            | `test_authority.py::test_id_taken_meanwhile_goes_to_review` (40001 path); `test_unique_violation_on_set_goes_to_review` (23505 path) |
| (existing scenarios of the requirement, unchanged) | existing tests in `test_authority.py`, which still pass                                                                              |
