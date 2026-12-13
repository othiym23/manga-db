# Design: discovery-workers

Gate 1 approved 2026-12-12; Gate 2 approved by the owner 2026-12-13. This full
design replaces the Gate 1 pre-design. The source question changed after Gate 1
on the owner's direction (see Approaches), and the proposal and spec deltas were
revised to match.

## Context

See proposal.md, Why. Facts this design rests on, all observed by the agent:

- **Schema** (migration `20261206000600_discovery.sql`): `discovery_source`
  (表現形, kind, locator, enabled, `needs_jp_egress`, `last_checked_at`),
  `seen_identifier` (kind, identifier; unique), view `due_discovery_source`
  (enabled sources on a 著作 that is neither 完結 nor 打ち切り), enum
  `discovery_source_kind` (`publisher_series_page`, `ndl_search`, `openbd`).
  `discovery_worker` has LOGIN (spec platform/api-access; password set in deploy
  step 5, kept in 1Password as `DISCOVERY_WORKER_PASSWORD`). It can SELECT 著作,
  表現形, edition_run, 巻, 体現形, 出版社, シリーズ, 結合商標 and the membership
  tables;
  INSERT 巻, 体現形, 体現形_シリーズ, 体現形_シリーズ_未確認, 個別資料 (RLS:
  `pending` only) and seen_identifier; UPDATE
  `discovery_source.last_checked_at`. It cannot read `ingest`.
- **Credits** sit on 著作 (769) and 表現形 (14), none on 体現形, and
  `体現形_著者名` is empty (euterpe, 2026-12-12). A new 巻 inherits its credits;
  discovery copies none.
- **Every 体現形 has a シリーズ (レーベル) membership** (2,142 of 2,142), and
  `版表示` is NOT NULL (`通常版` on 2,139).
- **NDL OpenSearch** with `isbn=` found all 21 forthcoming volumes sampled as
  JPRO records (repository `R100000137`), 2026-12-13. Kodansha's records had no
  date in `dcterms:issued` and wrote the volume
  as 「生徒会にも穴はある！(014)」.
- **NDL OAI-PMH** (`https://ndlsearch.ndl.go.jp/api/oaipmh`), 2026-12-13:
  `ListSets` lists `jpro-book` (出版情報（紙書籍）) and
  `iss-ndl-opac-inprocess`.
  `ListRecords&metadataPrefix=dcndl&set=jpro-book&from=2026-12-11&until=2026-12-11`
  returned 200 records a page with `completeListSize="1140"`, 1.9 MB a page, in
  4 s. A record carries `dcterms:title` (volume in the title; only 20 of 200 had
  `dcndl:volume`), `dcterms:issued`, `dcterms:publisher`, `dcterms:identifier`
  (ISBN), `dcndl:seriesTitle` (the label), `foaf:name` creators and
  `dcndl:price`. Its header holds the OAI identifier
  (`oai:ndlsearch.ndl.go.jp:R100000137-I<ISBN>`) and a datestamp.
- **NDL's limit.** 429s came at random with 3, 10 and 30 s between requests,
  some replies took 43–53 s, and after 60 s a retry always succeeded. The 429
  body says 同時アクセス数の上限. The limit looks server-wide. No response
  headers have been recorded, so whether NDL sends `Retry-After` is unknown.
  `load:authority` averaged 20 s per ISBN under the 2 s client.
- **NDL's cover endpoint** (`/thumbnail/<ISBN>.jpg`) answered 403 twice.
- **euterpe** runs on US/Pacific; its backup runs at 04:00 local (21:00 JST in
  winter). `deploy/compose.yaml` declares no internal-only network, so a service
  can reach the internet.
- **Code to reuse:** `scripts/load/ndl.py` (`Candidate`, `parse`, `volume_of`,
  `decide`, `Client`, `run`), `isbn.py`, `db.py` (serializable retry),
  `report.py` (`Report`, `Kind`).

## Goals

- New volumes of followed series appear as `pending` within a day of JPRO
  publishing them, usually weeks before release.
- 体現形 without an ISBN gain one when NDL is sure.
- The app's load on NDL is small, steady, and backs off when refused. The app
  sends nothing to publishers or retailers.

