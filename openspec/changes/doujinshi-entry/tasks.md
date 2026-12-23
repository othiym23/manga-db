# Tasks: doujinshi-entry

One item per task in `plan.md`. Part one (1–7) merges and deploys alone; part
two (8–11) starts from `main` after it.

## Part one: the entry, its copy, and 「購入済みにする」

- [x] 1.1 The `doujinshi_entry` origin, the tables `doujinshi_entry` and
      `doujinshi_entry_circle`, `check_origin` and `item_provenance`, with pgTAP
      440 and `manga.sql` (plan Task 1)
- [x] 1.2 `record_doujinshi`, its grants, the rest of 440, and the two-session
      race test (plan Task 2)
- [x] 1.3 `entry.js`'s rules and the snapshot sources `成人指定`, `即売会` and
      `即売会_回次`, with bun tests (plan Task 3)
- [x] 1.4 The entry form and its queued write, with the stack tests (plan
      Task 4)
- [x] 1.5 「購入済みにする」, `pending` at the market, waiting cards and
      「同人誌を登録」 per circle (plan Task 5)
- [x] 1.6 The glossary: a sourced 登録 row; 既刊 as a UI label (plan Task 6)
- [x] 1.7 Deploy step 32 (part one) and every check (plan Task 7); the part-one
      PR is the owner's, after the whole-branch review

## Part two: the cover photo

- [ ] 2.1 `attach_doujinshi_cover`, with pgTAP 441 (plan Task 8)
- [ ] 2.2 IndexedDB version 2 with `photos`, and the photo's reduction, with the
      captured Storage reply (plan Task 9)
- [ ] 2.3 The photo in the form, the blur, and the queued upload (plan Task 10)
- [ ] 2.4 Deploy step 30 (part two), every check, and the part-two PR (plan
      Task 11)

## Verification, Gate 4 and archive

- [ ] 3.1 Every check and the scenario → test map in each PR (plan Task 12)
- [ ] 3.2 Gate 4: the owner's checks after each deploy, on the iPhone for part
      two
- [ ] 3.3 Archive with `/opsx:archive` once both parts pass Gate 4
