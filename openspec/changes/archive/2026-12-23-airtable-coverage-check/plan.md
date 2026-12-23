# airtable-coverage-check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (chosen for this change) to implement
> this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** After every `mise run load`, each record fetched from each table of
the Airtable base is loaded, reported, excluded or unaccounted for; an
unaccounted record fails the run; a summary records the result; and a link
removed in Airtable is removed from Postgres and reported (#61).

**Architecture:**

- **The loaded set rides on the attempt's `Report`** (design approach 3, D3):
  `ledger.apply` adds `(source_table, source_record)` for every row it returns,
  and `run_load` merges a committed attempt into the run's report, so a
  rolled-back attempt's loaded set is dropped with its items.
- **A pure classifier** (`scripts/load/coverage.py`, D1) places each fetched
  record after the steps, from the fetched records and the merged report. It
  reads no database.
- **`source.py`** (D2) adds the base's table list (metadata API, full runs only,
  failing closed) and a primary-field-only fetch for excluded and unknown
  tables.
- **Field coverage** (D4) is a data module, `scripts/load/fields.py`, checked by
  a test, plus a run-time unknown-field report.
- **Removed links** (D8) go through `ledger.withdraw`, which gains an `in_scope`
  predicate and a `LINK_REMOVED` report, and is called by the six steps that
  don't call it yet.

**Tech Stack:** Python 3.14 with psycopg 3, pyairtable 3.3 and pytest. No
migration.

**Spec:** `openspec/changes/airtable-coverage-check/`: proposal.md, the delta
specs/ingestion/airtable-loaders/spec.md, and design.md D1–D10, including its
"Gate 1 answers" and "Gate 2 answers (owner, 2026-12-23)" sections:

1. every full run reads the base's table list from the metadata API;
2. a folded twin still fails the run, as `FOLDED`;
3. a purchase's removed copy link stays report-only (receipt-details D21).

The spec delta is the authority. The design's names and copy are binding.

## Global Constraints

**Version control:**

- jj only. Work on top of bookmark `airtable-coverage-check`, rebased onto
  `main` first (`jj rebase -b airtable-coverage-check -d main`). Never
  `git commit`, `checkout`, `stash`, `rebase` or `worktree`.
- Each commit's message goes in a file, `rm -f` first (zsh noclobber), and is
  committed with `timeout 90 jj commit -m "$(cat <file>)"`. Every message ends
  with a blank line and the two trailers:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
  `Claude-Session: https://claude.ai/code/session_01X1TRJgXKUko6rmKtEQPNGC`.

**Requests and secrets:**

- **No test makes a live Airtable request.** Task 2 adds an autouse guard that
  makes any real pyairtable request fail in `tests/load`. Fixtures are shaped
  like real replies.
- No Airtable request by an implementer. The two live reads are owner steps:
  Task 2 Step 7 (capture the table list) and Task 10 (the dry run).
- No NDL request, even read-only, without the owner's OK (the hook
  `.claude/hooks/ndl-ask.sh` asks; don't also ask in chat). Nothing here calls
  NDL.
- No euterpe command, no `op`, and `.env` is never read or printed.
- The repository is public. A committed summary or fixture holds no base ID, no
  DSN and no token.

**Names and values, verbatim:**

| What                     | Value                                                                                                                                                                                                       |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| New report kinds         | `Kind.FOLDED = "folded"`, `Kind.UNACCOUNTED = "unaccounted"`, `Kind.UNKNOWN_FIELD = "unknown-field"`, `Kind.LINK_REMOVED = "link-removed"`                                                                  |
| `FAILING`                | gains `FOLDED`. `UNKNOWN_FIELD` and `LINK_REMOVED` are informational                                                                                                                                        |
| `NOT_LOADED`             | `{SKIPPED, MERGED, KEPT_DELETED, AWAITING_DOUJINSHI, DIGITAL_NOT_LOADED}`, plus `UNRESOLVED` if owner question 2 is yes                                                                                     |
| Categories               | `coverage.Category`: `loaded`, `reported`, `excluded`, `unaccounted`                                                                                                                                        |
| Excluded tables          | `config.EXCLUDED_TABLES = {"電子単行本": ("tbl7eBgGJU99Zbsge", "digital volumes: loader is #451"), "掲載": ("tblq56fSC7TeefEdv", "serializations: #19")}`                                                   |
| Their primary fields     | `PRIMARY_FIELD["電子単行本"] = "単行本のタイトル"`, `PRIMARY_FIELD["掲載"] = "Name"`                                                                                                                        |
| Link tables              | `ledger.LINK_TABLES`: 個人と個人との関連, 個人_サークル, publisher_relationships, 著作間の関連, 関連, 体現形_シリーズ, 同人誌_サークル, 同人誌_関連, 同人誌_即売会_回次, 同人誌_著作, 著作_雑誌コード, 付与 |
| Summary, every run       | `data/review/coverage-<stamp>.json`, the same `<stamp>` as the run's `load-<stamp>.csv`                                                                                                                     |
| Summary, the cutover run | `docs/cutover/coverage-<YYYY-MM-DD>.json`, committed                                                                                                                                                        |
| Table-list fixture       | `tests/load/fixtures/airtable_meta_tables.json`                                                                                                                                                             |

**Copy, verbatim:**

- unaccounted item: kind `unaccounted`, the record's table and ID, detail
  `no step of this run loaded or reported this record`;
- unknown-field item: kind `unknown-field`, the table, no record, target the
  field name, detail `not in airtable_schema.json: <n> records`;
- link-removed item: kind `link-removed`, target as withdraw's KEPT_EDITED label
  (table and key), detail `removed in Airtable`;
- folded item: as today's MERGED detail, kind `folded`, `candidates` = the
  twin's record ID;
- printed output (D5): `coverage (full):` or `coverage (partial):`; one line per
  checked table, indented two spaces,
  `<table>: <total> fetched; <n> loaded, <n> reported, <n> unaccounted`, naming
  only non-zero categories, with an excluded table's reason in parentheses after
  `<n> excluded`, and `<n> discarded (step failed)` or `<n> not run` for a
  failed or unreached step's tables; then
  `unaccounted: <table> <record> <title>` per record; then
  `coverage summary: <path>`;