## Non-goals

As in the proposal: publisher pages and gluetun, covers, non-Japanese or digital
editions, updating discovered volumes, notifications, triage UI. Cutting the
owner's discovery tasks over from Airtable waits for a UI that shows the results
(step 5); until then the report and the Studio view are what they read.

## Anti-goals

- **A 個別資料 that isn't `pending`,** or a volume duplicating one the owner
  already has.
- **Grinding against NDL** while it refuses requests.
- **A run that fails because NDL is down.** NDL trouble is reported, never an
  error exit.

## Approaches

1. **Read publishers' series pages generically** (the Gate 1 choice). The
   2026-12-12 probe found ISBNs in the HTML only for Shogakukan among the large
   publishers. Kadokawa, Ichijinsha and Kodansha need JSON or a second page, and
   Akita Shoten's new site renders client-side. It also loads publishers' web
   servers, which the owner wants to avoid. **Rejected.**
2. **Search NDL once per series** (OpenSearch by title and publisher). Official
   and complete, but 282 series weekly is about 40 requests a day to a server at
   capacity. **Kept as a monthly safety net only.**
3. **Harvest JPRO's records daily over OAI-PMH, plus the monthly search.** About
   6 requests a day whatever the number of series, through the interface NDL
   provides for bulk consumers. Matching moves to our side. **Chosen.** The
   owner approved NDL-only discovery on 2026-12-13. The harvest follows from
   their question about being a responsible consumer of a server at capacity.
4. **JPRO's own Web API.** Paid, needs an application and a registered fixed IP,
   5,000 calls a day; built for distributors. **Rejected.**
5. **楽天ブックス書籍検索API.** A second official channel with covers; needs an
   `applicationId`. **Deferred** to the cover-source issue.

## Decisions

### D1. The harvest

- `GET /api/oaipmh?verb=ListRecords&metadataPrefix=dcndl&set=jpro-book` with
  `from` (and `until` on every window but the last), following `resumptionToken`
  until it is empty. A window is complete when its last page has been read. The
  list is fixed when the first page is served, so records NDL stamps while the
  pages are read belong to the next harvest.
- **NDL's clock, not ours.** Progress is measured in NDL's time: the
  `responseDate` of a window's first page. euterpe's clock never sets `from` or
  `until`, so clock skew can't open a gap (OAI-PMH's guidance for harvesters).
- **Windows of at most 24 hours, up to the present.** NDL's header datestamps
  carry seconds (`2026-12-11T15:50:51Z`), and its nightly batch lands around
  00:50 JST, before the 03:30 JST run. A run walks forward from its start point
  in 24-hour windows, each with an explicit `until`, and the last window has no
  `until`, so it reaches NDL's present. The live check reads `Identify` once to
  confirm second granularity. If NDL supports only days, windows become whole
  UTC days including today.
- **One day of overlap.** A run starts at `harvested_through` minus 24 hours. If
  NDL stamps a batch when it starts but the records only become visible when it
  commits, a harvest in between misses them, and they must still fall inside the
  next window. Overlap is harmless because a re-seen ISBN creates nothing; it
  costs about 6 requests a run. The report counts records already seen in the
  overlap, and the overlap can be shortened once reports show how late records
  arrive.
- New table **`discovery_harvest`** (`set_spec text PRIMARY KEY`,
  `harvested_through timestamptz NOT NULL`, `created_at`, `modified_at`).
  Windows run oldest first. After each complete window, `harvested_through`
  becomes that window's `until`, or for the last window its first page's
  `responseDate`. A window cut short (budget, give-up) leaves it unchanged, so
  the next run repeats that window from its start. Resumption tokens are never
  stored.
- **Oversized windows.** A typical day holds about 1,140 records (6 pages). If a
  window's first page reports `completeListSize` over 10,000 (for example after
  a mass re-stamp like NDL's full data replacement of 2026-09-27), the run does
  not page through it. It halves the window and tries again, down to windows of
  one minute. A one-minute window still over the limit is skipped:
  `harvested_through` moves past it, and the report records it as a
  `harvest-skipped` window for the owner, with the monthly search covering what
  it held. Without this guard a window larger than the budget would restart
  every run and never finish.
