# Design: shop-checkout-polish

Light path: this is the design, with no `plan.md`. The spec delta is the
authority.

## Context

The findings come from Claude Design's UI audit, board "Shop-Findings" (#446,
#447, #448). On 2026-12-24 each finding was checked against main a617d790 in
WebKit at 390×844 and 320×844 (screenshots and a table, summarized on each
issue). Two of the twelve don't need code:

- "every field stacked" partly holds: 日時 and 通貨 already share a row;
- "the store list hides behind the keyboard" can't be reproduced headless and is
  left to the iPhone (D6).

The audit also corrected one finding. #446 blamed `receipt.js:121` for the
English 日時. That formatter only splits an instant into its parts on the
store's clock, and is never shown. The English text comes from the native
`datetime-local` control (index.html:515), which follows the device's locale and
has `step="1"`, hence the seconds.

## Decisions

### D1. Two rows of two, at 390 px

The board head becomes a grid:

- 小売店, full width;
- 日時 and 通貨 (as now);
- レシート番号 and 割引プラン with 編集.

Below 360 px the grid falls back to one column for the last row, since a plan
name and 編集 don't fit in half of 320 px. _Rejected:_ everything on one row
(unreadable), and leaving it stacked (the audit's finding).

### D2. 日時 as text over the native picker

- **The visible field** is a button-styled `<output>`, with the date and time
  formatted by `Intl.DateTimeFormat`:
  - the app's language (`ja-JP` or `en-US`);
  - the store's time zone (the zone `wallParts` already uses);
  - `month`, `day`, `weekday: "short"`, `hour`, `minute`, with no seconds;
  - Japanese gives 「12月24日（木）22:21」 (the weekday in full-width brackets,
    as the spec writes it); English gives "Thu, Dec 24, 10:21 PM".
- **Picking a time:** the `datetime-local` input stays in the form, as the value
  the board records, without `step="1"`. A tap on the text calls
  `input.showPicker()` where the browser has it (Safari 16.4 and later; the
  floor is 16.7), and otherwise focuses the input. `change` redraws the text.
- **The input is hidden visually** but kept in the accessibility tree, labelled
  「日時」, so VoiceOver can still reach it.

_Rejected:_ `lang="ja"` alone, since WebKit's control follows the device region,
not the element's `lang` (to be confirmed on the iPhone if the owner picks it);
and a hand-made picker (out of scope).

### D3. 編集 hidden, not disabled

`cart.js` sets `edit-plan.hidden` where it now sets `.disabled`, from the same
test (`/^[0-9]+$/` on the plan's value). The cell keeps its width when 編集 is
hidden, so the plan menu doesn't jump.

### D4. A board line shares the card's cover and mark

- **A shared helper:** lists.js's `renderCard` chooses
  `coverOf(row) ?? amazonOf(row)` and `markOf(row)`, all three exported from
  cache.js. Export lists.js's `addImage(node, image, className)`, so the board's
  copy lines make the same choice and draw it the same way, from the same cache.
- **Lines with no row:** an ISBN-only line has no copy row, so its cover stays
  `coverNode(isbn)` (Amazon). When the device's data knows the ISBN's volume,
  its 書影 and mark come from there.
- **Type:** the title keeps weight 700. The ISBN goes from 600 monospace to
  normal weight, a smaller size, and `--muted`.

The same helper is what #521 would use for 同人誌 covers.

### D5. 「カゴから外す」 as an outlined button

The app's plain `button` style (shop.css:302), the outlined one 「会計をクリア」
uses, kept at the line's 32 px height. This drops the link override at
shop.css:299-301. Owner question 1; if the link is kept, D5 and its scenario are
dropped.

### D6. The plan form in a `<dialog>`

- **The sheet:** `#plan-form` moves into `<dialog id="plan-sheet">`, built like
  `#bought-sheet`: a modal opened with `showModal()`, bordered and rounded like
  it, but as wide as the screen less 1 rem on a phone, with a scrolling body.
  The `cancel` event covers the dismiss gesture and Escape. 「保存」 closes it
  after a successful save, and a refused save keeps it open with the message
  inside.
- **The note:** the メモ's second 「空欄で保存すると削除」 goes. The one note
  moves to the form's foot as `planBlankDeletes`, "Fields left blank are removed
  when saved", under a key of its own (#423).
- **The keyboard:** the sheet's body scrolls, and a focused field or the opened
  `<details>` calls `scrollIntoView({ block: "nearest" })` on the
  `visualViewport`'s `resize`. Only the iPhone can show the keyboard, so this is
  a Gate 4 check.

### D7. The purchase list's quiet text

- **The statuses:** `#purchase-list .status` changes from `--accent-text` to
  `--muted`, as the tax and discount on the same line are.
- **The open purchase:** `.purchase-detail` keeps its background and loses its
  border.
- **The line's text:** the ISBN uses the muted secondary size. `purchases.js`
  writes the trail as `${statusLabel(prior)} → ${statusLabel(now)}`, or the
  status now alone (owner question 3); the `atRecording` and `nowStatus` keys
  become unused and are removed.

## Risks / Trade-offs

- **`showPicker()` throws** if it isn't called from a tap. It is called only
  from the text's `click`, and a `catch` falls back to `focus()`.
- **A hidden `datetime-local` on iOS** may not open from `showPicker()`. If the
  iPhone check fails, the fallback is the input laid over the text at zero
  opacity, so the tap lands on it.
- **Moving `#plan-form` into a `<dialog>`** changes its place in the DOM. The
  tests and cart.js find it by id, so only the open and close calls change.

## Migration Plan

None: client only. `deploy:sync` ships it, and rollback is the previous shop (no
IndexedDB change).
