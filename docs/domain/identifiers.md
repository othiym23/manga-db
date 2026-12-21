# Product Identifiers in Japanese Publishing

Status: draft

Last verified: 2026-09-30

This document describes product identifiers and codes used in Japanese
publishing. These codes appear on book covers, barcodes, and in bibliographic
metadata. Understanding their structure is essential for validating and decoding
data in a manga collection database.

## Overview

Japanese publishing uses four core identifier systems:

1. **ISBN-13** — the international standard book number (13 digits, starting 978
   or 979)
2. **日本図書コード** (ニホントショコード, _Japanese book code_) — ISBN plus
   classification and price
3. **書籍JANコード** (ショセキジャンコード, _book JAN code_) — two-barcode
   format with ISBN and metadata
4. **雑誌コード / 定期刊行物コード** (ザッシコード / テイキコウコウブツコード,
   _magazine code / periodical code_) — for serials

This system is unique to Japan and provides classification (audience, format,
subject) and pricing information that is machine-readable from barcodes.

## ISBN-13: International Standard Book Number

### Structure

ISBN-13 consists of 13 digits: a prefix (3 digits) + group (registration group
code) + publisher + title + check digit.

**Prefix:** All Japanese books use `978`. The prefix `979` is reserved in the
international ISBN standard but has not been assigned for use in Japan as
of 2025. [手引き2025 p.17]

**Group code:** Japan is assigned `4`, so all Japanese ISBNs begin `978-4-`.

**Publisher prefix:** Length varies by publisher size (1 to 7 digits).
The 日本図書コード管理センター (ニホントショコードカンリセンター, part
of日本出版インフラセンター / JPO) assigns publisher prefixes. [手引き2025 p.18]

**Example structure:**

```text
978-4-XXXXX-XXX-Y
│   │ │     │   └─ Check digit (1 digit)
│   │ │     └───── Title number (variable length)
│   │ └─────────── Publisher prefix (variable, 1–7 digits)
│   └───────────── Group code: Japan (1 digit: 4)
└───────────────── Prefix (3 digits: 978)
```

### Check Digit Algorithm (ISBN-13)

The check digit is calculated using modulo-10 with alternating weights of 1 and
3:

1. Take the first 12 digits.
2. Starting from the left, multiply each digit by 1, then 3, alternating.
3. Sum all products.
4. Check digit = (10 − (sum mod 10)) mod 10.

**Example:** For ISBN `978-4-949999-16-?`:

- Digits: 9 7 8 4 9 4 9 9 9 9 1 6
- Weights: 1 3 1 3 1 3 1 3 1 3 1 3
- Products: 9 + 21 + 8 + 12 + 9 + 12 + 9 + 27 + 9 + 27 + 1 + 18 = 162
- Check digit = (10 − (162 mod 10)) mod 10 = (10 − 2) mod 10 = **8**
- Result: `978-4-949999-16-8`