- **First run:** with no row, harvesting starts 7 days back (about 42 requests,
  spread over the first runs by the budget). Volumes registered earlier come
  from the monthly search.
- Records whose header has `status="deleted"` are skipped.
- Parsing: a new `parse_oai(xml) -> OaiPage` holding the records, the resumption
  token, `completeListSize` and `responseDate`. `Record` is `ndl.Candidate` plus
  `issued: str | None`. The title is the first `dcterms:title`, which is the
  book's; later ones are contents entries. Fixture: the page captured on
  2026-12-13, trimmed to a few records.

### D2. Matching a record to a followed series

- **Followed series** are Japanese 表現形 whose 著作 is
  neither 完結 nor 打ち切り. A series has one or more **runs**: its 巻 grouped
  by `edition_type` (単行本,
  新装版, 文庫版 and so on; `edition_run` is keyed the same way). Once per run
  of the worker, it loads for each run: the 著作 title, the set of
  normalized 巻次, and the run's **latest 体現形**, with its publisher
  (`出版社.native_name`),
  成年コミック and シリーズ memberships.
- **Latest 体現形** = greatest `release_date` (the date column the loaders
  fill), then the greatest 巻次 in `natural_sort` order, then the greatest id.
  `publication_date` is not filled by the loaders and is not used.
- **Title match.** A new function `ndl.match_title(record, 著作 title)` returns
  one of three results, after NFKC and space removal and after removing a
  leading or trailing edition marker (新装版, 文庫版, 完全版, 愛蔵版, 新版),
  which it reports: matching uses the title proper, the part before the first
  ISBD separator `:` or `=` (NDL adds other-title information such as
  `天幕のジャードゥーガル : A Witch's Life in Mongol`); a subtitle naming a
  spin-off (外伝, 番外編, アンソロジー, 公式, ガイド and the like) sends the
  record to review instead (owner decision 2026-12-13, live check).
  - **volume**: the title is the 著作 title followed only by a number, a
    bracketed number (`(014)`, the Kodansha form) or a number with 巻, or
    `dcndl:volume` reduces to a number;
  - **unreadable**: the title is the 著作 title alone, or followed only by 上,
    中, 下, 前編, 後編 or 完結編, or `dcndl:volume` is present but not a number;
  - **other work**: anything else, such as the title followed by other words.
    Matching uses the title proper, the part before the first ISBD separator `:`
    or `=` (NDL adds other-title information such as
    `天幕のジャードゥーガル : A Witch's Life in Mongol`); a subtitle naming a
    spin-off (外伝, 番外編, アンソロジー, 公式, ガイド and the like) makes the
    record **unreadable**, so it goes to review (owner decision 2026-12-13, live
    check).
- **A 新版 (revised edition) marker sends the record to review.** A revised
  edition is a new 表現形 under NCR2018 (owner decision 2026-12-13); see issue
  #71.
- **Which run.** A marker selects the run with that `edition_type`. No marker
  selects the series' only run. If the selected run doesn't exist, or the series
  has several runs and the record has no marker, the record goes to review. This
  is a conservative call; few series have several runs.
- **Publisher.** The record must match the run's publisher
  (`ndl._publisher_matches`). Other works and other publishers are dropped
  without a report line; their count is reported.
- Then, in order: ISBN on a 体現形 → record it as seen, nothing else; ISBN in
  `seen_identifier` → nothing; result **unreadable** → review; 巻次 already in
  the run → if the record is plain and that 巻 has an ISBN-less 体現形, report
  `known-awaiting-isbn`, otherwise review (a special edition, or another ISBN
  for a volume that has one; final review, 2026-12-13); not plain
  (`ndl._is_plain`) → review; otherwise create.

### D3. Creating a volume

One SERIALIZABLE transaction per volume, retried on 40001 (`db.py`):

- `巻`: the 表現形, the run's `edition_type`, and the normalized volume as
  `巻次`.
- `体現形`: that 巻, `isbn`, `キャリア種別` `冊子`, `版表示` `通常版`,
  `出版社_id` and `成年コミック` of the run's latest 体現形, and `release_date`
  from `issued` when it is a full date, otherwise NULL. That JPRO's
  `dcterms:issued` is the sale date (発売日) is unverified; the live check
  compares a few with publishers' announcements.
