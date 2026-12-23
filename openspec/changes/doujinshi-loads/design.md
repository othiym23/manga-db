# Design (draft for Gate 2): doujinshi-loads

Change issue: #311. Gate 1 was approved on 2026-12-22 (proposal, "Owner
answers"). The proposal and the spec deltas are the authority; this design
settles how they are built. Decisions marked **my call** are Claude's, for the
owner to correct at Gate 2. No ADR is drafted: every decision here applies an
existing ADR (ADR-001 §7, ADR-006, ADR-007, ADR-009 §1) or the loaders' existing
conventions, and none outlives the change as a new pattern.

## Intent

The owner enters 同人誌 in Airtable and loads them with the 同人誌 step. Two
things entered there never reach the database: the `Cover` attachments and the
`作家` links. Before the trip (leaving around 2026-12-25 for Comiket 109), the
47 同人誌 on euterpe should have their covers and the artists who made them,
next to their circles. The step also carries #223: a circle position the owner
took in Postgres fails the whole step at commit.

## Goals

- 作家 load as ordered credits on the 同人誌, through the 著者 step's ledger.
- Covers load into the private `doujinshi_cover_image` bucket and `同人誌_書影`,
  as volume covers do.
- #223 is fixed for circle links, and the same rule covers credits.
- The first load with covers runs on euterpe before the trip.

## Non-goals

