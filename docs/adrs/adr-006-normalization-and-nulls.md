# ADR-006: Normalization target and the use of nulls

**Status:** Accepted **Date:** 2026-12-05 **Change:**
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
   `id`, or a `NULLS NOT DISTINCT` unique constraint that includes at least one
   NOT NULL column other than the surrogate (for example an exactly-one pair
   plus a NOT NULL column). Bibliographic entities use
   NCR2018's 典拠形アクセス・ポイント (authorized access point), which is made
   unique with qualifiers; copies use a copy number. Each table declares its
   non-key functional dependencies in `COMMENT ON TABLE` as `FD: a, b -> c`
   lines. The test suite checks that every surrogate-keyed table has a natural
   key and that every declared determinant is a superkey. A table with no honest
   natural key is listed in the test's exemption list with its reason, approved
   by the owner. Where a key includes a time, it is a `timestamptz` to the
   precision the source records (for example `購入.purchased_at`, the time on
   the receipt), not a date; a loader whose source has dates only may offset
   times by one minute per collision, to be corrected later (owner decision
   2026-12-05).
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

6. **Derived values are computed, not stored (2026-12-05).** A value that
   follows from other columns of the same row is a function over the row type
   (for example `chapter_range(内容細目)`), which SQL reads as `e.chapter_range`
   and PostgREST exposes as a computed field. Generated columns are not used for
   derived values.
7. **Exemptions (2026-12-05, owner-approved).** The natural-key check and the
   dependency check each have an exemption list in
   `supabase/tests/000_harness.test.sql`, one row per exemption with its reason,
   printed on every run; an exemption that no longer applies fails the run. The
   approved ones:
   - `doujinshi` has no natural key until the post-trip doujinshi change, which
     must define one, most likely from some subset of title, circle, venue of
     sale and associated 著作.
   - `stories` has no natural key until the post-trip magazine-contents (掲載)
     change, which must define one; extras per 巻 are recorded in 内容細目
     meanwhile.
   - `統制語 vocabulary_id -> role` is the role copy described under
     Consequences.
   - `関連 著作_id, 表現形_id, 体現形_id -> level`,
     `section_統制語 統制語_id -> role` (its CHECK keeps contents types out),
     `内容細目.contents_type_role` and `story_creator.level` (both generated
     constants) are composite-FK discriminator columns, as `統制語.role`: owner
     decisions 2026-12-05, declarative constraints over triggers.
     `contents_type_role` and `story_creator.level` have no `FD:` line, because
     the harness cannot express an empty determinant; their column comments cite
     this section.
   - `currency` on the tables that hold a 購入's receipt amounts
     (`purchase_line`, `purchase_tax` and `purchase_tax_base`, from
     `receipt-details`) repeats its 購入's receipt `currency`, so that a
     composite foreign key to `購入 (id, currency)` (through `purchase_tax`, for
     the base) keeps them equal and a CHECK can require whole yen when it is
     `jpy`: owner decision 2026-12-16 (`receipt-details`). Their `FD:` line is
     `購入_id -> currency`. `purchase_line_discount` carries it from its line
     the same way, by `(purchase_line_id, currency)` to
     `purchase_line (id, currency)`, with the `FD:` line
     `purchase_line_id -> currency` (`receipt-details` design D19). The 購入's
     settled currency, and a discount program fee's currency, are their own
     columns, not discriminators: nothing else is in them.
   - Decomposing these tables instead remains an option for the post-trip rework
     (rule 5).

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

- **SchemaCrawler for schema linting.** Its lints overlap the pgTAP catalog
  checks this ADR adds, and it would bring a Java runtime into the dev tooling
  for little added value (owner's research, 2026-12-05). The natural-key
  assertion's shape comes from the owner's own discussion of BCNF and
  surrogate-key hygiene.
- **Stored generated columns for derived values.** Postgres keeps them
  consistent, but each is still a dependency on non-key columns, so it would
  need an exemption under a BCNF target.

## Consequences

- There are more tables and more joins. Views (`紙単行本`, `purchase_list`, …)
  hide them from the PWA.
- Triggers carry some invariants, so pgTAP tests must exercise every trigger
  path, including updates.
- ADR-001 §4 (the exactly-one foreign key pattern) and CLAUDE.md's notes-column
  rule are marked for revision by the post-trip change.
- Exceptions to rule 3's "triggers rather than composite foreign keys":
  `統制語.role` repeats its vocabulary's role so that a composite foreign key
  can restrict a column to terms of one role (contents types). The design chose
  this at Gate 2; the copy is kept consistent by the foreign key itself. §7
  lists more discriminator columns under the same pattern, owner-approved:
  `関連.level`, `内容細目.contents_type_role`, `story_creator.level`,
  `section_統制語.role`, and the purchase lines' `currency` (2026-12-16). Two of
  them (`contents_type_role` and `story_creator.level`) are generated constants,
  an exception to rule 6 too.
