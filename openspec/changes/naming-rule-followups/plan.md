# naming-rule-followups Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** The ADR-008 naming check covers function input arguments and fails on
empty input. One migration renames `付与_import_provenance_check` and cleans the
`content_coverage` alias.

**Architecture:** Task 1 changes the check (`identifiers.sql`,
`naming_check.py`) and its tests, and amends ADR-008. Task 2 adds migration
`20261206001200_naming_rule_followups.sql` and the pgTAP file
`120_naming_rule_followups.test.sql`. The two tasks share no interface.

**Tech Stack:** PostgreSQL 17 (pgTAP), Python 3.14 (pytest), mise, jj.

**Spec:** `openspec/changes/naming-rule-followups/proposal.md`,
`specs/tooling/schema-tests/spec.md` (delta), `design.md`.

## Global Constraints

- New kind label: `function argument`. Line format:
  `naming: function argument <function>.<argument>: <reason>`.
- Empty-input message, exact text: `naming: the catalog listed no identifiers`.
  Exit 1.
- Input modes are `i`, `v`, and NULL (meaning all arguments are inputs). Unnamed
  arguments are skipped. `o`, `t` and `b` stay `function column`.
- New constraint name: `付与_出典_check`. The old one is
  `付与_import_provenance_check`.
- In `content_coverage`, the alias `contents_type_統制語_id` becomes
  `種別_統制語_id`. Output columns are unchanged, and the view stays
  `security_invoker = true`.
- `RENAME … TO` targets are unquoted. Format every Markdown file
  (`mise run format`). `grep -c u30A0 manga.sql CLAUDE.md` must stay 1 and 1.
- jj only; ask before `jj git push`.

## Review Focus

1. **A function with mixed modes**, `f(a integer, OUT b integer)`: `a` is a
   `function argument` and `b` is a `function column`, each listed once. → Task
   1, the db test's `things_mixed`.
2. **Input of only blank or malformed lines** fails as empty, just like no input
   at all. → Task 1, `test_blank_input_fails`.
3. **Unnamed arguments**, `f(integer)`: no line and no crash. → Task 1, the db
   test's `things_unnamed`.
4. **`content_coverage` keeps its rows and its rights:** the same output
   columns, still `security_invoker`. → Task 2. The 000 harness's
   security_invoker check, plus `results_eq` on the column list.
5. **Order:** the suite passes under `mise run db:test -- --reverse`. → Task 2,
   Step 6.

---

### Task 1: Naming check covers input arguments and rejects empty input

**Files:**

- Modify: `scripts/db/identifiers.sql` (the `function column` branch and a new
  `function argument` branch)
- Modify: `scripts/db/naming_check.py` (`main`)
- Modify: `docs/adrs/adr-008-naming-authority-and-language.md` (rule 5: an
  amendment line)
- Test: `tests/tooling/test_naming_check.py`, `tests/tooling/test_db_tasks.py`

**Interfaces:** Produces the kind `function argument`. Nothing else consumes it.

- [ ] **Step 1: Write the failing tests**

```python
# test_naming_check.py
# Scenario: Nothing to check fails
def test_empty_input_fails(monkeypatch, capsys, tmp_path):
    g = tmp_path / "g.md"; g.write_text(GLOSSARY)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert naming_check.main(["--glossary", str(g)]) == 1
    assert "naming: the catalog listed no identifiers" in capsys.readouterr().out

def test_blank_input_fails(...):  # stdin "\n  \nno-tab-here\n" → same result

def test_input_argument_kind_checked():
    assert problems([("function argument", "f.x_シリーズ")], {"シリーズ"}) == [
        "naming: function argument f.x_シリーズ: mixes English and Japanese"]
```

In `test_db_tasks.py::test_naming_check_lists_every_kind`, add to the migration:
`CREATE FUNCTION things_arg(x_シリーズ integer) RETURNS integer LANGUAGE sql AS 'SELECT 1';`,
`CREATE FUNCTION things_mixed(a_シリーズ integer, OUT b_シリーズ integer) LANGUAGE sql AS 'SELECT 1';`
and
`CREATE FUNCTION things_unnamed(integer) RETURNS integer LANGUAGE sql AS 'SELECT 1';`.
Assert these lines:

