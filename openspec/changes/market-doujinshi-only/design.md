# Design: market-doujinshi-only

**Gate approved by the owner on 2026-12-23 (light path: proposal, spec delta,
design and tasks together).** Answers: 1. yes, one 「カゴの中」 group above
the サークル groups; 2. the filter unchanged, as recommended; 3. the generic
empty state. The REMOVED+ADDED delta shape and the overlap with doujinshi-entry
needed no owner decision.

Light path. D1 and D3 are the owner's decisions of 2026-12-23; D2 and D4–D6 are
proposals for the gate.

## Decisions

### D1. The presets' statuses

`PRESETS` in `app/shop/lists.js` becomes:

```js
want: ["want", "in cart"],
used: ["want", "queued", "research", "out of print", "in cart"],
market: ["in cart"],
```

`rowsFor` and `doujinshiRowsFor` are unchanged: the market's book rows are its
cart copies, and its 同人誌 rows are still `DOUJINSHI_STATUSES` (`want`,
`in cart`, `pending`) in `compareDoujinshi` order. The used bookstore keeps its
order (`compareRows`: 出版社, 著作, 巻次), so an `out of print` copy is shelved
among its 出版社's wanted copies, showing its status (shop-native-chrome D9
shows any status but `want` and `in cart` on the list).

Not changed: `scan.js`'s `CARTABLE` already includes `out of print`, so
「＋ スキャンして追加」 carts an out-of-print copy at the used bookstore as
before.

### D2. Cart books at the market: one group, above the 同人誌 (proposed)

At the market, `renderList` puts the cart books in one `section.group` headed
`h2.group-cart`, 「カゴの中」 / "In cart" (the existing `status.in cart` label),
before the サークル groups. Inside it the cards keep the market's order
(`compareRows("market")`: 出版社, 著作, 巻次). The heading names no 出版社, so
the cards name theirs (`named: []`, where the 出版社 groups pass `NAMED_USED`).
The want list and the used bookstore keep their 出版社 groups, cart copies
included.

The alternative was to keep 出版社 groups at the market as today. With a few
cart books, a heading per 出版社 is noise, and 「カゴの中」 says why a book is
on a 同人誌 list at all.

Consequences, which the owner accepted in deciding to keep cart books:

- **A book left in the cart from an earlier store shows at the market too.**
  Checkout records the cart's copies as bought, which takes them out of
  `in cart` (spec: Checkout records the purchase), so a book is left there only
  when a checkout was not finished.
- **A circle's commercial book that isn't recorded** reaches the cart as it does
  in a store. A scan or a title search shows a listed copy as the list's card,
  with its cart button (`scan.js` header, `listedCopies`; `search.js` header,
  `searchTitles`, #268), so a recorded copy in any status the scan lists can be
  carted and then shows in the cart group. An owned volume is carted with
  「カゴに入れる」 on its result (`shop:cart-owned`, `scan.js` lines 811–816 and
  873–882). An ISBN the data doesn't hold goes on the 会計 board as an ISBN-only
  line through 「＋ スキャンして追加」 (`boardCopy` in `scan.js`,
  receipt-details D26; spec: Checkout records the purchase). Such a line is on
  the board, not the list, so it doesn't show in the cart group. An add from a
  scan's "not found" result is `want` by default and so not listed at the
  market.
- **Buying at the event is tracked in #481** (one 購入 per event day in
  購入履歴, with prices). This change doesn't touch the 会計 board or
  「購入済みにする」.

### D3. 同人誌 are still grouped by サークル

`compareDoujinshi` and the `h2.group-circle` groups are unchanged, including
doujinshi-entry D17's `pending` after `want`. The spec adds a scenario that pins
it with a cart group in front.

### D4. The filter at the market: unchanged (proposed)

The store filter layer applies to book rows only, and never to 同人誌
(`doujinshiRowsFor`'s comment, doujinshi-entry). At the market the book rows are
now only the cart copies, so its 絞り込み chips are drawn from them
(`renderFilter` reads the preset's rows), and with an empty cart every chip
group is hidden. The 小売店 picker matters still: the 会計 board's store is
prefilled from it (`prefillBoard` in `cart.js`; spec: Checkout records the
purchase), so it stays.

One edge: a chip or 売場 chosen at a bookstore and left on hides a cart book
that doesn't match it at the market. 「絞り込みを解除」 shows then, as on any
preset. The alternative, not applying the filter at the market, also means
changing "Store filter layer" ("Over any preset"), so it is a gate question.

### D5. 「同人誌を登録」 and the empty state: unchanged

`#add-doujinshi` stays at the foot of the market's list (doujinshi-entry D13),
after the cart group and the サークル groups; with the books gone it is reached
without paging. The empty state `#empty` (「該当する資料はありません」) shows
when the market has neither cart books nor wanted 同人誌, with the button below
it, as today. A market-specific message (e.g. 「ほしい同人誌はありません」)
would be a new label for #423's pass for little gain.

### D6. Open findings on the files touched

`gh issue list --state open` for `lists.js`, `app.js`, `preset`, `market` and
即売会, 2026-12-23:

- #430 (audience terms reach only magazines, so 絞り込み can't offer 少女): left
  open, a data issue, not the market.
- #456 (`prefs` writes not awaited, including `preset` and `filter`): left open;
  this change writes no new pref.
- #423 (label pass): left open; D2 reuses an existing label.
- #458 (one language setting for shop and desk): left open, unrelated.
- #481 (event purchases), #482 (undo 「購入済みにする」), #312, #305: left open;
  the event's buying, not its list.
