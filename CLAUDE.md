# CLAUDE.md

Last verified: 2026-12-06

## Project overview

**漫画女神** is a manga collection management app (don't romanize or gloss the
name without asking). Its database is being migrated from Airtable to
self-hosted Supabase (PostgreSQL) on euterpe. Architecture and the trip-first
roadmap are in ADR-003. The owner collects Japanese manga (mostly yuri, josei,
and seinen), digital manga, light novels, magazine issues, and doujinshi. It
holds about 100 followed series, 1,500 physical volumes, 1,000 digital volumes,
40 books, and a few hundred magazine issues.

### Goals

1. **Japanese identifiers.** Rename tables and columns to the standard terms
   used in Japanese publishing and bookselling. The terms come from
   `docs/domain/glossary.md`, not from translation.
2. **Finish the Airtable migration.** `airtable_schema.json` was refreshed on
   2026-12-04. Re-export and diff it before writing or rerunning loaders,
   because the owner keeps adding fields.
3. **Industry standards.** Build in the real identifiers, metadata formats, and
   processes: ISBN, 日本図書コード/Cコード, 書籍JAN, 雑誌コード, JPRO/ONIX, NDL.
   The owner is also using this to learn the industry.
4. **Portfolio app.** Bring the Supabase app to a state that can be demoed to
   employers in Japanese publishing.

**Audience and language.** Prose in specs, ADRs, and docs is English, with
standard Japanese industry terms used inline (defined in the glossary). The app
UI is Japanese-first, with English available.

## Workflow (read `docs/workflow.md` before starting work)

This project uses **OpenSpec** for _what_, **superpowers** for _how_, **ADRs**
for durable decisions, and **`docs/domain/`** for industry knowledge.

- Schema, migration, ingestion, or app changes start with `/opsx:propose`.
  Domain research, ADR edits, and doc fixes don't need a change.
- Lifecycle: propose → **gate** → brainstorm `design.md` → **gate** → `plan.md`
  → **gate** → TDD implementation → verify → **gate** → archive. Stop at every
  gate for owner review.
- superpowers designs and plans go **in the OpenSpec change folder**
  (`openspec/changes/<id>/design.md`, `plan.md`), never in `docs/superpowers/`.
- Spec deltas are the authority. When a plan and a spec disagree, fix the plan
  or reopen the proposal.
- Completion requires a scenario → test mapping for every `#### Scenario:` in
  the change's spec deltas.
- Pending work, follow-ups and owner questions go in **GitHub issues**, never in
  TODO or follow-up files in the repo.

## Version control: jj (colocated)

Use `jj` for every write operation. Never run `git commit`, `checkout`,
`rebase`, `stash`, or `worktree`. Isolate implementation work with
`jj workspace add ../manga-db-workspaces/<change-id> -r main`, not git
worktrees. Always ask before running `jj git push` or moving `main` by hand.
Once the owner has asked for a PR (or said to merge), squash-merge it with
`gh pr merge --squash` as soon as its CI passes; don't ask again. The full
procedure is in `docs/workflow.md`.

## Technology stack

