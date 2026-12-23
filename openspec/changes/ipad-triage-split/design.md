# Design (for Gate 2): ipad-triage-split

Gate 1 was approved on 2026-12-23. This design is written from the Gate 1
answers below and the spec delta, against main 628a8eb, and from Claude Design's
updated boards on the audit canvas: "iPad-Split" (a candidate chosen),
"iPad-Split-Kept" (a kept add chosen) and "iPad-Split-Dark", all at 1180 × 820.
The older "Triage-iPad" boards predate triage-layout and are superseded. Each
decision says why, and the choices that are mine are marked "(my call)". The
owner's questions are under "Questions for the owner (Gate 2)".

## Intent

At a table with the iPad held landscape, the owner works through 新刊: picks an
item from a long list, sees it at a size worth reading, and decides it. Then the
next one comes up without hunting for it. The phone layout stays as it is.
Success means the owner can clear a batch of candidates by tap or keyboard
without losing their place, through syncs, rotations and relaunches.

**Anti-goals:** a second list that drifts from the phone's grouping, sorting or
folding; a keyboard the owner has to use; any change to what a decision does.

## Context

What the code holds today (main 628a8eb):

- **One form of a candidate.** `triage.js` clones `#candidate-card` for every
  candidate, with its four buttons. One delegated click handler on
  `#triage-list` calls `decide(card, action)`. Folds draw their cards when first
  opened (`drawFoldCards`). `draw()` replaces every group on each load, then
  reopens and redraws the folds that were open.
- **The press guard** (`press.js`) owes a list redraw while a press is in
  progress on `#triage-list`. `decide()` bumps `loadToken` before it queues, so
  a load in flight draws nothing (triage-robustness D1, D2).
- **要確認's items** are `<li>`s drawn by `adds.js`. Kept adds come from
  `renderAdds`, keyed by `data-op-id`; unlinked names come from
  `renderVariants`, keyed by `data-variant-id`. `renderOwnerLists()` in `app.js`
  redraws them. Every action on them goes through **delegated handlers on
  `#view-triage`**, keyed by data attributes. 本から作成, 版に追加
  and 「出版社を選ぶ」 for a name open the `#settle-add` `<dialog>`, and
  取り下げる and 別の著作 ask through `window.confirm`. The cards themselves
  hold buttons only, with no text field.
- **Layout:** `body` is capped at 40rem. The header is sticky at the top of the
  document, and its height is measured into `--header-height`. 新刊's section
  headings stick at that offset, and the group headings stick under them. The
  scan button is already hidden on 新刊.
- **Pull to sync** listens on `document` and is allowed only while the
  document's `scrollTop` is 0 (`pullAllowed`).
- **The remembered view** is in `localStorage` as `shop.view` (triage-robustness
  D4).
- **The stack tests** use one context factory, `_shop_context`, which sets no
  viewport, so they run at Playwright's default 1280 × 720. Twelve tests restore
  1280 × 720 after setting a phone width.

## Constraints

