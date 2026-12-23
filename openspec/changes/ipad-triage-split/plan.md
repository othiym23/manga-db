# ipad-triage-split Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** On a window 1100 CSS px or wider, 新刊 shows a list pane of compact
rows and a detail pane with the chosen item and its actions. The choice survives
redraws, rotations and relaunches, and a hardware keyboard moves it and decides.

**Architecture:** One list, two looks (design, Approach A). Today's cards, folds
and 要確認 `<li>`s are restyled as rows by `@media (min-width: 1100px)`. A new
`#triage-detail` pane is drawn from the same row data, or from a fresh `adds.js`
card. `triage.js` owns the choice: a key per item, read from the DOM's order,
remembered in `localStorage`. The pane has its own press guard, and one
`keydown` listener handles the keys.

**Tech Stack:** vanilla JS PWA (`app/shop/`), CSS, bun for `tests/app`, Python
3.14 with pytest and Playwright WebKit for the stack tests.

**Spec:** `openspec/changes/ipad-triage-split/proposal.md`, the delta
`specs/client/triage-page/spec.md`, and `design.md` (D1 to D8). The owner's
answers are recorded there as "Gate 1 answers (owner, 2026-12-23)" and "Gate 2
answers (owner, 2026-12-23)", at c3818351. The delta is the authority: if a task
and the delta disagree, fix the task. This plan's commit also folds the Gate 2
answers into the delta: the row's edition and 「発売日未定」, the pane's button
order, the move at once after a link or withdrawal (with a new scenario, "A kept
add withdrawn offline"), and the letter keys.

**Gate 3 approved by the owner on 2026-12-23.** The shop's text rule
(textContent, `data-i18n` or `t()`, never `innerHTML` for data) replaces the
brief's `el`/`t`/`say`, which exist only in the desk page: a correction of
Claude's brief, not an owner question.

## Global Constraints

- **Version control:** jj only, in the workspace
  `../manga-db-workspaces/ipad-triage-split` (`jj workspace add … -r main`, then
  the change folder brought over from the bookmark). One `jj commit -m …` per
  task. Never a git write command.
- **No external requests.** No NDL, Amazon, Airtable, publisher or euterpe
  request from a test or by hand. The stack tests serve covers from
  `COVER_ROUTE`.
- **The pane-or-list rule:** never look an item up by id document-wide. In the
  split, a 要確認 item exists twice (the list's compact `<li>` and the pane's
  card). Every query for `[data-copy-id=…]`, `li[data-op-id=…]` or
  `li[data-variant-id=…]` is scoped to `#triage-list-pane` or `#triage-detail`,
  in the app and in the tests. Delegated handlers keep finding their item with
  `closest()` from the event's target.
- **Safari 16.7 floor:** nothing newer than Safari 16.0 is used (design D8's
  table), and no `color-mix()`. The chosen row's tint is a plain colour in the
  custom property `--chosen`.
- **The split width is 1100 px, by window width:** `@media (min-width: 1100px)`
  in `shop.css`, and `SPLIT_QUERY = "(min-width: 1100px)"` in `triage.js`, each
  with a comment naming the other. No orientation query.
- **`sw.js`'s `VERSION`** only from `mise run shop:version`, run at the end of
  every task that changes `app/shop/` (`tests/app/test_shop_files.py` checks
  it).
- **Text:**
  - set by `textContent`, by `data-i18n` with `applyLabels`, or by `t(key)`;
  - never `innerHTML` for data;
  - the shop has no `el` or `say` helpers (those are `app/desk/covers`'s), so
    follow the shop's own `document.createElement` pattern.
- **Label pairs:** each new label is added to `i18n.js` in Japanese and English
  (`tests/app/test_shop_labels.py` checks it). This change adds `triage.noDate`,
  `triage.nextHint` and `triage.released`. The new strings are 「発売日未定」 /
  "No date" and 「判断すると次の候補が選ばれます。」 / "Deciding moves to the
  next candidate."; both are listed for the label pass (#423).
- **The choice key** is `copy:<個別資料_id>`, `add:<op_id>` or
  `name:<variant id>`. It is stored as
  `localStorage["shop.triageChoice"] = JSON.stringify({ key, index })`, inside a
  `try`. There is no IndexedDB write for it (#456).
- **One column stays as it is:** below 1100 px, 新刊 looks and behaves as on
  main. Its existing stack tests pass unchanged, apart from Task 1's viewport
  constant.
- **Stack tests** run with one stack:
  - focused:
    `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -n 1 -k "<names>"`;
  - whole: `env STACK_WORKERS=1 mise run check:stack`.

  Docker comes from OrbStack (`orb start`).

- **Red first, by disabling only the mechanism:** a new test is run before its
  code and must fail for the stated reason. An assertion added to an existing
  test is shown red by switching off just the mechanism (marked
  `// DISABLED FOR RED CHECK`, then grepped for, gone).

## Review Focus

The five cases most likely to bite a person that no scenario names, each pinned
by a test in the task that owns the code:

1. **A modified letter** (⌘R, ⌘L, ⌃D): it must not decide anything. iPadOS and
   Safari own those keys. Pinned in Task 6.
2. **A key while ☰ or 並べ替え is open:** it must do nothing. The menu has its
   own arrow keys (`#sort-wrap`), and a letter must not decide behind an open
   menu. Pinned in Task 6.
3. **The session drops while the split shows a candidate:** the pane must empty
   with the list (`clearCandidates`), leaving no live buttons on a candidate no
   longer listed. Pinned in Task 3.
4. **新刊 offline in the split, with nothing in 要確認:** the pane must say what
   the list says (「オフライン…」, `triage.offline`), not
   「候補はもうありません」. Pinned in Task 3.
5. **The language switched with an item in the pane:** the pane's labels,
   edition and date follow, as the list's do (`relabelCandidates` covers
   `#view-triage`, which holds the pane). Pinned in Task 3.

---

### Task 1: Stack tests default to 1024 × 768

The default viewport moves below the split width before anything splits, so
every existing 新刊 and 要確認 test keeps running in one column. 1024 px is the
owner's iPad's portrait width, and it gives the same 640 px column as 1280 px
(`body` is capped at 40rem).

**Files:**

- Modify: `tests/deploy/test_shop_stack.py`: `_shop_context` (about line 520),
  and the twelve `finally` blocks that call
  `set_viewport_size({"width": 1280, "height": 720})`.
- Modify: `RESET_DEVICE` in the same file, which also removes
  `shop.triageChoice`, next to `shop.view`.

**Interfaces:**

- Produces: `SHOP_VIEWPORT = {"width": 1024, "height": 768}` and
  `SPLIT_VIEWPORT = {"width": 1180, "height": 820}`, module constants.
  `_shop_context(webkit, stack, **options)` passes
  `viewport=options.pop("viewport", SHOP_VIEWPORT)`.

- [ ] **Step 1:** Add the constants. Make `_shop_context` default to
      `SHOP_VIEWPORT`. Replace the twelve 1280 × 720 restores with
      `page.set_viewport_size(SHOP_VIEWPORT)`. Add
      `localStorage.removeItem("shop.triageChoice");` to `RESET_DEVICE`.
- [ ] **Step 2:** Run every 新刊 and 要確認 stack test at the new default:
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -n 1 -k "triage or kept or variant or header_names"`.
      Expected: all pass, as on main.
- [ ] **Step 3:**
      `jj commit -m "ipad-triage-split: stack tests default to 1024 × 768"`.

### Task 2: The split layout and compact rows

**Files:**

- Modify: `app/shop/index.html`:
  - wrap `#view-triage`'s children after its visually hidden `h2` in
    `<div id="triage-list-pane">`;
  - add
    `<aside id="triage-detail" aria-label="…" data-i18n-aria-label="triage.detail">`
    after it, holding `<div class="detail-body"></div>` and
    `<p class="detail-empty" hidden></p>`;
  - add `<template id="candidate-detail">`, used in Task 3.
- Modify: `app/shop/shop.css`:
  - a `@media (min-width: 1100px)` block, scoped to `html[data-panel="triage"]`
    (design D1, D2);
  - `--chosen` in both themes.
- Modify: `app/shop/app.js`: in `showPanel`,
  `document.documentElement.dataset.panel = name`; and `pullAllowed` (design D1,
  Pull to sync).
- Modify: `app/shop/triage.js`, `renderCard`: a candidate with no `release_date`
  keeps its `.release` element as
  `<p class="release undated" data-i18n="triage.noDate">`. CSS hides it in one
  column.
- Modify: `app/shop/i18n.js`: `triage.noDate` (「発売日未定」 / "No date"), and
  `triage.detail` (「詳細」 / "Detail") for the pane's label.
- Test: `tests/deploy/test_shop_stack.py`: new `test_triage_split_layout`, and
  `test_header_names_the_view`.

**Interfaces:**

- Produces: the elements `#triage-list-pane` and `#triage-detail` (with
  `.detail-body` and `.detail-empty`), the template `#candidate-detail`, and the
  attribute `html[data-panel]`.
- In the split, `pullAllowed()` reads `#triage-list-pane`'s `scrollTop`, and a
  pull only starts from a touch inside `#triage-list-pane`.

**What the CSS does in the split:**

- `body`'s max width and bottom padding are lifted;
- `#view-triage` is a grid of `minmax(20rem, 26rem) 1fr`, each pane
  `height: calc(100dvh - var(--header-height)); overflow-y: auto; overscroll-behavior: contain`;
- `.triage-section > .section-head` sticks at `top: 0`, and `#triage-list h2` at
  `top: var(--section-head-height)`;
- in each candidate row, `.actions`, `.imprint` and `.isbn` are hidden, with the
  edition and date on one sub-line;
- a 要確認 `<li>` shows only its `.verdict` band, its `.variant-name` or its
  `.title` and `.isbn`;
- `[aria-current="true"]` rows get `background: var(--chosen)` and a 3 px
  `var(--primary)` start border;
- rows are at least 44 px tall;
- `#triage-detail` is hidden below 1100 px.

- [ ] **Step 1: Write the failing test** `test_triage_split_layout`, first part.
      The world has five candidates: one 新装版 released 1月24日, one 単行本
      with no date, and a 著作 with four in one シリーズ. At `SPLIT_VIEWPORT` it
      asserts:
  - `#triage-detail` is visible;
  - no `#triage-list-pane article.candidate button[data-action]` is visible;
  - the 新装版 row's visible text contains 「新装版」 and 「1月24日」, and the
    undated row's contains 「発売日未定」 and no edition;
  - each row's height is at least 44.
- [ ] **Step 2:** Then, in the same test:
  - at 1099 × 820, `#triage-detail` is hidden and each card's four buttons are
    visible; at 1100 × 820, the reverse;
  - at 1024 × 768 (portrait), one column of cards with buttons and no pane;
  - an English pass and a dark pass at 1180, where each row's label sits on one
    line (`client/app-design`, "A label stays on one line").
- [ ] **Step 3:** In `test_header_names_the_view`, add 1180 to its widths, and
      assert that 買い物リスト's `#list` is no wider than 640 px there ("Other
      views keep one column").
- [ ] **Step 4:** Run both tests. Expected: FAIL, because `#triage-detail`
      doesn't exist.
- [ ] **Step 5:** Implement the markup, the CSS, `dataset.panel`, `pullAllowed`
      and `triage.noDate` as above.
- [ ] **Step 6:** Run both tests, then the Task 1 selection. Expected: PASS, and
      one column unchanged.
- [ ] **Step 7:** `mise run shop:version`; `uv run --locked pytest tests/app`;
      `jj commit -m "ipad-triage-split: 新刊 in two panes at 1100 px"`.

### Task 3: The choice and the candidate pane

**Files:**

- Modify: `app/shop/triage.js`.
- Modify: `app/shop/app.js`: `showPanel` calls `triageShown()` when it shows
  新刊.
- Modify: `app/shop/index.html`: the `#candidate-detail` template's body: a
  cover box, `.title` (`著作の優先タイトル` and `巻次`), `.edition`, `.imprint`,
  a `.release` line with label `triage.released` (「発売日」 / "Release date")
  and `[data-release]`, `.isbn`, `.hint` (`triage.nextHint`), and `.bar` holding
  four buttons in order: `want` (primary), `queued`, `research` and `dismiss`,
  labelled as the card's.
- Modify: `app/shop/i18n.js`: `triage.released` and `triage.nextHint`.
- Test: `tests/deploy/test_shop_stack.py`:
  - `test_triage_split_layout` (continued);
  - new `test_triage_split_choice` (its reload cases);
  - `test_triage_empty_list_says_so`;
  - `test_triage_list_cleared_when_session_drops`;
  - `test_triage_offline_says_so_and_reloads_on_reconnect`.

**Interfaces:**

- Produces, in `triage.js`:
  - `export const SPLIT_QUERY = "(min-width: 1100px)"`;
  - `const split = matchMedia(SPLIT_QUERY)`;
  - `export function choiceKeyOf(el: Element): string | null`: the key of an
    `article.candidate`, `#kept > li` or `#variants > li`, else null;
  - `function choosable(): Element[]`: design D3's order, from
    `#triage-list-pane` only;
  - `export function choose(key: string, { scroll = true } = {}): void`;
  - `export function reconcileChoice({ restoring = false } = {}): void`;
  - `export function markDrawn(part: "check" | "candidates"): void`: once both
    parts have drawn since 新刊 was shown, it runs
    `reconcileChoice({ restoring: true })` once;
  - `function drawPane(): void`;
  - `export function setCheckItems(map: Map<string, () => HTMLLIElement>): void`,
    for Task 5.
- `loadCandidates` calls `markDrawn("candidates")` after every ending, including
  offline and error. `showPanel("triage")` resets the drawn flags (through an
  exported `triageShown()` that `app.js` calls).
- `clearCandidates()` also empties the pane, and makes the choice unresolved
  again.

**Behaviour** (design D3, D4, D7), with the pane drawn only in the split:

- **Restoring** reads `shop.triageChoice`. Found: choose it, opening its fold if
  its copy is in a closed one (`foldRows`). Not found: choose the item at the
  stored index, clamped. Nothing stored: item 0.
- **A later reconcile** never opens a fold. A key inside a closed fold stays
  chosen.
- **Before a redraw,** `draw()` records the chosen row's offset in
  `#triage-list-pane`, and restores it after.
- **The pane's empty text** is `triage.offline` when the last load ended offline
  and nothing is choosable, `loading` before both parts have drawn, and else
  `triage.empty`.
- **`split`'s `change`:** to wide, `drawPane()` and scroll the chosen row into
  the pane (`block: "nearest"`); to narrow, scroll the chosen card into view
  (`block: "center"`).
- **A tap** on an `article.candidate` or a 要確認 `<li>` in `#triage-list-pane`
  chooses it, only in the split. A tap on a closed fold's `summary` lets it
  open, then chooses its first card.

- [ ] **Step 1: Write the failing tests.**
  - In `test_triage_split_layout`:
    - on first show the first candidate is chosen (`aria-current="true"` on its
      row, and its title in `#triage-detail .title`);
    - tapping the 新装版 row shows its title, 巻次, 「新装版」, 「1月24日」,
      出版社, シリーズ and ISBN in the pane, with buttons reading 買いたい,
      後で, 調べる, 見送り in that order;
    - tapping the closed fold opens it, and its first card is chosen;
    - with the fifth chosen at 1366 × 1024, at 1024 × 768 the fifth card's box
      is within the viewport, and back at 1366 the fifth is chosen in the pane;
    - a candidate inserted above the chosen one, then 同期 from ☰: the same
      candidate is chosen, and its row's `getBoundingClientRect().top` is within
      2 px of before;
    - English chosen in ☰: the pane's buttons read Want, Later…, and its
      release line is English (Review Focus 5).
  - In `test_triage_split_choice`:
    - choose the third candidate and reload: the third is chosen;
    - choose B (of A, B, C), set B to `want` in the database, and reload: C is
      chosen.
  - `test_triage_empty_list_says_so`: at `SPLIT_VIEWPORT`, the pane says
    「候補はもうありません」.
  - `test_triage_list_cleared_when_session_drops`: at `SPLIT_VIEWPORT`, the pane
    is empty after the drop (Review Focus 3).
  - `test_triage_offline_says_so_and_reloads_on_reconnect`: at `SPLIT_VIEWPORT`,
    offline, the pane shows the offline text (Review Focus 4).
- [ ] **Step 2:** Run them. Expected: the new ones FAIL, with no choice and no
      pane content. The three existing tests' added assertions FAIL on the empty
      pane.
- [ ] **Step 3:** Implement the interfaces and behaviour above, the template and
      the two labels.
- [ ] **Step 4:** Run them, then Task 1's selection. Expected: PASS.
- [ ] **Step 5:** Red check for the anchoring: switch off only the offset
      restore and see the 同期 assertion fail. Then switch off only
      `restoring`'s fold opening and see the reload into a fold fail. Restore
      both, and grep for the marker.
- [ ] **Step 6:** `mise run shop:version`; `uv run --locked pytest tests/app`;
      `jj commit -m "ipad-triage-split: the choice and the candidate pane"`.

### Task 4: Deciding from the pane

**Files:**

- Modify: `app/shop/triage.js`: `decide`, the pane's click handler, and the
  pane's press guard.
- Test: `tests/deploy/test_shop_stack.py`: `test_triage_split_choice`, and
  `test_triage_decisions_set_status`.

**Interfaces:**

- Consumes: Task 3's `choose`, `reconcileChoice` and `drawPane`.
- Produces:
  - `async function decide(row: object, decision: "want" | "queued" | "research" | "dismiss"): Promise<void>`.
    It replaces `decide(card, decision)`. It disables the buttons on the copy's
    list card and on the pane, keeps the `loadToken` bump and `deciding`,
    queues, removes the list card (fold and group bookkeeping as today), then
    `reconcileChoice()`.
  - `const panePress = pressGuard($("#triage-detail"))`. `drawPane()` checks
    `panePress.pressing()` and owes the draw if so.
- The list's click handler finds its row through `cardRows.get(card)` and calls
  the new `decide`.

- [ ] **Step 1: Write the failing tests.** In `test_triage_split_choice` (world:
      A, B, C, then a closed fold of 巻次 1–4, then an open fold of 巻次 7 and
      8, then D last):
  - A chosen, tap the pane's 買いたい: B is chosen;
  - B chosen, tap 見送り, dismiss the dialog: B is still listed and chosen, and
    the outbox has no new entry;
  - tap 後で on B: C is chosen;
  - C chosen, tap 買いたい: the 1–4 fold is open and 巻次 1 is chosen;
  - choose 巻次 7 in the open fold, tap 後で: 巻次 8 is chosen;
  - choose D (last), tap 後で: the item before it is chosen;
  - choose one by tap and tap 調べる, with no key sent ("Touch alone");
  - at the end, after a sync, each copy's status in the database is the one
    tapped.
- [ ] **Step 2:** In `test_triage_decisions_set_status`, after its "A tap that
      spans a reload" block, run the same hold-the-reload machinery at
      `SPLIT_VIEWPORT`. Press 後で in `#triage-detail`, let the held reload
      redraw, then release. The candidate leaves, and its status is `queued`.
- [ ] **Step 3:** Run them. Expected: FAIL, because the pane's buttons do
      nothing.
- [ ] **Step 4:** Implement `decide(row, …)`, the pane's handler and
      `panePress`.
- [ ] **Step 5:** Run them, then `test_triage_decisions_set_status`,
      `test_triage_stale_cards` and `test_triage_groups_and_folds` in one
      column. Expected: PASS.
- [ ] **Step 6:** Red check: switch off only `panePress`'s owe in `drawPane` and
      see Step 2's assertion fail. Restore it, and grep for the marker.
- [ ] **Step 7:** `mise run shop:version`;
      `jj commit -m "ipad-triage-split: decisions from the pane choose the next"`.

### Task 5: 要確認 items in the pane

**Files:**

- Modify: `app/shop/app.js`:
  - `renderOwnerLists()` builds the key-to-card map (`add:<op_id>` →
    `() => renderAdds([add], now)[0]`, `name:<id>` →
    `() => renderVariants([variant])[0]`), calls `setCheckItems(map)` and
    `markDrawn("check")`, then `reconcileChoice()`;
  - after `linkVariant(…)` and after a confirmed `withdrawAdd(…)` is queued from
    inside `#triage-detail`, call `advanceChoice()`.
- Modify: `app/shop/triage.js`:
  - `drawPane()` draws a `add:`/`name:` key's card from the map, with no bar;
  - `export function advanceChoice(): void` chooses the item after the chosen
    one (or the one before, when it was the last), with the same rules as a
    decision. A 要確認 key's pane is redrawn on reconcile, owed while pressed.
- Test: `tests/deploy/test_shop_stack.py`:
  - `test_kept_adds_ask_for_owner`;
  - `test_publisher_variants_listed`;
  - `test_kept_add_actions_offline`.

**Interfaces:**

- Consumes: Task 3's `setCheckItems`, `markDrawn` and `reconcileChoice`, and
  Task 4's `panePress`.
- Produces: `advanceChoice()`.

- [ ] **Step 1: Write the failing tests** (each at `SPLIT_VIEWPORT`, at the end
      of the test's own world, and each query scoped to `#triage-detail` or
      `#triage-list-pane`):
  - `test_kept_adds_ask_for_owner`: tap the several-出版社 add's row
    (`item[3]`'s op). The pane shows its band, 「出版社を選ぶ」 and two
    `button.publisher`. Tapping one sets the add's `data-action` to `publisher`,
    as in one column ("A kept add in the pane").
  - `test_publisher_variants_listed`: with names N1 and N2, choose N1 and tap
    its link in the pane. N2 is chosen at once. After the sync, N1's row is gone
    from `#triage-list-pane`.
  - `test_kept_add_actions_offline`: with K1 and K2, go offline, choose K1,
    tap 取り下げる in the pane and accept the confirm. K2 is chosen at once, and
    K1's list row reads 送信待ち.
- [ ] **Step 2:** Run them. Expected: FAIL, because a 要確認 row can't be
      chosen.
- [ ] **Step 3:** Implement the map, `drawPane`'s 要確認 branch and
      `advanceChoice`.
- [ ] **Step 4:** Run the three tests, then Task 1's selection. Expected: PASS.
- [ ] **Step 5:** Red check: switch off only the `advanceChoice()` call after
      `withdrawAdd` and see the K2 assertion fail. Restore it, and grep.
- [ ] **Step 6:** `mise run shop:version`;
      `jj commit -m "ipad-triage-split: 要確認 items in the pane"`.

### Task 6: The keyboard

**Files:**

- Modify: `app/shop/triage.js`: `function onKey(event: KeyboardEvent): void`,
  added with `document.addEventListener("keydown", onKey)` in `initTriage`.
- Test: `tests/deploy/test_shop_stack.py`: `test_triage_split_choice`, and
  `test_kept_add_actions_offline`.

**Interfaces:**

- Consumes: `choosable`, `choose`, `decide` and `advanceChoice` from Tasks 3–5.
- `onKey` acts only when all of these hold (design D6):
  - `split.matches`, and 新刊 is shown;
  - `!document.querySelector("dialog[open]")`, and `#menu` and `#sort-menu` are
    hidden;
  - `!event.target.closest("input, textarea, select, [contenteditable]")`;
  - none of `event.metaKey`, `ctrlKey`, `altKey` or `shiftKey`;
  - `!event.repeat`.

  Keys by `event.code`:
  - `ArrowDown` and `ArrowUp`: move by one in `choosable()`, opening a closed
    fold onto its first card, with `preventDefault()`;
  - `KeyW` `want`, `KeyL` `queued`, `KeyR` `research`, `KeyD` `dismiss`: only
    when the chosen key is `copy:` and its id isn't in `deciding`, through
    `decide`.

- [ ] **Step 1: Write the failing tests** in `test_triage_split_choice`, on a
      fresh A, B, C and a closed fold:
  - A chosen, press `ArrowDown` twice and `ArrowUp` once: B is chosen;
  - press `l`: B leaves the list and the next is chosen; its status is later
    `queued`;
  - with A chosen, `keyboard.down("l")` twice, then up: only A is queued, and
    the next is chosen and still listed. If Playwright doesn't send
    `repeat: true` on the second `down`, dispatch
    `new KeyboardEvent("keydown", { code: "KeyL", repeat: true, bubbles: true })`
    instead;
  - the item before the closed fold chosen, press `ArrowDown`: the fold opens
    and its first card is chosen;
  - `Meta+l` and `Control+d`: nothing is queued (Review Focus 1);
  - ☰ open, press `ArrowDown` and `w`: the choice doesn't move and nothing is
    queued. The same with 並べ替え open (Review Focus 2).
- [ ] **Step 2:** In `test_kept_add_actions_offline`, at `SPLIT_VIEWPORT`:
      choose the kept add that offers 本から作成 and tap it in the pane. With
      the dialog's work search focused, press `ArrowDown` and `l`. The choice is
      unchanged and the outbox gains nothing ("Typing in a form").
- [ ] **Step 3:** Run them. Expected: FAIL, because keys do nothing.
- [ ] **Step 4:** Implement `onKey`.
- [ ] **Step 5:** Run them. Expected: PASS.
- [ ] **Step 6:** Red check: switch off only the `event.repeat` test and see the
      held-key assertion fail. Restore it, and grep.
- [ ] **Step 7:** `mise run shop:version`;
      `jj commit -m "ipad-triage-split: keys move the choice and decide"`.

### Task 7: Verification and the scenario map

**Files:**

- Modify: `openspec/changes/ipad-triage-split/tasks.md`: tick the boxes.
- No code.

- [ ] **Step 1:** `mise run format`; `mise run check`;
      `uv run --locked pytest tests/app`;
      `mise exec -- openspec validate ipad-triage-split --strict`. Expected: all
      pass.
- [ ] **Step 2:** `env STACK_WORKERS=1 mise run check:stack`. Expected: every
      stack test passes, including every 新刊, 要確認 and checkout test in one
      column.
- [ ] **Step 3:** Check each row of the scenario → test map below against the
      tests as written. Every scenario has an assertion that would fail without
      its behaviour.
- [ ] **Step 4:** `grep -rn "DISABLED FOR RED CHECK" app tests` finds nothing.
- [ ] **Step 5:** `jj commit -m "ipad-triage-split: verified"`.

### Task 8: Deploy note and the Gate 4 check

**Deploy:** `deploy:sync` only. No README section is added, as with till-safety
and triage-robustness, which changed only `app/shop/`. cover-attach's step 31
exists because it had a migration and stack settings. README step 15 already
covers syncing the shop app.

- [ ] **Step 1:** Confirm `jj diff --from main --stat` touches only `app/shop/`,
      `tests/` and the change folder. If anything under `deploy/` or `supabase/`
      changed, stop and add a README step.
- [ ] **Step 2:** In the PR body, give the owner's deploy command as one line:
      `env MIGRATE_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run deploy:sync`.
      Add the Gate 4 checklist below.
- [ ] **Step 3:**
      `jj commit -m "ipad-triage-split: deploy note and Gate 4 checklist"`.

**Gate 4, on the owner's 12.9″ iPad Pro (1st gen, iPadOS 16), Home Screen app:**

1. **Landscape (1366):**
   - 新刊 is two panes, with the first item chosen;
   - rows show the edition and 「発売日未定」;
   - a tap chooses an item, and a closed fold opens to its first.
2. **Decide by touch:** 買いたい, 後で, 調べる, and 見送り (cancel, then
   confirm), each moving to the next. Then a kept add's 出版社 and an unlinked
   name's link from the pane.
3. **Portrait (1024):** one column as before, with the chosen card in view. Back
   to landscape: the same choice.
4. **With the keyboard case:**
   - ↑ and ↓, then W, L, R and D (D asks first);
   - a held L decides once;
   - ⌘R reloads the app without deciding;
   - a key pressed while the 見送り question, ☰, 並べ替え or the 本から作成
     dialog is open does nothing.
5. **Relaunch** from the Home Screen: 新刊 opens with the same item chosen.
6. **Offline** (Airplane Mode): the pane says offline; a kept add withdrawn
   moves the choice at once.

## Sizes (real work, no padding)

| Task                       | Size   |
| -------------------------- | ------ |
| 1. Default viewport        | 15 min |
| 2. Split layout and rows   | 1 h    |
| 3. The choice and the pane | 1.5 h  |
| 4. Decisions from the pane | 45 min |
| 5. 要確認 in the pane      | 45 min |
| 6. Keyboard                | 45 min |
| 7. Verification            | 20 min |
| 8. Deploy note             | 10 min |

## Scenario → test map

| Scenario                              | Test                                                            | Task |
| ------------------------------------- | --------------------------------------------------------------- | ---- |
| An iPad held landscape                | `test_triage_split_layout`                                      | 2    |
| A row's edition and missing date      | `test_triage_split_layout`                                      | 2    |
| An iPad held portrait                 | `test_triage_split_layout` (1024; 1099/1100)                    | 2    |
| Turned while a candidate is chosen    | `test_triage_split_layout` (1366 → 1024 → 1366)                 | 3    |
| A folded work chosen by a tap         | `test_triage_split_layout`                                      | 3    |
| Other views keep one column           | `test_header_names_the_view` (1180)                             | 2    |
| A tap shows a candidate               | `test_triage_split_layout`                                      | 3    |
| Deciding from the pane                | `test_triage_split_choice`                                      | 4    |
| 見送り asks first in the pane         | `test_triage_split_choice`                                      | 4    |
| A pane tap that spans a reload        | `test_triage_decisions_set_status` (split pass)                 | 4    |
| A kept add in the pane                | `test_kept_adds_ask_for_owner` (split pass)                     | 5    |
| Shown with nothing chosen             | `test_triage_split_layout` (first show)                         | 3    |
| Nothing listed                        | `test_triage_empty_list_says_so` (split assertion)              | 3    |
| The next one is chosen                | `test_triage_split_choice`                                      | 4    |
| The last one decided                  | `test_triage_split_choice`                                      | 4    |
| Inside an open fold                   | `test_triage_split_choice`                                      | 4    |
| The next item is a closed fold        | `test_triage_split_choice`                                      | 4    |
| A name linked from the pane           | `test_publisher_variants_listed` (split pass)                   | 5    |
| A kept add withdrawn offline          | `test_kept_add_actions_offline` (split pass)                    | 5    |
| A sync keeps the choice and the place | `test_triage_split_layout` (insert, 同期)                       | 3    |
| Chosen again after a relaunch         | `test_triage_split_choice` (reload)                             | 3    |
| Decided elsewhere meanwhile           | `test_triage_split_choice` (DB update, reload)                  | 3    |
| ↓ moves the choice                    | `test_triage_split_choice`                                      | 6    |
| A key decides                         | `test_triage_split_choice`                                      | 6    |
| A held key decides once               | `test_triage_split_choice`                                      | 6    |
| ↓ onto a closed fold                  | `test_triage_split_choice`                                      | 6    |
| Typing in a form                      | `test_kept_add_actions_offline` (keys in the 本から作成 dialog) | 6    |
| Touch alone                           | `test_triage_split_choice` (調べる by tap)                      | 4    |
