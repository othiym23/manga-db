# Proposal: authority-lookup-resume

Change issue: #237. Related: #62 (`authority-lookup-attempts`, deployed,
awaiting its last check and archive), #216 (`ndl-lock`, awaiting Gate 4 and the
worker rebuild), #187 (summary double-counts), #199 (stop early once books
agree), #82 (observability), #75 (the backfill this unblocks).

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

A run's state can also be read today only from its terminal. The summary line
prints only at a clean finish (Ctrl-C skips it), it counts review lines as
people (#187), and #62's last check, "skipped (looked up recently)", is still
unproved for that reason. The owner asked (2026-12-14) for the run's progress to
be readable from the database with a query, while it runs or after it is
interrupted.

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
- **Release the NDL lock between a person's requests (recommended; Gate 1
  question 2).** The unit of a turn at the NDL lock becomes one ISBN request,
  not one 個人. A waiting worker, or the add queue's 60 s tick, then waits for
  one request (with its back-offs) instead of up to an hour. Nothing is lost by
  yielding, because each reply is stored when it arrives. This modifies the
  `ndl-lock` requirement that defines the loaders' units, and that change's
  design D4.
- **Record each run in the database.** A run row is written when the run starts
  and updated as it goes: its options, people found / looked up / skipped / set
  / for review / without an ISBN / failed, NDL requests sent and refused by kind
  (429, other HTTP status, no reply), and its turns at the NDL lock with the
  time waited and held. A second row records how the run ended (finished,
  interrupted, NDL gave up, database error); a run with no end row is still
  running or died, which the `load:authority` advisory lock tells apart.
  Per-person progress (ISBNs with a fresh reply against ISBNs still to request)
  is a view over the stored replies, not a stored count.
- **Report people by outcome, and print the summary on Ctrl-C too** (folds in
  #187). The summary is printed from the run record, counts people by outcome
  (with "set with name differences" inside "set"), and keeps the number of
  review lines separate.
- **No N-failed-runs stopgap (recommended; Gate 1 question 4).** Once replies
  are kept, a person that fails still makes progress each run, and one that
  can't (a single ISBN NDL never answers) costs one request per run. The run
  record and the progress view show such a person.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ingestion/airtable-loaders`:
  - new requirement: `load:authority` keeps each ISBN's reply and resumes a
    person from the replies already received;
  - new requirement: `load:authority` records each run's progress and outcome in
    the database, and prints its summary by outcome, also when interrupted;
  - modified requirement "NDL loaders take turns through the NDL lock" (added by
    `ndl-lock`): `load:authority`'s unit becomes one ISBN request.

The requirement "NDL authority lookup links 典拠ID only on a sure match" is not
modified: its rules (every book, a failed lookup retried, the 30-day wait) all
still hold. That keeps this change clear of `authority-lookup-attempts`, which
modifies it.

## Relation to the open changes (Gate 1 question 1)

Both `authority-lookup-attempts` (#62) and `ndl-lock` (#216) own
`scripts/load/authority.py`. Their code is merged and deployed (`ndl-lock`'s
worker rebuild is the owner's step 5.2); what is left is verification and
archive. The workflow says not to start a separate change to fix a finding in a
file an open change is already editing. The options:

- **A. A new change, implemented after both archive (recommended).** #62's scope
  ("remember each person's last lookup", Gates 1–3 approved 2026-12-13) and its
  migration are deployed and can't be edited. Folding in would reopen three
  approved gates for a change twice its size, with two new tables, and hold
  #62's archive until this is built. The rule's purpose, no two changes editing
  one file at once, is kept by starting implementation only after both archive.
  Planning can go ahead now. The spec delta is written against the specs as they
  will read after both archive, and is re-checked then.
- **B. Fold into #62.** One change for the authority history, but it reopens a
  deployed, approved change and delays its archive; #62's last check (task 3.1)
  becomes this change's.
- **C. Fold the lock part into `ndl-lock`.** Only the unit change fits there; it
  would split this fix across two changes. Not recommended.

## Open findings on the files this change touches (workflow rule 6)

Searched: `authority.py`, `locks.py`, `ndl.py`, `progress.py`, `load:authority`,
`_Lookup`, `Turns`, `authority_lookup_attempt` (open issues, 2026-12-14).

- **#187** (summary double-counts): **fixed here.** The summary is rebuilt from
  the run record's per-person outcomes.
- **#62, #216**: the open changes above; not findings.
- **#199** (stop once enough books agree): **left open.** It changes the "every
  book" decision rule, which this change keeps. The stored replies make it
  cheaper to build later.
- **#82** (observability, progress logging then OTel): **left open.** This
  change gives `load:authority` a database record; #82 covers every long-running
  process and log formats.
- **#154** (`ndl.py`: no page cap on generic titles) and **#234** (edition
  markers mid-title): **left open.** Both are in `load:isbn`'s title search,
  which this change doesn't touch.
- **#75** (the backfill): not a finding; this change unblocks its long people.

## Impact

- **Code:** `scripts/load/authority.py` (the reply store, resume, per-request
  turns, run record, summary), `scripts/load/__main__.py` (`run_authority`:
  opening and ending the run record, the summary on Ctrl-C), possibly
  `scripts/load/ndl.py` (`Client` reporting each refusal's kind to the run
  record; it already keeps `refusals`).
- **Schema:** one migration adding the stored replies (two tables: one row per
  ISBN reply, one per creator in it) and the run record (two tables: the run,
  and its end), plus the per-person progress view. Grants as for
  `authority_lookup_attempt`: the owner reads, the loader writes as `postgres`,
  `discovery_worker` gets nothing. pgTAP tests and a regenerated `manga.sql`.
- **Deploy:** `deploy:migrate` on euterpe. The worker image is unaffected:
  `authority.py` isn't in it, and `locks.py` keeps its interface.
- **Operations:** the #75 backfill can finish its long people; a stuck or
  interrupted run can be read with a query.

## Relies on / affects

- **ADR-009 §6:** a 典拠ID is set only on a sure match; unchanged.
- **ADR-006:** BCNF, natural keys, no nullable columns in new tables (hence a
  separate end row rather than a nullable `ended_at`).
- **ADR-007:** SERIALIZABLE writes, retried on 40001.
- **ADR-005:** migrations are the schema's source of truth.
- **ADR-008:** the new tables and columns are English, like
  `authority_lookup_attempt`; no Japanese identifier is introduced.
- **ADR-001:** every foreign key is RESTRICT.
- **`docs/domain/source-access.md`:** NDL's pacing and the shared limit;
  unchanged.
- **`ndl-lock` design D1, D4, D5:** D4's unit for `load:authority` changes; D1's
  fairness and D5's spacing are unchanged (see design.md).

## Non-goals

- Changing the decision rule (every book, sure match only). Early stop is #199.
- Storing NDL's raw XML.
- A shared reply store for `load:isbn`, the worker or the add queue. They send
  title searches or a different query, and keep their own bookkeeping.
- Changing the 30 s spacing, the back-off, or the client's give-up rule.
- Releasing the lock during a request's back-off sleep.
- Logging formats or OpenTelemetry (#82).
- Running `load:authority` from the worker or on a schedule.
