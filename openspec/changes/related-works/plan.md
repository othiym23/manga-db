# related-works Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Anthology guests and per-volume illustrators are credited on their own
体現形 only, 著作 relate to 著作 under an NCR2018 designator loaded from
Airtable, 巻次 0 fails the run, and euterpe's 845 wrong `体現形_関連` rows and
anthology access points are repaired.

**Architecture:** Three migrations add `著作間の関連` and its vocabulary, the
flag `著作.アンソロジー` and the 体現形-level 挿絵者. Two ledger fixes (D9) let
a credit move between targets and split per volume. The loaders then put
anthology and illustrator credits on the 体現形 (`volumes.py`), give anthologies
title-only access points (`works.py`), and load relations from a new module
`relations.py` called from `works.load`. A one-off subcommand rewrites the
sticky access points already written. Rehearsal on a restored euterpe backup,
then the euterpe run with the owner.

**Tech Stack:** PostgreSQL 17 (Supabase), pgTAP, Python 3.14, psycopg 3, pytest,
jj.

**Spec:** `openspec/changes/related-works/specs/**/spec.md` (binding),
`design.md` (D1–D14), `proposal.md`, ADR-011 (Proposed). Gate 2 answers: #200,
comment of 2026-12-13.

## Owner decisions after Gate 2 (binding on this plan)

1. **Rehearsal** restores a full copy of the latest euterpe backup on the Mac,
   deleted afterwards (Task 14).
2. **English labels approved;** 図版 stays.
3. **A 関連の種類 with no 関連作品 fails the run** (SKIPPED).
4. **A 関連作品 with no 関連の種類 also fails the run** (SKIPPED), superseding
   Gate 1 answer 5 ("load as `unknown` and review"). Every link needs a type,
   and a type needs a link. Nothing else writes a relation without a type, so
   the `unknown` work-relation designator, the view `著作間の関連_不明` and
   UNKNOWN_RELATION are dropped (YAGNI; a later migration can add them). Task 1
   revises the spec deltas, design and ADR-011 to match, before any code. The
   failing branch is its own small task (Task 11).

**Pre-flight review (2026-12-13).** A read-only scan of this plan against the
deltas and the code found 23 conflicts (F1–F23). Each ruling is written into the
task it affects and tagged with its number. F1 reordered the tasks: the schema
migrations (now Tasks 2 and 3) run before the ledger tasks (now 4 and 5),
because the ledger split tests need the 体現形 挿絵者 seed. F3 was ruled for the
approved spec: an anthology whose only volume is 巻次 0 is UNRESOLVED (Review
Focus 4).

## Global Constraints

- **Migrations:** new files only (ADR-005), named
  `20261213000500_work_relations.sql`, `20261213000600_anthology_flag.sql`,
  `20261213000700_manifestation_credits.sql`. They sort after main's latest
  (`20261213000400_triage_dismissal.sql`) and before `doujinshi`'s
  `20261214000100`/`000200`. See "Coordination with doujinshi" for the rename
  rule. Regenerate `manga.sql` with `mise run db:dump`, never by hand.
- **Schema rules** (`.claude/rules/schema.md`): every FK `ON DELETE RESTRICT`;
  `text` with `btrim(x) <> ''` CHECKs; audit columns plus a
  `set_<table>_modified_at` trigger; a surrogate-keyed table has a natural key;
  `FD:` lines must parse (`000_harness.test.sql`). Grants come from the default
  privileges of `20261206001400_api_access.sql` (authenticated at aal2 reads and
  writes, anon nothing); no per-table GRANT. The harness proves anon has
  nothing.
- **Japanese names** used here already have glossary rows (added at design,
  `unverified`): 著作間の関連, 記述対象, 関連先, アンソロジー and every seeded
  designator. They stay `unverified` until the owner verifies them before merge
  (Task 13). No new Japanese identifier may be added without a row.
