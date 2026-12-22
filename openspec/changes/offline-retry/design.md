# Design: offline-retry

Light path. Each decision says why, so the owner can approve or change it.

## Decisions

### D1. Retry on a timer, only while it can help

A pass that ends `offline`, or a launch that takes `route()`'s offline branch,
arms one retry timer. It is armed only while the app view is shown and the page
is visible; when it fires it checks both again. Hiding the page (the
`visibilitychange` handler), signing out and any other way out of the app view
(`showView`) clear it.

The timer runs `sync({ retry: true })`, the same pass as the other triggers
(`retry` only moves the backoff on, D2), with no feedback strip: the owner
didn't ask for it (requirement "Pull down to sync": syncs the app starts show no
indicator).

### D2. Backoff 2, 5, 15, 30 s, then stop

Tailscale on iOS is usually back within a few seconds of a wake, so the first
retry comes soon; the later ones cover a slow reconnect without polling a dead
network for long. After the fourth the app waits for the usual triggers
(foreground, `online`, pull-down, 同期, a write, the 30 s repeat), each of which
runs a pass that, if it ends offline, starts the backoff again from 2 s.

The step goes on only for the retry's own pass. Any other pass that ends offline
starts again from the first delay, since it is a new attempt the owner or the
browser asked for.

When the timer fires while `navigator.onLine` is false, the retry waits: it
sends nothing and sets the same delay again, so no step is used up while the
browser says there is no network, and its `online` event starts a pass when
there is. The timer set again costs no request; it also covers a browser that
reads online again without sending `online`. `navigator.onLine` is still never
taken as proof of a network (sync.js's probe decides that); only its `false` is
trusted, as `assuranceView()` already does.

The delays are `RETRY_DELAYS_MS` in `sync.js`, read through `retryDelay(step)`,
which returns null past the last; the stack test pins the delays and the stop.

### D3. One timer at a time with the 30 s repeat

`scheduleRepeat` (shop-adds-polish D6) re-arms a sync every 30 s while an add
waits for the worker, also after a pass that ended offline. Two timers would run
two passes for one purpose. The rule, applied where each pass ends (`syncPass`):

- the pass ended `offline`, or `busy` (another page held the lock, so this one
  learnt nothing) while オフライン shows, and a retry delay is left: the retry
  timer is armed and the repeat is cleared;
- otherwise (ok, refused, auth, busy while online, a thrown pass, or the retries
  used up): the retry timer is cleared and `scheduleRepeat` decides as before.
  `scheduleRepeat` also sets nothing while a retry is armed.

The repeat's requirement is modified to say so: while an add waits, a sync comes
at most 30 s apart, sooner while retries run. Its scenario "Nothing waits,
nothing repeats" now starts from a sync that reached the server, since after an
offline one the retries do send requests.

### D4. A retry that reaches the server is an ordinary `ok` pass

It clears オフライン, stores the sync time, redraws the list and reloads 新刊
when it is shown, as `syncPass` already does. A `refused` pass now also hides
オフライン: the server answered, so the app is not offline.

## Testing

One stack test (WebKit) aborts every `/rest/v1` and `/auth/v1` request for a
while, with no `online` event, as on the phone. The page's timers run on
Playwright's clock (`page.clock`), advanced in steps, so the delays cost no test
time:

- a reload whose first pass and first retry fail, then the network returns:
  オフライン clears with no tap and a status changed on the server shows;
- a `visibilitychange` whose pass fails; hidden for a minute, no request is
  sent; shown again, its pass fails, then the network returns: オフライン
  clears;
- with every request failing: one pass, then a probe after each of 2, 5, 15 and
  30 s, then none for a minute;
- a reload with `navigator.onLine` false (`route()`'s offline branch), held for
  a minute, which then reads true with no `online` event: オフライン clears.

`visibilityState` and `navigator.onLine` are overridden in the page for the
second and fourth cases; WebKit under Playwright has no way to hide a page or
flip `onLine` without the `online` event.