- `naming: function argument things_arg.x_シリーズ: mixes English and Japanese`
- `naming: function argument things_mixed.a_シリーズ: …`
- `naming: function column things_mixed.b_シリーズ: …`

Also assert that `things_mixed.b_シリーズ` appears once and `things_unnamed`
appears nowhere.

- [ ] **Step 2: Run.**
      `uv run --locked pytest tests/tooling/test_naming_check.py tests/tooling/test_db_tasks.py -k "empty or blank or argument or every_kind" -q`.
      Expected: 4 FAIL. The empty and blank tests exit 0; the db test lacks the
      `function argument` lines.
- [ ] **Step 3: Implement.**
  - `identifiers.sql`: in the `unnest(proargnames, proargmodes)` branch, emit
    `CASE WHEN coalesce(u.argmode, 'i') IN ('i', 'v') THEN 'function argument' ELSE 'function column' END`
    for every row where `u.argname <> ''`.
  - `naming_check.main`: when `identifiers` is empty after parsing, print the
    empty-input message and return 1.
  - Update the module docstring's list of kinds.
- [ ] **Step 4: Run Step 2's command.** Expected: PASS. Then run
      `mise run db:test`. Expected: no `naming:` lines (today's input arguments
      comply).
- [ ] **Step 5: ADR-008 rule 5.** Add
      `**Amended 2026-12-06 (naming-rule-followups):** function arguments are identifiers too (owner decision, #37).`
      Then run `mise run format` and `mise run check`. Expected: pass.
- [ ] **Step 6: Commit.**
      `jj describe -m "feat(db): naming check covers input arguments and rejects empty input"`,
      then `jj new`.

### Task 2: Migration — constraint rename and content_coverage alias

**Files:**

- Create: `supabase/migrations/20261206001200_naming_rule_followups.sql`
- Create: `supabase/tests/120_naming_rule_followups.test.sql`
- Modify: `manga.sql` (via `mise run db:dump`)

**Interfaces:** none.

- [ ] **Step 1: Write the pgTAP file** (one transaction, `plan(N)`):
  - `is_empty` on `pg_constraint` for
    `conname = '付与_import_provenance_check'`.
  - `isnt_empty` (or `results_eq` with count 1) for `付与_出典_check` on 付与.
  - `throws_ok` inserting a 取込 付与 with no 出典 → `23514`. Seed a vocabulary
    and 統制語 of role 対象利用者, as `test_naming_migration_preserves_rows`
    does.
  - `ok(pg_get_viewdef('content_coverage'::regclass) !~ 'contents_type_統制語_id')`.
  - `results_eq` on `content_coverage`'s `attname` list in `attnum` order. Take
    the expected list from `manga.sql` before the change.
- [ ] **Step 2: Run** `mise run db:test`. Expected: 120 fails on the old
      constraint name and the alias.
- [ ] **Step 3: Write the migration:**
  - `ALTER TABLE 付与 RENAME CONSTRAINT 付与_import_provenance_check TO 付与_出典_check;`
  - `CREATE OR REPLACE VIEW content_coverage WITH (security_invoker = true) AS …`,
    copied from `manga.sql`'s definition with the alias renamed in both places.
  - Re-issue the view's comment, unchanged, from `manga.sql`.
  - A header comment naming #35 and #38.
  - Then run `mise run check:sql`. Expected: pass.
- [ ] **Step 4: Run** `mise run db:dump`, then `mise run db:test`. Expected:
      every file passes, with no `naming:` lines.
- [ ] **Step 5: Run** `uv run --locked pytest -q`, `mise run check` and
      `grep -c u30A0 manga.sql CLAUDE.md`. Expected: pass; 1 and 1.
- [ ] **Step 6: Run** `mise run db:test -- --reverse`. Expected: pass.
- [ ] **Step 7: Commit.**
      `jj describe -m "feat(db): rename 付与_出典_check; content_coverage alias (fixes #35, #38)"`,
      then `jj new`.
