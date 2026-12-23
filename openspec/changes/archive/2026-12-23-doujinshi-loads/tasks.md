# Tasks: doujinshi-loads

One item per task in `plan.md`.

## 1. The credit table's order

- [x] 1.1 The Airtable schema re-export; `同人誌_関連.display_order` with its
      deferrable key, CHECK and comments; pgTAP 430, 216's forbidden list, the
      glossary's 関連 row and `manga.sql`

## 2. The #223 fix for circles

- [x] 2.1 `ledger.unedited`, the two report kinds, `place`, and the step's new
      order: withdraw, split, place, then the access point from the first circle

## 3. 作家 as credits

- [x] 3.1 `Planned.authors`, `resolve_credits`, `guest_credits`, and the step's
      credits, placed as circles are

## 4. Covers

- [x] 4.1 `ALLOWED`, `IMAGE_STEPS`, the step's `images`, `cover_rows`, and
      covers no longer given reported `gone`

## 5. The owner's first load

- [x] 5.1 `deploy/README.md`: step 14's load line, and the new section with the
      migration, the load with covers and the check

## 6. Verification

- [x] 6.1 Every check, the scenario → test map, and the PR (`Fixes #223`,
      `Part of #311`)
- [x] 6.2 Gate 4: the owner runs the first load on euterpe, and the check and
      the review CSV agree
- [x] 6.3 Archive the change (`/opsx:archive`)
