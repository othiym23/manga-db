# Design: receipt-details (Gate 1 stub)

This is the stub `/opsx:propose` leaves for Gate 1 (docs/workflow.md step 1):
the decisions already made with the owner, and the questions left open. Step 2
replaces it with the design.

## Decisions made (owner, 2026-12-16)

1. **Dollar receipts on the 会計 board.** Line prices, the receipt total and the
   tax are in dollars for a dollar receipt. `shopping-pwa` listed "USD
   purchases" as a non-goal; this change takes it up.
   - **Superseded in part (owner, 2026-12-16):** not separate `_usd`/`_jpy`
     columns at receipt level. See decision 8.
2. **Per line: the list price and a discount amount, with its name as printed**
   (for example the member discount, "PROM DISC. 10%"), so savings can be summed
   per store or program and per year.
3. **Tax apart from the total.** First as `tax_usd` beside `tax_jpy`; now
   per-rate tax rows in the receipt's currency (decision 8, Q13).
4. **Per line, the copy's status just before the purchase,** or that the ISBN
   named a known volume with no listed copy, or that it was unknown (the line
   became a queued add). `record_purchase` fills it in; it is a stored fact, and
   the owner enters nothing. A view derives the kinds: planned; tracked series
   not yet on the list (`pending`); known volume not on a list; unknown ISBN,
   split once the add is processed into "missed new volume of a followed series"
   and "impulse (not a followed series)". A receipt entered after the fact gets
   the status at entry time.
   - The "known volume, no listed copy" kind is Claude's addition: an ISBN line
     can create a second copy of a volume whose copy is `shelved` (or
     `digital-only`), and that is neither planned nor unknown. Check at Gate 1.
5. **The membership card's fee, and its period,** are recorded, so a year's
   savings can be set against it.
