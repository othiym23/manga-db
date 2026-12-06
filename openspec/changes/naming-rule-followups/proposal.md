# Proposal: naming-rule-followups

## Why

The final review of `apply-naming-rule` (#40) left four gaps in the ADR-008
naming rule and its check. The owner asked for them to be fixed as soon as #40
landed:

- **#36:** the check passes when the catalog query returns no rows, so a broken
  `scripts/db/identifiers.sql` would quietly check nothing.
- **#37:** function input-argument names are not checked. PostgREST shows them
  to RPC callers (`duplicate_content(体現形_id)`, `isbn_lookup(isbn)`). The
  owner decided on 2026-12-06 that the check covers them. All current ones
  already comply.
- **#38:** the constraint `付与_import_provenance_check` mixes languages, and
  its descriptor `import_provenance` is not a column name, so the rule's
  exemption for PostgreSQL naming patterns does not cover it.
- **#35:** the `content_coverage` view still aliases a column as
  `contents_type_統制語_id` inside its text. The column itself is now
  `種別_統制語_id`.

Nothing is deployed yet, so each rename costs one migration step.

## What Changes

- **The naming check covers function input arguments** of every mode, including
  functions whose arguments are all inputs. Unnamed arguments are skipped.
- **The naming check fails when it is given no identifiers,** with a message
  that says the catalog listed nothing.
- **A migration renames `付与_import_provenance_check` to `付与_出典_check`.**
  This follows PostgreSQL's `<table>_<column>_check` pattern: the constraint
  requires a 出典 (and a `retrieved_on`) on every 取込 assignment. The migration
  also recreates `content_coverage` with the alias `種別_統制語_id`, and
  re-issues any comment either rename makes untrue.

## Non-goals

- Checking constraint, index, trigger or sequence names in the naming check. The
  rule exempts their patterns. #38 is pinned by a pgTAP test instead.
- Checking internal view aliases or CTE names. They are not part of the API. #35
  is a one-off clean-up.
- Renaming policy, role or schema names.
- Any glossary change. 出典 and 取込 already have sourced rows.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tooling/schema-tests`: the "Identifier naming rule" requirement adds function
  arguments to the kinds of identifier it covers, and requires the check to fail
  when it lists no identifiers.

## Japanese identifiers

| Identifier        | Glossary rows                                                               |
| ----------------- | --------------------------------------------------------------------------- |
| `付与_出典_check` | 付与 (NDL guidelines) and 出典 (NCR2018), both verified; `_check` is exempt |
| `種別_統制語_id`  | already in the schema since `apply-naming-rule`                             |

## Impact

- `scripts/db/identifiers.sql`, `scripts/db/naming_check.py`, and their tests
  (`tests/tooling/test_naming_check.py`, `tests/tooling/test_db_tasks.py`).
- A new migration in `supabase/migrations/`, a pgTAP test file, and a
  regenerated `manga.sql`.
- ADR-008: the list of identifier kinds gains function arguments, as an
  amendment.
- Relies on ADR-008 (naming rule), ADR-005 (migrations and snapshot) and
  `docs/domain/glossary.md`.
- Issues: #35, #36, #37, #38.
