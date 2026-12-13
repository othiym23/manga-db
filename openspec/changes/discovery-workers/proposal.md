# Proposal: discovery-workers

## Why

ADR-003's trip-first roadmap makes step 4 the discovery and ISBN-lookup workers.
At 書泉ブックタワー and at Comiket 109 the owner needs two things from 漫画女神:

- newly announced volumes of followed series, offered as candidates to triage
  (ADR-003 Context, §8);
- an ISBN on every volume, so a scanned barcode says owned, wanted or untracked.

Nothing does either today:

- **Discovery.** The schema exists (`discovery_source`, `seen_identifier`, the
  `due_discovery_source` view, and the `discovery_worker` role, which can insert
  個別資料 only as `pending`; spec catalog/discovery-bookkeeping), but nothing
  reads it. On euterpe (2026-12-12), 282 Japanese 表現形 belong to a 著作 that
  is still 連載中.
- **ISBNs.** After `load:isbn` on euterpe (2026-12-13), 408 of 2,142 体現形
  still have no ISBN. The lookup runs only when someone starts it by hand, and
  it never sees volumes added later.

NDL Search republishes the records of JPRO, the registry publishers use to
announce forthcoming books (近刊) to retailers; Amazon.co.jp's pre-orders come
from it. On 2026-12-12 all 21 forthcoming volumes checked (Akita Shoten,
Shogakukan, Shueisha, Kodansha; due up to six weeks out) were in NDL Search as
JPRO records, and NDL's OAI-PMH interface serves them as a daily feed (set
`jpro-book`, about 1,140 records a day). So discovery can use an official bulk
channel and leave publishers' web servers alone, as the owner asked.

The ADR-003 amendment of 2026-12-12 sets a checkpoint: if steps 3 and 4 are done
by 2026-12-16, the doujinshi change (#66) runs before the PWA.

## What Changes

- **A daily harvest of JPRO's new records.** The worker harvests NDL's
  `jpro-book` OAI-PMH set since its last harvest, about 6 requests a day however
  many series are followed, and matches the records locally against followed
  series (title and publisher). For each record that is a followed series'
  volume, in a plain edition, with an ISBN no 体現形 carries and a 巻次 the
  series doesn't have yet, it creates a 巻, a 体現形 and a `pending` 個別資料.
  Anything uncertain goes to review.
- **A monthly per-series check as the safety net.** Each followed Japanese
  表現形 gets an `ndl_search` source (title and publisher), created by the run
  if missing, and is searched about once every 30 days. That covers publishers
  that don't register in JPRO, and on the first runs it fills in volumes
  published before the harvest started.
- **No requests to publisher or retailer sites.** The 466 seeded
  `publisher_series_page` sources stay as links for the owner and are not
  fetched. Reading publisher pages, and with it the Japanese exit (gluetun),
  moves out of step 4: an ADR-003 amendment.
- **Paced for a server at capacity.** NDL refused requests sent 3, 10 and 30
  seconds apart (HTTP 429), and its limit looks server-wide. The shared NDL
  client slows to one request at least 30 seconds after the last, backs off
  further on refusals, honours `Retry-After`, and ends a run after repeated
  failures. Runs happen in Japan's night and spend a fixed daily request budget.
  `load:isbn` and `load:authority` use the same client.
- **ISBN lookup on a schedule.** After discovery, the run spends what's left of
  its budget on 体現形 without an ISBN, `want` and `queued` first. A volume with
  no sure match isn't retried for 30 days. The rules of `load:isbn` (set only on
  a sure match, list the rest) are unchanged.
- **Running on euterpe.** A `worker` service in the compose stack runs once a
  day, connecting as `discovery_worker`, and writes its report where the owner
  can read it.
- **The Airtable loaders reconcile with discovery.** The owner keeps using
  Airtable during the transition. When a volume entered in Airtable is one
  discovery already created, the loader adopts the discovered 体現形 and its
  `pending` copy (taking the Airtable status) instead of adding a duplicate,
  even when the Airtable record has no ISBN.
- **A read view for triage in Studio**, `discovery_candidates`, listing pending
  discovered volumes with series, 巻次, date, publisher and ISBN, until the PWA
  replaces it.
- **Schema.** `discovery_worker` gets exactly what the jobs need (UPDATE of
  `体現形.isbn`, INSERT of `ndl_search` sources only, the 個別資料 statuses the
  ISBN lookup sorts by, a narrow way to keep the loaders' ledger in step), plus
  two small bookkeeping tables: harvest progress and ISBN lookup attempts. One
  migration with pgTAP tests (ADR-005).

## Capabilities

### New Capabilities

- `ingestion/discovery`: the harvest, the per-series check, the scheduled ISBN
  lookup, pacing, review and reporting.

### Modified Capabilities

- `platform/deployment`: a scheduled worker service on euterpe, connecting as
  `discovery_worker`.
- `ingestion/airtable-loaders`: a loaded volume adopts the matching discovered
  volume instead of duplicating it.

## Impact

- **Code:** a new `scripts/discover/` package, sharing `scripts/load/ndl.py`
  (whose client is re-paced) and `isbn.py`. A `mise run discover` task.
- **Schema:** one migration with pgTAP tests; `manga.sql` regenerated.
- **Deploy:** a `worker` service and image in `deploy/`, and deploy/README
  steps. Root steps on euterpe are the owner's.
- **External requests:** NDL Search only: about 6 harvest requests a day plus a
  budgeted handful of searches.
- **Data:** discovered volumes appear as `pending` 個別資料. Until the PWA (step
  5), the owner triages them in Studio.

## Relies on / affects

- **ADR-003**, trip-first roadmap: §4 (workers in Python; publisher requests
  through a Japanese exit; fail closed) and §8 (discovered volumes enter as
  `pending`). Official channels first, scraping and gluetun deferred: an
  amendment to §4 and the roadmap.
- **ADR-005**: the schema change is a migration, with `manga.sql` regenerated.
- **ADR-007**: writes run at SERIALIZABLE and retry on 40001.
- **ADR-008**: no new Japanese identifiers are expected. If one is added, its
  glossary entry is a task.
- `docs/domain/source-access.md`: dated rows for NDL's rate limit, OAI-PMH, the
  closed cover endpoint and Akita Shoten's new site.
- `docs/domain/bibliographic-data.md`: JPRO and its route into NDL Search.

## Non-goals

- **Reading publisher or retailer pages, and gluetun.** A later change, only for
  publishers whose books turn out to be missing from JPRO and NDL.
- **Cover images.** NDL's cover endpoint answered 403 (its end was announced for
  2026-03-31). Choosing a cover source is an issue for step 5.
- **Discovery for English editions, digital volumes, light novels or
  doujinshi.**
- **Updating a volume discovery already created**, such as a forthcoming date
  that later changes. Discovery only adds volumes.
- **Notifications and a triage UI.** Step 5, the PWA.
