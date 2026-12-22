# Proposal: shop-scan-verdict

Change issue: #431. Light path suggested (docs/workflow.md): client only,
undoable, and the mockups carry it. The boards are on the design canvas
("Scan-*"), with sample data.

## Why

Scanning at a shelf asks one question: should I pick this up? Today the result
answers it in a line of bold text under the ISBN row, and the line looks
different for each answer:

- 「所蔵済み」 in accent text;
- 「買いたい」 as a status under a card;
- 「未登録」 above a row of three status buttons.

Nothing tells "you own this" from "you want this" at a glance, under shop
lighting, with the book in the other hand. Other problems:

- 「文字で読む」 and the field's 「ISBN」 caption each take a row of their own,
  which pushes the result down to about 580 pt of 844 (owner's screenshots,
  2026-12-22).
- An owned result's 「カゴに入れる」 is a plain button, unlike a card's.
- A result with no card leads with its ISBN in bold, above the title.
- An owned result gives no hint of what is owned (本棚, 箱詰, how many).
- The add's status is three outlined buttons. That choice is what a segmented
  control is for (shop-native-chrome D6).

## What Changes

- **The result leads with its verdict:** one band, with an icon and the
  verdict's word. Each verdict has its own icon shape, and the bands differ in
  fill, not hue alone.

  | Verdict                                                  | Band             |
  | -------------------------------------------------------- | ---------------- |
  | 所蔵済み                                                 | ink              |
  | 買いたい                                                 | the owner's blue |
  | カゴの中                                                 | pink             |
  | 購入保留中, 調査中 and the other listed statuses         | grey             |
  | 未登録                                                   | outlined         |
  | 追加待ち, 記録あり（リスト外）, データベースにありません | muted            |

- **An owned result says what is owned:** the owned copies' statuses, with a
  count when more than one copy has a status (「本棚 ×2 · 箱詰」).
- **Under the band:**
  - a listed result shows its cards, as now, less the status the band already
    names;
  - any other result shows the title, then the ISBN in regular weight, muted.
- **The add's status is a segmented control,** and 「追加」 is the only filled
  control on the result.
- **「文字で読む」 sits on the camera,** as a capsule over its lower edge, and
  the 「ISBN」 caption above the field is no longer drawn. The ISBN row follows
  the camera directly, and the result follows the ISBN row.

## Not in this change

- **Covers and 結合商標 on an owned or known result:** `isbn_holding` and
  `isbn_lookup` don't return them. That needs a view change, filed as its own
  issue.
- **The labels' wording** (the label pass, #423). The verdicts use today's keys,
  and one new key: the copy count.
- **The 会計 board's own scan flow** (「会計に追加します」), which keeps its
  behaviour and gets the same band.

## Impact

- `app/shop/scan.js` (renderVolume, renderIssues, issueLines), `adds.js`
  (statusChoice's class), `shop.css`, `index.html` (「文字で読む」's place) and
  `i18n.js` (one key pair).
- Stack tests in WebKit: the scenarios below, at 320 and 390 px, in both
  languages and both themes.
- Specs: `client/shopping-pwa`, 4 requirements added and 1 modified ("Buttons
  share one size; statuses are labels"). No schema change.
