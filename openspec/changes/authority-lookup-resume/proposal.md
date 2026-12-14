# Proposal: authority-lookup-resume

Change issue: #237. Related: #62 (`authority-lookup-attempts`, deployed,
awaiting its last check and archive), #216 (`ndl-lock`, archived 2026-12-14),
#83 (the shop's add queue, whose add tick is a fourth NDL client), #187 (summary
double-counts), #199 (stop early once books agree), #82 (observability), #75
(the backfill this unblocks).

**Gate 1 approved 2026-12-14** with all eight recommendations (#237). The owner
then widened the scope the same day (§ Scope widened, below); this version of
the proposal carries both. **Name:** the change now covers every NDL client, not
only `load:authority`. A rename to `take-ndl-turns-and-resume-lookups` is
proposed for Gate 2 (design.md, question 1); the folder is not renamed until the
owner agrees, and the change issue stays #237 either way.

## Why

`load:authority` decides a 個人's 典拠ID only after a reply for every ISBN of
that person, and keeps the replies only in memory (`_Lookup.cache`). The first
ISBN that fails ends the person as `failed`, and the next run asks about every
ISBN again. With NDL refusing 30–40% of requests, people with about 30 ISBNs
never finish, and each try costs about an hour (#237: 個人 195, 32 ISBNs, 53
requests, `failed`). Each try also holds the NDL lock for the whole person, so
the discovery worker, and the shop's add queue once #83 lands, wait behind it.

The issue's "0.63³² ≈ 1 in 2.5 million" overstates the odds a little, because
the client retries a refused request three times before it counts it as failed.
But refusals come in bursts (62 × 429 in 198 requests on 2026-12-13), so the
retries rarely save a long person. The conclusion holds either way: an
all-or-nothing lookup can't finish a long person while NDL refuses this often.

The worker has the mirror-image problem. On 2026-12-14 its daily run held the
NDL lock from 18:33:36 to 19:41:36 UTC (68 minutes) while `load:authority`
waited, because a discovery run takes the lock once and keeps it until its last
request (`ndl-lock` design D6). Once `load:authority` had it, it released and
retook it between people, as designed. Neither client can make progress while
the other runs a long stretch.

A run's state can also be read today only from its terminal. The summary line
prints only at a clean finish (Ctrl-C skips it), it counts review lines as
people (#187), and #62's last check, "skipped (looked up recently)", is still
unproved for that reason. The owner asked (2026-12-14) for the run's progress to
be readable from the database with a query, while it runs or after it is
interrupted.

## Scope widened (owner, 2026-12-14)

> The NDL API lock should be treated as a worker queue or some other form of
> shared resource -- in the case of the discovery worker and load:authority,
> they should alternate, and in general no application should hold the lock
> exclusively for more than a few (successful) requests.

What this adds to the Gate 1 scope:

- **Every NDL client takes short turns**: the discovery worker's daily run, the
  add tick (#83, once merged), `load:isbn` and `load:authority`. A turn ends
  after the client's third successful request (N = 3, design D2), or at its
  first failed one; then the client queues again behind any client already
  waiting. Two clients with work alternate turn by turn.
- **The worker no longer goes first.** `ndl-lock` made loaders yield to the
  worker (a second key, `ndl:loaders`, and the worker's single hold). With equal
  turns the second key goes, and the worker waits for at most one turn of each
  other client before each of its own.
- **A refusal pauses every client.** Back-off after HTTP 429, a timeout or a
  server error, and a `Retry-After`, become one shared wait kept in the
  database, so the next client does not send into the burst that refused the
  last one. Today each client backs off on its own, inside its hold of the lock.
- **The 30 s spacing between any two NDL requests** already holds across
  clients: each client spaces its first request 30 s from its take (`ndl-lock`
  D5), and the previous holder's last request ended before it released. It stays
  as it is; no shared timestamp is needed (design D4).
- **Turns are recorded in the database for every client**, so who holds the
  lock, who waits, and how turns alternate can be read with a query. The Gate 1
  run record for `load:authority` builds on this: its NDL counts (requests,
  refusals by kind, turns, waits) come from its turns; its people counts stay
  its own.

How this reconciles with Gate 1:

- **Decision 2 (one ISBN request per turn)** becomes **up to three successful
  requests per turn, for every client**. The reason for decision 2, that a
  waiting client waits for one short turn rather than a whole person, still
  holds: a turn is now about a minute and a half without refusals. Three rather
  than one keeps the turn records from becoming a record per request, which Gate
  1 decision 8 left out.
- **Decision 6 (INFO only for a take that followed a wait)** applies to every
  client. It was approved but not yet written into the spec delta; it is now.
- **Decision 8 (the run counters)**: the NDL counters are now per turn, kept
  current at the end of each turn rather than after each request; the people
  counters are still kept after each 個人.
- Decisions 1, 3, 4, 5 and 7 are unchanged: a new change implemented after #62
  archives; parsed creators kept for 30 days; no skip-after-N stopgap; `--all`
  re-requests every ISBN; #187 folds in.

## What Changes

- **Keep each ISBN's reply across runs.** Each successful NDL reply for an ISBN
  is stored as soon as it arrives, in its own short transaction, as what the
  decision reads from it: the records and their creators (authority ID, name,
  reading). NDL's XML is not stored (the one live reply on file is 67 KB; 3,000
  of them would be about 200 MB). A reply under 30 days old (`ndl.RETRY_AFTER`,
  as for the attempts) is used instead of a request. The store is keyed by ISBN,
  not by person, so an author and an artist credited on the same book share one
  request.
- **A failed person resumes.** A person whose lookup failed is retried on the
  next run, as today, but only the ISBNs without a fresh stored reply are
  requested. The decision still waits for a reply for every ISBN (the "every
  book" rule is unchanged), and runs as soon as the last one arrives, in
  whichever run that is. A Ctrl-C mid-person keeps the replies already received.
- **Turns at the NDL lock, for every client.** A turn is at most three
  successful requests, ends at the first failed request, and the lock is
  released when a client has no more requests. Clients waiting for the lock are
  served in the order they began waiting. A turn may end between two of a
  person's ISBNs and between two pages of a title search; only an OAI-PMH list
  continued by resumption token is fetched in one turn. A client spaces each
  turn's first request 30 s from its take, as today.
- **A shared wait after a refusal.** A refusal sets a "no request before" time
  in the database (60, 120, 240 s for refusals in a row, or a longer
  `Retry-After`); every client honours it, and any successful reply resets the
  streak. A named wait over an hour stops the worker's run (with a report line)
  and makes the loaders wait it out.
- **The worker's waits.** It waits at most one hour for each turn. If its first
  turn does not come, it skips the day as today; if a later one does not, it
  stops requesting for that run with a report line. Its budget (90) and its
  03:30 JST schedule are unchanged; while a loader runs, its run takes about
  twice as long.
- **Record runs and turns in the database.** Every NDL client run gets a row
  (client, start, options) no later than its first take, one row per turn when
  the turn ends (taken and released at, time waited, requests and successful
  replies, what ended it), and an end row (how it ended). Views give which run
  holds the lock and which wait, and whether a run without an end row is still
  running or died. For `load:authority` a further row per run holds its options
  and its people counts (found / looked up / skipped / set, with differences /
  review / without an ISBN / failed, and review lines), kept current after each
  個人. Per-person progress (ISBNs with a fresh reply against ISBNs still to
  request) is a view over the stored replies, not a stored count.
- **Report people by outcome, and print the summary on Ctrl-C too** (folds in
  #187). The summary is printed from the run record, counts people by outcome
  (with "set with name differences" inside "set"), and keeps the number of
  review lines separate.
- **No N-failed-runs stopgap (Gate 1 decision 4).** Once replies are kept, a
  person that fails still makes progress each run, and one that can't (a single
  ISBN NDL never answers) costs one request per run. The run record and the
  progress view show such a person.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ingestion/discovery`:
  - modified requirement "Requests go only to NDL Search, paced": the back-off
    after a refusal is shared by every NDL client, and a named wait over an hour
    ends the run's requests;
  - modified requirement "A run holds the NDL lock while it talks to NDL": every
    client takes turns of at most three successful requests, served in the order
    they waited; the worker's one-hour bound applies to each turn;
  - new requirement: every NDL client's runs and turns are recorded in the
    database.
- `ingestion/airtable-loaders`:
  - new requirement: `load:authority` keeps each ISBN's reply and resumes a
    person from the replies already received;
  - new requirement: `load:authority` records each run's options and people
    counts, and prints its summary by outcome, also when interrupted;
  - requirement "NDL loaders take turns through the NDL lock" removed and
    replaced by a new one, "NDL loaders send requests in turns at the NDL lock":
    the loaders follow the discovery spec's turns; a turn may end inside a
    person or a search; a take is logged only after a wait. It is replaced
    rather than modified because two of its scenarios ("A loader waits between
    people, not within one", "A search's pages are not split") state the
    opposite of the new rule, and a MODIFIED block may not drop scenarios.

The requirement "NDL authority lookup links 典拠ID only on a sure match" is not
modified: its rules (every book, a failed lookup retried, the 30-day wait) all
still hold. That keeps this change clear of `authority-lookup-attempts`, which
modifies it.

The add tick's requirement lives in the unmerged `shopping-pwa` change (#83), so
it has no spec on main to modify. Whichever of the two merges second carries the
add tick onto the turns (design D6).

## Relation to the open changes (Gate 1 decision 1)

A new change, implemented after `authority-lookup-attempts` (#62) archives
(`ndl-lock` archived 2026-12-14). Planning goes ahead now. The spec deltas are
written against the main specs as they read after `ndl-lock`'s archive, and are
re-checked once #62 archives.

`shopping-pwa` (#83) is the trip deliverable and edits the worker
(`scripts/discover/adds.py`, `__main__.py`). If it merges first, this change
converts its add tick to the turns. If this change merges first, #83 rebases
onto the new `locks` interface. Design D6 and question 4 cover the order.

## Open findings on the files this change touches (workflow rule 6)

Searched: `authority.py`, `locks.py`, `ndl.py`, `progress.py`, `load:authority`,
`_Lookup`, `Turns`, `authority_lookup_attempt` (open issues, 2026-12-14), and
now `discover/__main__.py`, `runner.py`, `harvest.py`.

- **#187** (summary double-counts): **fixed here.** The summary is rebuilt from
  the run record's per-person outcomes.
- **#62**: the open change above; not a finding.
- **#199** (stop once enough books agree): **left open.** It changes the "every
  book" decision rule, which this change keeps. The stored replies make it
  cheaper to build later.
- **#82** (observability, progress logging then OTel): **left open.** This
  change gives the NDL clients a database record; #82 covers every long-running
  process and log formats.
- **#154** (`ndl.py`: no page cap on generic titles): **left open**, but eased:
  a generic title's many pages no longer hold the lock in one go, because a turn
  may end between pages. **#234** (edition markers mid-title): **left open**;
  matching is untouched.
- **#181** (jittered back-off, timeouts) and **#179** (worker start time):
  **left open.** The back-off steps and the schedule are unchanged; only who
  honours the back-off changes.
- **#75** (the backfill): not a finding; this change unblocks its long people.

## Impact

- **Code:** `scripts/load/locks.py` (the turn gate replaces `Turns` and
  `ndl:loaders`; the shared wait; the turn and run records),
  `scripts/load/ndl.py` (`Client` asks the gate before each request and reports
  each outcome to it; its back-off sleep becomes the shared wait),
  `scripts/load/authority.py` (the reply store, resume, run record, summary),
  `scripts/load/__main__.py` (`run_authority`, `run_isbn`),
  `scripts/load/progress.py` (the logging rule), `scripts/discover/__main__.py`
  and `harvest.py` (per-turn waits, the OAI list kept in one turn, the run
  record).
- **Schema:** two migrations. One for the turns (the shared wait, the run, its
  turns and its end, and two views over them and `pg_locks`), one for
  `load:authority` (the stored replies in two tables, its run's people counts,
  and the per-person progress view). The owner reads all of them; the loaders
  write as `postgres`; `discovery_worker` writes its own runs, turns and the
  shared wait, and gets nothing on the `load:authority` tables. pgTAP tests and
  a regenerated `manga.sql`.
- **Deploy:** `deploy:migrate` on euterpe first, then the worker image rebuild
  (`deploy:sync`, `build worker`, `up -d worker`, `deploy/README.md` step 12).
  Old and new clients coordinate during the switch (design D13).
- **Docs:** CLAUDE.md § Deployment and `deploy/README.md` steps 11 and 12 (turns
  instead of "the loaders yield to the worker"; what the take line and the views
  show).
- **Operations:** the #75 backfill can finish its long people; the worker and a
  loader progress side by side; a stuck, waiting or interrupted run can be read
  with a query.

## Relies on / affects

- **ADR-009 §6:** a 典拠ID is set only on a sure match; unchanged.
- **ADR-006:** BCNF, natural keys, no nullable columns in new tables (hence end
  rows and turn rows written whole rather than nullable end times).
- **ADR-007:** SERIALIZABLE writes, retried on 40001, including the bookkeeping
  written on the lock connection.
- **ADR-005:** migrations are the schema's source of truth.
- **ADR-008:** the new tables and columns are English, like
  `authority_lookup_attempt`; no Japanese identifier is introduced.
- **ADR-001:** every foreign key is RESTRICT.
- **`docs/domain/source-access.md`:** NDL's pacing and the shared limit;
  unchanged rules, now honoured across clients for back-off too.
- **`ndl-lock` design D1–D7:** D1 (worker first, `ndl:loaders`) and D6 (the
  worker's single hold) are replaced; D2 (the lock's own connection) now also
  carries the NDL bookkeeping; D4's units become turns; D5's spacing is kept.

## Non-goals

- Changing the decision rule (every book, sure match only). Early stop is #199.
- Storing NDL's raw XML.
- A shared reply store for `load:isbn`, the worker or the add queue. They send
  title searches or a different query, and keep their own bookkeeping.
- Changing the 30 s spacing, the back-off steps, the client's give-up rule, the
  worker's budget or its schedule.
- A record per NDL request (Gate 1 decision 8).
- Priorities between clients: every client gets equal turns.
- Logging formats or OpenTelemetry (#82).
- Running `load:authority` from the worker or on a schedule.
