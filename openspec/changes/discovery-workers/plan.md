# discovery-workers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Status:** Gate 3 approved by the owner 2026-12-13; execution subagent-driven.

**Goal:** Find new volumes of followed series in NDL Search (JPRO's forthcoming
records), add them as `pending` candidates, keep ISBNs filled from NDL on a
schedule, and keep the Airtable loaders from duplicating discovered volumes.

**Architecture:** A new `scripts/discover/` package, run daily on euterpe as
`discovery_worker`. It harvests NDL's `jpro-book` OAI-PMH set in windows
measured on NDL's clock, matches records locally against followed series'
edition runs, searches each series monthly as a safety net, and spends the rest
of a request budget on the existing NDL ISBN lookup. The shared NDL client in
`scripts/load/ndl.py` is re-paced for a server at capacity. One migration adds
the worker's grants, RLS policies, two bookkeeping tables, two ledger functions
and a triage view.

**Tech Stack:** Python 3.14 (uv), psycopg 3, requests, `xml.etree`, PostgreSQL
17 (supabase/postgres), pgTAP, pytest, Docker Compose on Synology DSM.

**Spec:** `openspec/changes/discovery-workers/` — `proposal.md`,
`specs/ingestion/discovery/spec.md`, `specs/ingestion/airtable-loaders/spec.md`,
`specs/platform/deployment/spec.md`, and `design.md` (decisions D1–D13). The
spec deltas are the authority; the design argues from them.

## Global Constraints

- Version control is jj: commit with `jj commit -m "<message>"`, ending the
  message with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never
  run `git commit`, `checkout`, `rebase`, `stash` or `worktree`. Never push.
- Schema changes go in one new migration
  `supabase/migrations/20261213000100_discovery_workers.sql`; regenerate
  `manga.sql` with `mise run db:dump`, never by hand (ADR-005). pgTAP in
  `supabase/tests/180_discovery_workers.test.sql`, one transaction.
- Schema rules (`.claude/rules/schema.md`): every FK `ON DELETE RESTRICT`;
  `created_at`/`modified_at` with the `update_modified_at()` trigger on entity
  tables; `text`, never `varchar`; `timestamptz`; names all English or all
  Japanese; natural keys and `FD:` lines as `000_harness` enforces; comments
  cite the spec or ADR (`COMMENT ON … IS '… (spec ingestion/discovery)'`).
- New functions: supabase/postgres grants EXECUTE on new functions to anon,
  authenticated and service_role by default; revoke from
  `PUBLIC, anon, authenticated, service_role` explicitly, then grant to the
  named roles.
- No API role (`anon`, `authenticated`, `service_role`) gets anything on schema
  `ingest`. `discovery_worker` gets `USAGE` on it and EXECUTE on the two
  SECURITY DEFINER functions of D5 only, never table privileges.
- NDL client values (spec ingestion/discovery, design D6): requests one at a
  time, each starting ≥ 30 s after the previous one ended; on 429, timeout or
  5xx wait 60, 120, then 240 s (a longer `Retry-After` replaces the delay); give
  up on a request after 3 retries; stop all requests after 5 failed requests in
  a row; timeout 60 s; User-Agent exactly
  `manga-db/0.2 (+https://github.com/othiym23/manga-db)`; OpenSearch page
  size 200.
- Harvest values (D1): set `jpro-book`, `metadataPrefix=dcndl`; windows ≤ 24 h;
  start = `harvested_through` − 24 h; first run starts 7 days back; a window
  whose `completeListSize` exceeds 10,000 is halved, down to 1 minute, then
  skipped.
- Other values: monthly search interval 30 days; ISBN lookup retry interval 30
  days; default run budget 90 requests; schedule 03:30 in `Asia/Tokyo`; worker
  `mem_limit: 256m`.
- Requests go only to `ndlsearch.ndl.go.jp`. No publisher or retailer host.
- Tests never touch the network: NDL replies come from fixtures under
  `tests/discover/fixtures/` and `tests/load/fixtures/ndl/`, built from live
  captures (`data/captures/`, gitignored). Live calls happen only in Task 14,
  with the owner present.
- Secrets never on a command line: DSNs come from `DISCOVER_DSN` / `LOAD_DSN`,
  set from `op` at call time. Never read or print euterpe's `.env`.
- Markdown: `mise run format`, then `mise run check:md-lint -- <files>`. Python:
  ruff via `mise run check`. SQL: `mise run check:sql`.

## Review Focus

1. **Width and spacing variants in titles.** JPRO writes 「キャシャーンＲ　3」
   for 著作 「キャシャーンR」; matching must normalize (NFKC, spaces) on both
   sides. Pinned in Task 5 (`test_fullwidth_title_matches`).
2. **The same ISBN twice in one run** (harvest overlap, or harvest plus monthly
   search) must create one volume. Pinned in Task 8
   (`test_same_isbn_in_harvest_and_search_creates_once`).
3. **A followed series with no 体現形 yet** has no publisher, so no source
   locator and no run to copy from: skip it and report it, never crash. Pinned
   in Task 5 (`test_series_without_manifestation_has_no_run`) and Task 8
   (`test_ensure_sources_skips_series_without_manifestation`).
4. **The database failing mid-run** must still leave a report (spec: written
   whether or not the run succeeded). Pinned in Task 10
   (`test_report_written_when_database_fails`).
5. **A matching JPRO record without a usable ISBN** (none, or invalid) creates
   nothing and is counted, not reviewed. Pinned in Task 5
   (`test_record_without_isbn_is_counted_not_created`).

---

### Task 1: Migration — grants, policies, bookkeeping tables, ledger functions, triage view

**Files:**

- Create: `supabase/migrations/20261213000100_discovery_workers.sql`
- Create: `supabase/tests/180_discovery_workers.test.sql`
- Modify: `manga.sql` (regenerated)

**Interfaces:**

