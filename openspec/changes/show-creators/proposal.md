# Proposal: show-creators

Change issue: #550. Light path suggested (docs/workflow.md): one migration that
only changes read views, and a few decisions rather than an architecture.

## Why

The owner, 2026-12-27: "I need to be able to see author names and readings on
volume listings."

No listing in the app names an author. A card shows the title, 巻次, 版表示,
出版社, シリーズ and ISBN, and the views behind it (`shop_copy`,
`shop_pending_copy`, `isbn_holding`, `discovery_candidates` and the function
`isbn_lookup`) carry no creators. The database has them: `体現形_関連` gives
each volume's credits with the name printed on it, or else the person's
優先名称, and the reading.

## What Changes

- **A creator line on every volume card,** under the title and 版表示: 「仲谷鳰
  （ナカタニ ニオ）」, and 「、」 between people. It appears on:
  - the shopping lists' cards;
  - 検索's cards and its owned matches;
  - a scan's cards and its owned results;
  - 新刊's cards, its folded rows and its detail pane;
  - the sheet that opens when a card is tapped.
- **Offline too.** The names come with the rows the app already saves.
- **Long lists fold.** A volume with more than three creators, such as an
  anthology, shows the first three and 「ほか9名」, which opens the rest in
  place.
- **The views carry the creators,** in one order and with the same people
  everywhere.

## What it can't show yet

A 著作 that discovery or the app made has no credits, because adds don't write
them (#377). Its cards have no creator line. A new volume of a 著作 that has
credits does have one, because the credits are on the 著作.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/credits`: ADDED "A volume's creators for display".
- `client/shopping-pwa`: ADDED "Volume listings name their creators"; MODIFIED
  "Cards show every value in full" (the creators, and their fold).
- `client/triage-page`: ADDED "Candidates name their creators".

## Impact

- One migration: columns appended to four views, `isbn_lookup` recreated with
  one more column, and one helper view. No table changes, and no data is
  written.
- `app/shop/`: a new `creators.js`, and `lists.js`, `search.js`, `scan.js`,
  `triage.js`, `edit.js`, `shop.css`, `i18n.js` and the service worker's
  version.
- `manga.sql`, regenerated.
- Tests: pgTAP for the views, and stack tests in WebKit for the cards.
- Deploying needs `deploy:migrate` and then `deploy:sync` from the owner's
  laptop.
- `cart-before-lookup` (#548) also changes `scan.js`, in the results with no
  copy. The two share no requirement. Whichever merges second rebases.

**Relies on:** ADR-009 (names, readings and the comma form), ADR-011 (credits on
anthology volumes), ADR-003 (the shop app) and `docs/domain/glossary.md`
(著者名,
著者名ヨミ, 優先名称の読み). No new Japanese identifier and no glossary row.

## Non-goals

- Writing credits for adds (#377).
- Searching or filtering by author.
- Creators on 会計 board lines and in 購入履歴 (owner question 2).
- A 同人誌's individual makers. Its cards already show its サークル.
- Role labels such as 原作 and 作画. The loader gives a 紙単行本's creators the
  role `unknown`, because Airtable doesn't record one.

## Owner questions

Answered 2026-12-27: the owner approved the gate, taking the recommendation on
each question below.

1. **Whose readings?** Your message can mean the authors' readings, or the
   titles' as well.
   - **(a, recommended)** The authors' only.
   - (b) The titles' too, on a line of their own under the title.
2. **Which screens?**
   - **(a, recommended)** Every card listed above, but not the 会計 board or
     購入履歴, whose lines are about prices.
   - (b) Those two as well.
3. **How is a long list shown?**
   - **(a, recommended)** The first three, then 「ほか9名」, which opens the
     rest in place.
   - (b) Every name, always. An anthology's card could fill the screen.
