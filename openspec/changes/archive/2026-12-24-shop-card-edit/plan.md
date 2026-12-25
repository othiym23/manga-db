# shop-card-edit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task by task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** a tap on a shop card opens a sheet that changes the copy's status, its
メモ, and a 同人誌's 成人指定, offline, through the write queue.

**Architecture:**

- One `<dialog id="edit-sheet">`, driven by a new module `app/shop/edit.js`.
- Three new outbox kinds in `sync.js` (`note`, `rating`, `pending_status`),
  beside the existing `status` kind.
- App.js gets a delegated tap listener, and a generalised undo bar.
- No migration.

**Tech stack:** vanilla JS PWA (Safari 16.7 floor), IndexedDB outbox,
supabase-js/PostgREST. Tests: bun unit harnesses under pytest (`tests/app/`),
and Playwright WebKit stack tests (`tests/deploy/test_shop_stack.py`).

**Spec:** `openspec/changes/shop-card-edit/proposal.md` and
`specs/client/shopping-pwa/spec.md` (the authority), with `design.md` (D1–D12,
D4a, D4b, and the Gate 2 answers).

## Global Constraints

- **No migration.** The owner already has UPDATE on `個別資料.status`,
  `個別資料.notes` and `同人誌.成人指定`, and `decide_candidate` is INVOKER.
- **Every write goes through `enqueue`.** Each is a compare-and-set against the
  value the sheet opened with. A refusal goes to 要確認 with
  `{from, to, actual}`.
- **Status rows:** 買いたい `want`, 購入保留中 `queued`, 調査中 `research`, and
  長期品切れ `out of print` only for a book copy that isn't `pending`. Never
  見送り.
- **Enabled statuses:** pending, want, queued, research, and out of print
  (books). Any other status shows one greyed row with its reason. `in cart` also
  gets 「カゴから出す」.
- **The sheet:** キャンセル (start) and 保存 (end) in the header. Status rows 44
  px tall. Full width from the bottom on a phone; centred and at most 480 px
  wide on the iPad split.
- **保存** is disabled until a value differs. The exception is an unchecked
  成人指定, which enables 保存 with no change (Gate 2, answer 1).
- **No chevron on cards** (Gate 2, answer 2).
- **The undo bar** offers 「元に戻す」 for 8 s after an edit, never after a
  `pending_status` (Gate 2, answer 3). Undo-bought keeps 「買いたいに戻す」.
- **Labels** are the design's table, ja and en, in `i18n.js`. The new keys are
  reported for #423.
- **No NDL, Amazon, publisher, euterpe or Airtable requests.**
- **App changes:** run `mise run shop:version` after the last one.

## Review Focus