- Purchases that name a 同人誌 (Gate 1 answer 1: the app records them, #312).
- Entering 同人誌 in the app (#312), showing covers or credits in the app, or
  searching by a credited 作家 (but see Question 1).
- Creating or matching 個人 by name.
- A role on a 同人誌 credit (D3), and moving credits into `関連` (#305).
- Writing to Airtable.

## Anti-goals

- A run that fails at commit and names a constraint but not the book (#223's
  symptom).
- A re-run that reports the same thing again when nothing changed.
- A loader that undoes a choice the owner made in Postgres or the app: a main
  cover, a credit, a circle at a position.

## Constraints

- **The ledger** (`scripts/load/ledger.py`) decides what a re-run may change: an
  unedited loaded row follows Airtable, an edited one is kept and reported, and
  a row the owner added has no ledger entry and is never touched.
- **ADR-006:** BCNF, a natural key on every surrogate-keyed table, `FD:` lines
  in `COMMENT ON TABLE`, no NULL for a missing relationship.
- **ADR-007:** each step is one SERIALIZABLE transaction, retried on `40001`
  (`db.retry_serializable`). A retry runs the whole step again, downloads
  included (#132).
- **Airtable attachment URLs expire** about two hours after the fetch, so covers
  are downloaded inside the run.
- **ADR-008:** new names need a sourced glossary row; the position column is
  English (`display_order`, as on `同人誌_サークル`).
- **The deploy path:** schema changes reach euterpe only through
  `deploy:migrate` over `deploy:tunnel`; the owner runs the commands, with
  secrets from `op` in environment variables.

## What exists today (read for this design)

- **`同人誌_関連`** (manga.sql): `(同人誌_id, 個人_id)` primary key,
  `credited_name text` (nullable, non-blank), audit columns and trigger, both
  FKs `ON DELETE RESTRICT`, an index on `個人_id`. No table comment, no `FD:`
  line, no order, no role. Nothing writes it: no loader, function, view or app
  code names it, only pgTAP files 090 and 110. Its grants are the defaults every
  table got: `authenticated` has them, `anon` was revoked (spec
  platform/api-access), and `discovery_worker` has none (that role gets explicit
  grants only).
- **`同人誌_書影`:** surrogate `id`, `image_path` unique (natural key), MIME
  CHECK (PNG, JPEG, WebP), `is_main` with `同人誌_書影_one_main_idx` (one main
  per 同人誌). `storage_buckets.TABLE_BUCKET` already maps it to
  `doujinshi_cover_image`, and `load` already checks that bucket before a run.
- **`個人_サークル`:** membership, `(個人_id, サークル_id)` key, written by the
  サークル step from the サークル record's `著者` links.
- **The 同人誌 step** (`scripts/load/doujinshi.py`): plans records, resolves
  circles through the ledger (unknown stand-in when none load), assigns access
  points, writes 同人誌 rows, withdraws then applies circle, event and fanwork
  links, then the owned copy. It defers
  `同人誌_サークル_同人誌_id_display_order_key` for reorders. It reads no `作家`
  and no `Cover`, and is not in `IMAGE_STEPS`.
- **Volume covers** (`volumes._cover_rows`): `images.store(...)` per record,
  object path `<row id>/<sha256>.<ext>` (`storage.object_path`), ledger part the
  sha256, `is_main` sticky and true only for the first stored attachment when no
  other main exists (`storage.main_cover`). A cover Airtable no longer gives is
  not withdrawn: the row and object stay, and `report_no_longer_produced` lists
  it as `gone`.
- **Step order:** `config.AIRTABLE_TABLES` puts 著者 (and サークル) before
  同人誌. Confirmed.
- **Airtable** (re-exported 2026-12-22 for this design, D11): 同人誌 has `作家`
  (links to 著者, `tbloW8fK9NsigigJ2`) and `Cover` (multipleAttachments).

## Decisions

### D1. `同人誌_関連` is the credit table, and its meaning fits

**Decision:** load credits into the existing `同人誌_関連`. Its one recorded
meaning is ADR-001 §7's: "the `doujinshi_creator` join table captures individual
participation", with the name as credited (ADR-001 §7 amendment, 2026-12-05).
A 作家 link in Airtable says exactly that: this 個人 took part in making
this 同人誌. No code or data gives the table another meaning, since nothing
writes it. Its name is the glossary's 関連 (NCR2018's relationship between a
resource and a 個人, ch. 44), given by ADR-008's naming pass. The
glossary's 同人誌 row lists it already; the 関連 row gains it as an identifier
(a doc task).

**`credited_name` stays and is not loaded.** ADR-009 §1 moved the printed name
off the 関連 credit because a 著作 has several printings, each its own
体現形, so the printed name belongs on the printing (`体現形_著者名`). A
同人誌 _is_ one printing, so its credit is the right place for the name printed
on it: ADR-009 §1's reasoning supports the column here rather than conflicting
with it. Airtable has no such field, so the loader does not manage the column
(it is not among the `Desired` values), and the owner may fill it in later
without the ledger seeing the row as edited. **My call.**

**Alternatives:**

- _A new table (`同人誌_作家`, say)._ Rejected: it would duplicate a table with
  the same meaning, and 作家 has no sourced glossary row as an identifier.
- _`関連` itself, with a 同人誌 target._ Rejected by ADR-001 §4 (同人誌 are
  their own entity; `関連`'s exactly-one target is a 著作, 表現形 or
  体現形), and spec catalog/credits says it does not take a 同人誌. If #305
  makes a 同人誌 a volume of a 著作, its credits move then: each row carries
  over as a 関連 row with its 個人 and order, role `unknown` (D3). That is
  #305's migration, not this one.

### D2. The credit table's shape

**Decision:** one migration adds to `同人誌_関連`:

- `display_order integer NOT NULL`, with `CHECK (display_order > 0)`;
- `UNIQUE (同人誌_id, display_order) DEFERRABLE` (constraint
  `同人誌_関連_同人誌_id_display_order_key`), so a transaction can rewrite the
  order, exactly as on `同人誌_サークル`;
- a table comment with the meaning (D1), the membership rule ("a credited
  個人 need not be a member of the 同人誌's circles"), the sources
  (catalog/doujinshi; ADR-001 §7; ADR-009 §1) and the line
  `FD: 同人誌_id, 個人_id -> display_order, credited_name`;
- a comment on the new unique constraint, as on `同人誌_サークル`'s.

The key stays `(同人誌_id, 個人_id)`: a 個人 is credited at most once per
同人誌 (spec delta). Existing rows, if any, get positions from
`row_number() OVER (PARTITION BY 同人誌_id ORDER BY created_at, 個人_id)` before
`SET NOT NULL`, so the migration applies whatever euterpe holds (most likely
nothing). No grant changes: `authenticated` keeps its defaults, and `anon` and
`discovery_worker` have none.

**Alternatives for the order:**

- _No position; order by `created_at`._ Rejected: the owner orders the links in
  Airtable, and an insert time cannot follow a reorder.
- _A position that is not unique._ Rejected: two credits at one position have no
  order, and `同人誌_サークル` already set the pattern.

### D3. No role column (my call)

Airtable gives no role, and every 作家 today is "the person who made it".

**Decision:** no role now. A credit means "made this 同人誌".

**How a role would be added later:** a migration adds
`関連指示子 text NOT NULL DEFAULT 'unknown'` (existing rows become `unknown`,
never NULL, per ADR-006), with a foreign key to a vocabulary. That change has to
settle two things this one has no data for:

- **Which vocabulary.** `関連指示子`'s rows are keyed by `(name, level)`, with
  level 著作, 表現形 or 体現形, and a 同人誌 is none of them. So either a level
  is added for 同人誌, or it gets a small vocabulary of its own (著者,
  美術制作者, each with a sourced glossary row).
- **The key.** If one 個人 can hold two roles on one 同人誌 (story by one hand,
  art by two), the key becomes `(同人誌_id, 個人_id, 関連指示子)`, which changes
  "each 個人 at most once".

**Alternatives:**

- _`関連指示子` now, every loaded row `unknown`._ Rejected: a column that is
  `unknown` on every row says nothing, and it forces the vocabulary and key
  decisions without any data to make them.
- _A small vocabulary now._ Rejected for the same reason; each value also needs
  a sourced glossary row, which is research, not loader work.

### D4. Person matching: through the ledger only

**Decision:** a 作家 link resolves to the 個人 its 著者 record loaded as,
through `people.person_ids(conn, all_records["著者"])` (the helper the サークル
step uses: records the 著者 plan still loads, whose row still exists). Nothing
is created and nothing is matched by name.

- **Order and repeats:** 作家 record ids in Airtable's link order, repeats
  dropped. If two 著者 records resolve to one 個人, the first keeps the credit.
- **A 作家 whose person isn't loaded** (the 著者 step skipped it, it is not in
  the ledger, or its 個人 was deleted in Postgres) gets no credit and is
  reported `unresolved`, target `同人誌_関連`, detail
  `作家 link with <rec…>: not loaded as 個人`. The record's other credits load.
  As for circle links, `unresolved` fails the run unless `--allow-skips`. The
  著者 step has already failed the run for a skip; this line adds which 同人誌
  it costs.
- **The ledger row:** source 同人誌, the 同人誌 record, target `同人誌_関連`,
  part the 著者 record id; natural `{同人誌_id, 個人_id}`; values the natural
  key plus `display_order` (from D7). No sticky column.
- **Removal:** credits are withdrawn exactly as circle links are
  (`ledger.withdraw`): an unedited credit no record gives any more is deleted;
  an edited one is kept and reported `kept-edited`; an owner-added one has no
  ledger row and is never touched.

### D5. The membership report

**Decision:** each credited 個人 is checked against `個人_サークル` in the
database (the サークル step's links and any the owner added) for the circles the
record links. A 個人 who is a member of none of them is still credited and
reported with a new, informational kind `guest-credit` (`Kind.GUEST_CREDIT`),
target `同人誌_関連`, detail
`作家 <rec…> (<個人 access point>) is a member of none of the record's circles`.
That names the record (source record, and the CSV's title column) and the 著者.

- **No loaded circle** (the 同人誌 links the unknown stand-in): no check. Nobody
  can be a member of a stand-in, and the record is already reported
  (`stand-in-circle` or `unresolved`). **My call.** Amended at Gate 3: the spec
  delta now says so too ("A doujinshi's 作家 load as its credits", scenario "No
  membership check against the stand-in"), since a plan may not follow the
  design against the delta.
- **Re-runs:** the line is a finding about the data, so it is repeated on each
  run while it holds, as `rating-differs` is. Today there are none: all 51 links
  are members.

### D6. The cover step

**Decision:** the 同人誌 step joins `IMAGE_STEPS` and takes
`images: storage.Images | None = None`. With images, after the 同人誌 rows are
written, for each loaded record:

1. `images.store("同人誌_書影", 同人誌_id, attachments, report, "同人誌", record)`
   downloads each `Cover` attachment, checks its MIME type, and uploads it to
   `doujinshi_cover_image` at `<同人誌_id>/<sha256>.<ext>`. `storage.ALLOWED`
   gains `"同人誌_書影": RASTER` (the table's CHECK). A PDF or any other type is
   `skipped` (reported, failing the run), as is a failed download or upload;
   the 同人誌 still loads.
2. **Main cover:** the candidate is the first attachment that was stored. It is
   main only if the 同人誌 has no other main
   (`EXISTS (… is_main AND image_path IS DISTINCT FROM candidate)`, then
   `storage.main_cover`), as for volumes.
3. **Rows:** one `Desired` per stored image: target `同人誌_書影`, part its
   sha256, natural `{image_path}`, values
   `{同人誌_id, image_path, image_mime, is_main}`, `is_main` sticky. Applied
   with `ledger.apply`.

**Coexisting with an app cover (#312).** The owner's cover has no ledger row. If
it is main, the loaded cover is inserted as not main and the owner's stays main;
`is_main` is sticky, so a re-run never promotes or demotes either. If the app
uploaded the same bytes for the same 同人誌, the path is the same, and
`ledger.apply` finds the row by `image_path` and adopts it, writing nothing.

**Idempotence.** A re-run computes the same path, `Uploader.exists` finds the
object, and nothing is uploaded; the ledger finds its row and writes nothing.
The main check leaves out the candidate's own path, so a loaded main cover stays
main and no second main is attempted.

**A cover Airtable no longer gives** (removed or replaced) is kept, with its
object, and reported `gone` ("no longer produced; kept in Postgres"), as volume
covers are. A replacement is a new image: it is inserted, not main while the old
main remains, and the owner switches the main cover by hand. **My call:** one
rule for every cover, no 同人誌 left without a main, and no object deleted.
Today every record has exactly one attachment.

**With `--no-images`:** no download, no cover row, and no `gone` line for covers
(they were not produced because images were off, not because Airtable dropped
them).

**Reporting:** a clean run with covers adds no line, as for volumes. Problems
are `skipped` (type or transfer) and `gone` (no longer given).

**Alternatives:**

- _Delete a loaded cover Airtable dropped, through `ledger.withdraw`._ Rejected:
  it can delete the main cover and leave none, and it orphans the object.
- _Make the newest Airtable cover main when the old main was loaded and
  unedited._ Rejected for now: a rule only 同人誌 covers would follow, for a
  case no record has. A later change can add it to both cover steps at once.

### D7. One placement rule for circles and credits: the #223 fix

**The defect (#223):** a circle link the step does not write holds a position
the step wants, and the deferred unique key fails at commit, which rolls back
the whole step on every run.

**Decision:** before building a 同人誌's link rows, the step reads its current
links and splits them:

- **movable:** a row with a ledger source of this step whose managed columns
  still hold what the loader wrote. `ledger.apply` will move it.
- **fixed:** every other row: one the owner added, or a loaded row the owner
  changed in Postgres. The step will not move it, so its position is held.

A pure function places the wanted links:

```python
def place(wanted: list[int], fixed: dict[int, int]) -> dict[int, int]:
    """Position per wanted id (サークル_id or 個人_id), in Airtable order.

    A wanted id that is fixed keeps its position. Any other takes its rank
    (1-based, in wanted order) when no fixed link and no earlier wanted link
    has it, else the last position in use + 1."""
```

- **Reported** with a new informational kind `position-taken`
  (`Kind.POSITION_TAKEN`), target `同人誌_サークル` or `同人誌_関連`, only when
  a link is placed off its rank _and_ its row is not already there. A re-run
  finds the same fixed link, places the loaded one at the same position, writes
  nothing and reports nothing: the spec's "a second run is quiet".
- **A wanted link that is fixed** (the owner added the same circle in Postgres)
  gets its current position as its desired value, so `ledger.apply` adopts the
  row as it is and the next run sees no change.
- **The ledger helper:** `ledger.unedited(conn, source_table, target_table)`
  returns the keys of rows with a ledger source of `source_table` whose managed
  columns equal `written`: the comparison `withdraw` already makes.
- **Order inside the step:** circle and credit links are withdrawn first (their
  parts are known from the plan), then the current rows are read and split, then
  `place` runs. Event and fanwork links are withdrawn where they are today.
- **Credits** use the same function and the same report; their unique key is
  deferred in the step, as the circle key is.

**The access point follows the first circle after placement.** Its base is built
from the circle at the lowest position once `place` has run, not from Airtable's
first link. In #223's scenario the owner's R holds position 1, so the access
point names R, as catalog/doujinshi requires ("the lowest display_order is the
first circle, which the access point names"). Built from P instead,
the 同人誌 row would either be rewritten to name a circle that is not first, or,
when the owner had updated the access point, be reported `kept-edited` on every
run. Only existing 同人誌 can have fixed links, and their ids are in the ledger
before the 同人誌 rows are written, so the step can place first.

**Alternatives:**

- _Report the 同人誌 and skip the conflicting link_ (#223's other fix
  direction). Rejected: the circle the owner added in Airtable would never load
  until the owner moved a link in Postgres; the spec delta chose "after the last
  position in use".
- _Repair after `apply`: move duplicates found before commit._ Rejected: the
  moved row's ledger `written` no longer matches what the next run wants, so it
  flips or is reported on every run.
- _Only owner-added rows are fixed_ (the delta's Gate 1 wording). Rejected: a
  loaded row the owner changed is kept by `apply` too, and collides the same
  way. The delta now says "one the owner added, or a loaded link the owner
  changed".

**Amended in implementation (review fix round 1, 2026-12-22).** Building the
access point from R does not by itself keep the 同人誌 row quiet: the owner's
edited access point differs from the ledger's `written` value, so `ledger.apply`
reported it `kept-edited` on every run. A ledger-wide rule that took any edit
equal to the desired value as written was tried and rejected: an owner's reorder
was then adopted on one run and silently reverted on the next, since the adopted
links counted as movable. Instead, `Desired` gains an opt-in `adoptable` set of
columns; only `同人誌.典拠形アクセス・ポイント`, which the step derives, is in
it, and never `display_order`. An owner's reorder stays fixed and is reported
`kept-edited` on each run. The spec delta says so ("A position taken in Postgres
does not fail the step", scenario "The owner's reorder holds"); the owner sees
it at Gate 4.

### D8. Where the code goes

- `doujinshi.py`: `Planned` gains `authors` (作家 record ids). New pure
  functions `resolve_credits`, `guest_credits` and `place`; the step reads
  `Cover` as `volumes.step` reads 書影.
- `ledger.py`: `unedited` (D7).
- `storage.py`: `ALLOWED["同人誌_書影"] = RASTER`.
- `__main__.py`: `IMAGE_STEPS` gains `doujinshi.step`.
- `report.py`: `GUEST_CREDIT` and `POSITION_TAKEN`, neither failing.
- `deploy/README.md`: step 14's line for `--only サークル 同人誌` says covers
  and credits now come with images on; a new section 30 holds D10's commands.
- `docs/domain/glossary.md`: the 関連 row lists `同人誌_関連`.

### D9. The migration and its pgTAP

**Migration** `supabase/migrations/<timestamp>_doujinshi_credit_order.sql`
(timestamp after main's latest when implemented): D2's column, backfill, CHECK,
deferrable unique key and comments. `mise run db:dump` regenerates `manga.sql`.

**pgTAP** `supabase/tests/420_doujinshi_credits.test.sql` (the number after
main's latest), one transaction:

- the column is `integer NOT NULL`; the CHECK and the deferrable unique key
  exist;
- the five catalog/doujinshi scenarios (table below);
- swapping two credits' positions inside one transaction commits.

The harness (`000_harness`) checks the new `FD:` line. The list of tables
`discovery_worker` may not touch, in `216_doujinshi_read_surface`, gains
`同人誌_関連` and `同人誌_書影` (an assertion added to an existing test).

### D10. The first load on euterpe

**Size:** 47 images, 79 MB (39 PNG and 8 JPEG, 0.2 to 5.5 MB), 51 credit rows
and 47 cover rows. Each image comes from Airtable to the Mac and goes over the
tailnet to euterpe's Storage, one at a time: a few minutes on a home connection.
The step is one transaction, so the app should be idle (#132: a serialization
retry downloads everything again). Storage on euterpe grows by 79 MB.

**Order** (the owner, from the Mac, after the PR merges, with
`mise run deploy:tunnel` up and outside the worker's 03:30 JST window):

1. Migrate, dry run first (deploy/README step 5's pattern):

   ```sh
   env MIGRATE_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run deploy:migrate -- --dry-run
   ```

   ```sh
   env MIGRATE_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run deploy:migrate
   ```

2. Load 著者, circles and 同人誌 with covers (step 11's pattern). 著者 is in the
   run so that a 作家 added in Airtable since the last load resolves instead of
   being `unresolved`. **My call.**

   ```sh
   env LOAD_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" STORAGE_URL=https://manga-megami.<tailnet>.ts.net/storage/v1 STORAGE_SERVICE_KEY="$(op item get manga-megami --fields label=SERVICE_ROLE_KEY --reveal)" mise run load -- --only 著者 サークル 同人誌
   ```

3. Check, read-only:

   ```sh
   env PGPASSWORD="$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)" PGOPTIONS='-c default_transaction_read_only=on' psql "postgresql://postgres@127.0.0.1:15432/postgres" -c 'SELECT (SELECT count(*) FROM "同人誌_書影") AS covers, (SELECT count(*) FROM "同人誌_書影" WHERE is_main) AS main, (SELECT count(*) FROM "同人誌_関連") AS credits;'
   ```

   Expected today: 47 covers, 47 main, 51 credits. Then read
   `data/review/<run>.csv`: `skipped` or `unresolved` lines name what did not
   load; `guest-credit` and `position-taken` lines are informational.

Secrets are only in environment variables set from `op` at call time, so the
command line `mise run` echoes holds none. No `deploy:sync` is needed: the
loader runs from the Mac. The migration is independent of doujinshi-entry's;
either may deploy first.

### D11. Airtable schema re-export (CLAUDE.md Goal 2)

Re-exported on 2026-12-22 for this design with
`scripts/airtable-schema-export.py` (read-only, into a scratch directory). The
export is byte-identical to the committed `airtable_schema.json`: 14 tables, no
change since the 2026-12-04 refresh. The 同人誌 table's fields
are 同人誌名, サークル, 作家, Series, Event, Publication date, Content rating,
Cover, Purchase link and Notes; `作家` links to 著者 (`tbloW8fK9NsigigJ2`).
Nothing to commit. The plan's first task re-exports again before the loader code
is written.

### D12. Object paths: one rule with doujinshi-entry

**Decision:** `<同人誌_id>/<sha256>.<ext>` (`storage.object_path`), as for
volume covers. doujinshi-entry's spec delta already uploads the photo after the
同人誌 is recorded, when its id is known, so the same rule serves the app. One
rule also deduplicates for free (D6: same bytes, same 同人誌, one row). I found
no reason for another rule, and did not edit that change. If its design picks
`entry/<op id>/…` instead, nothing here breaks (the loader finds rows by
`image_path` only), but the bucket would hold two layouts.

## Open review findings on the files touched (docs/workflow.md rule 6)

| Issue | Finding                                                                | Here                                                                         |
| ----- | ---------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| #223  | A circle position taken by an owner-added link fails the step          | **Fixed** (D7)                                                               |
| #132  | A late serialization retry re-downloads every cover                    | Left open: 47 images make a retry cheap; noted in D10                        |
| #153  | `storage.download` with `attempts=0`; a credentials test skips Storage | Left open: this change adds one dict entry to `storage.py`                   |
| #155  | Stale docstrings, unused `Stored.index`                                | Left open                                                                    |
| #137  | `ledger.py`: empty natural key; duplicate key in `desired`; `_find`    | Left open: `unedited` adds a reader and does not change `apply`              |
| #138  | `ledger.py` can't manage jsonb columns                                 | Left open: no jsonb column here                                              |
| #139  | `test_ledger.py`: no composite-key tests                               | Left open: `unedited` is tested on both link tables' composite keys (a part) |
| #141  | A failed step's partial items are dropped from the CSV                 | Left open (`__main__.py`)                                                    |
| #135  | CLI error handling                                                     | Left open (`__main__.py`)                                                    |
| #168  | `people.person_ids` re-runs `plan()`                                   | Left open: called once more here, over the 著者 records                      |

## Tests: every scenario mapped

Tests marked Docker use `migrated_db` in `tests/load/test_doujinshi.py`. Its
`run_step` helper gains 著者 records and an optional `images` (a fake bucket, as
`test_load_volumes.py`'s `_Bucket`). Scenarios share a world where they can.

| Spec              | Scenario                                                           | Test                                                                            |
| ----------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------- |
| catalog/doujinshi | Two credits in order                                               | pgTAP 420                                                                       |
| catalog/doujinshi | The same person twice is refused                                   | pgTAP 420 (`throws_ok`, 23505)                                                  |
| catalog/doujinshi | A shared position is refused                                       | pgTAP 420 (`throws_ok`, 23505)                                                  |
| catalog/doujinshi | A credited person outside the circle                               | pgTAP 420 (`lives_ok`)                                                          |
| catalog/doujinshi | A credited person cannot be deleted                                | pgTAP 420 (`throws_ok`, 23503)                                                  |
| airtable-loaders  | A doujinshi record loads as one owned copy                         | existing `test_record_loads_as_one_owned_copy`                                  |
| airtable-loaders  | The other scenarios of "Each source record has one defined target" | existing volume, work and label tests, unchanged                                |
| airtable-loaders  | A doujinshi cover is stored and linked                             | new `test_covers_load_once` (Docker): two records, one PNG, one PDF; runs twice |
| airtable-loaders  | A re-run does not duplicate doujinshi covers                       | `test_covers_load_once`, the second run's counts                                |
| airtable-loaders  | An attachment of another type is reported                          | `test_covers_load_once`, the PDF record                                         |
| airtable-loaders  | A main cover set in the app is kept                                | new `test_app_main_cover_is_kept` (Docker)                                      |
| airtable-loaders  | No images, no covers                                               | `test_record_loads_as_one_owned_copy`, its record given a Cover: no cover row   |
| airtable-loaders  | Two artists in order                                               | new `test_credits_load` (Docker): A and B members, guest C, a skipped 著者      |
| airtable-loaders  | A guest artist is credited and reported                            | `test_credits_load`                                                             |
| airtable-loaders  | A 作家 who did not load                                            | `test_credits_load`                                                             |
| airtable-loaders  | A removed 作家 is withdrawn                                        | new `test_credits_follow_the_record` (Docker): re-run after removing B          |
| airtable-loaders  | The owner's credit survives a re-run                               | `test_credits_follow_the_record`: the owner's D, at position 1                  |
| airtable-loaders  | The owner's credit holds a position                                | `test_credits_follow_the_record`: A placed at 2 and reported, once              |
| airtable-loaders  | The owner's swap, then a new Airtable circle                       | new `test_owner_held_position_is_kept` (Docker): three runs                     |
| airtable-loaders  | A second run is quiet                                              | `test_owner_held_position_is_kept`, the third run                               |

Pure tests (no Docker): `place` (rank free, rank held, a fixed wanted link,
several held, Airtable order kept around a hold) as one parametrized test;
`resolve_credits` (order, repeats, two records to one 個人, unresolved) as one
parametrized test; the new `Kind` values in the existing `test_kind_values` and
`test_other_new_kinds_do_not_fail_the_run`; `IMAGE_STEPS` in the existing
`test_step_is_registered`. Each new Docker test is written to fail first. The
red check for D7 disables only the `fixed` set (`# DISABLED FOR RED CHECK`),
which must give #223's failure at commit. `mise run check:stack` runs the
loaders against the whole stack, as CI's `stack` workflow does on the PR.

## Risks

- **Time.** The first load must run before about 2026-12-25, after the plan
  gate, implementation, review and merge. D10 takes about 15 minutes of the
  owner's time; the loader work is the critical path.
- **Unresolved 作家 on euterpe.** A 著者 added in Airtable but not loaded fails
  its credit; D10 loads 著者 in the same run. If the 著者 step itself has skips,
  the run exits 1 and the report says why; `--allow-skips` loads the rest.
- **One long transaction.** The step holds its transaction across 47 transfers;
  an app write in that window can force a retry, which starts the step over
  (#132). Mitigation: run it with the app idle.
- **A replaced cover in Airtable** leaves the old main as main until the owner
  switches it (D6), and the app has no cover editor yet.
- **#305** may make a 同人誌 a volume of a 著作; its credits then move to
  関連 (D1), and the order carries over.
- **doujinshi-entry's object path.** If its design picks another rule, the
  bucket holds two layouts (D12).
- **Orphan objects.** No step deletes a Storage object, so dropped covers stay
  in the bucket.

## Questions only the owner can answer

1. **Find a 同人誌 by its artist at C109?** The doujinshi lookup
   (`circle_or_title_lookup`) and `同人誌_一覧` match and show circles and
   titles, not credited 作家. Adding 作家 to both is a function and view change
   with its pgTAP and a client label (about two hours), in this change or in
   doujinshi-entry. Gate 1 left it out. I recommend leaving it out unless you
   would search by artist at the event.
