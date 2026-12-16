# Design: receipt-details (Gate 1 stub)

This is the stub `/opsx:propose` leaves for Gate 1 (docs/workflow.md step 1):
the decisions already made with the owner, and the questions left open. Step 2
replaces it with the design.

## Decisions made (owner, 2026-12-16)

1. **Dollar receipts on the 会計 board.** Line prices, the receipt total and the
   tax are in dollars for a dollar receipt. `shopping-pwa` listed "USD
   purchases" as a non-goal; this change takes it up. Currency rule: separate
   `_usd`/`_jpy` columns, never a value and a currency code.
2. **Per line: the list price and a discount amount, with its name as printed**
   (for example the member discount, "PROM DISC. 10%"), so savings can be summed
   per store or program and per year.
3. **Tax apart from the total:** `tax_usd` beside `tax_jpy` on 購入.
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

## Open questions

Each has options and a recommendation. Where a spec scenario had to assume an
answer, the question says so.

### Q1. Price semantics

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

**Recommendation:** (a), with the column comments updated. Before Gate 2, check
whether the Airtable-loaded `price_usd` values were list or net prices (the
loaders' source fields), and say which in the comment.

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
(member), 値引. Each needs a sourced glossary row, or the name stays English.

- (a) English names now (`discount_usd`, `tax_usd`, `discount_program`),
  matching `tax_jpy`, and fold the Japanese names into #228's research.
- (b) Research and source the terms in this change.

**Recommendation:** (a). A US receipt's terms don't map cleanly onto Japanese
retail terms, and #228 already owns the receipt-vocabulary research.

### Q4. The magazine line

Receipt B has one magazine (雑誌コード 4912186330177, $8.99 less $0.90). The app
ignores 491 codes today, and `shopping-pwa` made magazines a non-goal.

- (a) Out of scope: leave it off; the board's 明細の合計 then falls short of the
  receipt total by $8.09 plus its share of tax, and a note on the 購入 says why.
- (b) A line with no copy: an amount-only line on the 購入, so totals and
  savings are complete, without cataloguing the magazine.
- (c) Catalogue magazines (ADR-001 §14): much larger, and a separate change.

**Recommendation:** (a) for this change, with an issue for (b). The smoke test
loses $0.90 of savings; the board's totals check shows the gap honestly.

### Q5. The per-line taxable flag ("T")

Every line on both receipts is marked T. **Recommendation:** out of scope. Tax
is recorded per purchase, as printed; a per-line flag would only matter for
allocating tax to lines, which nothing asks for, and an untaxed line can be
noted on the 購入.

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
