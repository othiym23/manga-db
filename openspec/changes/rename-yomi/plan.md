# rename-yomi Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans
> to implement this plan task-by-task.

**Goal:** Rename the column ヨミ to 読み on シリーズ, 著作 and 表現形.

**Architecture:** One migration and one pgTAP file. Also a test-fixture update
and glossary rows.

**Tech Stack:** PostgreSQL 17, pgTAP, mise, jj.

**Spec:** `openspec/changes/rename-yomi/proposal.md`, `design.md` (no spec
delta).

## Global Constraints

- The target is unquoted `読み`. The migration is
  `20261206001300_rename_yomi.sql`.
- `grep -c u30A0 manga.sql CLAUDE.md` stays 1 and 1. Format every Markdown file.

## Review Focus

1. **Existing rows keep their readings:** a rename keeps the data, and so does
   the domain type. → `col_type_is` in Task 1.
2. **Order:** the suite passes under `mise run db:test -- --reverse`. → Task 1,
   Step 5.

---

### Task 1: Rename ヨミ to 読み

**Files:**

- Create: `supabase/migrations/20261206001300_rename_yomi.sql`
- Create: `supabase/tests/130_rename_yomi.test.sql`
- Modify: `supabase/tests/010_collection_model.test.sql` (lines 74 and 88),
  `docs/domain/glossary.md`, `manga.sql` (via `db:dump`)

- [ ] **Step 1:** Write `130_rename_yomi.test.sql`, `plan(9)`. For each of
      シリーズ, 著作 and 表現形: `hasnt_column(t, 'ヨミ')`,
      `has_column(t, '読み')` and `col_type_is(t, '読み', 'katakana_text')`.
      Change the 010 INSERTs to `読み`.
- [ ] **Step 2: Run** `mise run db:test`. Expected: 130 and 010 fail (no
      column 読み).
- [ ] **Step 3:** Write the migration (three `RENAME COLUMN`s, with a header
      comment citing #26 and ADR-008). Update the glossary rows as in the
      design. Run `mise run db:dump`.
- [ ] **Step 4: Run** `mise run db:test`, `uv run --locked pytest -q`,
      `mise run check` and `grep -c u30A0 manga.sql CLAUDE.md`. Expected: pass,
      no `naming:` lines; 1 and 1.
- [ ] **Step 5: Run** `mise run db:test -- --reverse`. Expected: pass.
- [ ] **Step 6: Commit.**
      `jj describe -m "feat(db): rename ヨミ to 読み (NCR2018/NDL)"`, then
      `jj new`.
