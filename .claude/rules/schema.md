---
paths:
  - "supabase/**"
  - "manga.sql"
  - "scripts/**/*.py"
  - "openspec/changes/**"
---

# Schema, SQL and loader conventions

Moved from CLAUDE.md on 2026-12-06. Full rationale is in ADR-001, ADR-005 to
ADR-008.

## SQL conventions

How the schema is built and changed is in ADR-005 (migrations, generated
snapshot); its normal form in ADR-006; transactions in ADR-007.

- **Dialect:** PostgreSQL only. The schema will never be database-neutral.
- **Formatting:** sqlfluff (`mise run check:sql`). Keywords UPPER, identifiers
  and types lower, 4-space indent, trailing commas.
- **Normal form (ADR-006):** target BCNF. Every surrogate-keyed table also has a
  natural key (non-partial UNIQUE on NOT NULL columns other than the surrogate,
  or a `NULLS NOT DISTINCT` unique constraint that includes at least one NOT
  NULL column other than the surrogate); non-key dependencies are declared as
  `FD:` lines in `COMMENT ON TABLE`. A missing relationship is a row in a side
  table, never a NULL. Derived values are functions over the row type, not
  stored generated columns; the exceptions are the composite-FK discriminator
  columns listed in ADR-006 §7. `db:test` enforces keys and `FD:` lines;
  exemptions need the owner.
- **Parallel changes' migrations:** when several branches add migrations at
  once, each migration must still sort after everything on main when its PR
  merges: before merging, rename its timestamp if another branch's later-named
  migration merged first. The Supabase CLI applies an out-of-order version only
  with `supabase db push --include-all`, and a migration already deployed is
  never renamed.
- **Transactions (ADR-007):** every writing role defaults to SERIALIZABLE;
  clients retry on SQLSTATE `40001`.
- **Japanese identifiers (ADR-008):** each Japanese word needs a sourced
  `docs/domain/glossary.md` row: a standard (NCR2018 first for the taxonomy of
  published materials), then a trade standard (JPRO/JPO), then attested usage
  (dictionary, publisher or store); with none, the name stays English. Never
  invent a term. A name is all English (snake_case) or all Japanese, apart from
  `_id`/`_fk`, PostgreSQL's constraint and index names, and codes such as ISBN
  and JAN. `db:test` checks both.
- **Strings:** always `text`. Never `varchar(n)` or `char(n)`. Validate length
  and format with regex CHECK constraints.
- **Timestamps:** always `timestamptz`.
- **Currency:** money amounts are `numeric(10, 2)` beside a `currency` enum
  (`jpy`, `usd`): a receipt's amounts in the receipt's currency, and its settled
  amount in the settled currency. Amounts in the receipt's currency on other
  tables carry it through a composite-FK discriminator (ADR-006 §7), so a CHECK
  can require whole yen. Sums go through views that group by currency. No
  `money` type, no composite types.
- **Audit columns:** every entity table gets `created_at` and `modified_at`
  (`timestamptz NOT NULL DEFAULT now()`), plus a `BEFORE UPDATE` trigger that
  calls `update_modified_at()`.
- **Kana readings:** katakana, not hiragana, following NDL/JPRO/openBD practice.
  This is `katakana_text`, for titles and printed names. A creator's or
  circle's 優先名称の読み uses the domain `name_reading` instead (NDL's four
  character sets, at least one katakana letter, 「, 」 at most once; ADR-009
  §2), so it may hold Latin letters and digits. CHECK
  `~ '^[\u30A0-\u30FF\u30FC\u30FB\s]+$'` (ADR-001 §10). Re-check this regex in
  `manga.sql` and here after every edit (see
  `~/.claude/rules/unicode-escapes.md`).
- **Romaji names:** no CHECK constraint. Validate in the application.
- **ISBNs/EANs:** `text`, checked by `isbn13_is_valid` (13 digits, mod-10 check
  digit) and a 978/979 prefix. A trigger normalizes every ISBN written
  (`isbn_normalize`: full-width, dashes, ISBN-10 to ISBN-13), so only the
  13-digit form is stored.
- **Booleans:** `boolean NOT NULL DEFAULT false`.
- **Notes columns:** nullable `text`, unconstrained. Notes are the escape valve
  for edge cases.

## Schema design principles

Full rationale is in `docs/adrs/adr-001-manga-database-schema.md`.

- NCR2018 hierarchy: 著作 → 表現形 → 巻 → 体現形 → 個別資料 (§1, ADR-008).
- 同人誌 (doujinshi) are a separate entity. 個別資料 uses an exclusive FK,
  `CHECK (num_nonnulls(体現形_id, 同人誌_id) = 1)` (§4).
- Magazines are 著作 whose 巻 have `edition_type = '雑誌'`. Their metadata goes
  in `magazine_details` (§14, §16).
- Use a `serial` surrogate PK where the natural key is composite or could
  change, plus a `UNIQUE` constraint on the natural key. Lookup tables with
  stable natural keys get no surrogate.
- Use enums for stable vocabularies and lookup tables for evolving ones.
- Every FK is `ON DELETE RESTRICT`. Use inline `REFERENCES` for simple FKs and
  block `FOREIGN KEY` for composite FKs. Join-table FK columns are `NOT NULL`.
- Images go in Supabase Storage, referenced by an `image_path` column with an
  `image_mime` column: covers (書影, `同人誌_書影`) and シリーズ and 出版社
  marks (結合商標). No `bytea`: marks are spine photos up to 1 MB, which the PWA
  caches better as plain HTTP resources.
- Use `text[]` for flat, attribute-less lists. Normalize into a table once items
  need attributes.
- Publisher relationships are a graph, stored in an edge table (§8).

## Migration tooling

Pipeline: extract via the Airtable API, transform dicts in memory with pure
functions, then insert in dependency order, recording Airtable record ID → new
PK in the ledger (`ingest.load_source`; read it with `ledger.target_keys`). Run
one step with `mise run load -- --only 出版社`. Airtable attachment URLs expire
after about 2 hours, so attachments are downloaded within the run that fetched
the records, one at a time.

The `ingest` schema is the load ledger only (`load_target`, `load_source`):
never put app data in it. PostgREST exposes only `public`, and no API role has
grants on `ingest`; the loaders run as `postgres`.

## Scale

About 3,000 個別資料, 500 個人, 100 著作, 50 出版社, and 30 シリーズ. Everything
fits in shared buffers. Index FK columns only, and add more indexes only when a
real query needs them.