6. **This change is kept apart from `shopping-pwa`'s deploy and Gate 4.**
7. **Scope widened to past Japanese receipts** (owner, before Gate 1: "That
   would be super cool. I have receipts from almost all my purchases made in
   Japan…"). Design input: `receipt-examples.md`. In scope:
   - reconciliation: a past receipt attaches its lines to copies already owned
     with no purchase line; matching by ISBN, or by title and volume with the
     owner confirming; disagreeing lines listed before anything is written;
   - the receipt's tax basis: line prices with or without tax, tax per rate on a
     tax-inclusive or tax-exclusive base, and tax shown but not charged (免税),
     enough to reproduce the receipt's totals;
   - uncatalogued lines (bags, goods, in-store-coded 同人誌, 491 magazines);
   - price and discount optional per line (used copies).
   - The kind "recorded after the fact" in the view is Claude's addition, for a
     past receipt's line on a copy already owned. Check at Gate 1.

8. **Receipt currency (owner, 2026-12-16; "yes" to this design).**
   - 購入 has a `currency` enum (`jpy`, `usd`): the receipt's currency. The
     receipt amounts (total, per-rate tax rows, line prices, discounts) are
     `numeric(10, 2)` in it. The owner: "I'm fine with line items recording a
     (price value, currency) and would rather not have separate columns at the
     line item level for price_usd and price_jpy".
   - Each line carries a copy of the currency as a composite-FK discriminator,
     FK `(購入_id, currency)` → `購入 (id, currency)` (ADR-006 §7, amended in
     this change), so a line CHECK requires whole yen when it is `jpy`. Sums go
     through views that group by currency. No `money` type, no composite types.
   - **Settled amount (owner, 2026-12-16):** "as long as we can record both
     price at point of sale and price as settled on a credit card statement,
     with the relevant currencies of each configurable, I don't care how it's
     recorded on the receipt record". `購入.total_usd` is replaced by a settled
     amount, `numeric(10, 2)`, and a settled currency from the same enum: both
     optional, a CHECK that both or neither are set, and a CHECK for whole yen
     when the settled currency is `jpy`. `effective_rate` is settled units per
     receipt unit, defined only when the two currencies differ and both amounts
     are positive; NULL otherwise (a yen receipt paid in yen, a dollar receipt
     settled in dollars). Nothing settled per line ("do not care at all").
   - Replaces `購入.total_jpy`, `total_usd` and `tax_jpy`; moves `shipping_jpy`
     and `fees_jpy` into the receipt's currency, as receipt amounts (owner,
     2026-12-16; #229, online orders, relies on it); and `price_jpy`/`price_usd`
     on `purchase_item` and `shop_add_purchase`. euterpe has no 購入 or
     `purchase_item` rows yet (read-only, 2026-12-16): nothing migrates. The
     purchases loader (#14) writes the new shape.
   - `.claude/rules/schema.md`'s Currency rule is amended in this change.

## Open questions

Each has options and a recommendation. Where a spec scenario had to assume an
answer, the question says so.

### Q1. Price semantics (decided)

If the list price and the discounts are stored, the net price is derivable, and
ADR-006 §6 forbids storing it. What becomes of `purchase_item.price_jpy` and
`price_usd`, "as printed on the receipt"? Japanese receipts print 税込 prices,
usually with no discount; Kinokuniya US prints the list price, then the
discount.

- (a) Keep `price_jpy`/`price_usd` as the line's price as printed, before any
  discount on the line; put discounts in a side table; derive the net price with
  a function on `purchase_item`. A Japanese line with no discount has net =
  price.
- (b) Add `list_price_*` columns and keep `price_*` as the net price: two stored
  values with a dependency between them (breaks ADR-006).
- (c) Rename `price_*` to `list_price_*`: clearer for dollar receipts, wrong for
  a 税込 Japanese line, which is not a list price in that sense.

**Decided (owner, 2026-12-16):** (a), as one `price` in the receipt's currency
(decision 8), not a `price_jpy`/`price_usd` pair. The price is as printed,
whatever its tax basis (税込 at most Japanese stores, 本体価格 at
紀伊國屋書店 新宿本店 and in the US), and the 購入 says which (spec
catalog/purchases, "A purchase records its tax as the receipt prints it"). A
used copy has a price and no discount. No loaded rows exist yet; the purchases
loader (#14) must map Airtable's price field to this meaning.

### Q2. Discount programs: free text, or a table; how the fee is stored

- (a) Free text: the discount's printed name on the line, and a fee table keyed
  by that name. Cheap, but a name printed differently on another receipt splits
  the sums.
- (b) A program table (name; the 小売店 it applies to, or a chain name, since a
  card such as Kinokuniya's covers several US stores and not 紀伊國屋書店
  新宿本店), with a fee table (program, period start and end, `fee_jpy` or
  `fee_usd`). A line's discount keeps its printed name and may reference a
  program through a side table (ADR-006: no NULL foreign key).
- (c) Record the fee as a 購入 with no copy lines: it is a purchase at the
  store, but the 購入 is about 個別資料, and the period has nowhere to go.

**Recommendation:** (b). The owner records the program and fee in Studio; the
app picks a program for the board's discount when the store has one. The spec's
"Discount outside any program" scenario holds under both (a) and (b).

### Q3. Japanese names (ADR-008)

Candidates: 定価 (list price), 本体価格 (already in the glossary, but it means
the pre-tax price, which a US list price is not), 割引 (discount), 会員
(member), 値引, and from the Japanese receipts 消費税等, 内税, 課税対象額,
免税 and 領収書. Each needs a sourced glossary row, or the name stays English.

- (a) English names now (`discount`, `tax`, `currency`, `discount_program`),
  matching `tax_jpy`, and fold the Japanese names into #228's research.
- (b) Research and source the terms in this change.

**Recommendation:** (a). A US receipt's terms don't map cleanly onto Japanese
retail terms, and #228 already owns the receipt-vocabulary research.

### Q4. Uncatalogued lines (revisited)

Gate 1's first draft recommended leaving the magazine line out. The Japanese
receipts change that: most have a line that is not a catalogued book (a ¥10 or
¥11 bag, goods with in-store codes at SHIBUYA TSUTAYA, a 同人誌 with an in-store
code and magazines with 491 codes at 書泉), and leaving them out leaves a gap
between the lines and the total on most receipts. The spec now takes (b): an
amount-only line with its code, label, quantity and price, and no copy. Left
open:

- (a) a small kind vocabulary on the line (`magazine`, `doujinshi`, `goods`,
  `bag`, `unknown`), or (b) the label and code alone, the kind read from the
  code's prefix (491 magazine; 25x in-store).
- Whether a 同人誌 line with an in-store code may instead name a 同人誌 copy the
  owner picks, as a category-only line may.
- Whether the shop app's scan should accept a 491 code on the 会計 board as a
  magazine line (it drops 491 today).

**Recommendation:** (a) kinds, so savings and the "why bought" view can leave
out bags and goods; yes to naming a 同人誌 copy; 491 on the board as an issue
after the trip.

### Q5. The per-line taxable flag ("T", 「内」)

Every line on the dollar receipts is marked T, and アニメイト marks each line
「内」 (tax included). Every receipt prints its tax per rate for the whole
receipt, never per line. **Recommendation:** out of scope. Tax is recorded per
purchase and rate, as printed; a per-line flag would only matter for allocating
tax to lines, which nothing asks for.

### Q6. Entering an old receipt

The 会計 board's date and time is a `datetime-local` input, prefilled with now
and already editable (`app/shop/app.js`); the spec only said "prefilled". This
change makes "editable" explicit. Left open:

- **Time zone:** `datetime-local` reads the device's zone. A San Francisco
  receipt entered on a phone set to Japan time would be stored 17 hours early
  (13:00 PST read as 13:00 JST). Options: (a) note it and enter US receipts
  before leaving; (b) a zone picker on the board; (c) a zone per 小売店.
  **Recommendation:** (a) now, (c) as an issue.
- **Late entry:** the status recorded is the one at entry time (decided). The
  two `pending` copies were created on 2026-12-15, after both receipts. Option:
  the view could count a line whose copy or 体現形 was created after the
  purchase's time as "unknown ISBN" instead. **Recommendation:** add that to the
  view at Gate 2; it is derived, stores nothing, and corrects exactly this case.
- **Purchase status:** `record_purchase` sets `in luggage`, meant for the trip.
  For a home receipt, `brought home` fits. **Recommendation:** leave
  `in luggage` and let the owner move it, as for trip purchases.

### Q7. Where the "followed series" signal comes from

There is no follow flag. Discovery treats a Japanese 表現形 whose 著作 has a
`連載状況` other than `完結` or `打ち切り` as followed
(`scripts/discover/series.py`).

- (a) Discovery's definition, read when the view is queried: changes as
  `連載状況` changes, and misses a finished series the owner is still
  collecting.
- (b) Whether the add processor matched an existing 著作 or created one,
  recorded when it processes the add.
- (c) A new explicit follow flag on the 著作.

**Recommendation:** (b), which is what the owner means by "series I'm already
tracking", and fixed at processing time. The spec's "A processed add splits"
scenario assumes (b); it changes if the owner chooses otherwise.

### Q8. Lines from the cart record `in cart`

A copy carted from a list reaches `record_purchase` as `in cart`, so its line
records `in cart` and counts as planned; the status before the cart (`want`,
`queued`, or rarely `pending` from a scan) is lost. Options: (a) accept it; (b)
the client sends the status it holds for the cart's undo, and the function
stores it when it is a buyable status. **Recommendation:** (a). It costs the
`pending` case only when a discovered copy is carted, and a scan at checkout
(the usual path for an unplanned book) gives an ISBN line, which records
`pending` directly.

### Q9. Entering a percentage discount on every line

Fifteen lines with a 10% discount each is tedious on a phone. Option: a board
helper that applies a named percentage to every line, rounding half up (10% of
$44.99 is $4.50 on receipt B), each line still editable. **Recommendation:**
include it at Gate 2 if the app work stays small; the stored value is still the
printed amount.

### Q10. Where reconciliation happens

Past receipts are many and long (書泉: 52 lines), and BOOK-OFF lines need title
matching and the owner's confirmation line by line.

- (a) The shop app's 会計 board, with a past-receipt switch: one entry path, but
  a phone is a poor tool for 52 lines and for reviewing matches.
- (b) A desktop page beside `/triage/` (`/receipts/`), using the same sign-in:
  the owner types or pastes lines, reviews proposals and disagreements, and
  confirms.
- (c) A script (`mise run receipts:…`) over the transcriptions in
  `data/receipts/` (one TSV per receipt), writing a review file the owner edits
  to confirm, then recording each receipt through `record_purchase` over
  `deploy:tunnel`, like the loaders.

**Recommendation:** (c) first. The transcriptions already exist, the matching is
pure Python that tests well, and the review-file pattern is the loaders'. Keep
the matching rules in one module so (b) can reuse them later. The shop app keeps
(a) only for in-shop purchases.

### Q11. The 192 bar as a source of 本体価格

書泉 and アニメイト print both barcodes, 丸善ジュンク堂 prints the Cコード and
本体価格, and 紀伊國屋書店 新宿本店 prints `Y` + 本体価格: the second bar of the
日本図書コード (glossary: 価格記号, 本体価格). The 本体価格 belongs to the
体現形 (JPRO's 【本体】), not to the line. Options: (a) out of scope, an issue
to record 本体価格 on 体現形 from JPRO, with the receipts as a second source;
(b) record it on the line as printed. **Recommendation:** (a). With it, a line's
税込 price can be checked against floor(本体価格 × 1.1), which held on all 47
of 書泉's book lines.

### Q12. Points

No receipt so far used or earned points, though 紀伊國屋 has a point card.
**Recommendation:** not in scope; if points appear, they are a discount program
whose "discount" is a payment, which Q2's tables can take later.

### Q13. Per-rate tax and `tax_jpy`/`tax_usd` (decided)

With tax recorded per rate, the purchase's tax is their sum, and ADR-006 §6
forbids storing both. Options: (a) per-rate rows (rate, base as printed, base
includes tax, `tax_jpy` or `tax_usd`) and drop `購入.tax_jpy` in favour of a
function, migrating existing values to one 10% row (the column is weeks old and
the 会計 board is its only writer); (b) keep `tax_jpy`/`tax_usd` and store the
rate rows only when a receipt prints more than one rate; (c) keep the single
columns and add the base and basis to 購入, ignoring the 8% line (always ¥0 on
books). **Decided (owner, 2026-12-16):** (a), the rate rows holding one `tax` in
the receipt's currency with the `currency` discriminator (decision 8), and
`購入.tax_jpy` dropped; no rows exist to migrate. The board writes one row at
10% (yen) or the store's rate (dollars).
