# doujinshi-loads Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** The 同人誌 step loads each record's 作家 as ordered credits and its
`Cover` attachments as covers, and a position held in Postgres no longer fails
the step at commit (#223).

**Architecture:**

- **Schema:** one migration gives `同人誌_関連` a `display_order`, its
  deferrable unique key, a CHECK and its comments (D2, D9). No role column (D3).
- **The step** (`scripts/load/doujinshi.py`): it withdraws circle and credit
  links first, reads what is left, splits it into movable and fixed rows
  (`ledger.unedited`), and places the wanted links around the fixed ones with a
  pure `place` (D7). The access point is built from the circle at the lowest
  position afterwards.
- **Credits** resolve through the 著者 step's ledger (`people.person_ids`) and
  are checked against `個人_サークル` (D4, D5).
- **Covers** go through `storage.Images.store`, as volume covers do (D6, D12).

**Tech Stack:** PostgreSQL 17 and pgTAP; Python 3.14 with psycopg 3 and pytest.

**Spec:** `openspec/changes/doujinshi-loads/`: proposal.md,
specs/catalog/doujinshi/spec.md, specs/ingestion/airtable-loaders/spec.md, and
design.md D1–D12. Gate 2 was approved on 2026-12-22, with the answer to Question
1 that 作家 are **not** made searchable in the shop: no change to
`circle_or_title_lookup` or `同人誌_一覧`. The design's names and copy are
binding.

## Global Constraints

**Version control and migrations:**

- jj only. Each commit's message goes in a file, and is committed with
  `jj commit -m "$(cat <file>)"`. Never `git commit`, `checkout`, `stash`,
  `rebase` or `worktree`. Every message ends with a blank line and the two
  trailers: `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
  `Claude-Session: https://claude.ai/code/session_01X1TRJgXKUko6rmKtEQPNGC`.
- Work on top of bookmark `doujinshi-loads`, rebased onto `main` first
  (`jj rebase -b doujinshi-loads -d main`).
- One new migration. This plan calls it
  `supabase/migrations/20261224000100_doujinshi_credit_order.sql` and its pgTAP
  file `supabase/tests/430_doujinshi_credits.test.sql`. cover-attach
  (420, 20261223000300) and doujinshi-entry (420, 421) are in flight: at
  implementation time, take the next free timestamp after main's latest
  migration and the next free pgTAP number, and use those names everywhere
  below.
- No deployed migration is edited. `manga.sql` comes only from
  `mise run db:dump`.

**Requests and secrets:**

- No NDL request, even read-only, without the owner's OK (the hook
  `.claude/hooks/ndl-ask.sh` asks). Nothing in this change calls NDL.
- No write to Airtable. Reading it to re-export the schema is fine.
- No Amazon request, no euterpe command, no `op`, and `.env` is never read. The
  first load on euterpe is the owner's (Task 5).
- Tests make no network request: covers come through `Images(fetch=...)` and a
  fake bucket.

**Names and values, verbatim:**

| What                       | Value                                                                                     |
| -------------------------- | ----------------------------------------------------------------------------------------- |
| Position column            | `display_order integer NOT NULL`, `CHECK (display_order > 0)`                             |
| Unique key                 | `同人誌_関連_同人誌_id_display_order_key`, `UNIQUE (同人誌_id, display_order) DEFERRABLE` |
| `FD:` line                 | `FD: 同人誌_id, 個人_id -> display_order, credited_name`                                  |
| Credit target table        | `同人誌_関連`                                                                             |
| Cover target table, bucket | `同人誌_書影`, `doujinshi_cover_image`                                                    |
| Cover object path          | `<同人誌_id>/<sha256>.<ext>` (`storage.object_path`)                                      |
| New report kinds           | `Kind.GUEST_CREDIT = "guest-credit"`, `Kind.POSITION_TAKEN = "position-taken"`            |
| Failing kinds              | unchanged: neither new kind fails the run                                                 |

**Report copy, verbatim** (`<rec…>` is the 著者 record id):

- unresolved credit: target `同人誌_関連`, detail
  `作家 link with <rec…>: not loaded as 個人`;
