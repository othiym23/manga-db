# Design: naming-rule-followups

## Intent

Close the four gaps the `apply-naming-rule` final review left in the ADR-008
naming rule (#35–#38) before the deploy change, so that the check covers every
name PostgREST exposes and cannot pass by checking nothing. The scope was
approved at Gate 1 (2026-12-06).

## Decisions

1. **Input arguments get a kind of their own, `function argument`.**
   `identifiers.sql` lists `function.argument` for every named argument whose
   mode is input: `i`, or `v` (variadic, which is also an input). Because
   `proargmodes` is NULL when every argument is an input, the query reads a NULL
   mode as `i`. Unnamed arguments (empty `proargnames` entries, or a NULL
   `proargnames`) are skipped. Result columns (`o`, `t`, `b`) stay
   `function column`. An INOUT (`b`) argument is listed once, as a column.
   Today's input arguments (`target`, `isbn`, `raw`, `体現形_id`) all comply, so
   the live schema stays clean.
2. **`naming_check.py` raises the empty-input failure, not `test.sh`.** When
   stdin holds no `kind<TAB>name` line, it prints
   `naming: the catalog listed no identifiers` and exits 1. Python is where the
   unit tests are, and a shell line count would miss input that holds only blank
   or malformed lines.
3. **One migration, `<timestamp>_naming_rule_followups.sql`:**
   - `ALTER TABLE 付与 RENAME CONSTRAINT 付与_import_provenance_check TO 付与_出典_check`.
     No comment names the constraint, so none is re-issued.
   - `CREATE OR REPLACE VIEW content_coverage`, copied from the current
     definition in `manga.sql`, with the `owned` CTE's alias renamed to
     `種別_統制語_id` (two places). Its output columns don't change, so
     `CREATE OR REPLACE` works, the dependent views stay, and the view's comment
     and `security_invoker` setting are kept (both are re-stated to be safe).
4. **Tests:**
   - pytest unit tests: `test_input_argument_kind_checked` (mixed and unsourced
     argument names) and `test_empty_input_fails` (CLI `main` with empty stdin
     returns 1 and prints the line).
   - pytest db test: `test_naming_check_lists_every_kind` gains a function
     `things_arg(x_シリーズ integer)` with all-input arguments (so the modes are
     NULL), asserting
     `naming: function argument things_arg.x_シリーズ: mixes English and Japanese`.
   - New pgTAP `120_naming_rule_followups.test.sql`:
     - `付与_出典_check` exists on 付与, and no constraint is named
       `付与_import_provenance_check`.
     - A 取込 付与 without 出典 is still rejected (SQLSTATE 23514) under the new
       name.
     - `pg_get_viewdef('content_coverage')` no longer contains
       `contents_type_統制語_id`.
5. **ADR-008 gets an amendment line** adding function arguments to its list of
   identifier kinds (owner decision 2026-12-06, #37).

## Approaches considered

- **Empty-input check in `test.sh`** (`[[ -s ]]` on the catalog output). It's
  simpler, but it can't be unit-tested, and it would pass a file of blank lines.
  Rejected for decision 2.
- **Listing every argument as `function column`.** This needs fewer changes, but
  the failure message would call an input a column. Rejected for decision 1.
- **Renaming the constraint to `付与_check`**, the name PostgreSQL would give an
  unnamed table CHECK. 付与 already has `付与_target_check`, and the bare name
  says nothing. The proposal's `付与_出典_check` stands.

## Left to the builder

The migration's timestamp, the test file's assertion count, and how each test is
worded.

## Scenario → test map

| Scenario                                 | Test                                                                       |
| ---------------------------------------- | -------------------------------------------------------------------------- |
| Mixed name fails                         | existing `test_mixed_name_fails`, `test_naming_check_fails_on_mixed_table` |
| Unsourced Japanese word fails            | existing `test_unsourced_japanese_word_fails`                              |
| Conventional names pass                  | existing `test_conventional_names_pass`                                    |
| Controlled-vocabulary code inside a name | existing `test_controlled_vocabulary_code_passes`                          |
| Mixed input-argument name fails          | `test_naming_check_lists_every_kind`, `test_input_argument_kind_checked`   |
| Nothing to check fails                   | `test_empty_input_fails`                                                   |
