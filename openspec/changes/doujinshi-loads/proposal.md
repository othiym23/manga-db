# Proposal: doujinshi-loads

Change issue: #311. **Full path** (docs/workflow.md): loading 作家 as credits
(owner, Gate 1) needs a migration on the 同人誌 credit table, so the design and
the plan each get their own gate. The owner approved Gate 1 on 2026-12-22, with
the answers below. `design.md` lists what is left open; `tasks.md` is a
placeholder until the plan.

## Why

The owner enters 同人誌 in Airtable and loads them with
`mise run load -- --only サークル 同人誌` (owner, 2026-12-19). Two things
entered there never reach the database (#311):

1. **Covers.** Airtable's 同人誌 table has a `Cover` attachment field, but the
   同人誌 step loads no images: it is not in `IMAGE_STEPS`
   (`scripts/load/__main__.py`), and nothing writes `同人誌_書影`.
2. **作家.** The 同人誌 step reads サークル and Series, not 作家. The owner:
   "capturing both circle and artist is kinda key, so let's do that now."

#311 also asked for purchases that name their 同人誌. Airtable's 購入 has no
link to 同人誌, and the owner has chosen to record 同人誌 purchases only in the
app (change `doujinshi-entry`, #312), so that half is dropped.

The step also carries #223: a circle position taken by an owner-added link fails
the whole 同人誌 step at commit. The owner asked for it to be fixed here.

## What Airtable holds (read 2026-12-22)

`airtable_schema.json` was exported again today. It is unchanged since the
2026-12-04 refresh.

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
  - **作家:** all 47 records link 作家 (51 links in all). The field links the
    著者 table, the same records the 著者 step loads as 個人. Every one of the
    51 is a member (著者 link) of the 同人誌's own circle today. Airtable gives
    no role for them.
- **購入:** 150 records; none can link a 同人誌, and none is at a 同人誌 venue
  or shop.

## What the schema holds

- **`同人誌_関連`** already exists (ADR-001 §7: "the `doujinshi_creator` join
  table captures individual participation with optional pseudonyms", renamed in
  ADR-008's naming pass). It links a 同人誌 and a 個人, at most once each (its
  key is the pair), with an optional `credited_name`. It has no order, no role
  (関連指示子), no table comment and no `FD:` line, and no spec requirement
  covers it.
- **`関連`**, the credit table for 著作, 表現形 and 体現形, does not take a
  同人誌 (ADR-001 §4: 同人誌 are their own entity).
- **`個人_サークル`** holds circle membership.

## What Changes

- **作家 load as credits on the 同人誌.** Each 作家 link of a 同人誌 record
  becomes a credit of the 同人誌 on the 個人 its 著者 record loaded as, in
  Airtable's link order, in `同人誌_関連`. No 個人 is created or matched by
  name: a link to a 著者 record that did not load is reported as unresolved, as
  circle links are. Credits follow the record like circle links: a credit the
  loader wrote and Airtable no longer gives is removed unless changed in
  Postgres, and a credit the owner added in Postgres is never removed.
- **The credit table gets what it lacks** (a migration): a position, so credits
  keep their order; a table comment with its `FD:` line; and, if the design
  chooses, a role (open question). Its requirement goes into catalog/doujinshi.
- **The membership check stays as a report.** A credited 作家 who is a member of
  none of the 同人誌's circles is loaded and reported, not refused. Today there
  are none.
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
  the owner added in the app has no ledger row and is never touched.
- **#223 is fixed.** Before linking a circle at a position, the step checks
  whether a link from outside the ledger (one the owner added) holds it. If so,
  the loaded circle goes after the last position in use, and the report names
  the 同人誌. The step no longer fails at commit.

## Non-goals

- **Purchases that name 同人誌** (owner, answer 1): recorded in the app
  (`doujinshi-entry`).
- **Entering 同人誌 in the app** (#312).
- **Showing 同人誌 covers or credits in the app**, or searching 同人誌 by a
  credited 作家's name (open for the design, below, but not required here).
- **Creating or matching 個人 by name** from 作家: 作家 links point at 著者
  records, which the 著者 step loads.
- **Writing to Airtable.**
- **ガレット and #305's model changes.**

## Owner answers (Gate 1, approved 2026-12-22)

1. **Purchases naming a 同人誌:** recorded only in the app; the purchase half is
   dropped.
2. **作家:** "capturing both circle and artist is kinda key, so let's do that
   now": load them as credits on the 同人誌.
3. **#223:** fixed in this change.
4. **The first load with covers** runs before the trip.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/doujinshi`: a requirement for a 同人誌's credits (the 個人 who made
  it, in order, each at most once).
- `ingestion/airtable-loaders`: "Each source record has one defined target" is
  modified (Cover and 作家 now load). Added: 同人誌 covers load into Storage;
  作家 load as credits, with the membership report; a circle or credit position
  taken in Postgres no longer fails the step (widened by the design, D7).

## Japanese identifiers

No new Japanese table. `同人誌_関連` exists and is covered by the glossary rows
同人誌 (which lists it) and 関連. The position column will be English
(`display_order`, as on `同人誌_サークル`). If the design adds a role, the
column is `関連指示子` (glossary row exists, verified); a new designator value
would need its own sourced row, which is a task, not a guess. The glossary row
for 関連 doesn't list `同人誌_関連` among its identifiers: adding it there is a
task.

## Relies on

- **ADRs:** ADR-001 §4 and §7 (同人誌 as their own entity; their credit table
  with credited names), ADR-006 §3 and its `FD:` rule, ADR-007, ADR-008 and
  ADR-009 (persons, names and readings: unchanged, since no 個人 is created),
  ADR-010.
- **Domain:** `docs/domain/doujinshi.md`, `docs/domain/glossary.md`.
- **Specs:** `catalog/doujinshi`, `catalog/creator-authority` ("Circles have
  members"), `catalog/credits` (for contrast: 関連 does not take a 同人誌),
  `ingestion/airtable-loaders`.
- **Code:** `scripts/load/doujinshi.py`, `people.py` (著者 → 個人 in the
  ledger), `storage.py`, `__main__.py` (`IMAGE_STEPS`).
- **Related:** #312 (also writes `同人誌_書影`: both follow one object path
  rule), #305, #223 (fixed here).

## Impact

- **Migration:** `同人誌_関連` gains its position (and a role, if the design
  says so), a table comment with its `FD:` line, and grants checked against spec
  platform/api-access. pgTAP for it, and `manga.sql`.
- **Loaders:** the 同人誌 step takes `images`, loads credits, and checks circle
  positions (#223). pytest for the plan functions, and the stack test for the
  step.
- **Deploy:** the migration through `deploy:migrate`, then the first load with
  covers before the trip (owner, answer 4): 47 images, 79 MB, which needs
  `STORAGE_URL` and `STORAGE_SERVICE_KEY` (`deploy/README.md` step 11). The
  README's line for `--only サークル 同人誌` should say covers and credits now
  come too.