1. **A tap during a sync redraw (#457):** the editor opens only when
   `pointerdown` and `click` land on the same copy id. Pinned in Task 2.
2. **An offline note edit replayed twice** (the network drops after the PATCH):
   the reread finds `to` and counts it done, never 要確認. Pinned in Task 1's
   unit test.
3. **A pending copy loaded from Airtable, decided offline:** `decide_candidate`
   refuses it as not a candidate, and the replay must fall back to the status
   write rather than go to 要確認. Pinned in Task 1 (unit) and Task 3 (stack).
4. **Undo after the copy changed elsewhere:** the reverse write goes to 要確認,
   and the copy keeps the other device's value. Pinned in Task 6.
5. **The keyboard over the sheet on an iPhone:** 保存 stays visible with メモ
   focused. WebKit under Playwright has no on-screen keyboard, so Task 4's test
   shrinks the viewport itself (390×844, focus メモ, then resize to 390×500) and
   asserts 保存 is still inside `visualViewport`; the sheet sizes itself from
   `visualViewport`, not `vh`. Only the iPhone can confirm it: Gate 4 (tasks.md
   3.3) checks it there.

---

### Task 1: The three new writes

**Files:**

- Modify: `app/shop/sync.js`. Add the replays and register them where
  `replayStatus` is; add REAPPLY and SETTLED entries; add the attention labels.
- Create: `tests/app/test_shop_edit.py`, a bun harness in the shape of
  `tests/app/test_shop_entry.py`, with auth.js and idb.js stubbed and `db`
  scripted per case.

**Interfaces (produces):**

- Outbox kinds:
  - `note` `{id, from, to}`, where from and to are `string|null` and blank means
    null;
  - `rating` `{doujinshi_id, from, to, label}`, using 成人指定 names;
  - `pending_status` `{copy_id, to, label}`, with to ∈ want, queued, research.
- `export function setLocalNote(t, id, notes)`: sets `notes` on the copy in
  `shop_copy`, `doujinshi_purchase_list` and `shop_pending_copy`.
- `export function setLocalRating(t, doujinshiId, name)`: sets `成人指定` on
  every `doujinshi_purchase_list` and `同人誌_一覧` row of that 同人誌. For
  `同人誌_一覧`, it also sets `成人指定_未確認` to false.
- `REAPPLY.note`, `REAPPLY.rating`, `REAPPLY.pending_status`; `SETTLED.note`,
  `SETTLED.rating`, `SETTLED.pending_status`.

- [ ] **Step 1: Write the failing unit tests**, one bun process answering all of
      these:
  - `note`, rows back → `DONE`;
  - `note`, no rows and the reread is `to` → `DONE` (Review Focus 2);
  - `note`, no rows and the reread is other text → attention
    `{from, to, actual}`;
  - `note` with `from` null filters with `.is("notes", null)`, and with text
    uses `.eq("notes", from)` (assert the recorded filter calls);
  - `rating` → done, done on reread, attention, in the same three shapes;
  - `pending_status`: `decide_candidate` answers → `DONE`. A refusal whose
    message contains "is not a discovery candidate" → falls back to `status`
    from `pending` and is `DONE` (Review Focus 3). "no longer pending" →
    attention;
  - REAPPLY: `note` and `rating` change the fake transaction's rows;
    `pending_status` applies as `applyDecision` does for want;
  - SETTLED: true when a fresh row holds `to`; false otherwise.
- [ ] **Step 2:** `uv run --locked pytest tests/app/test_shop_edit.py -q` fails
      on the missing kinds.
- [ ] **Step 3:** implement the replays as `replayStatus` does: `withRetry`,
      `timedRequest`, then a reread.
  - `rating` updates `同人誌`.
  - `pending_status` calls
    `db.rpc("decide_candidate", {op_id, copy_id, decision: to})`, then on that
    refusal calls the `status` replay with `{id: copy_id, from: "pending", to}`.
- [ ] **Step 4:** the test file passes; so does
      `uv run --locked pytest tests/app -q`.
- [ ] **Step 5:** commit
      `shop-card-edit: note, rating and pending_status writes (plan Task 1)`.

### Task 2: The sheet, opening it, and status

**Files:**

- Modify: `app/shop/index.html`. Add
  `<dialog id="edit-sheet" aria-labelledby="edit-sheet-title">`, with a header
  (キャンセル, the fixed heading 「編集」, 保存), then the full title as the
  first line of the body (`#edit-sheet-title`, wrapping), an identifiers block,
  a status `<fieldset>`, a メモ
  `<textarea>`, and a
  成人指定 `<fieldset>` (hidden for books).
- Create: `app/shop/edit.js`.
- Modify:
  - `app/shop/app.js`: the delegated listener, keyboard, and focus return;
  - `app/shop/lists.js` and `app/shop/search.js`: `tabindex="0"` and
    `aria-haspopup="dialog"` on covered cards and on a 同人誌 `li` with a copy
    in `doujinshi_purchase_list`;
  - `app/shop/shop.css`: the sheet, and the 44 px rows;
  - `app/shop/i18n.js`: the labels.
- Test: `tests/deploy/test_shop_stack.py`, beside `test_cart_add`.

**Interfaces:**

- `edit.js` exports:
  - `openEditor(copyId, {from})`;
  - `editorRow(copyId)`, which returns the row from the sources in design D4b
    order;
  - `refreshEditor()`, called after each snapshot refresh, for D11.
- Status writes use the existing `enqueue("status", {id, from, to, label})` with
  `setLocalStatus`.

- [ ] **Step 1: Write the failing stack test
      `test_card_editor_opens_and_sets_status`,** on world `a1` (want) and
      `c.queued`:
  - A tap on a1's title opens `#edit-sheet` showing 買いたい checked, and no
    write is queued after キャンセル (`_pending` is 0). Scenarios: A tap opens
    the editor; Closed without a change. The header reads 「編集」, and the full
    title is the body's first line.
  - At 320 px in English, on a copy in the cart: no row or reason line ("Take it
    out of the cart to change this") overflows the sheet (each element's
    `scrollWidth` ≤ its `clientWidth`). In dark mode, the greyed row's text and
    its background differ (Gate 3, small points).
  - A tap on a1's cover opens `#full`, not the sheet (The cover still opens full
    size).
  - A tap on 「カゴに入れる」 puts it in the cart and opens no sheet (The cart
    button keeps its action). Then tap it again to restore.
  - On preset 古本屋, open `c.queued`, choose 買いたい, and tap 保存:
    `_await_status(... "want")` (Queued to want).
  - Offline: set a1 to 購入保留中 and tap 保存. `_pending` is 1, and after going
    online the status is `queued` and `_pending` is 0 (Changed offline).
  - A 同人誌 copy's sheet has no 長期品切れ row (Out of print is for books).
  - #457: dispatch `pointerdown` on one card, redraw the list (force a sync),
    then `click` on another copy's card. No sheet opens.