- **Vocabulary seed** (11 rows, design D2), exact values:

  | name         | inverse      | english_label    | english_inverse_label | source                                        |
  | ------------ | ------------ | ---------------- | --------------------- | --------------------------------------------- |
  | アンソロジー | 原作         | anthology        | anthology of          | local (NCR2018 #C.1.0), under 派生 (#C.1.1.1) |
  | スピンオフ   | 原作         | spin-off         | spun off from         | local (NCR2018 #C.1.0), under 派生 (#C.1.1.1) |
  | 外伝         | 本編         | side story       | main story            | local (NCR2018 #C.1.0), under 派生 (#C.1.1.1) |
  | 小説化       | 小説化の原作 | novelization     | novelized from        | NCR2018 付録C.1 #C.1.1.1                      |
  | 漫画化       | 漫画化の原作 | manga adaptation | adapted from          | NCR2018 付録C.1 #C.1.1.1                      |
  | 増補         | 増補の対象   | expanded version | expanded from         | NCR2018 付録C.1 #C.1.1.1                      |
  | ガイド       | ガイドの対象 | guide            | guide to              | NCR2018 付録C.1 #C.1.1.4                      |
  | 図版         | 図版の対象   | art book         | art from              | NCR2018 付録C.1 #C.1.1.4                      |
  | 付属         | 本体         | companion        | companion to          | NCR2018 付録C.1 #C.1.1.4                      |
  | 続編         | 前編         | sequel           | sequel to             | NCR2018 付録C.1 #C.1.1.5                      |
  | 過去編       | 正編         | prequel          | prequel to            | NCR2018 付録C.1 #C.1.1.5                      |

- **Airtable fields on 作品:** `アンソロジー` (checkbox → `True` or absent),
  `関連作品` (linked-record list), `関連の種類` (single select → string or
  absent).
- **Report kinds:** one new kind, `RELATION_KEPT = "relation-kept"`, not
  failing. Relation and 巻次 0 problems use SKIPPED and UNRESOLVED, which fail
  the run unless `--allow-skips` is given.
- **Writes** run SERIALIZABLE and retry on 40001 (ADR-007,
  `db.retry_serializable`).
- **Tests:** pytest imports helpers as `from tests.load.conftest import rec`
  (main #214); database tests use `migrated_db`. A file of database tests only
  carries `pytestmark = pytest.mark.docker`; a file that mixes pure and database
  tests (`test_relations.py`, `test_works.py`) marks each database test
  `@pytest.mark.docker` instead (F19). No test calls Airtable or NDL.
- **Secrets:** never read `.env` or euterpe's `.env`, and never print a DSN with
  a password; DSNs go in environment variables (`LOAD_DSN`, `MIGRATE_DSN`) set
  from `op` at call time. Commands for the owner are one line, no `\`.
- **VCS:** jj only (`jj commit -m …` in the workspace); never push. Format
  Markdown with `mise run format`. On "1Password: failed to fill whole buffer",
  stop and report "not committed".
- **euterpe timing:** no run across 03:30 JST (10:30 PST, the worker), or during
  a #75 `load:authority` chunk.

## Review Focus

1. **Copies of one 体現形 inside a split credit.** A 表現形 挿絵者 row given by
   records r1 and r3 (two copies of 巻 1) and r2 (巻 2) must end as two rows,
   not as a MOVED report. D9's narrative ("the last source moves the row in
   place") fails here: r1 and r2 relink first, so r3's in-place move finds r1's
   new row and reports MOVED. Task 5 makes the **first** source move the row and
   the later ones relink by the existing rule. Test:
   `test_split_with_copies_of_one_manifestation` (Task 5).
2. **A pair already loaded from another 作品.** 作品 X once linked A → B; X now
   links C, and 作品 Y links B → A. Without a guard, Y's insert hits
   `著作間の関連_pair_key` and aborts the whole 作品 step. Any existing row for
   the pair that this desired row's own ledger source isn't linked to counts as
   kept (RELATION_KEPT), as D10 now states. `relations.load` returns the refs it
   applied, so X's stale row is reported GONE. A pair freed in the same run
   converges on the next run (F5). Test:
   `test_pair_loaded_from_another_work_is_kept` (Task 10).
3. **Unticking アンソロジー.** Each guest's credits should go back from the
   体現形 to the 著作. Neither D9 fix merges rows. So the first volume's credit
   moves to the 著作 in place, and every other volume's credit for that 個人
   reports MOVED ("natural key now names another row", not failing) and stays on
   its 体現形 for the owner to delete. The run must not abort. Test:
   `test_unticking_anthology_moves_credits_back` (Task 8) pins exactly this, so
   that a later change can choose to merge instead. No anthology is expected to
   be unticked before the trip.
4. **An anthology whose only volume is 巻次 0.** The volume is SKIPPED (Task 6).
   The spec's rule "a new 作品 whose only creator-linking volumes have 巻次 0 is
   not loaded" has no anthology exemption, so the anthology 著作 is not loaded
   either: the 作品 is UNRESOLVED, and the run fails until the record is fixed
   (F3, ruled for the approved spec). Test:
   `test_anthology_with_only_volume_zero` (Task 7) expects UNRESOLVED.
5. **Re-running `access-points --apply`.** A second apply finds nothing in
   groups A and B and writes nothing. Test: `test_apply_twice_writes_nothing`
   (Task 12).

---

### Task 1: Rebase, revise the docs for decision 4, fold in the pre-flight rulings

**Files:**

- Modify: `openspec/changes/related-works/specs/catalog/work-relations/spec.md`
- Modify:
  `openspec/changes/related-works/specs/ingestion/airtable-loaders/spec.md`
- Modify: `openspec/changes/related-works/design.md`,
  `openspec/changes/related-works/proposal.md`
- Modify: `docs/adrs/adr-011-related-works-anthologies-volume-credits.md`
- Modify: `openspec/changes/related-works/plan.md`,
  `openspec/changes/related-works/tasks.md`

- [x] **Step 1: Rebase onto main.** Done by the controller before Task 1 (onto
      main 5062c82, which has #213 and #214; #214 makes `tests/` a package).
- [ ] **Step 2: work-relations delta.**
  - Delete the requirement "Relations without a category are reviewable" and its
    scenario.
  - In "Work-relation designators are sourced and labelled", drop `unknown` from
    the seeded list and from the inverses. The scenario reads "each of the
    eleven seeded designators".
- [ ] **Step 3: airtable-loaders delta,** requirement "Work relations load from
      作品":
  - The skipped bullet now begins "a link without 関連の種類,". Delete the
    `unknown` bullet.
  - Replace the scenario "A link without a category loads as unknown" with **"A
    link without a category is skipped"**: WHEN a 作品 links a 関連作品 and
    leaves 関連の種類 empty, THEN no relationship is loaded for it, the report
    lists it as skipped, and the run exits non-zero.
  - Add **"A category without a link is skipped"**: WHEN a 作品 sets
    関連の種類 外伝 and links no 関連作品, THEN no relationship is loaded for
    it, and the report lists it as skipped.
  - In "A category change reaches the relationship", the change is from
    スピンオフ to 外伝.
- [ ] **Step 4: design.md, ADR-011 and proposal.**
  - In design.md: D2 drops the `unknown` row and turns its bullet into a
    _Rejected_ line naming decision 4. D3 drops `著作間の関連_不明`. D8's first
    table row becomes SKIPPED. D9's first worked case reads "r1 moves 145 in
    place; r2…r17 relink" (Review Focus 1). D12 step 2 drops UNKNOWN_RELATION.
    Migrations and the scenario table follow.
  - Also in design.md (F9): D9.2's rule text becomes this plan's mechanism (only
    twins wanting the same new key disagree; the first source moves the row;
    `_leaves_shared_row` unchanged), and D10's guard becomes "not this row's own
    source" (Review Focus 2). D6 states that an anthology has no 巻次-0
    exemption (F3). D12 step 4's relation total allows for skipped and kept
    links (F21). The pgTAP files are `220_…` and `230_…` (F16).
  - In ADR-011 §1, the line "A link without a category…" now says it fails the
    run.
  - In proposal.md, add a note under decision 11: "Superseded 2026-12-13 (Gate
    3): a link without a type fails the run." Drop "a review list of `unknown`
    links" from the new-capability line (F20).
- [ ] **Step 4a: Fold the pre-flight rulings** F1, F2 and F4–F23 into the tasks
      they affect, in this file and `tasks.md`. Reorder per F1 (old Tasks 4 and
      5 become 2 and 3; old 2 and 3 become 4 and 5), keeping the `### Task N:`
      headings. Update Review Focus 4 and `test_anthology_with_only_volume_zero`
      to expect UNRESOLVED (F3).
- [ ] **Step 5: Verify.** Run `mise run format`,
      `mise run check:md-lint -- <changed files>` and
      `mise exec -- openspec validate related-works --strict`. Expected: all
      pass.
- [ ] **Step 6: Commit.**
      `jj commit -m "docs(openspec): related-works: a link needs a type (#200)"`,
      with a body naming the folded rulings.

### Task 2: Migration `work_relations` (D1–D3)

**Files:**

- Create: `supabase/migrations/20261213000500_work_relations.sql`
- Create: `supabase/tests/220_work_relations.test.sql` (doujinshi holds
  `210_doujinshi` and `211_doujinshi_circles`, F16)
- Modify: `manga.sql` (via `mise run db:dump`)

**Interfaces:**

- Produces: table `著作間の関連_関連指示子` (`name` text PK, `inverse`,
  `english_label`, `english_inverse_label`, `source`, all NOT NULL with
  `btrim <> ''`; audit columns and trigger), seeded with the 11 rows in Global
  Constraints. Table `著作間の関連` exactly as design D1: `id serial`,
  `記述対象_著作_id`, `関連先_著作_id`, `関連指示子` FK to the vocabulary's
  `name`, `notes`, audit; `UNIQUE (記述対象_著作_id, 関連先_著作_id)`,
  `著作間の関連_distinct_check`, unique index `著作間の関連_pair_key` on
  `(least(…), greatest(…))`, indexes on `関連先_著作_id` and `関連指示子`. View
  `著作_関連先` (security_invoker) with columns `著作_id`, `関連先_著作_id`,
  `著作間の関連_id`, `関連指示子`, `english_label`, `title`,
  `典拠形アクセス・ポイント` (of the 関連先).

- [ ] **Step 1: Write `220_work_relations.test.sql`** (one transaction,
      following `170_creator_authority.test.sql`; fixtures: three 著作 by SQL):
  - `has_table`/`has_view`; `col_is_pk`; `fk_ok` ×3; `col_type_is` for every
    column;
  - "A novelization relates to its manga": `lives_ok` insert (manga, novel,
    小説化);
  - "The reversed pair is rejected": `throws_ok` 23505;
  - "A work cannot relate to itself": `throws_ok` 23514;
  - "A designator outside the vocabulary is rejected": 映画化 → `throws_ok`
    23503;
  - "A related work cannot be deleted": `DELETE` of the 関連先 → `throws_ok`
    23503;
  - "Every seeded designator…": `results_eq` of the vocabulary's names (11, in
    name order); `is(count(*) … WHERE btrim(inverse) = '' OR …, 0)`; 外伝's
    inverse is 本編;
  - "A local designator names its broader term": the 3 rows' `source` each match
    `%#C.1.0%` and `%派生%`;
  - "A series lists its anthology…": series → anthology under アンソロジー;
    `results_eq` from the series gives (アンソロジー, anthology), and from the
    anthology (原作, anthology of);
  - `modified_at` changes on update, for both tables.
- [ ] **Step 2: Run** `mise run db:test`. Expected: 220 fails (no table).
- [ ] **Step 3: Write the migration.** COMMENTs:
  - on the table: direction (付録C.1: the designator names what the 関連先 is to
    the 記述対象), one row per pair, and
    `FD: 記述対象_著作_id, 関連先_著作_id -> 関連指示子, notes`, citing ADR-011
    §1;
  - on the vocabulary: the 外伝/スピンオフ line (the original writer is involved
    / neither the original writer nor artist);
  - on the view: "read from either side".
- [ ] **Step 4: Run** `mise run db:dump`, then `mise run db:test` and
      `mise run check:sql`. Expected: pass, including the harness (natural key,
      FD line, anon, security_invoker).
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(schema): relations between 著作 (#200, #56)"`

### Task 3: Migrations `anthology_flag` and `manifestation_credits` (D4, D5)

**Files:**

- Create: `supabase/migrations/20261213000600_anthology_flag.sql`
- Create: `supabase/migrations/20261213000700_manifestation_credits.sql`
- Create: `supabase/tests/230_manifestation_credits.test.sql`
- Modify: `supabase/tests/220_work_relations.test.sql` (the anthology flag
  scenarios), `manga.sql`

**Interfaces:**

- Produces:
  - `著作.アンソロジー boolean NOT NULL DEFAULT false`, with a COMMENT citing
    ADR-011 §2;
  - a new `COMMENT ON TYPE edition_type` saying アンソロジー is unused;
  - the `関連指示子` row
    `('挿絵者', '体現形', 'owner (ADR-011 §3); NCR2018 places 挿絵者 at 表現形 (#C.2.2A)', <jpo_onix_code of the 表現形 row>)`;
  - `関連_不明` replaced (`CREATE OR REPLACE VIEW`): same columns, plus `巻次`
    appended last. `著作_id` and `title` come from the credit's 著作, else
    through its 表現形, else through 体現形 → 巻 → 表現形. The COMMENT drops
    "load on the 著作".
  - the `関連指示子` table COMMENT and its `source` column COMMENT updated to
    say 挿絵者 also has an owner-sourced 体現形 row (ADR-011 §3), as design's
    Migrations §3 lists (F18).

- [ ] **Step 1: Write the tests.**
  - In 220: "A new work is not an anthology" (insert without the column →
    `is (アンソロジー, false)`); "An anthology is marked" (`true` reads back).
  - In 230:
    - "An illustrator credited on one volume": 挿絵者 on 巻 9's 体現形 is
      accepted, and `体現形_関連` lists it for 巻 9's 体現形 and not for 巻
      10's;
    - "An illustrator on a work rejected": 挿絵者 on a 著作 → `throws_ok` 23503;
    - "An anthology contributor in the review queue": `unknown` on the 体現形
      of 巻 2 → `results_eq` from `関連_不明` gives (anthology 著作 id, title,
      `2`);
    - a 著作-level `unknown` credit still lists with a null `巻次`;
    - `has_column('関連_不明', '巻次')`;
    - the two COMMENTs (F18): `obj_description`/`col_description` mention the
      体現形 挿絵者.
- [ ] **Step 2: Run** `mise run db:test`. Expected: the new assertions fail.
- [ ] **Step 3: Write both migrations.**
- [ ] **Step 4: Run** `mise run db:dump`, `mise run db:test`,
      `mise run check:sql`. Expected: pass. `040_credits`' "Review queue"
      assertions still pass unchanged.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(schema): anthology flag and per-volume illustrators (#200)"`

### Task 4: Ledger: clearable columns (D9.1)

**Files:**

- Modify: `scripts/load/ledger.py` (`Desired`, `_refresh`)
- Test: `tests/load/test_ledger.py`

**Interfaces:**

- Produces: `Desired.clearable: frozenset[str] = frozenset()`. These columns
  take a None from the plan over a written value. Every other column keeps the
  never-blank rule.

- [ ] **Step 1: Write the failing tests** in `test_ledger.py`, on `関連`. Add a
      helper `_credit_targets(dsn) -> dict` that inserts by SQL one 出版社,
      著作, 表現形 (ja), `edition_run`, **three** 巻, a 体現形 for each, and one
      個人, and returns their ids (`M1`, `M2`, `M3` for the 体現形). Task 5's
      split test needs all three (F2).
  - `test_clearable_column_moves_credit_in_place`: a `Desired` on `関連`, part
    `"<p>:unknown"`, natural
    `{個人_id, 関連指示子: "unknown", 著作_id: W, 表現形_id: None, 体現形_id: None}`,
    values = natural, `clearable={"著作_id","表現形_id","体現形_id"}`. Apply it,
    then re-apply with `著作_id: None, 体現形_id: M1`. Assert the same `id`,
    `level = '体現形'`, `体現形_id = M1`, no report items.
  - `test_clearable_is_opt_in`: the same move without `clearable` keeps
    `著作_id = W` in the UPDATE, so `関連_target_check` rejects it: assert
    `psycopg.errors.CheckViolation`. This pins why the flag exists.
  - The existing `test_empty_airtable_value_never_blanks_written` must still
    pass.
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/load/test_ledger.py -k     clearable`.
      Expected: the first fails (`Desired` has no `clearable`), the second
      passes.
- [ ] **Step 3: Implement.** Add the field. In `_refresh`, the never-blank
      filter becomes
      `not (v is None and written.get(c) is not None and c not in d.clearable)`.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load/test_ledger.py`.
      Expected: all pass.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): ledger columns a plan may clear (#200)"`

### Task 5: Ledger: a row whose sources want different keys splits (D9.2)

**Files:**

- Modify: `scripts/load/ledger.py` (`_disagreeing_twins`, `apply` docstring)
- Test: `tests/load/test_ledger.py`

**Interfaces:**

- Consumes: `Desired.clearable` and `_credit_targets` (Task 4); the
  `('挿絵者', '体現形')` row of `関連指示子` (Task 3). Without that seed,
  `関連`'s composite FK rejects a 挿絵者 credit on a 体現形 (23503), which is
  why the migrations come first (F1).
- Produces: no new names. `apply` now splits a row: the first in-run source (in
  record order) that wants a new natural key moves the row in place. Each later
  source wanting another key is relinked by the existing `_leaves_shared_row`
  rule (another source now wants the row's key), and adopts or inserts its own
  row. TWIN_DISAGREES keeps its meaning: same natural key, different values.

- [ ] **Step 1: Write the failing tests** (helper from Task 4):
  - `test_row_splits_when_sources_want_different_keys`: one 表現形 挿絵者 row
    with three sources r1, r2, r3 (applied together). Re-apply with r1 → M1, r2
    → M2, r3 → M3. Assert: three rows, one per 体現形, none on the 表現形; r1's
    row keeps the original `id`; no TWIN_DISAGREES or MOVED; a third apply
    reports nothing and changes no row (`counters` from the existing tests).
  - `test_split_with_copies_of_one_manifestation` (Review Focus 1): r1 and r3 →
    M1, r2 → M2. Assert two rows, r1 and r3 linked to the same row, no MOVED.
  - `test_twins_differing_only_in_values_still_disagree`: two sources, same new
    natural key, different `notes` → TWIN_DISAGREES and the row unchanged (the
    existing guarantee, now with a key change).
  - `test_anthology_guest_moves_and_splits`: a 著作 `unknown` credit given by r1
    (巻 1) and r2 (巻 2) → M1, M2: one updated in place (r1), one inserted.
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/load/test_ledger.py -k     "split or disagree or guest"`.
      Expected: the split, copies and guest tests fail with TWIN_DISAGREES.
- [ ] **Step 3: Implement.** In `_disagreeing_twins`, count only twins whose
      in-run natural key (`{c: by_ref[ref].get(c) for c in d.natural}`) equals
      this source's. Twins wanting another key are left to relink when their
      turn comes. Update the `apply` docstring paragraph on relinking.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load`. Expected: all pass
      (`test_disagreeing_twins_never_flip_the_row`,
      `test_all_sources_leaving_together_refresh_in_place` unchanged).
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): split a ledger row whose sources want different keys (#200)"`

### Task 6: 巻次 0 is skipped (D6)

_Widened in fix round 2 (owner decision, 2026-12-13): any 巻次 / 巻数 that is
not a whole number from 1 is skipped, and `works.is_volume_zero` became
`works.not_whole_from_one`. The test names below are the original ones; the
scenario → test map has the current ones._

**Files:**

- Modify: `scripts/load/volumes.py` (`resolve`), `scripts/load/works.py` (the
  shared predicate)
- Test: `tests/load/test_volume_plan.py`, `tests/load/test_load_end_to_end.py`

**Interfaces:**

- Produces: `works.is_volume_zero(n: float | int | None) -> bool`, true when `n`
  is not None and rounds to 0 at `format_巻次`'s 4 places. Task 6 uses it in
  `volumes.resolve` and Task 7 in `works._first`: one predicate, not two (F14;
  `volumes` already imports `works`).

- [ ] **Step 1: Write the failing tests.**
  - `test_volume_zero_is_skipped` (plan): a 紙単行本 with 巻次 `0`, and a 書籍
    with 巻数 `0.0` → `resolve` returns None, one SKIPPED each, with the detail
    `巻次 0: give the book its own 作品, or a printed number (#200)`. Also a
    巻次-0 volume whose 作品 is not planned → SKIPPED, not UNRESOLVED (F8).
  - `test_printed_decimal_loads` (plan): 巻次 `7.8` resolves to `巻次 == "7.8"`
    with no report item.
  - `test_volume_zero_fails_the_run` (end-to-end): `sample()` plus one 巻次 0
    record → exit status 1; no 巻 or 個別資料 for it; with `--allow-skips`, 0.
- [ ] **Step 2: Run** them. Expected: the zero tests fail.
- [ ] **Step 3: Implement** `works.is_volume_zero`, and in `resolve` check it on
      the record's 巻次/巻数 **before** the 作品 and work-key resolution, so the
      spec's "the report lists it as skipped" holds for a volume of an
      unplanned 作品 too (F8): return `skip(<detail above>)`. Document the rule
      in the module docstring.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load`. Expected: pass.
- [ ] **Step 5: Commit.** `jj commit -m "feat(load): reject 巻次 0 (#200)"`

### Task 7: Works: anthology flag, title-only access point, first creator (D4, D6, D7)

_Fix round 2: 0 and decimal volumes never give the first creator; the two
first-creator tests below are now `test_first_creator_comes_from_lowest_volume`
and `test_decimal_creator_is_unresolved` (see the scenario → test map)._

**Files:**

- Modify: `scripts/load/works.py` (`_first`, `plan`, `WorkPlan`, the module
  docstring)
- Test: `tests/load/test_works.py`

**Interfaces:**

- Produces:
  - `WorkPlan.anthologies: set[str]`, the resolved work keys whose 作品 has
    アンソロジー ticked (never a novel key);
  - `WorkPlan.novels: list[tuple[str, str]]`, (作品 id, novel part
    `"novel:<title>"`) for each novel 著作 planned;
  - the 著作 values gain `"アンソロジー": bool`, managed (not sticky).
- `_first(records, number)` now drops records for which `works.is_volume_zero`
  (Task 6) holds (F14). It ranks the rest by (number is not whole, number with
  None as 1, record id) and serves both the first creator and the imprint
  edition's first 書籍.

- [ ] **Step 1: Write the failing tests** (pure `works.plan` unless noted):
  - `test_anthology_access_point_is_title`: やがて君になる
    公式コミックアンソロジー, ticked, volumes linking several 著者 → 著作 AP is
    the title; its Japanese 表現形 AP (via `expression_rows`) is
    `<title>. 日本語`.
  - `test_anthology_title_collision_gets_qualifier`: two ticked 作品 with the
    same title → the second ends in `(2)`.
  - `test_anthology_needs_no_loaded_creator`: ticked, first 著者 not in
    `creator_aps` → planned, no UNRESOLVED.
  - `test_first_creator_prefers_whole_number_volume`: 0.5 links A first, 1 links
    B → AP starts with B's.
  - `test_first_creator_falls_back_to_decimal`: only 4.1 links A → A's.
  - `test_volume_zero_creator_is_unresolved`: a new 作品 whose only
    creator-linking 紙単行本 is 巻次 0 → not planned, UNRESOLVED detail
    `only 巻次 0 volumes credit a creator`. With `existing` holding it, the AP
    is kept.
  - `test_anthology_with_only_volume_zero` (Review Focus 4): ticked, one 巻次 0
    volume linking a creator → not planned, UNRESOLVED with the detail
    `only 巻次 0 volumes credit a creator` (F3: the spec has no anthology
    exemption).
  - `test_novel_with_only_volume_zero_is_unresolved`: a とんがり-style split
    whose 書籍 all have 巻数 0 → the novel 著作 is not planned, UNRESOLVED
    (F11).
  - `test_plan_records_anthologies_and_novels`: `anthologies` holds the ticked
    work key; `novels` holds `(id, "novel:小説 X")` for the とんがり-style
    split.
  - `test_anthology_flag_follows_airtable` (db, `migrated_db`,
    `@pytest.mark.docker` per test, F19): tick → `true`; untick → `false` on an
    unedited row.
  - Updated: `test_work_row_maps_fields` asserts the exact 著作 `values`, so it
    gains `"アンソロジー": False` (F4).
- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_works.py`.
      Expected: the new tests fail; the old ones pass.
- [ ] **Step 3: Implement.** An anthology `_Work` gets `creator=None`. The
      巻次-0 check is in `plan` before `resolvable`, per `(id, part)` so that
      novel parts are covered too (F11): creator-linking volumes exist but all
      are 0, and `(id, part)` is not in `existing`. It applies to anthologies
      too (F3). Update the docstring's access-point rule.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load`. Expected: pass
      (`test_first_creator_is_lowest_volume_then_record_id` still holds).
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): anthology flag, title-only access points, whole-number first creator (#200)"`

### Task 8: Volumes: credits on the 体現形 (D5)

**Files:**

- Modify: `scripts/load/volumes.py` (`Credit`, `Lookups`, `plan_credits`,
  `_credit_rows`, `plan`, `load`, `step`, `_BELOW_PLACE`, the module docstring).
  `plan` must pass `ctx.anthologies` to `plan_credits` (F17).
- Test: `tests/load/test_volume_plan.py`, `tests/load/test_load_volumes.py`

**Interfaces:**

- Consumes: `WorkPlan.anthologies` (Task 7); `Desired.clearable` and the split
  (Tasks 4–5); the 体現形 挿絵者 seed (Task 3).
- Produces:
  - `Credit.edition: tuple[str, str] | None = None`: (source table, record id)
    of the edition's primary volume, for a 体現形 credit. It replaces
    `Credit.language`, which is dead once `EXPRESSION_ROLES` goes (F17);
  - `Lookups.anthologies: frozenset[str]`, passed to
    `Lookups.build(all_records, work_key, anthologies=frozenset())`;
  - `plan_credits(editions, work_key, anthologies, report)`;
  - `_credit_rows(credits, ids, manifestations, report)`, where
    `manifestations: Mapping[tuple[str, str], int]` maps the primary's reference
    to 体現形.id;
  - `CREDIT_TARGETS = frozenset({"著作_id", "表現形_id", "体現形_id"})`, the
    `clearable` of every credit row.
- Rules (design D5 table):
  - in an anthology, 紙単行本 著者 becomes `unknown` and 書籍 作家 becomes
    著者 on the record's 体現形 (著者 since fix round 2, owner decision after
    the Task 14 rehearsal), keyed (work, creator, role, edition), with all of
    the edition's records as sources;
  - every 書籍 挿絵画家 becomes 挿絵者 on its 体現形;
  - everything else stays as today;
  - `EXPRESSION_ROLES` goes, and with it `_credit_rows`' 表現形 branch (F17);
  - UNKNOWN_CREDIT for a 体現形 credit has the detail
    `著者 <id> on 体現形 of <record> (巻次 <n>) of anthology 著作 <work>`;
  - `CREDIT` joins the end of `_BELOW_PLACE`, and a credit whose 体現形 wasn't
    written gets no row and no report line.

- [ ] **Step 1: Write the failing tests.**
  - Plan: `test_anthology_credits_are_per_edition`;
    `test_illustrator_credit_is_per_edition`; `test_series_credit_stays_on_work`
    (no `edition`).
  - Plan, updated (F4): `test_ln_creators_have_roles` asserts the 挿絵者's
    `edition` instead of `c.language == "ja"`.
  - Database (`test_load_volumes.py`), the spec scenarios:
    - `test_light_novel_credits_have_roles`, updated: 挿絵者 on the record's
      体現形;
    - `test_author_illustrator_gets_both_credits`, updated (F4): the 挿絵者
      credit is on the 体現形, the 著者 credit on the 著作 (spec "A light
      novel's creators load with their roles");
    - `test_illustrators_stay_on_their_volumes`;
    - `test_anthology_credits_on_each_manifestation` (A and B on 巻 1, B and C
      on 巻 2, the 著作 has none, A not in 巻 2's `体現形_関連`);
    - `test_series_credit_reaches_volume_without_record`: insert a 巻 and
      体現形 by SQL with no ledger entry; A appears in its `体現形_関連`;
    - `test_ticking_anthology_moves_credit_in_place` (same 関連.id);
    - `test_expression_illustrator_splits_per_volume`: first build euterpe's
      shape through `ledger.apply`: one 表現形-level 挿絵者 `Desired` per 書籍
      record, part `<creator>:挿絵者`, as the old `_credit_rows` made them. Then
      run `volumes.step`. Three rows, none on the 表現形, and a second run
      changes nothing;
    - `test_unticking_anthology_moves_credits_back` (Review Focus 3);
    - `test_volume_moved_to_another_work_keeps_its_rows`: the same 巻.id on the
      new 作品's 表現形, the same 体現形 and 個別資料;
    - `test_shared_credit_stays_with_the_series`: the series credit's id is
      unchanged, and the moved record's credit is a new row;
    - `test_unwritten_manifestation_gets_no_credit` (label deleted in Postgres):
      no GONE for its credit, the edition's UNRESOLVED line is reported, and no
      `関連` row targets any 体現形 for that record (F22).
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/load/test_volume_plan.py     tests/load/test_load_volumes.py`.
      Expected: the new tests fail.
- [ ] **Step 3: Implement.** In `load`, build `manifestations` from
      `with_manifestation`. `step` passes `wp.anthologies`, and `plan` passes
      `ctx.anthologies` to `plan_credits`.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load`. Expected: pass.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): anthology and illustrator credits on the 体現形 (#200)"`

### Task 9: Relations: the planner and precedence (D8, D10)

**Files:**

- Create: `scripts/load/relations.py`
- Modify: `scripts/load/report.py` (`RELATION_KEPT`)
- Test: `tests/load/test_relations.py`

**Interfaces:**

- Consumes: `WorkPlan.work_key`, `WorkPlan.novels` (Task 7).
- Produces:

  ```python
  TARGET = "著作間の関連"
  NOVELIZATION = "小説化"

  @dataclass(frozen=True)
  class Relation:
      subject: str      # work key of the 記述対象 (the parent)
      related: str      # work key of the 関連先
      designator: str
      source_record: str  # 作品 id
      part: str         # "" (owner link) or "novel:<title>" (automatic)

  def vocabulary(conn) -> frozenset[str]   # SELECT name FROM the vocabulary
  def plan(work_records, p: works.WorkPlan, vocabulary: frozenset[str],
           report) -> list[Relation]
  ```

- Rules:
  - An owner link is (`work_key[linked]`, `work_key[this]`, `関連の種類`).
  - An automatic link is (`p.work_key[id]`, `works.work_key(id, part)`,
    小説化) for each `p.novels`: the subject is the resolved work key, as for an
    owner link, not the raw 作品 id (F12).
  - SKIPPED: a 関連の種類 not in the vocabulary; more than one 関連作品; a
    関連の種類 with no 関連作品; both ends on one 著作.
  - UNRESOLVED: the linked 作品 or this 作品 not in `p.work_key`.
  - Within the plan, for one unordered pair, an owner link beats the automatic
    one, and the lower record id beats a later owner link. Each loser is
    RELATION_KEPT.
  - **An empty 関連の種類 with a link is not handled here** (Task 11). For now
    it falls to the vocabulary check and is SKIPPED as a 関連の種類 not in the
    vocabulary (F10).
  - Imports: plain `import works` here and `import relations` in `works`, never
    `from works import …` at top level: `works.load` calls `relations`, which
    uses `works.WorkPlan` and `works.work_key` (F13; Python 3.14 defers
    annotations).
  - `test_relations.py` mixes pure and database tests: mark each database test
    `@pytest.mark.docker`, no module `pytestmark` (F19).
  - Output sorted by (source_record, part).

- [ ] **Step 1: Write the failing tests** (pure, `rec` records):
  - `test_spin_off_links_to_original` (もっと!天幕のジャードゥーガル →
    天幕のジャードゥーガル, スピンオフ);
  - `test_two_parents_are_skipped`;
  - `test_unknown_category_is_skipped` (映画化);
  - `test_category_without_link_is_skipped`;
  - `test_self_link_is_skipped` (an edition-in-name 作品 linking its own
    original);
  - `test_link_to_edition_resolves_to_original`;
  - `test_unplanned_link_is_unresolved`;
  - `test_split_novelization_is_related` (manga → 小説 X, 小説化, part
    `novel:小説 X`);
  - `test_owner_link_beats_automatic`;
  - `test_reversed_owner_links_keep_lower_record`.
- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_relations.py`.
      Expected: ImportError.
- [ ] **Step 3: Implement** `relations.py` and the report kind.
- [ ] **Step 4: Run** the file. Expected: pass.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): plan relations between 著作 (#200, #56)"`

### Task 10: Relations: loading, the owner-wins guard, GONE (D8, D10)

**Files:**

- Modify: `scripts/load/relations.py`, `scripts/load/works.py` (`load`,
  `_wanted`, `report_no_longer_produced`)
- Test: `tests/load/test_relations.py`, `tests/load/test_load_end_to_end.py`

**Interfaces:**

- Produces:
  - `relations.rows(relations, work_ids: Mapping[str, int], report) -> list[Desired]`:
    target `著作間の関連`, natural `{記述対象_著作_id, 関連先_著作_id}`, values
    add `関連指示子`. An end with no 著作 id is UNRESOLVED.
  - `relations.load(conn, relations, work_ids, report) -> set[tuple[str, str, str]]`.
    Before `ledger.apply`, each row whose unordered pair already has a row in
    Postgres that this row's own (作品, record, 著作間の関連, part) source isn't
    linked to is dropped and reported RELATION_KEPT, naming the existing row's
    id and designator (Review Focus 2, D10). It returns the refs
    `(著作間の関連, record, part)` it applied, after the guard (F5).
  - `works.load` calls
    `relations.load(conn, relations.plan(all_records[SOURCE], p, relations.vocabulary(conn), report), work_ids, report)`
    after the 表現形 rows, and passes the returned refs to
    `report_no_longer_produced(conn, p, present, report, relation_refs)`, which
    adds them to `_wanted`. `_wanted(p)` alone can't see the relations (F5). A
    dropped link, or a stale row whose source's new pair was kept, is then GONE
    and kept.

- [ ] **Step 1: Write the failing tests** (database):
  - `test_relation_loads_and_reruns_unchanged`;
  - `test_category_change_reaches_the_relationship` (スピンオフ → 外伝: same id,
    one row);
  - `test_app_entered_relation_is_kept` (the owner's 付属 row novel → manga by
    SQL; the run would load 小説化 manga → novel. The owner's row is unchanged,
    no row is added, and RELATION_KEPT is reported);
  - `test_pair_loaded_from_another_work_is_kept`: Y's link is RELATION_KEPT, X's
    old row is reported GONE. The docstring says that a pair freed in the same
    run converges on the second run (F5);
  - `test_edited_relation_is_kept_edited` (the designator changed in SQL →
    KEPT_EDITED);
  - `test_dropped_link_is_gone_and_kept`;
  - end-to-end: the test adds a spin-off 作品 to `sample()`'s records itself, as
    `test_merge_fails_run` does, and the run exits 0 with the row present.
    `sample()` itself is left alone: it asserts 20 records, `COUNTS` pins 12
    figures, and doujinshi edits it too (F6).
- [ ] **Step 2: Run** them. Expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run --locked pytest tests/load`. Expected: pass.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): load relations between 著作 (#200, #56)"`

### Task 11: A link without a type fails the run (decision 4)

Kept apart so that the rule is one task to change.

**Files:**

- Modify: `scripts/load/relations.py` (`plan`)
- Test: `tests/load/test_relations.py`, `tests/load/test_load_end_to_end.py`

- [ ] **Step 1: Write the failing tests.**
  - `test_link_without_category_is_skipped` (pure): one 関連作品, no
    関連の種類 → no Relation, one SKIPPED with the detail
    `関連作品 without 関連の種類: every link needs a type (#200)`.
  - `test_link_without_category_fails_the_run` (end-to-end): exit 1, no row;
    exit 0 with `--allow-skips`.
- [ ] **Step 2: Run** them. Expected: the pure test fails on its detail (Task
      9's vocabulary check already SKIPs the empty value under another detail).
      The end-to-end test already passes, and pins the exit status (F10).
- [ ] **Step 3: Implement** the branch in `plan`, before the vocabulary check.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load`. Expected: pass.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): a 関連作品 without a type fails the run (#200)"`

### Task 12: The one-off `access-points` subcommand (D11)

**Files:**

- Create: `scripts/load/repair_access_points.py`
- Modify: `scripts/load/__main__.py` (subparser `access-points`, `--apply`)
- Test: `tests/load/test_repair_access_points.py`

**Interfaces:**

- Consumes: `works.plan`, `works.work_ids`, `works.LANGUAGE_NAMES`,
  `access_points.assign`, `db.retry_serializable`, `relations.TARGET`.
- Produces in `works.py`: a small helper giving a 著作's unqualified access
  point base (the title for an anthology, else `<creator AP>. <title>`), used by
  both `works.plan` and `plan_repairs` (F7).
- Produces:

  ```python
  @dataclass(frozen=True)
  class Repair:
      work_id: int
      group: str            # "A" anthology, "B" parent, "C" listed only
      old: str
      new: str
      expressions: tuple[tuple[int, str, str], ...]  # (表現形.id, old, new)

  def plan_repairs(conn, all_records) -> list[Repair]
  def apply_repairs(conn, repairs) -> int   # rows updated; groups A and B only
  def run(args) -> int                      # LOAD_DSN; dry run unless --apply
  ```

- Rules (design D11):
  - plan with `works.plan(…, taken=(), existing={})`;
  - group A: every `アンソロジー` 著作 whose AP isn't its title-only form;
  - group B: each 記述対象 of a loader-written owner link (ledger part `""`)
    whose AP differs;
  - group C: every other differing 著作, listed only;
  - `works.plan` already returns qualified APs (`T (2)` within the batch), so
    feeding them to `assign` would give `T (2) (2)`. Instead, derive the
    unqualified base through the shared helper, and qualify it only through
    `access_points.assign(base, every AP not being rewritten)` (F7);
  - 表現形 APs are built from `works.LANGUAGE_NAMES` (`<new>. 日本語` /
    `. 英語`), qualified the same way, not by hand (F7);
  - `--apply` runs one SERIALIZABLE transaction through `db.retry_serializable`,
    and exits 1 with no write on a unique violation;
  - the printed table shows id, group, old and new. The module writes its own
    CSV (id, group, old, new, plus a row per 表現形) to
    `data/review/access-points-<UTC>.csv`, reusing only `Report.write_csv`'s
    timestamp format. Repairs aren't report `Item`s, and a new Kind would break
    "one new report kind" (F15).

- [ ] **Step 1: Write the failing tests** (database, records loaded through
      `works.load` and `volumes.step`, then APs forced to the old guest form by
      SQL):
  - `test_dry_run_lists_groups_and_writes_nothing`;
  - `test_apply_rewrites_anthology_and_parent` (著作 and both 表現形);
  - `test_group_c_is_never_written`;
  - `test_rewrite_gets_qualifier_on_collision`: two anthologies with one title
    get `T` and `T (2)`, never `T (2) (2)` (F7);
  - `test_apply_twice_writes_nothing` (Review Focus 5);
  - `test_cli_requires_load_dsn` (exit 2, as `run_load`).
- [ ] **Step 2: Run** them. Expected: ImportError.
- [ ] **Step 3: Implement.** Write the module docstring: "one-off; deleted at
      archive once the euterpe repair is verified".
- [ ] **Step 4: Run** `uv run --locked pytest tests/load`. Expected: pass.
- [ ] **Step 5: Commit.**
      `jj commit -m "feat(load): one-off access-point repair for anthologies and parents (#200)"`

### Task 13: Verify and prepare the PR

- [ ] **Step 1:** `mise run check`, `mise run db:test`,
      `uv run --locked pytest`, and
      `uv run --locked pytest -m stack tests/deploy/test_stack.py` (deploy/ is
      unchanged, so the last is optional). Expected: all pass.
- [ ] **Step 2:** Check that every scenario in the table below has its test, and
      that the test names match.
- [ ] **Step 3: OWNER.** Verify the glossary rows this change relies on
      (著作間の関連, 原作, 小説化, 漫画化, 増補, 付属, 本体, ガイド, 図版, 続編,
      過去編, 外伝, 本編, スピンオフ, アンソロジー, 記述対象, 関連先), or leave
      them `unverified` with a note in the PR. Claude flips only the rows the
      owner names.
- [ ] **Step 3a:** In `docs/domain/glossary.md`, drop `著作間の関連_不明` from
      the identifiers of the 著作間の関連 row (line 219): decision 4 dropped the
      view. Take the file through `mise run format` only, never re-aligning the
      table by hand (see "Coordination with doujinshi").
- [ ] **Step 4:** Rebase onto main per "Coordination with doujinshi", then
      re-run step 1. Gate 4 report to the owner, with the scenario table.

### Task 14: Rehearsal on a restored euterpe backup (D13)

The dump holds password hashes and the TOTP secret. It lives only in `data/`
(gitignored) and is deleted at the end, with the container.

- [ ] **Step 1: OWNER: copy the latest backup pair to the Mac.** The files are
      root-only on euterpe. On euterpe:
      `sudo install -m 600 -o ogd /volume1/docker/manga-megami/backups/manga-YYYYMMDD.dump /volume1/docker/manga-megami/backups/manga-YYYYMMDD.roles.sql ~/`.
      On the Mac, from the workspace:
      `mkdir -p data/rehearsal && rsync --rsync-path=/usr/local/bin/rsync --iconv=utf-8-mac,utf-8 'ogd@euterpe:manga-YYYYMMDD.*' data/rehearsal/ && ssh ogd@euterpe 'rm ~/manga-YYYYMMDD.dump ~/manga-YYYYMMDD.roles.sql'`.
      Precondition: the Airtable moves from #200 are done, and every moved
      作品 has 関連作品 and 関連の種類.
- [ ] **Step 2: Start a fresh db** (as `test_restore_drill`): `docker run -d`
      with name `manga-rehearsal`, `-p 127.0.0.1:25432:5432`, a fresh random
      `POSTGRES_PASSWORD` kept in a shell variable, `JWT_EXP=3600`,
      `deploy/db/roles.sql` and `deploy/db/jwt.sql` mounted under
      `/docker-entrypoint-initdb.d/init-scripts/`,
      `supabase/postgres:17.12.0.006`,
      `config_file=/etc/postgresql/postgresql.conf`. Wait for `pg_isready`.
- [ ] **Step 3: Restore:**
      `DB_CONTAINER=manga-rehearsal DOCKER=docker bash scripts/deploy/restore.sh data/rehearsal/manga-YYYYMMDD`.
      Expected: `restore: restored … (1 users, N migrations)`. The roles file
      brings euterpe's password hashes, so reset postgres to the local password
      through `docker exec manga-rehearsal psql -U supabase_admin` with
      `ALTER ROLE postgres PASSWORD …`, read from the variable and never echoed.
      Export `REHEARSAL_DSN` for 127.0.0.1:25432.
- [ ] **Step 4: Record the "before" figures** (the queries in Task 18) to
      `data/rehearsal/before.txt`.
- [ ] **Step 5: Step 0 under main's code.** From
      `/Users/ogd/projects/manga-db-migration` (at main), apply main's pending
      migrations
      (`MIGRATE_DSN=$REHEARSAL_DSN uv run --locked python scripts/deploy/migrate.py`;
      no DSN on the command line, F23) and run
      `uv run --locked python scripts/load load --no-images` with
      `LOAD_DSN=$REHEARSAL_DSN`. Expected: the moved records move; no
      MOVED/TWIN_DISAGREES on `関連`.
- [ ] **Step 6: This change.** From the workspace:
      `MIGRATE_DSN=$REHEARSAL_DSN uv run --locked python scripts/deploy/migrate.py`
      (applies 000500–000700, F23), then the loader with `--no-images`.
      Expected: UNKNOWN_CREDIT per 体現形 guest; SKIPPED only for
      remaining 巻次 0 records or untyped links (list them for the owner); no
      MOVED, no TWIN_DISAGREES.
- [ ] **Step 7:** `access-points` dry run, show the owner groups A–C, then
      `--apply`.
- [ ] **Step 8:** Run the Task 18 queries. Expected: as in Task 18.
- [ ] **Step 9: Idempotence.** Record `count(*)` and `max(modified_at)` of
      `関連`, `著作間の関連`, `著作`, `体現形` and `巻`. Run the loader again
      and compare: identical, and the report has no failing kind. A pair freed
      in the same run (Review Focus 2) may still show as RELATION_KEPT until the
      owner deletes the GONE row; that is expected (F5).
- [ ] **Step 10: Clean up.** `docker rm -f -v manga-rehearsal`, then
      `rm -rf data/rehearsal`. Confirm both are gone (`docker ps -a`,
      `ls data`).
- [ ] **Step 11:** Report the before and after figures to the owner. A failure
      here goes back to the owning task, not to a workaround.

### Task 15: OWNER: merge, then migrate euterpe (D12 step 1)

- [ ] **Step 1:** After Gate 4, squash-merge the PR when CI passes. Check
      `gh pr view N --json state` reads `MERGED`, and that `git log origin/main`
      has the commit, before anything below.
- [ ] **Step 2: OWNER**, tunnel up (`mise run deploy:tunnel`), outside 10:30 PST
      and no `load:authority` chunk running:
      `env MIGRATE_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run deploy:migrate -- --dry-run`,
      then the same without `--dry-run`. Expected: `would apply` / `applied` for
      exactly the three files.

### Task 16: OWNER present: the loader on euterpe (D12 step 2)

- [ ] **Step 0: OWNER OK**: re-export `airtable_schema.json` and confirm
      the 作品 fields `アンソロジー`, `関連作品` and `関連の種類` exist with
      those exact names before the euterpe load (Task 16); if a name differs,
      the load treats every 作品 as not an anthology and writes no relations,
      silently.
- [ ] **Step 1: OWNER:**
      `env LOAD_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" mise run load -- --no-images`.
- [ ] **Step 2:** Claude reads the report CSV (`data/review/load-*.csv`, the
      newest). Expected: as Task 14 step 6. Anything failing goes to the owner
      with its record and title. No re-run with `--allow-skips` unless the owner
      says so.

### Task 17: OWNER present: the access-point repair on euterpe (D12 step 3)

- [ ] **Step 1: OWNER:**
      `env LOAD_DSN="postgresql://postgres:$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)@127.0.0.1:15432/postgres" uv run --locked python scripts/load access-points`.
      Claude summarizes groups A–C from the CSV in the reply.
- [ ] **Step 2: OWNER**, after reading groups A and B: the same command with
      `--apply` at the end. Expected: `updated N`, with N matching A + B and
      their 表現形.

### Task 18: Verify euterpe (D12 step 4)

Read-only, over the tunnel (`LOAD_DSN` from `op` in the environment), with psql
or a short `uv run python -c` that reads it.

- [ ] **Step 1: Run these queries** and give the results in the reply:
  - anthology 著作 with a 著作-level credit:
    `SELECT count(*) FROM 関連 a JOIN 著作 w ON w.id = a.著作_id WHERE w.アンソロジー`.
    Expected: 0.
  - loader-written 表現形 挿絵者:
    `SELECT count(*) FROM 関連 a WHERE a.関連指示子 = '挿絵者' AND a.表現形_id IS NOT NULL AND EXISTS (SELECT 1 FROM ingest.load_source s WHERE s.target_table = '関連' AND s.target_key = jsonb_build_object('id', a.id))`.
    Expected: 0.
  - 未幡's ISBNs:
    `SELECT count(DISTINCT t.isbn) FROM 体現形_関連 r JOIN 体現形 t ON t.id = r.体現形_id JOIN 個人 p ON p.id = r.個人_id WHERE p.優先名称 = '未幡' AND t.isbn IS NOT NULL`.
    Expected: 16 (41 before).
  - relations: `SELECT 関連指示子, count(*) FROM 著作間の関連 GROUP BY 1`.
    Expected: the total equals the 作品 with 関連作品 in Airtable (from the
    run's fetch), less the SKIPPED, UNRESOLVED and RELATION_KEPT relation lines
    in the run's report, plus 1 小説化 (F21).
  - `SELECT count(*) FROM 体現形_関連`, before and after. The difference should
    be about the 845 wrong rows, less the new per-体現形 rows.
- [ ] **Step 2:** Comment on #200 with the figures and the date.

### Task 19: Cut line A: `load:authority --person` and the re-check

Take only if Gate 4 is passed by about 2026-12-18.

**Files:**

- Modify: `scripts/load/authority.py` (`run`), `scripts/load/__main__.py`
- Test: `tests/load/test_authority.py`, `tests/load/test_cli.py`

**Interfaces:**

- Produces: `authority.run(…, people: Sequence[int] = ())`. When non-empty, only
  those 個人 ids are candidates (still only those without a 典拠ID), and
  `_skippable` is bypassed for them. The CLI gets `--person ID` (repeatable,
  `positive_int`), and it can't be combined with `--all`.

- [ ] **Step 1: Write the failing tests:**
  - `test_person_bypasses_the_skip_for_those_only` (fake client: one request
    set);
  - `test_person_with_an_id_is_not_looked_up`;
  - `test_person_and_all_conflict` (CLI exit 2).
- [ ] **Step 2: Run** them. Expected: fail.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `uv run --locked pytest tests/load`. Expected: pass.
- [ ] **Step 5: Commit**
      `jj commit -m "feat(load): load:authority --person re-checks chosen people (#200)"`.
      PR, CI, merge as for the core.
- [ ] **Step 6: OWNER OK for NDL traffic,** outside the worker window: one
      `mise run load:authority -- --person <id> …` run over the 20 `review`
      people whose reviews cited parent-series ISBNs. Claude lists the ids from
      `authority_lookup_attempt` (outcome `review`) and the analysis in #200.

## Cut lines

- **Core:** Tasks 1–18. Tasks 15–18 are the owner's, or need the owner present.
- **Cut line A:** Task 19, only if Gate 4 is passed by about 2026-12-18.
  Otherwise it moves to after the trip.
- **After the trip** (sub-issues of #200, filed at Gate 1):
  - 内容細目 contribution 著作 for each anthology guest piece (the 体現形
    `unknown` credits are the worklist);
  - a genuine printed 巻次 0 marked by the owner;
  - more than one parent per 作品;
  - 電子単行本 credits and relations;
  - Task 19, if not taken.
- **At archive:** delete `scripts/load/repair_access_points.py` and its
  subcommand and tests once Task 18 is verified. Update CLAUDE.md if commands
  changed.

## Coordination with doujinshi

`doujinshi` (#66, workspace `../doujinshi`) adds `20261214000100_doujinshi.sql`
(plus `20261214000200_circle_placements.sql` at its cut line A) and ADR-010.

- **Merge order: related-works first.** It sits above #66 on the roadmap board,
  and its euterpe repair stops `load:authority` from spending #75's hours on 845
  wrong person–ISBN pairs. Its migrations (`20261213000500`–`000700`) sort
  before doujinshi's, so doujinshi rebases without renaming anything.
- **If doujinshi merges first instead,** rename this change's three files to
  `20261215000100_work_relations.sql`, `…000200_anthology_flag.sql` and
  `…000300_manifestation_credits.sql` while rebasing (none is deployed). Then
  run `mise run db:dump` and `mise run db:test`. Whichever change merges second
  must have every migration sorting after everything on main, since
  `supabase db push` expects that order.
- **Files both touch, and how to rebase** (`jj rebase -b @ -d main`, then
  resolve):

  | File                                    | related-works                                         | doujinshi                                     | Resolution                                                                                         |
  | --------------------------------------- | ----------------------------------------------------- | --------------------------------------------- | -------------------------------------------------------------------------------------------------- |
  | `scripts/load/__main__.py`              | `access-points` subparser                             | `remove-moved` subparser, `同人誌` in `STEPS` | keep both subparsers and dispatch branches                                                         |
  | `scripts/load/works.py`                 | `_first`, `plan`, `WorkPlan`, `load`, `_wanted`       | reads the 作品 ledger (D19, its cut line A2)  | keep ours; re-apply theirs on the new `WorkPlan`                                                   |
  | `scripts/load/ledger.py`                | `Desired.clearable`, `_refresh`, `_disagreeing_twins` | new `withdraw()`                              | additive: keep both, run `tests/load/test_ledger.py`                                               |
  | `scripts/load/report.py`                | `RELATION_KEPT`                                       | its new kinds                                 | keep both                                                                                          |
  | `supabase/tests/000_harness.test.sql`   | no edit planned                                       | drops the 同人誌 key exemption                | take theirs                                                                                        |
  | `docs/domain/glossary.md`               | design commit re-aligned the whole table (prettier)   | new rows                                      | take main's file, re-add the other branch's rows, `mise run format`; never merge the table by hand |
  | `manga.sql`                             | generated                                             | generated                                     | take main's, then `mise run db:dump`; never hand-merge                                             |
  | `docs/adrs/README.md`                   | ADR-011 row                                           | ADR-010 row                                   | keep both, in number order                                                                         |
  | pgTAP numbers                           | `220_…`, `230_…` (F16)                                | `210_doujinshi`, `211_doujinshi_circles`      | no clash; a later clash is renumbered by the second to merge                                       |
  | `ingestion/airtable-loaders` spec delta | MODIFIED "Each source record has one defined target"  | may modify the same requirement               | at archive, the second change re-bases its MODIFIED text on the merged spec                        |

## Scenario → test map

| Delta                      | Scenario                                                      | Test                                                                                                                                |
| -------------------------- | ------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| catalog/collection-model   | A new work is not an anthology                                | pgTAP `220_work_relations` (Task 3)                                                                                                 |
| catalog/collection-model   | An anthology is marked                                        | pgTAP `220_work_relations` (Task 3)                                                                                                 |
| catalog/credits            | Translator on a work rejected                                 | pgTAP `040_credits` (existing)                                                                                                      |
| catalog/credits            | Solo mangaka                                                  | pgTAP `040_credits` (existing)                                                                                                      |
| catalog/credits            | An illustrator credited on one volume                         | pgTAP `230_manifestation_credits`                                                                                                   |
| catalog/credits            | A writer credited on one anthology volume                     | pgTAP `230_manifestation_credits` (fix round 2)                                                                                     |
| catalog/credits            | An illustrator on a work rejected                             | pgTAP `230_manifestation_credits`                                                                                                   |
| catalog/credits            | Review queue                                                  | pgTAP `040_credits` (existing)                                                                                                      |
| catalog/credits            | An anthology contributor in the review queue                  | pgTAP `230_manifestation_credits`                                                                                                   |
| catalog/work-relations     | A novelization relates to its manga                           | pgTAP `220_work_relations`                                                                                                          |
| catalog/work-relations     | The reversed pair is rejected                                 | pgTAP `220_work_relations`                                                                                                          |
| catalog/work-relations     | A work cannot relate to itself                                | pgTAP `220_work_relations`                                                                                                          |
| catalog/work-relations     | A designator outside the vocabulary is rejected               | pgTAP `220_work_relations`                                                                                                          |
| catalog/work-relations     | A related work cannot be deleted                              | pgTAP `220_work_relations`                                                                                                          |
| catalog/work-relations     | Every seeded designator has an inverse and English labels     | pgTAP `220_work_relations`                                                                                                          |
| catalog/work-relations     | A local designator names its broader term                     | pgTAP `220_work_relations`                                                                                                          |
| catalog/work-relations     | A series lists its anthology, and the anthology its series    | pgTAP `220_work_relations`                                                                                                          |
| ingestion/airtable-loaders | A Japanese volume loads into all five levels                  | `test_load_volumes::test_japanese_volume_all_five_levels` (existing)                                                                |
| ingestion/airtable-loaders | An English volume loads under the English 表現形              | `test_load_volumes::test_english_volume_under_english_expression` (existing)                                                        |
| ingestion/airtable-loaders | A `duplicate` with a twin is a second copy                    | `test_load_volumes::test_twin_copies_numbered` (existing)                                                                           |
| ingestion/airtable-loaders | A `duplicate` without a twin is a superseded edition          | `test_load_volumes::test_superseded_is_own_edition` (existing)                                                                      |
| ingestion/airtable-loaders | A light novel's creators load with their roles                | `test_load_volumes::test_light_novel_credits_have_roles` (updated, Task 8)                                                          |
| ingestion/airtable-loaders | A novelization is its own 著作                                | `test_works::test_novelization_is_own_work`, `test_volume_plan::test_novelization_is_own_work` (existing)                           |
| ingestion/airtable-loaders | Two records for the same 体現形 are two copies                | `test_load_volumes::test_same_isbn_is_two_copies` (existing)                                                                        |
| ingestion/airtable-loaders | A volume with no レーベル is skipped and reported             | `test_volume_plan::test_no_label_is_skipped` (existing)                                                                             |
| ingestion/airtable-loaders | Illustrators who change between volumes stay on their volumes | `test_load_volumes::test_illustrators_stay_on_their_volumes`                                                                        |
| ingestion/airtable-loaders | An anthology volume's creators load on its 体現形             | `test_load_volumes::test_anthology_credits_on_each_manifestation`                                                                   |
| ingestion/airtable-loaders | An anthology 書籍's writers load as 著者 on its 体現形        | `test_volume_plan::test_anthology_credits_are_per_edition` (fix round 2)                                                            |
| ingestion/airtable-loaders | A series volume's creators still load on the 著作             | `test_load_volumes::test_series_credit_reaches_volume_without_record`                                                               |
| ingestion/airtable-loaders | The anthology flag loads from the 作品                        | `test_works::test_anthology_flag_follows_airtable`                                                                                  |
| ingestion/airtable-loaders | An edition in the volume title sets the edition type          | `test_volume_plan::test_edition_marker_with_circled_number` (existing)                                                              |
| ingestion/airtable-loaders | A special edition is a separate 体現形                        | `test_load_volumes::test_special_edition_shares_the_volume` (existing)                                                              |
| ingestion/airtable-loaders | A listed English edition name sets the edition type           | `test_volume_plan::test_listed_english_edition` (existing)                                                                          |
| ingestion/airtable-loaders | Colliding access points get qualifiers                        | `test_works::test_colliding_work_access_points` (existing)                                                                          |
| ingestion/airtable-loaders | Access points are stable across re-runs                       | `test_works::test_access_points_stable_across_reruns` (existing)                                                                    |
| ingestion/airtable-loaders | A volume without an edition statement is 通常版               | `test_volume_plan::test_no_edition_statement_is_tsujoban` (existing)                                                                |
| ingestion/airtable-loaders | Role-less creators load as unknown credits                    | `test_load_volumes::test_credit_unknown_once` (existing)                                                                            |
| ingestion/airtable-loaders | An anthology's access point is its title                      | `test_works::test_anthology_access_point_is_title`                                                                                  |
| ingestion/airtable-loaders | Two anthologies with the same title get qualifiers            | `test_works::test_anthology_title_collision_gets_qualifier`                                                                         |
| ingestion/airtable-loaders | The first creator comes from the lowest-numbered volume       | `test_works::test_first_creator_comes_from_lowest_volume` (fix round 2)                                                             |
| ingestion/airtable-loaders | A volume-0 creator never names a new work                     | `test_works::test_volume_zero_creator_is_unresolved`, `test_works::test_anthology_with_only_volume_zero`                            |
| ingestion/airtable-loaders | A decimal volume's creator never names a new work             | `test_works::test_decimal_creator_is_unresolved` (fix round 2)                                                                      |
| ingestion/airtable-loaders | A volume 0 is skipped                                         | `test_volume_plan::test_volume_not_whole_from_one_is_skipped`, `test_load_end_to_end::test_volume_zero_fails_the_run`               |
| ingestion/airtable-loaders | A decimal volume is skipped and reported                      | `test_volume_plan::test_volume_not_whole_from_one_is_skipped` (fix round 2)                                                         |
| ingestion/airtable-loaders | A whole-number volume loads                                   | `test_volume_plan::test_volume_not_whole_from_one_is_skipped` (fix round 2)                                                         |
| ingestion/airtable-loaders | A spin-off links to its original                              | `test_relations::test_spin_off_links_to_original`, `test_relations::test_relation_loads_and_reruns_unchanged`                       |
| ingestion/airtable-loaders | A link without a category is skipped                          | `test_relations::test_link_without_category_is_skipped`, `test_load_end_to_end::test_link_without_category_fails_the_run`           |
| ingestion/airtable-loaders | A category without a link is skipped                          | `test_relations::test_category_without_link_is_skipped`                                                                             |
| ingestion/airtable-loaders | A category change reaches the relationship                    | `test_relations::test_category_change_reaches_the_relationship`                                                                     |
| ingestion/airtable-loaders | Two parents are skipped                                       | `test_relations::test_two_parents_are_skipped`                                                                                      |
| ingestion/airtable-loaders | An unknown category is skipped                                | `test_relations::test_unknown_category_is_skipped`                                                                                  |
| ingestion/airtable-loaders | A split novelization is related                               | `test_relations::test_split_novelization_is_related`                                                                                |
| ingestion/airtable-loaders | An app-entered relation is kept                               | `test_relations::test_app_entered_relation_is_kept`                                                                                 |
| ingestion/airtable-loaders | The owner's link beats the automatic one                      | `test_relations::test_owner_link_beats_automatic`                                                                                   |
| ingestion/airtable-loaders | A volume moved to another 作品 keeps its copies               | `test_load_volumes::test_volume_moved_to_another_work_keeps_its_rows`                                                               |
| ingestion/airtable-loaders | A shared credit stays with the series                         | `test_load_volumes::test_shared_credit_stays_with_the_series`                                                                       |
| ingestion/airtable-loaders | A credit moves from the 著作 to a 体現形 in place             | `test_ledger::test_clearable_column_moves_credit_in_place`, `test_load_volumes::test_ticking_anthology_moves_credit_in_place`       |
| ingestion/airtable-loaders | A book's 著者 credit moves to its 体現形 in place             | `test_load_volumes::test_ticking_anthology_moves_book_writer_in_place` (fix round 2)                                                |
| ingestion/airtable-loaders | A credit given by several volumes splits per volume           | `test_ledger::test_row_splits_when_sources_want_different_keys`, `test_load_volumes::test_expression_illustrator_splits_per_volume` |

The scenario "Review list of unknown relations" is removed by Task 1, along with
its requirement.

## Sizes (Claude work)

| Task                                 | Hours |
| ------------------------------------ | ----- |
| 1 Docs for decision 4, rulings       | 0.5   |
| 2 Migration work_relations, pgTAP    | 0.75  |
| 3 Migrations flag and 体現形 credits | 0.5   |
| 4 Ledger: clearable                  | 0.25  |
| 5 Ledger: split                      | 0.5   |
| 6 巻次 0                             | 0.25  |
| 7 Works: flag, AP, first creator     | 0.75  |
| 8 Volumes: 体現形 credits            | 1     |
| 9 Relations: planner                 | 0.75  |
| 10 Relations: load, guard, GONE      | 0.75  |
| 11 Link without a type fails         | 0.25  |
| 12 `access-points`                   | 1     |
| 13 Verify, PR                        | 0.25  |
| 14 Rehearsal                         | 0.75  |
| 15–18 euterpe, with the owner        | 0.75  |
| **Core**                             | **9** |
| 19 Cut line A                        | 0.5   |

Owner time: about 10 minutes to copy the backup (Task 14), the glossary check
(Task 13), and about 30 minutes present for Tasks 15–18.