- guest credit: target `同人誌_関連`, detail
  `作家 <rec…> (<個人 access point>) is a member of none of the record's circles`;
- position taken: target `同人誌_サークル` or `同人誌_関連`, detail
  `サークル link with <part> placed at <n>: position <rank> is held in Postgres`
  or `作家 link with <part> placed at <n>: position <rank> is held in Postgres`;
- a cover no longer given: kind `gone`, target
  `同人誌_書影 <target key as sorted JSON>`, detail
  `no longer produced: 同人誌_書影 part <sha256>; kept in Postgres` (the form
  `volumes.report_no_longer_produced` writes).

**Behaviour:**

- `credited_name` is never among a credit's `Desired.values` (D1).
- A cover's `is_main` is sticky. No cover row or Storage object is ever deleted
  (D6).
- With images off, the step writes no cover row, uploads nothing and reports no
  cover as gone.

## Review Focus

1. **A circle the ledger won't recreate** (the owner deleted the loaded unknown
   link and added R at position 1) must not be reported `position-taken` on
   every run: report only a link `ledger.apply` actually wrote at a new row.
   Pinned in Task 2, run 2 of `test_owner_swap_survives_rerun`.
2. **Airtable drops a 同人誌's only real circle while the owner's circle
   stands** (P loaded, R added by the owner, P removed). The stand-in must not
   be inserted next to R, which `circle_link_check` refuses at commit ("a
   stand-in only alone"). Pinned in Task 2, run 5 of
   `test_owner_swap_survives_rerun`.
3. **The owner credited a 個人 who Airtable later links too.** The loaded link
   adopts the owner's row at its position: no duplicate key, no write, no
   report. Pinned in Task 3, the last run of `test_credits_follow_the_record`.
4. **A run with `--no-images` after covers were loaded** must neither touch the
   cover rows nor report them `gone`. Pinned in Task 4, run 3 of
   `test_covers_load_once`.
5. **A cover whose download fails on a re-run** (an expired URL, a network
   error) is reported `skipped`, and its stored cover is not also reported
   `gone`. Pinned in Task 4, run 4 of `test_covers_load_once`.

---

## File map

| File                                                                 | What changes                                                              |
| -------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `supabase/migrations/20261224000100_doujinshi_credit_order.sql`      | New: D2's column, backfill, CHECK, deferrable key and comments            |
| `supabase/tests/430_doujinshi_credits.test.sql`                      | New: pgTAP for the credit table                                           |
| `supabase/tests/216_doujinshi_read_surface.test.sql`                 | `discovery_worker`'s forbidden list gains `同人誌_関連` and `同人誌_書影` |
| `manga.sql`                                                          | Regenerated                                                               |
| `docs/domain/glossary.md`                                            | The 関連 row lists `同人誌_関連` among its identifiers                    |
| `scripts/load/ledger.py`                                             | `unedited`                                                                |
| `scripts/load/report.py`                                             | `GUEST_CREDIT`, `POSITION_TAKEN`                                          |
| `scripts/load/doujinshi.py`                                          | `place`, the step's new order, credits, covers                            |
| `scripts/load/storage.py`                                            | `ALLOWED["同人誌_書影"] = RASTER`                                         |
| `scripts/load/__main__.py`                                           | `IMAGE_STEPS` gains `doujinshi.step`                                      |
| `tests/load/test_ledger.py`                                          | `unedited` assertions in two existing withdraw tests                      |
| `tests/load/test_doujinshi.py`, `tests/load/test_doujinshi_parse.py` | Pure tests, `run_step`'s new arguments, and the Docker tests              |
| `deploy/README.md`                                                   | Step 14's load line, and a new section for the first load                 |

---

### Task 1: The credit table's order

**Files:**

- Create: `supabase/migrations/20261224000100_doujinshi_credit_order.sql`,
  `supabase/tests/430_doujinshi_credits.test.sql`
- Modify: `supabase/tests/216_doujinshi_read_surface.test.sql`,
  `docs/domain/glossary.md`, `manga.sql` (regenerated)

**Produces:** `同人誌_関連.display_order`, and the key
`同人誌_関連_同人誌_id_display_order_key`, which Task 3 defers in the step.

- [ ] **Step 1: Re-export the Airtable schema** (D11; a read):
      `uv run python scripts/airtable-schema-export.py` into the scratch
      directory, and `diff` it with `airtable_schema.json`. Expected: no
      difference. If the 同人誌 table's `作家` or `Cover` field changed, stop
      and tell the owner before writing loader code. If something else changed,
      commit the new export in this task.
- [ ] **Step 2: Write `430_doujinshi_credits.test.sql`,** one transaction
      (`BEGIN;` … `ROLLBACK;`). The fixtures are one 同人誌 (as 216 builds one)
      and three 個人 A, B and E (as 010 inserts them), none a member of any
      サークル. These named assertions:
  - `display_order is integer` (`col_type_is`) and `display_order is not null`
    (`col_not_null`);
  - `display_order key is deferrable`: `pg_constraint.condeferrable` is true for
    `同人誌_関連_同人誌_id_display_order_key`;
  - `two credits in order`: A at 1 and B at 2; `results_eq` of the 個人 ids
    `ORDER BY display_order` gives A then B;
  - `the same person twice is refused`: A again at 3, `throws_ok` 23505;
  - `a shared position is refused`: E at 1, `throws_ok` 23505;
  - `position 0 is refused`: E at 0, `throws_ok` 23514;
  - `a credited person outside the circle`: E at 3, `lives_ok`;
  - `a credited person cannot be deleted`: delete A, `throws_ok` 23503;
  - `swapping two positions commits`: A to 2 and B to 1 in two UPDATEs, then
    `SET CONSTRAINTS "同人誌_関連_同人誌_id_display_order_key" IMMEDIATE`, all
    `lives_ok`.
- [ ] **Step 3: Add `'同人誌_関連', '同人誌_書影'`** to the `relname IN (…)`
      list of 216's
      `discovery_worker has no privilege on the doujinshi tables and views`.
- [ ] **Step 4: Run `mise run db:test`.** Expected: 430 fails (no column).
- [ ] **Step 5: Write the migration** (D2):
  1. `ADD COLUMN display_order integer`;
  2. fill it with
     `row_number() OVER (PARTITION BY 同人誌_id ORDER BY created_at, 個人_id)`;
  3. `SET NOT NULL`, the CHECK, and the unique key `DEFERRABLE`;
  4. `COMMENT ON TABLE`: D1's meaning; "a credited 個人 need not be a member of
     the 同人誌's circles"; the sources
     `(catalog/doujinshi; ADR-001 §7; ADR-009 §1)`; and the `FD:` line;
  5. `COMMENT ON COLUMN … display_order` and `COMMENT ON CONSTRAINT` on the key,
     worded as `同人誌_サークル`'s: "One 個人 per position. DEFERRABLE, so a
     transaction can rewrite the order (catalog/doujinshi)".

  No grant changes. The backfill has no test: nothing has ever written the table
  (D2), and Task 5's check counts its rows on euterpe.

- [ ] **Step 6: Add `同人誌_関連`** to the identifiers cell of the glossary's
      関連 row.
- [ ] **Step 7: Run** `mise run db:dump`, `mise run check:sql`,
      `mise run db:test` and `mise run db:test -- --reverse`. Expected: all
      pass, the harness accepts the `FD:` line, and the snapshot is current.
- [ ] **Step 8: Commit**
      `doujinshi-loads: 同人誌_関連 keeps its credits in order (D2, D9)`.

### Task 2: One placement rule, and the #223 fix for circles

**Files:**

- Modify: `scripts/load/ledger.py`, `scripts/load/report.py`,
  `scripts/load/doujinshi.py`
- Test: `tests/load/test_ledger.py`, `tests/load/test_doujinshi.py`,
  `tests/load/test_doujinshi_parse.py`

**Produces:**

- `ledger.unedited(conn, source_table: str, target_table: str) -> list[Key]`:
  the keys of rows with a ledger source of `source_table` in `target_table`
  whose managed columns still equal `written` (the comparison `withdraw` makes,
  with the same `SET LOCAL`s). A row with no ledger entry is never in it.
- `Kind.GUEST_CREDIT` and `Kind.POSITION_TAKEN` (values above; Task 3 uses the
  first).
- `doujinshi.place(wanted: list[int], fixed: dict[int, int]) -> dict[int, int]`,
  as design D7 specifies it: a wanted id that is fixed keeps its position; any
  other takes its 1-based rank in wanted order when no fixed link and no earlier
  wanted link holds it, else the highest position in use + 1.
- `doujinshi._links_now(conn, table: str, column: str, doujinshi_ids: set[int], movable: set[tuple[int, int]]) -> dict[int, tuple[dict[int, int], dict[int, int]]]`:
  per 同人誌_id, `(current, fixed)`, each `{other id: display_order}`, where
  fixed leaves out the `(同人誌_id, other id)` pairs in `movable`.

**The step's new order** (design D7, "Order inside the step"; Task 3 and Task 4
add to it):

