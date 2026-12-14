# Doujinshi Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development or superpowers:executing-plans to
> implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for
> tracking.

**Goal:** Load every Airtable 同人誌 as an owned, keyed 同人誌 with its circles,
event and adult designation, remove the four records moved from 紙単行本, and
give the shopping PWA (#83) a lookup and a wanted list.

**Architecture:** One core migration, `20261214000100_doujinshi.sql`, built up
across Tasks 1–6 and 12–13 (it is not deployed until Gate 4, so tasks may edit
it). A new loader step `scripts/load/doujinshi.py` runs after the other steps,
writing through the ledger, with one new ledger helper (`ledger.withdraw`). A
one-off subcommand `load remove-moved` deletes the moved records' old rows. Cut
line A adds `20261214000200_circle_placements.sql` and the Series link.

**Tech Stack:** PostgreSQL 17 (Supabase image), pgTAP, Python 3.14, psycopg 3,
pyairtable, pytest, jj.

**Spec:** `openspec/changes/doujinshi/proposal.md`, the spec deltas
`specs/catalog/doujinshi/spec.md`, `specs/ingestion/airtable-loaders/spec.md`,
`specs/platform/api-access/spec.md`, and `design.md` (D1–D20, approved at Gate 2
on 2026-12-13). The spec deltas are the authority.

## Global Constraints

- Read `CLAUDE.md`, `.claude/rules/schema.md` and `docs/workflow.md` first. They
  bind every task.
- Version control is jj in the workspace
  `/Users/ogd/projects/manga-db-workspaces/doujinshi`. Never run `git commit`,
  `checkout`, `rebase`, `stash` or `worktree`. Commit each task with
  `jj commit -m "$(cat <scratch>/msg-doujinshi-task-N.txt)"`. Each message ends
  with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never push.
- **Before Task 1:** the workspace branched before main's #214, which made
  `tests/` a package. Rebase onto main with `jj rebase -b @ -d main`, then check
  that `tests/__init__.py` exists. Test helpers are imported as
  `from tests.load.conftest import rec` (not `from conftest import rec`).
- Every FK is `ON DELETE RESTRICT`. Every entity and link table gets
  `created_at`, `modified_at` (`timestamptz NOT NULL DEFAULT now()`) and a
  `set_<table>_modified_at` BEFORE UPDATE trigger calling
  `update_modified_at()`. FK columns the PK doesn't lead get an index. Strings
  are `text`, with "not blank" written as `CHECK (btrim(x) <> '')`.
- Tables get `COMMENT ON TABLE` with `FD:` lines where non-key columns exist
  (the harness checks them). Comments cite `catalog/doujinshi` and, where an ADR
  explains a construct, `(ADR-006 §3)` or `(ADR-010 §N)`.
- Writes run SERIALIZABLE (ADR-007). The loader step runs in one transaction,
  retried on 40001 by `__main__`.
- Each schema task: write the pgTAP file first, run `mise run db:test` and watch
  it fail, then write the DDL, run `mise run db:test` to green,
  `mise run db:dump`, and `mise run check:sql`. `manga.sql` is never edited by
  hand.
- Each Python task: write the test first and watch it fail, then implement, and
  run `uv run --locked pytest <files> -q` then `mise run check`. Docker tests
  carry `@pytest.mark.docker` and use the `migrated_db` fixture.
- New Japanese identifiers use only these glossary rows: 同人誌, サークル,
  典拠形アクセス・ポイント, 優先名称, 優先名称の読み, 個別資料, 著作, 一覧,
  所蔵, 未確認, 即売会, 回次, 開催, 開催地, 開催年, 成人指定 (cut line A adds
  参加日, 配置場所). A function argument or view column name is checked too, so
  never mix scripts in one name (`p_サークル_id` fails; use `サークル_id`).
- No NDL requests. Airtable is read only by the loader and the tally in Task 7.
  Never read or print `.env` or a DSN with a password.
- Markdown changes: `mise run format`, then `mise run check:md-lint -- <files>`.

## Review Focus

Inputs the spec implies but no scenario names, most likely first. Each has a
test in the task named.

1. **A loaded 同人誌 record later deleted from Airtable:** its 同人誌, copy and
   links stay (`gone` report). `ledger.withdraw` only looks at records seen in
   this run. Withdrawing a gone record's circle link would leave the 同人誌
   with none, and `check_circle_links` would fail the whole step at commit
   (Tasks 8, 10).
2. **A record with an empty or blank 同人誌名:** it is `skipped` with
   "no 同人誌名". It must not reach the INSERT, whose CHECK would abort the step
   for every record (Task 9).
3. **The owner changes a loaded copy's status** (`shelved` → `boxed`): Airtable
   has no status field, so `status` and `read_status` are sticky. A re-run
   reports nothing and changes nothing (Task 10).
4. **A query holding `%` or `_`** (`100%`, `C_107`): the lookup matches it
   literally. Use `strpos`, not `LIKE` (Task 6).
5. **A base access point holding regex characters** (titles with `(`, `[`, `.`):
   the "base or base + qualifier" test compares strings, never treats the base
   as a regex, in both the drift view and the Python helper (Tasks 9, 13).

---

## File map

| Path                                                       | Task(s)      | Responsibility                                        |
| ---------------------------------------------------------- | ------------ | ----------------------------------------------------- |
| `supabase/migrations/20261214000100_doujinshi.sql`         | 1–6, 12, 13  | the core schema                                       |
| `supabase/migrations/20261214000200_circle_placements.sql` | 15           | cut line A1                                           |
| `supabase/tests/000_harness.test.sql`                      | 1            | drop the 同人誌 key exemption                         |
| `supabase/tests/210_doujinshi.test.sql`                    | 1, 5         | entity, 成人指定, fanwork links, unchecked mark       |
| `supabase/tests/211_doujinshi_circles.test.sql`            | 2            | circle links, stand-ins                               |
| `supabase/tests/212_doujinshi_events.test.sql`             | 3            | 即売会, iterations, event link                        |
| `supabase/tests/213_doujinshi_access_point.test.sql`       | 4            | the access-point function, swap                       |
| `supabase/tests/214_event_schedule.test.sql`               | 12           | 即売会_回次_開催, 開催年 (first to drop)              |
| `supabase/tests/215_access_point_drift.test.sql`           | 13           | `access_point_drift` (first to drop)                  |
| `supabase/tests/216_doujinshi_read_surface.test.sql`       | 6            | list, lookup, wanted list, grants                     |
| `supabase/tests/290_circle_placements.test.sql`            | 15           | cut line A1                                           |
| `scripts/load/config.py`                                   | 7, 11        | table id, aliases, ratings, moved titles              |
| `scripts/load/report.py`                                   | 7            | five new kinds                                        |
| `scripts/load/doujinshi.py`                                | 7, 9, 10, 16 | parser, rating map, plan, step                        |
| `scripts/load/ledger.py`                                   | 8            | `withdraw`                                            |
| `scripts/load/remove_moved.py`                             | 11           | `load remove-moved`                                   |
| `scripts/load/__main__.py`                                 | 10, 11       | STEPS entry, subcommand                               |
| `mise.toml`                                                | 11           | `load:remove-moved`                                   |
| `scripts/deploy/smoke.py`                                  | 14           | lookup checks                                         |
| `tests/load/test_doujinshi_parse.py`                       | 7            | parser, rating map                                    |
| `tests/load/test_ledger.py`                                | 8            | withdraw                                              |
| `tests/load/test_doujinshi.py`                             | 9, 10, 16    | plan (pure) and step (Docker)                         |
| `tests/load/test_remove_moved.py`                          | 11           | removal (Docker)                                      |
| `tests/deploy/test_smoke.py`                               | 14           | check names and behaviour                             |
| `docs/domain/glossary.md`                                  | 14           | Schema column; 開催 row (added at plan time)          |
| `deploy/README.md`, `CLAUDE.md`                            | 14           | migration plan steps; `load:remove-moved` in Commands |

## Sizes

Hours of real work, tests included. Core: about 22 hours, under 3 days (Tasks
1–14). Cut line A: 3 hours. Tasks 12 and 13 are the first to drop if the core
runs long (design, Sizing), saving about 1.25 hours.

---

## Core: schema

### Task 1: The reshaped 同人誌, 成人指定 and fanwork links (1.5 h)

**Files:**

- Create: `supabase/migrations/20261214000100_doujinshi.sql`
- Modify: `supabase/tests/000_harness.test.sql:181-183` (delete the `同人誌` row
  from `key_exemption`)
- Test: `supabase/tests/210_doujinshi.test.sql`

**Interfaces:**

- Produces: table `同人誌` (`id`, `title`, `典拠形アクセス・ポイント`,
  `成人指定`, `publication_date`, `purchase_url`, `notes`, audit), table
  `成人指定` (`name` PK, `jpro_code`, `informal_name` UNIQUE, `source`, audit),
  table `同人誌_著作` (`同人誌_id`, `著作_id`, audit).

- [ ] **Step 1: Write the failing pgTAP file.** One transaction
      (`BEGIN; … SELECT * FROM finish(true); ROLLBACK;`, header as
      `200_triage_dismissal.test.sql`). Until Task 2 adds the circle rule, rows
      can be inserted bare. Task 2 adds a helper and updates these inserts.
      Tests:
  - `has_column` for each D2 column; `hasnt_column` for `circle_name`,
    `event_name`, `content_rating` and `著作_id`; `hasnt_table('events')`.
  - `throws_ok` inserting title `'  '`: `'23514'` (blank title is refused).
  - `throws_ok` inserting a second row with the same access point: `'23505'`.
  - `throws_ok` inserting `成人指定` `'R-18'`: `'23503'`.
  - `throws_ok` inserting without `成人指定`: `'23502'`.
  - `results_eq` on
    `SELECT name, jpro_code, informal_name, source FROM 成人指定 ORDER BY name`
    against the four D7 rows (full-width parentheses): 指定なし/00/All
    ages/JPRO, 指定なし（R-15）/00/R-15/owner, 成人向け（性）/03/R-18/JPRO,
    成人向け（暴力）/04/R-18G/JPRO.
  - Two 同人誌, one 指定なし and one 指定なし（R-15）: both join to code `00`,
    and
    `SELECT title FROM 同人誌 JOIN 成人指定 ON … WHERE informal_name = 'R-15'`
    returns only the second.
  - `throws_ok` inserting `成人指定` with `jpro_code` `'07'`: `'23514'`.
  - Crossover: one 同人誌 linked to two 著作, then `is(count(*), 2)`. The same
    著作 again: `'23505'`.
  - In `000_harness`, nothing to add: removing the exemption makes the
    natural-key check cover 同人誌.
- [ ] **Step 2: Run `mise run db:test`.** Expected: 210 fails (no column
      `典拠形アクセス・ポイント`), and 000 fails on the exemption naming a table
      that has no key.
- [ ] **Step 3: Write the migration's first part.**
  - Guard:
    `DO $$ BEGIN IF EXISTS (SELECT 1 FROM 同人誌) OR EXISTS (SELECT 1 FROM events) THEN RAISE EXCEPTION 'doujinshi migration needs empty 同人誌 and events'; END IF; END $$;`
  - Then create `成人指定` with its seed, alter `同人誌` (drop the four columns
    and `同人誌_event_name_idx`; add `典拠形アクセス・ポイント text NOT NULL`
    with CHECK not blank and `UNIQUE`; add
    `成人指定 text NOT NULL REFERENCES 成人指定 (name) ON DELETE RESTRICT`, no
    default; CHECK title not blank), drop `events`, create `同人誌_著作` with an
    index on `著作_id`.
  - Keep `同人誌.id` and its sequence.
  - Comment the key constraint `'Natural key: … (ADR-006 §2)'`. On `成人指定`
    add `FD: name -> jpro_code, informal_name, source`.
- [ ] **Step 4: Run `mise run db:test`.** Expected: PASS. Then run
      `mise run db:dump` and `mise run check:sql`.
- [ ] **Step 5: Commit**
      `feat(schema): reshape 同人誌 with 成人指定 and fanwork links (#66)`.

### Task 2: Circle links and stand-in circles (2.5 h)

**Files:**

- Modify: `supabase/migrations/20261214000100_doujinshi.sql`,
  `supabase/tests/210_doujinshi.test.sql` (inserts go through the helper)
- Test: `supabase/tests/211_doujinshi_circles.test.sql`

**Interfaces:**

- Consumes: `同人誌` (Task 1).
- Produces:
  - table `同人誌_サークル` (`同人誌_id`, `サークル_id`, `display_order`,
    audit);
  - table `stand_in_circle` (`サークル_id` PK, `kind` UNIQUE in
    `('unknown', 'unlisted')`, `english_name` UNIQUE);
  - constraint triggers named `check_circle_links` on `同人誌` and
    `同人誌_サークル`;
  - function `check_stand_in_circle()`, with triggers `check_stand_in_member` on
    `個人_サークル` and `check_stand_in_name` on `サークル`.
  - The pgTAP helper pattern
    `pg_temp.doujinshi(title text, ap text, circle integer) RETURNS integer`
    (inserts the 同人誌 with 成人指定 指定なし and one link at position 1).
    Later test files copy it.

- [ ] **Step 1: Write the failing pgTAP file.** Use the deferred-trigger pattern
      from `060_discovery.test.sql:288-330`: run the statements and
      `SET CONSTRAINTS check_circle_links IMMEDIATE` inside one `throws_ok` or
      `lives_ok` string, so a failure rolls back with its own subtransaction.
      Tests:
  - Stand-ins after migrations:
    `results_eq('SELECT kind, s.優先名称, english_name FROM stand_in_circle JOIN サークル AS s ON s.id = サークル_id ORDER BY kind', …)`
    gives `unknown`/`[サークル不明]`/`[unknown]` and
    `unlisted`/`[サークル名なし]`/`[unlisted]`. Their readings are
    `サークルフメイ` and `サークルメイナシ`, and their access point equals
    優先名称.
  - 合同誌: links to circles A and B at positions 1 and 2, then
    `SET CONSTRAINTS … IMMEDIATE` lives, and two links exist. Task 4 checks the
    base.
  - Insert a 同人誌 with no link, then IMMEDIATE: `throws_ok … '23514'`.
  - Delete the only link, then IMMEDIATE: `'23514'`.
  - The same circle twice: `'23505'`.
  - Two links with one `display_order`: `'23505'`. Swapping two positions in one
    string with
    `SET CONSTRAINTS 同人誌_サークル_同人誌_id_display_order_key DEFERRED`
    lives.
  - The unknown stand-in plus a real circle, then IMMEDIATE: `'23514'`.
  - A 個人 added to `個人_サークル` for the unlisted stand-in: `'23514'`.
  - An UPDATE of the unknown stand-in's 優先名称: `'23514'`. Likewise for its
    reading and access point. Updating its `notes` lives.
  - DELETE of the unknown stand-in's サークル row: `'23503'`.
  - Swap: delete the unknown link, link a real circle, then IMMEDIATE lives.
    Task 4 adds the access-point half and Task 13 the drift half.
  - An update of `display_order` alone, then IMMEDIATE, lives.
- [ ] **Step 2: Run `mise run db:test`.** Expected: 211 fails, with no relation
      `同人誌_サークル`.
- [ ] **Step 3: Add the DDL.**
  - Tables per D4 and D5: PK (`同人誌_id`, `サークル_id`); `display_order`
    integer CHECK `> 0`; UNIQUE (`同人誌_id`, `display_order`)
    `DEFERRABLE INITIALLY IMMEDIATE`; index on `サークル_id`. `english_name`
    gets a not-blank CHECK.
  - Seed both サークル rows, then `stand_in_circle` from them (look them up by
    access point in the INSERT … SELECT).
  - `check_circle_links()` is plpgsql. It takes the 同人誌 id from `NEW` or
    `OLD` (both on UPDATE, when they differ). It skips a 同人誌 that no longer
    exists. It raises `23514` with `'同人誌 % has no サークル link'` or
    `'同人誌 % links a stand-in サークル together with another'`. It is created
    as
    `CREATE CONSTRAINT TRIGGER check_circle_links AFTER INSERT ON 同人誌 DEFERRABLE INITIALLY DEFERRED FOR EACH ROW`
    and the same AFTER INSERT OR UPDATE OR DELETE on `同人誌_サークル`.
  - `check_stand_in_circle()` branches on `TG_TABLE_NAME`.
    - On `個人_サークル` it raises when `NEW.サークル_id` is in
      `stand_in_circle`.
    - On `サークル` it raises when `OLD.id` is a stand-in and 優先名称,
      優先名称の読み or 典拠形アクセス・ポイント is distinct from OLD.
  - Revoke EXECUTE on both functions from `authenticated`, `discovery_worker`
    and `service_role`.
  - Update `210`'s inserts to use `pg_temp.doujinshi`.
- [ ] **Step 4: Run `mise run db:test`.** Expected: PASS. Then run
      `mise run db:dump` and `mise run check:sql`.
- [ ] **Step 5: Commit**
      `feat(schema): 同人誌 circle links and stand-in circles (#66)`.

### Task 3: Events and the event link (1 h)

**Files:**

- Modify: the core migration
- Test: `supabase/tests/212_doujinshi_events.test.sql`

**Interfaces:**

- Produces: `即売会` (`id` identity, `優先名称` UNIQUE, `優先名称の読み`
  `name_reading`, `notes`, audit); `即売会_回次` (`id` identity, `即売会_id`,
  `回次` integer, `notes`, audit, UNIQUE (`即売会_id`, `回次`));
  `同人誌_即売会_回次` (`同人誌_id` PK, `即売会_回次_id`, audit).

- [ ] **Step 1: Write the failing pgTAP file.** Tests:
  - `results_eq('SELECT 優先名称 FROM 即売会 ORDER BY 1', ARRAY['コミックマーケット','コミティア'])`
    (both seeded rows exist).
  - A second コミックマーケット 107: `'23505'`. 回次 0: `'23514'`. A blank
    優先名称: `'23514'`.
  - A 同人誌 linked to one iteration, then to another: `'23505'`.
  - `hasnt_column('同人誌', 'event_name')` (no column stands for the missing
    link).
- [ ] **Step 2: Run `mise run db:test`.** Expected: FAIL (no relation `即売会`).
- [ ] **Step 3: Add the DDL** per D6, with indexes on `即売会_回次_id` in
      `同人誌_即売会_回次`. Seed both 即売会 with readings `コミックマーケット`
      and `コミティア`. Add FD lines.
- [ ] **Step 4: Run `mise run db:test`.** Expected: PASS. Then run `db:dump` and
      `check:sql`.
- [ ] **Step 5: Commit**
      `feat(schema): 即売会, iterations and the 同人誌 event link (#66)`.

### Task 4: The access-point function (1 h)

**Files:**

- Modify: the core migration
- Test: `supabase/tests/213_doujinshi_access_point.test.sql`

**Interfaces:**

- Consumes: `サークル`, `即売会`, `即売会_回次`.
- Produces:
  `同人誌_典拠形アクセス・ポイント(title text, サークル_id integer, 即売会_回次_id integer) RETURNS text`,
  LANGUAGE sql, STABLE. It returns NULL when the circle doesn't exist. Inside
  the body, refer to the arguments qualified by the function name, because
  column names win in SQL functions. The loader (Task 10) and the PWA call it.

- [ ] **Step 1: Write the failing pgTAP file.** Tests:
  - With circle 「ぱんだ亭」 and iteration コミックマーケット 107,
    `is(同人誌_典拠形アクセス・ポイント('夏の本', c, h), 'ぱんだ亭. 夏の本 (コミックマーケット 107)')`.
  - With `NULL` for the iteration: `'ぱんだ亭. 夏の本'`.
  - With the unknown stand-in and no iteration: `'[サークル不明]. 夏の本'`.
  - With a non-existent circle id: `IS NULL`.
  - 合同誌 (A at 1, B at 2): the base built from the first circle by
    `display_order` begins with A's access point. Compute it with
    `SELECT … FROM 同人誌_サークル WHERE display_order = (SELECT min …)`. This
    pins the "first circle" rule the loader and PWA use.
  - Swap: delete the unknown link, link the real circle and set the access point
    from the function, in one string, then `SET CONSTRAINTS ALL IMMEDIATE`:
    `lives_ok`, and the stored value equals the function's.
- [ ] **Step 2: Run `mise run db:test`.** Expected: FAIL (function does not
      exist).
- [ ] **Step 3: Write the function:**
      `s.典拠形アクセス・ポイント || '. ' || title || coalesce(' (' || e.優先名称 || ' ' || r.回次 || ')', '')`,
      with a LEFT JOIN for the iteration. Grant EXECUTE to `authenticated` only,
      revoking from `PUBLIC`, `anon`, `discovery_worker` and `service_role` as
      `dismiss_discovered` does (`20261213000400_triage_dismissal.sql:133-135`).
      Add a COMMENT citing `catalog/doujinshi`.
- [ ] **Step 4: Run `mise run db:test`.** Expected: PASS. Then run `db:dump` and
      `check:sql`.
- [ ] **Step 5: Commit** `feat(schema): 同人誌 access-point function (#66)`.

### Task 5: The unchecked-designation mark (1 h)

**Files:**

- Modify: the core migration, `supabase/tests/210_doujinshi.test.sql`

**Interfaces:**

- Produces: table `同人誌_成人指定_未確認` (`同人誌_id` PK, audit); trigger
  function `clear_unchecked_rating()`, with trigger `clear_unchecked_rating`,
  AFTER UPDATE OF `成人指定` ON `同人誌` FOR EACH ROW.

- [ ] **Step 1: Add failing tests to 210.**
  - A marked 同人誌 at 成人向け（性） updated to 指定なし: the mark is gone.
  - A marked 同人誌 updated with `SET 成人指定 = '成人向け（性）'`: the mark is
    gone and the value is unchanged.
  - A marked 同人誌 whose `notes` are updated: the mark is still there.
  - DELETE of the mark: lives.
- [ ] **Step 2: Run `mise run db:test`.** Expected: FAIL (no relation).
- [ ] **Step 3: Add the table** (comment: the review-table pattern, ADR-006 §3).
      Add the trigger, which deletes the row for `NEW.id`. Revoke the function's
      EXECUTE from `authenticated`, `discovery_worker` and `service_role`.
- [ ] **Step 4: Run `mise run db:test`.** Expected: PASS. Then run `db:dump` and
      `check:sql`.
- [ ] **Step 5: Commit**
      `feat(schema): mark a defaulted 成人指定 as unchecked (#66)`.

### Task 6: The read surface and API exposure (2.5 h)

**Files:**

- Modify: the core migration
- Test: `supabase/tests/216_doujinshi_read_surface.test.sql`

**Interfaces:**

- Consumes: Tasks 1–5.
- Produces:
  - view `同人誌_一覧` (security_invoker) with columns, in order: `同人誌_id`,
    `title`, `典拠形アクセス・ポイント`, `サークル_id` integer[], `サークル`
    text[] (both in `display_order`), `即売会_回次_id`, `即売会`, `回次`,
    `成人指定`, `informal_name`, `成人指定_未確認` boolean, `publication_date`,
    `purchase_url`, `著作_id` integer[], `所蔵` boolean, `個別資料_id`
    integer[], `item_statuses` item_status[]. Empty arrays, not NULL, when there
    are none.
  - `circle_or_title_lookup(query text) RETURNS SETOF 同人誌_一覧`, SQL, STABLE,
    SECURITY INVOKER.
  - view `doujinshi_purchase_list` (security_invoker) with `個別資料_id`,
    `status`, `notes`, then the `同人誌_一覧` columns from `同人誌_id` to
    `informal_name`.

- [ ] **Step 1: Write the failing pgTAP file.** Use `pg_temp.as_role` from
      `200_triage_dismissal.test.sql` and
      `GRANT discovery_worker TO postgres WITH INHERIT FALSE, SET TRUE`. Tests:
  - A 同人誌 titled 「ＮＥＷ ＧＡＭＥ本」 is found by query `new game`.
  - A circle with `優先名称_ローマ字読み形` `Panda-tei` is found by `PANDA`, and
    the row's `サークル` holds its 優先名称.
  - One `shelved` copy: `所蔵` is true, with `個別資料_id = ARRAY[id]` and
    `item_statuses = '{shelved}'`.
  - The only copy is `want`: `所蔵` is false, with `item_statuses = '{want}'`.
  - Two 同人誌 link the unknown stand-in, with titles not containing `不明`:
    `is_empty` for query `不明`.
  - Query `'  '` returns no rows.
  - Review Focus 4: a title `100%本` and another `1000本`. Query `100%` returns
    only the first, and `C_1` matches no title `C11`.
  - Wanted list: a `want` copy is in `doujinshi_purchase_list`, and no row of
    `purchase_list` has that `個別資料_id`. A 同人誌 whose only copy is
    `shelved` is absent.
  - The status sets match: `set_eq` of the statuses quoted in each view's
    definition, extracted with the query below for
    `v = 'purchase_list'::regclass` and `'doujinshi_purchase_list'::regclass`.

    ```sql
    SELECT unnest(regexp_matches(pg_get_viewdef(v), '''([a-z ]+)''::item_status', 'g'))
    ```

  - API (spec platform/api-access):
    - as `authenticated` with `aal2`: the lookup returns an owned 同人誌, shown
      as owned. Inserting a 同人誌, its circle link and a `want` copy, then
      `SET CONSTRAINTS ALL IMMEDIATE`, lives, and the copy is on the wanted
      list. Deleting a mark lives. Deleting a `成人指定` row or a
      `stand_in_circle` row gives `'42501'`.
    - as `discovery_worker`: `SELECT FROM 同人誌` and calling the lookup give
      `'42501'`.
    - as `authenticated` with `aal1`: calling `public.require_second_factor()`
      gives `'42501'` (the API runs it before every request; 140's pattern). The
      smoke check in Task 14 tests the lookup through the API.
  - `function_privs_are` (or `has_function_privilege`):
    - `anon` and `discovery_worker` have no EXECUTE on the lookup or on the
      access-point function;
    - no API role has EXECUTE on the three trigger functions.
- [ ] **Step 2: Run `mise run db:test`.** Expected: FAIL (no relation
      `同人誌_一覧`).
- [ ] **Step 3: Write the views and the function.**
  - `同人誌_一覧` aggregates in LATERAL subqueries:
    - circles ordered by `display_order`;
    - 著作 ordered by id;
    - copies ordered by `copy_number`, with
      `coalesce(bool_or(is_owned(status)), false)`.
  - The lookup:
    `WHERE btrim(query) <> '' AND (strpos(lower(normalize(title, NFKC)), q) > 0 OR EXISTS (… non-stand-in linked circle whose 優先名称, 優先名称の読み or 優先名称_ローマ字読み形 gives strpos > 0))`,
    with `q = lower(normalize(btrim(query), NFKC))`, ordered by `title`.
  - `doujinshi_purchase_list` copies the status list from `purchase_list`.
  - Grants:
    - `REVOKE INSERT, UPDATE, DELETE ON 成人指定, stand_in_circle FROM authenticated`;
    - grant the lookup to `authenticated` only (as in Task 4);
    - `REVOKE ALL` on every new table and view from `discovery_worker` (harmless
      if the default privileges granted nothing); the pgTAP test pins the
      result.
  - COMMENT each view and the function, saying what a blank query returns.
- [ ] **Step 4: Run `mise run db:test`.** Expected: PASS, with the harness's
      security_invoker and RESTRICT checks green. Then run `db:dump` and
      `check:sql`.
- [ ] **Step 5: Commit**
      `feat(schema): doujinshi lookup, list and wanted list (#66)`.

## Core: loader

### Task 7: Report kinds, config, Event parser and rating map (1.5 h)

**Files:**

- Modify: `scripts/load/report.py`, `scripts/load/config.py`
- Create: `scripts/load/doujinshi.py` (pure functions only in this task)
- Test: `tests/load/test_doujinshi_parse.py`

**Interfaces:**

- Produces:
  - In `report.Kind`: `EVENT_UNPARSED = "event-unparsed"` (added to `FAILING`),
    `RATING_DEFAULTED = "rating-defaulted"`,
    `RATING_DIFFERS = "rating-differs"`, `STAND_IN_CIRCLE = "stand-in-circle"`,
    `ACCESS_POINT_QUALIFIED = "access-point-qualified"`.
  - In `config`:
    - `AIRTABLE_TABLES["同人誌"] = "tbl4DSHrNW2op1SfF"`, appended after `"書籍"`
      so that 作品 has loaded before the step (cut line A2 needs it);
    - `PRIMARY_FIELD["同人誌"] = "同人誌名"`;
    - `EVENT_ALIASES: dict[str, str]`, regex → 即売会 優先名称;
    - `RATINGS = {"All ages": "指定なし", "R-15": "指定なし（R-15）", "R-18": "成人向け（性）"}`;
    - `DEFAULT_RATING = "成人向け（性）"`;
    - `MOVED_TO_DOUJINSHI = frozenset({"彼女のくちづけ 感染するリビドー", "あのこがわたしを女にする"})`.
  - In `doujinshi`:
    - `parse_event(text: str | None) -> tuple[str, int] | None`: None when it is
      empty after NFKC and trimming. It raises `ValueError` for anything it
      can't read.
    - `rating(value: str | None) -> tuple[str, bool]`: (成人指定, defaulted). It
      raises `ValueError` for an unknown value.

- [ ] **Step 1: Tally the live values** (read-only Airtable; the design's first
      step). Print the counter of `Event` values, of `Content rating` values,
      and the number of records with no `サークル`. Run this one-line command:

```bash
uv run --locked python -c "import dotenv,os,collections,pyairtable; dotenv.load_dotenv(); t=pyairtable.Api(os.environ['AIRTABLE_PAT']).table(os.environ['BASE_ID'],'tbl4DSHrNW2op1SfF'); r=t.all(); print(collections.Counter(x['fields'].get('Event') for x in r)); print(collections.Counter(x['fields'].get('Content rating') for x in r)); print(sum(1 for x in r if not x['fields'].get('サークル')))"
```

Add every Event form the tally shows that names a seeded 即売会 to the
parametrized test below. Report other forms to the owner, without widening the
aliases on your own. If a rating outside the three appears, stop and ask.

- [ ] **Step 2: Write the failing tests.**
  - `test_parse_event_accepts(text, expected)`, parametrized:
    - `C107`, `c 107`, `コミケ107`, `Comiket 107`, `コミックマーケット107` and
      `Ｃ１０７` give `("コミックマーケット", 107)`;
    - `コミティア150`, `COMITIA 150` and `ティア150` give `("コミティア", 150)`.
  - `test_parse_event_empty_is_none`: `None`, `""` and `"  "` give None.
  - `test_parse_event_rejects(text)`: `C107 2日目`, `夏コミ`, `BOOTH`, `C0`,
    `C1000` and `ComiketX 1` raise ValueError.
  - `test_rating_maps`: the three values map as in `RATINGS`, with `defaulted`
    False. `None` and `""` give `("成人向け（性）", True)`.
  - `test_rating_unknown_raises`: `"R-12"`.
  - `test_event_unparsed_fails_the_run`: `Report().add(Kind.EVENT_UNPARSED, …)`
    gives `exit_status(False) == 1` and `exit_status(True) == 0`.
  - `test_primary_field_and_table_id`, and `test_step_runs_after_works`:
    `keys.index("同人誌") > keys.index("作品")` and `> keys.index("サークル")`.
- [ ] **Step 3: Implement.** Write the parser per D12. Match each alias with
      `re.fullmatch(pattern, text, re.IGNORECASE)`. Each pattern ends in
      `\s*([0-9]{1,3})` and the 回次 must be ≥ 1. For example
      `r"(?:C|Comiket|コミケ|コミックマーケット)\s*([0-9]{1,3})"`.
- [ ] **Step 4: Run**
      `uv run --locked pytest tests/load/test_doujinshi_parse.py -q`. Expected:
      PASS.
- [ ] **Step 5: Commit**
      `feat(load): doujinshi Event parser and rating map (#66)`.

### Task 8: `ledger.withdraw` (1.5 h)

**Files:**

- Modify: `scripts/load/ledger.py`
- Test: `tests/load/test_ledger.py`

**Interfaces:**

- Produces:
  `withdraw(conn, source_table: str, target_table: str, seen: set[str], still_desired: set[tuple[str, str]], report: Report) -> int`.
  - It considers the `load_source` rows of (`source_table`, `target_table`)
    whose `source_record` is in `seen` and whose (`source_record`, `part`) is
    not in `still_desired`. It returns the number of target rows deleted.
  - For each such source: when another ledger source of the row remains, it
    unlinks this source only (`_unlink`). When the row is gone, it drops the
    ledger entries silently.
  - When the row's managed columns (the `written` keys) still equal
    `load_target.written`, it deletes the row, then its ledger entries.
    Otherwise it adds `KEPT_EDITED`
    (`"withdrawn by Airtable; edited in Postgres: <cols>"`) and keeps both.
  - Callers run it before applying the new rows. It never commits.

- [ ] **Step 1: Write failing Docker tests** in `test_ledger.py`, using the same
      throwaway table pattern as the existing `apply` tests there.
  - `test_withdraw_deletes_an_unedited_row`;
  - `test_withdraw_keeps_an_edited_row_and_reports_kept_edited`;
  - `test_withdraw_ignores_a_record_not_seen` (Review Focus 1);
  - `test_withdraw_never_touches_a_row_without_ledger_entry`;
  - `test_withdraw_keeps_a_row_another_source_still_gives` (it unlinks only);
  - `test_withdraw_drops_entries_of_a_row_deleted_in_postgres`.
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/load/test_ledger.py -q -k withdraw`.
      Expected: FAIL (no attribute `withdraw`).
- [ ] **Step 3: Implement** with `_read`, `_unlink` and the `written` JSON from
      `load_target`. Delete the row with `_where_key(key)`.
- [ ] **Step 4: Run the ledger tests.** Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(load): ledger.withdraw for links a record stops giving (#66)`.

### Task 9: The 同人誌 plan (pure) (2.5 h)

**Files:**

- Modify: `scripts/load/doujinshi.py`
- Test: `tests/load/test_doujinshi.py` (pure section)

**Interfaces:**

- Consumes: `parse_event`, `rating`, the report kinds (Task 7) and
  `ledger.Desired`.
- Produces:
  - A frozen dataclass `Planned` with fields:
    - `record: str`;
    - `values: dict[str, Any]`: `title`, `publication_date` (ISO string or
      None), `purchase_url` and `notes`;
    - `rating: str`;
    - `defaulted: bool`;
    - `event: tuple[str, int] | None`;
    - `circles: list[str]`: サークル record ids in Airtable link order, without
      repeats.
  - `plan(records: list[dict], report: Report) -> list[Planned]`, in record-id
    order. It skips (`SKIPPED`) a blank 同人誌名 ("no 同人誌名") and an unknown
    rating ("Content rating 'R-12' has no 成人指定"). It adds `EVENT_UNPARSED`
    (detail: the text), and loads with `event` None. It adds `RATING_DEFAULTED`
    for an empty rating.
  - `resolve_circles(p: Planned, circle_ids: dict[str, int], unknown_id: int, report: Report) -> list[tuple[str, int]]`:
    returns (part, サークル_id) pairs in order, with part the サークル record
    id, or `"unknown"` for the stand-in. Each unloaded link is `UNRESOLVED`
    (target `同人誌_サークル`, `"サークル link with <rec>: not loaded"`). No
    link gives `STAND_IN_CIRCLE`. All links unloaded give UNRESOLVED items and
    `[("unknown", unknown_id)]`, without `STAND_IN_CIRCLE`.
  - `is_base_or_qualified(stored: str, base: str) -> bool`: true when
    `stored == base`, or when `stored` starts with `base + " ("` and the rest
    matches `[0-9]+\)`. Compare strings: never compile `base` as a regex.
  - `assign_access_points(bases: dict[str, str], existing: dict[str, str], taken: set[str]) -> tuple[dict[str, str], set[str]]`.
    - It returns record → access point, plus the records newly given a
      qualifier.
    - An existing record keeps its stored value while
      `is_base_or_qualified(stored, base)`.
    - Others go through `access_points.assign` with `taken | {kept values}`
      reserved.
  - `doujinshi_row(p: Planned, ap: str) -> Desired`: target `同人誌`, part `""`,
    natural {`典拠形アクセス・ポイント`}. The values are `p.values` plus the
    access point and `成人指定`, with `sticky=frozenset({"成人指定"})`.
  - `copy_row(record: str, doujinshi_id: int) -> Desired`: target `個別資料`,
    part `""`, natural `{"体現形_id": None, "同人誌_id": id, "copy_number": 1}`.
    Values: natural plus `status` `shelved` and `read_status` `unread`, with
    `sticky=frozenset({"status", "read_status"})` (Review Focus 3).

- [ ] **Step 1: Write failing tests:**
  - `test_record_maps_fields`;
  - `test_blank_title_is_skipped` (Review Focus 2);
  - `test_unknown_rating_is_skipped_with_value`;
  - `test_empty_rating_defaults_and_is_reported_not_failing`;
  - `test_unparsed_event_loads_without_event_and_fails_run`;
  - `test_empty_event_reports_nothing`;
  - `test_no_circle_links_unknown_and_reports_stand_in`;
  - `test_only_circle_unloaded_links_unknown_and_reports_unresolved`;
  - `test_one_of_two_circles_unloaded_links_the_loaded_one`;
  - `test_circle_order_follows_airtable`;
  - `test_same_base_twice_gets_qualifier_in_record_order` (lower id gets the
    base, the other `(2)`, and only it is in the returned set);
  - `test_existing_qualified_value_is_kept_when_a_lower_record_appears`
    (existing {B: base, C: base (2)}, new A gives `(3)`);
  - `test_changed_base_is_assigned_afresh`;
  - `test_is_base_or_qualified` (cases `base`, `base (2)`, `base (x)`,
    `base(2)`, `base (2) (3)`, and a base `a (b). [c]` with stored
    `a (b). [c] (2)`; Review Focus 5);
  - `test_doujinshi_row_has_sticky_rating`;
  - `test_copy_row_has_sticky_status`.
- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_doujinshi.py -q`.
      Expected: FAIL (import errors).
- [ ] **Step 3: Implement** the functions above.
- [ ] **Step 4: Run the file again.** Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(load): plan 同人誌 rows, circles and access points (#66)`.

### Task 10: The 同人誌 step (2.5 h)

**Files:**

- Modify: `scripts/load/doujinshi.py`, `scripts/load/__main__.py` (`STEPS`)
- Test: `tests/load/test_doujinshi.py` (Docker section),
  `tests/load/test_load_end_to_end.py` (fixture gains an empty 同人誌 table)

**Interfaces:**

- Consumes: Tasks 4, 5, 7, 8 and 9; `ledger.apply`, `ledger.target_keys`,
  `ledger.report_gone`; `circles` source `"サークル"`.
- Produces: `step(conn, all_records, report) -> None`, registered as
  `STEPS["同人誌"]`.

- [ ] **Step 1: Write failing Docker tests.** Load circles with `circles.step`
      first (helper `run_step(dsn, circle_records, doujinshi_records)`, as in
      `test_circles.py`). Tests:
  - `test_record_loads_as_one_owned_copy`: 「夏の本」, 「ぱんだ亭」, `C107`,
    `All ages` give access point `ぱんだ亭. 夏の本 (コミックマーケット 107)`,
    指定なし, and one `shelved`, `unread` copy numbered 1.
  - `test_comiket_event_creates_and_links_iteration`.
  - `test_fullwidth_event_links_iteration`: `Ｃ１０７`.
  - `test_comitia_event_links_iteration`: `コミティア150` gives コミティア 150.
  - `test_unparsed_event_loads_and_fails`: `C107 2日目` loads the 同人誌 and its
    copy with no event row. The report has `event-unparsed` with the text, and
    `exit_status(False) == 1`.
  - `test_empty_event_no_link_no_report`.
  - `test_r18_loads_unmarked`: 成人向け（性）, and no row in
    `同人誌_成人指定_未確認`.
  - `test_r15_loads_local_value`.
  - `test_empty_rating_marked_and_reported`: the run's exit status is 0.
  - `test_rating_added_later_is_reported_not_applied`: after a re-run with
    `All ages`, the value is still 成人向け（性）, it is still marked, and there
    is a `rating-differs` item.
  - `test_cleared_mark_stays_cleared`: the owner runs
    `UPDATE 同人誌 SET 成人指定 = '指定なし'`, then a re-run with the record
    unchanged keeps 指定なし, gives no mark, and reports neither `kept-edited`
    nor `rating-differs`.
  - `test_unknown_rating_skipped`: `R-12` gives no 同人誌 and a `skipped` item
    with `R-12`.
  - `test_no_circle_loads_as_unknown`: access point `[サークル不明]. 夏の本`,
    and a `stand-in-circle` item.
  - `test_skipped_only_circle_loads_as_unknown`: the circle has no ヨミ.
    The 同人誌 links unknown only, and an `unresolved` item names the link.
  - `test_link_to_skipped_circle_reported`: two circles, one skipped. Only the
    loaded one is linked, and the other is `unresolved`.
  - `test_same_base_two_books`: two records give access points `…` and `… (2)`,
    two copies, and an `access-point-qualified` item for the second record.
  - `test_qualifiers_survive_rerun`: a third record with a lower id gets `(3)`,
    and the first two keep theirs.
  - `test_circle_added_in_airtable_replaces_unknown`: the re-run has one link
    (「ぱんだ亭」), the access point is rebuilt, and nothing is `kept-edited`.
  - `test_cleared_event_removes_link`: the re-run has no event row, and the
    access point has no qualifier.
  - `test_owner_swap_survives_rerun`: in SQL, delete the unknown link, link a
    real circle and update the access point from the function. The re-run keeps
    the real link and the owner's access point, does not relink unknown, and
    reports `kept-deleted` for the stand-in link.
  - `test_gone_record_keeps_its_links` (Review Focus 1): the second run without
    the record commits, and the links remain, with a `gone` item.
  - `test_owner_status_change_is_kept_silently` (Review Focus 3): set the copy
    to `boxed`. The re-run reports nothing and keeps `boxed`.
  - `test_renamed_circle_rebuilds_access_point`: update the circle's access
    point in SQL. The re-run updates the 同人誌's access point (managed column).
  - `test_rerun_unchanged_reports_nothing`.
  - `test_step_is_registered` (as in `test_circles.py`).
- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_doujinshi.py -q`.
      Expected: the new tests FAIL.
- [ ] **Step 3: Implement `step`** in the order of D11:
  1. Read circle ids (`ledger.target_keys(conn, "サークル", "サークル")`,
     filtered to rows that exist). Read the stand-in ids from `stand_in_circle`.
  2. Run `plan` and `resolve_circles`.
  3. Iterations: look up each 即売会 by 優先名称. A missing one raises
     `RuntimeError("即売会 <name> is not in the database: add it or fix config.EVENT_ALIASES")`.
     Then `INSERT … ON CONFLICT (即売会_id, 回次) DO NOTHING RETURNING`/`SELECT`
     the ids.
  4. Compute each base with `SELECT 同人誌_典拠形アクセス・ポイント(%s, %s, %s)`
     (first circle, iteration or None).
  5. Read `existing` (record → stored access point, through the ledger) and
     `taken` (all 同人誌 access points). Call `assign_access_points`, and add
     `ACCESS_POINT_QUALIFIED` for each new qualified record ("circle is a
     stand-in" when it is one).
  6. Snapshot `SELECT id FROM 同人誌`. Run `ledger.apply` on the
     `doujinshi_row`s. For each record whose key is new and whose rating was
     defaulted, insert into `同人誌_成人指定_未確認`. For each record whose
     同人誌 already existed, add `RATING_DIFFERS` when its Airtable rating is
     not empty and maps to a value other than the stored 成人指定. An empty
     rating asserts nothing, so a designation the owner set in the app is not
     reported on every run.
  7. Build the link Desireds:
     - `同人誌_サークル`: part = the サークル record id or `"unknown"`; natural
       {`同人誌_id`, `サークル_id`}; values add `display_order` 1…n.
     - `同人誌_即売会_回次`: part `""`; natural {`同人誌_id`}; values add
       `即売会_回次_id`. Call `ledger.withdraw` for each link table, with `seen`
       = the planned records and `still_desired` = their (record, part) pairs.
       Then `ledger.apply` the links.
  8. `ledger.apply` the `copy_row`s, then
     `ledger.report_gone(conn, "同人誌", seen_all, report)`.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -q`. Expected: PASS,
      including the end-to-end tests (a missing `"同人誌"` key in their fixtures
      would raise KeyError, so add `"同人誌": []`).
- [ ] **Step 5: Commit** `feat(load): load Airtable 同人誌 (#66)`.

### Task 11: `load remove-moved` (2.5 h)

**Files:**

- Create: `scripts/load/remove_moved.py`
- Modify: `scripts/load/__main__.py` (subcommand `remove-moved [--apply]`, which
  needs LOAD_DSN and the Airtable credentials, loaded as `load` does),
  `mise.toml` (task `load:remove-moved`:
  `uv run --locked python scripts/load remove-moved`)
- Test: `tests/load/test_remove_moved.py`, `tests/load/test_cli.py`

**Interfaces:**

- Consumes: `config.MOVED_TO_DOUJINSHI`; the ledger tables.
- Produces:
  - `find(conn, paper_records: list[dict], work_records: list[dict]) -> Removal`.
    It raises `RemovalRefused(reason)` when it finds other than four sources, or
    when any is still in `paper_records`.
  - `Removal` is a dataclass with `sources` (record ids), `copies`, `体現形`,
    `巻`, `表現形`, `著作` (lists of ids), `kept` (著作 id → reason), and
    `storage_paths`.
  - `run(conn, records, apply: bool, review_dir: Path) -> int`. It writes
    `remove-moved-<UTC stamp>.csv` with header `action,table,key,detail`
    (`action` is `delete`, `keep`, `blocked` or `storage`), and returns 0 or 1.

- [ ] **Step 1: Write failing Docker tests.** Load four 紙単行本 records on two
      作品 with the real titles, using `test_load_volumes.py`'s fixture helpers.
      Tests:
  - `test_dry_run_changes_nothing`: the counts of `個別資料`, `体現形`, `巻`,
    `表現形`, `著作` and `ingest.load_source` are equal before and after. The
    CSV lists `delete` rows for each level.
  - `test_apply_removes_rows_and_ledger_entries`, with the Airtable fixtures
    holding neither the 紙単行本 nor the 作品 records: the rows are gone, no
    `load_source` row has those four records, and
    `ledger.report_gone(conn, "紙単行本", set(), report)` adds no item for them.
  - `test_work_still_in_airtable_is_kept`: the あのこがわたしを女にする 作品
    record is present. Its 著作 and 表現形 remain, and the CSV has a `keep` row
    with the reason.
  - `test_record_still_in_airtable_refuses`: exit 1, nothing changed.
  - `test_not_four_refuses`: three sources give exit 1.
  - `test_unexpected_reference_refuses`: insert a 購入 row for one copy (use the
    table the 購入 FK lives on in `manga.sql`). `--apply` exits 1, nothing
    changed, and the stderr/CSV names the referring table (from the
    `ForeignKeyViolation`'s `diag.table_name`).
  - In `test_cli.py`: `test_remove_moved_defaults_to_dry_run` (the parser gives
    `apply=False`).
- [ ] **Step 2: Run**
      `uv run --locked pytest tests/load/test_remove_moved.py -q`. Expected:
      FAIL (no module).
- [ ] **Step 3: Implement.** Write `find` per D17 step 1. The delete order is
      D17 step 3, in one transaction run through `db.retry_serializable`.
      `storage_paths` come from the `書影` rows' `image_path`. Catch
      `psycopg.errors.ForeignKeyViolation`, roll back, write the `blocked` row
      and return 1.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -q`. Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(load): remove-moved deletes the four moved 紙単行本 rows (#66)`.

## Core: first to drop if the core runs long

These two tasks add to the core migration. Dropping one means also removing its
scenarios from `specs/catalog/doujinshi/spec.md`
(`開催年 comes from the first day` and
`A schedule ending before it starts is refused` for Task 12;
`A swapped circle without a rebuilt key is listed`,
`A qualified access point is not drift`, and the drift clause of
`Swapping unknown for the real circle succeeds` for Task 13). That spec edit
needs the owner's approval, so ask before dropping.

### Task 12: Event schedule (drop first) (0.75 h)

**Files:**

- Modify: the core migration
- Test: `supabase/tests/214_event_schedule.test.sql`

**Interfaces:**

- Produces: `即売会_回次_開催` (`即売会_回次_id` PK, `開催地`, `first_day`,
  `last_day`, all NOT NULL, audit); `開催年(即売会_回次_開催) RETURNS integer`
  (SQL, IMMUTABLE, unnamed argument).

- [ ] **Step 1: Write failing tests.**
  - A schedule from 2026-12-30 to 2026-12-31 gives `is(開催年(s), 2026)`.
  - First day 2026-12-31 with last day 2026-12-30: `'23514'`.
  - A blank 開催地: `'23514'`.
- [ ] **Step 2: Run `mise run db:test`.** Expected: FAIL.
- [ ] **Step 3: Add the table and function.** Use
      `extract(year FROM $1.first_day)::integer`. Add the FD line
      `FD: 即売会_回次_id -> 開催地, first_day, last_day`, and a comment citing
      ADR-006 §3 and §6.
- [ ] **Step 4: Run `db:test`.** Expected: PASS. Then run `db:dump` and
      `check:sql`.
- [ ] **Step 5: Commit**
      `feat(schema): optional schedule for an event iteration (#66)`.

### Task 13: The drift view (drop first) (0.5 h)

**Files:**

- Modify: the core migration
- Test: `supabase/tests/215_access_point_drift.test.sql`

**Interfaces:**

- Produces: view `access_point_drift` (security_invoker): `同人誌_id`,
  `典拠形アクセス・ポイント`, `expected_access_point`.

- [ ] **Step 1: Write failing tests.**
  - Replace a 同人誌's only link with another circle without updating the access
    point: the view lists it with the stored and expected values.
  - A stored `<base> (2)` is not listed.
  - Swap with the access point rebuilt from the function: not listed.
  - A title `a (b). [c]` stored as its base plus a space and `(2)`: not listed
    (Review Focus 5).
- [ ] **Step 2: Run `db:test`.** Expected: FAIL.
- [ ] **Step 3: Write the view.**
  - The base is the function over the first circle (min `display_order`) and the
    linked iteration.
  - It lists a row when
    `NOT (stored = base OR (left(stored, length(base) + 2) = base || ' (' AND substr(stored, length(base) + 3) ~ '^[0-9]+\)$'))`.
- [ ] **Step 4: Run `db:test`.** Expected: PASS. Then run `db:dump` and
      `check:sql`.
- [ ] **Step 5: Commit**
      `feat(schema): list 同人誌 whose access point drifted (#66)`.

## Core: close-out

### Task 14: Glossary, smoke check, deploy notes, verification (1 h)

**Files:**

- Modify: `docs/domain/glossary.md`, `scripts/deploy/smoke.py`,
  `tests/deploy/test_smoke.py`, `deploy/README.md`, `CLAUDE.md`

- [ ] **Step 1: Glossary.**
  - Fill the Schema column of the rows the migration uses: 即売会, 回次, 開催,
    開催地, 開催年 and 成人指定. Add the new identifiers to the Schema cells of
    同人誌, サークル, 一覧, 所蔵 and 未確認.
  - Leave every Status `unverified`. That is the eleven proposal rows plus
    開催, which was added at plan time with its 精選版 日本国語大辞典 source.
  - Drop 開催 and the schedule's identifiers if Task 12 was dropped.
  - Then `mise run format` and
    `mise run check:md-lint -- docs/domain/glossary.md`.
- [ ] **Step 2: Write failing smoke tests** in `test_smoke.py`:
  - `test_check_names` gains `"aal2 runs circle_or_title_lookup"` and
    `"aal1 cannot run circle_or_title_lookup"`, after `"aal2 runs isbn_lookup"`;
  - two behaviour tests in the style of `test_aal1_read_leak_fails`.
- [ ] **Step 3: Implement the two checks** in `smoke.py`:
  - POST `/rest/v1/rpc/circle_or_title_lookup` with `{"query": "zzz-smoke"}`: at
    aal2 the request succeeds with a JSON list;
  - at aal1 the request is refused.
- [ ] **Step 4: Docs.**
  - In `deploy/README.md`, add design's "Migration plan" steps 1–5 under a
    "doujinshi" heading. Every command is one line, and the dry run comes before
    `--apply`.
  - In `CLAUDE.md`, add
    `mise run load:remove-moved  # dry run; -- --apply to delete (one-off, #66)`
    under Commands, and update `Last verified`.
- [ ] **Step 5: Verify the whole change:**
  - `mise run db:test` (and `-- --reverse`);
  - `uv run --locked pytest -q`;
  - `uv run --locked pytest -m stack tests/deploy/test_stack.py` (the deploy
    directory is unchanged apart from the README, so skip it if `deploy/` has no
    other diff);
  - `mise run check`;
  - `mise exec -- openspec validate doujinshi --strict`.

  Expected: all pass. Then write the scenario → test table into the completion
  report.

- [ ] **Step 6: Commit**
      `docs: doujinshi glossary, smoke check and deploy steps (#66)`.

**Before merge:** the owner verifies the twelve glossary rows (Status →
`verified`).

---

## Cut line A (take only if the core passes Gate 4 by about 2026-12-17)

Each task is removable on its own: A1 is one migration file plus one pgTAP file;
A2 is one function call in the step plus its tests. Cutting either also removes
its spec requirement before archive.

### Task 15: A1 circle placements (1.5 h)

**Files:**

- Create: `supabase/migrations/20261214000200_circle_placements.sql`
- Test: `supabase/tests/290_circle_placements.test.sql`
- Modify: `docs/domain/glossary.md` (Schema column for 参加日 and 配置場所)

**Interfaces:**

- Produces: `サークル_即売会_回次` (`サークル_id`, `即売会_回次_id`, `参加日`
  date, `配置場所` text not blank, `notes`, audit; PK on the first three; index
  on `即売会_回次_id`).

- [ ] **Step 1: Write failing tests.**
  - Place 「ぱんだ亭」 at コミックマーケット 109 on 2026-12-30 at `め-01a`.
    `results_eq` on the iteration's placements `ORDER BY 参加日, 配置場所`
    returns it.
  - 配置場所 `''`: `'23514'`.
  - The same circle, iteration and day twice: `'23505'`.
  - `authenticated` at aal2 can insert. `discovery_worker` gets `'42501'`.
- [ ] **Step 2: Run `db:test`.** Expected: FAIL.
- [ ] **Step 3: Write the migration.** Add the FD line
      `FD: サークル_id, 即売会_回次_id, 参加日 -> 配置場所, notes`.
- [ ] **Step 4: Run `db:test`.** Expected: PASS. Then run `db:dump`,
      `check:sql`, and the glossary format and lint.
- [ ] **Step 5: Commit**
      `feat(schema): circle placements at an event iteration (#66)`.

### Task 16: A2 the Series link (1.5 h)

**Files:**

- Modify: `scripts/load/doujinshi.py`
- Test: `tests/load/test_doujinshi.py`

**Interfaces:**

- Consumes: `ledger.target_keys(conn, "作品", "著作")` (part `""`, the main
  著作), `ledger.withdraw`.
- Produces:
  `fanwork_links(planned: list[Planned], records: list[dict], doujinshi_ids: dict[str, int], work_ids: dict[str, int], report: Report) -> list[Desired]`,
  for target `同人誌_著作` with part = the 作品 record id. It is called in
  `step` after the circle links, with withdrawal as in Task 10.

- [ ] **Step 1: Write failing tests:**
  - `test_series_link_becomes_fanwork_link`;
  - `test_two_series_links_load_two_and_report_nothing`;
  - `test_series_link_to_unloaded_work_is_unresolved`;
  - `test_removed_series_link_is_withdrawn` (Docker).
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement** `fanwork_links`, and wire it into `step`.
- [ ] **Step 4: Run** `uv run --locked pytest tests/load -q`. Expected: PASS.
- [ ] **Step 5: Commit**
      `feat(load): load 同人誌 Series links as fanwork links (#66)`.

---

## Scenario → test map

pgTAP tests are named by their description string; pytest tests by function.

### catalog/doujinshi

| Scenario                                                 | Test                                                                | Task |
| -------------------------------------------------------- | ------------------------------------------------------------------- | ---- |
| The base names the first circle, the title and the event | 213: function returns `ぱんだ亭. 夏の本 (コミックマーケット 107)`   | 4    |
| A 同人誌 with no event has no qualifier                  | 213: function with NULL iteration                                   | 4    |
| A duplicate access point is refused                      | 210: duplicate access point `23505`                                 | 1    |
| A blank title is refused                                 | 210: title `'  '` `23514`                                           | 1    |
| A swapped circle without a rebuilt key is listed         | 215: swapped circle listed                                          | 13   |
| A qualified access point is not drift                    | 215: `<base> (2)` not listed                                        | 13   |
| A 合同誌 names two circles                               | 211: two links; 213: base begins with A's access point              | 2, 4 |
| A 同人誌 inserted without a circle fails at commit       | 211: no link, IMMEDIATE `23514`                                     | 2    |
| Removing the last circle fails at commit                 | 211: delete only link `23514`                                       | 2    |
| The same circle twice is refused                         | 211: `23505`                                                        | 2    |
| Both stand-ins exist after the migrations                | 211: `stand_in_circle` results_eq                                   | 2    |
| A stand-in with another circle fails at commit           | 211: unknown + real `23514`                                         | 2    |
| A stand-in cannot have members                           | 211: `個人_サークル` insert `23514`                                 | 2    |
| A stand-in cannot be renamed                             | 211: 優先名称 update `23514`                                        | 2    |
| A stand-in cannot be deleted                             | 211: delete `23503`                                                 | 2    |
| Swapping unknown for the real circle succeeds            | 213: swap lives, stored = function; 215: swap not listed            | 4,13 |
| The seeded events exist                                  | 212: results_eq 即売会                                              | 3    |
| An iteration is recorded once                            | 212: second コミックマーケット 107 `23505`                          | 3    |
| A zero 回次 is refused                                   | 212: 回次 0 `23514`                                                 | 3    |
| 開催年 comes from the first day                          | 214: `開催年 = 2026`                                                | 12   |
| A schedule ending before it starts is refused            | 214: `23514`                                                        | 12   |
| A second event for one 同人誌 is refused                 | 212: second iteration `23505`                                       | 3    |
| The four designations are seeded                         | 210: 成人指定 results_eq                                            | 1    |
| All ages and R-15 share a code but stay distinct         | 210: code 00 twice, filter R-15                                     | 1    |
| A value outside the vocabulary is refused                | 210: `R-18` `23503`                                                 | 1    |
| An omitted designation is refused                        | 210: `23502`                                                        | 1    |
| Setting the designation clears the unchecked mark        | 210: update to 指定なし clears                                      | 5    |
| Confirming the same designation clears the mark          | 210: same value clears, value unchanged                             | 5    |
| Other updates keep the mark                              | 210: notes update keeps                                             | 5    |
| A crossover links two works                              | 210: two 著作 links                                                 | 1    |
| The same work twice is refused                           | 210: `23505`                                                        | 1    |
| A half-width query finds a full-width title              | 216: `new game` finds 「ＮＥＷ ＧＡＭＥ本」                         | 6    |
| A circle's romanized name finds its books                | 216: `PANDA` finds Panda-tei                                        | 6    |
| An owned copy shows as owned                             | 216: shelved → 所蔵 true                                            | 6    |
| A wanted copy is not owned                               | 216: want → 所蔵 false                                              | 6    |
| A stand-in's name does not match                         | 216: `不明` is_empty                                                | 6    |
| A blank query returns nothing                            | 216: `'  '` no rows                                                 | 6    |
| A wanted doujinshi is on its own list                    | 216: want copy in `doujinshi_purchase_list`, not in `purchase_list` | 6    |
| An owned doujinshi is not on the list                    | 216: shelved absent                                                 | 6    |
| The two lists use the same statuses                      | 216: set_eq of the two predicates                                   | 6    |
| A placement is recorded (A1)                             | 290: placement ordered                                              | 15   |
| A blank 配置場所 is refused (A1)                         | 290: `23514`                                                        | 15   |
| A duplicate placement is refused (A1)                    | 290: `23505`                                                        | 15   |

### ingestion/airtable-loaders

| Scenario                                                        | Test                                                                               | Task  |
| --------------------------------------------------------------- | ---------------------------------------------------------------------------------- | ----- |
| A Comiket shorthand links the iteration                         | `test_parse_event_accepts[C107]`, `test_comiket_event_creates_and_links_iteration` | 7, 10 |
| Full-width text is read as half-width                           | `test_parse_event_accepts[Ｃ１０７]`, `test_fullwidth_event_links_iteration`       | 7, 10 |
| A COMITIA number links the iteration                            | `test_parse_event_accepts[コミティア150]`, `test_comitia_event_links_iteration`    | 7, 10 |
| Unparseable text is reported and fails the run                  | `test_parse_event_rejects`, `test_unparsed_event_loads_and_fails`                  | 7, 10 |
| An empty Event means no event                                   | `test_parse_event_empty_is_none`, `test_empty_event_no_link_no_report`             | 7, 10 |
| R-18 loads as 成人向け（性）                                    | `test_rating_maps`, `test_r18_loads_unmarked`                                      | 7, 10 |
| R-15 loads as the local value                                   | `test_r15_loads_local_value`                                                       | 10    |
| An empty rating hides the cover and is marked                   | `test_empty_rating_marked_and_reported`                                            | 10    |
| A rating added in Airtable later is reported, not applied       | `test_rating_added_later_is_reported_not_applied`                                  | 10    |
| A cleared mark stays cleared                                    | `test_cleared_mark_stays_cleared`                                                  | 10    |
| An unknown rating is skipped                                    | `test_unknown_rating_is_skipped_with_value`, `test_unknown_rating_skipped`         | 9, 10 |
| A record with no circle loads as unknown                        | `test_no_circle_loads_as_unknown`                                                  | 10    |
| A record whose only circle was skipped loads as unknown         | `test_skipped_only_circle_loads_as_unknown`                                        | 10    |
| Same title, circle and event are two books                      | `test_same_base_two_books`                                                         | 10    |
| Qualifiers survive a re-run                                     | `test_qualifiers_survive_rerun`                                                    | 10    |
| A circle added in Airtable replaces unknown                     | `test_circle_added_in_airtable_replaces_unknown`                                   | 10    |
| A cleared Event removes the event link                          | `test_cleared_event_removes_link`                                                  | 10    |
| The owner's circle swap survives a re-run                       | `test_owner_swap_survives_rerun`                                                   | 10    |
| The dry run changes nothing                                     | `test_dry_run_changes_nothing`                                                     | 11    |
| Applying it removes the old rows and their ledger entries       | `test_apply_removes_rows_and_ledger_entries`                                       | 11    |
| A 著作 whose 作品 remains is kept                               | `test_work_still_in_airtable_is_kept`                                              | 11    |
| A record still in Airtable stops the removal                    | `test_record_still_in_airtable_refuses`                                            | 11    |
| An unexpected reference stops the removal                       | `test_unexpected_reference_refuses`                                                | 11    |
| A Series link becomes a fanwork link (A2)                       | `test_series_link_becomes_fanwork_link`                                            | 16    |
| Two Series links load two fanwork links (A2)                    | `test_two_series_links_load_two_and_report_nothing`                                | 16    |
| A doujinshi record loads as one owned copy                      | `test_record_loads_as_one_owned_copy`                                              | 10    |
| A doujinshi's link to a skipped circle is reported              | `test_link_to_skipped_circle_reported`                                             | 10    |
| A Japanese volume loads into all five levels (existing)         | `test_load_volumes.py::test_japanese_volume_all_five_levels`                       | —     |
| An English volume loads under the English 表現形 (existing)     | `test_load_volumes.py::test_english_volume_under_english_expression`               | —     |
| A `duplicate` with a twin is a second copy (existing)           | `test_volume_plan.py::test_duplicate_with_twin_is_copy_two`                        | —     |
| A `duplicate` without a twin is a superseded edition (existing) | `test_volume_plan.py::test_duplicate_without_twin_is_superseded`                   | —     |
| A light novel's creators load with their roles (existing)       | `test_load_volumes.py::test_light_novel_credits_have_roles`                        | —     |
| A novelization is its own 著作 (existing)                       | `test_volume_plan.py::test_novelization_is_own_work`                               | —     |
| Two records for the same 体現形 are two copies (existing)       | `test_load_volumes.py::test_same_isbn_is_two_copies`                               | —     |
| A volume with no レーベル is skipped and reported (existing)    | `test_volume_plan.py::test_no_label_is_skipped`                                    | —     |
| A one-sided 別名 link loads once (existing)                     | `test_people.py::test_one_sided_link_loads_once_and_rerun_adds_nothing`            | —     |
| A circle without members loads (existing)                       | `test_circles.py::test_circle_without_members_loads_alone`                         | —     |
| A member circle without a reading is skipped (existing)         | `test_circles.py::test_skipped_circle_loads_no_membership`                         | —     |

### platform/api-access

| Scenario                                         | Test                                                        | Task |
| ------------------------------------------------ | ----------------------------------------------------------- | ---- |
| The owner looks up a doujinshi                   | 216: aal2 lookup shows owned                                | 6    |
| The owner adds a wanted doujinshi                | 216: aal2 inserts 同人誌, link, want copy; on wanted list   | 6    |
| The owner clears an unchecked designation        | 216: aal2 deletes mark                                      | 6    |
| The owner cannot change the fixed vocabularies   | 216: aal2 delete 成人指定 / stand_in_circle `42501`         | 6    |
| The discovery worker cannot read doujinshi       | 216: discovery_worker select / lookup `42501`               | 6    |
| A password-only session cannot look up doujinshi | 216: aal1 `require_second_factor` `42501`; smoke check aal1 | 6,14 |