- `体現形_シリーズ`: one row per シリーズ membership of the run's latest 体現形,
  with `シリーズ内番号` NULL.
- `個別資料`: that 体現形, status `pending` (copy number by trigger).
- `seen_identifier`: (`ndl_search`, ISBN), `ON CONFLICT DO NOTHING`.

If the database refuses (a trigger rule, a unique ISBN), the transaction rolls
back and the record goes to review with the error.

### D4. The monthly search

- At the start of each run, one statement inserts an `ndl_search` source for
  every followed series without one. The locator is
  `title=<著作 title>&publisher=<latest 出版社.native_name>`, stored readable,
  not URL-encoded; the worker splits it on the first `&publisher=`. Its
  `needs_jp_egress` is false.
- Due means enabled, followed, and `last_checked_at` NULL or older than 30 days,
  oldest first with NULLs first. The query goes through `ndl.Client.search`; its
  candidates go through D2, restricted to the source's series. On success the
  source's `last_checked_at` is set.
- `ndl.PAGE` rises from 50 to 200 to cut paging requests. Whether NDL accepts
  200 is unverified; the first live call checks it.

### D5. The scheduled ISBN lookup

`ndl.run` is reused, with three changes:

- New table **`isbn_lookup_attempt`**
  (`体現形_id integer PRIMARY KEY REFERENCES 体現形 ON DELETE RESTRICT`,
  `attempted_at timestamptz NOT NULL`,
  `outcome text NOT NULL CHECK (outcome IN ('set', 'review', 'no-match', 'failed'))`).
  RESTRICT, as ADR-001 requires of every FK (corrected at planning from
  CASCADE): deleting a 体現形 means deleting its attempt row first. With
  `skip_recent=True`, `_SELECT` leaves out 体現形 whose attempt is under 30 days
  old with an outcome other than `failed`. Every lookup upserts its row.
  `load:isbn` passes `skip_recent=False`, so a manual run still tries
  everything.
- The ledger update moves into
  **`ingest.note_isbn_set(体現形_id integer, isbn text)`**, SECURITY DEFINER,
  EXECUTE for `postgres` and `discovery_worker` only. `ndl.py` calls it in both
  uses.
- `_source_of` (report labels) calls
  **`ingest.source_of(target_table text, id integer)`**, SECURITY DEFINER,
  read-only, with the same grants. It returns the Airtable table and record ID,
  or NULL.

`discovery_worker` also gets SELECT on `個別資料 (体現形_id, status)` and an RLS
SELECT policy for itself, because `_SELECT` orders by `want`/`queued`.

