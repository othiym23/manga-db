# Design: offline-retry

Light path. Each decision says why, so the owner can approve or change it.

## Decisions

### D1. Retry on a timer, only while it can help

A pass that ends `offline`, or a launch that takes `route()`'s offline branch,
arms one retry timer. It is armed only while the app view is shown and the page
is visible; when it fires it checks both again. Hiding the page (the
`visibilitychange` handler), signing out and any other way out of the app view
(`showView`) clear it.

The timer runs a plain `sync()`, the same pass as the other triggers, with no
feedback strip: the owner didn't ask for it (requirement "Pull down to sync":
syncs the app starts show no indicator).

### D2. Backoff 2, 5, 15, 30 s, then stop

Tailscale on iOS is usually back within a few seconds of a wake, so the first
retry comes soon; the later ones cover a slow reconnect without polling a dead
network for long. After the fourth the app waits for the usual triggers
(foreground, `online`, pull-down, 同期, a write), each of which runs a pass
that, if it ends offline, starts the backoff again from 2 s.

The step goes on only for the retry's own pass. Any other pass that ends offline
starts again from the first delay, since it is a new attempt the owner or the
browser asked for.

When the timer fires while `navigator.onLine` is false, it sends nothing and
moves to the next delay: the browser says there is no network, and its `online`
event will start a pass when there is. `navigator.onLine` is still never taken
as proof of a network (sync.js's probe decides that); only its `false` is
trusted, as `assuranceView()` already does.

The delays are `RETRY_DELAYS_MS` in `sync.js`, read through `retryDelay(step)`,
which returns null past the last; a bun test pins them.

### D3. One timer at a time with the 30 s repeat

`scheduleRepeat` (shop-adds-polish D6) re-arms a sync every 30 s while an add
waits for the worker, also after a pass that ended offline. Two timers would run
two passes for one purpose. The rule, applied where each pass ends (`syncPass`):

- the pass ended `offline` and a retry delay is left: the retry timer is armed
  and the repeat is cleared;
- otherwise (ok, refused, auth, busy, a thrown pass, or the retries used up):
  the retry timer is cleared and `scheduleRepeat` decides as before.

So the repeat's own requirement is unchanged: while an add waits, a sync comes
at most 30 s apart, sooner while retries run.

### D4. A retry that reaches the server is an ordinary `ok` pass

It clears オフライン, stores the sync time, redraws the list and reloads 新刊
when it is shown, as `syncPass` already does. Nothing new is needed for it.

## Testing

One stack test (WebKit) aborts every `/rest/v1` and `/auth/v1` request for a
while, with `navigator.onLine` true and no `online` event, as on the phone:

- a reload whose first pass and first retry fail, then the network returns:
  オフライン clears with no tap and a status changed on the server shows;
- a `visibilitychange` whose pass fails; hidden for 3 s, no request is sent;
  shown again, its pass fails, then the network returns: オフライン clears;
- a reload with `navigator.onLine` false (`route()`'s offline branch), which
  then reads true with no `online` event: オフライン clears.

`visibilityState` and `navigator.onLine` are overridden in the page for the
second and third cases; WebKit under Playwright has no way to hide a page or
flip `onLine` without the `online` event.
