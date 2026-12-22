# Design (draft for Gate 2): triage-layout

Drafted with the proposal so Gate 1 can see where it leads. The owner's Gate 1
answers (2026-12-22) are folded in; Gate 2 settles the rest. Boards on the
design canvas: "Triage-Sections", "Triage-Fold", "Triage-Dark", "Triage-EN-320"
and "Scan-Owned-Cover", built from main's `shop.css` with an overlay and sample
data.

## Decisions

**D1. Three sections, kept in today's order.**

- **The order:** 要確認, 追加した資料, then 候補. It keeps the owner's Gate 2
  decision (2026-12-21) that the adds and names sit above the candidates, so
  shopping-pwa's "Kept adds ask for the owner" stands unchanged. It also puts
  what needs a decision first.
- **The headings:** each is a section heading with its count. It sticks under
  the bar at the header's measured height (shop-native-chrome's
  `--header-height`), so a card's group is always named on screen.
- **Why not a segmented control** between the three: it would hide the
  candidates behind a tap whenever anything needs checking, and it would change
  "Kept adds ask for the owner". The headings and card forms do the separating.

**D2. 要確認's cards lead with a band.**

- **The band** is shop-scan-verdict's, in its outlined form (the 未登録 band),
  so the shape means "look at this" in both places.
- **The words:**
  - an unlinked name's band reads 「未登録の出版社名」 (`variantsHeading`);
  - a kept add's band reads its reason (`reason.*`: 該当なし, 候補が複数,
    未登録の出版社, 書名のみ).
- **Under the band,** the card's content and actions are today's. Only the frame
  changes.

**D3. 追加した資料 is rows, closed by default.**

- **The section** is a `details`, closed until opened, its open state kept in
  `prefs`.
- **Each add is a row,** not a card:
  - the title with its volume, else the ISBN;
  - its state as text (送信待ち, 処理待ち, 追加済み, 取り下げ済み);
  - for an open add, its status as the segmented control from shop-scan-verdict
    D5;
  - a warning, when there is one, in the error colour.
- **Which adds are listed** (owner, Gate 1): an open add, an add with a warning,
  and a settled add for 7 days after it settled. The settle time is the add's
  `modified_at` when it reached `added` or `withdrawn`.
- **Settled means cart-ready** (owner's condition): a settled `want` add's
  個別資料 is on the want list after the next sync, with 「カゴに入れる」.
  Nothing in this change delays that; a stack test pins it.

**D4. A candidate is drawn as the shop's card.**

- **The template:** candidates use `#card`'s structure (title with 巻次,
  edition, imprint, ISBN, cover left, mark right), not the labelled `dl`.
- **Its fields:**
  - the edition shows only when it isn't 単行本;
  - the release date is short: 「1月17日」, with the year when it isn't this
    year or next (Triage-Labels board, `date value`).
