# Design: triage-robustness (stub)

Written at proposal time, as docs/workflow.md asks. On the light path the owner
approves a short design with the proposal; on the full path, step 2 replaces
this file.

## Decided by the evidence

- The lost 新刊 tap is #295's mechanism: a redraw that replaces the pressed
  button between `mousedown` and `mouseup` means WebKit sends no `click`. The
  fix holds the redraw during the press, as cart-tap-race D1–D3 do for `#list`.
  It doesn't rewrite the renderer.
- A decision makes loads already in flight stale when it is tapped, not after it
  is queued. The `deciding` set already keeps the card out of loads that start
  during the write.
- 新刊's first load at launch, or after sign-in, doesn't wait for a sync to end
  `ok`.

## Open questions

1. Share one press guard between `#list` and `#triage-list`, or give 新刊 its
   own copy? Sharing is less code. A copy keeps the cart's tested path as it is.
2. Where 新刊's first load goes: in `route()` once `showView("app")` has run, or
   in `syncPass` after every result while no load has succeeded since 新刊
   was shown (#415's suggestion)? `route()` covers both launch and sign-in
   without tying the load to a pass.
3. How the stack tests learn that a sync pass's redraws and image run are over.
   One way reads existing signals (`#list[aria-busy]`, `#images[data-runs]`).
   The other is a new signal the app sets for the whole of `syncPass`.
4. What `_from_menu` records when the menu is hidden after ☰: the trace used in
   the investigation (each show and hide of `#menu`, with a stack, plus focusout
   and click targets), installed only by the tests.
