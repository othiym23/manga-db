# ADR-005: Migrations as the schema's source, with a generated snapshot

**Status:** Proposed **Date:** 2026-12-05 **Change:**
`adopt-ncr2018-collection-model`

## Context

Until now, `manga.sql` was a hand-written DDL file and the normative schema.
Nothing was deployed, so it could be rewritten freely. From
`adopt-ncr2018-collection-model` on, the schema is deployed to self-hosted
Supabase on euterpe (ADR-003) and holds real data, so later changes must alter
it in place. The owner still wants one readable file with the complete schema in
the repository.

ADR references in the schema were written as `--` comments (CLAUDE.md), which
`pg_dump` does not preserve.

## Decision

1. The source of truth is `supabase/migrations/*.sql`, applied with
   `supabase db push --remote=<database URL>` (Supabase CLI 3.5.0, checked
   2026-12-05). pgTAP tests live in `supabase/tests/` and run through `psql`
   against `supabase/postgres`, the image euterpe runs; pgTAP's `finish(true)`
   makes a failed assertion fail the run.
2. `manga.sql` at the repository root is a generated snapshot:
   `pg_dump --schema-only` of a database with every migration applied, with a
   "generated, do not edit" header. A mise task regenerates it, and the test
   suite fails when the checked-in copy differs from a fresh dump.
3. ADR references that explain a schema construct are written as
   `COMMENT ON … IS '… (ADR-NNN §N)'`. They survive the dump, and PostgREST and
   the generated TypeScript types show them as descriptions. `--` comments
   remain fine inside a migration for anything local to it.

## Alternatives considered

- **Keep `manga.sql` normative and rebuild the database from it.** That doesn't
  work once real data exists.
- **dbmate or sqitch.** Both work, but they duplicate what the Supabase CLI
  already does for migrations and pgTAP.
- **No snapshot.** The schema would only be readable by mentally replaying the
  migrations.

## Consequences

- Each schema change is a new migration file plus a regenerated `manga.sql` in
  the same commit.
- CLAUDE.md's schema load test is replaced by the mise test task.
- `pg_dump` output depends on the server version, so the snapshot is always
  produced from the pinned image.
