# Airtable Loaders Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Re-runnable loaders that bring
Airtable's 出版社, レーベル, 作品, 著者,
紙単行本 and 書籍 (plus covers and label marks) into the NCR2018 schema without
overwriting edits made in Postgres, recover ISBNs from URLs and NDL, and seed
discovery sources.

**Architecture:** A flat-module package `scripts/load/`, run as
`uv run --locked python scripts/load <command>`. Pure transforms turn Airtable
record dicts into `Desired` rows; one writer (`ledger.apply`) inserts, updates
or keeps each row, using a ledger in a new `ingest` schema that records what
Airtable said and what was written. Each source table loads in one SERIALIZABLE
transaction, retried on `40001`. The NDL lookup is a separate command over rows
already in the database.

**Tech Stack:** Python 3.14 (uv), pyairtable, psycopg 3, requests, pytest,
pgTAP, Docker (`supabase/postgres:17.12.0.006`), Supabase Storage API.

**Spec:** `openspec/changes/airtable-loaders/proposal.md`,
`specs/ingestion/airtable-loaders/spec.md` (43 scenarios),
`specs/catalog/collection-model/spec.md` (5 scenarios), and `design.md`. The
spec deltas are the authority; if this plan disagrees with them, fix the plan or
reopen Gate 1.

## Global Constraints

- Version control is jj: commit with `jj describe -m … && jj new`, never
  `git commit`. Each task ends with one commit whose message ends with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Schema changes are new files in `supabase/migrations/`
  (`<timestamp>_<name>.sql`); never edit a deployed migration. After any schema
  change run `mise run db:dump`, then `mise run db:test`. Never edit `manga.sql`
  by hand.
- Names follow ADR-008: all English snake_case or all Japanese (with glossary
  rows). This change adds only English names: schema `ingest`, tables
  `load_target`, `load_source`, function `is_owned`, enum value `superseded`.
- Every writing transaction is SERIALIZABLE (ADR-007) and is retried on SQLSTATE
  `40001`, at most 4 attempts.
- Secrets never appear on a command line, in output, or in a report: the
  database DSN comes from `LOAD_DSN`, Storage from `STORAGE_URL` and
  `STORAGE_SERVICE_KEY`, Airtable from `.env` (`AIRTABLE_PAT`, `BASE_ID`) via
  `load_dotenv()` called only inside `main()`. Importing any module must not
  read the environment or `.env` (the existing
  `test_*_import_does_not_touch_env` pattern).
- Never read or print `.env`. Tests use sentinel credentials.
- ISBNs are stored as 13 digits; the database's `isbn_normalize` trigger also
  normalizes. Use the same normalization in Python and test it against the
  database function.
- Every Markdown file is formatted with `mise run format`; `mise run check`
  passes before each commit. `uv run --locked pytest` passes before each commit;
  Docker tests carry `@pytest.mark.docker`, stack tests `@pytest.mark.stack`.
- Directory listings and Airtable result order are never trusted: sort by
  Airtable record ID wherever order decides an outcome
  (`~/.claude/rules/directory-listing-order.md`).
- Airtable field names are as in `airtable_schema.json` (unchanged since
  2026-12-04). Field values used: see each task.

## Review Focus

1. **Full-width and circled digits in volume titles**
   (`めぞん一刻（ワイド版）①`, `小説 とんがり帽子のアトリエ １`): a reasonable
   person expects edition stripping and novelization 巻 removal to work on them.
   Pinned in Task 9 (`test_edition_marker_with_circled_number`,
   `test_novelization_title_drops_fullwidth_number`).
2. **A volume on a non-Japanese, non-English-speaking publisher** (Airtable
   allows France; the `language` enum has no French; no such volume exists
   today): expect it skipped and reported, not silently loaded as English.
   Pinned in Task 9 (`test_volume_on_french_publisher_is_skipped`).
3. **A run interrupted after uploads but before commit** (tunnel drop): expect
   the next run to create the missing rows without re-uploading. Pinned in Task
   11 (`test_uploaded_file_without_row_gets_its_row`).
4. **NDL titles that differ only in spacing or width** (`ダンダダン 27`,
   `ダンダダン２７`, full-width space): expect them to match the same 巻次,
   while spin-offs (`ダンダダンダイズカン`) never match. Pinned in Task 12
   (`test_volume_from_title_variants`, `test_spinoff_never_matches`).
5. **The same Airtable record loaded twice in one run** (a 作品 linked from many
   volumes, a credit shared by twins): expect one row and several ledger
   sources, not duplicate inserts. Pinned in Task 4
   (`test_two_sources_one_target`).

---

## File structure

| Path                                                                                                   | Responsibility                                                              |
| ------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------- |
| `supabase/migrations/20261207000100_superseded_status.sql`                                             | `superseded`, `is_owned()`, owned set used in 4 places                      |
| `supabase/migrations/20261207000200_ingest_ledger.sql`                                                 | `ingest` schema, `load_target`, `load_source`                               |
| `supabase/tests/150_superseded.test.sql`, `160_ingest_ledger.test.sql`                                 | pgTAP for the two migrations                                                |
| `scripts/db/lib.sh`, `scripts/db/identifiers.sql`, `supabase/tests/000_harness.test.sql`               | dump and harness cover `ingest`                                             |
| `scripts/load/__main__.py`                                                                             | CLI: `load`, `isbn`                                                         |
| `scripts/load/config.py`                                                                               | table names, country map, imprint and English-edition tables, JP-exit hosts |
| `scripts/load/report.py`                                                                               | review items, CSV, counts, exit status                                      |
| `scripts/load/db.py`                                                                                   | connect, `retry_serializable`                                               |
| `scripts/load/source.py`                                                                               | fetch Airtable tables (only I/O against Airtable)                           |
| `scripts/load/ledger.py`                                                                               | `Desired`, `apply`, `report_gone`                                           |
| `scripts/load/publishers.py`, `stores.py`, `labels.py`, `people.py`, `works.py`, `volumes.py`          | per-table transforms and load steps                                         |
| `scripts/load/access_points.py`                                                                        | access-point building and collision qualifiers                              |
| `scripts/load/isbn.py`                                                                                 | ISBN from URLs, ISBN-10 → 13, normalization                                 |
| `scripts/load/storage.py`                                                                              | download, hash, upload, link rows                                           |
| `scripts/load/ndl.py`                                                                                  | NDL OpenSearch client, parser, matcher, `isbn` command                      |
| `tests/load/conftest.py`                                                                               | `migrated_db` fixture, record builders                                      |
| `tests/load/test_*.py`                                                                                 | one file per module                                                         |
| `tests/load/fixtures/ndl/*.xml`                                                                        | recorded live NDL replies                                                   |
| `mise.toml`                                                                                            | tasks `load`, `load:isbn`                                                   |
| `deploy/README.md`, `CLAUDE.md`                                                                        | running loads against euterpe                                               |
| removed: `scripts/migrate-publishers.py`, `scripts/migrate-stores.py`, `tests/test_migrate_scripts.py` | ported into the package                                                     |

