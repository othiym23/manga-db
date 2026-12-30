# Proposal: doujinshi-jan

Change issue: #555, a sub-issue of #305. **Full path** (docs/workflow.md): it
changes the schema, a database function and the scan view. This is Gate 1.
`design.md` and `tasks.md` are stubs until it is approved.

## Why

After entering a large receipt from 書泉ブックタワー, the owner wrote
(2026-12-30):

> I bought a bunch of Galette volumes, which are technically doujinshi but have
> JANs that look like 4580595041115. it would be nice to be able to look them up

ガレット is a 同人誌 (owner, 2026-12-19, #305) sold in shops under an ordinary
product JAN, not an ISBN or a magazine's 491 code. Today such a code leads
nowhere:

- **Scanned:** the camera reads it and drops it without a message. `acceptCode`
  (`app/shop/isbn.js`) takes only 978, 979 and 491 codes.
- **Typed,** on スキャン or from the 会計 board: the app
  says 「ISBNまたは雑誌コードが正しくありません」, though the code is valid.
- **In the database:** a 同人誌 has no place for a code, and `体現形` takes only
  192 and 491 codes in `書籍JANコード`.
- **From Airtable:** 22 号 hold a 458 JAN (census of 2026-12-18), but the loader
  leaves ガレット out until #305. So the ガレット already in Airtable are not in
  the app at all.

## What Changes

1. **A 同人誌 can hold one JAN.** No two 同人誌 share one. It is checked as
   other codes are: 13 digits, a right check digit, and a Japanese prefix (45 or
   49, but not a magazine's 491).
2. **Scanning or typing a JAN finds its 同人誌**, online and offline, with the
   same answer a book gives: owned, wanted (with its card and 「カゴに入れる」),
   or known only.
3. **A JAN nothing has** shows 「データベースにありません」 with two ways on:
   - 「同人誌を登録」 opens the existing form with the JAN filled in. The status
     starts at 買いたい, not 購入済み, so a book bought in a shop can go in the
     cart and onto its receipt;
   - 「登録済みの同人誌に付ける」 finds a 同人誌 already registered and gives it
     the JAN.
4. **A JAN given to the wrong 同人誌** can be taken off from the scan result.
5. **The 会計 board takes a JAN** from 「＋ スキャンして追加」: a listed copy
   goes in the cart; anything else becomes an uncatalogued 同人誌 line with the
   code filled in.

The first scan of each new issue still needs its title typed once. Every later
scan finds it.

## Where a JAN's title could come from

No source is asked in this change. This is what documentation and a web search
showed on 2026-12-30. No lookup of a real JAN was sent to any of them.

| Source                                                                                     | By JAN?                           | What is known                                                                                                                                                            |
| ------------------------------------------------------------------------------------------ | --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Airtable's 号 (#305)                                                                       | Yes                               | 22 issues, with the owner's own status. The best source, but only for issues already entered there                                                                       |
| GaletteWorks' own list (<https://galetteweb.com/hanbai>)                                   | Unknown                           | A 発行物一覧 page exists. Not opened: it is a publisher's site (question 5)                                                                                              |
| [Verified by GS1](https://vbg.gs1jp.org/), GS1 Japan                                       | Yes                               | 30 free searches a day per address. Shows what the code's owner registered; whether GaletteWorks registered titles is unknown. Its terms limit use to one's own business |
| [Yahoo!ショッピング API](https://developer.yahoo.co.jp/webapi/shopping/v3/itemsearch.html) | Yes (`jan_code`)                  | Needs a client ID; 1 request a second. Finds only what a shop lists there with its JAN                                                                                   |
| [楽天ブックス API](https://webservice.rakuten.co.jp/documentation/books-total-search)      | Yes (`isbnjan`)                   | Needs an application ID and an access key. Whether it stocks ガレット is unknown                                                                                         |
| openBD                                                                                     | No, ISBN only                     | Not useful here                                                                                                                                                          |
| NDL Search                                                                                 | Not known to index product JANs   | Not asked                                                                                                                                                                |
| Amazon                                                                                     | No API (PA-API ended in May 2026) | Not asked                                                                                                                                                                |

A web search for `4580595041115` found no page about ガレット.

## Non-goals

- **The rest of #305:** loading ガレット from Airtable, 巻次 and series links,
  editions, COMITIA links. Until that is done, a ガレット that is only in
  Airtable scans as not in the database.
- **ガレット issues that have an ISBN.** The first issue does: Amazon lists
  創刊号 under ISBN-10 4909068015. Those scan as books today, and #305 decides
  how a 同人誌 holds an ISBN.
- **Asking an outside source for a title** (above).
- **Other barcoded things** (CDs, goods). Their JANs also scan as not in the
  database; an uncatalogued line on the 会計 board already takes them.
- **Matching a scanned ISBN to an existing volume, and deleting duplicates.**
  The owner raised both in the same message; they are separate changes.

## Questions for Gate 1

1. **Do this before the Airtable move?** The alternative is one larger change
   that also loads the ガレット records. _Recommended: this first, then #305's
   move, matching on the JAN so nothing registered by hand is made twice._
2. **Any Japanese product JAN, or only GaletteWorks' codes?** _Recommended: any,
   since other 同人誌 sold in shops carry them too._
3. **買いたい as the starting status when the form opens from a scan?** The form
   otherwise starts at 購入済み for today's date, which records no 購入.
   _Recommended: yes, because a book with a JAN comes from a shop with a
   receipt._
4. **Leave outside sources out for now?** _Recommended: yes. Typing a title once
   per issue is a small cost, and no source is known to have these._
5. **May Claude open GaletteWorks' list page once,** in a plain request, to see
   whether it prints JANs? If it does, a follow-up issue could fill in titles.
   _Recommended: yes, one request. Nothing in this change waits for it._

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/doujinshi`: a 同人誌's JAN, looking one up, entering one with it, and
  giving or taking it off later.
- `client/shopping-pwa`: scanning and typing a JAN, its result, the form and
  the 会計 board.

## Japanese identifiers

One new term, **JANコード**, for the column or table and the form's label. The
glossary has 書籍JANコード and 定期刊行物JANコード but not the plain word; its
row, sourced from GS1 Japan's documents, is the first task. `docs/domain/`
(`identifiers.md`, `doujinshi.md`) gains a short section on product JANs on
同人誌, which neither covers today. New button labels are settled in the design.

## Relies on

- **ADRs:** ADR-001 §4 (同人誌 as their own entity), ADR-006 (a missing link is
  a missing row), ADR-007, ADR-008 (naming), ADR-010.
- **Domain:** `docs/domain/identifiers.md`, `docs/domain/doujinshi.md`,
  `docs/domain/glossary.md`.
- **Changes:** `doujinshi-entry` (its entry function takes new optional keys, so
  entries already queued on the phone stay valid) and `shop-magazines` (the scan
  path a 491 code takes).

## Impact

- **Migration:** the JAN with its check and uniqueness, the entry function's new
  key, a function to give a JAN or take it off, and the JAN in the 同人誌 list
  the app syncs. pgTAP and `manga.sql`.
- **App:** `isbn.js`, `scan.js`, the entry form, the 会計 board's scan, labels.
- **Overlap:** the ISBN-matching change will probably modify "Scan a barcode"
  too. Whichever archives second rebases its copy.
- **Deploy:** `deploy:migrate`, then `deploy:sync`, from the owner's laptop
  (from 2027-01-06).