- **Browser floor: Safari 16.7,** the last Safari for the device, which runs
  iPadOS up to 16.7.x. The owner hasn't confirmed their exact version. Owner's
  device: 12.9″ iPad Pro, 1st gen; iPadOS 16. That model stops at iPadOS 16, so
  every CSS and JS feature the design uses must work in Safari 16.7 (see "The
  Safari 16.7 floor").
- **Width, not orientation:** 1100 CSS px. Landscape is 1366 px on the owner's
  iPad and portrait 1024 px.
- **No new data and no schema change.** The pane shows only what
  `discovery_candidates` and the synced adds already carry.

## Gate 1 answers (owner, 2026-12-23)

The owner took every recommendation in the consolidated list, which merged
Claude Code's questions with two rounds from Claude Design. The hardware
keyboard was answered before Gate 1 (proposal § "The owner's answer").

1. **The split threshold: 1100 CSS px, by window width,** so every landscape
   iPad splits (mini 1133, 11″ 1180–1194, 13″ 1366) and every portrait one stays
   one column. 1000 px would have split a 12.9″ iPad Pro held portrait (1024
   px). The owner's 12.9″ iPad Pro is 1366 px landscape and 1024 portrait.
2. **The list rows:** compact, with no buttons; folds open in place.
3. **The detail pane:** a large cover, every field, and the four actions at its
   foot. When 新刊 opens, the first item is chosen. An empty list shows
   「候補はもうありません」.
4. **Closed folds:** a closed fold is one item in the order. Choosing it, moving
   onto it with ↓, or landing on it after a decision opens it and chooses its
   first candidate. Each case has a scenario.
5. **要確認 items** (unlinked names, kept adds) are selectable like candidates.
   The pane shows the card `adds.js` draws today. 追加した資料 stays as rows.
6. **After a decision,** the next item is chosen, or the one before if it was
   the last. The same rule applies after linking a name or withdrawing a kept
   add from the pane.
7. **The remembered choice** is kept by the item's id (a copy's, an add's or a
   name's) in `localStorage`. If that item is gone, the next is chosen. A sync
   keeps the choice and the scroll position.
8. **Turned to one column with an item chosen,** there is no pane, so the chosen
   card is scrolled into view, and the column otherwise works as today. Turning
   back restores the split with the same choice.
9. **No rule that other views keep their layout** at any width: it would block
   会計's two columns later. The scenario pinning today's one-column views
   stays.
10. **What the owner already owns of the work** (「1–5巻 所蔵」) is a non-goal
    here; see #477.
11. **The full path:** design and plan gates.

## Approaches

**A. One list, two looks; the pane drawn from the same data (recommended).** The
list keeps today's DOM: the same `<article>` cards, folds and 要確認
`<li>`s. At 1100 px a media query lays `#view-triage` out as two columns and
restyles each card as a compact row, with its buttons `display: none`. A new
pane beside the list shows the chosen item, drawn from the row data `triage.js`
already keeps (`cardRows`), or from a fresh `adds.js` card. Turning the iPad is
a CSS change plus one `matchMedia` listener that fills the pane and scrolls the
chosen item into view. Nothing is redrawn, so the folds, scroll and press state
all survive.

- For: one grouping, sorting and folding path (the anti-goal); rotation costs
  nothing; every existing test of the list still exercises the same DOM.
- Against: the list carries hidden buttons in the split, and 要確認's items
  appear twice in the DOM (the compact row in the list, the card in the pane),
  so a split test must scope its locators to the pane.

**B. Two renderers: rows in the split, cards below it.** `draw()` picks
`#candidate-row` or `#candidate-card` by width, and `renderOwnerLists()` picks a
row or card form, so a width change redraws both lists.

- For: a lean DOM with no hidden buttons.
- Against: a rotation redraws the list (scroll, open folds and an owed press all
  need saving and restoring). Every row change must be made twice, and the phone
  and split forms drift.

**C. A separate split view.** A new panel and module that reuses `candidates.js`
for order and folds, but draws its own list and pane.

- For: no risk to the phone layout's code.
- Against: two lists to keep in step: sections, sticky headings, the sort menu,
  folds, 要確認, and the press and token guards. It is the drift the anti-goal
  names, and the spec requires the split to hold the same structure.

**Recommendation: A** (my call, for Gate 2 review). B's only gain is a tidier
DOM, and it pays for it on every rotation and every later change. C duplicates
the parts that took triage-layout and triage-robustness to get right.

## Decisions

### D1. Layout: a header across both panes, and two panes that scroll alone

```text
┌──────────────────────────────────────────────────────────────────┐
│ 新刊 48                                                       ☰ │  header (app's)
├────────────────────────┬─────────────────────────────────────────┤
│ 要確認 2               │  ┌──────┐  放課後のアストロラーベ 3  [mark] │
│  未登録の出版社名 かくう…│  │cover │  架空書房 · 見本コミックス       │
│ ▸追加した資料 3        │  │      │  発売日 1月17日                 │
│ 候補 46      並べ替え⌄ │  └──────┘  9784999990016                │
│ 架空書房 › 見本コミックス│  判断すると次の候補が選ばれます。         │
│ ▌[c] 放課後の… 3  [m]  │                                         │
│  [c] ひだまり… 5  [m]  │                                         │
│  [c] 灯の国の姫 1–41巻 ›│ ─────────────────────────────────────── │
│  …                     │ [買いたい] [後で] [調べる] [見送り]       │
└────────────────────────┴─────────────────────────────────────────┘
```

- **The header spans both panes** (my call). It is the app's header
  (shop-native-chrome), with ☰ and the view's name and count, as the
  "iPad-Split" board draws it. Splitting the header would mean a second ☰ or a
  header that changes shape by view.
- **Below the header,** `#view-triage` becomes a two-column grid:
  - the list pane, `#triage-list-pane`, a new wrapper around today's children,
    about a third of the width, with `minmax()` floors so English labels fit;
  - the detail pane, `#triage-detail`, which is new.

  Each is `calc(100dvh - var(--header-height))` tall and scrolls on its own
  (`overflow-y: auto; overscroll-behavior: contain`). The document itself no
  longer scrolls in the split.

- **Wider than 40rem:** in the split, `body`'s 40rem cap and the scan button's
  bottom padding are lifted for 新刊 only. `showPanel` sets
  `document.documentElement.dataset.panel` to the panel's name (one line in
  `app.js`), and the CSS reads `html[data-panel="triage"]` inside the media
  query. Other views keep their column. The attribute was chosen over `:has()`
  because it is explicit and testable (my call; `:has()` would also work in
  Safari 16).
