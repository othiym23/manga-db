# Design: undo-bar

**Gate (owner, 2026-12-23): approved with all three recommendations:** (1) the
bar stays 8 seconds, held while touched or focused (D2); (2) it sits bottom
left, beside the scan button (D6); (3) no bar after 「同人誌を登録」's "use the
one I already have" (D4).

Light path. Every decision below is a proposal for the gate (#491 holds the
facts).

## Context

undo-bought D1 chose a button in 検索 over a toast, because a toast is gone
before a mistake noticed later, and the shop had no toast. The owner's iPhone
check (#482, 2026-12-23) showed the other half: the mistaken tap happens on the
list, where the card vanishes and nothing undoes it. This change adds the bar
for that moment; 検索's button stays for the later one, so D1's reasoning holds
and only its "no toast" is superseded, for the card path.

What exists to build on:

- The card's 「購入済みにする」 (`app.js`, `#list` click handler) opens
  `openBoughtSheet` (`entry-form.js`); on confirm, `markBought` queues kind
  `bought` and the card leaves the list at once.
- `unmarkBought(row)` (`entry-form.js`, undo-bought D3, D5) takes
  `{個別資料_id, title}`. When the `bought` write still waits and no send is
  under way, it drops the write; else it queues `unbought`. Either way the card
  returns at once.
- No toast or snackbar in the shop. The nearest pattern is `#board-recorded`
  (`app.js` `showRecorded`): a `role="status"` line in the 会計 board, text
  written only when it changes, hidden after `RECORDED_MS` (6 s). It lives in
  another panel, so it can't be reused as is; its pattern is.
- The scan button (`#scan-fab`) is fixed at the bottom right,
  `bottom: calc(var(--fab-gap) + env(safe-area-inset-bottom))`, and `body`
  already reserves `--fab-size + 2 × --fab-gap` plus the inset below the last
  card.

## Decisions

### D1. One fixed bar, `#undo-bar`, built on `#board-recorded`'s pattern

A `<div id="undo-bar" hidden>` in `index.html`, outside the panels: a
`<p role="status">` with the text and a `<button class="unbought">` reusing
label `unmarkBought`. `showUndoBar(row)` / `hideUndoBar()` in `app.js`, beside
`showRecorded`, with one timer.

| Approach                                                 | For                                            | Against                                                          |
| -------------------------------------------------------- | ---------------------------------------------- | ---------------------------------------------------------------- |
| **A. One bar for this case** (recommended)               | small; reuses a pattern the shop already tests | a second "say it, then hide" helper beside `showRecorded`        |
| B. A general toast module                                | ready for later cases                          | no second case yet; a module for one caller                      |
| C. An inline 「買いたいに戻す」 left in the card's place | no timer; nothing floats over the list         | the list's rows change height under the finger; a gap per mistap |

### D2. 8 seconds, paused while focused or touched

The bar hides 8 s after it was shown. The timer stops on `focusin` and
`pointerdown` inside the bar, and restarts for the full 8 s on `focusout` and
`pointerup`/`pointercancel`.

| Approach                         | For                                                                 | Against                                                  |
| -------------------------------- | ------------------------------------------------------------------- | -------------------------------------------------------- |
| 4–5 s (a typical short snackbar) | out of the way soon                                                 | at a crowded booth, eyes go to the seller, not the phone |
| **8 s, paused** (recommended)    | long enough to look back; VoiceOver users can reach it (WCAG 2.2.1) | covers part of the list for 8 s, left of the scan button |
| Until the next action            | never missed                                                        | the bar sits over the list most of the event             |

6 s is `#board-recorded`'s, but that is a notice to read; this one asks for a
tap.

### D3. One bar: the latest mark

A second mark while the bar is shown replaces its row and restarts its timer.
The status text doesn't change, so to be announced again it is cleared and
rewritten on the next frame. The earlier copy is undone in 検索.

| Approach                   | For                    | Against                                                  |
| -------------------------- | ---------------------- | -------------------------------------------------------- |
| **Replace** (recommended)  | one target, one button | the earlier mark loses its bar                           |
| A stack, or 「2 件を戻す」 | undoes both            | which ones? a bulk undo asks for a list, i.e. 検索's job |

### D4. The card path only

`openBoughtSheet(row, { onMarked })`: the card handler passes `onMarked`, which
shows the bar once `markBought` has queued (it returns `true` then, `false` for
a repeat tap or no date). Circle browsing and the entry form pass nothing.

In 検索 the row's own button flips to 「買いたいに戻す」 where the finger is, so
a bar would be a second copy of the same button. The entry form's "use the held
one" leaves the form for the panel it came from; it is a deliberate choice made
after a duplicate warning, not a quick tap, so it is left out (proposal
Non-goals).

### D5. VoiceOver: a polite status, focus left alone

The `<p role="status">` (polite, as every status in the shop) carries
「購入済みにしました」 and a visually hidden 「：」 + the title, so VoiceOver
says which copy; the screen shows only 「購入済みにしました」, which fits the
width left of the scan button on one line ("A label stays on one line"). Focus
is not moved to the bar: that would pull a VoiceOver user off the list. When the
bar's button is tapped, the bar hides, so focus moves to the returned card's
「購入済みにする」 button (else to `#list`), rather than being lost with the
hidden button.

### D6. Position: bottom left, level with the scan button

```css
#undo-bar {
  position: fixed;
  left: max(var(--fab-gap), env(safe-area-inset-left));
  right: calc(
    var(--fab-size) + 2 * var(--fab-gap) + env(safe-area-inset-right)
  );
  bottom: calc(var(--fab-gap) + env(safe-area-inset-bottom));
  min-height: var(--fab-size);
}
```

Level with the scan button and the same height, so the bottom band already
reserved by `body`'s padding holds both, and the last card can still scroll
clear. On a 390 px iPhone the bar is about 300 px wide: text and a 44 px-tall
button fit. Same `z-index` as the scan button.

| Approach                                  | For                          | Against                                              |
| ----------------------------------------- | ---------------------------- | ---------------------------------------------------- |
| **Left of the scan button** (recommended) | covers nothing new; one band | narrower                                             |
| Full width, above the scan button         | room for the title           | covers one more card row, and a second band to clear |
| Full width, over the scan button          | widest                       | hides 「スキャン」 for 8 s                           |

When the scan button is hidden (a text field has focus) the bar keeps its place:
the gap is harmless and the bar doesn't jump.

### D7. When it hides

On its button's tap, on the timer, and in `showPanel` when another view is shown
(scan, 検索, the entry form, 会計): the card it would bring back is no longer in
view. A preset change or a sync refresh leaves it: the undo still works and the
card comes back in whichever preset lists it.

### D8. Labels for #423

New: `undoBar.done` 「購入済みにしました」 / "Marked bought". Reused:
`unmarkBought` 「買いたいに戻す」 / "Back to Want". 購入済み is the glossary's
`status.purchased`.

## Risks / Trade-offs

- [The bar covers the bottom-left of the list for 8 s] → it sits in the band
  `body` already keeps free below the last card; scrolling reaches anything
  under it.
- [Tapping the bar while the `bought` write is being sent] → undo-bought D5: the
  lock is not granted, so `unbought` is queued after it; the end state is the
  same.
- [A second mark replaces the first's bar, and the first was the mistake] → 検索
  still offers 「買いたいに戻す」 for it.
- [The timer pauses for a finger resting on the bar and never restarts if
  `pointerup` is missed] → `pointercancel` restarts it too, and the next mark or
  a panel change hides it.

## Migration Plan

None: client only. `deploy:sync` ships it; rollback is the previous shop.
