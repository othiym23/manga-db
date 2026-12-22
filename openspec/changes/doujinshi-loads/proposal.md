# Proposal: doujinshi-loads

Change issue: #311. **Light path suggested** (docs/workflow.md): the cover half
reuses the image code that the volume and label steps already use, and the
purchase half is one more link type in the purchases step. Neither adds a table.
The owner chooses the path; if it is the light one, a short `design.md` and
`tasks.md` follow this gate together. This file and the spec delta are for
Gate 1.

## Why

The owner enters 同人誌 in Airtable and loads them with
`mise run load -- --only サークル 同人誌` (owner, 2026-12-19). Two things
entered there never reach the database (#311):

1. **Covers.** Airtable's 同人誌 table has a `Cover` attachment field, but the
   同人誌 step loads no images: it is not in `IMAGE_STEPS`
   (`scripts/load/__main__.py`), and nothing writes `同人誌_書影`.
2. **Purchases.** Airtable's 購入 table has no link to 同人誌. Its links are
   販売店, `volumes`, `LN volumes`, `issues` and `電子の巻`. A purchase
   therefore can't name a 同人誌 copy in Airtable, and the purchases step has
   nothing to load.

## What Airtable holds (read 2026-12-22)

`airtable_schema.json` was exported again today. It is unchanged since the
2026-12-04 refresh: no field was added, so 購入 still has no 同人誌 link.

- **同人誌:** 47 records, and every one has a `Cover`, with exactly one
  attachment each. That is 47 images: 39 PNG and 8 JPEG, between 0.2 and 5.5 MB
  (median 1.2 MB), 79 MB in all. A first load with images uploads all 47.
  - **Events:** 18 at コミケット103, 8 at 102, and the rest spread over other
    Comikets, COMITIA, こみっくトレジャー and 秋葉原超同人祭+; 2 have none. None
    is at C107 yet: the C107 books the owner meant to enter (#311, "about 50")
    are not in Airtable today.
  - **Ratings:** 31 All ages, 5 R-15 and 11 R-18.
  - **Other fields:** every record links exactly one サークル, 25 link `Series`,
    and 43 have a Purchase link.
  - **作家:** all 47 records link 作家 (51 links in all), and every one of those
    51 people is a member (著者 link) of the 同人誌's own circle. So
    today 作家 adds nothing the circle links don't already give.
- **購入:** 150 records. None can link a 同人誌 (no field), and none is at a
  同人誌 venue or shop: the 25 stores they use are bookstores, Amazon and
  cdjapan, with no event, とらのあな or メロンブックス among them. **No Airtable
  purchase today names a 同人誌, directly or by its store.**

## What Changes

- **Covers load with the 同人誌 step.** With images on (no `--no-images`), the
  step downloads each `Cover` attachment within the run that read its record,
  stores it in the existing private bucket `doujinshi_cover_image` with its MIME
  type, and links it to the record's 同人誌 as a `同人誌_書影` row. The first
  attachment is the main cover, unless the 同人誌 already has a main cover (from
  the app, #312), in which case none of the loaded ones is. Object paths are
  content-addressed, as for volume covers, so a re-run stores nothing again. An
  attachment of another type (not PNG, JPEG or WebP) is skipped and reported.
  With `--no-images` the step behaves as today.
- **Covers follow the record** under the load ledger's rules, as volume covers
  do (`scripts/load/volumes.py`, `_cover_rows`): `is_main` is written only when
  the row is inserted, so the owner's choice of main cover stands, and a cover
  the owner added in the app has no ledger row and is never touched. What a
  re-run does with a cover removed in Airtable is the ledger's existing
  behaviour; the design confirms it against the volume step.
- **Purchases may name 同人誌,** if the owner adds a link field to Airtable's
  購入 (owner question 1). Each linked 同人誌 record's loaded copy becomes a
  line of the 購入, under the existing rules for linked volumes: no price, no
  status or kind before the purchase, no work fact (none is recorded for a
  同人誌 copy, spec catalog/purchases), the copy's status unchanged, and a copy
  on only one purchase line. Until the field exists, the step reads nothing new.
- **作家 stays unloaded** (owner question 3), but the 同人誌 step reports any
  `作家` link whose person is not a member of one of the 同人誌's circles, so a
  credit that the circle doesn't already carry is not lost silently. Today there
  are none.

## Non-goals

- **Entering 同人誌 in the app** (#312, change `doujinshi-entry`).
- **Showing 同人誌 covers in the app**, or hiding adult ones. The images are
  stored; the app doesn't read them yet.
- **Writing to Airtable.** The owner adds any field; Claude never writes there.
- **ガレット and #305's model changes**, and the magazine records it moves.
- **#223** (a circle position taken by an owner-added link fails the whole
  同人誌 step): an open finding on `scripts/load/doujinshi.py`, which this
  change touches. See owner question 4.

## Owner questions (Gate 1)

1. **How should a Comiket purchase name its 同人誌?** Choices: (a) the owner
   adds a link field `同人誌` to Airtable's 購入, and the step loads it as
   above; (b) purchases of 同人誌 are recorded only in the app (#312's entry and
   the 会計 board), and this change drops the purchase half. Today no Airtable
   purchase is at a 同人誌 venue, so (a) helps only purchases entered in
   Airtable from now on. Claude suggests (b) if #312 lands before Comiket 109,
   and (a) for the C107 books if they are entered in Airtable first. With (a),
   the field's exact name is the owner's, and the schema is exported again
   before the design.
2. **A store for event purchases in Airtable.** With (a), a C107 purchase needs
   a 販売店 record for the event (Airtable has none). One record per event
   (「コミックマーケット107」), or one per circle table? This should match
   #312's owner question 1.
3. **作家:** leave it unloaded, with the membership check above, or load it as
   credits on the 同人誌? Loading needs a new link table and a glossary row for
   its name, and today would add nothing. Claude suggests the check alone.
4. **#223:** fix it in this change (detect the taken position and append after
   it, reporting the book), or leave it for its own fix? Claude suggests fixing
   it here, because #312 makes owner-added links more likely and both touch the
   same function.
5. **First load with covers:** 47 images, 79 MB, downloaded from Airtable and
   uploaded to euterpe in one SERIALIZABLE step. Run it on a good connection
   before the trip, or after it?

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ingestion/airtable-loaders`: "Each source record has one defined target" is
  modified (the 同人誌 Cover now loads). Three requirements are added: 同人誌
  covers load into Storage; a 作家 outside the 同人誌's circles is reported;
  purchases may name 同人誌 (dropped if owner question 1 is (b)).

## Japanese identifiers

None new. The step writes `同人誌_書影` (glossary rows 同人誌 and 書影; 書影 is
`unverified`). The Airtable field in owner question 1 is the owner's name for a
field in Airtable, not a schema identifier. If 作家 were loaded (question 3),
its link table would need a glossary row first, as a task.

## Relies on

- **ADRs:** ADR-001 §4 and its rule that images live in Storage with
  `image_path` and `image_mime`; ADR-006 §3; ADR-007; ADR-010.
- **Domain:** `docs/domain/doujinshi.md`, `docs/domain/glossary.md`.
- **Specs:** `ingestion/airtable-loaders` ("Covers and label marks load into
  Storage", "Purchases load from Airtable", the 同人誌 requirements),
  `catalog/doujinshi`, `catalog/purchases`.
- **Code:** `scripts/load/doujinshi.py`, `purchases.py`, `storage.py`,
  `__main__.py` (`IMAGE_STEPS`), `scripts/deploy/storage_buckets.py`.
- **Related:** #312 (also writes `同人誌_書影`: both should follow one object
  path rule), #305, #223.

## Impact

- **Loaders:** the 同人誌 step takes `images`; `purchases.py` reads one more
  link field (only with owner question 1 (a)). pytest for the plan functions and
  the stack test for the step.
- **No migration.** `同人誌_書影` and its bucket already exist.
- **Deploy:** none beyond a load run (`deploy/README.md` step 11), which needs
  `STORAGE_URL` and `STORAGE_SERVICE_KEY` once covers load. The README's line
  for `--only サークル 同人誌` should say covers now come too.
