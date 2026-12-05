# ADR-006: Normalization target and the use of nulls

**Status:** Proposed **Date:** 2026-12-05 **Change:**
`adopt-ncr2018-collection-model` (interim rule); a post-trip change (full
rework)

## Context

The owner wants the database as close to third normal form (3NF) and Boyce–Codd
normal form (BCNF) as possible, and to avoid nullable columns.

The schema designed in `adopt-ncr2018-collection-model` uses nulls in two ways:

- **A null standing for a missing entity or relationship.** Example: a
  `シリーズ_id` left empty on a 体現形 that has no series printed. A null here
  hides a fact ("no series is printed", or "we don't know yet") that the
  database should state.
- **A null standing for an optional attribute or one end of a polymorphic
  link.** Examples: ISBN, 既刊, readings and notes, and the exactly-one foreign
  key pattern (`CHECK (num_nonnulls(...) = 1)`) used by 関連, 付与,
  内容細目 and 個別資料 (ADR-001 §4).

Removing every null before the 2026-12 trip would roughly double the number of
tables and reopen approved design decisions.

## Decision

1. **Goal (revised 2026-12-05).** The schema's target is Boyce–Codd normal form:
   in every table, every determinant of a functional dependency is a candidate
   key, and no column is nullable. 3NF is the fallback only where a BCNF
   decomposition would lose a functional dependency, so that the dependency
   would span tables and need a trigger; such a table names the dependency in
   its `COMMENT ON TABLE` as a `3NF:` line.
2. **Natural keys (2026-12-05).** A table with a surrogate key (`id`) also has a
   natural key: a non-partial UNIQUE constraint on NOT NULL columns other than
   `id` (or `UNIQUE NULLS NOT DISTINCT` for an exactly-one pair). Bibliographic
   entities use NCR2018's 典拠形アクセス・ポイント (authorized access point),
   which is made unique with qualifiers; copies use a copy number. Each table
   declares its non-key functional dependencies in `COMMENT ON TABLE` as
   `FD: a, b -> c` lines. The test suite checks that every surrogate-keyed table
   has a natural key and that every declared determinant is a superkey. A table
   with no honest natural key is listed in the test's exemption list with its
   reason, approved by the owner.
3. **Interim rule (from now on).** A missing entity or relationship is never
   stored as a null. It is decomposed instead:
   - the relationship moves to its own table keyed by the dependent row (for
     example `体現形_シリーズ`, `体現形_結合商標`); a row asserts the fact, and
     its absence asserts the opposite;
   - "not yet known" is its own fact, in a review table (for example
     `体現形_シリーズ_review`), never a null;
   - rules that span these tables are enforced by triggers rather than by
     composite foreign keys that would repeat a column in a second table.
4. **Tolerated until the rework.** Optional attributes (ISBN, 既刊, readings,
   notes, counts) and the exactly-one foreign key pattern stay nullable for now.
5. **Post-trip rework.** After the trip, a dedicated change reworks every
   remaining nullable column the same way:
   - each optional attribute becomes a side table keyed by its owner;
   - each exactly-one foreign key becomes one link table per target, or a
     supertype, as that change's design decides;
   - CLAUDE.md's rule that notes columns are nullable `text` is replaced.

   Until then, new tables follow rule 2, and should avoid adding to the
   tolerated kinds where an easy decomposition exists.

## Alternatives considered

- **Remove every null now.** This is the right end state, but it doesn't fit the
  trip deadline, and it would reopen the design approved at Gate 2.
- **Accept nulls as idiomatic SQL.** This is common practice, but it lets
  "unknown", "not applicable" and "none" collapse into one value, which the
  owner wants the catalogue to keep apart.
- **Composite foreign keys instead of triggers for cross-table rules.** They are
  declarative, but they repeat a column (for example 出版社) in a second table.
  That breaks BCNF in that table, even though the foreign key keeps the copy
  consistent.

## Consequences

- There are more tables and more joins. Views (`紙単行本`, `purchase_list`, …)
  hide them from the PWA.
- Triggers carry some invariants, so pgTAP tests must exercise every trigger
  path, including updates.
- ADR-001 §4 (the exactly-one foreign key pattern) and CLAUDE.md's notes-column
  rule are marked for revision by the post-trip change.
- One exception to rule 2's "triggers rather than composite foreign keys":
  `統制語.role` repeats its vocabulary's role so that a composite foreign key
  can restrict a column to terms of one role (contents types). The design chose
  this at Gate 2; the copy is kept consistent by the foreign key itself.