- table list refused (HTTP 401 or 403), exit 2:
  `Airtable table list refused (HTTP <code>): the token needs the schema.bases:read scope`;
- table list of an unexpected shape, exit 2:
  `Airtable table list: unexpected reply (<what>); the coverage check fails closed`.

**Behaviour:**

- Table names in output, CSV and summary are the `--only` names (`stores`, not
  販売店). Tables nobody loads use their Airtable names.
- `fetched_at` is one clock reading taken just before the first fetch. The CSV
  and the summary share a second reading, the file `<stamp>`, so they pair up.
- Exit status is the worst of: a failed step (1); any `UNACCOUNTED` item (1,
  even with `--allow-skips`); `exit_status(allow_skips)`.
- A partial run (`--only`) makes neither extra fetch and checks only the tables
  of the steps it ran.
- The summary's keys and shape are design D7's, exactly.

## Review Focus

1. **The token lacks `schema.bases:read`.** A full run must stop before any
   step, exit 2, name the scope, and print no secret. Pinned in Task 3,
   `test_table_list_refused_stops_before_loading`.
2. **The metadata reply has a shape the client doesn't expect** (no
   `primaryFieldId`, or an `offset` that means more pages). The client fails
   closed: exit 2 before loading, never a silent partial check. Pinned in Task
   2, `test_tables_from_meta_fails_closed`.
3. **The database is unreachable after the fetch.** The run still writes a
   summary, every checked table `not_run`, and no secret lands in it. Pinned in
   Task 4, `test_credentials_stay_out_of_output`.
4. **A step retried after a serialization failure.** The failed attempt's loaded
   set must not count. Pinned in Task 3,
   `test_retried_step_reports_its_items_once`.
5. **Many records share one unknown field.** One `unknown-field` row per
   `(table, field)` with the count, not one per record. Pinned in Task 5,
   `test_step_receives_every_fetched_table`.

## Gate 3 answers (owner, 2026-12-23)

1. **The ten unread fields are split.**
   - **Five the owner wants kept,** listed as ignored with the reason
     `not loaded: #478` until #478 loads them: レーベル `associated magazine`;
     作品 `US series page`, `scanlation title` and `scanlation`; 号
     `# of pages`.
   - **Five no longer wanted,** listed as ignored with the reason
     `tracked elsewhere (owner, 2026-12-23)`: 作品 `日本版所持`, `英語版所持`,
     `last checked`, `Japanese publisher` and `American publisher`.
