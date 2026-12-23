# Design: triage-robustness

Light path. Each decision says why, so the owner can approve or change it. The
evidence is the proposal's: each app bug was reproduced in WebKit on main
26190b71.

## Decisions

### D1. One press guard, shared by 買い物リスト and 新刊

cart-tap-race's guard (its D1–D3) moves out of `app.js` into `press.js`, as
`pressGuard(list)`. It marks a press on the list on `pointerdown`, ends it on
`pointerup`, `pointercancel` or `lostpointercapture` (on `document`), and holds
nothing once a press is 5 s old. While a press is in progress, a redraw is owed
instead: `owe(redraw)` keeps the latest redraw, marks the list `aria-busy`, and
runs it in the task after the release, so the click lands first. Its promise
settles with the redraw's own result.

- `#list` keeps its behaviour: `renderList` and `drawList` ask the guard where
  they asked the module's own state before.
- `#triage-list`: `loadCandidates` checks the guard just before it draws. While
  a press is in progress the draw is owed. It still checks its load's token when
  it runs, so a decision tapped or a clear made meanwhile (D2) stops it.

The alternative was a second copy in `triage.js`. Sharing is less code, and the
cart's stack test still covers its path unchanged.

### D2. A decision invalidates loads in flight when it is tapped

`decide()` bumps `loadToken` before it queues the decision, not after. A load
that read the server or the outbox before the tap then draws nothing. That
includes a draw owed by D1: without this, the owed draw ran while the decision's
IndexedDB write was still on its way, and drew the card again with live buttons.
The `deciding` set still keeps the card out of loads that start during the
write.

### D3. 新刊 loads when the app view comes up on it

In `route()`, once `showView("app")` has run, 新刊 is loaded if it is the panel
shown and `showPendingPanel()` didn't just show it (which loads it itself). That
covers a cached launch (D12 shows 新刊 before the app view, so `showPanel` only
said 「読み込み中…」) and signing in again on 新刊. The sync that follows still
reloads it when it ends `ok`; that is one extra request at launch. The
alternative, loading in `syncPass` after every result until a load succeeds,
ties the first load to a pass that can wait 30 s for the lock.

### D4. The remembered view is kept in `localStorage`

`showPanel` wrote the view with an IndexedDB `put` it didn't await. WebKit runs
one readwrite transaction at a time, across stores, so the put waited behind any
other write (an image run, a snapshot) and was lost if the page closed first.
`localStorage.setItem` is synchronous, so the view is kept as it is shown. The
app already keeps its session there (`auth.js`). Boot reads `localStorage` first
and falls back to the old `prefs` row, so an updated device keeps its view; that
row is then moved into `localStorage` and deleted. The stack tests' device reset
clears both.

### D5. Stack tests wait for a whole sync pass, by an app signal

`syncPass` counts the passes running on `#app`'s `data-passes`, from its start
to the end of its redraws, 新刊's reload and the image run it awaits. The test
helper `_sync_idle` waits until no page holds or waits for the `shop-sync` lock
and `data-passes` is 0. Existing signals were not enough: `#list[aria-busy]`
marks only an owed redraw, and `#images[data-runs]` counts only image runs,
which not every pass starts. This follows `data-runs`, a signal for the stack
tests already in the app.

### D6. Test-only fixes

- `test_owned_result_images` reads the 表紙を保存 run's own last line: the first
  「画像 n / m を保存（残りは次の同期で）」 recorded after the tap, not the line
  as it stands, which a later run may have replaced.
- `_from_menu` traces each show and hide of `#menu` (with a stack), and each
  `focusout` and click, from the moment it opens the menu. If the menu isn't
  shown, or the entry can't be clicked, the failure carries the trace (item 7).

### D7. `--dist load` is decided at verify

As the proposal says. This change leaves `mise.toml` as it is.

## Testing

Assertions go in existing tests where one already builds the world:

- `test_triage_decisions_set_status`: a fourth candidate, decided while a load
  is held between its read and its draw (D2); and the 後で tap pressed while the
  previous decision's reload is held, and released once that reload is due (D1).
- `test_sign_out_keeps_queue`: another page holds the sync lock while the owner
  signs in again on 新刊, and while the app is launched again onto it (D3).
- `test_triage_reopen_rule`: a readwrite transaction held on `images` while the
  会計 board is chosen and the page is left (D4).

Each red check disables only its mechanism.