The migration also corrects the comment on `edition_run.既刊` ("maintained by
hand or by discovery"): discovery does not maintain it.

### D6. The NDL client

`ndl.Client` changes its defaults, for every caller:

- `min_interval` 30 s, measured from the end of the previous request;
- `backoff` (60, 120, 240) s; on 429 a `Retry-After` (seconds or HTTP date)
  longer than the scheduled delay replaces it;
- timeout 60 s;
- `give_up_after` 5 consecutive failed requests, after which `gave_up` makes
  callers stop;
- `budget: int | None`, the most requests it will make; once spent, `get`
  returns None without a request and `budget_spent` is True;
- the status line and headers of every non-200 reply are kept (`refusals`) for
  the report. The first observed `Retry-After`, or its absence, goes into
  `source-access.md` during the live check.
- The User-Agent is `manga-db/0.2 (+https://github.com/othiym23/manga-db)`, so
  NDL can see who is asking and reach the operator. The owner approved naming
  the public repository on 2026-12-13.

`load:isbn` and `load:authority` get slower (about 30–40 s a request). Both
already take `--limit`.

### D7. The run

`python scripts/discover run [--budget N] [--report-dir DIR]`, default budget 90
requests (45–75 minutes):

1. ensure `ndl_search` sources (no requests);
2. harvest (D1) until caught up or the budget is spent;
3. monthly searches (D4);
4. ISBN lookup (D5) with what remains.

It stops starting requests when the client gives up. The exit status is 0 unless
the database fails or the report can't be written. Locally, `mise run discover`
reads the DSN from `DISCOVER_DSN` and writes to `data/review/`.

### D8. Report

`report.Report` (from `scripts/load/`), written as
`discover-<UTC timestamp>.csv`, with new kinds `discovered`, `discovery-review`,
`known-awaiting-isbn`, `request-failed`, `harvest-window` and `harvest-skipped`,
the existing `isbn-review`, a summary line for unmatched records, and the
refusals from D6. None of the new kinds is in `FAILING`.

### D9. Deployment

- **Image:** `deploy/worker/Dockerfile`, `python:3.14-slim` with a pinned `uv`,
  running `uv sync --locked --no-dev --no-install-project` on `pyproject.toml`
  and `uv.lock` (the project has no build system), with `scripts/load/` and
  `scripts/discover/` copied in. A new task `deploy:worker-context` copies those
  into `deploy/worker/app/` (gitignored), and `deploy:sync` runs it first, so
  the build context reaches euterpe without syncing the whole repo.
- **Service `worker`** in `deploy/compose.yaml`: `build: ./worker`,
  `restart: unless-stopped`, `depends_on: db`, `mem_limit: 256m` (euterpe's RAM
  is tight), `TZ=Asia/Tokyo`, `WORKER_AT=03:30`, a `DISCOVER_DSN` for
  `discovery_worker@db:5432/postgres` whose password comes from the stack's
  `.env` variable `DISCOVERY_WORKER_PASSWORD`, and
  `./volumes/worker-reports:/reports`. The folder needs `mkdir -p` first (DSM
  quirk).
- **Schedule:** `python scripts/discover schedule` sleeps until the next
  `WORKER_AT` in the container's time zone, runs, and repeats. An exception in a
  run is logged and the loop continues. 03:30 JST is 10:30 PST / 11:30 PDT on
  euterpe: off the hour, 6.5 hours from the 04:00 backup, and night in Japan,
  when NDL's users are asleep.
- **Owner steps** (deploy/README): add the password to euterpe's `.env`,
  `mkdir -p` the reports folder, `deploy:migrate`, `deploy:sync`, then
  `sudo /usr/local/bin/docker compose build worker` and
  `sudo /usr/local/bin/docker compose up -d worker`.

### D10. Code layout

`scripts/load/` is not a package: it runs as `python scripts/load`, its modules
import each other by bare name (`import db`, `from report import Kind`), and the
tests put it on `sys.path`. `scripts/discover/` follows the same pattern. Its
`__main__.py` puts `scripts/load/` on `sys.path` and imports `ndl`, `report`,
`db` and `isbn` by bare name, so there is one `Kind` enum. The discovery tests
put both folders on `sys.path`.

### D11. Loader reconciliation with discovery

The owner keeps entering volumes in Airtable during and after the trip
(2026-12-13), so `mise run load` keeps running after the worker goes live.
Today's adoption rules would duplicate discovered volumes (`scripts/load/`):

- 巻 is adopted by (表現形, edition_type, 巻次) (`volumes.py` around line 788),
  so a discovered 巻 is reused already;
- 体現形 is adopted by (巻, キャリア種別, 出版社, 版表示, ISBN) (around line
  965), so an Airtable record without an ISBN inserts a second 体現形;
- copy numbers are assigned around copies already present (`_copy_numbers`), so
  even an adopted 体現形 gains a second copy beside the `pending` one.

Changes:

- **"Created by discovery"** means a 体現形 or 個別資料 with no
  `ingest.load_source` row. The loader can read the ledger; nothing new is
  stored.
- **体現形:** when the natural-key lookup finds nothing, the record's ISBN is
  NULL, and its 巻 has exactly one discovery-created 体現形 with the same 出版社
  and 版表示, that 体現形 is adopted. The adoption never writes a NULL ISBN over
  a discovered one. A record with an ISBN already adopts by natural key.
- **個別資料:** when the 体現形 the record lands on has exactly one
  discovery-created copy with status `pending`, the record's copy adopts it
  (copy number kept) and the record's status, read status and other values
  overwrite it.
- These adoptions are reported under a new kind, `adopted-discovered`, not in
  `FAILING`.
- Tests: the three scenarios of the airtable-loaders delta, plus a rerun that
  changes nothing.

### D12. A triage view

Until the PWA exists, the owner triages in Studio. A view
**`discovery_candidates`** (`security_invoker`) lists each `pending` 個別資料
whose 体現形 has no ledger source: 著作 title, edition run, 巻次,
`release_date`, 出版社, ISBN, the 個別資料 and 体現形 ids, and `created_at`,
newest first. Granted to `authenticated` like the other read views. The owner
changes a candidate's status on `個別資料` (`want`, `research` and so on) or
deletes it.

### D13. Documents and issues

- **NDL's governance documents** (read 2026-12-13), recorded in
  `source-access.md`: `ndlsearch.ndl.go.jp/robots.txt` has `Disallow: /api` for
  all user agents, which addresses crawlers; no `llms.txt` or `security.txt`.
  The API's own terms (ヘルプ 17, `https://ndlsearch.ndl.go.jp/help/api`) govern
  API clients: non-commercial use needs no application (JPRO's records are ○ for
  non-commercial, △ for commercial use in the data-provider table); concurrent
  requests are capped with no published figure, and heavy continuous access may
  be blocked; continuous users are asked to register contact and usage details
  through NDL's API registration form; sites and apps using the API must say so
  and give provider credits where required.
- **Credit line,** added to the README now and to the PWA later: "Uses the NDL
  Search API (国立国会図書館サーチ). Forthcoming-book data from
  出版情報登録センター (JPRO)."

- `docs/domain/source-access.md`: dated rows for NDL's refusals at 3, 10 and 30
  s, the OAI-PMH sets and timing, the 403 cover endpoint, Akita Shoten's new
  site and dead `/series/N` URLs, and (after the live check) Retry-After.
- `docs/domain/bibliographic-data.md`: JPRO, its receivers, and its records in
  NDL Search.
- ADR-003: an amendment, drafted with Status Proposed for the owner. Discovery
  uses official channels (NDL Search, JPRO via NDL) first. Publisher pages and
  the Japanese exit move to a later step, needed only for publishers missing
  from JPRO and NDL.
- Issues to file: the owner's NDL API registration (it asks for contact details,
  so the owner sends it); reading publisher pages as a fallback (the Kadokawa
  and Ichijinsha JSON, Kodansha and Akita Shoten volume links, the stale Akita
  locators); a cover-image source for step 5; re-running `load:authority` with
  the new client in `--limit` chunks.

