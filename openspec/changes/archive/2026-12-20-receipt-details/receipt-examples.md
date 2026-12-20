# Receipt examples (design input for Gate 2)

The owner's receipts, photographed 2026-12-16. Transcriptions are in the main
checkout's gitignored `data/receipts/` (one TSV per receipt). Staff names, card
and member numbers, and payment references are left out on purpose.

## Kinokuniya San Francisco (USD), 2026-12-04 and 2026-12-11

- Each line: the ISBN (or a magazine's 491 code), a generic label
  (`JAPANESE BOOK`, `JAPANESE MAGAZINE`, or a truncated English title), the list
  price marked `T` (taxable), then `PROM DISC. 10%` as a negative amount,
  rounded half up.
- Tax is added at the end on the discounted sum (8.625%), then the total.

## 書泉ブックタワー, 2025-12-25 17:03 (52 lines, ¥56,815)

- A 領収書 (receipt) for an 適格請求書発行事業者 (registration number printed).
- Each line: the store's category (コミック, 実用書, 雑誌, 同人誌, その他内税),
  the 税込 (tax-inclusive) price, the scanned code(s), the quantity.
- **Books print both barcodes:** the ISBN and the second (192) bar, so every
  line carries its 本体価格 (pre-tax price) and Cコード. The printed price is
  floor(本体価格 × 1.1) on every line (checked, all 47).
- **Magazines** print the 491 code and a 5-digit add-on whose last four digits
  are the 本体価格 (¥836 → ¥919).
- **同人誌** carries an in-store code (`258…`), no ISBN.
- **A ¥10 line** (`その他内税`, in-store code `257…`): probably a bag.
- **Tax** is shown only per rate for the whole receipt:
  `10%税込 ¥56,815 税 ¥5,165` and `8%税込 ¥0 税 ¥0`. The tax-inclusive basis and
  the tax are both given; nothing per line.
- No discount, no points.

## 代官山 蔦屋書店, 2025-12-26 21:54 (7 lines, ¥6,017)

- Each line: `書`, a truncated title with the volume number in front
  (`2 凪のお暇`), the ISBN only (no 192 bar), the quantity, the 税込 price.
- Tax per rate: `内訳(10%) 5,470 (消費税) 547`. Here the basis is the
  tax-exclusive amount (5,470 + 547 = 6,017), the opposite of 書泉's.

## SHIBUYA TSUTAYA, 2026-01-01 12:43 (20 items, ¥14,382)

- Every line is an in-store code (`251…`) with a truncated title: anime goods
  and books with no ISBN printed. One line has quantity 3 (¥2,640 = 3 × ¥880).
- A `販` line: レジ袋（中） ¥11.
- `内訳(10%) 13,075 (消費税) 1,307`, then `クレジット 13,075` and
  `★免税対応 1,307`: a **tax-free (免税) sale** to a visitor. The tax is printed
  but not paid; the amount paid is the tax-exclusive one.

## アニメイト梅田店, 2026-01-08 16:29 (3 lines, ¥1,826)

- A 領収書 for an 適格請求書発行事業者.
- **Both barcodes on every line**, then a department code (`0301`), a short
  title with the volume number (`SHY 33`, `ダンダダン 22`, `あかね噺 20`), `内`
  (tax included) and the 税込 price. Each price is floor(本体価格 × 1.1).
- Tax: `内税対象額 10.00% ¥1,826`, `内税 10.00% ¥166`, and under the payment
  `（消費税等 ¥166）`. The basis is tax-inclusive, as at 書泉. 消費税等 is the
  word 国税庁 uses for 消費税 and 地方消費税 together (input for #228).
- All three ISBNs have `purchased` copies on euterpe and no purchase row.

## BOOKOFF 秋葉原駅前店, 2025-12-27 18:54 (8 lines, ¥4,290, cash)

- Used books (中古). **No ISBNs, ever** (owner); lines are a title and a 税込
  price. Books from the ¥100/¥220 racks often have no title either (owner).
- Volume notation varies on one receipt: `(1)`, `(VOLUME1)`, `(だい4かん)`, or
  none (`かわいいひと`).
- Titles are printed in half-width katakana and ASCII punctuation
  (`ｳｨｷｯﾄﾞｽﾎﾟｯﾄ`, `!`) where the database has full-width (`！`): matching needs
  NFKC normalization.
- One line is only a category: `大人コミック ¥440`. It can't be matched without
  the owner picking the copy.
- Tax: `内税対象額(10%) ¥4,290`, `内税(10%) ¥390`.
- A used price has no list price or discount: "list price" doesn't apply.
- Title + volume matching on euterpe (read-only, 2026-12-16) found 7 of 8: each
  a `purchased` copy with no purchase row. The category line matched nothing.

## 紀伊國屋書店 新宿本店, 2025-12-27 15:20 (7 lines, ¥7,557)

- A 領収証 (not 領収書) for an 適格請求書発行事業者.
- Each line: the ISBN, the Cコード and `Y` + 本体価格 (the 日本図書コード's
  second bar, printed as text), then a half-width title, the volume number and
  the price.
- **The line prices are 本体価格 (tax-exclusive)**, unlike every other Japanese
  receipt here: 小計 ¥6,870 is their sum, and 合計 ¥7,557 adds the tax
  (`内消費税 ¥687`, `10%対象 ¥7,557 消費税 ¥687`). The tax is computed on the
  receipt, not per line.
- No discount and no points, though 紀伊國屋 has a point card (Kinokuniya Point
  Card); none was used here.
- All 7 ISBNs have `purchased` copies on euterpe and no purchase row.

## 丸善ジュンク堂書店 梅田店, 2026-01-08 17:23 (4 lines, ¥2,805)

- Printed as a クレジット売上票 (credit-card sales slip) with the registration
  number.
- Each line: a department code (`0252`), the ISBN, the Cコード and the
  本体価格 (`9979 00580`), the store's category (`[和書] 雑誌コミック`) with no
  title, then `@638 1点 ¥638`: unit price, quantity, 税込 line price.
- Tax: `消費税等(10%) ¥255`, `課税対象額(10%) ¥2,550` (the tax-exclusive basis,
  as at 蔦屋), and `(内消費税等) ¥255` under the card total.
- On euterpe: 9784832205697 has a `purchased` copy and no purchase row. The
  other three (9784867200902, …0919, …0926: consecutive ISBNs, same price,
  likely volumes 1–3 of one series) are **not in the database at all**.

## What this means for the design

1. **Japanese line prices are usually 税込, not always.**
   書泉, 蔦屋, アニメイト, BOOK-OFF and 丸善ジュンク堂 print tax-inclusive line
   prices; 紀伊國屋 新宿本店 prints the
   本体価格 and adds the tax to the total. The tax is per rate for the whole
   receipt on every one. A tax-inclusive receipt total "includes" its tax; a US
   receipt adds it. The schema needs to say which, or record the basis.
2. **免税.** A purchase can show tax it did not charge. "Tax paid" and "tax
   shown" differ; the amount paid can be the tax-exclusive total.
3. **Lines without a book.** Bags (¥10, ¥11), goods with in-store codes, 同人誌
   with in-store codes, magazines with 491 codes. Leaving them out leaves a gap
   between the line sum and the total on most receipts.
4. **Line identity.** Most Japanese book lines print the ISBN; 書泉 and
   アニメイト also print the 192 bar (本体価格, Cコード). Quantity can be more
   than 1. Because the 192 bar gives the 本体価格, a line's 税込 price and the
   store's rounding (floor) can be checked against it.
5. **Reconciliation against existing copies.** On euterpe (read-only,
   2026-12-16), all 47 ISBNs on the 書泉 receipt have `purchased` copies and no
   purchase row, and there is no 購入 at all between 2025-12-24 and 2026-01-02.
   Of the 代官山 receipt's 7 ISBNs, 6 are in the database (four `purchased`, one
   `shelved`, one `queued`) and none has a purchase row; one
   (9784065101384, とんがり帽子のアトリエ 2) is absent. Entering an old receipt
   therefore means attaching lines to copies that are already `purchased` (or
   later), which `record_purchase` refuses today, and finding copies whose
   status disagrees with the receipt (a `queued` copy that was bought).
6. **No discounts or points on any Japanese receipt so far.**
7. **Lines with no code.** BOOK-OFF lines carry a title (sometimes only a
   category). Matching them is title + volume after NFKC normalization, with the
   owner confirming; a category-only line needs the owner to pick.
8. **Used copies** have a price but no list price: list price and discount must
   be optional per line.