---

### Task 1: `superseded` status, owned set defined once

**Files:**

- Create: `supabase/migrations/20261207000100_superseded_status.sql`,
  `supabase/tests/150_superseded.test.sql`
- Modify: `manga.sql` (via `mise run db:dump` only)

**Interfaces:**

- Produces: enum value `item_status 'superseded'`; SQL function
  `is_owned(item_status) RETURNS boolean` (IMMUTABLE, true for `purchased`,
  `shelved`, `boxed`, `stored`, `superseded`). `edition_run_holdings`,
  `content_coverage`, `contents_unknown` and `duplicate_content()` use it.

- [ ] **Step 1: Write the failing pgTAP test** `150_superseded.test.sql`
      (`BEGIN; … ROLLBACK;`), covering the collection-model delta's scenarios:
  - `superseded` is a value of `item_status` (`enum_has_labels` includes it) and
    a 個別資料 with status `superseded` inserts and reads back.
  - `is_owned('superseded')` and `is_owned('stored')` are true;
    `is_owned('want')` and `is_owned('duplicate')` are false.
  - Owned count derived from copies: 巻 1–3, 巻 1 and 2 `shelved`, 巻 3 only
    `want` → `edition_run_holdings.所蔵 = 2`.
  - Duplicate copies count once: 巻 1 with two `shelved` → contributes 1.
  - Runs counted separately: 10 regular `shelved` + 2 文庫版 `shelved` → 10
    and 2.
  - Superseded copies count as owned: 巻 1 `superseded`, 巻 2 `shelved` → 2.
  - A 巻 whose only copy is `superseded` counts as covered in `content_coverage`
    (same fixture as the 030 contents test, one copy changed to `superseded`).

- [ ] **Step 2: Run it and watch it fail**

  Run: `mise run db:test` Expected: FAIL in `150_superseded`
  (`invalid input value for enum item_status: "superseded"`).

- [ ] **Step 3: Write the migration.**
      `ALTER TYPE item_status ADD VALUE     'superseded' AFTER 'stored';` cannot
      be used in the same transaction as the new value, so create `is_owned`
      with a `status::text IN (…)` body, then `CREATE OR REPLACE` the three
      views and `duplicate_content()` with `is_owned(c.status)` in place of each
      literal list (copy each current definition from `manga.sql`, change only
      the predicate).
      `COMMENT ON FUNCTION is_owned IS 'The owned set: purchased, shelved, boxed, stored, superseded (ADR-001 §7; airtable-loaders)'`.

- [ ] **Step 4: Regenerate and run**

  Run: `mise run db:dump && mise run db:test` Expected: PASS, snapshot current.
  `grep -c u30A0 manga.sql` still 1.

- [ ] **Step 5: Commit** —
      `feat(schema): superseded status; owned set     defined once (is_owned)`.

### Task 2: `ingest` ledger schema

**Files:**

- Create: `supabase/migrations/20261207000200_ingest_ledger.sql`,
  `supabase/tests/160_ingest_ledger.test.sql`
- Modify: `scripts/db/lib.sh:71` (`dump_schema`: add `--schema=ingest`),
  `supabase/tests/000_harness.test.sql` (every `'public'::regnamespace` check of
  keys, `FD:` lines, RESTRICT and naming becomes
  `IN ('public'::regnamespace, 'ingest'::regnamespace)`; the anon/grant checks
  stay on `public`), `scripts/db/identifiers.sql` (include `ingest`),
  `tests/tooling/test_db_tasks.py`

**Interfaces:**

- Produces:
  - `ingest.load_target (target_table text, target_key jsonb, from_source jsonb NOT NULL, written jsonb NOT NULL, written_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (target_table, target_key))`
  - `ingest.load_source (source_table text, source_record text, target_table text, part text NOT NULL DEFAULT '', target_key jsonb NOT NULL, PRIMARY KEY (source_table, source_record, target_table, part), FOREIGN KEY (target_table, target_key) REFERENCES ingest.load_target ON DELETE RESTRICT)`
  - CHECKs: `source_record ~ '^rec[A-Za-z0-9]{14}$'`, `target_table <> ''`.
  - `COMMENT ON TABLE` for each, with `FD:` lines as the harness expects, and a
    note that the ledger is invisible to PostgREST (`PGRST_DB_SCHEMAS: public`).
  - `REVOKE ALL ON SCHEMA ingest FROM PUBLIC`; no grants to `anon`,
    `authenticated`, `discovery_worker`, `service_role`.

- [ ] **Step 1: Write failing tests.**
  - pgTAP `160_ingest_ledger.test.sql`: `has_table('ingest','load_target')`,
    `has_table('ingest','load_source')`, `col_is_pk` for both keys, `fk_ok` from
    `load_source` to `load_target`, a `load_source` row whose `target_key` has
    no `load_target` fails with `23503`,
    `ok(NOT has_schema_privilege('authenticated','ingest','USAGE'))` and the
    same for `anon`, `discovery_worker`.
  - pytest `test_db_tasks.py::test_dump_includes_ingest`: after `db:dump` in a
    scratch copy, the snapshot contains `CREATE TABLE ingest.load_target`.
  - pytest `test_db_tasks.py::test_harness_checks_ingest_keys`: a migrations dir
    with an extra `ingest.t (id serial PRIMARY KEY, x text)` table (no natural
    key) makes `db:test --migrations DIR` fail naming `ingest.t` (follow the
    existing `test_anon_check_names_*` pattern).

- [ ] **Step 2: Run and watch them fail**

  Run:
  `mise run db:test; uv run --locked pytest tests/tooling/test_db_tasks.py -k "ingest" -v`
  Expected: FAIL (`schema "ingest" does not exist`; dump lacks `ingest`).

- [ ] **Step 3: Write the migration, widen the dump and the harness.**

- [ ] **Step 4: Run**

  Run:
  `mise run db:dump && mise run db:test && uv run --locked pytest tests/tooling -q`
  Expected: PASS.

- [ ] **Step 5: Commit** —
      `feat(schema): ingest load ledger; harness and dump     cover ingest`.

### Task 3: Loader package skeleton: config, report, retry, CLI, tasks

**Files:**