## Testing

- **pgTAP** (`supabase/tests/`): the two new tables; the RLS policy on
  `discovery_source` (insert only `ndl_search`) and the SELECT policy on
  `個別資料`; the column grants; the two `ingest` functions' grants; and the
  deployment scenarios (insert of `want` refused, `publisher_series_page`
  refused, update of 版表示 refused, ISBN update allowed).
- **pytest, no network:** OAI parsing and paging on the captured fixture; the
  matcher against a built series index; `volume_of` with the Kodansha form; the
  client's pacing, `Retry-After`, give-up and budget with a fake clock and
  session; the run's phase order and budget with a fake client.
- **pytest against the throwaway database** (the loaders' fixtures): creation
  (D3), the known and seen paths, review on a refused insert, harvest progress
  across runs, and the 30-day skips.
- **Live checks** (read-only, owner present): one harvest day and one search,
  recording headers; then a first real run on euterpe with the report reviewed
  together.

## Risks

- **JPRO title formats vary by publisher.** Matching accepts only the series
  title plus a number, so odd formats are missed, not mismatched. The monthly
  search and the unmatched count show the gap.
- **Forthcoming dates move.** A discovered 体現形 keeps its first date; the
  owner corrects it at triage.
- **NDL may change or slow its interfaces.** A run degrades to fewer requests,
  never to an error.
- **A series retitled in NDL** stops matching until its 著作 title or source
  locator is fixed. The locator is editable in Studio.

## Left to the builder

Module layout inside `scripts/discover/`, CSV columns for the new kinds, fixture
trimming, log wording, and how the schedule loop computes its sleep.