- Produces (SQL): tables
  `discovery_harvest (set_spec text PRIMARY KEY, harvested_through timestamptz NOT NULL, created_at, modified_at)`
  and
  `isbn_lookup_attempt ("体現形_id" integer PRIMARY KEY REFERENCES "体現形" ON DELETE RESTRICT, attempted_at timestamptz NOT NULL, outcome text NOT NULL CHECK (outcome IN ('set', 'review', 'no-match', 'failed')), created_at, modified_at)`;
  functions `ingest.note_isbn_set("体現形_id" integer, isbn text) RETURNS void`
  and
  `ingest.source_of(target_table text, id integer) RETURNS TABLE (source_table text, source_record text)`
  (no row when there is no ledger source), both SECURITY DEFINER,
  `SET search_path = public, ingest, pg_temp`, EXECUTE only for `postgres` and
  `discovery_worker`; helper
  `public.is_loaded_manifestation("体現形_id" integer) RETURNS boolean`
  (SECURITY DEFINER, STABLE, EXECUTE for `authenticated` and
  `discovery_worker`), because `discovery_candidates` runs as the caller and
  `authenticated` cannot read `ingest`; view `discovery_candidates`
  (`security_invoker`) with columns
  `"個別資料_id", "体現形_id", "著作の優先タイトル", edition_type, "巻次", release_date, "出版社", isbn, created_at`.

- [ ] **Step 1: Write the pgTAP file** with these assertions (as
      `discovery_worker` via `SET LOCAL ROLE` where noted), in a transaction
      that seeds one 著作/表現形/巻/体現形/出版社/シリーズ membership:

```sql
SELECT has_table('discovery_harvest');
SELECT has_table('isbn_lookup_attempt');
SELECT col_is_pk('isbn_lookup_attempt', '体現形_id');
SELECT fk_ok('isbn_lookup_attempt', '体現形_id', '体現形', 'id');
-- as discovery_worker:
SELECT throws_ok($$INSERT INTO "個別資料" ("体現形_id", status) VALUES (…, 'want')$$, '42501');
SELECT lives_ok($$INSERT INTO "個別資料" ("体現形_id", status) VALUES (…, 'pending')$$);
SELECT throws_ok($$INSERT INTO discovery_source ("表現形_id", kind, locator)
    VALUES (…, 'publisher_series_page', 'https://example.jp/s/1')$$, '42501');
SELECT lives_ok($$INSERT INTO discovery_source ("表現形_id", kind, locator)
    VALUES (…, 'ndl_search', 'title=テスト&publisher=テスト社')$$);
SELECT throws_ok($$UPDATE "体現形" SET "版表示" = '特装版' WHERE id = …$$, '42501');
SELECT lives_ok($$UPDATE "体現形" SET isbn = '9784253021432' WHERE id = …$$);
SELECT lives_ok($$INSERT INTO discovery_harvest VALUES ('jpro-book', now())$$);
SELECT lives_ok($$UPDATE discovery_harvest SET harvested_through = now()$$);
SELECT lives_ok($$INSERT INTO isbn_lookup_attempt ("体現形_id", attempted_at, outcome) VALUES (…, now(), 'no-match')$$);
SELECT results_eq($$SELECT count(*)::int FROM "個別資料" WHERE status IN ('want','queued')$$, …);  -- SELECT allowed
SELECT ok(has_function_privilege('discovery_worker', 'ingest.note_isbn_set(integer, text)', 'EXECUTE'));
SELECT ok(NOT has_function_privilege('authenticated', 'ingest.note_isbn_set(integer, text)', 'EXECUTE'));
SELECT ok(NOT has_function_privilege('authenticated', 'ingest.source_of(text, integer)', 'EXECUTE'));
SELECT throws_ok($$SELECT * FROM ingest.load_source$$, '42501');  -- as discovery_worker
-- as authenticated:
SELECT lives_ok($$SELECT * FROM discovery_candidates$$);
-- the view lists a pending copy with no ledger source, and not one with a source
SELECT results_eq($$SELECT "個別資料_id" FROM discovery_candidates$$, ARRAY[…]);
SELECT unalike(col_description('edition_run'::regclass,
    (SELECT attnum FROM pg_attribute WHERE attrelid = 'edition_run'::regclass AND attname = '既刊')),
    '%by discovery%');
```

- [ ] **Step 2: Run** `mise run db:test`. Expected: the new file fails (missing
      tables and functions); all earlier files pass.
- [ ] **Step 3: Write the migration.** Contents, in order: the two tables with
      comments, `update_modified_at` triggers, and grants (`discovery_worker`:
      SELECT/INSERT/UPDATE on both; `authenticated`: SELECT; none for `anon`);
      `GRANT UPDATE (isbn) ON "体現形" TO discovery_worker`;
      `GRANT SELECT ("体現形_id", status) ON "個別資料" TO discovery_worker` and
      policy `discovery_reads_status` FOR SELECT TO discovery_worker USING
      (true); `ALTER TABLE discovery_source ENABLE ROW LEVEL SECURITY` with
      policies `owner_full_access` (ALL TO authenticated),
      `discovery_reads_sources` (SELECT TO discovery_worker),
      `discovery_inserts_ndl_search` (INSERT TO discovery_worker WITH CHECK
      (kind = 'ndl_search')), `discovery_updates_checked` (UPDATE TO
      discovery_worker USING (true) WITH CHECK (true)), and
      `GRANT INSERT ON discovery_source` plus `USAGE` on
      `discovery_source_id_seq` to discovery_worker;
      `GRANT USAGE ON SCHEMA ingest TO discovery_worker`; the two ledger
      functions (bodies: the
      `UPDATE ingest.load_target SET written = jsonb_set(written,     '{isbn}', to_jsonb(isbn)), written_at = now() WHERE target_table = '体現形'     AND target_key = jsonb_build_object('id', 体現形_id)`
      now in `ndl.py`, and the
      `SELECT source_table, source_record FROM ingest.load_source …` now in
      `ndl._source_of`); the view `discovery_candidates` (pending 個別資料 whose
      体現形 has no `ingest.load_source` row for target `体現形`, newest
      `created_at` first; it calls `is_loaded_manifestation`);
      `COMMENT ON COLUMN edition_run."既刊" IS 'Volumes published,     maintained by hand (spec ingestion/discovery: discovery does not maintain     it)'`.
      Every new object gets a `COMMENT` citing the spec.