- **The actions:** a row under the body. 買いたい is filled (requirement "The
  main action is a pastel accent button"), 後で and 調べる are plain, and
  見送り is error-coloured text at the row's end.
- **Why:** the candidate becomes the same object the owner sees in the shop.
  That is also what shopping-pwa's "A kept candidate reaches the shopping list"
  shows once a candidate is kept.

**D5. Grouped by 出版社 › シリーズ, ordered by release date.**

- **The sort:** done on the device over `discovery_candidates`' rows. The view
  keeps its `ORDER BY created_at`, which is the tie-break.
- **The group key** is (出版社, シリーズ_id). The no-シリーズ group of
  each 出版社
  comes last within it. Groups are ordered by their first candidate under the
  chosen order.
- **The sticky stack:** a group heading sticks under 候補's heading, at the
  header's height plus the section heading's.

**D6. Folding a work.**

- **When:** within a group, a 著作 with 3 or more candidates (owner, Gate 1)
  becomes one `details` row.
- **The row's summary:**
  - the cover of its first volume in the chosen order;
  - the title;
  - 「{first}–{last}巻」, by the 巻次's natural order (the `natural_sort`
    collation's order, done on the device with `Intl.Collator` numeric);
  - 「{n}冊」;
  - the mark.
- **Opened,** it shows the candidates' cards. Their Amazon covers load only
  then, so a closed 41-volume row costs one image request, not 41.
- **After a decision inside a fold,** the summary recounts. A row with two left
  stays folded until the next load, so the list doesn't jump under the owner's
  finger.

**D7. The order menu.**

- **Where:** a pop-up button in 候補's heading, 「発売日が新しい順」 or
  「発売日が古い順」. It is a native `select`, as 小売店 is (shop-native-chrome
  D7).
- **Remembered:** in `prefs`.
- **Undated candidates** come last in both orders, newest discovered first.

**D7a. Yuri first.**

- **Where:** a switch beside the order menu in 候補's heading, 「百合を先に」.
  On until the owner turns it off (the owner asked for it, 2026-12-20);
  remembered in `prefs`.
- **What it does:** the groups (and, inside a group, the candidates) whose
  effective terms include the term 百合 come before the rest. The chosen date
  order holds within each part.
- **The terms:** `discovery_candidates` gains `term_ids`, the effective terms of
  the candidate's 巻 as `shop_copy` computes them, so a シリーズ default
  (百合姫コミックス, つぼみ) counts. The client finds 百合's id from the
  snapshot's vocabulary, as 絞り込み does.

**D8. Data.**

- **`discovery_candidates`** gains `著作_id`, `シリーズ_id`, `シリーズ`,
  `cover_path`, `mark_path`, `mark_mime` and `term_ids`, joined as `shop_copy`
  joins them:
  - `体現形_一覧` for the シリーズ;
  - `書影` with `is_main` for the cover;
  - `体現形_実効_結合商標` for the mark, else the 出版社's first mark by
    `display_order`.

  It stays `security_invoker`, with its comment updated. It is a
  `CREATE OR REPLACE VIEW` with the columns appended, so the existing ones keep
  their places.

- **`isbn_holding`** gains `cover_path`, `mark_path` and `mark_mime`, appended
  the same way. The snapshot grows by three short text columns per row.
- **`isbn_lookup`** returns the same three as well. Its return type changes, so
  the migration does `DROP FUNCTION` and then `CREATE FUNCTION`, and re-states
  the grants that `platform/api-access` requires (anon refused, authenticated at
  aal2 allowed). pgTAP covers the new columns and the grants.
- **Order of deployment:** the client tolerates the columns being absent (falls
  back to today's look) for the window between `deploy:migrate` and
  `deploy:sync`.

**D9. An owned result's images, saved on the device.**

- **The cover:** `cover_path`, else Amazon's for a 978 ISBN. **The mark:**
  `mark_path`.
- **Saved at sync (owner, Gate 1):** after each sync, the client fetches every
  owned 体現形's main 書影 and every mark that `isbn_holding` names and is not
  yet in the `images` store, one at a time, and keeps them there (the store
  `cache.js` already uses for list copies). An image no longer named is dropped.
  Amazon stand-ins are not saved for owned copies; only stored 書影.
- **Within a PWA's limits:**
  - before the first bulk fetch, the client asks for persistent storage
    (`navigator.storage.persist()`), and reads `navigator.storage.estimate()`;
  - it fetches covers through imgproxy at the card's display size (2× the
    thumbnail), not the original, which keeps each to tens of KB;
  - if the estimate says the set won't fit in the quota with room to spare, it
    stops and says so in the storage line on ☰, and the result falls back to
    the network;
  - the plan's first task measures the real total (owned 書影 count × the
    resized size) and records it here, before any bulk fetch is written.
- **Shown:** read from the `images` store; else, online, fetched and shown;
  offline with neither, the place is empty, with no placeholder.
- **The layout** is a card's: cover left, mark right, title and ISBN between,
  under shop-scan-verdict's band.

## Label pairs (draft for the label pass)

| Key                  | 日本語                       | English              |
| -------------------- | ---------------------------- | -------------------- |
| `section.check`      | 要確認                       | To check             |
| `section.adds`       | (`addsHeading`) 追加した資料 | Adds                 |
| `section.candidates` | 候補                         | Candidates           |
| `order.newest`       | 発売日が新しい順             | Newest first         |
| `order.oldest`       | 発売日が古い順               | Oldest first         |
| `fold.range`         | {first}–{last}巻             | Vols. {first}–{last} |
| `fold.count`         | {n}冊                        | {n} vols.            |
| `order.yuriFirst`    | 百合を先に                   | Yuri first           |

## Risks

- **Two sticky levels on iOS** (section heading, then group heading) need exact
  offsets. A measured `--header-height` is already set by `app.js`. The section
  heading's height is added the same way.
- **A long fold opened at once** loads many Amazon covers. They load lazily
  (`loading="lazy"`), and a 979 ISBN never asks.
- **Natural order of 巻次 on the device** must match the database's collation
  for ranges like 25.2 and 25.10. `Intl.Collator('ja', {numeric: true})` gives
  that order. A test covers 25.2 before 25.10.
- **iOS storage for a Home Screen web app** is read from WebKit's documentation
  (a share of the disk; persistence granted by heuristics). Per the live-shapes
  rule, it is checked on the owner's iPhone (the ☰ storage line) before the
  bulk fetch is relied on.
