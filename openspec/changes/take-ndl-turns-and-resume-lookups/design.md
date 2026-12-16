# Design: take-ndl-turns-and-resume-lookups

**Gate 1 approved 2026-12-14** by the owner (#237), with all eight
recommendations: a new change, implemented after #62 archives; one ISBN request
per turn; parsed creators kept 30 days; no skip-after-N stopgap; `--all`
re-requests every ISBN; INFO only for a take that followed a wait; #187 folds
in; the run counters as proposed, no record per request. Also in scope: a run
record readable by query.

**Scope widened the same day** (owner, #237 comment 7711091854): the NDL lock is
a shared resource for every client; the worker and `load:authority` alternate;
no client holds it for more than a few successful requests. The proposal was
updated first (§ Scope widened), with a new `ingestion/discovery` delta. This is
the Gate 2 design, D1–D14, with the open questions at the end.

ADR-012, drafted at Gate 3 as `Proposed` (question 8):
[`docs/adrs/adr-012-ndl-shared-resource.md`](../../../docs/adrs/adr-012-ndl-shared-resource.md).
The plan's § Adjustments to the design lists where `plan.md` departs from
D1–D14.

## Context

What the code on main (6622933) does today, for every NDL client.

- **Clients.** The discovery worker's daily run (`scripts/discover/__main__.py`
  `run_discover`, then `runner.run`: harvest, due searches, `ndl.run` ISBN
  lookups), `load:isbn` (`run_isbn`, then `ndl.run`) and `load:authority`
  (`run_authority`, then `authority.run`). Each has one `ndl.Client` and one
  lock connection (`locks.connect`).
- **The add tick is not on main.** It is in the unmerged `shopping-pwa` stack
  (#83; `scripts/discover/adds.py` at 19d04f8a, "remember NDL refusals across
  add ticks"). Each pass takes `ndl` directly with `locks.lock(…, timeout=60)`
  (`LOCK_TIMEOUT = 60`), sends up to `BUDGET = 20` requests, then unlocks; a
  pass that waited 60 s is skipped with an `ndl-lock-held` line.
  `adds.NdlCooldown` keeps a process-wide "not before" across ticks: the longest
  `Retry-After` any refusal named, and escalating cooldowns (15 min, 1 h, 6 h)
  after ticks whose requests all failed. It exists only on that stack.
- **The worker's hold** (`ndl-lock` D6): `take_ndl_lock` tries `ndl`, else
  queues with `lock(…, timeout=WAIT)`, `WAIT = 3600.0`; then
  `client.space_from_now()` and the whole of `runner.run` under one hold, with
  `BUDGET = 90` requests. Observed 2026-12-14: held 18:33:36–19:41:36Z (68 min)
  while `load:authority` waited.
- **The loaders' gate** (`ndl-lock` D1, D3): `locks.Turns` takes `ndl:loaders`,
  then `ndl`, around one unit (`load:authority`: one 個人; `load:isbn`: one
  search with all its pages), then releases both. The worker never takes
  `ndl:loaders`, so it is served before any loader's next unit.
- **Spacing is per client**, plus a rule at the take. `Client.get` waits
  `min_interval` (30 s) after the client's own `_last` (set when a request
  ends). `space_from_now()` resets `_last` at every take (D5), so a client's
  first request after a take starts 30 s after the take, and so at least 30 s
  after whichever client sent the last request, since that request ended before
  its sender released the lock.
- **Back-off is per client and inside the hold.** `Client.get` retries a refused
  request up to three times, sleeping `max(60/120/240 s, Retry-After)` between
  tries while its caller still holds the lock. A `Retry-After` over
  `max_retry_after` (3600 s) is not waited: the request fails at once, and the
  client moves on to its next request 30 s later. The next client to take the
  lock knows nothing of either.
- **Refusal kinds** are already kept per client (`Client.refusals`: status, or
  `None` for no reply) and reported through `on_refusal`. A 200 that cannot be
  read is reported by the caller (`Client.failed()`).
- **Harvest paging** (`harvest._Walk.window`): a window's first page, then
  `resumptionToken` pages until none. The recorded fixtures show 1,140 records
  in pages of 1,000 (two pages a window); a window over 10,000 records is split
  rather than paged, so a list has at most ten pages. No recorded reply carries
  an `expirationDate` on its token, so how long NDL keeps a token is unknown.

## The core question: how is alternation guaranteed?

The brief for this design said that advisory locks aren't FIFO and that a
releaser can retake before a waiter wakes. The probes behind `ndl-lock` (design
§ Probe results, Postgres 17.12 in the stack's own image) say otherwise for the
cases that matter here:

- **Probe 3, hand-off order is FIFO.** With W1 then W2 queued, a release granted
  W1 at once, while W2 still waited.
- **Probe 4, no barging.** A holder that releases while W is queued cannot get
  back in: W is granted at once (0.05 s), and the releaser's immediate try
  fails.
- **Probe 2.** A try fails while a waiter is queued, even at a moment when the
  lock is free.

This fits the lock manager's source, which is a hypothesis here, not a promise
(`~/.claude/rules/live-api-shapes.md`). The documentation makes no ordering
promise at all. In the source, a release grants the lock to the waiters at the
head of the queue inside the releasing backend (`ProcLockWakeup`), before any
waiter runs. A new request that conflicts with a queued waiter's mode queues
behind it instead of taking a lock that is momentarily free. The known
exceptions are these:

- the deadlock detector may reorder a wait queue to break a cycle;
- a backend that already holds the same lock in some mode is queued ahead of
  waiters that conflict with what it holds.

Neither applies when every client takes the one key `ndl` alone, in one mode,
and releases it fully before it queues again. A session lock taken twice needs
two releases (probe 1), so an unbalanced take would leave the client holding
`ndl` and let it jump the queue. D3 makes the release unconditional, and a test
checks it.

So **"release after the turn, then a blocking take" alternates with the lock we
already have**, as the owner expected (#237 comment). It holds as long as the
other client is already queued when the turn ends. It is, because a waiting
client is blocked in `pg_advisory_lock` for the whole of its wait. The stack
test (D12) pins this on the deployed image, so a future Postgres that changed it
would fail a test rather than a run.

### Options compared

| Option                                                                  | Alternation rests on                             | New moving parts                                                                                 | Failure of a holder                                              | Verdict         |
| ----------------------------------------------------------------------- | ------------------------------------------------ | ------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------- | --------------- |
| **A. Ticket table** (a row per waiter, served in order)                 | our own queue                                    | a table every client writes, polling or LISTEN/NOTIFY, a liveness lock per ticket, stale cleanup | its ticket's liveness lock frees; others must notice and skip it | rejected        |
| **B. Advisory lock, yield when `pg_locks` shows a waiter**, short pause | Postgres's queue, plus a check                   | a `pg_locks` query per request, a hand-off sleep                                                 | as today: the connection closes, the lock frees                  | rejected        |
| **C. Two-lock turnstile** (`ndl:gate`, then `ndl`)                      | the turnstile, even if Postgres let releasers in | a second key for every client, ordering rules between keys                                       | as today                                                         | kept in reserve |
| **D. One lock, a turn of at most N successful requests, then requeue**  | Postgres's queue (probes 2–4), pinned by a test  | none beyond a counter in the client                                                              | as today                                                         | **recommended** |

- **A. Ticket table.** Each client inserts a ticket (serial number, client,
  queued at) and holds a session advisory lock `ndl:ticket:<n>` as a liveness
  sign. The live ticket with the lowest number may send. A waiter learns its
  turn by polling or by `LISTEN`; a dead client's ticket is recognised by its
  free liveness lock and deleted by whoever finds it. It buys an order that does
  not depend on the lock manager, and room for priorities later. Its costs:
  - every client writes to a shared table on every turn, the worker included,
    with SERIALIZABLE retries on a hot row;
  - a poll interval adds latency, or `LISTEN/NOTIFY` adds a second connection
    and a wake-up protocol;
  - stale tickets need cleanup, and "my turn" becomes a race between a delete
    and a read.

  It rebuilds, in Python and a table, the queue the lock manager already keeps,
  with more ways to fail. Rejected; worth revisiting only if D's stack test ever
  fails.

- **B. Yield when a waiter shows.** After each request the holder reads
  `pg_locks` for a waiter on `ndl`, and releases only if there is one, then
  sleeps briefly so the waiter can take it. The sleep is unnecessary: a release
  grants the waiter inside the releasing call (probe 4). And without the sleep,
  B behaves like D with a query added. If nobody waits, D's retake succeeds at
  once (one round trip), which is the same as B not yielding. B's one advantage
  is fewer turn records when a client is alone. Rejected for the extra query and
  the timing it invites.

- **C. Turnstile.** To enter, take `ndl:gate`, then `ndl`, then release
  `ndl:gate`; to leave, release `ndl`. A releaser that comes back must pass the
  gate behind everyone already queued on it, even if the lock manager let it
  barge on `ndl`. It is the right fix if Postgres ever stops granting at
  release, and it fits inside `locks.py` with no schema change. Today it adds a
  key and an ordering rule for no behaviour the probes don't already give. Kept
  in reserve: if the stack test fails on a future image, C is the change.

- **D (recommended).** One key, `ndl`, for every client; a turn of at most N
  successful requests; release; queue again with a blocking take. It is the
  smallest change from today: the worker and the add tick lose their long hold,
  and the loaders lose `ndl:loaders`.

## Gate 2 design

### D1. Turns replace units and the worker's hold

Every client, the worker included, holds `ndl` only for a turn.

- **A turn ends** after the client's third successful request (D2), at its first
  failed request (a refusal, no reply, or a 200 it could not read), or when the
  client has no more NDL requests to send, whichever comes first.
- **After a turn**, a client with more requests queues again with a blocking
  take. Postgres serves waiters in order (§ The core question), so a client that
  has just ended its turn goes after every client already waiting. With two
  clients that is strict alternation; with three it is round-robin.
- **No priorities.** The worker no longer goes first, and `ndl:loaders` is
  dropped: it existed only so that loaders could not queue ahead of the worker
  (`ndl-lock` D1). With equal turns, every client queues on `ndl` alone.
- **A turn may end between any two requests**, including between two of a
  person's ISBNs and between two pages of a title search (`Client.search`'s
  `idx` paging asks for the next 200 records each time, with no state on NDL's
  side). The one exception is an OAI-PMH list continued by `resumptionToken`
  (D6): the token's lifetime is unknown (§ Context), and a token that expired
  between turns would fail the window and leave the harvest where it was, every
  run.

**Rejected: keeping today's units** (a person, a search with its pages) and
counting turns in units. A long person or a generic title (#154) would still
hold the lock for many requests. That is the problem the owner asked to remove.

### D2. N = 3 successful requests

`locks.TURN = 3`. The owner's "a few (successful) requests" counts successes, so
a turn's length in requests is three plus at most one failure, which ends it.

- **What a waiter waits.** Without refusals, a turn is about 95 s: the take,
  then three requests 30 s apart, each well under a second at NDL today. With a
  refusal, the turn ends at once, but the shared wait (D5) then delays everyone,
  which is NDL's doing and not the holder's.
- **Reconciling Gate 1 decision 2** (one ISBN request per turn for
  `load:authority`): its purpose was that the worker waits for one short turn
  rather than a whole person. Three requests keeps the wait about a minute and a
  half. It also keeps the turn records (D9) at about one row per three requests
  rather than a row per request, which decision 8 left out.
- **Rejected: N = 1.** Perfectly fair, but a turn record per request (decision
  8), and an INFO line per request while two clients alternate (decision 6
  prints one per take after a wait).
- **Rejected: a time limit instead of a count** (release after M minutes). The
  owner counted requests, and a count is what a test can pin.

### D3. The gate sits in the client: `locks.Gate`

`ndl.Client` gains a `gate` and asks it before every request, so no caller can
forget a turn, and the worker, the loaders and the add tick share one code path.

- **`Gate(lock_conn, run, progress=None, wait=None)`** in
  `scripts/load/locks.py` (it reaches the worker image unchanged, `ndl-lock` §
  Context). It holds the lock connection, the run record (D9), and an optional
  bound on each wait (`wait`, in seconds: the worker's hour, the add tick's
  bound).
- **`before_request()`**, called by `Client.get` before each try:
  1. If the gate does not hold `ndl`: try it; if the try fails, call
     `progress.begin_wait()` and queue with `lock(conn, NDL, timeout=wait)`. A
     timeout raises `LockWaitExpired` (D6). Then record the take and call
     `client.space_from_now()`.
  2. Read the shared wait (D5) and sleep until it ends, through the client's
     injectable `sleep`. A wait longer than the client allows raises
     `NdlWaitTooLong` (D5).
- **`after_request(outcome)`**, called by `Client.get` after each try, with one
  of `ok`, `429`, `status`, `no-reply`, `unreadable`. It counts the request.
  - On `ok`, it ends the shared streak (D5).
  - On a refusal, it writes the shared wait, then ends the turn.
  - After the third `ok`, it ends the turn.
- **`end_turn(reason)`**: `unlock(NDL)` until it returns False, so the session
  holds no residual count (§ The core question). Then the turn's record is
  written (D9), after the release, so a waiter is not held up by the write.
- **`whole()`**, a context manager: while inside it, `after_request("ok")` does
  not end the turn. It is used only around an OAI-PMH list (D6). A failure still
  ends the turn.
- **`close()`**: ends a turn in progress with reason `done`. Each client calls
  it when it has no more NDL requests: the worker after `ndl.run`, the loaders
  at the end of their run (from a `with` block, so an exception takes the same
  path with reason `interrupted` or `error`).

**How `Client.get` changes.** The retry loop stays: at most four tries of one
request, and give-up after five failed requests in a row, both per client. But
between tries it no longer sleeps the back-off itself. A refusal ends the turn
(`after_request`), and the next try's `before_request` queues for the lock
again. It then waits there for the shared wait, which holds the back-off. A
client alone therefore retries after the same delays as today; with others
waiting, they take their turns during its back-off, and send only once the
shared wait is over. `Client.space_from_now()` and `_last` are unchanged.

**What goes.** `locks.Turns`, `NDL_LOADERS`, the `turns=` parameters of
`ndl.run` and `authority.run`, and `take_ndl_lock`'s single hold. The worker's
`print("discover: took the NDL lock")` lines go with them (D10).

- Rejected: **keep `with turns():` at the call sites** and count requests there.
  Every call site (harvest, search, `ndl.run`, `authority`, the add tick) would
  need it, and the counting would be spread across them.

### D4. Spacing: per client, from every take (unchanged)

The owner's comment asked for the spacing to be shared across processes ("the
last request's time, kept with the lock"). It already is, by construction.

- **Across clients:** every take resets the taker's `_last` (`ndl-lock` D5). The
  previous holder's last request ended before it released, and the release came
  before this take. So 30 s from the take is at least 30 s from that request.
- **Within a turn:** the client's own `_last`, as today.

A shared "last request ended at" would save the time between the previous
holder's last request and the next take: a turn's DB work, under a second when
the lock is busy. When the lock was idle, it would save one 30 s wait per run.
It would cost a write per request on a row every client updates. **Not built.**

### D5. A shared wait after a refusal: `ndl_pause`

A one-row table (D11) holds `not_before`, `refusals_in_a_row`, and who set it,
for what. Only the lock holder writes it, so writers never race; each write is a
SERIALIZABLE transaction on the lock connection (D8).

- **On a refusal** (429, another non-200 status, no reply): `refusals_in_a_row`
  goes up by one, and `not_before` becomes the later of its current value and
  now + max(back-off step, `Retry-After`). The step is 60, 120 or 240 s for the
  first, second, and third or later refusal in a row. Then the turn ends.
- **On a successful reply**, by any client: `refusals_in_a_row` returns to 0.
  `not_before` is left alone, since it is already past.
- **A 200 it could not read** ends the turn and counts as a failed request
  (spec), but sets no wait: NDL did not ask for one.
- **Every take** waits until `max(take + 30 s, not_before)` before the first
  request (D3, step 2). The wait is read from the database's clock, as
  `greatest(0, not_before - clock_timestamp())`, so the machines' clocks don't
  matter.
- **A wait longer than the client allows.** The worker allows one hour
  (`max_retry_after`), and stops requesting for the run: a report line, exit 0
  (spec scenario "A long named wait ends the run's requests"). The loaders allow
  any wait and show it on the progress line. Today they drop the request and go
  on 30 s later, which ignores what NDL asked. The add tick skips its pass.

The wait is spent **holding the lock**. Nobody may send during it anyway, and
holding keeps the queue order: the client that took the turn sends first when
the wait ends. A bounded waiter (the worker, the add tick) may time out behind
it. That is the right outcome while NDL has asked everyone to wait.

The streak is shared, so refusals that alternate between clients escalate (60,
120, 240 s) as one client's would today. The worker's escalating ticks
(`NdlCooldown`'s 15 min, 1 h, 6 h) are about the add tick's own schedule and
stay with it (D6). Its `Retry-After` memory is replaced by `ndl_pause`.

- Rejected: **sleep the back-off while holding, then release** (no table). It
  shares the wait only while the refused client is willing to wait. A worker or
  add tick that gives up on a long `Retry-After` would release at once, and the
  next client would send into it. A crash would forget it too.
- Rejected: **wait outside the lock, then queue.** It loses the client's place,
  and the client that queues first after the wait is whoever polled first.

### D6. The worker and the add tick

**The daily run.** `run_discover` builds the gate with `wait=WAIT` (3600 s, a
bound on each wait now, not on one) and passes it to its client.

- **First turn not obtained:** `LockWaitExpired` before any request. The run is
  skipped as today: an `ndl-lock-held` report line, nothing requested, exit 0.
  The database-only phases are skipped too, as today.
- **A later turn not obtained:** `LockWaitExpired` mid-run. `Client.get` returns
  None and marks the client stopped (like `gave_up`), so each phase ends as it
  does for a spent budget. One `ndl-lock-held` line says
  `waited 60 min for a turn at the NDL lock after <n> requests; no further requests`.
  Exit 0.
- **NDL's wait too long:** `NdlWaitTooLong`, handled the same way, with a
  `request-failed` line naming the wait.
- **The harvest's OAI list** is fetched inside `gate.whole()`: `_Walk.window`
  wraps its first page and the `resumptionToken` loop. A list is at most ten
  pages (§ Context), so at most about five minutes in one turn, against "a few
  requests". Question 3 asks whether to measure the token's lifetime instead.
- **Budget and schedule:** unchanged (`BUDGET = 90`, 03:30 JST). Alone, a run
  takes as long as today. With one loader running, its requests interleave with
  the loader's, about 2 h 15 min for 90 requests. With two loaders, about 3 h 20
  min. Nothing else on euterpe depends on the run ending by a set time. The NAS
  backup at 04:00 doesn't touch the worker.
- **`ndl.run` inside the worker** passes nothing for `turns` any more (the
  parameter goes): its client's gate does the turns.

**The add tick (#83, not on main).** It becomes a client like the others.

- `process` builds its client with a gate whose `wait` is `LOCK_TIMEOUT`.
- **`LOCK_TIMEOUT` must be longer than a turn**, or the tick never gets in. It
  waits 60 s, a turn lasts about 95 s, so while a loader runs every wait would
  time out before its turn came, then the tick would rejoin the queue at the
  back 60 s later. Proposed: 300 s, which covers one turn of each of three other
  clients without refusals. Question 4.
- Its per-pass `BUDGET = 20` stays. It sends three per turn and queues again
  between them.
- `NdlCooldown` keeps only its all-failed-ticks steps (15 min, 1 h, 6 h), which
  stop the tick from starting passes. Its `Retry-After` part becomes
  `ndl_pause`.

Whichever of #83 and this change merges second makes these edits (proposal §
Relation to the open changes).

### D7. `load:authority`: its run lock, its turns, its reply store

- **The `load:authority` run lock (#193) is unchanged.** It is taken with
  `try_lock` on the data connection, so a second run exits with status 3. It
  answers a different question ("is another run of this program going?") from
  the turn queue's.
- **Is a run still alive?** That question is now answered for every client by
  the run's own key, `ndl:run:<id>` (D9). The Gate 1 plan to read it from the
  `load:authority` key alone is dropped. The two keys agree for
  `load:authority`, so the view doesn't need both.
- **Turns inside a person.** `authority.run` asks the reply store first (D8). It
  then calls `_Lookup.get` only for ISBNs without a fresh reply, and each
  `client.get` goes through the gate. A person whose replies are all kept sends
  nothing and takes no turn. The lock may be released mid-person (after three
  successes) or held across two people. The decision transaction runs on the
  data connection, wherever the turn stands.
- **A Ctrl-C** (#215's handler) propagates out of `Client.get`. The gate's
  `with` block in `run_authority` ends the turn with reason `interrupted` and
  writes the run's end row. Then the summary prints from the run record (Gate 1
  decision 7). The replies already stored were committed one by one.

### D8. Who writes what, and on which connection

- **The NDL bookkeeping** (`ndl_pause`, `ndl_run`, `ndl_turn`, `ndl_run_end`) is
  written by the gate on the **lock connection**. This amends `ndl-lock` D2
  ("nothing is written through it"). That rule existed so that a blocking take
  never sat inside a SERIALIZABLE transaction, and so that a rolled-back take
  could not linger (probe 7). Both still hold:
  - takes and releases run outside any transaction, as now;
  - each bookkeeping write is its own short `SERIALIZABLE` transaction
    (ADR-007), retried on 40001 with `db.retry_serializable`.

  The data connection can't take these writes. In the harvest it is mid-way
  through a window's writes when the next page is requested, and a bookkeeping
  commit there would commit half a window.

- **The `load:authority` tables** (the reply store, `authority_run`) are written
  on the data connection, between its decision transactions, as `postgres`. A
  reply is stored in its own transaction as soon as it is read. The people
  counts are updated in the same transaction as the person's decision, or the
  person's failed or no-ISBN attempt row, so the counts and the attempts can't
  disagree.
- **A bookkeeping write that fails** (the database went away) is raised like any
  database error. The run takes its existing database-failure path (`load:*`:
  exit 1; worker: report line, exit 1). The lock frees when the connection
  closes.

### D9. The records: what is stored, what is derived, how it is read

Names are plain English in `public`, like `authority_lookup_attempt` and
`isbn_lookup_attempt`. No sourced Japanese term exists for a program run or a
turn, so ADR-008 keeps them English. They are not in `ingest`, which schema.md
reserves for the load ledger (`load_target`, `load_source`), and the worker
writes some of them.

**Tables** (all NOT NULL, ADR-006 §1; every FK RESTRICT):

- `ndl_run`: `id serial`, `client text` (CHECK: `discover`, `adds`, `load:isbn`,
  `load:authority`), `started_at timestamptz`, `options jsonb`. Natural key
  `(client, started_at)`. Written by each client before its first take;
  `load:authority` writes it at start, before it reads its people, so a run
  waiting for its first turn already shows.
- `ndl_turn`: `run_id`, `wait_began_at`, `taken_at`, `released_at`, `requests`,
  `replies`, `ended_by`. `ended_by` is one of `quota`, `429`, `status`,
  `no-reply`, `unreadable`, `done`, `interrupted`, `error`. Key
  `(run_id, taken_at)`. Checks: `wait_began_at <= taken_at <= released_at`,
  `0 <= replies <= requests`, and `replies = requests - 1` when `ended_by` is a
  failure. Written once, at the end of the turn; there are no nullable end
  columns.
- `ndl_run_end`: `run_id` (PK, FK), `ended_at`, `how`. `how` is one of
  `finished`, `interrupted`, `gave-up`, `lock-wait-expired`, `ndl-wait-too-long`
  or `failed`.
- `ndl_pause`: `service text` PK (CHECK `= 'ndl'`, one row, seeded by the
  migration), `not_before timestamptz`, `refusals_in_a_row integer`,
  `set_by text` (the client), `reason text` (e.g. `429, Retry-After 120`).
- `authority_run`: `run_id` PK, FK to `ndl_run`, and NOT NULL counters, kept
  current after each 個人: `people_found`, `people_skipped`, `people_looked_up`,
  `set`, `set_with_differences`, `review`, `no_isbn`, `failed`, `review_lines`.
  The options (`limit`, `all`) are in `ndl_run.options`.
- `authority_reply` and `authority_reply_creator`: the reply store, as approved
  at Gate 1. One row per ISBN: `isbn` PK (13 digits, CHECK `isbn13_is_valid`),
  `fetched_at`, `record_count`. One row per creator: `isbn`, `record_no`,
  `position`, `authority_id`, `name`, `reading`. `reading` is nullable, a
  reading being one of the optional attributes ADR-006 §4 still tolerates. A
  re-fetch replaces both in one transaction.

**Views** (`security_invoker`, as the harness requires):

- `ndl_run_status`: each run with its client, start, turns, requests, replies
  and refusals by kind (summed from `ndl_turn`), time waited and held, and a
  `state`:
  - `how` from `ndl_run_end` when there is one;
  - else `running` while the session that holds the run's key
    `hashtextextended('ndl:run:' || id, 0)` is alive (`pg_locks`, granted);
  - else `died`.

  The gate takes that key on the lock connection right after writing the run
  row, and never releases it; the connection's close does.

- `ndl_lock_queue`: who holds `ndl` and who waits, with `pg_locks.waitstart`. It
  joins each `ndl` row of `pg_locks` to the run whose key is held by the same
  `pid`, since a client's run key and its `ndl` take share the lock connection.
  `pg_locks` is readable by every role, so the owner's role can use it through
  the view.
- `authority_person_progress`: for each 個人 without a 典拠ID, `isbns` and
  `answered` (ISBNs with a reply under 30 days old), from `_ISBNS`'s credit
  query and `authority_reply`. The 30 days are written in the view as
  `interval '30 days'`, with a comment tying it to `ndl.RETRY_AFTER`.

**Stored or derived.** The NDL counts of a run are derived from its turns, not
stored twice (BCNF). The people counts are stored, because nothing else holds
them once later runs overwrite `authority_lookup_attempt` (Gate 1 stub, decision
5). The progress per person is derived. A turn in progress is not in `ndl_turn`
until it ends, at most one turn behind; `ndl_lock_queue` shows it live.

**Grants.**

- `authenticated` (the owner): SELECT on every table and view.
- `anon`: nothing.
- `discovery_worker`:
  - INSERT on `ndl_run`, `ndl_turn` and `ndl_run_end`, with the sequence;
  - SELECT and UPDATE on `ndl_pause`, SELECT on `ndl_run`;
  - nothing on `authority_*`;
  - never DELETE.
- The loaders write as `postgres`.

**Reading progress** (examples for `deploy/README.md`):

```sql
SELECT * FROM ndl_lock_queue;                       -- who holds, who waits
SELECT * FROM ndl_run_status ORDER BY started_at DESC LIMIT 5;
SELECT r.*, a.* FROM ndl_run_status r JOIN authority_run a ON a.run_id = r.id
ORDER BY r.started_at DESC LIMIT 1;                 -- the authority run
SELECT * FROM authority_person_progress WHERE answered < isbns ORDER BY 1;
SELECT client, taken_at, released_at, requests, ended_by
FROM ndl_turn JOIN ndl_run ON ndl_run.id = run_id
WHERE taken_at > now() - interval '1 hour' ORDER BY taken_at;  -- alternation
```

- Rejected: **counters on the run row, updated per request** (the Gate 1 shape).
  They duplicate what the turns hold, and the worker would write its run row
  about 90 times a run.
- Rejected: **typed option columns per client** (`budget`, `limit`, `all`).
  Every client has different options, nothing joins on them, and they are a
  record of what was asked. The alternative is a side table per client.

### D10. Logging and the progress line (Gate 1 decision 6, every client)

- **A take after a wait** prints one INFO line: `took the NDL lock after 3 min`.
  The loaders print it through `Progress` to stderr, the worker to stdout (the
  container log). A take without a wait, and every release, print nothing; the
  turn records have them.
- **The progress line** keeps its waiting suffix (`ndl-lock` D7). It adds
  `; backing off NDL until <HH:MM>Z` while a shared wait is being slept (#257:
  the time is usually our back-off step, not a wait NDL named).
- The worker's `took` and `released` lines around the whole run go (D3).

### D11. Failure and crash

- **The holder crashes or its connection drops.** Postgres frees `ndl` and the
  run key at once (probe 8), and grants `ndl` to the longest waiter. The crashed
  run's turn in progress is never written, and the run shows as `died`. A shared
  wait it set before the crash stays in `ndl_pause`, so the next client still
  honours it. (A crash between the refusal and the write loses that one wait;
  the next refusal sets it again.)
- **The holder hangs** without dropping its connection (stuck in a request: at
  most the 60 s timeout per try; stuck elsewhere: unbounded). Waiters wait: the
  worker for an hour, then it stops as in D6; loaders without limit. The
  `ndl_lock_queue` view shows who holds the lock and since when.
- **A dropped tunnel mid-turn** (`ndl-lock` § Risks): unchanged, and shorter,
  since a turn is now at most three requests.
- **Ctrl-C** while queued: psycopg cancels the server-side wait (probe 9). While
  holding: the gate's `with` block ends the turn as `interrupted`.
- **Clock skew** between the Mac and euterpe: every time in the records and the
  shared wait comes from the database's clock (`now()`, `clock_timestamp()`).

### D12. Tests

The lock behaviour needs a real Postgres, so these are `docker` tests on
`migrated_db`, which runs the same `supabase/postgres:17.12.0.006` image as the
stack. No test reaches NDL. Each client is a real `ndl.Client` with a real
`Gate` on its own connection, and a fake session that records each request
(client, URL, the time on a shared fake clock) and answers from a script. Sleeps
go to a fake `sleep` that records the seconds asked for.

**Proving alternation deterministically.** Thread timing must not decide the
order, so every point at which the order could vary is fenced on `pg_locks`. A
helper `waiters(n)` polls until exactly `n` sessions are queued on `ndl`
(granted = false), with a 5 s limit.

- `test_turns_alternate_in_queue_order`, three clients A, B, C, each with nine
  requests:
  1. A takes `ndl`. Its fake session holds its first reply until `waiters(1)`
     after B starts, then until `waiters(2)` after C starts, so the queue is B,
     C.
  2. On each client's third reply, its session waits for `waiters(2)`, so the
     next two in line are queued before the turn ends.
  3. Expected request order: A×3, B×3, C×3, A×3, B×3, C×3, A×3, B×3, C×3.
  4. After each release, a check asserts that the releasing session holds no
     count on `ndl` (probe 1; § The core question).

  This pins probes 2–4 on the deployed image (owner: "a stack test has to
  confirm it, not the docs"), and covers the discovery scenarios "The worker and
  a loader alternate" and "A client that ends its turn goes behind the waiters",
  and the loaders' "Two loaders take turns". One client's runner is the real
  `run_discover` path, so the worker's wiring is covered.

- `test_refusal_ends_the_turn_and_pauses_all`: A's second request gets 429 with
  `Retry-After: 120`, with B queued. B takes the next turn, and B's fake `sleep`
  records a wait of at least 120 s before B's first request. `ndl_pause` holds
  the streak, 1. Then B's request is refused with no named wait, and the next
  wait recorded is at least 120 s (streak 2). A 200 resets the streak. Covers "A
  refusal pauses every client", "Refusals in a row lengthen the wait" and "A
  failed request ends the turn".
- `test_harvest_list_is_one_turn`: a four-page OAI fixture list with a loader
  queued. All four pages come before the loader's first request.
- `test_turn_waits_expire`: the worker's `WAIT` is patched to 1 s while another
  session holds `ndl`, first before its first request, then after ten. The first
  run is skipped with `ndl-lock-held`; the second stops with its line. Both
  exit 0.
- `test_records_and_views`: after the alternation run, `ndl_turn` has nine rows
  with `quota` and three with `done`; `ndl_run_status` sums them. A killed
  client's connection shows `died`, a live one `running`. `ndl_lock_queue` shows
  the holder and a waiter while fenced.
- **Existing tests rewritten**, not added to:
  - `test_locks.py::test_ndl_lock_queue` keeps its probes (timeout, crash,
    Ctrl-C);
  - `test_loaders_alternate` and the worker-first assertions go, since D1
    removes that rule;
  - `test_authority_yields_between_people` becomes "yields within a person"
    (five ISBNs, three then the worker);
  - `test_isbn_takes_turns_per_search` becomes "A long search is split between
    turns", with spacing from the take as before.
- **pgTAP** (`supabase/tests/300_ndl_turns.test.sql`,
  `301_authority_replies.test.sql`): keys, CHECKs, RESTRICT, the seeded
  `ndl_pause` row, and the grants, including the worker's refused DELETE, the
  owner's refused UPDATE, and the worker's refused SELECT on `authority_run`.
- **`check:stack`**: one assertion added to `test_worker_starts`. It runs the
  worker container's Python as `discovery_worker`, writes and reads an `ndl_run`
  row, and updates `ndl_pause`, inside a rolled-back transaction. That proves
  the grants in the deployed stack. Alternation is not repeated there: the
  compose stack's `db` is the same image `migrated_db` runs, and the worker's
  NDL endpoint is a constant that no test should be able to redirect.
- The `load:authority` resume, record and summary scenarios get tests as listed
  in the plan (Gate 3), mostly as assertions in the existing `test_authority.py`
  worlds (`~/.claude/rules/tests-carry-their-weight.md`).

### D13. Migrations and deploy

New files only; no deployed migration is edited. Timestamps are set when
written, after the newest migration on main then (today `20261214000200`).

1. `supabase/migrations/<ts>_ndl_turns.sql`: `ndl_pause` (seeded), `ndl_run`,
   `ndl_turn`, `ndl_run_end`, views `ndl_run_status` and `ndl_lock_queue`,
   grants.
2. `supabase/migrations/<ts+1>_authority_replies.sql`: `authority_reply`,
   `authority_reply_creator`, `authority_run`, view `authority_person_progress`,
   grants.

Then `mise run db:dump` regenerates `manga.sql`.

**Deploy order and the switch.**

- `deploy:migrate` first. The old worker never reads the new tables.
- Then the loaders' new code, and the worker rebuild (`deploy:sync`,
  `build worker`, `up -d worker`).
- During the switch, old and new clients still exclude each other, because every
  version takes `ndl` before sending:
  - an old worker holds `ndl` for its whole run, and new loaders queue behind
    it;
  - old loaders queue on `ndl:loaders` and then `ndl`, and new clients queue on
    `ndl` alone.

  The only loss is fairness until every client is new.

### D14. Size

About 450 lines of code and 400 of tests, by file.

| File                               | Lines |
| ---------------------------------- | ----- |
| `locks.py` (Gate, records, pause)  | 160   |
| `ndl.py` (`Client.get` via gate)   | 40    |
| `authority.py` (store, resume)     | 120   |
| `load/__main__.py` (run, summary)  | 40    |
| `discover/__main__.py`, `harvest`  | 40    |
| `progress.py`                      | 15    |
| two migrations                     | 180   |
| pgTAP                              | 150   |
| pytest (new and rewritten)         | 250   |
| docs (CLAUDE.md, deploy/README.md) | 30    |

Six plan tasks: migrations with pgTAP; the gate and pause; the clients' wiring;
the reply store and resume; the run record and summary; docs. Two implementation
sessions. Deploy: one `deploy:migrate` and a worker rebuild.

## Non-goals

- Priorities between clients, or a "worker first" rule.
- A record per NDL request (Gate 1 decision 8).
- Changing the back-off steps, the 30 s spacing, the client's give-up rule, the
  worker's budget or its schedule (#179, #181).
- Naming the holder through `application_name`; the run key does it.
- Coordinating clients of different databases.

## Risks

- **Postgres's queue order is relied on, not promised.** The stack test pins it
  on our image; the turnstile (option C) is the fix if an upgrade breaks it.
- **A search split between turns** may see NDL's results shift between pages
  minutes apart (a record added in between moves `idx`). The effect is a missed
  or repeated candidate on one page, and the decision is checked against all
  candidates anyway. It is rare, and less costly than holding the lock for every
  page.
- **The worker's run takes longer** while loaders run (D6). The worker's report
  says when it stopped for a wait.
- **A long shared wait stalls every client.** That is what NDL asked for; the
  progress line and `ndl_pause` show it.

## Questions for Gate 2

**Gate 2 approved 2026-12-14:** the owner answered yes to all eight
recommendations below (#237). The change is renamed; question 4's timeout change
lands here, after #83 (merged in PR #242).

1. **Rename the change?** It now covers every NDL client. Recommended: rename to
   `take-ndl-turns-and-resume-lookups` (kebab-case verb, per
   `docs/workflow.md`), keeping #237 and its title updated. The alternative is
   to split into two changes, `take-ndl-turns` (D1–D6, D8–D10 for every client)
   and this one (D7 and the authority records). That gives smaller PRs, but two
   changes edit `locks.py`, `ndl.py` and `authority.py` at once, which workflow
   rule 6 advises against.
2. **N = 3 successful requests per turn, for every client?** Recommended: yes
   (D2). Gate 1's "one ISBN request per turn" becomes this.
3. **An OAI-PMH list in one turn (up to ten pages)?** Recommended: yes, until
   the token's lifetime is known (D1, D6). The alternative is to split the list
   like any other paging, which needs one read-only NDL check of how long a
   `resumptionToken` stays valid. That check needs your OK, since it is an NDL
   request.
4. **The add tick's lock wait:** raise `LOCK_TIMEOUT` from 60 s to 300 s, so a
   tick can outwait one turn of each other client (D6)? Recommended: yes, made
   in whichever of #83 and this change merges second. Recommended order: #83
   first, as the trip deliverable; this change then converts the tick.
5. **Loaders wait out a named wait of any length?** Today they drop the request
   and go on 30 s later, which ignores NDL's `Retry-After`. Recommended: wait it
   out, with the progress line saying until when (D5). The alternative is to cap
   it (e.g. six hours) and end the run like the worker.
6. **Drop the worker's priority?** The owner's direction implies it.
   Recommended: yes, equal turns (D1). The worker's daily run then takes about
   twice as long while a loader runs. The alternative, worker first, contradicts
   "they should alternate".
7. **A per-turn record** (`ndl_turn`, about one row per three requests) rather
   than counters on the run row? Recommended: yes (D9). It shows the alternation
   in production, and it is not the per-request record Gate 1 left out.
8. **Draft an ADR** for "NDL is a shared resource: turns, queue order, shared
   wait"? It outlives this change and binds every future NDL client.
   Recommended: yes, as ADR-012 `Status: Proposed`, written with the plan at
   Gate 3 so that Gate 2 isn't held for it.