- **Database:** PostgreSQL 17, self-hosted via Supabase in Docker: deployed on
  euterpe (see Deployment), and run locally under OrbStack for tests. The image
  `supabase/postgres:17.12.0.006` has ICU, which the `natural_sort` collation
  on 巻次 needs (text that must sort `25.2` before `25.10`; verified 2026-12-05,
  issue #1).
- **Migration tooling:** Python 3.14 (uv), pyairtable, psycopg 3. No pandas.
- **Tool versions:** mise (`mise.toml`), plus the uv lockfile for Python tools
  (ruff, pytest, sqlfluff). OpenSpec CLI runs as `mise exec -- openspec …`.
- **Testing:** pgTAP for the schema (`mise run db:test`), pytest for Python
  (`uv run --locked pytest`).
- **Formatting:** sqlfluff (`.sqlfluff`, run by `mise run check:sql`) for SQL,
  ruff for Python, and `mise run format` (prettier, `.prettierrc`) for **every**
  Markdown file before it is considered done.
- **Editor:** Neovim (LazyVim) with basedpyright.

## Commands

Tasks live in `mise.toml`; `mise tasks` lists them. Tools are pinned there, so
run everything through `mise run`.

```bash
mise run format                      # prettier (Markdown) and ruff, in place
mise run check                       # format, lint, OpenSpec, ruff and sqlfluff checks
mise run check:md-lint -- <file>.md  # one check on given files (also check:md-format, check:sql)
mise run anki                        # build the glossary Anki deck
mise run db:test                     # migrations + pgTAP + snapshot check (Docker)
mise run db:dump                     # regenerate manga.sql from the migrations
uv run python scripts/<script>.py    # run a migration script
mise exec -- openspec list           # active changes
mise run deploy:sync                 # copy deploy/ to euterpe (never .env)
mise run deploy:tunnel               # 127.0.0.1:15432 -> euterpe's Postgres
mise run deploy:migrate              # apply new migrations (MIGRATE_DSN)
mise run deploy:smoke                # live checks against the deployed API
mise run deploy:storage-check        # missing and orphaned Storage objects
```

`check:specs` runs `openspec validate --all --strict`. `check:sql` lints
`supabase/migrations/` through `scripts/sqlfluff_ja.py`, which widens sqlfluff's
postgres dialect to the Japanese names Postgres accepts (plain `sqlfluff` skips
most of each file as unparsable).

**Schema tests.** `mise run db:test` starts a throwaway `supabase/postgres`
container, applies `supabase/migrations/*.sql`, runs the pgTAP files in
`supabase/tests/` through psql, and fails if `manga.sql` is stale. Flags:
`--reverse`, `--migrations DIR`, `--tests DIR`, `--snapshot FILE`. Run it after
any schema change. `mise run db:dump` regenerates `manga.sql` (never edit it by
hand; ADR-005). Docker runs via OrbStack (`orb start`).

## Deployment

The stack runs on euterpe as compose project `manga-megami`, reachable only on
the tailnet at `https://manga-megami.<tailnet>.ts.net` (ADR-003, amended). The
procedure, Studio access and recovery are in `deploy/README.md`.

- Root steps on euterpe are the owner's (docker needs sudo). Never read or print
  euterpe's `.env` or a DSN with a password; pass secrets through `op` and
  environment variables.
- Schema changes reach euterpe only through `deploy:migrate` over
  `deploy:tunnel`, which records versions in the Supabase CLI's history table
  (so `supabase db push` stays possible). A deployed migration is never edited.
- `deploy/envoy/` is generated by `scripts/deploy/trim_envoy.py`; don't edit it.
- `uv run --locked pytest -m stack tests/deploy/test_stack.py` brings the whole
  stack up locally (minutes); run it after changing `deploy/`.

## File structure

- `supabase/migrations/`: the schema's source of truth (ADR-005), one file per
  change step, named `<timestamp>_<name>.sql` and applied in name order. A
  schema change is a new migration; never edit one that has been deployed.
- `supabase/tests/`: pgTAP files, `NNN_<capability>.test.sql`, each one
  transaction (`BEGIN;` … `ROLLBACK;`). `000_harness.test.sql` holds the
  schema-wide checks (RESTRICT, security_invoker views, natural keys, `FD:`
  lines) and their owner-approved exemption lists.
- `manga.sql`: generated snapshot of the schema (`mise run db:dump`), checked by
  `db:test`. Do not edit.
- `data/` (gitignored): Airtable dumps and `id-maps/`.
- `openspec/specs/`: change **only** through `/opsx:archive`.
- `docs/plans/`, `docs/archived/`: pre-workflow reference. Don't add to them.
- `.claude/skills/openspec-*`, `.claude/commands/opsx/`: generated by
  `openspec init`/`openspec update`. **Do not hand-edit.**
- `.env`: Airtable credentials. Never read, print, or commit it.

## ADR references in code

When an ADR is created or updated, cite it where it helps a reader understand a
non-obvious construct, as `COMMENT ON … IS '… (ADR-NNN §N)'` (ADR-005 §3):
comments survive into `manga.sql` and PostgREST. `--` comments are for notes
local to one migration.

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
- **Currency:** `numeric(10, 0)` for JPY and `numeric(10, 2)` for USD, as
  separate `_jpy`/`_usd` columns. No `money` type, and no value + currency-code
  pairs.
- **Audit columns:** every entity table gets `created_at` and `modified_at`
  (`timestamptz NOT NULL DEFAULT now()`), plus a `BEFORE UPDATE` trigger that
  calls `update_modified_at()`.
- **Kana readings:** katakana, not hiragana, following NDL/JPRO/openBD practice.
  CHECK `~ '^[\u30A0-\u30FF\u30FC\u30FB\s]+$'` (ADR-001 §10). Re-check this
  regex in `manga.sql` and here after every edit (see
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
PK in `data/id-maps/`. Airtable attachment URLs expire after about 2 hours, so
download attachments in parallel within the same run.

## Scale

About 3,000 個別資料, 500 個人, 100 著作, 50 出版社, and 30 シリーズ. Everything
fits in shared buffers. Index FK columns only, and add more indexes only when a
real query needs them.
