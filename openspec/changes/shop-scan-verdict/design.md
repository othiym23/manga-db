# Design: shop-scan-verdict

Mockups: the design canvas, boards "Scan-Today", "Scan-Verdicts", "Scan-View",
"Scan-Dark" and "Scan-EN-320". They are built from main's `shop.css` with an
overlay (`scan-proposed.css`) and sample data. "Scan-Today" holds the owner's
screenshots of 2026-12-22.

## Decisions

**D1. One verdict band per result.**

- **Where:** the band is the result's first line. It is 44 px tall, with a 20 px
  icon and the verdict's word at 17 px bold.
- **What it says:** the word is the one the app already uses for that answer
  (`owned`, `status.*`, `waiting`, `knownOnly`, `untracked`,
  `issueNotCatalogued`, `notInDatabase`). The label pass (#423) may change the
  words later; the band holds whatever they are.
- **Which status, with several copies:** for a listed result, the band names the
  copies' first status in the list order `scan.js` already uses (`classify`). A
  copy in the cart wins, so a second scan at the till reads 「カゴの中」.
- **Why:** the owner reads the answer at arm's length with the book in hand. One
  fixed place and a large word beat a coloured line among other lines.

**D2. Each verdict differs in shape and fill, not hue alone.**

| Verdict                                                  | Icon                     | Fill                  | Text          |
| -------------------------------------------------------- | ------------------------ | --------------------- | ------------- |
| 所蔵済み                                                 | check in a circle        | ink (`--text`)        | `--card`      |
| 買いたい                                                 | bookmark                 | `--primary`           | `--on-pastel` |
| カゴの中                                                 | cart                     | `--secondary`         | `--on-pastel` |
| 購入保留中, 調査中, other listed                         | clock / magnifier        | `--fill`              | `--text`      |
| 未登録, 未登録の号                                       | plus in a circle         | none, 1.5 px `--line` | `--text`      |
| 追加待ち, 記録あり（リスト外）, データベースにありません | hourglass / dash / slash | `--fill`              | `--muted`     |

- The ink band is the strongest. Owning a volume is the answer that should stop
  a purchase, and buying it again is the deliberate second step (requirement "An
  owned volume can be put in the cart again").
- In dark, the ink band inverts (light fill, dark text). The pastels keep their
  dark text.

**D3. An owned result says what is owned.**

- **What it shows:** the owned copies' statuses, each once, in enum order, with
  「×N」 when N > 1 copies have it: 「本棚 ×2 · 箱詰」.
- **Where it comes from:** `item_statuses`, already in both lookups, so it works
  offline.
- **Why:** it tells "a copy on the shelf at home" from "one in a box in storage"
  and "I already bought two", without opening anything.
- **New label pair:** `copies` 「×{n}」 / "×{n}". The status names are today's.

**D4. Under the band: the cards, or the title, then the ISBN.**

- **A listed result** keeps its cards, as the list draws them (#268, and
  shop-native-chrome's card rules). A card leaves out the status its band names,
  so 「買いたい」 is said once. A second copy with another status still shows
  its own (「購入保留中」). This modifies "Buttons share one size; statuses are
  labels".
- **Any other result** shows the title, when known, at the card title's size.
  The ISBN or code follows in regular weight, muted and monospace, on one line.
  Today it is bold above the title.
- **No title known** (未登録, データベースにありません): the ISBN is the first
  line under the band, in the text colour.

**D5. One filled control per result.**

- **未登録:** the add's status becomes a segmented control (shop-native-chrome
  D6's), 買いたい | 購入保留中 | 調査中. 「追加」 is the one filled button, full
  width, under it.
- **所蔵済み:** 「カゴに入れる」 is outlined in the accent, as on a card. Today
  it is a plain button. It still asks first (requirement "An owned volume can be
  put in the cart again").
- **Listed:** the cards' 「カゴに入れる」 stays outlined, as everywhere.
- **未登録の号:** 「欲しい」 and 「カゴに入れる」 stay outlined, side by side.
- **Where else:** the segmented control is `statusChoice`'s, so it also reaches
  the add form (検索) and each kept add.

**D6. 「文字で読む」 sits on the camera.**

- **Where:** a capsule at the camera's lower right, white text on a translucent
  dark fill, 44 px tall. The camera keeps `max-height: 40vh`.
- **The field's caption:** 「ISBN」 above the field is visually hidden but kept
  as the field's label, since the field always reads `9784…`.
- **Why:** these free the two rows they take today. The ISBN row then follows
  the camera, and the result follows the ISBN row. On the owner's screenshots
  (2026-12-22), an owned result spans about 580 to 720 pt of 844; these move it
  up by about 100 pt.
- **What fits:** at 390 × 844, a want card or an owned result with its action
  ends above the bottom of the screen (board "Scan-View").
- **Reading text** (`#text-read`): the camera is hidden, as today, so the
  capsule is too.

**D7. The result is drawn as a sheet.**

- **How it looks:** 16 px corners, the card background and a shadow, with the
  band inside its top. It replaces the bordered box.
- **In dark:** the sheet is lighter than the page and the cards, `--sheet`
  #242428, between `--card` and `--fill`, so the grey bands still stand apart
  from it (owner at Gate 4, 2026-12-22).
- **Why:** each scan replaces it, so it reads as one answer rather than another
  card in a list. It stays in the page's flow, with no overlay and no gesture.

## Typing an ISBN (settled, owner's screenshots 2026-12-22)

The keyboard is the number pad, which has no return key, so the owner taps
照会. On the screenshots, the result then shows above the keyboard's accessory
bar. Nothing changes here, and requirement "Scan a barcode" stands as it is.

## Risks

- **A band colour on a cover-less result might read as a button.** The band has
  no border radius of its own beyond the sheet's, no chevron and no press state.
  The VoiceOver role is `status`, as the result's container is today.
- **The owner's accent shades are 2.5:1 as text.** The band uses them only as
  fills behind `--on-pastel` text, which is the pairing the buttons already
  pass.
