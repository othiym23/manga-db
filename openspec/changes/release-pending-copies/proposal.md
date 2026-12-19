# Proposal: release-pending-copies

Change issue: #282 (discovered `pending` copies never leave `pending` when their
release date passes). Related: #17 (automate pending → want, covered here), #178
(how a pending copy gets purchase rows), #281 (change `settle-kept-adds`), #280
(an add's status).

**Supersedes part of `add-status-and-pending-release`.** That Gate 1 proposal
(2026-12-18, workspace `manga-db-workspaces/propose-shop-status`, unpushed, its
questions unanswered) covered #280, #281 and #282 in one change. This change
takes #282 alone, rewritten against `main` after receipt-details (#306), which
gave every discovered copy an origin record and made `pending` part of the
purchase-line facts.

## Why

The owner, 2026-12-18: "I'm not sure we need the 'pending' state anymore, now
that we can filter lists by release date directly, but either way, the discovery
worker should move an entry from 'pending' to 'want' or 'queued' when its issue
date has been met or passed."

### What the code does today

- **Discovery creates `pending` copies, mostly of unreleased volumes.** Each new
  volume of a followed series becomes a 巻, a 体現形 and a `pending` 個別資料
  (`scripts/discover/create.py:42-83`; spec `ingestion/discovery`, "New volumes
  enter as pending"; ADR-003 §8). JPRO's records are mostly of forthcoming
  books. The 体現形's `release_date` is the record's `dcterms:issued` when it is
  a full date, and NULL when it is only a month such as "2023.10"
  (`create.py:16-19`). Whether `issued` is the on-sale date is unverified
  (`discovery-workers` design D3).
- **Nothing moves a `pending` copy on but the owner.** The worker's role may
  insert only `pending` copies and may not update a copy
  (`supabase/migrations/20261206000600_discovery.sql:130-145`; spec
  `platform/deployment`, "Scheduled worker runs on euterpe"). The triage page
  sets a status only on a copy that is still `pending`
  (`app/triage/triage.js:293-300`), and `dismiss_discovered` deletes only a
  pending, unloaded copy
  (`supabase/migrations/20261219000100_origins.sql:474-503`).
- **What `pending` means in the schema is "discovered, not yet decided", not
  "unreleased".** It is read as:
  - the triage queue: `discovery_candidates` lists `pending` copies of
    体現形 not loaded from Airtable
    (`20261213000100_discovery_workers.sql:215-232`);
  - the loaders' hand-over: an Airtable record takes over a discovered `pending`
    copy (`scripts/load/volumes.py:1118-1135`);
  - "not on the list" in receipt-details' purchase facts: a line whose copy was
    `pending` before the purchase reads `not_on_list`, every other listed status
    `on_list` (`20261219000300_purchase_views.sql:146-152`);
  - part of the want-list set in `purchase_list`
    (`20261206000900_read_surfaces.sql:116`), the 同人誌 list
    (`20261214000100_doujinshi.sql:577-590`), `is_buyable`
    (`20261215000100_shop_purchases.sql:240-246`) and `apply_add`'s "already
    tracked" set (`20261219000200_receipt_details.sql:1658-1672`).

  The Airtable data also held `pending` copies of the owner's own (保留), which
  the loaders keep (`scripts/load/config.py:76-84`); the earlier proposal
  counted about 6, not re-checked here.

- **No list filters by release date yet.** The shop app's presets select by
  status only (`app/shop/lists.js:8-15`), and `shop_copy` neither lists
  `pending` copies nor carries `release_date`
  (`20261215000300_shop_views.sql:12-70`). A `pending` copy reaches the app only
  through `shop_pending_copy`, for a scan or search result, so it can go in the
  cart (#278, `20261218000100_shop_pending_copy.sql:1-70`). The release date is
  read only by `discovery_candidates`, on the triage page
  (`app/triage/triage.js:49`), and in Studio.

So a released volume the owner hasn't triaged stays `pending`: off every shop
list, and not on the want list, until the owner opens the triage page.

## What Changes

The owner asked whether `pending` is still needed. There are two options. The
spec deltas are written for **Option B, recommended** (question 1); if the owner
chooses A, they are rewritten before Gate 2.

### Option B (recommended): keep `pending`, and move it on at release

`pending` keeps one meaning, "discovered, not yet decided", and the daily run
decides for the owner once the volume is out.

- **Each daily run** moves every discovered `pending` copy whose release date is
  on or before the run's date in Japan to:
  - `want` when the nearest earlier 巻 of the same 表現形 and edition run has a
    copy that is owned or on its way (`want`, `in cart`, `proxy request`,
    `ordered`), the owner's "buying this series" (question 2);
  - `queued` otherwise, including when there is no earlier 巻.
- **Left alone:** a copy whose release date is unknown or still ahead, a
  `pending` copy loaded from Airtable (the owner's own 保留), and any copy the
  owner has already triaged.
- **No NDL needed.** The move is a database step, and runs even when the run
  gets no turn at the NDL lock. Today a run that misses its first turn skips its
  database phases too (`scripts/discover/__main__.py:158-166`); this step is not
  skipped.
- **The run's report** lists each copy moved, with its 著作, 巻次, release date
  and new status.
- **The worker's role** gains this one status change, through a SECURITY DEFINER
  function as `apply_add` is, and no general UPDATE on 個別資料.
- **ADR-003 §8 is amended** at Gate 2: discovery still enters a copy only as
  `pending`, and release moves it on by the owner's rule.
- **No data migration.** The first run after the deploy moves every discovered
  copy already released (question 5).

### Option A: retire `pending`

Discovery would create copies as `want` or `queued`, and the lists would hide or
mark unreleased copies by date.

- **The shop app needs the release-date filter it lacks:** `shop_copy` gains
  `release_date`, and the presets hide or flag unreleased copies.
- **Triage needs a new "not yet reviewed" marker**, since
  `discovery_candidates`, `dismiss_discovered` and the loaders' hand-over all
  key on `pending`; or triage goes away.
- **Purchase facts lose their "not on the list" signal** for discovered copies
  (`purchase_line_listing`), so it needs another source, such as the copy's
  origin and whether the owner ever triaged it.
- **The worker wants on the owner's behalf at discovery time**, which reverses
  ADR-003 §8 and the worker role's "pending only" rule (spec
  `platform/deployment`).
- **A live-data migration** moves every `pending` copy to `want`, `queued` or
  `research`, and the Airtable 保留 copies need the owner's call. PostgreSQL
  cannot drop an enum value, so `pending` stays in `item_status`, forbidden by a
  CHECK, or the type is rebuilt under every view that uses it.
- **Cost:** a migration of live data and changes to discovery, triage, the
  loaders, five views and functions, and the shop app. Too much to land safely
  before the trip.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ingestion/discovery`: added "Released pending copies move on" (Option B).
- `platform/deployment`: modified "Scheduled worker runs on euterpe": the
  worker's role may make that one status change and no other.

Unchanged under Option B: `catalog/discovery-bookkeeping` ("Discovered volumes
enter as pending"), `client/triage-page`, `client/shopping-pwa`,
`catalog/purchases` and `catalog/volume-drafts`.

**Order with receipt-details.** receipt-details (#253) is merged, not yet
archived, and adds a requirement to `ingestion/discovery`. This change only adds
another, and modifies `platform/deployment`, which receipt-details doesn't
touch, so the two archive in either order.

## Open questions for the owner (Gate 1)

1. **Keep or retire `pending`?** Recommend **B: keep it and move it on at
   release**. It fixes #282 with no data migration and no change to triage, the
   loaders or the purchase facts before the trip. A removes the overlap between
   "pending" and "unreleased", but the release-date filter it relies on doesn't
   exist in the shop app yet (only the triage page and Studio show the date),
   and it needs a new "unreviewed" marker and a live-data migration.
2. **Which status at release?** Recommend **`want` when the nearest earlier 巻
   is owned or on its way (`want`, `in cart`, `proxy request`, `ordered`), else
   `queued`**. It follows your "volume 1 now, the rest later" habit. Trade-off:
   it guesses from one neighbour, so a series you stopped buying with the last
   volume owned gets `want`. Alternatives: always `queued` (you promote to
   `want` yourself; nothing joins the want list unasked), always `want`, or a
   status you choose per copy at triage and applied at release, as #282 hints
   ("that status needs storing"), which needs a stored status per copy and a
   triage control.
3. **Which `pending` copies does the run touch?** Recommend **discovered ones
   with a full release date only**. The Airtable 保留 copies are your own
   decision and stay put; undated copies stay on the triage page. Trade-off: a
   volume whose record gives only a month never moves on by itself. The
   alternative, treating a month as its last day, needs the month stored, since
   `release_date` is NULL for it today.
4. **A copy the run moved to `want`, then bought: on the list or not?**
   receipt-details records a line whose copy was `pending` as `not_on_list`, and
   `want` as `on_list`. Recommend **`on_list`**: the copy was on the want list
   in the shop. The alternative records each move (copy, time, status) and reads
   such a line as `not_on_list` until you touch the copy, which keeps "bought a
   new volume I hadn't listed myself" countable.
5. **The first run's backlog.** Every discovered copy already released moves on
   at the first run after the deploy, in one report; how many is unknown here,
   since this proposal reads nothing on euterpe. Recommend **move them all**,
   with a read-only count you run in Studio before deploying (the design gives
   the query). The alternative is to move only copies released after the deploy.
6. **Which day is "released"?** Recommend **the run's date in Japan**: the run
   is at 03:30 JST, so a volume is moved on the morning of its release date.

## Open findings on the files this change touches (workflow rule 6)

Searched open issues for `pending`, `release`, `discovery_candidates`,
`create.py` and `runner.py` (2026-12-19).

- **#17:** covered by Option B; closed by this change.
- **#178:** left open; Option B doesn't change how a pending copy gets purchase
  rows.
- **#280, #281:** the add queue, change `settle-kept-adds`; no overlap in files
  but `scripts/discover/__main__.py`.

## Impact

- **Schema:** one migration: a SECURITY DEFINER function, granted only to
  `discovery_worker`, that moves the released discovered `pending` copies and
  returns what it moved; pgTAP tests; a regenerated `manga.sql`.
- **Worker:** `scripts/discover/__main__.py` and `runner.py` call it in the
  daily run, whether or not the run gets an NDL turn, and report each copy.
- **Triage page:** no change; a card the run moved meanwhile already reads as
  handled (`app/triage/triage.js:339`).
- **Deploy:** `deploy:migrate`, `deploy:sync` and the worker rebuild
  (`deploy/README.md` step 12): the owner's root steps on euterpe.
- **ADR-003 §8:** amendment drafted at Gate 2.

## Relies on / affects

- **ADR-003 §8:** discovered copies enter as `pending`; kept, and amended.
- **ADR-006:** no new nullable column; under question 2's per-copy alternative
  or question 4's move record, a side table.
- **ADR-007:** the function runs SERIALIZABLE; the worker retries on 40001.
- **ADR-012:** untouched: the step sends no NDL request.
- **`docs/domain/bibliographic-data.md`:** JPRO's `issued` date, unverified as
  an on-sale date.

## Non-goals

- A release-date filter in the shop app (Option A only).
- Changing how discovery finds volumes, or its schedule.
- Moving the Airtable-loaded `pending` copies.
- #178's investigation.
- Kept adds and an add's status (#281, #280).
