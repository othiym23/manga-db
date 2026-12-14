# Design (stub): authority-lookup-resume

Stub for Gate 1 (docs/workflow.md, step 1): what the investigation settled, the
options weighed, and the questions for the owner. Step 2 (brainstorming)
replaces this file.

## Findings from the code (2026-12-14, main at 76e7703)

- **Today's per-person loop** (`scripts/load/authority.py` `run`): every ISBN of
  a 個人, in publication order; the first `None` from `_Lookup.get` breaks the
  loop and records `failed` with the ISBNs read before it. `_Lookup.cache` is
  per run and also caches failures (`_FAILED`), so a failed ISBN isn't retried
  within a run.
- **What the decision needs from a reply** (`decide`, `_matching`, `_books_of`):
  per ISBN, the list of records, and per record the creators with an NDL
  authority URI: ID, name and reading (`Agent`). It also needs the record count
  when no creator matches ("no creator named X in N NDL record(s)"), so a reply
  with records but no creators, and one with no records, must both be kept.
  Nothing else in the XML is read.
- **No reply is stored anywhere today.** `load:isbn` and the worker keep only an
  outcome per 体現形 (`isbn_lookup_attempt`: `attempted_at`, `outcome`); they
  re-request on retry. `authority_lookup_attempt` keeps the outcome and the
  ISBNs covered, not what NDL said.
- **Size.** The one live reply on file
  (`tests/load/fixtures/sru_isbn_9784591151662.xml`) is 67 KB. At about 3,000
  体現形 with ISBNs that is about 200 MB of XML, against a few thousand short
  rows parsed. #75 counted 2,577 ISBNs left for 510 people on 2026-12-13.
- **The client's failure rule** (`ndl.Client.get`): a request is tried up to
  four times (back-off 60, 120, 240 s; a longer `Retry-After` up to an hour
  wins), so one "failed" ISBN is four refusals in a row, or a `Retry-After` over
  an hour. Five failed ISBNs in a row set `gave_up`, which ends the run.
- **Refusals are already kept per client** (`Client.refusals`, with status or
  `None` for no reply), and `Progress.refused` hears each one. The run record
  can count them from there.
- **The add queue's tick** is not on main: it is in the unmerged `shopping-pwa`
  stack (#83), `scripts/discover/adds.py`, `LOCK_TIMEOUT = 60` (not
  `LOCK_WAIT`). It takes `ndl` directly with a 60 s bounded wait, every 60 s,
  and skips the pass with an `ndl-lock-held` report line if the lock stays held.
  Under today's per-person unit, an hour-long person makes about 60 skipped
  passes in a row, each with a report line.

## Decisions proposed (for Gate 1)

1. **Store parsed replies, keyed by ISBN.** Two tables: one row per ISBN reply
   (`isbn`, `fetched_at`, record count), and one row per creator in it (record
   number, position, authority ID, name, reading). Keyed by ISBN text (13
   digits, as `体現形.isbn`, which is UNIQUE), not by 体現形 or 個人, so
   co-credited people share it. A reply is written in its own short transaction
   as soon as it is read.
2. **Retention: 30 days (`ndl.RETRY_AFTER`)**, the same wait as the attempts. An
   older reply is ignored and replaced when re-requested. No purge job: the
   table holds at most one reply per ISBN.
3. **The decision is unchanged.** It runs when every ISBN has a fresh reply,
   from the kept replies plus any received this run, through the same `decide`.
