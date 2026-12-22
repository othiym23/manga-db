# Design: shop-native-chrome

Mockups: the design canvas, boards "Chrome-Today", "Chrome-List", "Chrome-Menu",
"Chrome-Focus" and "Chrome-Dark". They are built from main's `shop.css` with an
overlay (`chrome-proposed.css`) and sample data. The yardstick is
ui-audit-rules' design.md ("The audit's yardstick"): one primary action, only
what's relevant, system controls, quiet status, the scan button stays clear, one
menu.

## Decisions

**D1. The header names the view.** The bar shows the current view's name, not
the app's.

- On iOS, the bar says where you are, and 「漫画女神」 tells the owner nothing
  they don't know.
- Each view also repeats its name as an `h2` (会計, 購入履歴, 新刊), which costs
  a line. That heading stays in the page for VoiceOver but is visually hidden.
- 新刊's count moves into the bar (「新刊 91」).
- The title is drawn at the bar's system size, 17 px bold, as an iOS inline
  title is. At that size the view's name, the pill and ☰ fit one row at 320 px
  in both languages (board Chrome-EN-320).
- The sign-in views keep 「漫画女神」.

**D2. One status pill, only when needed.**

- **What it replaces.** The outbox row shows four items and a button on every
  screen, usually all zero. iOS apps show sync state only when it is news.
- **What it shows.** The pill names one state, in this order:
  1. 要確認 N (red), for writes refused;
  2. オフライン, with the waiting count if any;
  3. 容量不足;
  4. 送信待ち N, once a write has waited more than about two seconds, so a
     normal send never flashes it.
- **Tapping it** opens the ☰ menu, which has the detail. The pill is a button
  44 px tall, drawn as a 28 px capsule.
- **Labels:** 「要確認 1」 "Attention 1", 「オフライン」 "Offline",
  「容量不足」 "Storage full", 「送信待ち 3」 "Waiting 3". The pill's budget is
  6 Japanese characters or 12 Latin, plus the count.
- **At 320 px in English,** a long view name and the pill MAY wrap the bar to a
  second row between whole controls (client/app-design).

**D3. The ☰ menu holds the app's state, in sections.** The menu stays a panel
under ☰, not a sheet. The views are what it is opened for most, and a panel
keeps them one tap away. The sections, each with a small muted heading except
the first:

1. **The views:** 買い物リスト, 検索, 会計, 購入履歴, 新刊.
2. **同期:**
   - each count that is not zero: 送信待ち (still opening to the queued
     receipts), 未送信の追加, and 要確認の追加, which shows 新刊 at the adds;
   - 最終同期;
   - image saving, while it runs;
   - 保存領域;
   - 同期, as a full-width button.
3. **The language:** a segmented control, 日本語 | English, each in its own
   language.
4. **サインアウト,** in red text, last. It is the only entry that ends the
   session.

The storage line leaves the page's foot, where nobody scrolls to it. The
NDL/JPRO credit stays at the foot.

**D4. Image saving is a bar, its words in the menu.**

- A 2 px bar along the header's lower edge shows progress, like Safari's loading
  bar. The words 「画像を保存中 120 / 840」 move into the menu's 同期
  section.
- A run that ends short because storage ran out shows the pill (容量不足) until
  the next refresh.
- A run that ends with images not downloaded says so in the menu only. The next
  refresh tries again, and nothing needs the owner.

**D5. The scan button hides while a text field has focus** (owner, 2026-12-21).

- "Text field" means an `input` that takes typing, or a `textarea`. A `select`
  opens the system picker, not the keyboard, so it does not count.
- The button returns when focus leaves the field.
- Today it covers 会計's money fields and 検索's results while the keyboard is
  up.

**D6. The presets are a segmented control.**

- Three choices, exactly one shown at a time, is what a segmented control is
  for. Three outlined buttons read as three actions.
- Each segment is a button the full 44 px tall, with the selected segment's
  white thumb drawn inside it, so no tap area shrinks (client/app-design).
- The control takes the column's width on one row. The segments are equal width
  at 320 px in both languages. If a label does not fit its segment, the label
  pass shortens the English one, and the control never wraps.