- Create: `scripts/load/__main__.py`, `config.py`, `report.py`, `db.py`,
  `source.py`; `tests/load/conftest.py`, `tests/load/test_report.py`,
  `tests/load/test_db.py`, `tests/load/test_cli.py`
- Modify: `mise.toml`, `tests/tooling/test_repo_tasks.py` (if it asserts the
  task list)

**Interfaces:**

- Produces:
  - `report.Kind` (StrEnum): `SKIPPED`, `MERGED`, `UNRESOLVED`, `KEPT_EDITED`,
    `KEPT_DELETED`, `MOVED`, `GONE`, `UNKNOWN_CREDIT`, `COPY_PAIRING`,
    `SUPERSEDED`, `EDITION_FROM_TITLE`, `ENGLISH_EDITION_UNKNOWN`,
    `ISBN_CONFLICT`, `ISBN_REVIEW`, `TWIN_DISAGREES`.
    `FAILING = {SKIPPED, MERGED, UNRESOLVED}`.
  - `report.Report`:
    `add(kind: Kind, source_table: str, source_record: str, target: str = "", detail: str = "", candidates: str = "") -> None`;
    `counts() -> dict[Kind, int]`; `write_csv(directory: Path) -> Path` (file
    `data/review/load-<UTC timestamp>.csv`, header
    `kind,source_table,source_record,target,detail,candidates`);
    `exit_status(allow_skips: bool) -> int` (1 if any FAILING item and not
    `allow_skips`, else 0).
  - `db.connect(dsn: str) -> psycopg.Connection` (autocommit off,
    `default_transaction_isolation` left to the role: SERIALIZABLE);
    `db.retry_serializable[T](work: Callable[[], T], attempts: int = 4) -> T`.
  - `source.fetch(api: pyairtable.Api, base_id: str, tables: Sequence[str]) -> dict[str, list[dict]]`
    (records sorted by `id`).
  - `config`: `AIRTABLE_TABLES` (name → table id from `airtable_schema.json`),
    `COUNTRY_MAP` (`日本`→`jp`, `USA`→`us`, `France`→`fr`, `Canada`→`ca`,
    `UK`→`uk`), `LANGUAGE_FOR_COUNTRY` (`jp`→`ja`, `us`/`ca`/`uk`→`en`; others
    absent), `IMPRINT_EDITION` (`Hero Bunko`, `Sneaker Bunko`,
    `講談社青い鳥文庫 / Aoitori Bunko`, `ASCII Media Works` → `文庫版`; default
    `単行本`), `ENGLISH_EDITIONS` (`("めぞん一刻", "Collector’s Edition")` →
    `ワイド版`; match on both apostrophes), `JP_EGRESS_HOSTS` (`s-manga.net`,
    `melonbooks.co.jp`, `animate-onlineshop.jp`; comment citing
    `docs/domain/source-access.md`).
  - CLI: `python scripts/load load [--only TABLE …] [--allow-skips]` and
    `python scripts/load isbn [--limit N]`. `mise run load` and
    `mise run load:isbn` wrap them (`uv run --locked python scripts/load …`).
  - `tests/load/conftest.py`: inserts `scripts/load` on `sys.path`; fixture
    `migrated_db` (function scope; `start_postgres` from
    `tests/deploy/conftest.py` + `migrate.main` with `--dsn`, as `storage_db`
    does) yielding a DSN; helper `rec(id_suffix: str, **fields) -> dict`
    returning `{"id": "rec" + id_suffix.rjust(14, "0"), "fields": fields}`.

- [ ] **Step 1: Write failing tests.**

  ```python
  def test_skips_fail_unless_allowed():
      r = Report(); r.add(Kind.SKIPPED, "紙単行本", "rec00000000000001", detail="no レーベル")
      assert r.exit_status(allow_skips=False) == 1
      assert r.exit_status(allow_skips=True) == 0   # --allow-skips lets a run with skips pass
  def test_informational_kinds_do_not_fail():
      r = Report(); r.add(Kind.KEPT_EDITED, "出版社", "rec00000000000001")
      assert r.exit_status(allow_skips=False) == 0
  def test_csv_lists_every_item(tmp_path): ...  # 2 items → 3 lines, header exact
  def test_retry_serializable_retries_40001():   # A serialization failure is retried
      calls = []
      def work():
          calls.append(1)
          if len(calls) == 1: raise psycopg.errors.SerializationFailure()
          return "ok"
      assert retry_serializable(work) == "ok" and len(calls) == 2
  def test_retry_gives_up_after_four(): ...      # 4 failures → raises
  def test_import_does_not_touch_env(monkeypatch): ...  # every module in scripts/load
  def test_credentials_stay_out_of_output(tmp_path, capsys, monkeypatch):
      # Credentials stay out of the output: run main(["load", "--only", "出版社"])
      # with AIRTABLE_PAT="patSENTINEL…", LOAD_DSN with password "pwSENTINEL",
      # STORAGE_SERVICE_KEY="skSENTINEL", Airtable faked to return one record and
      # LOAD_DSN pointing at an unreachable port; assert no sentinel in
      # captured stdout/stderr or in any file under tmp_path/data/review.
  ```

- [ ] **Step 2: Run and watch them fail**

  Run: `uv run --locked pytest tests/load -q` Expected: FAIL
  (`ModuleNotFoundError: report`).

- [ ] **Step 3: Implement the modules and the mise tasks.** Connection errors
      print the host and port only (never the DSN).

- [ ] **Step 4: Run**

  Run: `uv run --locked pytest tests/load -q && mise run check` Expected: PASS.

- [ ] **Step 5: Commit** —
      `feat(load): loader package skeleton, report, retry,     CLI`.

### Task 4: The ledger writer

**Files:**

- Create: `scripts/load/ledger.py`, `tests/load/test_ledger.py`

**Interfaces:**

- Consumes: `report.Report`, `report.Kind`, the `ingest` tables (Task 2).
- Produces:

  ```python
  @dataclass(frozen=True)
  class Desired:
      source_table: str            # Airtable table name, e.g. "紙単行本"
      source_record: str           # "rec…"
      target_table: str            # e.g. "体現形"
      part: str                    # "" unless one record yields several rows of target_table
      natural: dict[str, Any]      # natural-key columns → values, to find an existing row
      values: dict[str, Any]       # every managed column → value (includes natural)
      sticky: frozenset[str] = frozenset()  # written once, never updated (access points)

  def apply(conn, desired: Sequence[Desired], report: Report) -> dict[tuple[str, str, str, str], dict[str, Any]]
      # returns (source_table, source_record, target_table, part) → target primary key
  def report_gone(conn, source_table: str, seen: set[str], report: Report) -> None
  def pk_columns(conn, table: str) -> list[str]   # from pg_index, cached
  ```

