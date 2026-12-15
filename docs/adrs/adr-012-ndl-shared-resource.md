# ADR-012: NDL is a shared resource: turns, queue order, shared wait

**Status:** Proposed **Date:** 2026-12-14 **Change:**
`take-ndl-turns-and-resume-lookups`

## Context

漫画女神 has four programs that send requests to NDL Search: the discovery
worker's daily run, its add tick (the shop's add queue, #83), `load:isbn` and
`load:authority`. NDL asks for one request at a time with gaps between them, and
refuses with HTTP 429 when it is asked too often
(`docs/domain/source-access.md`). On 2026-12-13 it refused 62 of 198 requests;
refusals come in bursts.

`ndl-lock` (#216) gave the clients one Postgres advisory lock, but let each hold
it for a unit of its own choosing: the worker for its whole run, a loader for a
whole 個人 or a whole search. On 2026-12-14 the worker held it for 68 minutes
while `load:authority` waited, and a long 個人 holds it for an hour. Each client
also backed off on its own after a refusal, inside its hold, so the next client
to take the lock sent straight into the burst that had refused the last one.

The owner's direction (#237, 2026-12-14): the NDL lock is a shared resource; the
worker and `load:authority` alternate; no program holds it for more than a few
successful requests.

The probes behind `ndl-lock` (Postgres 17.12, the stack's own image) showed that
the advisory lock queue is first come, first served, and that a releaser cannot
retake the lock ahead of a session already waiting for it. The documentation
promises neither.

## Decision

### 1. One lock, one gate, every client

Every program that sends a request to NDL sends it through `ndl.Client` with a
`locks.Gate`, which holds the advisory lock `ndl` on a connection of its own. No
other code path sends to NDL, with one exception: `discover capture-isbn`, the
owner's tool for capturing test fixtures, keeps a single take of at most three
requests, each run approved by the owner, and writes no run records (Gate 3,
2026-12-14). A new NDL client (a new loader, a new worker task) uses the gate
too, and adds its name to the clients the records allow.

### 2. Turns of at most three successful requests

A client holds `ndl` for one turn. A turn ends after its third successful
request, at its first failed one (a refusal, no reply, or a 200 that cannot be
read), or when the client has nothing more to send. A client with more to send
queues again with a blocking take. A turn may end between any two requests,
inside a 個人 or a paged search. The one exception is an OAI-PMH list continued
by resumption token, fetched in one turn, because the token's lifetime is
unknown.

There are no priorities. Each client waits at most one turn of each other client
before its own.

### 3. Queue order is Postgres's

The order in which waiting clients are served is the advisory lock's own queue.
Every client takes `ndl` alone, in one mode, and releases it fully (until
`pg_advisory_unlock` returns false) before it queues again, so neither known
exception to the queue order applies: the deadlock detector's reordering, and a
session that already holds the lock jumping the queue. A test on the stack's
Postgres image pins the order. If an upgrade breaks it, the fix is a turnstile:
take `ndl:gate`, then `ndl`, then release `ndl:gate`.

### 4. One wait after a refusal, kept in the database

A refusal (429, another non-200 status, no reply) sets a "no request before"
time in the one-row table `ndl_pause`: the later of the time already set and now
plus the longer of the back-off step and the reply's `Retry-After`. The steps
are 60, 120 and 240 s for the first, second, and third or later refusal in a
row, counted across clients; any successful reply ends the streak. Every client
honours the time before every request, reading it from the database's clock. A
client spends the wait holding the lock, so it keeps its place.
`discover capture-isbn` (§1's exception) does not read the shared wait.

A client with a bound on the wait stops sending when the time is further off
than its bound: the worker's daily run at one hour, the add tick at its lock
wait. The loaders wait out any named wait. The wait holds for every client
either way.

### 5. Spacing stays per client, from every take

Each client spaces its requests 30 s apart, and its first request of each turn
30 s from its take. The previous holder's last request ended before it released,
so the spacing holds across clients without a shared timestamp.

### 6. Runs and turns are recorded

Every client run writes a row (client, start, options) no later than its first
take, a row per turn when the turn ends, and a row when the run ends. Views show
who holds the lock and who waits (`ndl_lock_queue`), and each run's turns,
requests, refusals by kind, waits and state, including a run that died without
an end row (`ndl_run_status`). The writes go on the gate's lock connection, each
in its own SERIALIZABLE transaction (ADR-007), never inside a lock wait.

## Alternatives considered

- **A ticket table**, a row per waiting client served in order. It rebuilds the
  queue the lock manager already keeps, with polling or LISTEN/NOTIFY, stale
  tickets and a race between a delete and a read.
- **Yield only when `pg_locks` shows a waiter.** The same behaviour as releasing
  every turn, plus a query per request.
- **A turnstile of two keys now.** It adds a key and an ordering rule for an
  order the probes show Postgres already gives. Kept in reserve (Decision 3).
- **Turns measured in time, or one request per turn.** The owner counted
  successful requests. One per turn writes a turn record per request.
- **The worker first**, as `ndl-lock` had it. It contradicts "they should
  alternate", and kept loaders waiting an hour each day.
- **Back-off per client, inside its hold** (as before). The next client sends
  into the burst, and a client that gives up on a long `Retry-After` forgets it.

## Consequences

- A long loader run and the worker make progress side by side; the worker's
  daily run takes about twice as long while one loader runs.
- A refusal pauses everyone, which is what NDL asks. A long named wait stalls
  the loaders, and the progress line says until when.
- Postgres's lock queue order becomes a dependency, guarded by a test rather
  than a promise.
- A paged title search may see NDL's results shift between turns. The decision
  checks every candidate, so the cost is a missed or repeated candidate at most.
- Who holds NDL, who waits, and how turns alternate can be read with a query.
- Supersedes `ndl-lock` design D1 (the worker first, `ndl:loaders`) and D6 (the
  worker's single hold).