- As built (task 5.2): a segment takes a third of the row where its label fits,
  else its label's width, at 13 pt. At 320 px in English the segments are 84.7 /
  116.7 / 84.7 px ("Used bookstore" sized to its label), not equal; every other
  case is equal. #423 may still shorten "Used bookstore".

**D7. 小売店 and 絞り込み share a row.**

- The store picker is a pop-up button: the caption 小売店 on its left, then the
  chosen store and the system chevron.
- 絞り込み's summary is drawn as a button at the row's end.
- The section picker (売場) and 絞り込みを解除 appear under them only when they
  apply, as now.
- Together with D1, D2 and D6, the first card starts in the top third of a 390 ×
  844 screen. Today it starts at about 470 px (owner's screenshot, 2026-12-21).

**D8. On the want list, 出版社 › シリーズ is one sticky section heading.**

- Today the list draws an `h2` for the 出版社 and an `h3` for the シリーズ, then
  each card repeats both. On the owner's screenshot (2026-12-21),
  「ASCII Media Works」 is read four times before the first title.
- The want list gets one heading per シリーズ, 「出版社 › シリーズ」, which
  sticks under the header while its cards scroll, as an iOS section header does.
  A card under such a heading leaves out its 出版社 and シリーズ.
- The used bookstore preset groups by 出版社 only, so its heading is the 出版社
  and its cards keep their シリーズ.
- Cards in the scan result and in 検索 stand alone, so they keep every field.

**D9. A card shows only what tells copies apart.**

- **版表示:** dropped when it is 通常版, the loaders' default (migration
  20261206000350). A 特装版 beside its 通常版 still reads as different.
- **Status:** never `in cart` as text, since the button says it (today the card
  reads 「カゴの中」 above 「カゴの中 ✓」). On the list, also not `want`. The
  want list holds only wanted copies, and at the used
  bookstore 「購入保留中」 and 「調査中」 stand out as the exceptions they are.
  The scan result and 検索 always show the status, which is the answer the owner
  scanned for.
- **The ISBN:** regular weight, muted, still monospace and on one line. The
  title is what the owner reads first.

**D10. The cart button is tinted until the copy is in the cart.**

- **Style:** 「カゴに入れる」 becomes outlined in the accent, with accent text.
  「カゴの中 ✓」 is filled pink, as the pressed state is now.
- **Why:** a list of filled buttons has no primary action. The filled one now
  marks state, which is what the owner scans the list for at the till.
- **Place:** the button stays on the card's left, under the text, clear of the
  scan button's column.

## Open findings on these files

Swept 2026-12-21 (open issues naming `app.js`, `lists.js`, `index.html`,
`shop.css` or `i18n.js`):

- **#415** (新刊 can stay blank after a sync pass that doesn't end ok): **left
  open**. It is in `syncPass`'s reload of 新刊, which this change doesn't touch;
  the pill reads the same pass results.
- **#295, #362** (flaky stack tests): **left open**; no code here is on their
  path.

`triage.js` has its own `renderCard`; D8 and D9 change only `lists.js`'s, so
新刊's cards are unchanged (their grouping is #420).

## Label pairs (new keys)

| Key                | 日本語       | English       | Budget          |
| ------------------ | ------------ | ------------- | --------------- |
| `pill.attention`   | 要確認 {n}   | Attention {n} | pill: 6 / 12    |
| `pill.offline`     | オフライン   | Offline       | pill            |
| `pill.storageFull` | 容量不足     | Storage full  | pill            |
| `pill.waiting`     | 送信待ち {n} | Waiting {n}   | pill            |
| `menu.sync`        | 同期         | Sync          | section heading |
| `menu.language`    | 言語         | Language      | section heading |

The view names, 小売店, 絞り込み and the presets keep their keys. If an English
preset does not fit its segment at 320 px, task 1 records it, and the label pass
decides the shorter form.

## Risks

- **A sticky heading under a sticky header needs the header's height.** The bar
  wraps at 320 px in English (D2), so the offset is a CSS variable that `app.js`
  sets from the header's measured height on resize, not a constant.
- **The pill hides sync state that used to be visible.** The two-second delay
  keeps normal sends quiet. Offline and refused writes always show.
- **WebKit's `select`** draws its own chevron and ignores some styling. The
  pop-up button keeps the native `select`, styled only as far as WebKit follows.
  A custom chevron is used only where the system's is missing.
