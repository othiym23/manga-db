# Proposal: triage-robustness

Change issue: #453 (with #415). Path: **light path** (docs/workflow.md § "The
light path"). The owner approved the proposal, the spec deltas, a short
`design.md` and `tasks.md` together on 2026-12-22, with no `plan.md`. The app
fixes are small mechanisms in `triage.js` and `app.js`, of the kind
cart-tap-race (#437) fixed with a light path.

## The owner's answers (2026-12-22)

- **The menu race** (item 7, `test_publisher_variants_listed`): the diagnostic
  check is enough. If it recurs, an issue is filed.
- **The remembered view** (item 4): fix the test, and also make the app finish
  saving which view was shown when it is closed straight away. This adds a
  modified requirement in `client/shopping-pwa`.

## Why

新刊 can lose a decision tap, can draw a decided card again, and can stay at
「読み込み中…」 after launch. Each was reproduced on main (26190b71) with a
focused WebKit stack test. Some of the stack suite's order-driven failures
(#453) come from these app bugs. The rest are races in the tests themselves.

### App bugs (a person can meet them)

1. **A decision tap that spans a 新刊 redraw is lost.** `draw()` replaces every
   card. When a 新刊 reload redraws the list between a press on 「後で」 and its
   release, WebKit sends `mousedown` and `mouseup` but **no `click`**. No
   decision is queued and the card stays. Reproduced: the reload's
   `discovery_candidates` request was held until the press was down, then let
   go. The page logged `mousedown`, `mouseup` and no `click`, and the card was
   still there 5 s later. The control, with the redraw before the press, passed.
   It is the #295 mechanism, which `triage.js` has no guard against. This is
   CI's `test_triage_decisions_set_status:3592` failure (card 72 still there
   after 見送り, twice on run 51175459327). Each decision's own sync
   reloads 新刊, and that reload lands on the next tap. As with #295, a mouse or
   trackpad can hit it. A finger on the iPhone may not, because iOS dispatches
   the tap's mouse events together. That is from documentation, not checked on
   the device.
2. **A load already on its way draws a decided card again.** `decide()`
   invalidates loads in flight (`loadToken += 1`) only after the decision is
   queued. A load that read the outbox before the tap, and reaches its draw
   while the decision's IndexedDB write waits, draws the card again with live
   buttons. Reproduced by holding the load's `統制語` read across the tap: the
   card was drawn again after the tap and stayed until the decision's own sync
   reloaded 新刊. The window is a few milliseconds in normal use. If that sync
   ends `busy` or `offline`, nothing reloads, the card stays, and a second tap
   would queue a second decision.
3. **#415: launched onto 新刊, the list waits for a sync that ends `ok`.** With
   a cached list (D12), boot shows 新刊 before the app view is up, so
   `showPanel` only says 「読み込み中…」. The first load is then left to the
   launch sync's `ok` ending. Reproduced: another page held the sync lock, the
   app was launched onto 新刊, and the pass ended `busy` after 30 s. 新刊 still
   said 「読み込み中…」 and listed nothing. Signing in again while 新刊 is shown
   takes the same path. The offline half of #415's comment did **not**
   reproduce: launched offline onto 新刊 with a cached list, `route()` takes its
   offline branch and 新刊 shows the offline text. The remaining offline case is
   a session that checks as `app` before the network drops. Bug 3's fix covers
   it.

### Test-only races (#453), found from the code and CI logs

4. **Navigation before an IndexedDB write commits**
   (`test_triage_reopen_rule:3297`). The remembered view is a `put` that is not
   awaited. WebKit runs one readwrite transaction at a time, across stores, so
   the put waits behind any other write, such as an image run or the snapshot's.
   The test leaves for `about:blank` straight after the tap. Reproduced: with a
   readwrite transaction held on the `images` store, the view chosen last was
   lost and the app reopened on 新刊. The page showed what CI's failure
   showed: 「新刊 (0)」 and 「候補はもうありません」. Without the hold, it
   reopened on the list. For a person this means closing the app within that
   write and reopening on the previous view. The owner asked for the app to
   finish saving it (2026-12-22), so this is fixed in the app too, and the test
   pins it.
5. **`_sync_idle` doesn't mean the app is idle.** It waits only for the
   `shop-sync` Web Lock. But `syncPass` redraws the list, reloads 新刊 and runs
   the image run after `syncNow` lets the lock go. An image run that saved
   anything redraws again. So a redraw can still land after `_sync_idle`
   returns:
   - `test_cart_tap_spans_redraw:2248` ("the redraw was not held"): a redraw
     whose reads ran before the hold was installed writes the list before the
     press. The cart guard is not at fault: no press was in progress.
   - `test_want_list_order` (a heading position off by about 700 px): it scrolls
     and then measures in two evaluations, and a redraw falls between them. This
     is likely but not pinned. The CI log has the positions, not the cause.
6. **Image runs one after another** (`test_owned_result_images:6049`, `(0, 1)`).
   `imagesRun` stops two runs in one page from overlapping. But the `online`
   sync from the test's step 2 can start a second run after the
   表紙を保存 run. That run's owned pass finds only G2's cover missing and sets
   「画像 0 / 1 を保存（残りは次の同期で）」. The test reads the line after that
   run, so the values are exactly CI's `(0, 1)`. The app is right: one is left.
   The test has to wait for its own run's line.

### Not found

7. **The menu closing after ☰ opens** (`test_publisher_variants_listed:8269`,
   `#send` not visible for 30 s, run 51175459327 attempt 1). I traced every
   `#menu`/`#menu-sync` show and hide, with stacks, plus each focusout and
   click. I ran it alone, and twice in CI's replayed order on one stack
   (order-run1-gw1, the 43 tests up to it). All passed. The traces showed ☰
   open the menu and the 同期 click close it, and nothing in between. The CI log
   can't tell "never opened" from "opened, then closed". Neither of the menu's
   closers (a focusout to an outside element, a click outside) has a cause I
   could find. This change only makes the failure say which it was (Impact). The
   owner accepted that (2026-12-22): if it recurs, an issue is filed.

## What Changes

- **"A candidate can be kept or dismissed", modified.** A decision tap SHALL
  count when a reload's redraw falls between its press and its release. A load
  that read the server before a decision SHALL NOT draw that candidate again.
  Two scenarios are added.
- **"新刊 needs the network", modified.** When the app view comes up on 新刊, at
  launch or after signing in, 新刊 SHALL load then, whatever the sync ends in.
  Two scenarios are added.
- **"The app reopens on 新刊 when it was shown last"** (`client/shopping-pwa`),
  modified. The view SHALL be remembered as it is shown, not queued behind the
  device's other writes. One scenario is added: "Closed straight after choosing
  a view".
- **App code** (`app/shop/triage.js`, `app/shop/app.js`, `app/shop/sw.js`
  VERSION). The mechanisms are for design.md: the cart's press guard extended to
  `#triage-list`, or shared by both lists; loads in flight invalidated when a
  decision is tapped; 新刊 loaded in `route()` when the app view comes up on it;
  and the remembered view kept where a write can't queue behind others.
- **Tests.** The probes above become the scenarios' tests. Item 4 is now an app
  fix, pinned by its test. The test-only races (5–6) get waits on what each test
  depends on:
  - its own image run's line;
  - a helper that waits until a sync pass's redraws and image run have ended,
    not only the lock.

  Whether that helper needs an app signal is for design.md: the list already
  sets `aria-busy` for an owed redraw, and `#images` counts finished runs in
  `data-runs`. `_from_menu` asserts that the menu is shown before choosing in
  it, and on failure records what closed it. That makes item 7 diagnosable the
  next time it happens.

- **`check:stack` and `--dist load`.** I can't say yet that it can return. This
  change removes the order-driven causes found (1, 4, 5, 6). Item 7 is
  unexplained, and main's own stack runs failed about 7 times in 55 before #452.
  The verify step decides it:
  - run the stack workflow with `-n 2 --dist load` 6 times on the branch,
    against 4 failures in 4 runs before;
  - run the two replayed orders from run 51185802953 twice each;
  - switch back to `--dist load` (144 s locally, against 243 s with `loadfile`)
    only if every run passes;
  - otherwise try `--dist loadgroup` with the shop file in two contiguous
    halves, and leave `loadfile` if that fails too.

  Whichever results, CLAUDE.md and `mise.toml` say why.

## Non-goals

- Keeping cards' DOM identity across redraws, so that no redraw replaces a
  button at all. That is the root fix that cart-tap-race also left out (renderer
  rewrite).
- The menu race's cause (item 7), unless the diagnostics catch it. It would get
  its own issue then.
- Other known flakes not in #453: #441 `test_checkout_remove_line`,
  `test_names_break_between_parts`'s typing race, and #295's remaining two.
- Running tests in parallel on one stack. Every shop test clears the shared
  `買物試験…` world.

## Impact

- Specs: `client/triage-page` (two requirements modified) and
  `client/shopping-pwa` (one requirement modified).
- Code: `app/shop/triage.js`, `app/shop/app.js`, `app/shop/sw.js` (VERSION).
- Tests: `tests/deploy/test_shop_stack.py`:
  - new tests for the four scenarios;
  - fixes to `test_triage_reopen_rule`, `test_cart_tap_spans_redraw`,
    `test_want_list_order` and `test_owned_result_images`;
  - `_sync_idle`'s replacement and `_from_menu`'s check.
- Possibly `mise.toml` (`check:stack`'s `--dist`) and CLAUDE.md's check:stack
  line.
- ADRs: none affected. ADR-003 (the app's architecture) is unchanged.
- Domain docs: none. No new Japanese identifiers.
- No schema change and no NDL request. Deploying needs only the usual
  `deploy:sync`.
- Closes #415 and #453.
