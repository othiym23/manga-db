# Design: shop-card-edit

Change issue: #537. Gate 1 approved 2026-12-24, taking every recommendation.
This design replaces the Gate 1 stub. It folds in the owner's choice of approach
A and a Claude Design review the owner endorsed (2026-12-24, points R1–R7
below). Claude Design will draw the sheet from this draft for the later gates.

## Intent

Once 新刊 has decided a volume, nothing in the shop can change its status. The
owner wants to tap a card and change what the app can change safely as it
stands: the copy's status, its メモ, and a 同人誌's 成人指定. It is mainly for
the owner, in shops and at Comiket, often offline, on an iPhone at 320–430 px
and sometimes on the iPad split.

**Anti-goals.** Each of these would be a failure even if the editor worked:

- an edit lost, or applied over a change made elsewhere, instead of going to
  要確認;
- an editor that a sync redraw closes or moves mid-edit (#457);
- a tap meant for the cover, the cart button or 「購入済みにする」 that opens
  the editor instead;
- a way to delete a copy (見送り) from a card.

## Approaches

- **A. A sheet over the list (chosen by the owner).** A `<dialog>` like the
  existing bought sheet and settle dialog. The app already handles their focus,
  their keyboard and their place in the iPad split. A sync that redraws the list
  behind the sheet can't disturb it, and a mistaken tap only opens something you
  dismiss.
- **B. The card opens in place.** Rejected: every sync pass redraws the list
  (lists.js), so an open card would close or move under the finger, which is
  #457 again.
- **C. A screen of its own,** like 同人誌を登録. Rejected: too heavy for what is
  mostly a two-tap status change.

## The sheet

```text
┌─────────────────────────────────────┐
│ キャンセル     SPY×FAMILY 6     保存 │  ← header (R2)
├─────────────────────────────────────┤
│ 集英社 · ジャンプコミックス          │
│ 9784088825458                       │
│ 状態                                │
│   買いたい                       ✓  │  ← 44 px rows (R1)
│   購入保留中                        │
│   調査中                            │
│   長期品切れ                        │
│ メモ                                │
│ ┌─────────────────────────────────┐ │
│ │                                 │ │
│ └─────────────────────────────────┘ │
└─────────────────────────────────────┘
```

**D1. One `<dialog id="edit-sheet">`.** It holds one form, reused for every
card, and is opened with `showModal()`. The header row is キャンセル (start),
then the fixed short title 「編集」 / "Edit", then 保存 (end, primary) (R2). A
real title there would be cut off at 320 px, against "every value in full" (Gate
3 fix 1). With the keyboard up for メモ, the buttons stay above it. Below the
header:

- the full title (`著作の優先タイトル` + 巻次, or the 同人誌's title) as the
  first line, wrapping as needed, which also names the dialog
  (`aria-labelledby`);
- the card's identifiers as text: 出版社, シリーズ, ISBN (or the 同人誌's
  circles and event);
- the status section;
- メモ;
- for a 同人誌, the 成人指定 section.

On a phone the sheet runs full width from the bottom, and is no taller than the
visual viewport: its height is set from `visualViewport.height` (and updated on
the viewport's `resize`), not from `vh`, so the on-screen keyboard shrinks it
and the header stays visible (Gate 3 fix 3). On the iPad split it is centred, at
most 480 px wide. Escape and
キャンセル close it without writing.

**D2. Status as a list of rows, not segmented buttons (R1).** At 320 px, four
Japanese segments barely fit, and the English labels don't. Each status is a row
44 px tall: a radio input styled as a row, with a check on the chosen one. They
fit any width and either language.

- **Rows offered:**
  - 買いたい, 購入保留中 and 調査中;
  - 長期品切れ only for a book copy that isn't `pending` (D6).
- **The current status:** checked when it is one of the rows. Otherwise it is
  shown as one greyed row with the reason (R1, D5):
  - カゴの中: 「カゴから出してから変更できます」;
  - 購入済み and the owned statuses: 「購入の記録で管理されています」.

  The copy's place is visible either way.

- **A `pending` copy:** no row is checked, and a line 「未定（新刊）」 sits
  above the rows.

**D3. One save.** Changes are held in the form until 保存. Nothing is written as
a row is tapped. 保存 queues one write per changed field: status
(D6), メモ (D7),
成人指定 (D8). Then the sheet closes. 保存 is disabled until something differs
from the values the sheet opened with, so opening and closing writes nothing
(spec "Closed without a change"). The writes go in the order
status, メモ, 成人指定, through `enqueue`, so the outbox keeps them in order.

## Opening it

**D4. Which taps open it.** The app's click listener opens the editor for a tap
inside an `article.card` that isn't on any of these:

- an `img` (the full-size view keeps those: the `FULL_SIZE` list,
  app.js:1414-1438);
- a `button`, `a`, `input`, `label` or `[role=button]`;
- a card in 新刊's list pane (新刊 has its own decisions).

The covered cards are the shopping list (`renderCard`), 検索's copy cards, the
scan result's copy card (`resultCard`) and the market 同人誌 card
(`renderDoujinshiCard`). Held, owned and add cards in 検索, and the 会計 board,
don't open it.

**D4a. A 同人誌 in 検索 (builder check; my call).** 検索 draws a 同人誌 as an
`li[data-doujinshi-id]`, not a card, and one 同人誌 can have several copies. A
tap on that `li`, with the same exclusions, opens the editor for the 同人誌's
copy in `doujinshi_purchase_list`. That view holds every want-list status
(pending, research, queued, want, in cart, proxy request, ordered), with the
copy's `notes` and the 同人誌's `成人指定`. With more than one such copy, it
opens the lowest copy number. A 同人誌 with no copy there (owned only) doesn't
open the editor. So a 同人誌 set to 購入保留中 can always be found in 検索 and
moved back, as D10's announcement promises. The `li` gets `tabindex="0"` and
`aria-haspopup="dialog"` like the cards.

**D4b. Which rows the sheet reads (builder check; my call).** The sheet reads
the copy from the device's sources by `個別資料_id`, in this order:

1. `shop_copy`, for listed books;
2. `doujinshi_purchase_list`, for 同人誌 copies;
3. `shop_pending_copy`, for pending books. It carries `notes`, so a scan's or
   検索's unlisted pending row takes its メモ from there.

These three are the editor's sources. メモ's local apply, REAPPLY and SETTLED
cover all three (`shop_pending_copy` added beside COPY_SOURCES for the `note`
kind), and D11's "gone" check looks in all three. A copy found in none of them
(an online scan of a copy the snapshot doesn't have yet) opens with メモ
read-only and the line 「同期後に編集できます」; status still works, because the
row from the scan carries its status.

- **Scrolls and shifting lists (#457).** A scroll doesn't produce `click`, so
  only the list-shift case remains. The listener remembers the card under
  `pointerdown` (by `data-copy-id`) and opens the editor only if `click` lands
  on the same copy. A redraw that moves another card under the finger then opens
  nothing.
- **Keyboard.** Each covered card gets `tabindex="0"` and
  `aria-haspopup="dialog"`. Enter or Space on the card opens the editor.
- **Focus.** On close, focus returns to the card with the same copy id, which
  may be a new node after a redraw. If the card has left the list, focus goes to
  the list.
- **R7, the affordance:** there's no chevron. The editor is the owner's, and the
  owner knows cards can be tapped. Gate 2 may ask for one; it would be a
  CSS-only addition at the card's trailing edge.

## The writes

**D5. Editable statuses.** The status rows are enabled when the copy's status is
`want`, `queued`, `research`, `out of print` (books) or `pending`.

- **`in cart`:** the sheet shows the greyed row, plus a 「カゴから出す」 button
  (R3). The button calls the existing `toggleCart(row)`, so the copy returns to
  its earlier status with the cart store's bookkeeping. The sheet then redraws
  from the new row, with the rows enabled.
- **Any other status:** the greyed row only.
- **メモ and 成人指定** stay editable whatever the status.

**D6. Status writes.**

- **Not `pending`:** the existing `status` kind, `{id, from, to, label}`, with
  `setLocalStatus` as its local apply. It is the cart's compare-and-set, with
  REAPPLY, SETTLED and the attention reason `{from, to, actual}`. Nothing in
  sync.js changes for it.
- **`pending`:** a new kind, `pending_status`, `{copy_id, to}` with to ∈ want,
  queued, research. 見送り is never offered (R4); it stays in 新刊, which asks
  first. The phone can't tell offline whether a pending copy was discovered,
  because no snapshot says so. So the replay tries
  `decide_candidate(op_id, copy_id, to)` first, which is idempotent by op_id.
  - If that refuses with 「is not a discovery candidate」, the copy was loaded
    from Airtable (#310): the replay falls back to the `status` compare-and-set
    from `pending`.
  - If it refuses with 「no longer pending」, the entry goes to attention, as
    `triage` does.

  Its local apply is `applyDecision`'s non-dismiss branch for a copy in the
  snapshot, or `addLocalCopy` for an unlisted scan or 検索 row, as `toggleCart`
  does. That way the copy joins its list at once. REAPPLY is the same, and
  SETTLED is `SETTLED.status` with `to`. No migration: `decide_candidate` is
  INVOKER, and the owner may already update `個別資料.status`.

**D7. メモ: a new kind, `note`, `{id, from, to}`.** `from` and `to` are text or
null; an all-blank value is stored as null. The replay is
`UPDATE 個別資料 SET notes = to WHERE id = id AND notes IS NOT DISTINCT FROM from`.
PostgREST has no IS NOT DISTINCT FROM, so it uses `.is("notes", null)` when
`from` is null and `.eq("notes", from)` otherwise. Its outcomes mirror
`replayStatus`:

- rows back: done;
- none, but a reread finds `to`: done;
- otherwise attention, with `{from, to, actual}`.

Local apply, REAPPLY and SETTLED read and write `notes` in COPY_SOURCES as the
`status` kind does `status`. The owner already has UPDATE on the column.

**D8. 成人指定: a new kind, `rating`, `{doujinshi_id, from, to, label}`.** The
values are 成人指定 names, offered from the vocabulary the entry form loads,
labelled by `informal_name` in the same order (entry-form.js `drawRating`). The
replay is `UPDATE 同人誌 SET 成人指定 = to WHERE id AND 成人指定 = from`. Its
outcomes are the ones D7 gives. The existing `clear_unchecked_rating` trigger
clears the unchecked mark on the server.

- **Local apply:** sets `成人指定` on every `doujinshi_purchase_list` row and
  every `同人誌_一覧` row of that 同人誌. Every view then re-blurs or un-blurs
  at the next draw (spec "Marked adult").
- **No flag to keep in step:** the views compute "adult" from the row's
  成人指定 name with `isAdult` (entry.js, JPRO codes 03 and 04), through the
  `adult` function app.js passes to `setDoujinshiImages`. The apply only has to
  change the name and redraw.
- **A reveal:** a cover the owner tapped clear stays clear until the view or the
  preset changes (#539, #540). Opening the sheet over the list is not a view
  change, so the sheet's thumbnail stays clear after a change to an adult
  rating. The reveal set (lists.js) is keyed by 同人誌 id, and the change
  doesn't touch it.

**D9. Undo.** After 保存, the undo bar (undo-bar) names what changed (Gate 3 fix
2): 「状態を変更しました」, 「メモを変更しました」 or
「成人指定を変更しました」 when one field changed, and 「変更しました」 when
more than one did. Its 「元に戻す」 button shows for 8 s, held while focused or
pressed, as today, and undoes everything that save did. Its undo queues the
reverse writes: `status` from the new value back to the old one, `note`
likewise, and `rating` likewise. Each is a compare-and-set, so an undo after a
change elsewhere goes to 要確認 like any other write.

- **Generalised bar:** the bar's button and label become per-use. Undo-bought
  keeps 「買いたいに戻す」, and its scenarios don't change.
- **`pending_status`:** a decision can't be undone (`decide_candidate` has no
  reverse), so there is no undo. The bar shows only the announcement (D10).

## The list, and syncs

**D10. A card that leaves its list.** After 保存 the list redraws from the
device's rows, as after a cart tap. If the copy is no longer on the list or
preset on screen, the announcement names its new status and where it can be
found. It goes through the undo bar's live region, or the list's when there's no
undo. For example:

- a 同人誌 set to queued: 「購入保留中にしました（検索で表示されます）」;
- a book set to queued on
  the 買いたい preset: 「購入保留中にしました（古本屋で表示されます）」.

The text comes from a table of status × preset. The default is
「〜にしました（検索で表示されます）」. The bar's text is composed once, so it
does not re-translate if the language changes during its 8 s (accepted).

**D11. A sync while the sheet is open (R6).** The sheet keeps the values it
opened with, and 保存 compares against those. A change made elsewhere meanwhile
goes to 要確認 through the compare-and-set. If a refresh removes the copy from
every source while the sheet is open (bought elsewhere, dismissed, deleted):

- the sheet stays open, and 保存 is disabled;
- a line 「この資料は変更されたため保存できません」 explains why. It covers a
  change on another device and one in another tab of this device (Gate 3, small
  point);
- キャンセル closes it.

The check runs after each snapshot refresh, while the sheet is open.

**D12. メモ on the card (R5).** When a copy's `notes` isn't blank, `renderCard`
and `renderDoujinshiCard` show it under the ISBN, in full and in muted text
("Cards show every value in full"). The scan's `resultCard` and 検索 reuse
`renderCard`, so they show it too. There is no separate note affordance.

## Successors

Two side effects of a status edit change nothing in code, but are worth knowing:

- **The next released volume.** `release_pending_copies` makes it `want` or
  `queued` from the nearest earlier volume, so a status edit changes how a later
  volume is released.
- **`modified_at`.** A status edit updates it, so the copy's current
  `copy_release` row stops being current. A 新刊 decision still queued for that
  copy then goes to attention as handled elsewhere.

## Spec delta adjustments (for Gate 2)

R3, R4 and R6 refine three Gate 1 requirements. This design changes the delta to
match, and Gate 2 approves both:

- **"Some statuses are shown but not changed in the editor":** a copy in the
  cart also gets 「カゴから出す」, which returns it to its earlier status and
  leaves the sheet open.
- **"A discovered pending copy's status is a 新刊 decision":** the sheet offers
  only 買いたい, 購入保留中 and 調査中 for a `pending` copy, never 見送り or
  長期品切れ.
- **A new scenario under "A tap on a card opens its editor":** a copy removed by
  a sync while its editor is open leaves the editor open, with 保存 disabled and
  a line saying why.

## Labels (new i18n keys, ja / en)

| Key                            | ja                                     | en                                       |
| ------------------------------ | -------------------------------------- | ---------------------------------------- |
| `edit.title` (accessible name) | 資料を編集                             | Edit item                                |
| `edit.status`                  | 状態                                   | Status                                   |
| `edit.note`                    | メモ                                   | Note                                     |
| `edit.rating`                  | 成人指定                               | Rating                                   |
| `edit.save`                    | 保存                                   | Save                                     |
| `edit.confirm`                 | 確認                                   | Confirm                                  |
| `edit.heading`                 | 編集                                   | Edit                                     |
| `edit.outOfCart`               | カゴから出す                           | Take out of cart                         |
| `edit.inCartHint`              | カゴから出してから変更できます         | Take it out of the cart to change this   |
| `edit.ownedHint`               | 購入の記録で管理されています           | Set by its purchase                      |
| `edit.pendingHint`             | 未定（新刊）                           | Undecided (新刊)                         |
| `edit.gone`                    | この資料は変更されたため保存できません | This copy has changed; it can't be saved |
| `edit.noteLater`               | 同期後に編集できます                   | Editable after the next sync             |
| `edit.unchecked`               | 未確認                                 | Unchecked                                |
| `undoBar.status`               | 状態を変更しました                     | Status changed                           |
| `undoBar.note`                 | メモを変更しました                     | Note changed                             |
| `undoBar.rating`               | 成人指定を変更しました                 | Rating changed                           |
| `undoBar.edited`               | 変更しました                           | Changed                                  |
| `undo`                         | 元に戻す                               | Undo                                     |
| `moved.*`                      | 〜にしました（…で表示されます）        | Set to … (shown in …)                    |

Status names reuse `status.*`. キャンセル reuses `cancel`. The new keys are
listed for #423.

## Testing

- **Stack tests** extend the existing worlds in
  `tests/deploy/test_shop_stack.py` rather than building new ones. One editor
  test per requirement, run in WebKit, online and offline where the spec says
  so.
- **Unit tests** in `tests/app/`:
  - the `note`, `rating` and `pending_status` replays (both branches, and
    attention);
  - their REAPPLY and SETTLED rules.
- **Red checks** disable only the fix.

## Left to the builder

- **The look:** the sheet's spacing and colours, from `shop.css`'s variables,
  pending Claude Design's drawings.
- **The CSS for rows** (radio inputs styled as rows), within D2.
- **The status × preset table** for D10's wording, from lists.js's presets.

## Gate 3 changes (owner and Claude Design, 2026-12-24)

- **Fix 1:** the header's title is 「編集」; the full title is the first line
  below it (D1).
- **Fix 2:** the undo bar names what changed (D9).
- **Fix 3:** the sheet's height follows `visualViewport`; the keyboard test
  shrinks the viewport itself, and Gate 4 checks it on the iPhone (D1; plan Task
  4; tasks.md 3.3).
- **Small points (my calls):**
  - With an unchecked 成人指定 and nothing else changed, 保存 reads
    「確認」 / "Confirm".
  - Task 2 adds a 320 px English check and a dark-mode check of the greyed rows.
  - The "gone" line reads 「この資料は変更されたため保存できません」 (D11).

## Questions for the owner (Gate 2)

Answered 2026-12-24: the owner approved Gate 2, taking the recommendation on
each question below.

1. **Confirming an unchecked 成人指定 (builder check).** Many 同人誌 carry a
   成人指定 the load defaulted, marked unchecked
   (`同人誌_一覧.成人指定_未確認`). Recommended: the sheet
   shows 「未確認」 beside the 成人指定 choices, and
   保存 is enabled while it is unchecked even if the value is unchanged. 保存
   then writes the same value, which the trigger reads as checked, so the mark
   clears. That makes the sheet the one-at-a-time way to confirm ratings, with
   #212 the bulk way. The other choice: 保存 only when the value changes, so
   confirming 指定なし stays with #212.

2. **The affordance (R7).** No chevron on cards (recommended), or a small
   chevron at each card's trailing edge.
3. **Undo after an edit (D9).** The undo bar with 「元に戻す」 for status, メモ
   and 成人指定 edits (recommended), or no undo, with edits reversed in the
   editor.
