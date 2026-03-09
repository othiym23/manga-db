# CLAUDE.md

## Project overview

This is a manga collection management database, migrating from Airtable to
self-hosted Supabase (PostgreSQL). The owner collects Japanese manga (primarily
yuri, josei, and seinen demographics), digital manga, light novels, magazine
issues, and doujinshi. The database tracks ~100 actively followed series, ~1500
physical volumes, ~1000 digital volumes, ~40 books, and a few hundred magazine
issues.

## Technology stack

- **Database:** PostgreSQL 17, self-hosted via Supabase in Docker (OrbStack on
  macOS). Requires ICU support for natural collation on `volume_number` (text
  field that must sort `25.2` before `25.10`). **TODO:** Verify that the
  Supabase Docker image builds Postgres with `--with-icu`, or build a custom
  container that does.
- **Migration tooling:** Python (uv-managed), pyairtable, dlt, aiohttp
- **SQL formatting:** sqlfluff with `sqlfluff format` via conform.nvim
- **VCS:** jj (uses .gitignore for tracking)
- **Editor:** Neovim (LazyVim) with basedpyright LSP

## SQL conventions

- **Dialect:** PostgreSQL. This schema will never be made database-neutral.
- **Formatting:** sqlfluff format with config in `.sqlfluff`. Keywords UPPER,
  identifiers lower, types lower, 4-space indent, trailing commas.
- **Markdown formatting:** All Markdown files must be run through
  `npx prettier --write` (using project `.prettierrc`) before being considered
  complete.
- **String types:** Always use `text`. Never use `varchar(n)` — Postgres has no
  performance difference, and `text` avoids arbitrary length limits. Never use
  `char(n)` — it pads with spaces and causes comparison bugs. Use `text` with
  regex CHECK constraints for length/format validation.
- **Timestamps:** Always `timestamptz`, never `timestamp`. Postgres stores both
  as UTC, but `timestamptz` handles timezone conversion on I/O.
- **Currency:** Use `numeric(10, 0)` for JPY (no fractional yen) and
  `numeric(10, 2)` for USD. Never use the `money` type. Do not use a "currency
  value + currency code" pattern — use separate `_jpy` and `_usd` suffixed
  columns instead.
- **Audit columns:** Every entity table gets
  `created_at timestamptz NOT NULL DEFAULT now()` and
  `modified_at timestamptz NOT NULL DEFAULT now()` with a `BEFORE UPDATE`
  trigger calling `update_modified_at()`.
- **Identifiers:** Japanese column names (e.g. `名前`, `名前カナ`, `書籍jan`)
  are acceptable and used where the Japanese term is the natural domain term.
  Use snake_case for English identifiers.
- **Kana readings:** Creator name readings are stored in katakana (not
  hiragana), conforming to Japanese bibliographic database conventions (NDL,
  JPRO, openBD). Validated with CHECK constraint:
  `~ '^[\u30A0-\u30FF\u30FC\u30FB\s]+$'`.
- **Romaji names:** `namae_romaji` has no CHECK constraint. Romaji pen names
  can contain macrons (Ōkubo), hyphens, apostrophes, punctuation (Oh!great),
  and other characters too varied to capture in a regex. Validation that romaji
  names are actually romaji should happen at the application level, closer to
  where the user can deal with rejections effectively.
- **ISBNs/EANs:** Store as `text` with regex CHECK, not `char(13)`. ISBN-10
  should be converted to ISBN-13 on ingest by prepending 978 and recalculating
  the check digit — store only the 13-digit form.
- **Booleans:** Use `boolean NOT NULL DEFAULT false` for flags, not nullable
  booleans.
- **Notes columns:** `text`, nullable, no constraints. Notes are the escape
  valve for edge cases.

## Schema design principles

- **FRBR-inspired hierarchy:** Series → Volumes → Releases → Items, from
  abstract to concrete. See ADR-001 §1.
- **Doujinshi are separate entities.** They have their own `doujinshi` table
  rather than being modeled as volumes, because they lack ISBNs/imprints and are
  associated with events and circles instead of publishers. The `items` table
  uses an exclusive-FK pattern
  (`CHECK (num_nonnulls(release_id, doujinshi_id) = 1)`) to link an item to
  either a commercial release or a doujinshi.
