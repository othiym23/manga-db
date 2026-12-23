# CLAUDE.md

Last verified: 2026-12-21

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
  TODO or follow-up files in the repo: one problem per issue, labelled, on the
  board **漫画女神 roadmap** (users/othiym23/projects/8) with a Phase. The board
  order is the work order; each OpenSpec change has a change issue with a Stage.
  Rules: `docs/workflow.md` § Tracking on GitHub.

## Version control: jj (colocated)

Use `jj` for every write operation. Never run `git commit`, `checkout`,
`rebase`, `stash`, or `worktree`. Isolate implementation work with
`jj workspace add ../manga-db-workspaces/<change-id> -r main`, not git
worktrees. Push a finished branch, open its PR and squash-merge it
(`gh pr merge --squash`) once CI passes, without asking (owner, 2026-12-17);
OpenSpec gates still stop for the owner, and moving `main` by hand still needs
asking. If a permission check blocks a push, cite this line rather than
retrying. The full procedure is in `docs/workflow.md`.

## Technology stack

- **Database:** PostgreSQL 17, self-hosted via Supabase in Docker: deployed on
  euterpe (see Deployment), and run locally under OrbStack for tests. The image
  `supabase/postgres:17.12.0.006` has ICU, which the `natural_sort` collation
  on 巻次 needs (text that must sort `25.2` before `25.10`; verified 2026-12-05,
  issue #1).
- **Migration tooling:** Python 3.14 (uv), pyairtable, psycopg 3. No pandas. The
  loaders are the package `scripts/load/`; running them against euterpe is in
  `deploy/README.md` step 11.
- **Tool versions:** mise (`mise.toml`), plus the uv lockfile for Python tools
  (ruff, pytest, sqlfluff). OpenSpec CLI runs as `mise exec -- openspec …`.
- **Testing:** pgTAP for the schema (`mise run db:test`), pytest for Python
  (`uv run --locked pytest`).
- **Formatting:** sqlfluff (`.sqlfluff`, run by `mise run check:sql`) for SQL,
  ruff for Python, and `mise run format` (prettier, `.prettierrc`) for **every**
  Markdown file before it is considered done.
- **Editor:** Neovim (LazyVim) with basedpyright.

## Commands

Tasks live in `mise.toml`; `mise tasks` lists them with descriptions. Tools are
pinned there, so run everything through `mise run`.

```bash
mise run format                      # prettier (Markdown) and ruff, in place
mise run check                       # every check; changes nothing
mise run check:md-lint -- <file>.md  # one check on given files (also check:md-format, check:sql)
mise run db:test                     # migrations + pgTAP + snapshot check (Docker)
mise run load -- --only 出版社        # one source table; also --no-images, --allow-skips
mise run load:authority              # NDL 典拠ID lookup by ISBN (LOAD_DSN only; --limit N [--all])
uv run python scripts/<script>.py    # run another migration script
mise exec -- openspec list           # active changes
```

`check:sql` lints `supabase/migrations/` through `scripts/sqlfluff_ja.py`, which
widens sqlfluff's postgres dialect to the Japanese names Postgres accepts (plain
`sqlfluff` skips most of each file as unparsable).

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
- `deploy:sync` runs `deploy:migrated` first and refuses while a migration is
  unapplied, so every sync needs `deploy:tunnel` and `MIGRATE_DSN`
  (`DEPLOY_FIRST_INSTALL=1` only on a first install; `deploy/README.md`).
- The `worker` service runs the discovery worker daily at 03:30 JST (10:30 PST);
  after `deploy:sync` the owner rebuilds it (`deploy/README.md` step 12). NDL
  clients share one lock in turns (ADR-012), so the loaders may run during the
  worker's window; `ndl_run_status` and `ndl_lock_queue` show the state.
- No NDL request, even read-only, without the owner's OK: the hook
  `.claude/hooks/ndl-ask.sh` asks for it, so don't ask in chat as well. Say so
  in every agent brief (an agent once sent one unasked, 2026-12-13). After a
  429, back off as ADR-012 §4 says.
- `deploy/envoy/` is generated by `scripts/deploy/trim_envoy.py`; don't edit it.
- The repository is public. The owner's own art (app icons) is copyrighted and
  lives outside it, in `~/projects/manga-db-private/`; neither it nor anything
  generated from it is committed (`private-app-icons`, #272).
- `mise run check:stack` brings the whole stack up locally (minutes); run it
  after changing `deploy/`, the loaders or migrations. CI runs it (workflow
  `stack`) on every PR that touches them. Each pytest process (xdist worker)
  brings up its own stack on free ports (`STACK_API_PORT`, `STACK_DB_PORT` pin
  them), so stacks from two checkouts run side by side; `STACK_WORKERS` sets how
  many the task runs (default 2). Each test file runs whole on one stack
  (`--dist loadfile`): split across stacks, the shop tests' timing races failed
  a different test on every CI run (PR #452).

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
- `app/shop/triage.js`: 新刊 (internally "triage"), a ☰ view of the shop app
  (unified-app). `app/triage/` is now only the moved page: one `index.html`,
  served at `/triage/`, that loads nothing and points to 漫画女神.
- `~/projects/manga-db-private/app-stage/` (outside the repository;
  `MANGA_APP_STAGE` overrides): `deploy:stage-apps` copies `app/shop/` and the
  moved page `app/triage/` here for `deploy:sync`, with the shop's icons made
  from the owner's copyrighted art, which stays outside the repository in
  `~/projects/manga-db-private/icon-sources/` (`MANGA_ICON_SOURCES`). The
  committed icons and `app/icon-sources/` are placeholders. Needs macOS only
  when the art is present.
- `docs/cutover/`: the cutover run's coverage summary (`deploy/README.md`,
  "Cutover from Airtable").
- `data/` (gitignored): Airtable dumps and `review/` load reports. The record ID
  → PK mapping lives in the database (`ingest.load_source`).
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

## Schema, SQL and loader conventions

In `.claude/rules/schema.md`, which loads when a migration, test, `manga.sql`,
loader script or OpenSpec change is opened. Read it before designing a schema
change.