- [ ] **Step 4: Run** `mise run db:dump`, then `mise run db:test` and
      `mise run check:sql`. Expected: all pass, `manga.sql` current.
- [ ] **Step 5: Commit**
      `feat(schema): discovery worker grants, harvest and     lookup bookkeeping, triage view`.

### Task 2: Re-pace the shared NDL client

**Files:**

- Modify: `scripts/load/ndl.py` (constants, `Client`)
- Modify: `scripts/load/authority.py` (any copy of the User-Agent)
- Test: `tests/load/test_ndl.py`

**Interfaces:**

- Produces:
  `ndl.USER_AGENT = "manga-db/0.2 (+https://github.com/othiym23/manga-db)"`;
  `ndl.PAGE = 200`;
  `@dataclass(frozen=True) class Refusal: status: int | None; url: str; retry_after: str | None`;
  `class Client(session, min_interval: float = 30.0, backoff: tuple[float, ...] = (60, 120, 240), give_up_after: int = 5, timeout: float = 60.0, budget: int | None = None, sleep=time.sleep, clock=time.monotonic, now=lambda: datetime.now(UTC))`
  with `get(endpoint, params) -> bytes | None`, properties `gave_up: bool`,
  `budget_spent: bool`, `requests_made: int`, and attribute
  `refusals: list[Refusal]`. `failures` now counts consecutive failed `get`
  calls (reset by a 200) instead of searches. `search(title, publisher)`
  unchanged in signature.

- [ ] **Step 1: Write the failing tests** (fake session returning scripted
      replies, fake clock and sleep that record calls):

```python
def test_requests_start_30s_after_previous_ended(): ...
    # two gets; recorded sleeps sum so that start2 - end1 >= 30
def test_backoff_60_120_240_then_give_up_on_request(): ...
    # four 429 replies: sleeps after the request waits include 60, 120, 240; get returns None
def test_retry_after_seconds_longer_than_backoff_wins():
    # 429 with Retry-After: 120 -> the first retry waits >= 120
def test_retry_after_http_date_is_honoured(): ...
def test_timeout_counts_as_failure_and_is_retried(): ...  # session raises requests.Timeout
def test_five_failed_gets_in_a_row_give_up(): ...  # gave_up True; a 6th get makes no request
def test_success_resets_consecutive_failures(): ...
def test_budget_spent_makes_no_request():
    # budget=2: third get returns None, session called twice, budget_spent True
def test_refusals_record_status_and_retry_after(): ...
def test_user_agent_names_the_repository():
    assert sent_headers["User-Agent"] == "manga-db/0.2 (+https://github.com/othiym23/manga-db)"
def test_search_pages_by_200(): ...  # params cnt == 200, idx 1 then 201
```

- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_ndl.py -v`.
      Expected: the new tests FAIL; existing ones that assumed 2 s / 10-30-90 s
      are updated in the same step to the new defaults.
- [ ] **Step 3: Implement** the `Client` changes. Each retry of one request
      counts against the budget. A request that exhausts its retries counts as
      one consecutive failure.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -v`. Expected: PASS
      (authority and isbn tests included).
- [ ] **Step 5: Commit**
      `feat(load): pace NDL requests for a server at capacity`.

### Task 3: Report prefix and discovery kinds

**Files:**

- Modify: `scripts/load/report.py`
- Test: `tests/load/test_report.py`

**Interfaces:**

- Produces:
  `Report.write_csv(directory, titles=None, prefix: str = "load") -> Path`
  writing `<prefix>-<UTC stamp>.csv`; new `Kind` members
  `DISCOVERED = "discovered"`, `DISCOVERY_REVIEW = "discovery-review"`,
  `KNOWN_AWAITING_ISBN = "known-awaiting-isbn"`,
  `REQUEST_FAILED = "request-failed"`, `HARVEST_WINDOW = "harvest-window"`,
  `HARVEST_SKIPPED = "harvest-skipped"`, `SUMMARY = "summary"`,
  `ADOPTED_DISCOVERED = "adopted-discovered"`. None is in `FAILING`.

- [ ] **Step 1: Write the failing tests:** `test_write_csv_prefix` (file name
      starts `discover-`), `test_discovery_kinds_not_failing` (a report holding
      one of each new kind has `exit_status(False) == 0`).
- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_report.py -v`.
      Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the same. Expected: PASS.
- [ ] **Step 5: Commit** `feat(load): report prefix and discovery kinds`.

### Task 4: OAI-PMH parsing

**Files:**

- Create: `scripts/discover/oai.py` (no `__init__.py`: like `scripts/load`, the
  directory runs as `python scripts/discover` with bare imports, D10)
- Create: `tests/discover/conftest.py` (puts `scripts/load` and
  `scripts/discover` on `sys.path`; loads `tests/load/conftest.py` by spec, as
  that file loads the deploy one, and re-exports `migrated_db`)
- Create: `tests/discover/fixtures/oai-jpro-book-page.xml` (from
  `data/captures/oai-jpro-book-2026-12-11-page1.xml`, trimmed to
  the 魔王 record, two other books, the resumption token, plus one hand-added
  deleted header), `tests/discover/fixtures/oai-jpro-book-last-page.xml` (empty
  token), `tests/discover/fixtures/README.md` (capture date and command)
- Test: `tests/discover/test_oai.py`

**Interfaces:**

- Consumes: `ndl.Candidate`, `isbn.normalize`.
- Produces: `oai.ENDPOINT = "https://ndlsearch.ndl.go.jp/api/oaipmh"`,
  `oai.SET = "jpro-book"`;
  `@dataclass(frozen=True) class Record(Candidate): issued: str | None = None`;
  `@dataclass(frozen=True) class OaiPage: records: list[Record]; token: str | None; complete_list_size: int | None; response_date: datetime`;
  `parse_oai(xml: bytes) -> OaiPage` (deleted records dropped; title = first
  `dcterms:title`; publisher = `dcterms:publisher` names joined with " / ";
  `volume` = `dcndl:volume` if present; `edition` = `dcndl:edition`);
  `list_params(start: datetime, until: datetime | None) -> dict[str, str]` and
  `resume_params(token: str) -> dict[str, str]`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_parse_first_page():
    page = oai.parse_oai(FIXTURE.read_bytes())
    r = next(r for r in page.records if "魔王" in r.title)
    assert r.title == "貧乏家族の長男はやがて『魔王』に成り上がる 1"
    assert r.issued == "2027-01-10"
    assert r.isbns == frozenset({"9784049525755"})
    assert "ＫＡＤＯＫＡＷＡ" in r.publisher
    assert page.complete_list_size == 1140
    assert page.token  # non-empty
    assert page.response_date == datetime(2026, 12, 13, 13, 44, 42, tzinfo=UTC)
def test_deleted_record_dropped(): ...
def test_last_page_has_no_token(): ...
def test_list_params_formats_utc_seconds():
    assert oai.list_params(datetime(2026,12,13,18,30,tzinfo=UTC), None) == {
        "verb": "ListRecords", "metadataPrefix": "dcndl", "set": "jpro-book",
        "from": "2026-12-13T18:30:00Z"}
def test_resume_params_carry_only_the_token(): ...
```

- [ ] **Step 2: Run** `uv run --locked pytest tests/discover/test_oai.py -v`.
      Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `oai.py` with `xml.etree`. Namespaces from the
      fixture (`dcterms`, `dcndl`, `foaf`, `rdf`, OAI).
- [ ] **Step 4: Run** the same. Expected: PASS.
- [ ] **Step 5: Commit** `feat(discover): parse NDL OAI-PMH pages`.

### Task 5: Title matching, edition runs and classification

**Files:**

- Modify: `scripts/load/ndl.py` (add `match_title`)
- Create: `scripts/discover/series.py`
- Test: `tests/load/test_ndl.py` (match_title), `tests/discover/test_series.py`

**Interfaces:**

- Produces:
  `@dataclass(frozen=True) class TitleMatch: kind: Literal["volume", "unreadable", "other"]; volume: str | None; edition_marker: str | None`;
  `ndl.match_title(c: Candidate, work_title: str) -> TitleMatch` (markers
  `新装版, 文庫版, 完全版, 愛蔵版, 新版` removed from either end first; volume
  forms per D2). In `series.py`:
  `@dataclass(frozen=True) class Run: expression_id: int; edition_type: str; work_title: str; volumes: frozenset[str]; latest_manifestation_id: int; publisher_id: int; publisher_name: str; adult: bool; series_ids: tuple[int, ...]`;
  `load_runs(conn) -> list[Run]` (followed series only; latest by `release_date`
  desc nulls last, 巻次 desc in `natural_sort`, id desc);
  `@dataclass(frozen=True) class Outcome: kind: Literal["unmatched", "no-isbn", "seen", "known-isbn", "known-awaiting-isbn", "review", "create"]; run: Run | None; volume: str | None; isbn: str | None; detail: str`;
  `classify(record: Candidate, runs: Sequence[Run], isbns_on_manifestations: set[str], seen: set[str]) -> Outcome`;
  `load_known_isbns(conn) -> tuple[set[str], set[str]]` (ISBNs on 体現形, ISBNs
  in seen_identifier for `ndl_search`).

- [ ] **Step 1: Write the failing tests** for `match_title` (pure):

```python
def test_match_title_number(): # 「冷たくて 柔らか 8」 vs 冷たくて 柔らか -> volume "8"
def test_match_title_bracketed_kodansha():  # 「生徒会にも穴はある！(014)」 -> "14"
def test_match_title_number_with_kan(): # 「X 3巻」 -> "3"
def test_match_title_fullwidth(): # 「キャシャーンＲ　3」 vs キャシャーンR -> "3"
def test_match_title_alone_is_unreadable(): # 「X」 -> unreadable
def test_match_title_jo_ge_unreadable():  # 「X 上」, 「X 後編」 -> unreadable
def test_match_title_other_words_is_other(): # 「ダンダダン ダイズカン」 -> other
def test_match_title_marker_reported(): # 「新装版 名探偵マーニー 7」 -> volume "7", marker 新装版
def test_match_title_volume_field_wins(): # dcndl:volume "8" -> "8"
def test_match_title_nonnumeric_volume_field_unreadable(): # "32巻1号" -> unreadable
```

- [ ] **Step 2: Write the failing tests** for `classify` (pure, with hand-built
      `Run`s) and `load_runs` (database):

```python
def test_create_new_volume():          # run has 1-7, record vol 8, new ISBN -> "create"
def test_fullwidth_title_matches():    # Review Focus 1
def test_other_publisher_unmatched():  # publisher differs -> "unmatched"
def test_isbn_on_manifestation_is_known(): # -> "known-isbn"
def test_seen_isbn_is_seen():          # -> "seen"
def test_existing_volume_awaiting_isbn(): # vol 5 in run, new ISBN -> "known-awaiting-isbn"
def test_special_edition_review():     # edition 特装版 -> "review"
def test_unreadable_volume_review():   # -> "review"
def test_several_runs_without_marker_review():  # 単行本 + 新装版 runs, no marker -> "review"
def test_marker_selects_run():         # 新装版 marker -> the 新装版 run
def test_marker_for_missing_run_review():
def test_record_without_isbn_is_counted_not_created():  # Review Focus 5 -> "no-isbn"
def test_load_runs_latest_by_release_date(migrated_db): ...
def test_load_runs_excludes_completed(migrated_db): ...   # 完結 and 打ち切り
def test_series_without_manifestation_has_no_run(migrated_db): ...  # Review Focus 3
```