- **Magazines are series.** Periodicals (Comic Yuri Hime, Kirara, etc.) are
  modeled as series whose volumes have `edition_type = 'magazine'`.
  Magazine-specific metadata (demographic, schedule) goes in a
  `magazine_details` table.
- **Surrogate keys:** Use `serial PRIMARY KEY` on any table with a composite
  natural key or where the natural key might change. Skip surrogates on
  reference/lookup tables with stable, human-meaningful natural keys (e.g.
  `roles`, `events`).
- **Natural keys:** When a surrogate key is used, add a `UNIQUE` constraint on
  the natural key (e.g. `UNIQUE (series_id, edition_type, volume_number)` on
  volumes).
- **Enums vs. lookup tables:** Use `CREATE TYPE ... AS ENUM` for stable
  vocabularies unlikely to change (edition_type, language, story_type,
  territory). Use lookup tables for values that may evolve or need additional
  attributes (roles, shipping methods).
- **Foreign keys:** Use inline `REFERENCES` for simple single-column FKs. Use
  block `FOREIGN KEY` syntax when `ON DELETE` behavior is needed or for
  composite FKs. Always use `ON DELETE RESTRICT` — deletes must never cascade,
  and broken FK associations are never acceptable. Every FK should have an
  explicit `ON DELETE RESTRICT`.
- **NULL FK columns on join tables:** All FK columns in join tables should be
  `NOT NULL`.
- **Small blobs:** Imprint logotypes (12-40KB PNGs) are stored as `bytea` with a
  `logotype_mime text` column. Cover images go in Supabase Storage with a
  `cover_image_path text` reference.
- **Arrays:** Use `text[]` for flat, attribute-less lists where the items have
  no structure of their own (pseudonyms, circle names, nicknames). If list items
  need attributes or individual querying, normalize into a separate table.
- **Publisher relationships:** Modeled as a graph (edge table), not a tree. See
  ADR-001 §8.

## DDL validation

There is no offline SQL validator that catches cross-statement reference errors.
**Always test-load the schema into Postgres after any change to `manga.sql`.**
Validate DDL by running against a throwaway Postgres container:

```bash
# Start the container and wait for Postgres to be ready
docker run --rm -d --name pgtest -e POSTGRES_PASSWORD=test postgres:17
sleep 5

# Load the schema
docker exec -i pgtest psql -U postgres -f /dev/stdin < manga.sql

# Clean up
docker stop pgtest
```

The container needs several seconds to initialize before `psql` can connect —
always start it and load the schema as separate commands. Use `-i` (not `-it`)
when redirecting stdin.

## Migration tooling

- **pyairtable** — Airtable API client for extracting records and schema
- **psycopg2** (or psycopg v3) — Postgres driver for loading data
- **aiohttp** — async HTTP client for parallel attachment downloads
- **dlt** — optional, for initial staging load if needed

The migration pipeline is: extract via Airtable API → transform Python dicts in
memory → insert into Postgres in dependency order. Pandas is not used. Airtable
attachment URLs expire after ~2 hours, so attachment downloads must be
parallelized and completed within the same pipeline run as the data extraction.

## Scale context

This is a small personal database. ~3000 total items, ~500 creators, ~100
series, ~50 publishers, ~30 imprints. Everything fits in Postgres shared
buffers. Do not over-optimize — sequential scans are instant at this scale. Add
indexes only on FK columns (for join performance) and defer any further indexing
until a specific query demonstrates a need.

## File structure

- `manga.sql` — DDL for the full schema, wrapped in a transaction (BEGIN/COMMIT)
- `airtable_schema.json` — Exported Airtable schema (14 tables) for migration
  reference
- `scripts/` — Python utility scripts for migration and data extraction
- `.env` — Airtable credentials (not checked in)
- `docs/` — Architecture decision records and migration planning documents
- `docs/adrs/` — ADRs (start with `adr-001-manga-database-schema.md`).
  When an ADR is created or updated, add references to it (e.g.
  `-- (ADR-001 §N)`) in code where it would be helpful context for humans
  or agents reading the schema.
