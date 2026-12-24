# Proposal: shop-checkout-polish

**Light path** (docs/workflow.md § The light path): the proposal, the spec
delta, a short `design.md` and `tasks.md` are approved together at one gate. No
`plan.md`. No migration. No NDL request.

## Why

Claude Design's UI audit (board "Shop-Findings") found clutter and
inconsistencies on the 会計 board, its plan form and 購入履歴 (#446, #447,
#448). An audit on 2026-12-24 checked each finding against main (a617d790,
WebKit at 390 and 320 px; the results are on each issue). Ten of the twelve
findings still hold:

- the board's 日時 shows the phone's English format, with seconds;
- 編集 sits disabled beside an empty plan;
- each line leads with a bold ISBN, and shows Amazon's cover but no 結合商標;
- the plan form opens inline and pushes the board down, and says
  「空欄で保存すると削除」 twice;
- in 購入履歴, 持ち帰り済み reads like a link, and an opened purchase boxes
  every line's ISBN and status trail.

The board is used at the till, so it should read at a glance.

## What Changes

- **会計 board fields:** レシート番号 and 割引プラン share a row on a phone 390
  px wide (日時 and 通貨 already do); at 320 px they stay stacked (design D1).
- **日時:** shown in the app's language, on the store's clock, to the minute,
  with no seconds (D2; owner question 2).
- **「編集」:** shown only while a plan is chosen, instead of disabled (D3).
- **Board lines:** read like a list card (D4).
  - The title comes first, and the ISBN is small and muted.
  - The cover is the stored 書影 when the device has one, else Amazon's.
  - The 結合商標 shows when known.
- **「カゴから外す」:** a small outlined button, not an underlined link (D5;
  owner question 1).
- **The plan form:** opens as a sheet (a `<dialog>`, like 「購入済みにする」's
  sheet), with 「空欄で保存すると削除」 said once (D6). The store list stays
  above the keyboard; that is checked on the iPhone.
- **購入履歴:** 持ち帰り中 and 持ち帰り済み are plain muted text. An opened
  purchase's lines lose their bordered box but keep their own background, which
  the spec requires. Each line's ISBN is muted, and its status trail is one
  short line (D7; owner question 3).

Out of scope: #449 (検索 results). The audit found its four findings fixed for
copy matches; the rows that are left without covers (owned, 同人誌, adds,
circles) are a separate question, partly #521.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: ADDED "The 会計 board reads at a glance", "The plan
  form opens as a sheet" and "Purchase statuses and lines read as plain text".

ADDED, not MODIFIED: the current requirements ("Checkout records the purchase",
"Discount plans are managed in the app", "Recorded purchases are listed on their
own view", "A purchase's lines are shown on tap") say what is shown, not how it
looks, and nothing here contradicts them. In particular, an opened purchase
still shows each copy line's ISBN and both statuses, on a background of its own.

## Impact

- `app/shop/index.html`: the board head, the line template, the plan form moved
  into a `<dialog>`, one hint removed.
- `app/shop/shop.css`: board rows, line type, the remove button, the
  purchase-list status and detail.
- `app/shop/cart.js`: 編集's visibility, the line's cover and mark, the 日時
  display, opening and closing the plan sheet.
- `app/shop/purchases.js`: the status trail's text.
- `app/shop/lists.js`: export the cover and mark choice that `renderCard` uses,
  so the board can share it.
- `app/shop/i18n.js`: the 日時 format, and the plan form's one hint under a key
  of its own.
- Tests: the existing stack tests for these views (`test_purchase_list`,
  `test_plan_form`, `test_checkout_remove_line`, `test_checkout_totals`), plus
  one new layout test.
- Label pass #423: the new hint key, the shortened trail, and the 日時 format,
  posted on approval.

## Owner questions

Answered 2026-12-24: "approved", so each recommendation stands (1: the button;
2: a; 3: a).

1. **「カゴから外す」:** a small outlined button (recommended), or keep the
   underlined link? shop.css calls it "the board's lone remove link" on purpose.
2. **日時:** (a, recommended) a text line in the app's language, such as
   「12月24日（木）22:21」 or "Thu, Dec 24, 10:21 PM", with the phone's own
   picker opening on tap; (b) only `lang="ja"` on the native control, which is
   cheaper but may still show English on an English-region iPhone; or (c) leave
   the native control and only drop the seconds.
3. **購入履歴 status trail:** (a, recommended) one muted line, 「買いたい →
   購入済み」, without the 「記録時」/「現在」 labels, and only the status now
   when nothing was captured at recording; or (b) keep the labels and only
   remove the box.
