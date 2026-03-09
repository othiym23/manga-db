# CLAUDE.md

## Project overview

This is a manga collection management database, migrating from Airtable to self-hosted Supabase (PostgreSQL). The owner collects Japanese manga (primarily yuri, josei, and seinen demographics), digital manga, light novels, magazine issues, and doujinshi. The database tracks ~100 actively followed series, ~1500 physical volumes, ~1000 digital volumes, ~40 books, and a few hundred magazine issues.

## Technology stack

- **Database:** PostgreSQL 17, self-hosted via Supabase in Docker (OrbStack on macOS)
- **Migration tooling:** Python (uv-managed), pyairtable, dlt, aiohttp
- **SQL formatting:** sqlfluff with `sqlfluff format` via conform.nvim
- **VCS:** jj (uses .gitignore for tracking)
- **Editor:** Neovim (LazyVim) with basedpyright LSP

## SQL conventions

- **Dialect:** PostgreSQL. This schema will never be made database-neutral.
- **Formatting:** sqlfluff format with config in `.sqlfluff`. Keywords UPPER, identifiers lower, types lower, 4-space indent, trailing commas.
- **String types:** Always use `text`. Never use `varchar(n)` — Postgres has no performance difference, and `text` avoids arbitrary length limits. Never use `char(n)` — it pads with spaces and causes comparison bugs. Use `text` with regex CHECK constraints for length/format validation.
- **Timestamps:** Always `timestamptz`, never `timestamp`. Postgres stores both as UTC, but `timestamptz` handles timezone conversion on I/O.
- **Currency:** Use `numeric(10, 0)` for JPY (no fractional yen) and `numeric(10, 2)` for USD. Never use the `money` type. Use ISO 4217 codes (JPY, USD) if a currency discriminator is needed.
- **Audit columns:** Every entity table gets `created_at timestamptz NOT NULL DEFAULT now()` and `modified_at timestamptz NOT NULL DEFAULT now()` with a `BEFORE UPDATE` trigger calling `update_modified_at()`.
- **Identifiers:** Japanese column names (e.g. `名前`, `名前カナ`, `書籍jan`) are acceptable and used where the Japanese term is the natural domain term. Use snake_case for English identifiers.
- **Kana readings:** Creator name readings are stored in katakana (not hiragana), conforming to Japanese bibliographic database conventions (NDL, JPRO, openBD). Validated with CHECK constraint: `~ '^[\u30A0-\u30FF\u30FC\u30FB\s]+$'`.
- **ISBNs/EANs:** Store as `text` with regex CHECK, not `char(13)`. ISBN-10 should be converted to ISBN-13 on ingest by prepending 978 and recalculating the check digit — store only the 13-digit form.
- **Booleans:** Use `boolean NOT NULL DEFAULT false` for flags, not nullable booleans.
- **Notes columns:** `text`, nullable, no constraints. Notes are the escape valve for edge cases.

## Schema design principles

- **Surrogate keys:** Use `serial PRIMARY KEY` on any table with a composite natural key or where the natural key might change. Skip surrogates on reference/lookup tables with stable, human-meaningful natural keys (e.g. `roles`, `events`, `stores`).
- **Natural keys:** When a surrogate key is used, add a `UNIQUE` constraint on the natural key (e.g. `UNIQUE (series_id, edition_type, volume_number)` on volumes).
- **Enums vs. lookup tables:** Use `CREATE TYPE ... AS ENUM` for stable vocabularies unlikely to change (edition_type, language, story_type). Use lookup tables for values that may evolve or need additional attributes (roles, shipping methods).
- **Foreign keys:** Use inline `REFERENCES` for simple single-column FKs. Use block `FOREIGN KEY` syntax when `ON DELETE` behavior is needed or for composite FKs. Use `ON DELETE RESTRICT` by default — this database should never cascade deletes.
- **NULL FK columns on join tables:** All FK columns in join tables should be `NOT NULL`.
- **Small blobs:** Imprint logotypes (12-40KB PNGs) are stored as `bytea` with a `logotype_mime text` column. Cover images go in Supabase Storage with a `cover_image_path text` reference.
- **Arrays:** Use `text[]` for flat, attribute-less lists where the items have no structure of their own (pseudonyms, circle names, nicknames). If list items need attributes or individual querying, normalize into a separate table.

## DDL validation

There is no offline SQL validator that catches cross-statement reference errors. Validate DDL by running against a throwaway Postgres container:

```bash
# Terminal 1
docker run --rm --name pgtest -e POSTGRES_PASSWORD=test postgres:17

# Terminal 2
docker exec -i pgtest psql -U postgres -f /dev/stdin < sql/schema.sql
```

Note: use `-i` (not `-it`) when redirecting stdin.

## Scale context

This is a small personal database. ~3000 total items, ~500 creators, ~100 series, ~50 publishers, ~30 imprints. Everything fits in Postgres shared buffers. Do not over-optimize — sequential scans are instant at this scale. Add indexes only on FK columns (for join performance) and defer any further indexing until a specific query demonstrates a need.

## File structure

- `sql/schema.sql` — DDL for the full schema, wrapped in a transaction (BEGIN/COMMIT)
- `scripts/` — Python utility scripts for migration and data extraction
- `.env` — Airtable credentials (not checked in)
- `docs/` — Architecture decision records and migration planning documents
