# Proposal: offline-retry

Change issue: #425. Light path (docs/workflow.md): the owner asked for the
reproduction and the fix on 2026-12-22, and that request stands in for Gate 1;
this proposal, its spec delta, `design.md` and `tasks.md` go to the owner
together.

## Why

On the iPhone, 漫画女神 shows オフライン while the phone is online, and it stays
until the owner pulls the list down. Switching apps doesn't always clear it
(#425, deployed main, 2026-12-21). PostgREST on euterpe was not restarted or
killed.

The cause is in the app. A pass that gets no answer ends `offline` (`sync.js`
`pass()`), and so does a launch whose assurance check gets no answer (`auth.js`
`assuranceView()`). Nothing retries either: the next pass comes only from the
`online` event, a return to the foreground, the pull-down, 同期 or a write. iOS
sends no `online` event when it never thought the network was down, and on a
wake Tailscale is often still reconnecting when the first requests go out. The
pull-down comes later, once the tunnel is up, which is why it clears.

A stack test reproduces it in WebKit: with the first API requests failing and
then succeeding, オフライン stays up after a launch, after a return to the
foreground, and after a launch that found no network.

## What Changes

- **A new requirement in `client/shopping-pwa`: "A sync that ends offline is
  retried".** While the app view is shown, the page is visible and the browser
  reports itself online, a sync that ended offline, or a launch that found no
  network, is retried after 2, 5, 15 and 30 seconds. After the last one the app
  waits for the usual triggers. Retries stop when the page is hidden or the app
  leaves its signed-in view. A retry that reaches the server clears オフライン
  and reloads the list and 新刊, as any sync does.
- **App code:** one retry timer in `app/shop/app.js`, beside the 30 s repeat
  (`scheduleRepeat`), with a rule for which of the two is armed (design D3). The
  delays live in `app/shop/sync.js`.

## Not in this change

- The 30 s of refresh retries supabase-js makes when a launch finds an expired
  access token and no network: the app shows 読み込み中… for up to 30 s before
  オフライン. That is supabase-js's own behaviour; this change only retries
  after it ends.
- #415 (新刊 left blank after a pass that doesn't end ok): a retry that ends ok
  reloads 新刊, so the common case is helped, but #415 stays its own issue.

## Impact

- Specs: `client/shopping-pwa` (one requirement added).
- Code: `app/shop/app.js`, `app/shop/sync.js`, `app/shop/sw.js` (VERSION).
- Tests: one stack test in `tests/deploy/test_shop_stack.py`; one bun unit test
  in `tests/app/`.
- No schema change, no NDL request, no deploy step beyond the usual
  `deploy:sync`.
