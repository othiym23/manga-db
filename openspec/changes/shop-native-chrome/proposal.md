# Proposal: shop-native-chrome

Change issue: #422. Light path (docs/workflow.md): the owner may approve this
proposal, its spec deltas, `design.md` and `tasks.md` together. If the deltas
feel too many for one approval, the design can be its own gate with a light
plan. The mockups are on the design canvas (boards "Chrome-*"); they use sample
data only.

## Why

The owner shops on an iPhone, standing at a shelf. On the 2026-12-21
screenshots, the first screen of 買い物リスト is mostly chrome. In order, it
shows:

- 「漫画女神」 and ☰;
- the outbox row: 送信待ち 0, 未送信の追加 0, 最終同期 and 同期, often on two
  lines, all zero most of the time;
- three preset buttons;
- 小売店 with its label above it;
- 絞り込み.

The first card starts about halfway down. The scan button floats over form
fields while the keyboard is up. On the list:

- each card repeats what its headings already say (出版社, シリーズ);
- every card says 買いたい on a list that only holds wanted copies;
- every card shows 通常版, the default edition;
- the bold monospace ISBN outweighs the title;
- every card has a filled pastel 「カゴに入れる」, so nothing is the main
  action.

ui-audit-rules (#335) left these to "the header and menu" and "list controls"
changes. They share one set of controls (segmented controls, a status pill,
tinted buttons) and one first screen, so they are designed together here (owner,
2026-12-21).

## What Changes

- **The header names the view:** 買い物リスト, 検索, 会計, 購入履歴, 新刊,
  スキャン. 「漫画女神」 shows only on the sign-in views. The view's own heading
  is kept for assistive technology but not drawn.
- **A status pill replaces the outbox row.** The header shows one pill, only
  when something waits or needs the owner: 要確認, オフライン, 容量不足 or
  送信待ち, in that order of priority. Tapping it opens the menu.
- **The ☰ menu holds the app's state, in sections:**
  - the views;
  - 同期: the counts that are not zero, 最終同期, 同期, image saving and
    保存領域;
  - the language as a segmented control 日本語 | English;
  - サインアウト in red at the end.
- **Image saving** draws a thin progress bar along the header's lower edge. Its
  text moves into the menu. Running out of storage shows the pill.
- **The scan button hides while a text field has focus**, and returns when it
  loses focus (owner, 2026-12-21).
- **The list's controls:**
  - the presets become a segmented control on one row;
  - 小売店 and 絞り込み share one row;
  - 絞り込みを解除 appears only while a filter is set, as now.
- **On the want list, each 出版社 › シリーズ is one section heading**, which
  sticks under the header while its cards scroll. The heading is not repeated on
  the cards.
- **Cards show what is relevant:**
  - no 版表示 when it is 通常版;
  - on the list, no status when it is `want`;
  - the ISBN in regular weight, muted;
  - 「カゴに入れる」 tinted (outlined), filled only once the copy is in the
    cart.
- **The outbox row's requirements move** to the pill and the menu. "The outbox
  row fits a phone" is removed.

## Not in this change

- The scan result sheet, the label pass (the full table of label pairs), and
  新刊's layout (#420). Each reuses the controls defined here.
- The iPad layouts.
- The 要確認 section on the page, which keeps its place and its red frame: it
  holds actions.
- 絞り込み as a sheet. It stays a disclosure, with its summary drawn as a
  button.

## Impact

- `app/shop/index.html`, `shop.css`, `app.js` (header, menu, pill, scan button),
  `lists.js` (sections, cards) and `i18n.js` (new keys for the pill and the
  menu's section headings, in both languages).
- Stack tests in WebKit: the scenarios below, at 320 and 390 px, in both
  languages and both themes.
- Specs: `client/shopping-pwa` (5 added, 7 modified, 1 removed) and
  `client/app-design` (one scenario). No schema, view or loader change.
