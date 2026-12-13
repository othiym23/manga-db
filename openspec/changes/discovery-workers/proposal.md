# Proposal: discovery-workers

## Why

ADR-003's trip-first roadmap makes step 4 the discovery and ISBN-lookup workers.
At 書泉ブックタワー and at Comiket 109 the owner needs two things from 漫画女神:

- newly announced volumes of followed series, offered as candidates to triage
  (ADR-003 Context, §8);
- an ISBN on every volume, so a scanned barcode says owned, wanted or untracked.

Nothing does either today:

- **Discovery.** The loaders seeded 466 `publisher_series_page` sources
  (euterpe, 2026-12-12), and 188 are due: enabled, on a 著作 that is
  still 連載中. Nothing reads them. The schema for discovery already exists:
  `discovery_source`, `seen_identifier`, the `due_discovery_source` view and the
  `discovery_worker` role, which can insert 個別資料 only as `pending` (spec
  catalog/discovery-bookkeeping).
- **ISBNs.** After the first euterpe load, 828 of 2,142 体現形 had no ISBN.
  `load:isbn` fills them from NDL, but only when someone runs it by hand, and it
  never sees volumes added later.

The ADR-003 amendment of 2026-12-12 sets a checkpoint: if steps 3 and 4 are done
by 2026-12-16, the doujinshi change (#66) runs before the PWA. Step 4 has to be
small enough to meet that.

## What Changes

- **A discovery worker** (`mise run discover`, and on euterpe a scheduled run).
  For each due source, oldest check first:
  1. It fetches the source and collects the ISBNs it lists.
  2. Each ISBN already recorded in `seen_identifier`, or already on a 体現形, is
     recorded as seen and goes no further.
  3. A new ISBN is looked up by ISBN (NDL Search; openBD while it still answers)
     for title, 巻次 and publication date. If the lookup is sure, the worker
     creates a 巻, a 体現形 and a `pending` 個別資料 on the source's 表現形, and
     records the ISBN as seen. If not, it records nothing and lists the ISBN for
     review, so the next run tries again.
  4. It sets the source's `last_checked_at`.

  A source that fails (an error, a refusal, a page with no ISBNs) is reported
  and does not stop the run.

- **Which sources (Gate 1, question 1).** The seeded publisher series pages are
  read generically: the worker takes every valid 978-4 ISBN in the page, with no
  parser per publisher. NDL Search by series title is added as a second source
  kind for each due 表現形. 楽天ブックス書籍検索API, which lists forthcoming
  books, is optional.
- **The Japanese exit (Gate 1, question 2).** Only 3 of the 466 sources need one
  (`s-manga.net`). The proposal defers gluetun: a source that needs the Japanese
  exit is skipped and reported, never fetched from a non-JP IP (ADR-003 §4,
  Consequences). This moves gluetun out of step 4, an ADR-003 amendment.
- **ISBN lookup on a schedule.** The same scheduled job runs the `load:isbn`
  lookup after discovery, so discovered volumes that came without an ISBN, and
  the backlog, are retried, `want` and `queued` first. The NDL rules of
  `load:isbn` (set only on a sure match, list the rest) are unchanged.
- **Running on euterpe (Gate 1, question 3).** A `worker` service in the compose
  stack runs both jobs daily, off the hour and away from the 04:00 backup. It
  connects as `discovery_worker`, with the password set in deploy step 5. It
  writes its report to a volume the owner can read.
- **Grants.** `discovery_worker` gets exactly what the jobs need and no more:
  UPDATE of `体現形.isbn`, and INSERT and SELECT on the discovery tables it
  writes. This is one new migration with pgTAP tests (ADR-005).

## Capabilities

### New Capabilities

- `ingestion/discovery`: the discovery worker and the scheduled ISBN lookup.
  Which sources are read, how a new volume is created, how failures and refusals
  are reported.

### Modified Capabilities

- `platform/deployment`: a scheduled worker service on euterpe, connecting as
  `discovery_worker`.

## Impact

- **Code:** a new `scripts/discover/` package (fetch, ISBN harvest, lookup,
  create), sharing `scripts/load/ndl.py`'s client (one request at a time, at
  least 2 s apart, with backoff) and `isbn.py`. A `mise run discover` task.
- **Schema:** one migration with grants for `discovery_worker`, a
  `discovery_source_kind` value for NDL search if question 1 keeps it, and pgTAP
  tests. `manga.sql` is regenerated.
- **Deploy:** a `worker` service in `deploy/compose.yaml` (the loaders' Python
  image, a daily schedule), and deploy/README steps. The root steps on euterpe
  are the owner's.
- **External requests:** publisher pages (about 188 a day at most, one at a
  time, at least 2 s apart, with a project User-Agent), NDL Search and openBD.
- **Data:** discovered volumes appear as `pending` 個別資料. Until the PWA
  (step 5) exists, the owner triages them in Studio.

## Relies on / affects

- **ADR-003**, trip-first roadmap: §4 (workers in Python, Japanese exit per
  source class, fail closed), §8 (discovered volumes enter as `pending`), and
  the roadmap. Deferring gluetun is an amendment to it.
- **ADR-005**: the schema change is a migration, with `manga.sql` regenerated.
- **ADR-007**: writes run at SERIALIZABLE and retry on 40001.
- **ADR-008**: Japanese table names. No new Japanese identifiers are expected.
  If one is added, its glossary entry is a task.
- `docs/domain/source-access.md`: which hosts refuse non-JP IPs. Probes made
  while building get dated rows.
- `docs/domain/bibliographic-data.md`: NDL Search, openBD (v1 discontinued in
  2023 but still answering on 2026-12-04), 楽天ブックス.

## Non-goals

- **gluetun and VPN provider switching,** if question 2 is answered as proposed.
- **Per-publisher page parsers.** The generic ISBN harvest comes first. A parser
  is added only for a publisher whose pages list no ISBNs, in a later change.
- **Discovery for English editions, digital volumes, light-novel imprints or
  doujinshi.** Only Japanese 表現形 have seeded sources.
- **Notifications.** The owner sees candidates in Studio now and in the PWA
  later.
- **Triage UI.** That is step 5, the PWA.
- **Changing a volume the owner already has.** Discovery creates only new
  volumes; it never edits existing ones.