4. **The run record** is two tables: the run (natural key `started_at`; one run
   at a time is already ensured by the `load:authority` advisory lock, #193),
   holding options and NOT NULL counters; and its end (`run_id`, `ended_at`,
   how). No nullable `ended_at` (ADR-006 §1). "Running" against "died" is
   derived: no end row, and whether the `load:authority` advisory lock is held
   (`pg_locks`).
5. **What is stored versus derived.**
   - Stored, because nothing else holds it: people found and skipped, request
     and refusal counts by kind, lock turns and times, the options, and how the
     run ended.
   - Stored although derivable today: the per-outcome counts. They can be
     derived from `authority_lookup_attempt.attempted_at` between the run's
     start and end only until a later run overwrites those rows (one row
     per 個人), so they would not survive.
   - Derived, as a view: per-person progress (ISBNs, ISBNs with a fresh reply),
     from the kept replies and the existing `_ISBNS` credit query.
6. **Summary from the run record** (#187): people by outcome, review lines
   separately, printed in `run_authority`'s `finally`, so Ctrl-C prints it.

## Options weighed

### What to keep per ISBN

- **Parsed creators (proposed).** Small, readable by query, and exactly what the
  decision reads. Cost: a parser fix doesn't reach replies kept before it, for
  up to 30 days (`--all` refetches).
- **Raw XML.** Re-parseable, but about 200 MB, and #62's design rejected storing
  NDL's XML in the database.
- **Parsed creators as `jsonb` on one row per ISBN.** One table, but the
  creators have attributes, and schema.md says to normalize lists once items
  have attributes.
- **Per person, not per ISBN** (append to `authority_lookup_attempt`).
  Co-credited people would not share requests, and the deployed table would
  change shape.

### The unit of a turn at the NDL lock

- **One ISBN request (proposed).** A waiting worker or add tick waits for one
  request with its back-offs: usually under a minute (30 s spacing, which
  `Turns` sleeps inside the turn, plus the request), up to about 7 minutes in
  back-off, longer only for a `Retry-After` the client honours. Nothing is lost
  on yielding, because each reply is kept. Throughput is unchanged: each take
  calls `space_from_now`, which is the 30 s spacing the client keeps anyway.
- **One 個人 (today, `ndl-lock` D4).** Holds the worker and the add queue for up
  to an hour per long person. With resume, a person's remaining requests shrink
  over runs, but the first try is still long.
- **A capped unit** (up to K ISBNs, or release after M minutes). A middle ground
  with two tuning numbers; no case found that needs it.

Effect on `ndl-lock`:

- **D1 (fairness)** is unchanged. The worker still queues on `ndl` alone and is
  served after the unit in flight. Two loaders still alternate on `ndl:loaders`,
  now one ISBN request against one `load:isbn` search, so `load:isbn` gets a
  larger share while both run.
- **D4** changes: `load:authority`'s unit is one ISBN request, taken only for an
  ISBN it will request. The lock is still released before the decision.
- **D5** is unchanged: spacing from every take.
- **Logging.** The spec's INFO line per take and per release becomes two lines
  per request, about 5,000 over the rest of the backfill (Gate 1 question 6).

### The stopgap (skip after N failed runs)

- **Not proposed.** With replies kept, each failed run still adds replies, so a
  person converges. The case left is one ISBN NDL never answers. It costs one
  request (four tries) per run, and the progress view and review line show it.
- **If wanted:** a count of consecutive failed runs without a new reply, on the
  attempt row (a new migration altering a deployed table), with skipped people
  listed in the summary.

## Sequencing

- Implementation starts after `authority-lookup-attempts` and `ndl-lock` are
  archived (proposal, Gate 1 question 1).
- `openspec validate --strict` passes now. It warns that archive would refuse
  the MODIFIED "NDL loaders take turns through the NDL lock" until `ndl-lock`
  has added it to the main spec. That is expected: this change archives after
  `ndl-lock`.
- If the shopping-pwa add tick (#83) merges first, its 60 s wait is one of the
  waiters this change helps; nothing in it needs to change.

## Questions for Gate 1

1. **New change, or fold into #62?** Recommended: a new change, implemented
   after #62 and `ndl-lock` archive (proposal § Relation to the open changes).
2. **Release the NDL lock between a person's requests?** Recommended: yes, one
   ISBN request per turn. This amends `ndl-lock`'s D4 and its "A loader waits
   between people, not within one" scenario.
3. **Keep parsed creators, not XML; 30-day retention?** Recommended: yes to
   both.
4. **The N-failed-runs stopgap?** Recommended: leave it out.
5. **Should `--all` also refetch kept replies?** Recommended: yes, since #62
   gave "NDL's authority data improves" as its reason. The alternative is to
   reuse replies under 30 days and add a separate refetch option.
6. **Lock log lines per request:** keep an INFO line for every take and release
   (two per request), or log only takes that followed a wait and count the rest
   in the run record?
7. **Fold in #187?** Recommended: yes (proposal § Open findings). The summary is
   rebuilt from the run record anyway.
8. **Run record scope:** are the counters listed in the spec the right set, and
   is a per-request record (one row per NDL request, with status and wait)
   wanted? It is left out as larger than the question needs; the counters answer
   "how is the run doing" and the progress view answers "how far is this
   person".