1. Ids: circles, the unknown stand-in, and every stand-in circle id
   (`SELECT "サークル_id" FROM stand_in_circle`).
2. Plan, resolve circles, iterations (as today).
3. Existing 同人誌: their ids from `ledger.target_keys(conn, SOURCE, "同人誌")`
   whose row is alive.
4. Withdraw `同人誌_サークル` links, with still-desired parts from `links`, for
   the records planned.
5. `_links_now` for the existing 同人誌, with movable from
   `ledger.unedited(conn, SOURCE, "同人誌_サークル")`.
6. **The stand-in rule** (Review Focus 2): when a record's links are only the
   unknown stand-in, its 同人誌 has a fixed circle that is not a stand-in, and
   `ledger.target_keys(conn, SOURCE, "同人誌_サークル", part="unknown")` has no
   entry for the record, the record wants no circle link. When the ledger has
   that entry, the stand-in stays wanted, so `apply` reports `kept-deleted` as
   today.
7. `place` per record (a new 同人誌 has no fixed links).
8. The access point's circle is the one at the lowest position among the placed
   and the fixed links. The rest of the 同人誌 rows step is as today.
9. Circle `Desired` rows carry the placed `display_order`. Event and fanwork
   links are withdrawn and applied where they are today.
10. **`position-taken`:** after `apply`, once per link that was placed off its
    rank, was not in `current`, and has a key in `apply`'s result.