- `apply` algorithm (per `Desired`, in the given order):
  1. Look up `load_source` by
     `(source_table, source_record, target_table, part)`.
  2. **Found:** read the row's managed columns by primary key.
     - Row gone → `KEPT_DELETED`, skip.
     - Any column in `written` differs from the row (text compare, NULL-safe) →
       `KEPT_EDITED`, skip.
     - `values` equals `from_source` → nothing.
     - Otherwise build the update: columns whose `values` differ from
       `from_source`, minus `sticky` columns, minus columns whose new value is
       `None` while `written` holds a value. If the update changes a `natural`
       column and another row already has the new natural key → `MOVED`, skip.
       Else `UPDATE`, set `from_source = values`, merge the update into
       `written`.
  3. **Not found:** find a row by `natural` (`IS NOT DISTINCT FROM` per column).
     - Exists → add a `load_source` row pointing at it; create its `load_target`
       (`written` = the row's current managed values, `from_source` = `values`)
       if missing. No update.
     - Absent → `INSERT … RETURNING` primary key; insert `load_target`
       (`from_source = written = values`) and `load_source`.
  - `report_gone`: every `load_source` of `source_table` whose `source_record`
    is not in `seen` → `GONE` (once per record).

- [ ] **Step 1: Write failing Docker tests** (`migrated_db`; target 出版社,
      natural `native_name`, managed `native_name, english_name, country`):

  ```python
  def test_rerun_without_changes_is_noop(migrated_db):           # A re-run with no changes is a no-op
      # apply twice; second time: no INSERT/UPDATE (pg_stat_user_tables n_tup_ins/n_tup_upd unchanged
      # for 出版社 and ingest tables), report empty
  def test_airtable_fix_reaches_untouched_row(migrated_db): ...  # english_name changed in values → updated
  def test_edit_in_postgres_survives(migrated_db): ...            # UPDATE 出版社 by hand, values also change → kept, KEPT_EDITED
  def test_row_deleted_in_postgres_stays_deleted(migrated_db): ...# DELETE row; rerun → not re-inserted, KEPT_DELETED
  def test_new_record_is_inserted_on_rerun(migrated_db): ...
  def test_state_lives_in_database(migrated_db, tmp_path, monkeypatch):
      # Load state lives with the database: chdir to an empty tmp_path between runs; second run no-op
  def test_empty_airtable_value_never_blanks_written(migrated_db): ...
      # written english_name set by a "loader step" (UPDATE row + written) while values=None → kept
  def test_sticky_column_never_updated(migrated_db): ...
  def test_two_sources_one_target(migrated_db): ...              # Review Focus 5: same natural, two records → 1 row, 2 load_source
  def test_moved_natural_key_is_reported(migrated_db): ...
  def test_gone_record_is_reported(migrated_db): ...              # report_gone → GONE, row still present
  ```

- [ ] **Step 2: Run and watch them fail**

  Run: `uv run --locked pytest tests/load/test_ledger.py -q` Expected: FAIL
  (`ModuleNotFoundError: ledger`).

- [ ] **Step 3: Implement `ledger.py`.** Identifiers are quoted with
      `psycopg.sql.Identifier`; `target_key` is `{"id": 5}` or
      `{"表現形_id": 1, "edition_type": "単行本"}`; jsonb values are
      JSON-serialized with dates as ISO strings.

- [ ] **Step 4: Run**

  Run: `uv run --locked pytest tests/load/test_ledger.py -q` Expected: PASS.

- [ ] **Step 5: Commit** — `feat(load): ledger writer keeps Postgres edits`.

### Task 5: 出版社 and store loaders on the ledger

**Files:**

- Create: `scripts/load/publishers.py`, `scripts/load/stores.py`,
  `tests/load/test_publishers.py`, `tests/load/test_stores.py`
- Delete: `scripts/migrate-publishers.py`, `scripts/migrate-stores.py`,
  `tests/test_migrate_scripts.py` (port every test that still applies), and
  `data/id-maps` references in docs.

**Interfaces:**

- Consumes: `ledger.apply`, `ledger.report_gone`, `Report`,
  `config.COUNTRY_MAP`.
- Produces:
  - `publishers.plan(records: list[dict], report: Report) -> list[Desired]`
    (target 出版社; natural `native_name`; `english_name` falls back to
    `native_name`; blank 会社名 → `SKIPPED`; same `native_name` twice →
    `MERGED`).
  - `publishers.plan_relationships(records, ids, report) -> list[Desired]`
    (target `publisher_relationships`; parent not loaded → `UNRESOLVED`).
  - `publishers.load(conn, records, report) -> dict[str, int]` (Airtable id →
    出版社.id); `stores.plan`, `stores.load` likewise (the existing store
    mapping).
- The CLI runs these first (`--only 出版社`, `--only 販売店`).

- [ ] **Step 1: Port the transform tests** from `tests/test_migrate_scripts.py`
      unchanged in meaning, and add:

  ```python
  def test_unresolved_parent_fails_run(migrated_db):  # An unresolved parent company fails the run
      # parent link to a record not in the batch → Report has UNRESOLVED; exit_status(False) == 1
  def test_publisher_edit_survives_rerun(migrated_db):  # The publisher and store loaders follow the same rule
  def test_store_edit_survives_rerun(migrated_db): ...
  ```

- [ ] **Step 2: Run and watch them fail.** Expected: FAIL (`publishers`
      missing).
- [ ] **Step 3: Implement**, removing the old scripts.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -q && mise run check`.
      Expected: PASS.
- [ ] **Step 5: Commit** —
      `feat(load): publishers and stores on the ledger     (fixes #15, #16)`.

### Task 6: レーベル → シリーズ, 著者 → 個人, access points

**Files:**

- Create: `scripts/load/labels.py`, `scripts/load/people.py`,
  `scripts/load/access_points.py`, tests for each.

**Interfaces:**

- Produces:
  - `access_points.assign(base: dict[str, str], taken: set[str]) -> dict[str, str]`:
    Airtable id → access point. Records are processed in sorted id order; a base
    already in `taken` (from the database) or earlier in the batch gets
    `" (2)"`, `" (3)"`, … The stored value never changes on re-runs (the column
    is `sticky`).
  - `labels.plan(records, publisher_ids: dict[str, int], report) -> list[Desired]`:
    target シリーズ; `name` = `imprint name` or else `spine text`; natural
    `(出版社_id, name)`; no 出版社 → `UNRESOLVED`; `homepage_url` = `web home`.
    The レーベルロゴ attachments are handled in Task 11.
  - `people.plan(records, taken: set[str], report) -> list[Desired]`: target
    個人; `優先名称` = `名前`, `優先名称の読み` = `ヨミ`,
    `優先名称_ローマ字読み形` = `romaji name`, `circle_names` = [`サークル`]
    when set, `pseudonyms` = [`doujinshi pseudonym`] when set, URL columns from
    `Baka Updates`, `Bsky`, `X`, `Pixiv`, `BOOTH`; access point = `名前`,
    sticky.
  - `labels.load`, `people.load(conn, records, report) -> dict[str, int]`.

- [ ] **Step 1: Write failing tests.**

  ```python
  def test_access_point_collision_gets_qualifier():
      assert assign({"recA": "山田太郎", "recB": "山田太郎"}, set()) == {"recA": "山田太郎", "recB": "山田太郎 (2)"}
  def test_access_point_collision_with_database():
      assert assign({"recA": "X"}, {"X"}) == {"recA": "X (2)"}
  def test_access_points_stable_across_reruns(migrated_db): ...   # Access points are stable across re-runs
      # load two colliding people, swap Airtable order, reload: both keep their first access point
  def test_label_without_publisher_is_unresolved(): ...
  def test_person_row_maps_fields(): ...
  ```

- [ ] **Step 2: Run and watch them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -q`. Expected: PASS.
- [ ] **Step 5: Commit** — `feat(load): labels, people and access points`.

### Task 7: 作品 → 著作, 表現形, edition_run, discovery_source

**Files:**

- Create: `scripts/load/works.py`, `tests/load/test_works.py`

**Interfaces:**

- Consumes: `access_points.assign`, people ids, publisher ids, label ids,
  `config.JP_EGRESS_HOSTS`, `config.LANGUAGE_FOR_COUNTRY`.
- Produces:
  - `works.split_edition(title: str) -> tuple[str, str | None]`: strips a
    trailing parenthesized edition (`（…完全版）`, `（新装版）`, `（ワイド版）`,
    `（愛蔵版）`, `（文庫版）`; half- or full-width parentheses, optional
    publisher name before the edition word) → `(title, edition_type)`. Unknown
    parenthesized text is kept in the title.
  - `works.plan(works, volumes_by_work, people_ids, report) -> WorkPlan` with
    fields `著作: list[Desired]`, `表現形: list[Desired]`,
    `edition_run: list[Desired]`, `discovery_source: list[Desired]`, and
    `work_key: dict[str, str]` (作品 id → the 著作 it loads into;
    edition-in-name
    作品 point at the original's id when one exists). `volumes_by_work` (作品 id
    → its 紙単行本 and 書籍 records) supplies the first creator (lowest 巻次,
    ties by record id) and whether English volumes exist.
  - Rules: 著作 title = stripped 原題; 連載状況 `完結` if `完結` else `連載中`;
    `mangaupdates_url` = `Baka Updates`; notes = `Notes` (rich text kept as
    Markdown). Japanese 表現形 (`ja`, `is_original`) always; English 表現形
    (`en`, title `licensed title`) when `licensed?` or any volume's label's
    出版社 maps to `en`. Access points: 著作 `<個人 AP>. <title>` or `<title>`;
    表現形 `<著作 AP>. 日本語` / `. 英語`; both sticky. edition_run per run the
    volumes will use (Task 9 supplies the run list through `volumes_by_work`;
    Task 7 creates the 作品-level run: 単行本 or the stripped edition) with
    `既刊` = `日本版既刊` / `英語版既刊`. discovery_source for `JP series page`:
    kind `publisher_series_page`, locator the URL, `needs_jp_egress` when
    `urlsplit(url).hostname` equals or ends with `.` + a host in
    `JP_EGRESS_HOSTS`.
  - Every edition-in-name 作品 → `EDITION_FROM_TITLE` in the report.

- [ ] **Step 1: Write failing tests.**

  ```python
  def test_split_edition():
      assert split_edition("花とみつばち（小学館完全版）") == ("花とみつばち", "完全版")
      assert split_edition("レッド：1969~1972（新装版）") == ("レッド：1969~1972", "新装版")
      assert split_edition("ゆるキャン△") == ("ゆるキャン△", None)
  def test_kanzenban_without_original_becomes_own_work(): ...   # A 完全版 作品 without an original becomes its own 著作
  def test_shinsoban_joins_its_original(): ...                  # A 新装版 作品 joins its original
  def test_colliding_work_access_points(): ...                  # Colliding access points get qualifiers (2nd ends "(2)")
  def test_kanketsu_maps_to_renzai_jokyo(): ...
  def test_english_expression_when_licensed_or_english_volumes(): ...
  def test_series_page_becomes_source(): ...                    # A series page becomes a source (example-publisher.jp)
  def test_geoblocked_host_is_flagged(): ...                    # https://www.s-manga.net/… → needs_jp_egress True
  ```

- [ ] **Step 2: Run and watch them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -q`. Expected: PASS.
- [ ] **Step 5: Commit** —
      `feat(load): works, expressions, runs, discovery     seeds`.

### Task 8: ISBNs from URLs

**Files:**

- Create: `scripts/load/isbn.py`, `tests/load/test_isbn.py`

**Interfaces:**

- Produces: `isbn.isbn10_to_13(s: str) -> str`;
  `isbn.is_valid13(s: str) -> bool`; `isbn.normalize(s: str) -> str | None`
  (NFKC, strip `ISBN`, hyphens, spaces; ISBN-10 → 13; None if invalid);
  `isbn.from_urls(amazon: str | None, publisher: str | None) -> tuple[str | None, bool]`
  → `(isbn, conflict)`: Amazon `/dp/<10 chars>` valid ISBN-10 → 13; publisher
  URL: first `97[89]\d{10}` (after removing hyphens) that is valid; both present
  and different → `(None, True)`.

- [ ] **Step 1: Write failing tests.**

  ```python
  def test_amazon_isbn10_becomes_13():   # An Amazon ISBN-10 becomes the ISBN-13
      assert from_urls("https://www.amazon.co.jp/dp/4088820797", None) == ("9784088820798", False)
  def test_non_isbn_asin_yields_nothing():   # A non-ISBN ASIN yields nothing
      assert from_urls("https://www.amazon.co.jp/dp/B0ABCDEFGH", "https://example.jp/book/1") == (None, False)
  def test_conflicting_urls():               # Conflicting URL ISBNs go to review
      assert from_urls("https://www.amazon.co.jp/dp/4088820797",
                       "https://example.jp/9784088854083") == (None, True)
  def test_publisher_url_isbn13(): ...
  def test_normalize_matches_database(migrated_db):
      # for each of "978-4-08-882079-8", "ISBN978-4-08-882079-8", "４０８８８２０７９７", "4088820797":
      # normalize(x) == SELECT isbn_normalize(x) (where the DB accepts it; the ISBN-prefix case
      # documents #22: Python accepts, DB raises 22023 → assert only Python's result)
  ```

- [ ] **Step 2: Run and watch them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run --locked pytest tests/load/test_isbn.py -q`.
      Expected: PASS.
- [ ] **Step 5: Commit** — `feat(load): ISBN recovery from URLs`.

### Task 9: Volume planning (pure): editions, copies, merges, novelizations, credits

**Files:**

- Create: `scripts/load/volumes.py` (planning half),
  `tests/load/test_volume_plan.py`

**Interfaces:**

- Consumes: `isbn.from_urls`, `works.split_edition`, `config.IMPRINT_EDITION`,
  `config.ENGLISH_EDITIONS`, `config.LANGUAGE_FOR_COUNTRY`.
- Produces:

  ```python
  @dataclass(frozen=True)
  class Volume:                  # one Airtable 紙単行本 or 書籍 record, resolved
      source_table: str          # "紙単行本" | "書籍"
      record_id: str
      work_id: str               # Airtable 作品 id it loads under (after novelization split: "novel:" + 作品 id)
      title: str                 # 単行本のタイトル
      language: str              # "ja" | "en"
      edition_type: str          # edition_type enum value
      巻次: str                  # "3", "8.5", "1" for single-volume
      版表示: str                # "通常版" | "特装版" | …
      label_id: str              # Airtable レーベル/インプリント id
      publisher_id: str          # Airtable 出版社 id (the label's)
      isbn: str | None
      status: str                # item_status value after duplicate mapping
      read_status: str
      creators: tuple[tuple[str, str], ...]   # (Airtable 著者 id, 関連指示子)

  @dataclass(frozen=True)
  class Edition:                 # one future 体現形
      volumes: tuple[Volume, ...]    # copies, primary first (non-duplicate, then record id)

  def resolve(record: dict, source_table: str, ctx: Lookups, report: Report) -> Volume | None
  def group_editions(volumes: Sequence[Volume], report: Report) -> list[Edition]
  def format_巻次(n: float | int | None) -> str
  def volume_edition(title: str, work_title: str, language: str, imprint: str | None, source_table: str) -> tuple[str, str]
      # → (edition_type, 版表示)
  ```

  `Lookups` holds the Airtable label → (出版社 id, country, imprint name) map,
  the 作品 → title map, and the set of 作品 ids that have 紙単行本.

- Rules (spec "Values Airtable lacks…", design §3):
  - `format_巻次`: `3.0` → `"3"`, `8.5` → `"8.5"`, `None` → `"1"`.
  - `volume_edition`: a parenthesized edition in the work title or volume title
    (via `split_edition`, NFKC first so `①` and `（` normalize) sets the edition
    type; `（特装版）` sets 版表示 `特装版`; an English title containing an
    `ENGLISH_EDITIONS` phrase for its work sets that edition type, and an
    English title containing "Edition" not in the table → report
    `ENGLISH_EDITION_UNKNOWN` (edition stays 単行本); 書籍 use
    `IMPRINT_EDITION`.
  - Language: label's 出版社 country through `LANGUAGE_FOR_COUNTRY`; absent →
    `SKIPPED` ("no language for country fr").
  - No label → `SKIPPED`.
  - `duplicate`: a twin is another record with the same 作品, 巻次 and label.
    With a twin → status stays `duplicate` and `COPY_PAIRING`; without → status
    `superseded` and `SUPERSEDED`.
  - `group_editions`: key
    `(work_id, language, edition_type, 巻次, publisher_id, 版表示)`. Within a
    key, sub-group by ISBN when present; records with the same ISBN, or the same
    NFKC title, are copies (`COPY_PAIRING` when more than one); records left
    with different titles and no shared ISBN → `MERGED` (each listed) and none
    of them loads.
  - Novelization: a 書籍 whose 作品 is in the has-紙単行本 set gets `work_id`
    `"novel:" + 作品 id` and the novel title = its title with a trailing volume
    number (half- or full-width digits) removed.
  - Credits: 紙単行本 `著者` → `("…", "unknown")` (report `UNKNOWN_CREDIT` once
    per 著作 and 個人); 書籍 `作家` → `著者`, `挿絵画家` → `挿絵者`.
  - Status: the Airtable value as is (after the duplicate mapping); every
    Airtable status is an `item_status` value. `read?`: `unread` → `unread`,
    `EN scanlation` → `read in scanlation`, `EN licensed` → `read licensed`,
    `日本語` → `read in Japanese`; 書籍 → `unread`.

- [ ] **Step 1: Write failing tests** (record builders from `conftest.rec`):

  ```python
  def test_japanese_volume_resolves(): ...            # part of A Japanese volume loads into all five levels
  def test_english_volume_language(): ...             # An English volume loads under the English 表現形 (USA label → "en")
  def test_duplicate_with_twin_is_copy_two(): ...     # A `duplicate` with a twin is a second copy
  def test_duplicate_without_twin_is_superseded(): ...# A `duplicate` without a twin is a superseded edition
  def test_novelization_is_own_work(): ...            # A novelization is its own 著作 ("小説 X １"/"２" → "小説 X", 巻次 1, 2)
  def test_novelization_title_drops_fullwidth_number(): ...   # Review Focus 1
  def test_same_isbn_two_copies(): ...                # Two records for the same 体現形 are two copies
  def test_bundle_same_isbn_is_copy(): ...            # A bundle with the same ISBN is a second copy (9784046077240)
  def test_same_kanji_different_titles_is_merge():    # Same 巻次, different titles is a merge
      # 深夜食堂２４ and 深夜食堂２５, both 巻次 24, same label, no ISBN → two MERGED items, no Edition
  def test_no_label_is_skipped(): ...                 # A volume with no レーベル is skipped and reported
  def test_volume_on_french_publisher_is_skipped(): ...       # Review Focus 2
  def test_edition_marker_in_volume_title(): ...      # An edition in the volume title sets the edition type
      # "めぞん一刻（ワイド版）①" under 作品 "めぞん一刻" → ("ワイド版", "通常版"), 巻次 "1"
  def test_edition_marker_with_circled_number(): ...  # Review Focus 1
  def test_tokusoban_is_separate_edition(): ...       # A special edition is a separate 体現形 (宝石の国１３ / （特装版）)
  def test_listed_english_edition(): ...              # A listed English edition name sets the edition type
      # "Maison Ikkoku Collector’s Edition, Vol. 5" → ワイド版; "Maison Ikkoku: Empty Nest" (巻次 5) → 単行本; separate Editions
  def test_collectors_title_is_not_an_edition(): ... # "Collectors①" (Hakusensha) → 単行本, no report item
  def test_unlisted_english_edition_reported(): ...
  def test_no_edition_statement_is_tsujoban(): ...    # A volume without an edition statement is 通常版
  def test_ln_creators_have_roles(): ...              # A light novel's creators load with their roles
  def test_manga_creators_are_unknown_once(): ...     # Role-less creators load as unknown credits (two volumes, one credit)
  def test_bunko_imprint_and_trade_novel(): ...       # Hero Bunko → 文庫版; Kawade Shobō Shinsha → 単行本
  def test_format_kanji(): assert [format_巻次(x) for x in (3.0, 8.5, None)] == ["3", "8.5", "1"]
  ```

- [ ] **Step 2: Run and watch them fail.**
- [ ] **Step 3: Implement the planning half of `volumes.py`.**
- [ ] **Step 4: Run**
      `uv run --locked pytest tests/load/test_volume_plan.py -q`. Expected:
      PASS.
- [ ] **Step 5: Commit** —
      `feat(load): volume planning: editions, copies,     merges, novelizations, credits`.

### Task 10: Volume writing and the full `load` command

**Files:**

- Modify: `scripts/load/volumes.py` (writing half), `scripts/load/__main__.py`
- Create: `tests/load/test_load_volumes.py`,
  `tests/load/test_load_end_to_end.py`

**Interfaces:**

- Consumes: everything above.
- Produces:
  `volumes.load(conn, editions: list[Edition], ids: Ids, report) -> None`,
  writing in stages, each through `ledger.apply`: edition_run (missing runs,
  `既刊` NULL) → 巻 (natural `(表現形_id, edition_type, 巻次)`, source part
  `""`) → 体現形 (natural `(巻_id, キャリア種別, 出版社_id, 版表示, isbn)`;
  values from the edition's primary volume: `出版者` = `発行元表記`,
  `amazon_url`, `publisher_url`, `release_date`, `版表示`, `キャリア種別` 冊子)
  → 体現形_シリーズ (`シリーズ_id` from the label) → 個別資料 (one per volume,
  `copy_number` 1.. in edition order, `purchase_date` from
  `購入日 (from purchase)`) → 関連 (part = 著者 id). A copy whose URLs,
  発行元表記 or release date differ from the primary's → `TWIN_DISAGREES`.
  `ISBN_CONFLICT` for `from_urls` conflicts. `main load` runs, each in its own
  `retry_serializable` transaction: 出版社 → 販売店 → レーベル → 著者 → 作品 →
  紙単行本+書籍; then `report_gone` per source table; then writes the CSV and
  returns `exit_status`.
- `Ids`: Airtable id → database id maps for 出版社, シリーズ, 個人, and the
  `works.WorkPlan` results (著作/表現形 per work key and language).

- [ ] **Step 1: Write failing Docker tests.**

  ```python
  def test_japanese_volume_all_five_levels(migrated_db):   # A Japanese volume loads into all five levels
      # one 出版社 (日本), one レーベル, one 著者, one 作品, one 紙単行本 巻次 3 shelved
      # → 巻 "3" on the ja 表現形, one 冊子 体現形 of that 出版社, one shelved 個別資料
  def test_english_volume_under_english_expression(migrated_db): ...
  def test_twin_copies_numbered(migrated_db): ...           # copy_number 1 (shelved), 2 (duplicate)
  def test_superseded_is_own_edition(migrated_db): ...
  def test_credit_unknown_once(migrated_db): ...
  def test_airtable_title_fix_reaches_work(migrated_db): ... # An Airtable fix reaches an untouched row (作品 原題)
  def test_status_edit_survives(migrated_db): ...            # An edit in the app survives a re-run (個別資料.status)
  def test_new_volume_on_rerun(migrated_db): ...             # A new Airtable record is added on re-run
  def test_deleted_copy_stays_deleted(migrated_db): ...      # A row deleted in the app stays deleted
  def test_airtable_deletion_reported(migrated_db): ...      # A record deleted from Airtable is reported, not deleted
  def test_end_to_end_rerun_is_noop(migrated_db): ...        # whole `load` twice with a 20-record fake source
  def test_merge_fails_run(migrated_db): ...                 # exit 1, report lists both
  ```

  The end-to-end tests fake `source.fetch` with records built from
  `conftest.rec`; nothing calls Airtable.

- [ ] **Step 2: Run and watch them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -q`. Expected: PASS.
- [ ] **Step 5: Commit** — `feat(load): load volumes; full load command`.

### Task 11: Covers and label marks in Storage

**Files:**

- Create: `scripts/load/storage.py`, `tests/load/test_storage.py`
- Modify: `scripts/load/volumes.py`, `scripts/load/labels.py`,
  `tests/deploy/test_stack.py`

**Interfaces:**

- Consumes: `scripts/deploy/storage_buckets.TABLE_BUCKET`.
- Produces:
  - `storage.object_path(row_id: int, data: bytes, mime: str) -> str` →
    `f"{row_id}/{sha256(data).hexdigest()}.{ext}"` (`jpg`, `png`, `webp`).
  - `storage.Uploader(base_url: str, service_key: str, session: requests.Session | None = None)`
    with `exists(bucket, path) -> bool` (`HEAD {base}/object/{bucket}/{path}`)
    and `upload(bucket, path, data, mime) -> None`
    (`POST {base}/object/{bucket}/{path}`, headers `Authorization: Bearer`,
    `apikey`, `Content-Type`, `x-upsert: false`; "already exists" answers count
    as success). Verify both reply shapes against the local stack before relying
    on them (`~/.claude/rules/live-api-shapes.md`).
  - `storage.download(url: str) -> tuple[bytes, str]`.
  - 書影 rows: target 書影, natural `image_path`, `is_main` true for the primary
    volume's first attachment; 結合商標 rows: `シリーズ_id`, `display_order` =
    attachment index. Uploads happen before the table's transaction commits; a
    missing row for an existing object is created.
- MIME outside `image/png`, `image/jpeg`, `image/webp` → `SKIPPED` for that
  attachment.

- [ ] **Step 1: Write failing tests.**

  ```python
  def test_object_path_is_content_addressed(): ...
  def test_uploader_treats_existing_as_success(): ...   # fake session: 409/400 "Duplicate" → no raise
  def test_cover_stored_and_linked(stack): ...           # A cover is stored and linked (stack test: one JPEG → 1 object, 1 書影 is_main, image/jpeg)
  def test_rerun_does_not_duplicate_images(stack): ...   # A re-run does not duplicate images
  def test_uploaded_file_without_row_gets_its_row(stack): ...   # Review Focus 3
  ```

- [ ] **Step 2: Run and watch them fail.**

  Run:
  `uv run --locked pytest tests/load/test_storage.py -q; uv run --locked pytest -m stack tests/deploy/test_stack.py -k "cover or image or row" -q`
  Expected: FAIL.

- [ ] **Step 3: Implement.** Attachments are downloaded while their table loads
      (Airtable URLs expire after about 2 hours).
- [ ] **Step 4: Run** the same commands. Expected: PASS.
- [ ] **Step 5: Commit** — `feat(load): covers and label marks in Storage`.

### Task 12: NDL lookup (`load:isbn`)

**Files:**

- Create: `scripts/load/ndl.py`, `tests/load/test_ndl.py`,
  `tests/load/fixtures/ndl/` (recorded replies)

**Interfaces:**

- Produces:
  - `ndl.Candidate(title: str, volume: str | None, publisher: str, isbns: frozenset[str])`.
  - `ndl.parse(xml: bytes) -> list[Candidate]` (OpenSearch RSS: `dc:title`,
    `dcndl:volume`, `dc:publisher`, `dc:identifier` typed `dcndl:ISBN` or
    `dcndl:ISBN13`, normalized and deduplicated).
  - `ndl.volume_of(c: Candidate, work_title: str) -> str | None`:
    `dcndl:volume`, else a trailing number in the NFKC title after `work_title`;
    `None` when the remaining title is not exactly `work_title` (spin-offs).
  - `ndl.decide(candidates, work_title, 巻次, publisher, isbns_in_use: set[str]) -> tuple[str | None, list[Candidate]]`
    → `(isbn, review_candidates)`.
  - `ndl.Client(session, min_interval=2.0, backoff=(10, 30, 90), give_up_after=5)`
    with `search(title, publisher) -> list[Candidate] | None` (None = NDL
    unavailable after back-off; pages with `cnt=50&idx=…` until exhausted).
  - `ndl.run(conn, client, report, limit: int | None) -> None`: selects 体現形
    with `isbn IS NULL` (with 著作 title, 巻次, 出版社 native_name), ordered
    `want`/`queued` first, then by 体現形 id; one transaction per decision;
    setting an ISBN also updates the ledger's `written` for that 体現形
    (`from_source` unchanged); `ISBN_REVIEW` for every undecided volume with its
    candidates; NDL unavailable → stop with a message, exit status unaffected.

- [ ] **Step 1: Capture fixtures** (read-only GETs, one at a time, ≥2 s apart,
      User-Agent `manga-db-loader/0.1`): ダンダダン/集英社 (copy of the
      2026-12-06 reply), one reply where the volume is only in `dc:title`, one
      with `dcndl:volume`, one light novel from a 書籍 title, and one 429 body.
      Store under `tests/load/fixtures/ndl/` with a README line per file (query,
      date).

- [ ] **Step 2: Write failing tests.**

  ```python
  def test_parse_dandadan_fixture(): ...        # 29 hits total; "ダンダダン 27" → isbn 9784088854083
  def test_volume_from_title_variants():        # Review Focus 4
      for t in ("ダンダダン 27", "ダンダダン２７", "ダンダダン　27"):
          assert volume_of(Candidate(t, None, "集英社", frozenset()), "ダンダダン") == "27"
  def test_spinoff_never_matches():
      assert volume_of(Candidate("ダンダダンダイズカン", None, "集英社", frozenset()), "ダンダダン") is None
  def test_single_match_sets_isbn(): ...        # A single match sets the ISBN
  def test_several_candidates_go_to_review(): ...   # Several candidates go to review
  def test_isbn_in_use_is_not_reused(): ...     # An ISBN already in use is not reused
  def test_light_novels_are_looked_up(migrated_db): ...   # Light novels are looked up too (want 書籍 without ISBN is queried with title, 巻数, publisher)
  def test_ndl_down_does_not_fail(migrated_db): ...       # NDL down does not fail the load (client returns None; exit 0; ISBN stays NULL)
  def test_isbn_survives_next_load(migrated_db): ...      # NDL ISBN set, then full load with unchanged Airtable → ISBN still set
  def test_client_backs_off_on_429(): ...       # fake session: 429, 429, 200 → two sleeps (10, 30), result parsed
  ```

- [ ] **Step 3: Run and watch them fail.**
- [ ] **Step 4: Implement.**
- [ ] **Step 5: Run** `uv run --locked pytest tests/load -q`. Expected: PASS.
- [ ] **Step 6: Commit** — `feat(load): NDL ISBN lookup with review list`.

### Task 13: Documentation, owner procedure, follow-up issues, full verification

**Files:**

- Modify: `deploy/README.md` (new section "Load Airtable data": prerequisites
  (owner's Airtable fixes listed in design), `deploy:tunnel`, then
  `env LOAD_DSN=… STORAGE_URL=https://manga-megami.<tailnet>.ts.net/storage/v1 STORAGE_SERVICE_KEY=… mise run load`,
  reading `data/review/*.csv`, then `mise run load:isbn`), `CLAUDE.md` (commands
  block: `mise run load`, `mise run load:isbn`; migration-tooling paragraph
  points at `scripts/load/`), `.claude/rules/schema.md` (the `ingest` schema:
  ledger only, not for app data).
- File GitHub issues (not files): 巻次 for single-volume works (the `1`
  convention); work-to-work relations (novelizations); English editions table
  entries beyond めぞん一刻 as found. Labels `loaders`, `post-trip` as fitting.

- [ ] **Step 1: Write the docs and run** `mise run format && mise run check`.
      Expected: PASS.
- [ ] **Step 2: Full verification.**

  Run:
  `uv run --locked pytest -q && mise run db:test && uv run --locked pytest -m stack tests/deploy/test_stack.py -q && mise exec -- openspec validate airtable-loaders --strict`
  Expected: all PASS.

- [ ] **Step 3: Dry run against a local stack** with the real Airtable data
      (read-only on Airtable): `mise run load` into a throwaway stack; expected
      exit 1 until the owner fixes the three 巻次 typos, with exactly those
      merges plus informational items in the CSV. Record the counts per kind in
      the completion report.
- [ ] **Step 4: Fill the scenario → test map** in `tasks.md` (all 48 scenarios),
      file the issues, and commit —
      `docs(load): running loads;     scenario map`.
