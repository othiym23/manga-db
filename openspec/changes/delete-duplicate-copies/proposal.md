# Proposal: delete-duplicate-copies

Change issue: #552. Full path (Gates 1–3 separate), because this deletes data
and can't be undone in the app.

## Why

The owner, 2026-12-30: "I have some duplicates in the shopping list, either
because they got created by separate paths or because I ended up adding them by
barcode. I would like to be able to delete duplicates (after confirming that
they're actually a duplicate on the back end and confirming with me that I want
to delete the duplicate)."

The app can't delete a copy today. 見送り in 新刊 removes only a 未定
(`pending`) copy that discovery found, and the card editor can only move a
duplicate to another list.

The code has four ways to list one volume twice. The live list hasn't been
checked, so which of them the owner's duplicates came from isn't known.

1. **A barcode add beside a volume with another ISBN.** The worker finds the
   right 著作 and 巻, but reuses a volume only when it has no ISBN. Otherwise it
   makes a second 体現形.
2. **A barcode add whose NDL title doesn't match the 著作's title.** The worker
   makes a new 著作.
3. **The Airtable load beside a discovered volume,** when the 出版社 or 版表示
   differ.
4. **The Airtable load after a discovered copy has left 未定** (#324). One
   体現形 gets two copies.

## What Changes

- **「重複を削除」 in a card's editor.** It asks the server whether the same
  volume is in the database twice. If it is, a sheet shows both: cover, title,
  巻次, ISBN, 出版社, status, メモ, and any purchase.
- **The server decides what counts as a duplicate:**

  | The two copies                                                              | Answer                                       |
  | --------------------------------------------------------------------------- | -------------------------------------------- |
  | Are of one 体現形                                                           | Duplicate                                    |
  | Share 著作, 巻次, edition type and 版表示, and nothing they record differs  | Duplicate                                    |
  | Share all of those, but both have an ISBN and they differ, or the 出版社 do | Duplicate once the owner says which is right |
  | Are under two 著作 with the same title and 出版社, and no ISBN differs      | Duplicate                                    |
  | Differ in anything else, such as 通常版 and 特装版                          | Not a duplicate. The app says none was found |

- **The owner confirms.** The sheet marks which copy goes and which stays, and
  the owner can swap them. Nothing is deleted before 「削除する」, and the
  server checks again when the deletion arrives.
- **What happens to what the deleted copy held:**

  | On the deleted copy                                  | What happens                                                        |
  | ---------------------------------------------------- | ------------------------------------------------------------------- |
  | A purchase                                           | Can't occur. A bought or owned copy is never deleted                |
  | Its status                                           | Goes with it. The copy that stays keeps its own                     |
  | Its ISBN                                             | Moves to the volume that stays, if that has none or the owner chose |
  | メモ                                                 | Added to the メモ of the copy that stays                            |
  | Cover, シリーズ, release date and links              | Fill whatever the volume that stays is missing                      |
  | The barcode add that made it                         | Points to the copy that stays, so the add stays settled             |
  | Its 体現形, 巻 and 著作, once nothing else uses them | Deleted                                                             |

- **It doesn't come back.** Both ISBNs stay recorded as seen, so discovery
  doesn't offer the volume again. The Airtable load already leaves a deleted row
  deleted.
- **A record is kept** of what was deleted and into which copy, so a mistake can
  be repaired by hand.

## Capabilities

### New Capabilities

- `catalog/duplicate-copies`: what counts as a duplicate, and what deleting one
  does.

### Modified Capabilities

- `client/shopping-pwa`: ADDED "A duplicate is found from a card's editor" and
  "The owner confirms before a duplicate is deleted".
- `platform/api-access`: ADDED "Only the owner deletes a duplicate".

## Impact

- **Schema:** one migration with a check function, a deletion function and a
  table of deletions. No existing table changes.
- **App:** `app/shop/` (the editor, a new sheet, the write queue, labels).
- **Loader:** no change. If the deleted copy came from Airtable, later edits to
  its Airtable record no longer reach the database, and the load report lists it
  as deleted.
- **Tests:** pgTAP for the rules, a loader test for a re-run after a deletion,
  and stack tests for the sheet.
- **Deploy:** `deploy:migrate`, then `deploy:sync`, from the owner's laptop.
- **Relies on:** ADR-001 §4 and §7 (copies and statuses), ADR-005 (migrations),
  ADR-006 (keys and nulls), ADR-007 (SERIALIZABLE), ADR-008 (naming) and
  `docs/domain/glossary.md` (複本, 削除, 版表示).
- **Japanese identifiers:** none new. 「重複を削除」 is a screen label. 複本
  isn't used for it, because the glossary's 複本 is a real second copy of a
  book, not a record entered twice.
- **Related change:** correcting a volume's ISBN is a separate request from the
  same message. When the right ISBN is already on the other record, that is a
  duplicate and belongs here.

## Non-goals

- **Stopping duplicates from being made.** #324 covers the fourth cause.
- **Deleting a copy that isn't a duplicate.**
- **Two copies that are both bought or owned.** Each may be a real book with its
  own receipt.
- **同人誌.** They have no ISBN and follow other identity rules.
- **Undo in the app.** The confirmation comes first, and the record allows a
  repair by hand.

## Owner questions (Gate 1)

1. **The two records have different ISBNs, or different 出版社.** This is what
   scanning a volume with a wrong recorded ISBN leaves behind.
   - **(a, recommended)** Allow it within one 著作, after you pick the ISBN
     printed on the book. The risk is a real reissue recorded as 通常版, so the
     sheet shows both covers.
   - (b) Refuse until the ISBN is corrected.
2. **The volume is under two 著作.**
   - **(a, recommended)** Allow it when the titles are the same apart from
     spaces, punctuation and character width, and nothing else differs. Titles
     that differ in wording are refused. A manga and its novel can share a
     title, so the sheet warns that the 著作 differ.
   - (b) Refuse, and handle two 著作 in a later change.
3. **Which copy goes?**
   - **(a, recommended)** The one whose card you opened, with a button to swap.
     The copy that stays keeps its status.
   - (b) The app picks, and the copy that stays takes the status nearer to
     buying.
4. **How do you find duplicates?**
   - **(a, recommended)** From a card you already suspect.
   - (b) Also a list of every duplicate the server can find.
