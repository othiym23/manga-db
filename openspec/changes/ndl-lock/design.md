# Design: ndl-lock (stub)

Stub written at Gate 1 (`docs/workflow.md`, step 1). Step 2 replaces it with the
brainstormed design.

## Decided

- Coordinate through one shared Postgres advisory lock, released when its
  connection closes (owner, #216).
- The worker holds it for the whole of its NDL traffic; the loaders wait between
  units, never inside one, with one INFO line and the wait on the progress line.
- Request spacing stays at 30 seconds.

## Proposed at Gate 1 (proposal.md, "Recommendations")

- The lock's name is `ndl`; `load:authority`'s run lock (#193) stays separate.
- The loader yields to the worker. The worker queues for the lock and doesn't
  poll it, so a loader that frees and retakes it between units cannot starve the
  worker.
- No maximum wait for loaders; one hour for the worker, then it skips the day's
  run with a report line.

## Questions for step 2

- **Re-entry in shared code.** The worker runs the same ISBN lookup as
  `load:isbn` while it holds the lock for its whole run. Session advisory locks
  stack, so a per-search take and release inside the worker's hold leaves the
  outer hold in place. Rely on that, or pass the lookup a "lock already held"
  flag?
- **How the worker queues.** A blocking take with `lock_timeout` set to one hour
  is one way; check that Postgres refuses a non-waiting take while a waiter is
  queued, and pin it in a test.
- **How a loader waits.** Poll with a non-waiting take (say every 30 seconds),
  so that Ctrl-C is handled between polls, or block with a timer thread printing
  progress?
- **Unit noun on the progress line.** "people" for `load:authority`, "volumes"
  for `load:isbn`.
- **A test that `discovery_worker` may call the advisory lock functions** on the
  `supabase/postgres` image.