Source:
[日本図書コード管理センター - ISBN（国際標準図書番号）および日本図書コード・書籍JANコード利用の手引き 2025年版](https://isbn.jpo.or.jp/doc/ISBN_jp2025.pdf)
[手引き2025 pp. 20–21]

### ISBN-10 Conversion

Books published before January 1, 2007 carry 10-digit ISBNs. To convert to
ISBN-13, prepend `978` and recalculate the check digit using the ISBN-13
algorithm.

**Example:** Old ISBN `4-949999-16-8` → `978-4-949999-16-8`. Here both check
digits happen to be 8; they are computed differently and usually differ, as in
`4-7580-8515-3` → `978-4-7580-8515-1`.

Note: ISBN-10 uses a different check digit algorithm (modulo-11 with weight
10–1), so the check digit must always be recalculated when converting to
ISBN-13.

Source: [手引き2025 pp. 15–21]

## 日本図書コード (Japanese Book Code)

The 日本図書コード is the ISBN plus two additional pieces of information:

- **Cコード** (図書分類コード, _book classification code_) — 4 digits
- **本体価格** (ホンタイカカク, _pre-tax list price_) — the publisher's list
  price before consumption tax is added

This combination appears on the back cover of books and is used by bookstores
and distributors for shelf placement, inventory systems, and POS terminals.

**Printed format example:**

```text
ISBN978-4-949999-16-8 C3000 ¥2000E
```

The `E` suffix stands for "End" and marks the end of the 日本図書コード; it is
not a tax indicator. Books in Japan are subject to 10% consumption tax. The
price field encodes the **pre-tax list price** (本体価格) to avoid reprinting
books when tax rates change. POS systems calculate the tax-inclusive total at
checkout. [手引き2025 pp. 25–26]

Source: [日本図書コード管理センター](https://isbn.jpo.or.jp/) and [手引き2025
pp. 22–26]

## Cコード (図書分類コード, Book Classification Code)

The Cコード is a 4-digit code that encodes three dimensions of a book: **sales
target** (1st digit), **publication format** (2nd digit), and **content**
(3rd–4th digits). [手引き2025 p. 23]

### 1st Digit: Sales Target (販売対象コード)

| Code | Category                            | Description                                                                 |
| ---- | ----------------------------------- | --------------------------------------------------------------------------- |
| 0    | 一般 (General)                      | Books for general adult readers                                             |
| 1    | 教養 (Enlightenment / Liberal arts) | Educational, cultural books aimed at educated readers                       |
| 2    | 実用 (Practical)                    | How-to, self-help, practical guides                                         |
| 3    | 専門 (Professional/Academic)        | Academic and professional texts for specialists                             |
| 4    | 検定教科書消費税非課税品            | Ministry of Education-approved textbooks (tax-exempt per government policy) |
| 5    | 女性 (For women)                    | Books targeting women readers                                               |
| 6    | 学参I (Study material I)            | Learning materials for elementary/middle school students                    |
| 7    | 学参II (Study material II)          | Learning materials for high school students                                 |
| 8    | 児童 (Children/Juvenile)            | Books for readers up to middle school age                                   |
| 9    | 雑誌扱いコミックスおよびムック      | Magazine-distribution comics and mooks carrying 雑誌コード                  |

[手引き2025 pp. 23–24]

### 2nd Digit: Publication Format (発行形態コード)

| Code | Format                                        | Description                                        |
| ---- | --------------------------------------------- | -------------------------------------------------- |
| 0    | 単行本 (Tankōbon / single volume hardcover)   | Single-volume books                                |
| 1    | 文庫 (Bunko / mass-market paperback)          | Compact paperback format (A6 size)                 |
| 2    | 新書 (Shinsho / small paperback)              | Lightweight paperback (B40 size)                   |
| 3    | 全集・双書 (Collected works, series)          | Multi-volume sets and series                       |
| 4    | ムック・その他 (Mook / magazine-format books) | Magazine-format special editions and miscellany    |
| 5    | 辞典・事典 (Dictionary/encyclopedia)          | Reference works                                    |
| 6    | 図鑑 (Illustrated reference)                  | Illustrated guides                                 |
| 7    | 絵本 (Picture book for children)              | Children's illustrated books                       |
| 8    | 電磁的記録媒体など                            | DVD, CD-ROM, USB media; audiobooks                 |
| 9    | コミックス (Comic / manga)                    | All manga and comics (all trim sizes and editions) |

Format digit `9` (コミックス) is used for all manga regardless of trim size or
edition type. [手引き2025 p. 24]

### 3rd–4th Digits: Content (内容コード - 大分類/中分類)

The 3rd digit is the major category; the 4th digit is the subcategory. Full
table from 手引き2025:

| 大分類 | 中分類 | Content (内容)                                                 | NDC Reference          |
| ------ | ------ | -------------------------------------------------------------- | ---------------------- |
| 0      | 0      | 総記 (General knowledge)                                       | 01, 02, 04, 06, 07, 08 |
| 0      | 1      | 百科事典 (Encyclopedias, handbooks)                            | 03                     |
| 0      | 2      | 年鑑・雑誌 (Yearbooks, periodicals, serials)                   | 05                     |
| 0      | 4      | 情報科学 (Information science, computing, AI, ML)              | 007, 548               |
| 1      | 0      | 哲学 (Philosophy, thought)                                     | 10, 11, 12, 13         |
| 1      | 1      | 心理学 (Psychology)                                            | 14                     |
| 1      | 2      | 倫理学 (Ethics)                                                | 15                     |
| 1      | 4      | 宗教 (Religion other than Buddhism/Christianity)               | 16, 17                 |
| 1      | 5      | 仏教 (Buddhism)                                                | 18                     |
| 1      | 6      | キリスト教 (Christianity)                                      | 19                     |
| 2      | 0      | 歴史総記 (History, general)                                    | 20                     |
| 2      | 1      | 日本歴史 (Japanese history)                                    | 21                     |
| 2      | 2      | 外国歴史 (World history)                                       | 22–27                  |
| 2      | 3      | 伝記・系譜 (Biography, genealogy)                              | 28                     |
| 2      | 5      | 地理 (Geography, travel)                                       | 29                     |
| 3      | 0      | 社会科学総記 (Social science, general)                         | 30                     |
| 3      | 1      | 政治・含国防軍事 (Politics, defense, military)                 | 31                     |
| 3      | 2      | 法律 (Law)                                                     | 32                     |
| 3      | 3      | 経済 (Economics)                                               | 33                     |
| 3      | 4      | 財政 (Finance)                                                 | 34                     |
| 3      | 5      | 統計 (Statistics)                                              | 35                     |
| 3      | 6      | 経営 (Business management)                                     | 36                     |
| 3      | 7      | 社会教育・民族風習 (Social education, ethnography)             | 37                     |
| 4      | 0      | 自然科学総記 (Natural science, general)                        | 40                     |
| 4      | 1      | 数学 (Mathematics)                                             | 41                     |
| 4      | 2      | 物理学 (Physics)                                               | 42                     |
| 4      | 3      | 化学 (Chemistry)                                               | 43                     |
| 4      | 4      | 天文・地学 (Astronomy, geology)                                | 44, 45                 |
| 4      | 5      | 生物学 (Biology)                                               | 46                     |
| 4      | 6      | 医学 (Medicine)                                                | 49                     |
| 4      | 7      | 歯学 (Dentistry)                                               | 497                    |
| 4      | 8      | 薬学 (Pharmacy)                                                | 498                    |
| 5      | 0      | 工学・工業総記 (Engineering, general)                          | 50                     |
| 5      | 1      | 土木・建築 (Civil engineering, architecture)                   | 51, 52                 |
| 5      | 2      | 機械 (Mechanical engineering)                                  | 53                     |
| 5      | 3      | 電気・電子 (Electrical, electronic engineering)                | 54                     |
| 5      | 4      | 通信 (Telecommunications)                                      | 55                     |
| 5      | 5      | 海事・兵器・採鉱・治金 (Maritime, weapons, mining, metallurgy) | 56–59                  |
| 5      | 6      | 各種工業 (Specialized industries)                              | 59                     |
| 6      | 0      | 産業総記 (Industry, general)                                   | 60                     |
| 6      | 1      | 農林業 (Agriculture, forestry)                                 | 61                     |
| 6      | 2      | 水産業 (Fisheries)                                             | 64                     |
| 6      | 3      | 商業 (Commerce, trade)                                         | 67                     |
| 6      | 4      | 交通・通信 (Transportation, communications)                    | 68, 69                 |
| 7      | 0      | 芸術・生活総記 (Arts, living, general)                         | 70                     |
| 7      | 1      | 絵画 (Painting)                                                | 72                     |
| 7      | 2      | 彫刻 (Sculpture)                                               | 73                     |
| 7      | 3      | 写真 (Photography)                                             | 74                     |
| 7      | 4      | 工芸 (Crafts)                                                  | 75                     |
| 7      | 5      | 音楽 (Music)                                                   | 76                     |
| 7      | 6      | 舞踊 (Dance)                                                   | 77                     |
| 7      | 7      | 演劇 (Theater)                                                 | 77                     |
| 7      | 8      | 映画 (Film)                                                    | 78                     |
| 7      | 9      | **コミック・劇画** (Comics, manga)                             | **79**                 |
| 8      | 0      | 体育・スポーツ (Physical education, sports)                    | 79                     |
| 8      | 1      | 諸芸・娯楽 (Performing arts, entertainment)                    | 79                     |
| 8      | 2      | 家事・生活 (Household management, daily life)                  | 59                     |
| 9      | 0      | 語学総記 (Languages, general)                                  | 80                     |
| 9      | 1      | 日本語 (Japanese language)                                     | 81                     |
| 9      | 3      | 英米語 (English language)                                      | 83                     |
| 9      | 4      | ドイツ語 (German language)                                     | 84                     |
| 9      | 5      | フランス語 (French language)                                   | 85                     |
| 9      | 6      | 各国語 (Other languages)                                       | 86–89                  |
| A      | 0      | **文学総記** (Literature, general)                             | **90**                 |
| A      | 1      | **日本文学総記** (Japanese literature, general)                | **91**                 |
| A      | 2      | **日本文学詩歌** (Japanese poetry)                             | **91**                 |
| A      | 3      | **日本文学小説・物語** (Japanese novels, narratives)           | **91**                 |
| A      | 4      | **日本文学評論随筆その他** (Japanese essays, criticism)        | **91**                 |
| A      | 5      | **外国文学小説** (Foreign literature novels)                   | **92–98**              |
| A      | 6      | **外国文学その他** (Foreign literature other)                  | **92–98**              |

Blank cells are reserved codes (使用禁止). [手引き2025 pp. 23–24]

**Distinction:**

- **書籍扱いコミックス** (book-distribution comics) carry Cコード like `0079`
  (一般 sales target, 単行本 format, コミック・劇画 content)
- **雑誌扱いコミックス** (magazine-distribution comics) carry Cコード `99XX`
  (e.g., `C9979` or `C9900`) [手引き2025 p. 24]

### Worked Example: Cコード Decoding

**Example:** `C0079`

- `0` — General sales target (一般)
- `0` — Tankōbon format (単行本)
- `79` — Comics/manga (コミック・劇画)

**Interpretation:** A standard manga volume distributed as a book, sold to
general audiences.

**Example:** `C9979`

- `9` — Magazine-distribution (雑誌扱いコミックスおよびムック)
- `9` — Comic format (コミック)
- `79` — Comics/manga (コミック・劇画)

**Interpretation:** A comics volume (tankōbon) distributed through the magazine
channel (雑誌扱いコミックス), carrying both a 雑誌コード and an ISBN. Manga
magazine issues themselves carry a 定期刊行物JANコード, not a Cコード.
[手引き2025 pp. 38–40]

## 書籍JANコード (Book JAN Code)

Japanese books carry two barcodes on the back cover:

**Top barcode:** ISBN-13 encoded as EAN-13 (standard barcode format, scanning
gives the 13-digit ISBN).

**Bottom barcode:** 書籍JANコード, a 13-digit code encoding the Cコード and the
pre-tax list price. A separate 5-digit add-on code (アドオンコード) can follow
for subscription pricing.

### Structure of 書籍JANコード (13-digit main code)

```text
192 + CCCC + PPPPP + D

Positions:  1-3    4-7   8-12   13
```

| Field       | Digits | Description                                                                   |
| ----------- | ------ | ----------------------------------------------------------------------------- |
| Prefix      | 1–3    | `192` — flag indicating "book (非定期刊行物 / non-periodical)" JAN code       |
| Cコード     | 4–7    | The 4-digit Cコード (classification code)                                     |
| Price       | 8–12   | Pre-tax list price (本体価格) as 5 digits, zero-padded (e.g., `00680` = ¥680) |
| Check digit | 13     | Modulo-10 check digit (calculated same as EAN-13/ISBN)                        |

### Check Digit Calculation

Uses the same modulo-10 algorithm as ISBN-13: alternating weights 1 and 3 across
the first 12 digits.

**Example:** 書籍JAN `1920079006800` (Cコード `0079`, price ¥680)

- Digits: 1 9 2 0 0 7 9 0 0 6 8 0
- Weights: 1 3 1 3 1 3 1 3 1 3 1 3
- Products: 1 + 27 + 2 + 0 + 0 + 21 + 9 + 0 + 0 + 18 + 8 + 0 = 86
- Check digit = (10 − (86 mod 10)) mod 10 = (10 − 6) mod 10 = **4**
- Full code: `1920079006804`

### Add-On Code (5 digits, optional)

Some books (particularly subscriptions or serials) display a 5-digit add-on code
after the main 13-digit code, indicating a price increase for subscription or
bundled pricing:

```text
192CCCCPPPPPD AAAAA
```

where `AAAAA` is an add-on price (typically not used for consumer manga).

### Worked Example: 書籍JAN Decoding

Using the example from 手引き2025:

ISBN 978-4-949999-16-8, Cコード C3000, Price ¥2000

**Step 1:** Create 日本図書コード

```text
ISBN978-4-949999-16-8  C3000  ¥2000E
```

**Step 2:** Convert to 書籍JAN structure (13 digits)

```text
192 + 3000 + 02000 + check digit
│    │     │      └─ Check digit (1 digit)
│    │     └──────── Price: ¥2000 (5 digits, zero-padded)
│    └────────────── Cコード: C3000 (4 digits)
└─────────────────── Book JAN prefix (3 digits)
```

**Step 3:** Calculate check digit using modulo-10

- Positions 1,3,5,7,9,11: 1 + 2 + 0 + 0 + 2 + 0 = 5 → 5 × 1 = 5
- Positions 2,4,6,8,10,12: 9 + 3 + 0 + 0 + 0 + 0 = 12 → 12 × 3 = 36
- Sum: 5 + 36 = 41
- Check digit: (10 − (41 mod 10)) mod 10 = (10 − 1) mod 10 = **9**

**Result:** `1923000020009`

[手引き2025 pp. 27–28]

**Price field interpretation:**

- Pre-tax prices are encoded (本体価格) so books don't need reprinting when tax
  rates change
- POS systems add consumption tax at checkout
- Tax rounding is handled by individual retailers, so pre-tax prices without
  fractional yen are recommended [手引き2025 pp. 25–26]

### Total Price Display Requirement (総額表示)

Since April 1, 2021, retail price displays shown to consumers must be
**tax-inclusive** (税込価格). However, the 書籍JAN code price field continues to
encode the pre-tax list price (本体価格). Price display on book covers is
governed by the 日本書籍出版協会 guidelines, not the code structure. [手引き2025
pp. 42–43]

Source:
[国立国会図書館 - 書籍JANコード](https://crd.ndl.go.jp/reference/entry/index.php?id=1000316425&page=ref_view),
[日本図書コード管理センター](https://isbn.jpo.or.jp/doc/ISBN_jp2025.pdf)
[手引き2025 pp. 26–28]

## 雑誌コード / 定期刊行物コード (Magazine Code / Periodical Code)

Serials (magazines, weekly publications, annual volumes) use a separate coding
system from books. Both are administered by
the 雑誌コード管理センター (ザッシコードカンリセンター), part
of 日本出版インフラセンター (JPO). [magcodeguide2025 p.1]

### 雑誌コード (5-digit Magazine Code)

The 雑誌コード is a 5-digit identifier assigned to each distinct magazine
series. The code is managed and distributed by 雑誌コード管理センター.

**Structure:** The 5 digits do not have a standardized internal structure. Each
publication receives a unique 5-digit number. The 1st digit indicates the
distribution category:

- `0`–`1` Monthly magazines (月刊誌, 隔月刊, 季刊, irregular)
- `2`–`3` Weekly magazines (週刊誌, biweekly, semi-monthly)
- `4` Magazine-distribution comics (雑誌扱いコミックス)
- `5` Mook (ムック)
- `6` Mook (ムック)
- `7` Audio products (オーディオ商品)
- `8` Direct-circulation serials (直販誌, newspaper, PB products)
- `9` PB products

[magcodeguide2025 pp. 2–3]

### 定期刊行物JANコード (18-digit Periodical JAN Code)

**As of 2026-01-01, the structure changed to prevent code reuse cycles.**

The 定期刊行物JANコード (formerly called 定期刊行物コード) is an 18-digit code
combining:

- 13-digit JAN code (JAN準拠) with year cycling to 100-year intervals
- 5-digit add-on code for price

**New structure (2026-01-01 onward):**

```text
491  +  Y1  +  Z1Z2Z3Z4Z5  +  V1V2  +  Y2  +  C  +  0  +  P1P2P3P4
│       │        │          │        │    │    │    └─ Price (4 digits)
│       │        │          │        │    │    └────── Reserved
│       │        │          │        │    └─────────── Check digit
│       │        │          │        └──────────────── Year 2 (ones digit)
│       │        │          └───────────────────────── Issue (01–12 or equiv)
│       │        └────────────────────────────────── Magazine code (5 digits)
│       └───────────────────────────────────────── Year 1 (tens digit)
└─────────────────────────────────────────────────── Flag: 491 (periodical)

① Flag    ② Year1  ③ Magazine Code  ④ Issue  ⑤ Year2  ⑥ Check  ⑦ Reserve  ⑧ Price
```

**Field details:**

- **①491:** Flag identifying this as a periodical (vs. 192 for books)
- **②Y1 (Year 1):** Tens digit of year (e.g., 2026 → 2). Cycles 0–9, then
  repeats every 100 years: 2026–2029 → 2, 2030–2039 → 3, and so on.
- **③Z1–Z5:** Magazine code (5 digits, unique per series)
- **④V1–V2:** Issue number (01–12 for monthly, 01–52 for weekly, variable for
  irregular)
- **⑤Y2 (Year 2):** Ones digit of year (e.g., 2026 → 6)
- **⑥C:** Check digit (calculated per modulo-10; see price field section)
- **⑦0:** Reserved (currently always 0)
- **⑧P1–P4:** Pre-tax price in yen (4 digits; ¥10,000+ shown as 0000)

Example: 2026 issue → Year fields: 2 (tens) + 6 (ones). Result: unique
through 2099. [magcodeguide2025 pp. 3–5]

**Before 2026.** Codes for issues before 2026 have `0` in the Y1 position (the
digit was reserved until the 2026 change), and Y2 is the ones digit of the year.
Such a code names the year only to within a decade, so the same 13 digits recur
every ten years: コミック百合姫 2014年3月号 and 2024年3月号 both print
`4910137390348`. The 2026 change makes the reserved digit the year's tens digit
so that codes stop recurring. [magcodeguide2025 pp. 1, 4–5]

**Whose year.** The year in the code is the year of the issue's 月号 (the date
printed on the cover, such as 2027年1月号), not the year it went on sale: a
2027年1月号 on sale in November 2026 carries `…27…`, as the owner's scan of
まんがタイムきららキャラット 2027年1月号 (`4912186330177`) shows. A pre-2026
code is read in the decade of the issue's own date when one is known.
[magcodeguide2025 pp. 2, 4–5]

**Check digit.** The 13th digit is the EAN-13 check digit (モジュラス10
ウエイト3), the same algorithm as ISBN-13 and 書籍JANコード. The 手引き's worked
example: 雑誌コード `09971`, 2026年1月号 → `4912099710165`. [magcodeguide2025 p.
10]

### 本誌 and 増刊 (the odd/even rule)

A monthly magazine's 本誌 (its regular issues) has a 雑誌コード with an odd last
digit. Its 増刊 (special issues) use the next even number: 本誌 `13739` →
増刊 `13740`. A code whose 雑誌コード ends in an even digit is therefore a
増刊, and its V1V2 is the 月号 of the 本誌 issue it goes with (`13740` with 05
is the 増刊 of the 本誌's 5月号). For a monthly, V1V2 is the 月号, 01–12.
[magcodeguide2025 p. 2]

### ムック and 雑誌扱いコミックス carry a 書籍JAN, not a 491 code

A ムック or a 雑誌扱いコミックス has a 雑誌コード (category digits 4–6, its
issue part a 通巻 of 01–99), but its barcode is the two-tier 書籍JANコード (978…
above, 192… below), with an ISBN. It does not print a 491 定期刊行物JANコード. A
scanner reads it as an ISBN, as any book. There is no separate JAN prefix for
ムック. [magcodeguide2025 pp. 1, 2, 3, 15]

### 雑誌扱いコミックス (Magazine-Distribution Comics)

**Important distinction:** Manga and comics distributed as magazines differ from
book-distributed manga:

- **雑誌扱いコミックス** (magazine-distribution): Carry BOTH 雑誌コード (5
  digits, e.g., 41234) AND ISBN/日本図書コード with Cコード `99XX`
  - Example: 雑誌コード `41234-01`, ISBN `978-4-XXXXXX-XX-X`, Cコード `C9979`
  - Examples: ジャンプコミックス, 一迅社 百合姫コミックス, まんがタイムKRコミックス volumes
  - Carry both 雑誌コード and 書籍JAN code barcode

- **書籍扱いコミックス** (book-distribution): Carry ISBN/日本図書コード with
  Cコード `0079` or similar (1st digit varies per publisher)
  - Example: Cコード `0079` (general, comic, comics)
  - Distributed through standard book channels

[手引き2025 pp. 38–40; magcodeguide2025 p.15]

Source: [雑誌コード管理センター](https://jpo.or.jp/magcode/) and
[magcodeguide2025](https://jpo.or.jp/magcode/data/magcodeguide2025.pdf)

## ISSN (International Standard Serial Number)

ISSN is the international code (ISO 3297) for serials and continuing resources
(journals, magazines, annual publications, online serials, newspapers).

**Format:** 8 characters: 7 digits + 1 check character (which may be X).
Displayed as `ISSN XXXX-XXXX`, e.g., `ISSN 1883-7964`.

**Japanese administration:** The 国立国会図書館 (National Diet Library / NDL)
functions as the Japanese National Centre for ISSN under ISSN International
Centre. Registration is free.

**Usage:** Some Japanese magazines carry ISSN alongside or in place
of 雑誌コード. ISSN is primarily used in bibliographic metadata and library
catalogs, less commonly in retail POS systems. Unlike 雑誌コード, ISSN
identifies the title series across all issues; the magazine code identifies the
specific series and issue for retail distribution.

Source: [ISBN 手引き2025 pp. 10–11],
[NDL - ISSN Japanese Centre](https://www.ndl.go.jp/jp/help/issn.html)

## Digital Books: ISBN and JP-eコード

Japanese e-books and digital publications use:

### ISBN for Digital Books

E-books (EPUB, PDF, etc. distributed via subscriptions or stores) can carry
ISBN-13. The ISBN distinguishes the digital manifestation from the print version
(each edition/format gets its own ISBN per international standards).

**Prefix:** Same as print books: `978-4-` for Japan.

Source:
[日本図書コード管理センター - 電子書籍へのＩＳＢＮの適用](https://isbn.jpo.or.jp/index.php/fix__about/fix__about_3/fix__about_32/)

### JP-eコード (Proprietary Digital ID)

**JP-eコード** is a domestic identifier for e-books and digital publications,
associated with JPRO (出版情報登録センター), which is operated by JPO
(日本出版インフラセンター).

**Structure:** Publisher prefix + additional identifier digits (typically 13–20
total digits).

**Usage:** The JP-eコード is used in Japanese bookstore systems and distributor
catalogs for e-books sold through domestic retailers (BookWalker, Kindle
Japan, 楽天Kobo, etc.). JPRO can assign a JP-eコード if an e-book lacks an ISBN.

**Store-specific IDs:** Online retailers may use proprietary IDs (Amazon ASIN,
Apple Books ID) in addition to or instead of JP-eコード.

> **Unverified:** Exact current structure and adoption rates of JP-eコード as
> of 2026. Consult JPRO for authoritative details.

Source: [JPRO - 電子出版物の登録](https://hon.jp/) (secondary source)

## Price and Tax Information

### 本体価格 (Pre-tax List Price) and 総額表示 (Consumer Price Display)

The **本体価格** (pre-tax list price) is what appears in code fields
(Cコード, 書籍JAN). This convention exists so books don't require reprinting
when tax rates change. Industry transactions are conducted at 本体価格.
[手引き2025 pp. 25–26]

Since April 1, 2021, consumer-facing price displays (on book covers, in stores,
online) must show **税込価格** (tax-inclusive price). However, the 書籍JAN code
price field continues to encode 本体価格. POS systems compute the tax-inclusive
total at checkout.

[手引き2025 pp. 42–43]

### Book Tax Status

- **General books:** Taxed at 10% consumption tax (standard rate).
- **Textbooks** (検定教科書): Tax-exempt. Indicated by Cコード 1st digit = `4`.
- **Magazines:** 10% (standard rate), like books.
- **Newspapers:** the 8% reduced rate (軽減税率) applies only to newspapers
  published at least twice a week and sold under a subscription contract
  (定期購読契約). It does not apply to magazines or books.
  [国税庁 軽減税率制度](https://www.nta.go.jp/taxes/shiraberu/zeimokubetsu/shohi/keigenzeiritsu/index.htm)

## Primary Sources

- [日本図書コード管理センター ホームページ](https://isbn.jpo.or.jp/) — ISBN
  and 日本図書コード administration (一般社団法人日本出版インフラセンター)

- [ISBN（国際標準図書番号）および日本図書コード・書籍JANコード利用の手引き 2025年版](https://isbn.jpo.or.jp/doc/ISBN_jp2025.pdf)
  — Official guidelines covering ISBN, 日本図書コード, Cコード, 書籍JAN,
  and 雑誌扱いコミックス. Published 2025-04-01. [手引き2025]

- [雑誌コード／定期刊行物JANコード登録とソースマーキングの運用の手引き 2025年版](https://jpo.or.jp/magcode/data/magcodeguide2025.pdf)
  — Official guidelines for 雑誌コード and 定期刊行物JANコード. Published
  2025-06-01. Effective 2026-01-01 for new periodicals. [magcodeguide2025]

- [雑誌コード管理センター ホームページ](https://jpo.or.jp/magcode/) — Magazine
  code administration (一般社団法人日本出版インフラセンター)

- [NDL - ISSN Japanese Centre](https://www.ndl.go.jp/jp/help/issn.html) — ISSN
  registration and administration via 国立国会図書館

- [JPRO 日本出版情報登録センター](https://hon.jp/) — Registry for 出版情報 and
  JP-eコード (secondary reference)

- [日本書籍出版協会 - 再販制度・消費税](https://www.jbpa.or.jp/) — Publishing
  industry guidance on pricing and tax compliance
