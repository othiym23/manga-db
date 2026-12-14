# Proposal: ndl-lock

Change issue: #216. Related: #182 (the earlier "one advisory lock for every NDL
client" issue, which this change refines) and #215 (Ctrl-C writes
`load:authority`'s report, so a days-long run can be stopped safely).

## Why

The owner wants to leave `load:authority` running for days, until it finishes.
Such a run crosses the discovery worker's daily run at 03:30 JST (10:30 PST),
and both share NDL's rate limit. NDL asks clients not to send concurrent
requests (#182). Today only a CLAUDE.md rule keeps them apart, and `load:isbn`
has the same problem.

The owner decided (2026-12-13, #216) to coordinate through the database: every
NDL user takes one shared Postgres advisory lock while it talks to NDL. The
worker holds it for as long as it sends NDL requests. The loaders wait for it
between people or books, never in the middle of one, print one INFO line while
waiting, and show the wait on the progress line. The lock is released when its
connection closes, as with #193's lock. Request spacing stays at 30 seconds.

## What Changes

- **One NDL lock.** The discovery worker, `load:isbn` and `load:authority` take
  the same advisory lock in the same database before they send NDL requests.
  Nothing else in the system takes it.
- **The worker holds it for the whole run.** A discovery run takes the lock
  before its first NDL request and keeps it until it has sent its last one. If a
  loader holds the lock, the worker waits for it, for at most one hour, and then
  skips that day's run with a report line. A skipped run is NDL trouble, not a
  failure: the exit status is unaffected.
- **Loaders take it per unit and yield.** `load:authority` holds the lock while
  it looks up one 個人 (all of that person's ISBNs). `load:isbn` holds it while
  it makes one NDL search (all of its pages). Between units they release it. If
  the lock is held, or the worker is waiting for it, a loader does not start the
  next unit. It prints one INFO line, shows the wait on its progress line, and
  waits with no time limit.
- **Spacing survives the hand-off.** A client that had to wait for the lock
  starts its first request at least 30 seconds after it took the lock. The
  previous holder's last request has ended by then, so the 30-second spacing
  holds across processes and not only within one run, which is all it covers
  today.
- **`load:isbn` gets a progress line**, like `load:authority`'s (#190), so its
  wait can be shown. Today it has none.
- **`load:authority`'s run lock stays.** The #193 lock still makes a second
  `load:authority` run exit at once. It keeps its own name.

## Recommendations for the open items in #216

These are written into the spec deltas; the owner may change any of them at
Gate 1.

1. **Name and the run lock.** The lock is called `ndl` (keyed by
   `hashtextextended('ndl', 0)`, like #193's). `load:authority`'s run lock stays
   separate: it is held for a whole run and refuses a second run, while the NDL
   lock is held for one unit and makes others wait. Merging them would let a
   second `load:authority` run interleave with the first instead of exiting.
2. **Who yields.** The loader always yields to the worker, at a unit boundary.
   The worker never waits for a whole loader run, only for the unit in flight.
   This needs the worker to queue for the lock rather than poll it. A poller
   would almost never find a free moment, because a loader frees and retakes the
   lock within milliseconds. A queued waiter is granted the lock as soon as the
   loader frees it, and a loader asking without waiting is refused while the
   worker is queued.
3. **Maximum wait.** Loaders: none. The worker's run is bounded by its budget of
   90 requests, and the owner wants loader runs to last until they finish.
   Worker: one hour. A loader unit should take minutes: a person with 20 books
   is about 10 minutes at 30-second spacing, and the worst back-off is about 11
   minutes a request. An hour only expires if a loader is stuck, and then the
   worker reports it instead of waiting all day.

## Existing behaviour that conflicts with the decision

- **No spacing across processes.** `ndl.Client` spaces requests only within one
  client. A hand-off with no gap could send the worker's first request moments
  after the loader's last one. "Spacing survives the hand-off" fills that gap.
- **`load:isbn` has no progress line.** The decision says the progress line
  shows the wait; this change adds one. The progress line also says "people",
  which `load:isbn` needs to say as "volumes".
- **The worker and `load:isbn` share code.** The worker runs the same ISBN
  lookup as `load:isbn`, inside its own run. The per-search lock must not free
  the lock the worker holds for its whole run.
- **The same database: confirmed from code and config.** Advisory locks are per
  database, so the lock coordinates only clients of one database. On euterpe:
  - the worker connects to `db:5432/postgres` over the compose network
    (`deploy/compose.yaml`, `DISCOVER_DSN`);
  - the `db` service publishes its port 5432 as `127.0.0.1:54322` on euterpe
    (`deploy/compose.yaml`, `ports`);
  - `deploy:tunnel` forwards the Mac's `127.0.0.1:15432` to euterpe's
    `127.0.0.1:54322` (`mise.toml`);
  - `deploy/README.md` step 11 gives `LOAD_DSN`, for both loaders, as
    `…@127.0.0.1:15432/postgres`.

  So both reach the same Postgres container and the same database, `postgres`.
  The roles differ (`discovery_worker`, `postgres`), which advisory locks
  ignore. No connection pooler sits in either path: Supavisor was removed from
  the stack (`deploy/compose.yaml` header). This matters because a
  transaction-mode pooler would break session locks. Checked from the files
  only; nothing was sent to euterpe.

- **Local runs don't coordinate.** A loader pointed at another database, such as
  the local OrbStack one, does not see euterpe's lock. That is acceptable: the
  loaders' production target is euterpe through the tunnel.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ingestion/discovery`: a new requirement covers the worker's hold on the NDL
  lock, its one-hour wait, and spacing after a hand-off.
- `ingestion/airtable-loaders`: a new requirement covers how `load:isbn` and
  `load:authority` take the lock per unit, yield to the worker, and report the
  wait. It is added as a separate requirement, so it doesn't collide with the
  in-flight `authority-lookup-attempts` change, which modifies "NDL authority
  lookup links 典拠ID only on a sure match".

## Impact

- **Code:** `scripts/load/locks.py` (the `ndl` lock, a blocking take with a
  timeout, a release), `scripts/load/ndl.py` (the per-search lock and the
  hand-off spacing), `scripts/load/authority.py`, `scripts/load/__main__.py`
  (`run_isbn` gains a progress line), `scripts/load/progress.py` (the wait and
  the unit noun), and `scripts/discover/__main__.py` or `runner.py` (the
  worker's hold and skip).
- **Schema:** none. Advisory locks need no table. Postgres grants its advisory
  lock functions to PUBLIC; a test against the `supabase/postgres` image
  confirms that `discovery_worker` can call them.
- **Deploy:** the worker image must be rebuilt (`deploy:sync`, then
  `build worker` and `up -d worker`, `deploy/README.md` step 12). The CLAUDE.md
  rule "don't run those across the worker's window" can then be relaxed.
- **Docs:** CLAUDE.md § Deployment and `deploy/README.md` step 11 change to say
  the loaders yield to the worker.
- **ADRs and domain docs:** none relied on beyond ADR-003 (the deployment) and
  ADR-007 (every transaction is SERIALIZABLE; a session lock lives outside
  transactions, so it is unaffected). `docs/domain/source-access.md` holds NDL's
  access rules and is unchanged.
- **Japanese identifiers:** none introduced.

## Non-goals

- Changing the 30-second spacing, the back-off, or the worker's budget.
- Moving the worker's schedule, or a fixed sleep through its window (both
  rejected in #216).
- A run lock for `load:isbn`, or merging `load:isbn` and `load:authority` runs.
  Two loaders may run at once; they take turns, one unit at a time.
- Coordinating clients of different databases.
- Ctrl-C handling, which is #215.