- **Sticky offsets:** inside the list pane, a sticky element sticks to the
  pane's top, not the viewport's. So in the split,
  `.triage-section > .section-head` takes `top: 0`, and `#triage-list h2` takes
  `top: var(--section-head-height)`. Today's `--header-height` offsets stay for
  one column.
- **Pull to sync:** in the split, `pullAllowed` reads the list pane's
  `scrollTop`, and a pull must start inside the list pane. A drag in the detail
  pane never syncs: its kept-add cards can be taller than the pane. Without
  this, the document's `scrollTop` would always read 0 in the split, and any
  downward drag mid-list would sync. The pull strip stays under the header,
  across both panes.
- **The pane:** a scrolling body plus an action bar fixed at its foot, as the
  board draws it, padded by `env(safe-area-inset-bottom)`. For a 要確認 item the
  pane holds that item's card alone, which has its own buttons, and no bar
  ("iPad-Split-Kept").

### D2. The compact row is the card, restyled

Inside the media query, a candidate card is drawn as a row:

- a small cover, the title with its 巻次, a sub-line and the mark;
- the edition when it isn't 単行本, and the short date (see question 2);
- `.actions`, `.imprint` and `.isbn` hidden.

A closed fold's summary is already a row: its title, 巻次 range, count, mark and
a chevron. A 要確認 `<li>` shows only its band and its name or title and ISBN,
with its other children hidden. The chosen row carries `aria-current` and a
tinted background, as on the board. The tint is a plain colour in a new
variable, `--chosen` (about `#e3f5fd` light and `#1f3440` dark, set beside the
theme's other colours), with a 3 px `--primary` bar at the row's start. It uses
no `color-mix()`, which arrived in Safari 16.2, so it looks right on any 16.x.
Rows stay at least 44 px tall (`client/app-design`). A candidate's row and a
fold's summary are as tall as the 51 px thumbnail with their padding and
borders, whether a cover is drawn or not, so a cover that arrives late or
empties (a placeholder) never moves the rows below it (D3, as built in Task 3).
追加した資料's rows are unchanged and can't be chosen.

A tap on a row (anywhere on the card or `<li>`) chooses it. Its hidden buttons
can't be hit. In one column a tap on a card's body does nothing new, and its
buttons work as today (my call).

### D3. The choice: one key, read from the DOM's order

- **The key** is a string: `copy:<個別資料_id>` for a candidate, `add:<op_id>`
  for a kept add, `name:<variant id>` for an unlinked name. A fold is never the
  choice: choosing a fold chooses its first candidate.
- **The order** is read from the DOM when needed, never kept separately:
  `#variants > li`, then `#kept > li`, then, in `#triage-list`, each card not
  inside a closed fold and each closed fold, in document order. That is
  automatically the drawn order (sections, groups, sort, open folds). A closed
  fold is one item; landing on it opens it (`drawFoldCards`, `open = true`) and
  chooses its first card.
- **Choosing** sets the key and its index, marks the row, draws the pane, and
  writes `localStorage["shop.triageChoice"] = JSON.stringify({ key, index })` in
  a `try`, as `shop.view` is written. No IndexedDB write (#456).
- **After any redraw** (`draw()` in `triage.js`, `renderOwnerLists()` in
  `app.js`, a sort choice, a fold opened), `reconcileChoice()` runs:
  - **The key is still drawn:** re-mark it. The pane is not redrawn for a
    candidate, whose fields don't change. For a 要確認 item it is redrawn,
    because its state may now read 送信待ち (see D5 for presses).
  - **The key is in a closed fold:** what happens depends on the redraw.
    - **Restoring a remembered choice** (the first resolve after 新刊 is shown,
      which includes a reload or a relaunch, while folds start closed): open
      that fold and choose the card.
    - **Any later redraw** (a sync, a load, a sort choice): leave the fold as it
      is. A fold the owner closed stays closed, and the choice inside it is
      kept, as below.

    `reconcileChoice({ restoring })` takes the flag. Only the resolve that ends
    the "until both lists have drawn" wait passes `restoring: true`.

  - **The key is gone:** choose the item at the old index, clamped to the last.
    That one rule covers "the next after a decision", "the one before when it
    was the last", "decided elsewhere" and "nothing left".
- **Until both lists have drawn** since 新刊 was shown (the 要確認 lists and the
  candidates, or the candidates' offline or error ending), the remembered key is
  held, not resolved. Otherwise a 要確認 redraw landing first would replace a
  remembered candidate with item 0. Meanwhile the pane shows
  「読み込み中…」.
- **Nothing remembered** (a first launch): item 0. **Nothing listed:** the pane
  says 「候補はもうありません」.
- **Closing a fold that holds the choice** keeps the choice, and the pane keeps
  showing it. ↑ and ↓ then move from the fold's place (my call). The fold is not
  reopened until the owner opens it, or the choice is restored after 新刊
  is next shown.
- **The list's place:** before a redraw, the chosen row's offset within the list
  pane is read; after it, the pane's `scrollTop` is set so the row is back at
  that offset. Safari 16.7 has no CSS scroll anchoring, so it is done by hand.
  Current WebKit does anchor (found in the stack run, where it moved the list a
  second time), so the list pane sets `overflow-anchor: none`: Safari 16.7 drops
  the declaration it doesn't know, and on a newer browser the hand-made restore
  is still the only adjustment. A candidate inserted above therefore moves
  neither the choice nor the row on screen. When the chosen row is gone,
  `scrollTop` is left as it was.
- **Where it lives:** in `triage.js`, which owns the list, the pane and the
  keys. `app.js`'s `renderOwnerLists()` gives it a map from key to a function
  drawing a fresh card (`renderAdds([add])[0]`, `renderVariants([v])[0]`), then
  calls `reconcileChoice()`.

### D4. The pane

- **A candidate:** a new template, `#candidate-detail`, filled from the row the
  list card was drawn from. It shows:
  - the large cover (the same `addImages` path: the stored 書影, else Amazon's
    for a 978 ISBN, so no new request);
  - the title with its 巻次, kept together (`titleWithVolume`);
  - the edition when it isn't 単行本;
  - 出版社 · シリーズ, 「発売日」 with the short date, the ISBN and the mark;
  - the muted line 「判断すると次の候補が選ばれます。」 (EN "Deciding moves to
    the next candidate.");
  - the bar of four buttons, each with `data-action`, in the order of
    question 1.

  The field label 「発売日」 and the hint follow the board (my call): the pane
  has the room the card lacked. New strings come as label pairs in `i18n.js`,
  and each is listed for the label pass (#423):
  - 「発売日未定」 / "No date": a new row label for an undated candidate
    (question 2);
  - 「判断すると次の候補が選ばれます。」 / "Deciding moves to the next
    candidate.": the pane's hint;
  - 「発売日」 / "Release date": the pane's field label, if it isn't already a
    pair.

- **A 要確認 item:** the card from the key's draw function, unchanged, so every
  action, `window.confirm` and dialog works through the delegated handlers on
  `#view-triage`. The pane is inside `#view-triage`. That card's `<li>` also
  exists, compact, in the list, so `data-op-id` (or `data-variant-id`) appears
  twice in the split; the list's copy has its buttons hidden. The delegated
  handlers find their item with `closest()` from the button pressed, so they are
  unaffected.
- **Rule: an item is found by its id within the pane or within the list, never
  document-wide.** Code that looks up `li[data-op-id=…]`,
  `li[data-variant-id=…]` or `[data-copy-id=…]` scopes the query to
  `#triage-detail` or `#triage-list-pane`, and so do the tests. The plan repeats
  this rule in its Global Constraints.
- **Deciding from the pane:** `decide()` changes from `decide(card, action)` to
  `decide(row, action)`. It disables the buttons on the list card and in the
  pane, keeps the `loadToken` bump and the `deciding` set, queues, removes the
  list card, and then `reconcileChoice()` chooses at the same index. The pane's
  click handler, the list's and the keys all call it. 見送り still asks first. A
  cancel leaves the choice and the pane as they were.

### D5. Presses: the pane has its own guard

The pane gets its own `pressGuard(#triage-detail)`:

- a pane redraw that would land during a press (a 要確認 item's redraw after a
  sync, or a choice changed by a sync) is owed until the press ends;
- the list keeps its guard for one column.

In the split, a list redraw never touches the pane's buttons, so "A pane tap
that spans a reload" holds without help. The pane test still holds a reload
across a press. A choice changed by the owner (a tap, a key, a decision) draws
the pane at once: no press is in progress on it then.

### D6. The keyboard

Handled by one `keydown` listener on `document`, active only when all of these
hold:

- the split is shown and 新刊 is the panel;
- no `dialog[open]`, `#menu` and `#sort-menu` are hidden, and no
  `window.confirm` is up (it is modal, and no events reach the page);
- the focus is not in a text field, a `<select>` or a contenteditable (the
  `TYPED` selector `app.js` already uses, plus `select`);
- no modifier: `metaKey`, `ctrlKey` and `altKey` are left to iPadOS and Safari,
  whose shortcuts all use ⌘, ⌃ or ⌥ (⌘L, ⌘R, ⌘F, ⌘[, ⌘⇥…), and Shift is ignored
  too;
- `event.repeat` is false. A held key acts once, then nothing until it is
  released and pressed again. This applies to every key, arrows included, as the
  delta says ("Each press SHALL act at most once"), and it also covers a flaky
  keyboard's stuck repeats;
- no decision on the chosen candidate is in flight (`deciding`);
- the choice did not move because of an action (a decision, or a link or a
  withdrawal from the pane) in the last 350 ms (`SETTLE_MS`). A bouncing key
  sends down, up, down, each with `repeat: false`, and the choice has already
  moved, so the second press would decide the next candidate; the pane draws the
  next bar in the same place, so a quick second tap would too. One guard covers
  both: the pane's buttons are stopped (and the pane `aria-disabled`) for the
  same 350 ms. ↑ and ↓ never wait, and a choice the owner makes (a tap on a row,
  ↑ or ↓) ends the wait, since that item is the one meant.

The keys, read from `event.code` so that the layout (US or JIS), Caps Lock and
the input source don't matter:

| Key                         | Does                                                                          |
| --------------------------- | ----------------------------------------------------------------------------- |
| ↓ `ArrowDown` / ↑ `ArrowUp` | the next / previous item (a closed fold opens to its first); `preventDefault` |
| W `KeyW`                    | 買いたい (want)                                                               |
| L `KeyL`                    | 後で (later)                                                                  |
| R `KeyR`                    | 調べる (research)                                                             |
| D `KeyD`                    | 見送り (dismiss), which still asks first                                      |

- **Why letters** (question 3): they don't depend on the bar's order (question
  1), they match the English labels and the actions' own names (want, research,
  dismiss), and bare letters are unused in a Home Screen web app. Space and
  Return are left alone: they activate a focused button, and a tapped pane
  button keeps focus. Tab and ⌥-Tab are left for focus movement. The arrow keys
  would otherwise scroll the focused pane, so they are taken only when handled.
- **A 要確認 item is chosen:** ↑ and ↓ work, and the decision keys do nothing.
  Its actions are not the four decisions.
- **A flaky keyboard:** acting on `keydown` with no key state kept means a lost
  `keyup` changes nothing. A key never clears the choice, and touch does
  everything without one.
- **No key hints are drawn** (my call): the keys are for the owner, who knows
  them, and the bar stays as on the board.

### D7. The width rule, and testing it

- **CSS:** `@media (min-width: 1100px)` holds every split rule.
- **JS:** `const SPLIT = matchMedia("(min-width: 1100px)")`, with a comment
  naming the CSS rule. Its `change` listener:
  - **to wide:** draws the pane for the choice, and scrolls the chosen row into
    the list pane's view (`block: "nearest"`);
  - **to narrow:** scrolls the chosen card into the document's view
    (`block: "center"`).

  No list redraw either way. In one column the chosen card has no visible mark
  (my call), so the column looks as today.

- **Drift between the two:** one stack test sets 1099 px, then 1100 px, and
  checks that the pane is hidden, then shown, and the list's buttons are shown,
  then hidden. A mismatch fails it.
- **The default viewport:** `_shop_context` passes
  `viewport={"width": 1024, "height": 768}` unless the caller gives one, and the
  twelve `finally` blocks restore that constant, not 1280 × 720.
  - 1024 px is the owner's iPad's portrait width, so the default is also the
    owner's portrait layout.
  - At 1024 px every existing test sees exactly what it sees at 1280 px today,
    because `body`'s 40rem cap gives the same 640 px column at both.
  - 新刊's tests and the 要確認 tests (`test_kept_adds_ask_for_owner`,
    `test_kept_add_actions_offline`, `test_publisher_variants_listed`) stay in
    one column, and no locator meets a duplicate `<li>`.
  - Only the split tests set 1180 × 820 or 1366 × 1024.

  Rejected: pinning each 新刊 test to a phone width (dozens of edits, and 390 px
  would change what those tests measure).

### D8. The Safari 16.7 floor

Every feature this design adds, checked against Safari 16.7, the device's last.
Each is in 16.0 or earlier, so the table holds for any 16.x the owner may be on.
Features that arrived between 16.1 and 16.7 are allowed by the floor, but none
is used, because the owner's exact version is unconfirmed: among them
`color-mix()` (16.2) and regex lookbehind (16.4).

| Feature                                           | Safari since                           | Use                                      |
| ------------------------------------------------- | -------------------------------------- | ---------------------------------------- |
| `@media (min-width)`, CSS grid, `minmax()`        | long before 16                         | the split                                |
| `position: sticky` inside an `overflow: auto` box | 13                                     | headings in the list pane                |
| `dvh`                                             | 15.4                                   | pane height (already used in `shop.css`) |
| `overscroll-behavior`                             | 16.0                                   | panes don't chain scroll                 |
| `env(safe-area-inset-*)`                          | 11.1                                   | the bar's padding                        |
| `aspect-ratio`                                    | 15                                     | the large cover's box                    |
| `MediaQueryList.addEventListener("change")`       | 14                                     | the width change                         |
| `KeyboardEvent.code`, `.repeat`                   | 10.1 / long before                     | the keys                                 |
| `Element.scrollIntoView({ block })`               | 14 (no `smooth` before 15.4; not used) | turning                                  |
| `localStorage`, `JSON`                            | long before 16                         | the choice                               |
| A plain hex colour in a custom property           | long before 16                         | the chosen row's tint (no `color-mix()`) |

One declaration newer than 16.7 is set, and is ignored there by design:
`overflow-anchor: none` on the list pane (D3), so that a browser with scroll
anchoring doesn't move the list a second time after the hand-made restore.

Not used, because they are newer than 16.7:

- CSS: CSS nesting, `text-wrap`, `@starting-style`, and the `popover` attribute;
- JS: `Object.groupBy`, `Set` methods, `Promise.withResolvers` and
  `Array.fromAsync`.

A grep of `app/shop/*.js` and `shop.css` found nothing of the app's own beyond
Safari 16.0 (newest: `subgrid`, 16.0; `Object.hasOwn` and `.at()`, 15.4). That
is a grep, not a run. Playwright's WebKit is current, so Safari 16.7 is checked
on the owner's iPad at Gate 4 (Risks).

## Testing

New tests (WebKit stack tests in `tests/deploy/test_shop_stack.py`). Each builds
one world and runs every case it can there:

- **`test_triage_split_layout`:** a world of five candidates, one of them
  新装版, plus a work with four in one シリーズ. It runs at 1180, then 1099,
  1100, 1366 and 1024 px, in Japanese, with a pass in English and dark at 1180
  for the labels and the bar.
- **`test_triage_split_choice`:** candidates A, B and C, a closed fold of 巻次
  1–4, and an open fold with 巻次 7 and 8. It covers the decisions, the keys and
  the reload.

Assertions added to existing tests:

- **`test_triage_empty_list_says_so`:** at 1180, the pane says
  「候補はもうありません」.
- **`test_header_names_the_view`:** adds 1180 to its widths, with 買い物リスト
  still one column.
- **`test_triage_decisions_set_status`:** its "A tap that spans a reload"
  machinery runs once more at 1180, pressing 後で in the pane.
- **`test_kept_adds_ask_for_owner`:** at 1180, its 「出版社を選ぶ」 add chosen
  in the pane.
- **`test_publisher_variants_listed`:** at 1180, N1 linked from the pane, then
  N2 chosen.
- **`test_kept_add_actions_offline`:** at 1180, keys typed into the
  本から作成 dialog.

| Scenario                              | Test                                                                |
| ------------------------------------- | ------------------------------------------------------------------- |
| An iPad held landscape                | `test_triage_split_layout` (1180)                                   |
| An iPad held portrait                 | `test_triage_split_layout` (1024; and 1099/1100 for D7)             |
| Turned while a candidate is chosen    | `test_triage_split_layout` (1366 → 1024 → 1366, fifth chosen)       |
| A folded work chosen by a tap         | `test_triage_split_layout`                                          |
| Other views keep one column           | `test_header_names_the_view` (1180 added)                           |
| A tap shows a candidate               | `test_triage_split_layout` (the 新装版 candidate)                   |
| Deciding from the pane                | `test_triage_split_choice` (後で by tap; status read at the end)    |
| 見送り asks first in the pane         | `test_triage_split_choice` (dialog dismissed)                       |
| A pane tap that spans a reload        | `test_triage_decisions_set_status` (1180 pass)                      |
| A kept add in the pane                | `test_kept_adds_ask_for_owner` (1180 pass)                          |
| Shown with nothing chosen             | `test_triage_split_layout` (first show)                             |
| Nothing listed                        | `test_triage_empty_list_says_so` (1180 assertion)                   |
| The next one is chosen                | `test_triage_split_choice`                                          |
| The last one decided                  | `test_triage_split_choice`                                          |
| Inside an open fold                   | `test_triage_split_choice`                                          |
| The next item is a closed fold        | `test_triage_split_choice`                                          |
| A name linked from the pane           | `test_publisher_variants_listed` (1180 pass)                        |
| A sync keeps the choice and the place | `test_triage_split_layout` (a candidate inserted, then 同期)        |
| Chosen again after a relaunch         | `test_triage_split_choice` (reload)                                 |
| Decided elsewhere meanwhile           | `test_triage_split_choice` (DB update, reload)                      |
| ↓ moves the choice                    | `test_triage_split_choice`                                          |
| A key decides                         | `test_triage_split_choice` (L)                                      |
| A held key decides once               | `test_triage_split_choice` (a second `keydown` with `repeat: true`) |
| ↓ onto a closed fold                  | `test_triage_split_choice`                                          |
| Typing in a form                      | `test_kept_add_actions_offline` (keys in the 本から作成 dialog)     |
| Touch alone                           | `test_triage_split_choice` (調べる by tap, no key sent)             |

**The held key:** Playwright's `keyboard.down` on a key already down sends
`repeat: true`, I believe. That is unverified, so if it doesn't, the test
dispatches a `KeyboardEvent` with `repeat: true` through `page.evaluate`, which
the handler treats the same way.

**Red first:** each new test fails on main, because there is no pane. For the
added assertions, the plan disables only the mechanism under test (the pane's
guard, or `event.repeat`'s check) for the red run.

**Spec delta correction (with Gate 2):** "Typing in a form" said the kept add's
work search field is in the pane. That field is in the `#settle-add` dialog
that 本から作成 opens, and the kept-add cards hold buttons only. The scenario
now says so. The behaviour is unchanged: a key in a dialog's field does nothing.

## Open findings

- **#457** (on iOS a redraw shifts the list under a tap): **left open.** In the
  split the decision buttons are in the pane, which a list redraw never touches
  (D5), so the split doesn't have it. One column is unchanged, and the issue
  asks for an iPhone check first.
- **#456** (`prefs` writes lost when iOS kills the app): **left open.** This
  change adds no `prefs` write, because the choice goes in `localStorage` (D3).
  The other records are #456's own decision.
- **#450** (bulk actions on a fold) and **#270** (title filter with bulk
  actions): **left open,** non-goals. D3's DOM-order model would carry a later
  "act on the fold" without change.
- **#188** (display title): **left open,** non-goal (needs data).
- **#454** (`test_triage_decisions_set_status` can't run twice in a session):
  **left open.** This change adds a pass to that test but doesn't touch its
  fixed ISBNs; the pass reuses the test's own rows.

## Risks / Trade-offs

- **[Safari 16.7 is not what the tests run]** → D8 avoids anything newer than
  16.0, and Gate 4 includes a check on the owner's iPad: the split at 1366, 1024
  portrait, keys, rotation and relaunch.
- **[Hidden buttons and duplicate 要確認 items in the split's DOM]** → They are
  `display: none` (out of the accessibility tree and the tab order), and split
  tests scope to `#triage-detail`.
- **[iPadOS may claim a bare letter]** → None is known for a Home Screen web
  app, but the claim rests on docs. The Gate 4 device check presses each key.
- **[Hand-made scroll anchoring can jump if images load after the redraw]** → A
  row is as tall as its thumbnail whether the cover has loaded or emptied (D2's
  min-height), so the offsets don't move.
- **[A redraw of 要確認 replaces the pane's card while the owner reads it]** →
  It is drawn afresh on every redraw of 要確認 (every queued write and every
  sync), and is owed during a press. A form open in it is a `<dialog>`, outside
  the pane.

## Migration

Client only: `app/shop/` and `sw.js` VERSION, then the usual `deploy:sync`.
Undoing it is a revert. `shop.triageChoice` left in `localStorage` is ignored by
an older build.

**Size:** about 5 hours.

- CSS split and pane template: 1 h.
- The choice and its reconcile, with folds: 1.5 h.
- Keys: 0.5 h.
- The 要確認 pane hookup: 0.5 h.
- Tests: 1.5 h.

## Gate 2 answers (owner, 2026-12-23)

The owner approved Gate 2, taking all four recommendations, with which Claude
Design agreed:

1. Today's button order in the pane: 買いたい, 後で, 調べる, 見送り.
2. A row follows the board: the edition when it isn't 単行本, and 「発売日未定」
   when undated.
3. Letter keys: W 買いたい, L 後で, R 調べる, D 見送り.
4. After linking a name or withdrawing a kept add, the choice moves to the next
   item at once.

## Gate 4 answers (owner, 2026-12-23)

On the iPad after the deploy, the owner asked for the release date to carry its
year in both the list and the detail pane. `releaseLabel` (candidates.js) now
always gives it, 「2027年1月17日」 or "Jan 17, 2027", and drops its `today`
argument. That replaces the rule from 新刊's first design (a year only when the
date is neither this year nor next), so one-column cards on the phone show the
year too: one function serves all three, and a date without its year reads
ambiguously around the new year.

## Questions for the owner (asked at Gate 2)

Only these change what gets built. The first two are where the updated boards
differ from the Gate 1 boards or the spec delta.

1. **The order of the pane's actions.** The new "iPad-Split" board puts
   **見送り, 調べる, 後で, 買いたい** left to right (the main action last, as
   iOS alerts do). Today's card and the Gate 1 board have **買いたい, 後で,
   調べる, 見送り**. Recommended: **today's order,** so both layouts read the
   same and rotating never moves a button's meaning. 見送り is farthest from
   買いたい in both orders. The keys (D6) don't depend on it. Claude Design
   agrees: its board's order was habit, not a reason.
2. **What a compact row shows.** The delta lists cover, title and 巻次, date and
   mark. The board also shows the edition when it isn't 単行本 (「特装版 ·
   1月24日」), and 「発売日未定」 for an undated candidate, which today's card
   simply leaves out. Recommended: **follow the board,** and widen the delta's
   row sentence to match. Both are on the card already or one label pair away,
   and an edition tells two otherwise identical rows apart. Claude Design
   agrees.
3. **The decision keys: W 買いたい, L 後で, R 調べる, D 見送り** (D6), with ↑/↓
   to move. The alternative is 1–4 by the bar's position, which changes meaning
   if question 1 changes the order. Recommended: **the letters.** Claude Design
   agrees: they don't depend on the bar's order, and D still asks first.
4. **When the choice moves after linking a name or withdrawing a kept add.**
   Both writes are queued, and the item stays listed, reading 送信待ち, until a
   sync accepts them; offline, that can be a while. Recommended: **move at
   once** when either is queued, as a candidate's decision does. The other
   kept-add actions (再照会, a 出版社, 別の著作, the settle forms) keep the
   choice on the item until it leaves the list. The spec's rule ("when an action
   in the pane takes the chosen item off the list") would then read "or queues a
   link or a withdrawal". The alternative is to wait for the sync. Claude Design
   agrees: move at once.