2. **Yes: `UNRESOLVED` counts as reported** (it's in `NOT_LOADED`).

Gate 3 approved by the owner on 2026-12-23. Task 5 uses these two reasons
instead of filing an issue itself.

## Owner questions (asked at Gate 3)

1. **Ten fields hold data you typed that no loader reads, and no column holds:**
   レーベル `associated magazine`; 作品 `日本版所持`, `英語版所持`,
   `US series page`, `scanlation title`, `scanlation`, `last checked`,
   `Japanese publisher`, `American publisher`; 号 `# of pages`. Field coverage
   must list each as read or ignored, and at cutover an ignored field's data
   stays only in the Airtable export. **Recommendation:** list them as ignored
   in this change, with the reason `not loaded: #<issue>`, and file one issue
   for the group (on the board, with a Phase) during Task 5, so whether any must
   load before the cutover is decided there, not here.
2. **Should `UNRESOLVED` count as "reported"?** Design D1's `NOT_LOADED` leaves
   it out. A record that loaded and has an unresolved link is `loaded` anyway
   (that rule comes first), so this matters only for a record that did not load
   because a parent didn't resolve (a volume whose 表現形 or レーベル
   didn't load is reported `unresolved` on its 体現形). The report names it,
   which is the spec's "reported". Left out, it is `unaccounted` and fails the
   run even with `--allow-skips`. **Recommendation: yes, add `UNRESOLVED` to
   `NOT_LOADED`;** it already fails the run without `--allow-skips`. The plan is
   written that way.

---

## File map

| File                                                   | What changes                                                                |
| ------------------------------------------------------ | --------------------------------------------------------------------------- |
| `scripts/load/report.py`                               | `loaded`, `mark_loaded`, `merge`, four kinds, `FAILING`, `NOT_LOADED`, exit |
| `scripts/load/ledger.py`                               | `apply` fills `report.loaded`; `withdraw`'s `in_scope`; `LINK_TABLES`       |
| `scripts/load/publishers.py`, `labels.py`, `stores.py` | MERGED twins become FOLDED; publishers withdraws its edges                  |
| `scripts/load/purchases.py`                            | FOLDED twins; `mark_loaded` for replaced records                            |
| `scripts/load/config.py`                               | `EXCLUDED_TABLES`, two `PRIMARY_FIELD` entries                              |
| `scripts/load/source.py`                               | `BaseTable`, `base_tables`, `tables_from_meta`, `fetch_titles`              |
| `scripts/airtable-schema-export.py`                    | `--raw PATH`: also writes the reply as received                             |
| `scripts/load/coverage.py`                             | New: the classifier, output lines and summary                               |
| `scripts/load/fields.py`                               | New: `READ`, `IGNORED`, `schema_fields`, `uncovered`, `load_schema`         |
| `scripts/load/__main__.py`                             | extra fetches, merge, coverage, exit status, summary                        |
| `scripts/load/people.py`, `circles.py`                 | withdraw 別名 links and memberships                                         |
| `scripts/load/relations.py`, `works.py`, `volumes.py`  | withdraw relations, credits, series memberships; #129                       |
| `tests/load/…`, `tests/receipts/test_record.py`        | assertions in existing tests; the new tests each task names                 |
| `tests/deploy/test_stack.py`                           | the `loader` fixture fakes the two new source calls                         |
| `tests/load/fixtures/airtable_meta_tables.json`        | New: the table list (live capture, Task 2 Step 7)                           |
| `deploy/README.md`, `CLAUDE.md`                        | step 11, the cutover section; `docs/cutover/` in File structure             |

---

### Task 1: The loaded set, and folded twins

**Files:**

- Modify: `scripts/load/report.py`, `scripts/load/ledger.py`,
  `scripts/load/__main__.py`, `scripts/load/publishers.py`,
  `scripts/load/labels.py`, `scripts/load/stores.py`,
  `scripts/load/purchases.py`
- Test: `tests/load/test_report.py`, `tests/load/test_ledger.py`,
  `tests/load/test_purchases.py`, `tests/load/test_publishers.py`,
  `tests/load/test_labels.py`, `tests/load/test_stores.py`,
  `tests/receipts/test_record.py`

**Produces:**

- `Report.loaded: set[tuple[str, str]]`;
  `Report.mark_loaded(source_table: str, source_record: str) -> None`;
  `Report.merge(other: Report) -> None` (extends items, unions loaded).
- `Kind.FOLDED`, `Kind.UNACCOUNTED`, `Kind.UNKNOWN_FIELD`, `Kind.LINK_REMOVED`;
  `report.NOT_LOADED: frozenset[Kind]`.
- `Report.exit_status(allow_skips)` returns 1 whenever an `UNACCOUNTED` item is
  present.
- `ledger.apply` adds `(d.source_table, d.source_record)` to `report.loaded` for
  each desired row whose key it returns (not KEPT_DELETED).

- [ ] **Step 1: Write the failing assertions** (all pure but the ledger one):
  - `test_report.py::test_skips_fail_unless_allowed` gains: with an
    `UNACCOUNTED` item added, `exit_status(allow_skips=True) == 1`.
  - `test_merged_and_unresolved_fail` loops over `FOLDED` too.
  - `test_informational_kinds_do_not_fail` adds `UNKNOWN_FIELD` and
    `LINK_REMOVED` items; still 0.
  - New `test_merge_takes_items_and_loaded`: `a.mark_loaded("出版社", "rec1")`,
    `b` with one item and `("出版社", "rec2")` loaded; after `a.merge(b)`,
    `a.loaded == {("出版社", "rec1"), ("出版社", "rec2")}` and `a.items` is
    `b`'s item.
  - `test_ledger.py::test_row_deleted_in_postgres_stays_deleted`: after the
    first run, `("出版社", REC_A) in report.loaded`; after the second,
    `report.loaded == set()`.
  - `test_purchases.py::test_same_order_id_same_day_merged`:
    `(item.kind, item.source_record, item.candidates) == (Kind.FOLDED, b["id"], a["id"])`.
  - The MERGED assertions on twins in `test_publishers.py` (lines 85, 217),
    `test_labels.py` (117, 224) and `test_stores.py` (85) read `Kind.FOLDED`,
    and each checks `candidates` is the first twin's ID.
  - `tests/receipts/test_record.py::test_receipt_replaces_loaded_purchase`: in
    its "The loader runs again" part, the purchases report's `loaded` holds the
    replaced records' IDs.
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/load/test_report.py tests/load/test_purchases.py tests/load/test_ledger.py tests/load/test_publishers.py tests/load/test_labels.py tests/load/test_stores.py tests/receipts/test_record.py -q`.
      Expected: FAIL (`AttributeError: … 'loaded'`, no `FOLDED`).
- [ ] **Step 3: Implement** the report API and kinds; `apply`'s loaded set;
      `FOLDED` in place of MERGED in publishers, labels, stores and purchases
      (volumes keeps MERGED: none of the group loads);
      `report.mark_loaded(SOURCE, r)` for each `r in replaced` in purchases; and
      `run_load`'s `rep.items.extend(...)` becomes `rep.merge(...)`.
- [ ] **Step 4: Run** the same tests, then
      `uv run --locked pytest tests/load -q`. Expected: PASS.
- [ ] **Step 5: Commit**
      `airtable-coverage-check: the run knows what it loaded (D1, D3)`.

### Task 2: The base's table list and the extra fetches

**Files:**

- Modify: `scripts/load/source.py`, `scripts/load/config.py`,
  `scripts/airtable-schema-export.py`, `tests/load/conftest.py`
- Create: `tests/load/fixtures/airtable_meta_tables.json`
- Test: `tests/load/test_source.py`, `tests/load/test_cli.py`

**Produces:**

- `source.BaseTable(NamedTuple)`: `id: str`, `name: str`, `primary_field: str`.
- `source.MetaShapeError(Exception)`.
- `source.tables_from_meta(reply: dict[str, Any]) -> list[BaseTable]`: pure.
  Raises `MetaShapeError(<what>)` when `tables` is not a list, a table lacks a
  string `id`, `name` or `primaryFieldId`, the primary field ID is not among its
  `fields`, or the reply has an `offset`. Unknown keys are ignored.
- `source.base_tables(api: pyairtable.Api, base_id: str) -> list[BaseTable]`:
  `tables_from_meta(api.get(api.base(base_id).urls.tables))`. HTTP errors
  propagate (`requests.HTTPError`).
- `source.fetch_titles(api, base_id: str, tables: Sequence[BaseTable]) -> dict[str, list[dict[str, Any]]]`:
  keyed by `t.name`, each
  `api.table(base_id, t.id).all(fields=[t.primary_field])`, trimmed and sorted
  by record ID as `fetch` does.
- `config.EXCLUDED_TABLES: dict[str, tuple[str, str]]` and the two
  `PRIMARY_FIELD` entries (Global Constraints).
- `tests/load/conftest.py`: an autouse fixture that patches
  `pyairtable.Api.request` to raise
  `AssertionError("no live Airtable request in tests")`.

- [ ] **Step 1: Write the provisional fixture.** Until Step 7, build
      `airtable_meta_tables.json` from `airtable_schema.json` (its tables came
      from a real reply through the export script): `{"tables": [...]}` with
      each table's `id`, `name`, `primaryFieldId` and `fields` (`id`, `name`,
      `type`), plus a top-level key
      `"provisional": "built from airtable_schema.json; replace with a live capture (plan Task 2 Step 7)"`.
- [ ] **Step 2: Write the failing tests** in `test_source.py`:
  - `test_tables_from_meta_reads_the_captured_reply`: from the fixture, 14
    tables; `BaseTable("tbl7eBgGJU99Zbsge", "電子単行本", "単行本のタイトル")`
    and `BaseTable("tblq56fSC7TeefEdv", "掲載", "Name")` are among them; every
    `config.AIRTABLE_TABLES` ID is present.
  - `test_tables_from_meta_fails_closed`, parametrized over two branches: the
    first table's `primaryFieldId` removed; `"offset": "itr…"` added. Each
    raises `MetaShapeError`.
  - `test_fetch_titles_asks_for_the_primary_field_only`: a fake Api records
    `(table_id, fields)` per `all()` call and returns two untrimmed records out
    of ID order; the result is keyed `"掲載"`, sorted, trimmed, and the call was
    `("tblq56fSC7TeefEdv", ["Name"])`.
  - `test_cli.py::test_primary_fields_match_the_airtable_schema` also loops over
    `config.EXCLUDED_TABLES`.
- [ ] **Step 3: Run**
      `uv run --locked pytest tests/load/test_source.py tests/load/test_cli.py -q`.
      Expected: FAIL (`AttributeError: … tables_from_meta`,
      `KeyError: '電子単行本'`).
- [ ] **Step 4: Implement** the source functions, the config entries and the
      conftest guard. Add `--raw PATH` to `airtable-schema-export.py`: it also
      writes `resp.json()` as received (`ensure_ascii=False`, `indent=2`) to
      PATH. The flag has no unit test: Step 7's capture is its check.
- [ ] **Step 5: Run** the same tests, then
      `uv run --locked pytest tests/load -q`. Expected: PASS, and no test trips
      the guard.
- [ ] **Step 6: Commit**
      `airtable-coverage-check: read the base's table list, failing closed (D2)`.
- [ ] **Step 7: OWNER, read-only: capture the live table list.** Any time before
      Task 9; Tasks 3–8 don't wait for it. On the Mac, in this workspace
      (Airtable credentials come from `.env`, never printed):

  ```sh
  uv run --locked python scripts/airtable-schema-export.py --raw tests/load/fixtures/airtable_meta_tables.json
  ```

  This also rewrites `airtable_schema.json` (the re-export). The controller then
  reads the whole capture before committing it (the repository is public: it
  must hold no base ID or token), runs `jj diff airtable_schema.json` and tells
  the owner of any change, runs `uv run --locked pytest tests/load -q`, and
  fixes any shape difference in `tables_from_meta` with the capture as its test.
  A schema change goes into Task 5's lists. Commit
  `airtable-coverage-check: the table list captured live`.

### Task 3: The coverage check, its output and exit status

**Files:**

- Create: `scripts/load/coverage.py`
- Modify: `scripts/load/__main__.py`, `tests/deploy/test_stack.py`
- Test: `tests/load/test_cli.py`, `tests/load/test_load_end_to_end.py`,
  `tests/load/test_purchases.py`

**Consumes:** Task 1's `Report.loaded`, `merge`, `NOT_LOADED`, kinds; Task 2's
`BaseTable`, `base_tables`, `fetch_titles`, `EXCLUDED_TABLES`.

**Produces:**

- `coverage.Category(StrEnum)`: `LOADED = "loaded"`, `REPORTED = "reported"`,
  `EXCLUDED = "excluded"`, `UNACCOUNTED = "unaccounted"`.
- `coverage.TableCoverage` (dataclass): `total: int`,
  `counts: Counter[Category]`, `discarded: int = 0`, `not_run: int = 0`,
  `reason: str | None = None`.
- `coverage.classify(table: str, record: str, report: Report) -> Category`: D1's
  four rules, first match wins (excluded; loaded, or a `FOLDED` item names it
  and its `candidates` twin is loaded; a `NOT_LOADED` item names it;
  unaccounted).
- `coverage.check(records: Mapping[str, list[dict[str, Any]]], report: Report, checked: Sequence[str]) -> dict[str, TableCoverage]`:
  classifies each record of each checked table, and adds one `UNACCOUNTED` item
  per unaccounted record to `report`.
- `coverage.lines(result: dict[str, TableCoverage], partial: bool, titles: Mapping[tuple[str, str], str], report: Report) -> list[str]`:
  the printed output (copy above), without the summary path line.
- `coverage.summary(result, *, fetched_at: datetime, partial: bool, only: list[str], allow_skips: bool, exit_status: int, failed_step: str | None, report: Report, titles) -> dict[str, Any]`:
  D7's shape.
- `coverage.write_summary(directory: Path, stamp: str, summary: dict) -> Path`:
  `coverage-<stamp>.json`, sorted keys, `indent=2`, `ensure_ascii=False`,
  trailing newline, opened `"x"`.
- `Report.write_csv(..., stamp: str | None = None)`: an optional stamp, so the
  CSV and summary share it.
- `__main__.titles(records, primary: Mapping[str, str] = config.PRIMARY_FIELD)`.
- `run_load` (full run): `fetched_at`; `base_tables` (on `HTTPError` 401/403 or
  `MetaShapeError`: the message, exit 2, before any fetch of records); `fetch`
  of the loaded tables as today; `fetch_titles` for the excluded tables and for
  each base table whose ID is neither loaded nor excluded. After the steps:
  `check`, the exit status, the CSV, the counts, the coverage lines, the
  summary. A partial run skips `base_tables` and `fetch_titles`.
- `tests/load/conftest.py::fake_base(monkeypatch, extra: Mapping[str, list[dict]] = {}, unknown: Sequence[source.BaseTable] = ())`:
  fakes `base_tables` (the fixture's tables plus `unknown`) and `fetch_titles`
  (records from `extra`, `[]` otherwise).

- [ ] **Step 1: Write the failing tests.**
  - **Clean run, excluded counted, earlier run** (Docker),
    `test_load_end_to_end.py::test_end_to_end_rerun_is_noop`: `use()` gains
    `fake_base`, with one 電子単行本 record
    `rec("D1", 単行本のタイトル="デジタル１")`.
    - Run 1: the newest `coverage-*.json` has `partial == false`,
      `exit_status == 0`, a `fetched_at`, every loaded table
      `loaded == total`, 電子単行本 `excluded == 1` with its reason, 掲載
      `total == 0`, and `unaccounted == []`. The CSV's stamp equals the
      summary's.
    - Run 2, with a second 電子単行本 record: 電子単行本 `excluded == 2`,
      `total == 2`; exit 0 (the existing kind and ledger assertions stay).
    - Run 3, with
      `monkeypatch.setitem(cli.STEPS, "出版社", lambda c, r, rep: None)`: exit
      1; the summary's `unaccounted` entries for `出版社` are exactly `JP_PUB`
      and `US_PUB` (titles 講談社 and VIZ Media), though `ingest.load_source`
      still holds both.
  - **Merge** (Docker), `test_merge_fails_run`: the summary's 紙単行本 counts
    `reported == 2` (M1, M2) and `unaccounted == []`.
  - **Unaccounted, allow-skips, a table nobody loads**: new
    `test_cli.py::test_unaccounted_records_fail_even_with_allow_skips`. A full
    run (`run_with_steps(..., only=[])` runs `load --no-images --allow-skips`)
    whose steps mark their tables' records loaded, except 作品's step, which
    marks nothing; `fake_base` adds
    `BaseTable("tblNEW00000000001", "新しい表", "Name")` with one record. Exit
    1; stdout has `unaccounted: 作品 rec00000000000001 <title>` and
    `unaccounted: 新しい表 rec…`; the CSV has both as `unaccounted` rows with
    their titles.
  - **Partial**, `test_step_receives_every_fetched_table` (`--only stores`):
    stdout has `coverage (partial):`; the summary has `partial: true` and only
    `stores` in `tables`; `base_tables` was never called.
  - **Review Focus 1**: new `test_table_list_refused_stops_before_loading`: a
    full run whose `base_tables` raises an `HTTPError` with a 403 response. Exit
    2; stderr names `schema.bases:read`; no step ran; `source.fetch` was never
    called.
  - **Review Focus 4**, `test_retried_step_reports_its_items_once`: the flaky
    step's first attempt calls `report.mark_loaded("出版社", rec("1")["id"])`
    before raising; the second marks nothing. The CSV has one `unaccounted` row
    for `rec("1")`.
  - **Folded twin is loaded**,
    `test_purchases.py::test_same_order_id_same_day_merged` (pure): with
    `report.mark_loaded("購入", a["id"])`,
    `coverage.classify("購入", b["id"], report) is Category.LOADED`.
  - The other `run_with_steps` callers' steps mark their tables' records loaded
    (a `marking(*tables)` helper in `test_cli.py`), so each still tests what it
    did.
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/load/test_cli.py tests/load/test_purchases.py tests/load/test_load_end_to_end.py -q`.
      Expected: FAIL (no `coverage` module; no summary file).
- [ ] **Step 3: Implement** `coverage.py`, `write_csv`'s `stamp`, `titles`'
      `primary`, `fake_base`, and `run_load`'s new order. The `loader` fixture
      in `tests/deploy/test_stack.py` fakes `source.base_tables` (the loaded and
      excluded tables, from `config`) and `source.fetch_titles` (empty lists).
- [ ] **Step 4: Run** the same tests, then
      `uv run --locked pytest tests/load -q`. Expected: PASS.
- [ ] **Step 5: Red check:** in `classify`, skip the loaded rule
      (`# DISABLED FOR RED CHECK`). Run `test_end_to_end_rerun_is_noop`.
      Expected: run 1 fails with loaded records unaccounted. Restore it;
      `grep -rn "DISABLED FOR RED CHECK" scripts` finds nothing.
- [ ] **Step 6: Run `mise run check`,** then commit
      `airtable-coverage-check: every fetched record is accounted for (D1, D2, D5, D7)`.

### Task 4: Failed and unreached steps

**Files:**

- Modify: `scripts/load/__main__.py`, `scripts/load/coverage.py`
- Test: `tests/load/test_cli.py`

**Consumes:** Task 3's `check`, `lines`, `summary`, `write_summary`.

**Produces:**
`coverage.check(..., discarded: Mapping[str, int] = {}, not_run: Mapping[str, int] = {})`:
those tables get the counts and are not classified (D6). `run_load` records the
failed step's `names` as discarded, the tables of steps after it as not run, and
`failed_step = "+".join(names)`. On a database connect failure after the fetch,
every checked table is not run, and the summary is still written.

- [ ] **Step 1: Write the failing tests.**
  - **A failed step**, `test_failed_step_prints_the_database_message`: fetch
    gives 紙単行本 two records, 書籍 one and 同人誌 one; `boom` is the step
    for 紙単行本 and 書籍; the run is `--only 紙単行本 書籍 同人誌`. Exit 1;
    stderr keeps the database message; stdout has
    `紙単行本: 2 fetched; 2 discarded (step failed)` and
    `書籍: 1 fetched; 1 discarded (step failed)`; the summary has
    `failed_step == "紙単行本+書籍"`, those discarded counts,
    `同人誌.not_run == 1`, `unaccounted == []`; no record ID appears in stdout
    or the summary.
  - **Review Focus 3**, `test_credentials_stay_out_of_output` (the database is
    unreachable): a `coverage-*.json` exists, with `partial: true` and
    `出版社.not_run == 1`. Its existing sentinel scan of every file under
    `tmp_path` now covers the summary.
- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_cli.py -q`.
      Expected: FAIL.
- [ ] **Step 3: Implement** the two count maps, `failed_step`, and the
      connect-failure path.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -q`. Expected: PASS.
- [ ] **Step 5: Commit**
      `airtable-coverage-check: a failed step records what it discarded (D6)`.

### Task 5: Field coverage

**Files:**

- Create: `scripts/load/fields.py`
- Modify: `scripts/load/__main__.py`, `scripts/load/coverage.py`
- Test: `tests/load/test_cli.py`

**Produces:**

- `fields.SCHEMA: Path`,
  `Path(__file__).resolve().parents[2] / "airtable_schema.json"` (the repository
  root, so tests that `chdir` still find it).
- `fields.READ: dict[str, frozenset[str]]` and
  `fields.IGNORED: dict[str, dict[str, str]]`, keyed by the `--only` name.
- `fields.load_schema(path: Path = SCHEMA) -> dict[str, Any]`.
- `fields.schema_fields(schema: dict[str, Any]) -> dict[str, frozenset[str]]`:
  per loaded table (by ID through `config.AIRTABLE_TABLES`), its field names.
- `fields.uncovered(schema: dict[str, Any]) -> list[tuple[str, str]]`: sorted
  `(table, field)` for each schema field in neither list, and each listed name
  the schema lacks.
- `coverage.unknown_fields(records, known: Mapping[str, frozenset[str]], checked: Sequence[str], report: Report) -> None`:
  one `UNKNOWN_FIELD` item per `(table, field)` (copy above), loaded tables
  only.

**The lists.** `READ` holds each field a loader reads, from each step module.
`IGNORED` starts with the 46 fields no loader names today (an AST scan on
2026-12-23), with these reasons:

- **Inverse links, read from the other side:** 出版社 `imprints`, `JP series`,
  `US series`, `periodicals`; stores `orders`; レーベル `manga`; 著者 `manga`,
  `doujinshi`, `books (author)`, `books (illustrator)`, `From field: 別名`
  (Airtable's mirror of 別名; one side of a pair is enough); サークル
  `doujinshi`; 作品 `manga`, `doujinshi`, `From field: 関連作品`.
- **Computed in Airtable:** 出版社 `total series`, `# JP series`, `# US series`,
  `合計`, `号数`; レーベル `合計`, `紙単行本数`, `電子単行本数`, `書籍数`; 作品
  `public title`, `Unpurchased volumes`; 紙単行本 `著者ヨミ`,
  `common name for series`; 雑誌 `English publisher name`, `合計`; 購入
  `cover (from volumes)`.
- **Airtable's timestamps; Postgres keeps its own:** 出版社 `created` (the
  design's reason), 紙単行本 `created`, `last modified`; 書籍 and 作品
  `Last Modified`.
- **Owner data with no column yet** (owner question 1): レーベル
  `associated magazine`; 作品 `日本版所持`, `英語版所持`, `US series page`,
  `scanlation title`, `scanlation`, `last checked`, `Japanese publisher`,
  `American publisher`; 号 `# of pages`. Reason: `not loaded: <issue>` once the
  issue is filed.

A field that only a docstring names (such as 購入 `fees`) belongs in `IGNORED`,
not `READ`.

- [ ] **Step 1: Write the failing tests.**
  - New `test_cli.py::test_every_schema_field_is_read_or_ignored`:
    `fields.uncovered(fields.load_schema()) == []`; a copy with field
    `{"id": "fldNEW", "name": "新しい欄", "type": "singleLineText"}` added to
    出版社 gives `[("出版社", "新しい欄")]`; a copy without 出版社 `会社名`
    gives `[("出版社", "会社名")]`. And each `READ` name is a string constant,
    docstrings excluded, in some `scripts/load/*.py` other than `fields.py` (an
    `ast` scan).
  - **Review Focus 5 and the run-time scenario**,
    `test_step_receives_every_fetched_table`: stores gets two records, each with
    `{"Pinned?": True}`, which the schema lacks. The CSV has exactly one
    `unknown-field` row: table `stores`, target `Pinned?`, detail
    `not in airtable_schema.json: 2 records`. Exit 0.
- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_cli.py -q`.
      Expected: FAIL (no `fields` module).
- [ ] **Step 3: Implement** `fields.py` with the lists, `unknown_fields`, and
      its call in `run_load` before the CSV is written, and the summary's
      `unknown_fields`.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -q`. Expected: PASS.
- [ ] **Step 5: Commit**
      `airtable-coverage-check: every Airtable field is read or ignored (D4)`.

### Task 6: Removed links: withdraw, pen names, memberships, publisher edges

**Files:**

- Modify: `scripts/load/ledger.py`, `scripts/load/people.py`,
  `scripts/load/circles.py`, `scripts/load/publishers.py`,
  `scripts/load/doujinshi.py`, `scripts/load/magazines.py`
- Test: `tests/load/test_ledger.py`, `tests/load/test_people.py`,
  `tests/load/test_circles.py`, `tests/load/test_publishers.py`, and any
  doujinshi or magazines test that pins a withdrawal's report

**Consumes:** Task 1's `Kind.LINK_REMOVED`.

**Produces:**

- `ledger.withdraw(conn, source_table, target_table, in_scope: Callable[[str, str], bool], still_desired, report) -> int`:
  `seen` becomes `in_scope(record, part)`. Each deletion adds a `LINK_REMOVED`
  item. The doujinshi and magazines callers pass
  `lambda record, part: record in seen`.
- `ledger.LINK_TABLES: frozenset[str]` (Global Constraints).
- The calls, each before its link stage's `apply`:
  - people: `個人と個人との関連`, source 著者, `in_scope`: record and part both
    in `person_ids`; still desired: `plan_aliases`' rows;
  - circles: `個人_サークル`, source 著者 (record = the 著者, part = the
    サークル), `in_scope`: record in `person_ids` and part in `circle_ids`;
    still desired: `plan_members`' rows;
  - publishers: `publisher_relationships`, `in_scope`: record and part both in
    `ids`; still desired: `plan_relationships`' rows. `report_removed_links` is
    deleted.
- The `people.step` comment about `report_gone` is rewritten (#155).

- [ ] **Step 1: Write the failing assertions** (Docker):
  - `test_ledger.py::test_withdraw_deletes_an_unedited_row`: the report holds
    one `LINK_REMOVED` item with detail `removed in Airtable`, and
    `report.exit_status(False) == 0`.
  - New `test_ledger.py::test_link_tables_are_leaves`: in the migrated database,
    no `pg_constraint` row of `contype = 'f'` has a `confrelid` among
    `LINK_TABLES`, and each name in `LINK_TABLES` exists.
  - **Pen name**,
    `test_people.py::test_one_sided_link_loads_once_and_rerun_adds_nothing`, a
    fourth run with `別名` removed from `a` and from `b2`: `links()` is empty,
    the report's only item is `LINK_REMOVED` for `a`'s record with target table
    `個人と個人との関連`, and `exit_status(False) == 0`.
  - **Membership**,
    `test_circles.py::test_two_authors_one_circle_load_and_rerun_adds_nothing`,
    a third run with one 著者 dropped from the circle's `著者`: that
    個人_サークル row is gone, the other stays, and one `LINK_REMOVED` names it.
  - **Edited and removed**,
    `test_publishers.py::test_relationship_rerun_is_stable_and_edit_is_kept`, a
    last run with `parent company` emptied: the row is still `joint venture`,
    and the report is one `KEPT_EDITED` whose detail starts
    `withdrawn by Airtable; edited in Postgres`.
  - `test_removed_parent_link_is_reported_and_kept` becomes
    `test_removed_parent_link_is_removed_and_reported`: one `LINK_REMOVED`,
    `publisher_relationships` count 0.
  - `test_skipped_parent_is_unresolved_even_if_loaded_before`: the old edge is
    still in `publisher_relationships`.
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/load/test_ledger.py tests/load/test_people.py tests/load/test_circles.py tests/load/test_publishers.py -q`.
      Expected: FAIL (links still present; GONE in place of LINK_REMOVED).
- [ ] **Step 3: Implement** `in_scope`, `LINK_REMOVED`, `LINK_TABLES` and the
      three calls. Update doujinshi and magazines tests that pinned a silent
      withdrawal so they expect the `link-removed` item.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -q`. Expected: PASS.
- [ ] **Step 5: Red check:** make the people call's `in_scope` always false
      (`# DISABLED FOR RED CHECK`); the pen-name run 4 fails with the link still
      present. Restore; grep for the marker.
- [ ] **Step 6: Commit**
      `airtable-coverage-check: removed pen names, memberships and edges are removed and reported (D8, #61)`.

### Task 7: Removed links: relations, credits, series memberships; #129

**Files:**

- Modify: `scripts/load/relations.py`, `scripts/load/works.py`,
  `scripts/load/volumes.py`, `scripts/load/report.py`
- Test: `tests/load/test_relations.py`, `tests/load/test_load_end_to_end.py`,
  `tests/load/test_works.py`

**Consumes:** Task 6's `withdraw`, `LINK_TABLES`; Task 1's `report.loaded`.

**Produces:**

- `Report.flagged(source_table: str, target_table: str) -> set[str]`: records
  with an item of a `FAILING` kind or `RELATION_KEPT` whose `target` is
  `target_table` or starts with `target_table + " "`.
- relations: in `relations.load`, before `apply`, withdraw `著作間の関連` with
  still desired = the planned rows before `_owner_wins` (a relation lost to
  another row is never withdrawn), and `in_scope`: record in `report.loaded` and
  not in `report.flagged(作品, 著作間の関連)`.
- volumes, in `load`:
  - `体現形_シリーズ`, before the members' `apply`; still desired: `members`;
  - `関連`, before `credit_rows`' `apply`; still desired: `credit_rows`. Part
    `<著者 id>:<role>` (also for role `unknown`): the 著者 ID must be in
    `ids.people`.
  - Both `in_scope`: record in `report.loaded`, `(source_table, record, table)`
    not in `blocked`, and record not in `report.flagged(source_table, table)`.
- `report_no_longer_produced` in works and volumes reports only records in
  `report.loaded` (fixes #129), and skips tables in `ledger.LINK_TABLES`.

- [ ] **Step 1: Write the failing assertions.**
  - A relation removed: `test_relations.py::test_dropped_link_is_gone_and_kept`
    becomes `test_dropped_link_is_removed_and_reported`: one `link-removed` item
    for the child's record, target table `著作間の関連`, no `gone` item for it,
    and `PAIRS` is empty.
  - A credit removed: `test_end_to_end_rerun_is_noop` gains a run between runs 2
    and 3 with B1's `挿絵画家` emptied: the `関連` row of 山田太郎's 挿絵者
    credit is gone, and the CSV has one `link-removed` row for B1 and no `gone`
    row. Runs 1 and 2 stay as they are.
  - The `gone` assertions in `test_works.py` (lines 755–830) that name a link
    table expect `link-removed` instead; the others stay.
  - **#129**, `test_merge_fails_run`: a second run adds
    `manga("V8", hoseki, 13, "宝石の国１３（再）")`, so V2, V4 and V8 merge; the
    CSV has no `gone` row for V2 or V4.
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/load/test_relations.py tests/load/test_load_end_to_end.py -q`.
      Expected: FAIL (rows kept and reported `gone`).
- [ ] **Step 3: Implement** `flagged`, the three calls and the two
      `report_no_longer_produced` changes.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -q`, then
      `mise run check:stack` (the loaders changed). Expected: PASS.
- [ ] **Step 5: Commit**
      `airtable-coverage-check: removed relations and credits are removed and reported (D8, fixes #129)`.

### Task 8: deploy/README: step 11 and the cutover

**Files:**

- Modify: `deploy/README.md`, `CLAUDE.md`

Nothing changes on euterpe itself: no migration, no `deploy:sync`, no service.
The cutover load runs from the Mac over the tunnel, as step 11 does.

- [ ] **Step 1: Step 11.** After the paragraph on `data/review/<run>.csv`, add:
      each run prints a coverage line per table and writes
      `data/review/coverage-<stamp>.json`; an `unaccounted` line exits 1 even
      with `--allow-skips` (a loader gap, not data); `unknown-field` and
      `link-removed` lines are informational; a full run reads the base's table
      list, which needs the token's `schema.bases:read` scope, and exits 2
      without it.
- [ ] **Step 2: Add the section** "Cutover from Airtable" after the last one on
      main. Each command is one line, with no `\` and no `sudo`; secrets come
      only from `op` in environment variables:
  1. Freeze Airtable edits (the owner, by hand).
  2. Mac: re-export the schema and diff it; ask Claude to update `fields.py` for
     any new field: `uv run --locked python scripts/airtable-schema-export.py`,
     then `jj diff airtable_schema.json`, then
     `uv run --locked pytest tests/load/test_cli.py -k every_schema_field -q`.
  3. Clear #54's skips and merges in Airtable first (see #54); the load must
     exit 0.
  4. Mac, in one terminal (leave it running): `mise run deploy:tunnel`.
  5. Mac, in another: the full load, no `--only`, no `--allow-skips`:

     ```sh
     env LOAD_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" STORAGE_URL=https://manga-megami.<tailnet>.ts.net/storage/v1 STORAGE_SERVICE_KEY="$(op item get manga-megami --fields label=SERVICE_ROLE_KEY --reveal)" mise run load
     ```

  6. Check the summary. Expected:
     `{"partial":false,"allow_skips":false,"failed_step":null,"exit_status":0,"unaccounted":0,"discarded":0,"not_run":0}`.

     ```sh
     jq -c '{partial, allow_skips, failed_step, exit_status, unaccounted: (.unaccounted | length), discarded: ([.tables[].discarded] | add), not_run: ([.tables[].not_run] | add)}' "$(ls -t data/review/coverage-*.json | head -1)"
     ```

  7. Commit the record:
     `mkdir -p docs/cutover && cp "$(ls -t data/review/coverage-*.json | head -1)" docs/cutover/coverage-$(date +%F).json`,
     then ask Claude to commit it on a branch and open its PR.

  The section ends with D9's list of summaries that are not a cutover record:
  `partial: true`, `allow_skips: true`, a `failed_step` or any `discarded` or
  `not_run` count, any unaccounted record.

- [ ] **Step 3: CLAUDE.md, File structure:** one bullet, `docs/cutover/`: the
      cutover run's coverage summary (deploy/README "Cutover from Airtable").
- [ ] **Step 4: Run** `mise run format` and `mise run check`. Commit
      `airtable-coverage-check: the cutover procedure (D9)`.

### Task 9: Verification and the scenario map

- [ ] **Step 1: Run every check:** `mise run check`;
      `uv run --locked pytest -q`; `mise run check:stack`;
      `mise exec -- openspec validate airtable-coverage-check --strict`; and
      `grep -c provisional tests/load/fixtures/airtable_meta_tables.json`, which
      must print `0` (Task 2 Step 7 done). If the owner has not captured yet,
      the PR body says the table-list shape is unverified.
- [ ] **Step 2: Write the scenario → test map** (below) in the PR body.
- [ ] **Step 3: The PR,** as a draft. Its body has `Fixes #61` and `Fixes #129`,
      and "see #54" (never a closing word next to #54). Push and watch CI. It
      stays draft until Task 10's findings are fixed; then mark it ready, and
      squash-merge once CI passes, with the subject and body set
      (`gh pr merge N --squash --subject … --body-file …`).

### Task 10: OWNER-OR-CONTROLLER, with the owner's OK at the time: the dry run

Task 2.5 of the original tasks: a full run against live Airtable, read-only,
into a throwaway local database. Nothing is written to Airtable or euterpe, and
the load makes no NDL request. Ask the owner before starting; Airtable is read
twice per run (records and table list).

- [ ] **Step 1:** `orb start` if Docker isn't running, then a throwaway
      database:
      `docker run -d --name manga-coverage-trial -e POSTGRES_PASSWORD=trial -p 127.0.0.1:35432:5432 supabase/postgres:17.12.0.006`
- [ ] **Step 2:** the migrations (run again after a few seconds if refused):
      `env MIGRATE_DSN="postgresql://postgres:trial@127.0.0.1:35432/postgres" mise run deploy:migrate`
- [ ] **Step 3:** load, seed, load again (the seed makes the 雑誌 step's
      vocabularies), and read the second run:
      `env LOAD_DSN="postgresql://postgres:trial@127.0.0.1:35432/postgres" mise run load -- --no-images`,
      then
      `env LOAD_DSN="postgresql://postgres:trial@127.0.0.1:35432/postgres" mise run seed`,
      then the load line again.
- [ ] **Step 4: Expected:** zero unaccounted records, or each one explained.
      Each unaccounted record is a step path that keeps a record without `apply`
      (D3): fix it with an informational report item or `mark_loaded` with a
      reason, with a test, never an exemption list. Excluded tables show their
      totals. Skips and merges are #54's.
- [ ] **Step 5:** `docker rm -f manga-coverage-trial`. Then Gate 4: the owner
      reviews the result with the dry run's summary.

---

## Scenario → test map

**Every Airtable record is accounted for:**

| Scenario                                              | Test                                                                                                      | Task |
| ----------------------------------------------------- | --------------------------------------------------------------------------------------------------------- | ---- |
| A clean run accounts for every record                 | `test_load_end_to_end.py::test_end_to_end_rerun_is_noop`, run 1                                           | 3    |
| A merge that loads no record is reported, not lost    | `test_load_end_to_end.py::test_merge_fails_run`                                                           | 3    |
| A record no loader looked at fails the run            | `test_cli.py::test_unaccounted_records_fail_even_with_allow_skips` (new), 作品's record                   | 3    |
| --allow-skips does not hide an unaccounted record     | the same test (it runs with `--allow-skips`)                                                              | 3    |
| A table nobody loads fails until it is excluded       | the same test, 新しい表's record                                                                          | 3    |
| A record loaded only by an earlier run is unaccounted | `test_end_to_end_rerun_is_noop`, run 3                                                                    | 3    |
| Excluded tables are counted as they are at the fetch  | `test_end_to_end_rerun_is_noop`, run 2                                                                    | 3    |
| A failed step records what it discarded               | `test_cli.py::test_failed_step_prints_the_database_message`                                               | 4    |
| Every run writes a coverage summary                   | `test_end_to_end_rerun_is_noop` run 1 (success); `test_failed_step_prints_the_database_message` (failure) | 3, 4 |
| A partial run says so                                 | `test_cli.py::test_step_receives_every_fetched_table`                                                     | 3    |
| A new field in the schema fails the field check       | `test_cli.py::test_every_schema_field_is_read_or_ignored` (new)                                           | 5    |
| A field added since the export is noticed             | `test_cli.py::test_step_receives_every_fetched_table`                                                     | 5    |

**A link removed in Airtable is reported:**

| Scenario                                            | Test                                                                                                    | Task |
| --------------------------------------------------- | ------------------------------------------------------------------------------------------------------- | ---- |
| A removed pen-name link is removed and reported     | `test_people.py::test_one_sided_link_loads_once_and_rerun_adds_nothing`, run 4                          | 6    |
| A removed circle membership is removed and reported | `test_circles.py::test_two_authors_one_circle_load_and_rerun_adds_nothing`, run 3                       | 6    |
| A removed link edited in Postgres is kept           | `test_publishers.py::test_relationship_rerun_is_stable_and_edit_is_kept`, last run                      | 6    |
| A removed link does not fail the run                | the pen-name run 4 (`exit_status(False) == 0`); `test_ledger.py::test_withdraw_deletes_an_unedited_row` | 6    |