- [ ] **Step 1: Write the pure tests.**
  - `test_place`, parametrized (`wanted, fixed, expected`):
    - rank free: `[10, 11], {}` gives `{10: 1, 11: 2}`;
    - rank held: `[10], {20: 1}` gives `{10: 2}`;
    - a fixed wanted link: `[20, 10], {20: 1}` gives `{20: 1, 10: 2}`;
    - several held: `[10, 11], {20: 1, 21: 2}` gives `{10: 3, 11: 4}`;
    - order kept around a hold: `[10, 11, 12], {20: 2}` gives
      `{10: 1, 11: 3, 12: 4}`.
  - `test_kind_values` gains `Kind.GUEST_CREDIT == "guest-credit"` and
    `Kind.POSITION_TAKEN == "position-taken"`.
    `test_other_new_kinds_do_not_fail_the_run`'s parameters gain both.
- [ ] **Step 2: Add one assertion to each of two withdraw tests,** before the
      withdraw: in `test_withdraw_deletes_an_unedited_row`,
      `ledger.unedited(conn, SRC, "出版社")` holds both rows' keys; in
      `test_withdraw_keeps_an_edited_row_and_reports_kept_edited`, after the
      UPDATE, it is `[]` (an edited row is fixed, not movable).
- [ ] **Step 3: Extend `test_owner_swap_survives_rerun`** (Docker) into #223's
      scenarios. Its runs 1 and 2 stay as they are.
  - Run 2 gains: `"position-taken" not in found` (Review Focus 1).
  - **Run 3:** the record gains `サークル: [C1]` (ぱんだ亭). The step commits.
    `links` gives `[("夏の本", "うさぎ堂", 1), ("夏の本", "ぱんだ亭", 2)]`, the
    access point is `うさぎ堂. 夏の本 (コミックマーケット 107)`, and the report
    is exactly one `position-taken` item for record A, target `同人誌_サークル`.
  - **Run 4:** the same records. `report.items == []`, and `links` and `books`
    are unchanged.
  - **Run 5:** the record's `サークル` is `[]` again. The step commits, `links`
    is `[("夏の本", "うさぎ堂", 1)]`, the access point still names うさぎ堂, and
    the report kinds are `["stand-in-circle"]` (Review Focus 2).