- [ ] **Step 2: Write the failing stack test `test_card_editor_conflict`:**
      update a1 to `purchased` in SQL after the sheet opens, set 購入保留中 and
      tap
      保存. 要確認 lists 「買いたい → 購入保留中」 with 購入済み, and the status
      stays `purchased` (Changed elsewhere).
- [ ] **Step 3:** run both with `-k card_editor`; they fail.
- [ ] **Step 4:** implement design D1–D4, D4a, D4b, D5 (not the cart button yet)
      and D6 (not `pending`).
- [ ] **Step 5:** both pass. Commit
      `shop-card-edit: the editor sheet and status (plan Task 2)`.

### Task 3: In the cart, and pending copies

**Files:** `app/shop/edit.js`, `app/shop/sync.js` (enqueue `pending_status` with
its local apply), and `tests/deploy/test_shop_stack.py`.

- [ ] **Step 1: Write the failing stack test `test_card_editor_cart`:** put
      `c.queued` in the cart, then open its sheet:
  - it shows カゴの中 greyed, with 「カゴから出してから変更できます」 and no
    enabled status rows;
  - メモ is editable (In the cart).
  - Tap 「カゴから出す」: the status is `queued`, the sheet stays open, and the
    rows are enabled with 購入保留中 checked (Out of the cart from the editor).
- [ ] **Step 2: Write the failing stack test `test_card_editor_pending`:**
  - **A discovered candidate:** from `_candidate_world`, scan its ISBN and open
    the result card's sheet. Only three rows show, and 「未定（新刊）」 is above
    them. Choose 購入保留中 and tap 保存: the status is `queued`, a
    `candidate_decision` row exists for the copy, and 新刊 no longer lists it.
    No 「元に戻す」 is offered (Decided from a scan result).
  - **A loaded copy:** set world `e` to `pending` in SQL (not a candidate), open
    it from 検索, choose 買いたい and tap 保存. The status is `want`, and
    nothing is in 要確認 (A loaded pending copy).
- [ ] **Step 3:** they fail. **Step 4:** implement D5's 「カゴから出す」
      (`toggleCart(row)`, then re-read the row and redraw the sheet) and D6's
      `pending` branch. **Step 5:** they pass. Commit
      `shop-card-edit: in the cart, and pending copies (plan Task 3)`.

### Task 4: メモ

**Files:** `app/shop/edit.js`, `app/shop/lists.js` (D12: the note under the ISBN
in `renderCard` and `renderDoujinshiCard`, class `note`, muted), `shop.css`, and
the tests.

