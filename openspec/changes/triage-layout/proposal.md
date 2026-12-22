# Proposal: triage-layout

Change issue: #420, with the scan follow-up from shop-scan-verdict (covers and
結合商標 on an owned result). **Full path** (docs/workflow.md): it changes two
views and a lookup function, so the design and the plan get their own gates.
This file and the spec deltas are for Gate 1. `design.md` is a draft for Gate 2,
and Claude Code writes `plan.md`. The boards are on the design canvas
("Triage-*", "Scan-Owned-Cover"), with sample data.

## Why

**新刊 (#420).** On 2026-12-21 the owner said: "it's not visually clear that
there are different categories of item in this view, or why some of them have
different intents/actions available". The view stacks three kinds of card that
look alike, and only one heading says which is which:

- unlinked 出版社 names;
- adds, kept or not, many of them settled and reading only "Added";
- the candidates.

The candidates are newest-discovered first, one card each, with every field
labelled (Title, Edition, Volume, Release date, Publisher, ISBN). They have:

- no シリーズ and no 結合商標, so a candidate can't look like the shop's cards;
- no grouping, so a long series (40-odd volumes of one work) is spread through
  the list;
- no way to order by release date.

The owner asked for all of these on 2026-12-20: "group by work", "collapse
those", "sort in both forward and reverse chronological publication (release)
date order", "useful to group by a 出版社 -> シリーズ cascade".

**Scanning.** shop-scan-verdict leads an owned result with its verdict, but the
result has no cover or mark, because `isbn_holding` and `isbn_lookup` return
neither. The owner listed the cover and the logotype among the things a row most
needs (2026-12-20).

## What Changes

- **新刊 in three sections, each with its own heading and card form:**
  1. **要確認:** the unlinked 出版社 names and the adds that need the owner,
     each card led by a band naming its reason. This is the band from
     shop-scan-verdict, so the same shape means "look at this".
  2. **追加した資料:** the other adds, as compact rows with their state. The
     section is closed until opened, with its count in the heading.
  3. **候補:** the candidates, drawn as the shop draws a card (cover, title and
     巻次, 出版社 · シリーズ, mark), with their four actions.

  Each heading stays under the bar while its section scrolls, so a card's group
  is always named. An empty section is not shown.

- **Candidates grouped by 出版社, then シリーズ,** with the same sticky headings
  as the want list (shop-native-chrome D8).
- **A work with 3 or more candidates folds into one row:** title, 巻次 range,
  count and mark. It opens in place to its volumes, each with its actions.
- **Ordered by release date,** newest or oldest first, from a menu in 候補's
  heading, remembered on the device. Undated candidates come last.
- **Yuri first:** a switch beside the order menu puts the candidates whose
  effective terms include 百合 ahead of the rest, on until turned off.
- **Each candidate shows only what tells it apart:** no field labels. The
  edition shows only when it isn't 単行本. The release date is short
  (「1月17日」).
- **An owned scan result shows its cover on the left and its mark on the
  right,** as a card does. Every owned cover is saved on the device at sync, so
  it shows offline too.
- **Data:**
  - `discovery_candidates` gains the 著作, the シリーズ, the main 書影 and the
    effective mark and the effective terms (as `shop_copy` has them);
  - `isbn_holding` and `isbn_lookup` gain the cover and mark.

## The owner's answers (Gate 1, 2026-12-22)

1. **Settled adds stay 7 days.** An add that is `added` with no warning, or
   `withdrawn`, stays in 追加した資料 for 7 days after it settled, then leaves
   the view. An add with a warning stays until the warning is gone. The owner's
   condition: a settled add must be "eligible for adding to a cart as soon as
   it's settled". It already is (a settled `want` add is a `want` 個別資料, so
   the next sync puts it on the want list), and a scenario now pins it.
2. **A work folds at 3 or more candidates** in one シリーズ. One or two stay as
   cards.
3. **Yuri first is in this change:** a switch beside the order menu, on until
   the owner turns it off. It reads each candidate's effective terms, so a
   candidate in a 百合 シリーズ (百合姫コミックス, つぼみ) counts before the
   audience work of #430 lands.
4. **Every owned cover is saved on the device,** "as long as that fits within
   the limitations of a PWA". The design measures the total, checks it against
   iOS's quota for a Home Screen web app, and asks for persistent storage.

## Not in this change

- **The iPad layouts** (split view for 新刊, two columns for 会計).
- **Bulk actions on a folded work** (dismiss all).
- **The label pass (#423).** New strings come as label pairs, drafted in
  `design.md`.

## Impact

- **Migrations:** replace `discovery_candidates` and `isbn_holding`, and
  recreate `isbn_lookup` with a wider return type (its grants re-stated). pgTAP
  for each, and `manga.sql`.
- **Client:**
  - `app/shop/triage.js` (sections, grouping, folding, order), `adds.js` (rows),
    `scan.js` (cover and mark), `index.html`, `shop.css`;
  - `i18n.js` (label pairs);
  - `sync.js`/`cache.js` (the snapshot's new columns).
- **Specs:**
  - `client/triage-page`: 1 requirement modified, 5 added;
  - `client/shopping-pwa`: 2 added.
- **Stack tests in WebKit,** at 320 and 390 px, in both languages and themes.