- [ ] **Step 4: Run**
      `uv run --locked pytest tests/load/test_doujinshi.py tests/load/test_doujinshi_parse.py tests/load/test_ledger.py -q`.
      Expected: the new tests fail. Run 3 fails at commit on
      `同人誌_サークル_同人誌_id_display_order_key` (#223's failure).
- [ ] **Step 5: Implement** `unedited`, the two kinds, `place`, `_links_now` and
      the step's new order.
- [ ] **Step 6: Run** the same tests, then the whole `tests/load` directory.
      Expected: all pass, including the existing
      `test_rerun_unchanged_reports_nothing` and
      `test_reordered_circles_follow_airtable`.
- [ ] **Step 7: Red check:** in `step`, make `fixed` always empty
      (`# DISABLED FOR RED CHECK`). Run `test_owner_swap_survives_rerun`.
      Expected: run 3 fails at commit, as in Step 4. Restore it, and confirm
      `grep -rn "DISABLED FOR RED CHECK" scripts` finds nothing.
- [ ] **Step 8: Run `mise run check`,** then commit
      `doujinshi-loads: place circle links around the owner's (D7, fixes #223)`.

### Task 3: 作家 as credits

**Files:**

- Modify: `scripts/load/doujinshi.py`
- Test: `tests/load/test_doujinshi.py`

**Consumes:** Task 1's column and key; Task 2's `place`, `_links_now`,
`ledger.unedited`, `Kind.GUEST_CREDIT` and `Kind.POSITION_TAKEN`;
`people.person_ids(conn, records) -> dict[str, int]`.

**Produces:**

- `Planned.authors: list[str]`: 作家 record ids, in link order, with repeats
  dropped (as `circles`).
- `doujinshi.resolve_credits(p: Planned, person_ids: dict[str, int], report: Report) -> list[tuple[str, int]]`:
  `(著者 record id, 個人_id)` in order. When two records resolve to one 個人,
  the first keeps it. A record not in `person_ids` is reported `unresolved`
  (copy above) and left out.
- `doujinshi.guest_credits(credits: list[tuple[str, int]], circles: list[int], members: set[tuple[int, int]]) -> list[tuple[str, int]]`:
  the credits whose 個人 is in no `(個人_id, サークル_id)` pair of `members` for
  any of `circles`. `circles` holds the record's loaded circles, without the
  stand-in, so an empty list gives `[]` (D5).
- `doujinshi.step` also reads `all_records["著者"]` and:
  - defers `同人誌_関連_同人誌_id_display_order_key`;
  - withdraws `同人誌_関連` links with the circle links (Task 2, item 4);
  - places them in item 7, with movable from
    `ledger.unedited(conn, SOURCE, "同人誌_関連")`;
  - applies them with the circle links. Each is
    `Desired(SOURCE, record, "同人誌_関連", <著者 record id>, {同人誌_id, 個人_id}, natural | {display_order})`.
  - It reports `guest-credit` for each guest, every run (D5), reading the
    members from `個人_サークル` and the access point from
    `"個人"."典拠形アクセス・ポイント"`. It reports `position-taken` as for
    circles.

- [ ] **Step 1: Extend `run_step`** in `test_doujinshi.py:276` to
      `run_step(dsn, circle_records, doujinshi_records, work_records=(), author_records=(), images=None)`.
      It passes the authors to `people.step` and `circles.step`, and
      `{"著者": author_records, "サークル": …, "同人誌": …}` and `images` to
      `doujinshi.step`. Add the 著者 fixtures P1 (A), P2 (B), P3 (C) and P4 (D),
      each with `名前`, `ヨミ` and `romaji name`, and P5, which has no `名前`
      (the 著者 step skips it).
- [ ] **Step 2: Write the pure test** `test_resolve_credits`, parametrized:
  - order: `[P1, P2]` resolved gives `[(P1, 1), (P2, 2)]`;
  - two records, one 個人: `[P1, P2]` with both mapped to 1 gives `[(P1, 1)]`;
  - unresolved: `[P1, P5]` with P5 unmapped gives `[(P1, 1)]`, and one
    `unresolved` item with the detail `作家 link with <P5>: not loaded as 個人`.
- [ ] **Step 3: Write `test_credits_load`** (Docker). Circle C1 (ぱんだ亭) has
      著者 `[P1, P2]`. Book A links `作家: [P1, P2, P3, P5]`.
  - The credits, by position, are A 1, B 2 and C 3.
  - The report is exactly one `guest-credit` item, whose detail names P3 and C's
    access point, and one `unresolved` item, whose detail names P5. No item
    names P1 or P2.
  - Extend the existing `test_no_circle_loads_as_unknown`: its run gets
    `author_records=[P3's record]` and its book `作家: [P3]`. C is credited at
    1, and `kind_values(report)` is still exactly `["stand-in-circle"]` (no
    `guest-credit`).
- [ ] **Step 4: Write `test_credits_follow_the_record`** (Docker), with the same
      circle and book A:
  - **Run 1:** `作家: []`. No credit.
  - **The owner** credits D (P4's 個人) at position 1.
  - **Run 2:** `作家: [P1]`. The step commits; the credits are D 1 and A 2, and
    the report is one `position-taken` item for A, target `同人誌_関連`.
  - **Run 3:** `作家: [P1, P2]`. B is added at 3 (A holds 2), and the report is
    one `position-taken` item for B.
  - **Run 4:** `作家: [P1]`. B's credit is gone, D 1 and A 2 stay, and
    `report.items == []`.
  - **Run 5:** `作家: [P4, P1]`. The credits are still D 1 and A 2 (D adopted,
    not duplicated), and `report.items == []` (Review Focus 3).
- [ ] **Step 5: Run** `uv run --locked pytest tests/load/test_doujinshi.py -q`.
      Expected: the new tests fail.
- [ ] **Step 6: Implement** `authors`, `resolve_credits`, `guest_credits` and
      the step's credits.
- [ ] **Step 7: Run** `tests/load`, then `mise run check`. Expected: pass.
- [ ] **Step 8: Commit** `doujinshi-loads: 作家 load as credits (D4, D5, D7)`.

### Task 4: Covers

**Files:**

- Modify: `scripts/load/doujinshi.py`, `scripts/load/storage.py`,
  `scripts/load/__main__.py`
- Test: `tests/load/test_doujinshi.py`

**Consumes:**
`storage.Images.store(table, row_id, attachments, report, source_table, record) -> list[Stored]`,
`storage.main_cover`, `storage.sha`, and Task 3's `run_step(…, images=…)`.

**Produces:**

- `storage.ALLOWED["同人誌_書影"] = RASTER`.
- `IMAGE_STEPS = (labels.step, volumes.step, doujinshi.step)`.
- `doujinshi.step(conn, all_records, report, images: storage.Images | None = None)`.
- `doujinshi.cover_rows(conn, images: storage.Images, ids: dict[str, int], attachments: dict[str, list[dict]], report: Report) -> list[Desired]`,
  per D6: for each record, `images.store("同人誌_書影", …)`; the candidate is
  the first stored path; it is main only when no other main exists
  (`image_path IS DISTINCT FROM` the candidate). One `Desired` per stored image:
  part its sha256, natural `{image_path}`, values
  `{同人誌_id, image_path, image_mime, is_main}`, `is_main` sticky.
- `doujinshi._report_dropped_covers(conn, seen: set[str], wanted: set[tuple[str, str]], skipped: set[str], report: Report) -> None`:
  `gone` (copy above) for each ledger source
  `(同人誌, record, 同人誌_書影, part)` whose record is in `seen`, not in
  `skipped`, and whose `(record, part)` is not in `wanted`. `skipped` holds the
  records with a `skipped` item for `同人誌_書影` in this run (Review Focus 5).
  It is called only with images on.

- [ ] **Step 1: Write the fake bucket** in `test_doujinshi.py`: `_Bucket`, with
      `objects: dict[str, str]` (path to MIME), where `exists` checks it and
      `upload` adds to it. Add `assert doujinshi.step in module.IMAGE_STEPS` to
      `test_step_is_registered`.
- [ ] **Step 2: Give `test_record_loads_as_one_owned_copy`'s record a `Cover`**
      (one PNG attachment). With images off, its assertions still hold, and
      `同人誌_書影` has no row ("No images, no covers").
- [ ] **Step 3: Write `test_covers_load_once`** (Docker). Three records: A with
      one PNG Cover, B with one PDF Cover (`type: application/pdf`), and C with
      one JPEG Cover.
  - **Run 1 (images):** two objects, and two `同人誌_書影` rows. A's is main,
    with `image/png` and the path `<A's 同人誌_id>/<sha256>.png`; C's is main.
    The report is one `skipped` item for B, target `同人誌_書影`. B's 同人誌
    and copy exist.
  - **Run 2 (images, no change):** the objects and the rows are equal to run
    1's, and the report is only B's `skipped`.
  - **Run 3 (images off):** the rows are unchanged, and the report is empty
    (Review Focus 4).
  - **Run 4 (images):** A's Cover is removed in Airtable, and C's fetch raises
    `requests.ConnectionError`. A's row and object stay. The report is one
    `gone` item for A and `skipped` items for B and C, with no `gone` item for C
    (Review Focus 5).
- [ ] **Step 4: Write `test_app_main_cover_is_kept`** (Docker). Run 1, with
      images: the record has no Cover. The owner inserts a `同人誌_書影` row
      with `is_main` true at `<id>/owner.png`. Run 2: the record gains a PNG
      Cover. The loaded row is not main, the owner's is still main, and the
      report is empty.
- [ ] **Step 5: Run** `uv run --locked pytest tests/load/test_doujinshi.py -q`.
      Expected: the new tests fail.
- [ ] **Step 6: Implement** the `ALLOWED` entry, `IMAGE_STEPS`, the step's
      `images` argument, `cover_rows` (after the 同人誌 rows, before the copies)
      and `_report_dropped_covers` (after `report_gone`).
- [ ] **Step 7: Run** `uv run --locked pytest -q` and `mise run check`.
      Expected: pass.
- [ ] **Step 8: Commit**
      `doujinshi-loads: 同人誌 covers load into Storage (D6)`.

### Task 5: The owner's first load

**Files:**

- Modify: `deploy/README.md`

- [ ] **Step 1: In step 14,** change the sentence "The commands assume no
      Storage upload (`--no-images`): the 同人誌 step loads no covers." and step
      14.3, so they say that with images on, the 同人誌 step also loads covers
      and 作家 credits, and that the first such load is the new section. Keep
      the `--no-images` command, for loading without Storage.
- [ ] **Step 2: Add the section** after the last one on main (30 if none has
      been added since 29): "doujinshi loads". It says to run it after the PR
      merges, with the app idle (#132), outside the worker's 03:30 JST window,
      and that no `deploy:sync` is needed. Each command is one line, with no `\`
      and no `sudo`, and secrets only from `op` in environment variables:
  1. Mac, in one terminal (leave it running): `mise run deploy:tunnel`.
  2. Mac, in another, a read-only check that the credit table is empty before
     the migration. Expected: `0`.

     ```sh
     env PGPASSWORD="$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)" PGOPTIONS='-c default_transaction_read_only=on' psql "postgresql://postgres@127.0.0.1:15432/postgres" -tAc 'SELECT count(*) FROM "同人誌_関連";'
     ```

  3. The dry run. Expected:
     `would apply 20261224000100_doujinshi_credit_order.sql` (with any other
     unapplied migration listed too).

     ```sh
     env MIGRATE_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run deploy:migrate -- --dry-run
     ```

     Then the migration.

     ```sh
     env MIGRATE_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run deploy:migrate
     ```

  4. The load: 著者, circles and 同人誌, with covers (D10: 47 images, 79 MB, a
     few minutes).

     ```sh
     env LOAD_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" STORAGE_URL=https://manga-megami.<tailnet>.ts.net/storage/v1 STORAGE_SERVICE_KEY="$(op item get manga-megami --fields label=SERVICE_ROLE_KEY --reveal)" mise run load -- --only 著者 サークル 同人誌
     ```

  5. The check, read-only. Expected as of 2026-12-22: `47|47|51` (covers, main
     covers, credits).

     ```sh
     env PGPASSWORD="$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)" PGOPTIONS='-c default_transaction_read_only=on' psql "postgresql://postgres@127.0.0.1:15432/postgres" -tAc 'SELECT (SELECT count(*) FROM "同人誌_書影"), (SELECT count(*) FROM "同人誌_書影" WHERE is_main), (SELECT count(*) FROM "同人誌_関連");'
     ```

  6. Read `data/review/<run>.csv`. `skipped` and `unresolved` lines name what
     did not load; `guest-credit` and `position-taken` lines are informational.
     A run with skips exits 1; `--allow-skips` loads the rest.

- [ ] **Step 3: Run** `mise run format` and `mise run check`. Commit
      `doujinshi-loads: the first load with covers and credits (D10)`.

### Task 6: Verification, the scenario map and Gate 4

- [ ] **Step 1: Run every check:**
  - `mise run check`;
  - `mise run db:test` and `mise run db:test -- --reverse`;
  - `uv run --locked pytest -q`;
  - `mise exec -- openspec validate doujinshi-loads --strict`.

  The loaders' stack test is not touched, so `mise run check:stack` is left to
  CI's `stack` workflow, which runs on this PR.

- [ ] **Step 2: Write the scenario → test map** in the PR body, one line per
      `#### Scenario:`:
  - **catalog/doujinshi:**
    - Two credits in order: pgTAP 430 `two credits in order`
    - The same person twice is refused: pgTAP 430
      `the same person twice is refused`
    - A shared position is refused: pgTAP 430 `a shared position is refused`
    - A credited person outside the circle: pgTAP 430
      `a credited person outside the circle`
    - A credited person cannot be deleted: pgTAP 430
      `a credited person cannot be deleted`
  - **ingestion/airtable-loaders:**
    - A Japanese volume loads into all five levels, An English volume loads
      under the English 表現形, the two `duplicate` scenarios, A light novel's
      creators load with their roles, A novelization is its own 著作, Two
      records for the same 体現形 are two copies, A volume with no レーベル is
      skipped and reported, Illustrators who change between volumes stay on
      their volumes, the three anthology scenarios, A series volume's creators
      still load on the 著作, and The anthology flag loads from the 作品: their
      existing tests, unchanged (this change modifies only the 同人誌 bullet)
    - A doujinshi record loads as one owned copy:
      `test_record_loads_as_one_owned_copy`
    - A doujinshi cover is stored and linked: `test_covers_load_once`, run 1
    - A re-run does not duplicate doujinshi covers: `test_covers_load_once`, run
      2
    - A main cover set in the app is kept: `test_app_main_cover_is_kept`
    - An attachment of another type is reported: `test_covers_load_once`, record
      B
    - No images, no covers: `test_record_loads_as_one_owned_copy`
    - Two artists in order: `test_credits_load`
    - A guest artist is credited and reported: `test_credits_load`
    - No membership check against the stand-in:
      `test_no_circle_loads_as_unknown`
    - A 作家 who did not load: `test_credits_load` and `test_resolve_credits`
    - A removed 作家 is withdrawn: `test_credits_follow_the_record`, run 4
    - The owner's credit survives a re-run: `test_credits_follow_the_record`,
      runs 2–5
    - The owner's swap, then a new Airtable circle:
      `test_owner_swap_survives_rerun`, run 3
    - A second run is quiet: `test_owner_swap_survives_rerun`, run 4
    - The owner's credit holds a position: `test_credits_follow_the_record`, run
      2
- [ ] **Step 3: The PR.** Its body has `Fixes #223` and `Part of #311`. Push,
      open it, and watch both workflows. Squash-merge once CI passes, with the
      subject and body set (`gh pr merge N --squash --subject … --body-file …`).
- [ ] **Step 4: Gate 4, the owner:** run Task 5's section on euterpe before the
      trip. Gate 4 passes when the check reads `47|47|51` (or the counts the CSV
      explains), and the CSV has no `skipped` or `unresolved` line the owner has
      not accepted.