- [ ] **Step 1: Write the failing stack test `test_card_editor_note`:**
  - Open a1, type 「初版帯付きを探す」 and tap 保存. The server's `notes` equals
    it, and a1's card shows `.note` with that text, muted (A note is added).
  - Clear it and tap 保存. `notes` is NULL, and the card has no `.note` (A note
    is cleared).
  - Offline, type 「A」 and tap 保存. In SQL, set notes to 「B」, then go
    online. `notes` is 「B」, and 要確認 lists the note write (A note changed
    elsewhere).
  - At viewport 390×844, focus メモ, then resize the page to 390×500. The
    header's 保存 is inside `visualViewport`, and the sheet is no taller than it
    (Review Focus 5). Red check: size the sheet from `vh` instead.
- [ ] **Step 2:** fails. **Step 3:** implement D7 and D12. **Step 4:** passes.
      Commit `shop-card-edit: メモ (plan Task 4)`.

### Task 5: 成人指定

**Files:** `app/shop/edit.js` (the 成人指定 buttons from the same `ratings` the
entry form loads, labelled by `informal_name` in `drawRating`'s order, plus
「未確認」), and the tests.

- [ ] **Step 1: Write the failing stack test `test_card_editor_rating`,** on a
      `doujinshi` fixture copy whose 成人指定 is 指定なし and unchecked:
  - The sheet shows 「未確認」, and 保存 is enabled with no change.
  - Choose R-18 (成人向け（性）) and tap 保存. The server has 成人指定
    成人向け（性）, the 同人誌 is absent from `同人誌_成人指定_未確認`, and on
    the market list its cover is in `.adult` (blurred) without a reload (Marked
    adult).
  - A second 同人誌, unchecked: tap 保存 with no change. It leaves
    `同人誌_成人指定_未確認`, and 成人指定 is unchanged.
- [ ] **Step 2:** fails. **Step 3:** implement D8 and the Gate 2 confirm rule
      (保存 reads 「確認」 while only the unchecked rating would be written):
      when unchanged but unchecked, the `rating` write has from = to. **Step
      4:** passes. Commit `shop-card-edit: 成人指定 (plan Task 5)`.

### Task 6: Undo, leaving the list, and a copy gone while open

**Files:** `app/shop/app.js` (the undo bar takes `{label, buttonLabel, undo()}`;
undo-bought passes its own), `app/shop/edit.js`, `app/shop/lists.js` (the status
× preset table for D10), `i18n.js`, and the tests.

- [ ] **Step 1: Write the failing stack test `test_card_editor_leaves_list`:**
  - On the market preset, open a `want` 同人誌, choose 購入保留中 and tap 保存.
    The card leaves the market, and the undo bar's status reads
    「購入保留中にしました（検索で表示されます）」 (A 同人誌 set to queued
    leaves the market).
  - A save that changes only a1's メモ shows 「メモを変更しました」; one that
    changes its status and メモ shows 「変更しました」, and 「元に戻す」 undoes
    both (D9, Gate 3 fix 2).
  - Tap 「元に戻す」: the copy is `want` and back on the market.
  - In 検索, find that 同人誌 again (after setting it queued once more), and
    open and change it from its `li` (design D4a).
  - **Undo after a change elsewhere** (Review Focus 4): set a1 to 購入保留中,
    set a1 to `purchased` in SQL, then tap 「元に戻す」. a1 stays `purchased`,
    and 要確認 lists the reverse write.
  - Undo-bought's existing test still passes unchanged.
- [ ] **Step 2: Write the failing stack test `test_card_editor_copy_gone`:**
      open a1's sheet, set a1 to `purchased` in SQL, and trigger a sync. The
      sheet stays open, 保存 is disabled,
      and 「この資料は変更されたため保存できません」
      shows (The copy changes elsewhere while its editor is open).
- [ ] **Step 3:** they fail. **Step 4:** implement D9, D10 and D11. **Step 5:**
      they pass, and `-k undo` passes. Commit
      `shop-card-edit: undo, leaving the list, a copy gone (plan Task 6)`.

### Task 7: Verify

- [ ] `mise run shop:version`; `uv run --locked pytest tests/app -q`;
      `mise run check`;
      `mise exec -- openspec validate shop-card-edit --strict`.
- [ ] `STACK_WORKERS=1 mise run check:stack`. Known flakes (#490's list) pass
      when rerun alone; report them as flakes.
- [ ] The PR carries the scenario → test table: all 18 scenarios, each mapped to
      the test named above.
- [ ] Post the new label keys to #423.