- [ ] **Step 3: Run**
      `uv run --locked pytest tests/load/test_ndl.py     tests/discover/test_series.py -v`.
      Expected: FAIL.
- [ ] **Step 4: Implement.** `classify` applies D2's order: unmatched / no-isbn,
      then ISBN on 体現形, seen, unreadable, 巻次 present, not plain
      (`ndl._is_plain`), create.
- [ ] **Step 5: Run** the same. Expected: PASS.
- [ ] **Step 6: Commit**
      `feat(discover): match records to followed series' runs`.

### Task 6: Creating a discovered volume

**Files:**

- Create: `scripts/discover/create.py`
- Test: `tests/discover/test_create.py`

**Interfaces:**

- Consumes: `series.Run`, `db.retry_serializable`.
- Produces:
  `create_volume(conn, run: Run, volume: str, isbn: str, issued: str | None) -> int`
  (returns the 個別資料 id; one transaction, committed; raises `psycopg.Error`
  after rollback if the database refuses);
  `record_seen(conn, isbn: str) -> None` (`INSERT … ON CONFLICT DO NOTHING`,
  kind `ndl_search`).

- [ ] **Step 1: Write the failing tests** (database, connected as
      `discovery_worker`: the test sets a password on the role in the fresh
      database and connects with it, so grants are exercised):

```python
def test_creates_volume_manifestation_copy(migrated_db):
    # 巻 8 with the run's edition_type; 体現形 isbn, 冊子, 通常版, publisher and
    # 成年コミック of the latest; release_date 2027-01-10; シリーズ rows copied;
    # one 個別資料 status pending; seen_identifier row for the ISBN
def test_partial_date_gives_null_release_date(migrated_db): ...  # issued "2027-01"
def test_refused_insert_rolls_back(migrated_db):
    # an ISBN already on another 体現形 -> psycopg.Error; no 巻 left behind
def test_record_seen_is_idempotent(migrated_db): ...
```

- [ ] **Step 2: Run** `uv run --locked pytest tests/discover/test_create.py -v`.
      Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the same. Expected: PASS.
- [ ] **Step 5: Commit** `feat(discover): create pending volumes`.

### Task 7: The harvest

**Files:**

- Create: `scripts/discover/harvest.py`
- Test: `tests/discover/test_harvest.py`

**Interfaces:**

- Consumes: `oai.parse_oai`, `oai.list_params`, `oai.resume_params`,
  `ndl.Client.get`, `series.classify`, `create.create_volume`,
  `create.record_seen`, `report.Report`.
- Produces: constants `WINDOW = timedelta(days=1)`,
  `OVERLAP = timedelta(days=1)`, `FIRST_RUN_BACK = timedelta(days=7)`,
  `OVERSIZED = 10_000`, `MIN_WINDOW = timedelta(minutes=1)`;
  `@dataclass class Tally: created: int = 0; seen: int = 0; unmatched: int = 0; no_isbn: int = 0; reviewed: int = 0; awaiting: int = 0`;
  `handle(conn, record: Candidate, outcome: Outcome, report, tally: Tally, known: set[str], seen: set[str]) -> None`
  (acts on one outcome: creates, records seen, reports; adds created ISBNs to
  `known` so a later duplicate in the same run is "known-isbn");
  `harvest(conn, client: Client, runs: list[Run], known: set[str], seen: set[str], report, tally, now: Callable[[], datetime]) -> None`.

- [ ] **Step 1: Write the failing tests** (fake client returning fixture pages
      in order and recording params; database for progress):

```python
def test_next_run_starts_a_day_before_last_end(migrated_db):
    # discovery_harvest = 2026-12-14T18:30Z -> first request from=2026-12-13T18:30:00Z
def test_last_window_has_no_until(migrated_db): ...
def test_progress_is_ndl_response_date(migrated_db):
    # after a complete open window, harvested_through == fixture responseDate
def test_resumption_token_followed(migrated_db): ...
def test_interrupted_window_leaves_progress(migrated_db):
    # second page get -> None: harvested_through unchanged
def test_first_run_starts_seven_days_back(migrated_db): ...
def test_oversized_window_is_halved(migrated_db):
    # first page completeListSize 300000 -> next request covers half the span, no resume
def test_unsplittable_window_skipped_and_reported(migrated_db):
    # one-minute window still > 10000 -> progress past it, Kind.HARVEST_SKIPPED
def test_harvest_window_reported(migrated_db): ...  # Kind.HARVEST_WINDOW with from/until and record count
def test_budget_spent_stops_between_pages(migrated_db): ...
```

- [ ] **Step 2: Run**
      `uv run --locked pytest tests/discover/test_harvest.py -v`. Expected:
      FAIL.
- [ ] **Step 3: Implement** per D1. Window walk: from the start point, windows
      `[s, s + WINDOW)` while `s + WINDOW` is before NDL's latest known
      `responseDate` (before the first reply, the worker's clock); then one open
      window. On a first page over `OVERSIZED`, replace the window by its two
      halves (recursively, not below `MIN_WINDOW`) before reading further pages.
      Progress is upserted after each complete window.
- [ ] **Step 4: Run** the same. Expected: PASS.
- [ ] **Step 5: Commit** `feat(discover): harvest JPRO records on NDL's clock`.

### Task 8: Monthly NDL search sources

**Files:**

- Create: `scripts/discover/search.py`
- Test: `tests/discover/test_search.py`

**Interfaces:**

- Consumes: `ndl.Client.search`, `series.Run`, `series.classify`,
  `harvest.handle`, `harvest.Tally`.
- Produces: `MONTHLY = timedelta(days=30)`;
  `ensure_sources(conn, report) -> int` (inserts `ndl_search` sources, locator
  `title=<著作 title>&publisher=<latest 出版社.native_name>`, for followed
  series without one; reports series with no
  体現形 as `discovery-review`);
  `@dataclass(frozen=True) class Source: id: int; expression_id: int; title: str; publisher: str`;
  `due_sources(conn) -> list[Source]` (enabled, followed, last checked NULL or
  older than 30 days, NULLs first then oldest);
  `parse_locator(locator: str) -> tuple[str, str]` (split on the first
  `&publisher=`, strip `title=`);
  `check_sources(conn, client, runs, known, seen, report, tally) -> None`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_followed_series_gains_one_source(migrated_db): ...
def test_disabled_source_left_alone(migrated_db): ...   # not duplicated, not queried
def test_recently_checked_source_waits(migrated_db): ...  # checked 10 days ago
def test_completed_series_not_searched(migrated_db): ...  # 完結
def test_last_checked_set_only_on_success(migrated_db): ...
def test_failed_query_reported_and_run_continues(migrated_db): ...  # Kind.REQUEST_FAILED
def test_ensure_sources_skips_series_without_manifestation(migrated_db): ...  # Review Focus 3
def test_same_isbn_in_harvest_and_search_creates_once(migrated_db): ...  # Review Focus 2
def test_parse_locator_handles_ampersand_in_title(): ...
```

- [ ] **Step 2: Run** `uv run --locked pytest tests/discover/test_search.py -v`.
      Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the same. Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(discover): monthly NDL search per followed series`.

### Task 9: Scheduled ISBN lookup

**Files:**

- Modify: `scripts/load/ndl.py` (`_SELECT`, `_decide_one`, `_source_of`, `run`)
- Modify: `scripts/load/__main__.py` (`run_isbn` passes `skip_recent=False`)
- Test: `tests/load/test_ndl.py`

**Interfaces:**

- Consumes: `ingest.note_isbn_set`, `ingest.source_of`, `isbn_lookup_attempt`
  (Task 1).
- Produces:
  `ndl.run(conn, client, report, limit: int | None, skip_recent: bool = False) -> None`;
  `RETRY_AFTER = timedelta(days=30)`. Every lookup upserts `isbn_lookup_attempt`
  with outcome `set`, `review`, `no-match` or `failed`. `run` stops when
  `client.gave_up` or `client.budget_spent`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_sure_match_sets_isbn_and_attempt(migrated_db): ...  # want 体現形 gains ISBN; attempt 'set'
def test_no_match_waits_30_days(migrated_db):
    # attempt 'no-match' 10 days ago, skip_recent=True -> not searched
def test_failed_attempt_is_retried(migrated_db): ...  # outcome 'failed' -> searched again
def test_manual_run_ignores_attempts(migrated_db): ...  # skip_recent=False searches it
def test_ledger_updated_through_function(migrated_db): ...  # load_target.written has the ISBN
def test_runs_as_discovery_worker(migrated_db): ...  # connected as the role, no permission errors
def test_budget_spent_stops_lookup(migrated_db): ...
```

- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_ndl.py -v`.
      Expected: FAIL.
- [ ] **Step 3: Implement.** Replace the direct `ingest` statements with
      `SELECT ingest.note_isbn_set(%s, %s)` and
      `SELECT * FROM     ingest.source_of('体現形', %s)`.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -v`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(load): ISBN lookup remembers attempts`.

### Task 10: The run and its command line

**Files:**

- Create: `scripts/discover/runner.py`, `scripts/discover/__main__.py`
- Modify: `mise.toml` (task `discover`)
- Test: `tests/discover/test_runner.py`

**Interfaces:**

- Consumes: everything above.
- Produces: `runner.run(conn, client, report) -> None` (phases in order:
  `ensure_sources`, `harvest`, `check_sources`,
  `ndl.run(..., skip_recent=True)`; then a `summary` line with the `Tally`
  counts and refusals); CLI
  `python scripts/discover run [--budget N] [--report-dir DIR]` (DSN from
  `DISCOVER_DSN`; report dir default `data/review`, or `DISCOVER_REPORT_DIR`;
  report prefix `discover`; exit 0 unless the database fails or the report can't
  be written, then 1; missing DSN 2). mise task `discover` runs
  `uv run --locked python scripts/discover run`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_phases_run_in_order_and_share_budget(migrated_db): ...  # fake client, budget 3
def test_ndl_down_exits_zero_with_report(migrated_db, tmp_path): ...  # every get None
def test_report_written_when_database_fails(tmp_path): ...  # Review Focus 4: connection drops mid-run -> CSV exists, exit 1
def test_missing_dsn_exits_2(): ...
def test_requests_only_to_ndl(migrated_db): ...  # every URL the fake session saw starts https://ndlsearch.ndl.go.jp/
def test_report_lists_checked_failed_created(migrated_db, tmp_path): ...  # spec "A run with a failure still reports"
```

- [ ] **Step 2: Run** `uv run --locked pytest tests/discover/test_runner.py -v`.
      Expected: FAIL.
- [ ] **Step 3: Implement.** The report is written in a `finally`.
- [ ] **Step 4: Run** `uv run --locked pytest tests/discover -v`. Expected:
      PASS.
- [ ] **Step 5: Commit** `feat(discover): daily run and mise task`.

### Task 11: Loader reconciliation with discovered volumes

**Files:**

- Modify: `scripts/load/volumes.py` (manifestation and copy placement)
- Test: `tests/load/test_discovered_adoption.py`

**Interfaces:**

- Consumes: the ledger (`ingest.load_source`), `Kind.ADOPTED_DISCOVERED`.
- Produces: no new public function; the loader's 体現形 and 個別資料 placement
  adopts discovery-created rows per D11.

- [ ] **Step 1: Write the failing tests** (seed a discovered volume the way
      `create.create_volume` does, then run the loader on Airtable records built
      with `rec()`):

```python
def test_record_without_isbn_adopts_discovered(migrated_db):
    # 巻 8 has one 体現形, ISBN kept, one copy with status 'want'
def test_record_with_same_isbn_adopts_discovered_copy(migrated_db):
    # one copy, status 'purchased'
def test_different_edition_not_adopted(migrated_db):
    # 特装版 record gets its own 体現形 and copy; discovered rows unchanged
def test_adoption_reported(migrated_db): ...  # Kind.ADOPTED_DISCOVERED
def test_rerun_after_adoption_changes_nothing(migrated_db): ...
```

- [ ] **Step 2: Run**
      `uv run --locked pytest     tests/load/test_discovered_adoption.py -v`.
      Expected: FAIL.
- [ ] **Step 3: Implement.** "Discovery-created" = no `ingest.load_source` row
      for that target. Never write a NULL ISBN over a discovered one.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -v`. Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(load): adopt discovered volumes instead of duplicating`.

### Task 12: Schedule, image and compose service

**Files:**

- Create: `scripts/discover/schedule.py`, `deploy/worker/Dockerfile`,
  `deploy/worker/.gitignore` (`app/`)
- Modify: `scripts/discover/__main__.py` (`schedule` subcommand),
  `deploy/compose.yaml` (service `worker`), `mise.toml` (task
  `deploy:worker-context`; `deploy:sync` depends on it), `deploy/README.md`
  (owner steps), `tests/deploy/test_compose.py`, `tests/deploy/test_stack.py`
- Test: `tests/discover/test_schedule.py`

**Interfaces:**

- Produces: `schedule.next_run(now: datetime, at: time) -> datetime` (next
  occurrence of `at` in `now`'s time zone, strictly after `now`);
  `schedule.loop(run_once: Callable[[], None], at: time, sleep, now) -> NoReturn`
  (an exception in `run_once` is logged and the loop continues). Compose service
  `worker`: `build: ./worker`, `restart: unless-stopped`, `depends_on: [db]`,
  `mem_limit: 256m`, environment `TZ: Asia/Tokyo`, `WORKER_AT: "03:30"`,
  `DISCOVER_DSN` built from the `.env` variable `DISCOVERY_WORKER_PASSWORD`,
  `DISCOVER_REPORT_DIR: /reports`; volume `./volumes/worker-reports:/reports`;
  command `uv run --no-sync python scripts/discover schedule`.

- [ ] **Step 1: Write the failing tests:**

```python
def test_next_run_later_today(): # 2026-12-14 01:00 JST, at 03:30 -> same day 03:30 JST
def test_next_run_tomorrow():    # 2026-12-14 03:30 JST exactly -> 2026-12-15 03:30
def test_loop_survives_exception(): ...
# tests/deploy/test_compose.py:
def test_worker_service_shape(): # mem_limit 256m, TZ Asia/Tokyo, WORKER_AT 03:30, no ports
def test_worker_password_not_in_compose(): # only a ${...} reference
```

- [ ] **Step 2: Run**
      `uv run --locked pytest tests/discover/test_schedule.py     tests/deploy/test_compose.py -v`.
      Expected: FAIL.
- [ ] **Step 3: Implement** the schedule, the Dockerfile (`python:3.14-slim`,
      pinned `uv`, `uv sync --locked --no-dev --no-install-project`, copy
      `app/scripts/load` and `app/scripts/discover`), the context task (copies
      `pyproject.toml`, `uv.lock`, `scripts/load/`, `scripts/discover/` into
      `deploy/worker/app/`), the service, and README steps: add
      `DISCOVERY_WORKER_PASSWORD` to euterpe's `.env` from 1Password;
      `mkdir -p     volumes/worker-reports`; `deploy:migrate`; `deploy:sync`;
      `sudo     /usr/local/bin/docker compose build worker`;
      `sudo /usr/local/bin/docker     compose up -d worker`; where reports
      appear.
- [ ] **Step 4: Add a stack test** `test_worker_starts` in
      `tests/deploy/test_stack.py`: the `worker` container is running and
      `docker compose exec worker uv run --no-sync python scripts/discover     --help`
      exits 0.
- [ ] **Step 5: Run** `uv run --locked pytest tests/discover tests/deploy -v`,
      then `uv run --locked pytest -m stack tests/deploy/test_stack.py`.
      Expected: PASS.
- [ ] **Step 6: Commit** `feat(deploy): scheduled discovery worker on euterpe`.

### Task 13: Documents, ADR amendment and issues

**Files:**

- Modify: `docs/domain/source-access.md`, `docs/domain/bibliographic-data.md`,
  `docs/adrs/adr-003-manga-megami-architecture.md`, `README.md`

- [ ] **Step 1:** `source-access.md`: dated rows (as of 2026-12-12/13) for NDL's
      refusals at 3, 10 and 30 s and the 43–53 s replies; OAI-PMH sets, page
      size and timing; the 403 cover endpoint; NDL's robots.txt
      (`Disallow:     /api`), no llms.txt or security.txt, and the API terms
      (D13); Akita Shoten's new site and dead `/series/N` URLs. Update the "Both
      loaders share one client" paragraph to the new pacing.
- [ ] **Step 2:** `bibliographic-data.md`: a JPRO section (registry, receivers
      including Amazon.co.jp, twice-daily delivery, 2-month recommendation, the
      paid Web API) and its records in NDL Search (`jpro-book`, R100000137),
      with sources.
- [ ] **Step 3:** ADR-003: an amendment dated 2026-12-13, Status Proposed:
      official channels first (NDL Search and JPRO via NDL); publisher pages and
      the Japanese exit move to a later step, needed only for publishers missing
      from JPRO and NDL.
- [ ] **Step 4:** README: the credit line from D13.
- [ ] **Step 5:** File issues with `gh issue create` (no closing keywords): the
      owner's NDL API registration; reading publisher pages as a fallback
      (Kadokawa and Ichijinsha JSON, Kodansha and Akita volume links, stale
      Akita locators); a cover-image source for step 5; re-running
      `load:authority` with the new client in `--limit` chunks.
- [ ] **Step 6: Run** `mise run format` and `mise run check`. Expected: PASS.
- [ ] **Step 7: Commit**
      `docs: NDL and JPRO access, ADR-003 amendment (proposed)`.

### Task 14: Live check and first run (owner present)

- [ ] **Step 1:** With the owner's go-ahead, one at a time and ≥ 60 s apart: OAI
      `Identify` (confirm second granularity; if days, apply D1's fallback and
      amend the tests); one `jpro-book` window; one OpenSearch search with
      `cnt=200`. Record status, headers (Retry-After or none) and timing in
      `source-access.md`; save replies under `data/captures/`.
- [ ] **Step 2:** Compare `dcterms:issued` with the publisher's announced date
      for three captured records; record the finding in `design.md` D3 and
      `bibliographic-data.md`.
- [ ] **Step 3:** Run `mise run discover -- --budget 20` against the local test
      stack, then show the owner the report.
- [ ] **Step 4:** Verify the scenario → test mapping below: every scenario has a
      named, passing test. Run `uv run --locked pytest` and `mise run db:test`.
- [ ] **Step 5:** Owner steps on euterpe (deploy/README), then
      `mise run deploy:smoke` and the first scheduled run's report reviewed with
      the owner.
- [ ] **Step 6: Commit** any doc updates: `docs: live NDL observations`.

## Scenario → test mapping

| Spec scenario                                                          | Test                                                                                                                       |
| ---------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| discovery: The next run starts a day before the last one ended         | `test_harvest.py::test_next_run_starts_a_day_before_last_end`                                                              |
| discovery: An interrupted harvest is retried                           | `test_harvest.py::test_interrupted_window_leaves_progress`                                                                 |
| discovery: An oversized window is split                                | `test_harvest.py::test_oversized_window_is_halved`                                                                         |
| discovery: A window that cannot be split is skipped                    | `test_harvest.py::test_unsplittable_window_skipped_and_reported`                                                           |
| discovery: A followed series gains a source                            | `test_search.py::test_followed_series_gains_one_source`                                                                    |
| discovery: A disabled source is left alone                             | `test_search.py::test_disabled_source_left_alone`                                                                          |
| discovery: A recently checked source waits                             | `test_search.py::test_recently_checked_source_waits`                                                                       |
| discovery: Completed series are not searched                           | `test_search.py::test_completed_series_not_searched`                                                                       |
| discovery: A forthcoming volume becomes a candidate                    | `test_series.py::test_create_new_volume`, `test_create.py::test_creates_volume_manifestation_copy`                         |
| discovery: Another work's record is ignored                            | `test_ndl.py::test_match_title_other_words_is_other`                                                                       |
| discovery: Another publisher's record is ignored                       | `test_series.py::test_other_publisher_unmatched`                                                                           |
| discovery: An owned volume is recorded as seen                         | `test_series.py::test_isbn_on_manifestation_is_known`, `test_search.py::test_same_isbn_in_harvest_and_search_creates_once` |
| discovery: A volume known without its ISBN is not duplicated           | `test_series.py::test_existing_volume_awaiting_isbn`                                                                       |
| discovery: A record for one of several runs is reviewed                | `test_series.py::test_several_runs_without_marker_review`                                                                  |
| discovery: A special edition is reviewed                               | `test_series.py::test_special_edition_review`                                                                              |
| discovery: Requests are spaced                                         | `test_ndl.py::test_requests_start_30s_after_previous_ended`                                                                |
| discovery: A named wait is honoured                                    | `test_ndl.py::test_retry_after_seconds_longer_than_backoff_wins`                                                           |
| discovery: Repeated failure ends the requests                          | `test_ndl.py::test_five_failed_gets_in_a_row_give_up`, `test_runner.py::test_ndl_down_exits_zero_with_report`              |
| discovery: A volume without an ISBN gains one on a sure match          | `test_ndl.py::test_sure_match_sets_isbn_and_attempt`                                                                       |
| discovery: A volume without a match waits 30 days                      | `test_ndl.py::test_no_match_waits_30_days`                                                                                 |
| discovery: A run with a failure still reports                          | `test_runner.py::test_report_lists_checked_failed_created`                                                                 |
| loaders: A volume entered without an ISBN adopts the discovered one    | `test_discovered_adoption.py::test_record_without_isbn_adopts_discovered`                                                  |
| loaders: A volume entered with the same ISBN adopts the discovered one | `test_discovered_adoption.py::test_record_with_same_isbn_adopts_discovered_copy`                                           |
| loaders: A different edition is not adopted                            | `test_discovered_adoption.py::test_different_edition_not_adopted`                                                          |
| deployment: The worker cannot want on the owner's behalf               | `180_discovery_workers.test.sql` (insert `want` throws 42501)                                                              |
| deployment: The worker cannot add a publisher page source              | `180_discovery_workers.test.sql` (`publisher_series_page` throws)                                                          |
| deployment: The worker cannot edit other columns                       | `180_discovery_workers.test.sql` (update 版表示 throws)                                                                    |
| deployment: The worker cannot change or clear an ISBN                  | `180_discovery_workers.test.sql` (change and clear throw 42501; same value lives)                                          |
| deployment: The worker can fill an ISBN                                | `180_discovery_workers.test.sql` (update isbn lives)                                                                       |
