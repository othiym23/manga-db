# deploy-supabase-euterpe Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deploy a trimmed, Auth-protected Supabase stack for 漫画女神 on
euterpe at `https://manga-megami.<tailnet>.ts.net/`, with locked-down grants, a
CLI-compatible migration runner, a Storage check, nightly backups and a live
smoke test.

**Architecture:**

- **Repository:** a compose stack in `deploy/`, the copy of upstream Supabase's
  `docker/` trimmed to db, rest, auth, storage, imgproxy, Envoy and a Tailscale
  sidecar; Studio and meta sit behind a profile.
- **Database changes:** one new migration handles grants and the second factor.
  Storage SQL is applied separately, after the Storage service has created its
  tables.
- **Tooling:** Python scripts in `scripts/deploy/` run from the Mac through an
  ssh tunnel.
- **Root steps on euterpe:** the owner runs them from commands in
  `deploy/README.md`.

**Tech Stack:** Docker Compose; `supabase/postgres:17.12.0.006`, GoTrue
v2.199.0, PostgREST, storage-api, imgproxy and Envoy at the upstream commit's
pins; `tailscale/tailscale`; Python 3.14 (uv, psycopg 3, requests); pgTAP;
pytest.

**Spec:**

- In `openspec/changes/deploy-supabase-euterpe/`:
  - `proposal.md`;
  - `specs/platform/api-access/spec.md`;
  - `specs/platform/deployment/spec.md`;
  - `design.md`, the authority for how.
- The executor reads all four.

## Global Constraints

- **Version control:** jj only (`jj commit -m …`). Never run git commit,
  checkout, rebase, stash or worktree. Never push, and never move `main`.
- **Secrets:** never in the repo. `.env` files are git-ignored, and
  `deploy/.env.example` carries names only. Never read or print the repo's root
  `.env`.
- **Ports:** every published port binds to `127.0.0.1`. Nothing binds to
  `0.0.0.0`.
- **Postgres image:** `supabase/postgres:17.12.0.006`. Other images use the
  upstream commit's pins; GoTrue must be `v2.199.0`.
- **Schema changes:** a new migration only. Never edit a deployed one. Run
  `mise run db:dump` after it, and `mise run db:test` must pass.
- **SQL:** formatted by sqlfluff (`mise run check:sql`). New identifiers follow
  ADR-008: all English or all Japanese, with Japanese words only from
  `docs/domain/glossary.md`.
- **Comments:** non-obvious constructs get `COMMENT ON … IS '… (ADR-NNN §N)'`.
- **Markdown:** every changed Markdown file goes through `mise run format`.
- **Before each commit:** `mise run check` passes.
- **Writing roles:** they default to SERIALIZABLE (ADR-007). Scripts that write
  retry on SQLSTATE `40001`.
- **Directory listings:** any listing whose order matters is sorted; tests
  reverse the listing.
- **Root steps on euterpe:** the owner runs them. Mark them **OWNER** and stop
  for their output. Pass euterpe rsync
  `--rsync-path=/usr/local/bin/rsync --iconv=utf-8-mac,utf-8`.

## Review Focus

1. **A function left callable by PUBLIC:** `anon` would then run it. The harness
   check must cover functions, including those created by later migrations (Task
   1).
2. **A CHECK or trigger function `authenticated` can't execute:** every insert
   would fail with 42501. Task 2 tests an insert of a 体現形 with an ISBN as
   `authenticated` at aal2.
3. **The pre-request seeing no JWT claims,** for example a service-role call or
   an empty `request.jwt.claims`: the function must not crash with a JSON error.
   Task 2 tests an empty setting and the service role.
4. **A migration file with a non-digit prefix, or a stray non-SQL file, in
   `supabase/migrations/`:** the runner skips it rather than applying it out of
   order. Task 3 tests it.
5. **Backup retention when fewer than 14 dumps exist, or names that don't match
   `manga-*.dump`:** nothing is deleted that shouldn't be. Task 6 tests both.

---

### Task 1: anon gets nothing, and the harness enforces it

**Files:**

- Create: `supabase/migrations/20261206001400_api_access.sql`. This task writes
  only the anon part; Task 2 adds to the same file before either is deployed.
- Modify: `supabase/tests/000_harness.test.sql`, adding an anon-privilege check
  after the views check.
- Test: `tests/tooling/test_db_tasks.py`.
- Regenerate: `manga.sql`.

**Interfaces:**

- Produces: the harness check named `anon has no privilege in public`, which
  lists offenders as `kind name privilege`.

- [ ] **Step 1: Write the failing harness check** in `000_harness.test.sql`:

  ```sql
  SELECT is_empty($$
      SELECT 'table ' || c.oid::regclass || ' ' || p.priv
      FROM pg_class AS c
      CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER']) AS p (priv)
      WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r','v','m','p','f')
        AND has_table_privilege('anon', c.oid, p.priv)
      UNION ALL
      SELECT 'sequence ' || c.oid::regclass || ' USAGE' FROM pg_class AS c
      WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'S'
        AND has_sequence_privilege('anon', c.oid, 'USAGE')
      UNION ALL
      SELECT 'function ' || p.oid::regprocedure || ' EXECUTE' FROM pg_proc AS p
      WHERE p.pronamespace = 'public'::regnamespace
        AND has_function_privilege('anon', p.oid, 'EXECUTE')
  $$, 'anon has no privilege in public');
  ```

  Bump the file's `plan()` count by one.

- [ ] **Step 2: Add the pytest for the scenario "New table left open to anon
      fails the check"**: `test_anon_check_names_open_table`. Copy the real
      migrations to `tmp_path`, add `99999999999999_open.sql` with
      `CREATE TABLE open_to_anon (id int PRIMARY KEY);`, run `db_test` without a
      snapshot, and assert a non-zero exit whose output names
      `table open_to_anon` and no other offender.

- [ ] **Step 3: Run both and watch them fail.**

  Run: `mise run db:test` and
  `uv run --locked pytest tests/tooling/test_db_tasks.py -k anon_check`.

  Expected: `db:test` fails on `anon has no privilege in public`, listing
  today's grants. The pytest fails because other offenders are listed too.

- [ ] **Step 4: Write the anon section of the migration.**
  - `REVOKE ALL ON ALL TABLES|SEQUENCES IN SCHEMA public FROM anon`.
  - `REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM anon, PUBLIC`.
  - `ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON TABLES|SEQUENCES|FUNCTIONS FROM anon`.
  - `… REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC`.
  - Repeat the default-privilege statements `FOR ROLE supabase_admin` if
    `postgres` may; if the image refuses, drop them and record a ledger ruling.
    The harness check still catches what they would have prevented.
  - Add a `--` note explaining why PUBLIC is revoked (PUBLIC's default EXECUTE
    reaches anon).

- [ ] **Step 5: Regenerate the snapshot and re-run.**

  Run: `mise run db:dump && mise run db:test` and the pytest from Step 2.

  Expected: both pass. The removed EXECUTE breaks nothing yet, because Task 2
  restores it for the writing roles. If an existing pgTAP file runs as anon, fix
  it in Task 2's terms.

- [ ] **Step 6: Commit.**
      `jj commit -m "feat(db): anon has no privilege in public; harness check"`

### Task 2: authenticated, the second factor, isolation and the worker login

**Files:**

- Modify: `supabase/migrations/20261206001400_api_access.sql`, appending.
- Create: `supabase/tests/140_api_access.test.sql`.
- Test: `tests/tooling/test_db_tasks.py` (no password in migrations).
- Regenerate: `manga.sql`.

**Interfaces:**

- Produces `public.require_second_factor() RETURNS void`:
  - raises `42501` with the message `second factor required`;
  - `EXECUTE` is granted to `authenticated` and `service_role`.
- Produces `public.transaction_isolation() RETURNS text`, with `EXECUTE` granted
  to `authenticated`.
- Produces `discovery_worker` with LOGIN.

- [ ] **Step 1: Write `140_api_access.test.sql`.**
  - One transaction, with fixtures inserted as `postgres`: a 体現形 with an
    ISBN, a 個別資料 `want` and a 個別資料 `pending`. Reuse the fixture pattern
    from `095_read_surfaces.test.sql`.
  - Each case sets
    `set_config('request.jwt.claims', '{"role":"authenticated","aal":"aal2"}', true)`
    (or `aal1`) and `SET LOCAL ROLE …`, with `RESET ROLE` between cases.

  | Scenario                          | Assertion                                                                                                                               |
  | --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
  | Catalogue read refused            | as anon, `throws_ok('SELECT * FROM 体現形', '42501')`                                                                                   |
  | ISBN lookup refused               | as anon, `throws_ok('SELECT * FROM isbn_lookup(''9784…'')', '42501')`                                                                   |
  | Purchase list visible…            | as authenticated aal2, `isnt_empty` on `purchase_list` filtered to the fixture                                                          |
  | Triage a discovered copy          | as authenticated aal2, `lives_ok` on an update of the pending copy to `want`                                                            |
  | ISBN lookup shows ownership       | as authenticated aal2, `isbn_lookup(fixture isbn)` returns the fixture's 個別資料 id                                                    |
  | Review 2: CHECK functions usable  | as authenticated aal2, `lives_ok` on inserting a 体現形 with a hyphenated ISBN                                                          |
  | Password-only session refused     | claims `aal1`, as authenticated: `throws_ok('SELECT public.require_second_factor()', '42501', 'second factor required')`                |
  | aal2 passes                       | claims `aal2`: `lives_ok('SELECT public.require_second_factor()')`                                                                      |
  | Review 3: no claims               | `set_config('request.jwt.claims', '', true)`, as authenticated: throws `42501`, not `22P02`. As service_role with no claims: `lives_ok` |
  | TRUNCATE revoked                  | `ok(NOT has_table_privilege('authenticated', '体現形', 'TRUNCATE'))`                                                                    |
  | Role can log in                   | `ok((SELECT rolcanlogin FROM pg_roles WHERE rolname = 'discovery_worker'))`                                                             |
  | Worker sessions default to serial | `pg_db_role_setting` for `discovery_worker` contains `default_transaction_isolation=serializable`                                       |
  | Isolation function                | as authenticated aal2, `is(public.transaction_isolation(), 'serializable')`                                                             |

- [ ] **Step 2: Write the pytest for the scenario "No password in migrations"**:
      `test_no_password_in_migrations`. Grep every `supabase/migrations/*.sql`,
      case-insensitively, for `PASSWORD\s+'|ENCRYPTED\s+PASSWORD` and assert no
      match.

- [ ] **Step 3: Run and watch them fail.**

  Run: `mise run db:test` and the pytest.

  Expected: 140 fails on the missing functions, the LOGIN check and the
  authenticated inserts (EXECUTE was revoked in Task 1). The pytest passes
  already, which is correct: it guards the future. Note it in the ledger.

- [ ] **Step 4: Append to the migration.**
  - **authenticated:**
    - `GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO authenticated`;
    - `REVOKE TRUNCATE, REFERENCES, TRIGGER … FROM authenticated`;
    - `GRANT USAGE ON ALL SEQUENCES …`;
    - `GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO authenticated, discovery_worker, service_role`;
    - default privileges to match.
  - **Then revoke from authenticated** the discovery-only functions that
    migration 0600 revoked. Read 0600's `REVOKE EXECUTE` list and keep it.
  - **The two functions,** from the Interfaces block. `require_second_factor`
    reads
    `coalesce(nullif(current_setting('request.jwt.claims', true), ''), '{}')::jsonb ->> 'aal'`
    and raises only when `current_user = 'authenticated'`. Give each a
    `COMMENT ON FUNCTION` citing ADR-003 and this design.
  - **The worker:** `ALTER ROLE discovery_worker LOGIN;`.

- [ ] **Step 5: Re-run until green.**

  Run:
  `mise run db:dump && mise run db:test && uv run --locked pytest tests/tooling`.

  Expected: all pass, including Task 1's harness check. That means
  `require_second_factor` is not executable by anon.

- [ ] **Step 6: Commit.**
      `jj commit -m "feat(db): authenticated grants, second-factor pre-request, worker login"`

### Task 3: CLI-compatible migration runner

**Files:**

- Create: `scripts/deploy/migrate.py`, `tests/deploy/conftest.py` and
  `tests/deploy/test_migrate.py`.
- Modify: `mise.toml`, adding `deploy:migrate`.

**Interfaces:**

- Produces, in `tests/deploy/conftest.py`, the fixture `pg_dsn`.
  - Its scope is `function`.
  - It runs `supabase/postgres:17.12.0.006` with
    `-p 127.0.0.1::5432 -e POSTGRES_PASSWORD=test`.
  - It waits as `lib.sh` does, yields
    `postgresql://postgres:test@127.0.0.1:<port>/postgres`, and removes the
    container.
  - It is marked `docker` and skipped without Docker, as `test_db_tasks.py`
    does.
- Produces, in `scripts/deploy/migrate.py`:
  - `pending(conn, directory: Path) -> list[Migration]`
  - `apply(conn, migration: Migration) -> None`
  - `main(argv: list[str] | None = None) -> int`
  - `Migration` is a dataclass with `version: str`, `name: str` and
    `path: Path`.
  - CLI: `--dsn` (required; default env `MIGRATE_DSN`), `--dir` (default
    `supabase/migrations`), `--storage FILE` (Task 4) and `--dry-run`.

- [ ] **Step 1: Write the tests** in `tests/deploy/test_migrate.py`. Each test
      writes small SQL files to `tmp_path`.
  - `test_only_new_migrations_run`: apply `001_a.sql` and `002_b.sql`, then add
    `003_c.sql`. The second `main` applies only `003`. Assert that
    `schema_migrations` holds versions `001`, `002` and `003`, with names `a`,
    `b` and `c`.
  - `test_failing_migration_stops_run`: files `001_ok`, `002_bad` (`SELEC 1;`)
    and `003_ok`. Exit 1; the output names `002_bad.sql`; only `001` is
    recorded; `003`'s table doesn't exist.
  - `test_history_table_matches_cli`: the columns of
    `supabase_migrations.schema_migrations` are exactly `version text NOT NULL`
    (primary key), `name text` and `statements text[]`.
  - `test_rerun_is_noop`: a second run applies nothing and exits 0.
  - `test_statements_hold_file_text`: `statements = ARRAY[<file text>]`.
  - `test_skips_unmatched_files` (Review 4): `README.md`, `x_nodigits.sql` and
    `001_a.sql`; only `001` is applied.
  - `test_order_ignores_listing` (directory-listing rule): monkeypatch
    `Path.iterdir` to return a reversed order, and check that `001` is still
    applied before `002`. `002` depends on `001`'s table.

- [ ] **Step 2: Run them and watch them fail.**

  Run: `uv run --locked pytest tests/deploy/test_migrate.py`.

  Expected: an ImportError or module-not-found error.

- [ ] **Step 3: Implement `migrate.py`.**
  - **History table:** create it with the CLI's three statements, verbatim, in
    one transaction with `SET LOCAL lock_timeout = '4s'`:

    ```sql
    CREATE SCHEMA IF NOT EXISTS supabase_migrations;
    CREATE TABLE IF NOT EXISTS supabase_migrations.schema_migrations (version text NOT NULL PRIMARY KEY);
    ALTER TABLE supabase_migrations.schema_migrations ADD COLUMN IF NOT EXISTS statements text[];
    ALTER TABLE supabase_migrations.schema_migrations ADD COLUMN IF NOT EXISTS name text;
    ```

  - **Selecting files:** match `^(\d+)_(.+)\.sql$`, sort by filename, and drop
    versions already recorded.
  - **Applying a file:** one transaction per file. Execute the file text with
    psycopg (no parameters, so `%` is safe with `execute(sql.SQL(text))`, or use
    the raw cursor with `prepare=False`), then
    `INSERT … (version, name, statements) VALUES (%s, %s, %s)`.
  - **Retries:** retry the whole file transaction up to 3 times on `40001`.
  - **Output:** print `applied <file>` or `FAILED <file>: <error>`.
  - **Source note:** a comment cites
    `apps/cli/src/command-internal/migration-history.ts` (checked 2026-12-06).

- [ ] **Step 4: Run until green.**

  Run: `uv run --locked pytest tests/deploy/test_migrate.py`.

  Expected: 7 passed.

- [ ] **Step 5: Apply the real migrations** in the `pg_dsn` container with
      `main(["--dsn", dsn])`, as one test, `test_real_migrations_apply`.
  - Assert exit 0.
  - Assert the version count equals the number of files in
    `supabase/migrations/`.

- [ ] **Step 6: Add the `deploy:migrate` mise task.**
      `run = "uv run --locked python scripts/deploy/migrate.py"`. It takes the
      DSN from the environment; the README shows `op run`.

- [ ] **Step 7: Commit.**
      `jj commit -m "feat(deploy): migration runner compatible with supabase db push"`

### Task 4: Storage setup (buckets and aal2 policies)

**Files:**

- Create: `supabase/storage/setup.sql` and `tests/deploy/test_storage_setup.py`.
- Modify: `scripts/deploy/migrate.py` (`--storage FILE`) and
  `tests/deploy/conftest.py` (fixture `storage_db`).

**Interfaces:**

- Consumes: `pg_dsn` and `migrate.main` (Task 3).
- Produces the buckets `書影`, `同人誌_書影` and `結合商標`, or their English
  glossary names (see Step 1), as `BUCKETS: tuple[str, ...]` in
  `scripts/deploy/storage_buckets.py`. Task 5 uses it.
- Produces the fixture `storage_db`:
  - It runs a db container plus the storage-api image, at the upstream pin,
    pointed at it until `storage.objects` exists, then stops storage-api.
  - It yields a DSN with every migration applied.

- [ ] **Step 1: Probe two unknowns, and ledger each result.**
  1. Does storage-api create its schema against a bare
     `supabase/postgres:17.12.0.006` when started with upstream's env
     (`DATABASE_URL` as `supabase_storage_admin`, `STORAGE_BACKEND=file`,
     `TENANT_ID`)? Poll `to_regclass('storage.objects')` for up to 60 s.
  2. Does
     `INSERT INTO storage.buckets (id, name, public) VALUES ('書影', '書影', false)`
     succeed? Afterwards, does a PUT through the API to
     `/storage/v1/object/書影/x.jpg` succeed? Test that in Task 8's stack.

  If (1) fails, `storage_db` is not built. The pgTAP-style tests below move to
  Task 8's stack test, and a ledger ruling records it. If the bucket names fail,
  use the glossary's English names and ledger it.

- [ ] **Step 2: Write the tests,** against `storage_db`, connecting as
      `authenticated` with `SET ROLE` and claims, as in Task 2.
  - `test_buckets_exist_private`: the three buckets exist with `public = false`.
  - `test_aal1_cannot_read_objects` (scenario: Password-only session cannot read
    Storage): insert an object row as `postgres`. At aal1, a select of it
    returns 0 rows; at aal2 it returns 1.
  - `test_anon_cannot_read_objects`: as anon, 0 rows or a refusal.
  - `test_setup_is_idempotent`: applying `setup.sql` twice exits 0.

- [ ] **Step 3: Run them and watch them fail** (no `setup.sql` yet).

  Run: `uv run --locked pytest tests/deploy/test_storage_setup.py`.

- [ ] **Step 4: Write `setup.sql`.**
  - `INSERT … ON CONFLICT (id) DO NOTHING` for the buckets.
  - `DROP POLICY IF EXISTS`, then `CREATE POLICY` on `storage.objects`:
    - `manga_megami_owner_aal2`, `FOR ALL TO authenticated`;
    - `USING` and `WITH CHECK`:
      `bucket_id = ANY (<BUCKETS>) AND (auth.jwt() ->> 'aal') = 'aal2'`.
  - Add `migrate.py --storage FILE`: after the migrations, run the file in one
    transaction, every time, without recording it.

- [ ] **Step 5: Run until green.** Then run `mise run check` (sqlfluff also
      lints `supabase/storage/` if `check:sql` is widened; widen it).

- [ ] **Step 6: Commit.**
      `jj commit -m "feat(deploy): storage buckets and aal2 policies"`

### Task 5: Storage consistency check

**Files:**

- Create: `scripts/deploy/storage_check.py` and
  `tests/deploy/test_storage_check.py`.
- Modify: `mise.toml` (`deploy:storage-check`).

**Interfaces:**

- Consumes: `BUCKETS` (Task 4).
- Produces:
  - `compare(referenced: set[tuple[str, str]], stored: set[tuple[str, str]]) -> tuple[list, list]`,
    returning `(missing, orphaned)`, each a sorted list of `(bucket, name)`;
  - `main(argv) -> int`.
- The bucket of each `image_path`: `書影.image_path` is in bucket `書影`, and
  likewise for 同人誌_書影 and 結合商標. Read the table-to-bucket map from
  `storage_buckets.py`.

- [ ] **Step 1: Write the tests.**
  - `test_missing_object_reported`: referenced `{('結合商標','a.jpg')}` with
    nothing stored gives missing `[('結合商標','a.jpg')]` and exit 1.
  - `test_orphaned_object_reported`: an object stored but not referenced gives
    orphaned `[…]` and exit 1.
  - `test_consistent_passes`: exit 0, printing `storage: consistent`.
  - `test_main_reads_db`: uses `storage_db` if Task 4 built it; otherwise skip,
    with a reason naming the Task 4 ruling.

- [ ] **Step 2: Run them and watch them fail.**

- [ ] **Step 3: Implement.**
  - Query the union of the three tables' `image_path` and `storage.objects`
    (`bucket_id`, `name`) filtered to `BUCKETS`.
  - Print `missing <bucket>/<name>` and `orphaned <bucket>/<name>` lines,
    sorted.

- [ ] **Step 4: Run until green.**

- [ ] **Step 5: Commit.**
      `jj commit -m "feat(deploy): storage consistency check"`

### Task 6: Nightly backup with 14-day retention

**Files:**

- Create: `scripts/deploy/backup.sh` and `tests/deploy/test_backup.py`.

**Interfaces:**

- Produces: `backup.sh [BACKUP_DIR]`, with `BACKUP_DIR` defaulting to
  `/volume1/docker/manga-megami/backups`.
  - Environment: `DUMP_CMD`, defaulting to
    `/usr/local/bin/docker exec manga-megami-db-1 pg_dump -Fc -U postgres postgres`.
  - `KEEP` defaults to 14.
  - Output: writes `manga-$(date +%Y%m%d).dump`.

- [ ] **Step 1: Write the tests,** running the script with
      `DUMP_CMD='printf dump'`.
  - `test_retention` (scenario: Retention): 14 old `manga-2026110[1-9]…` dumps
    exist. After a run there are 14, the oldest is gone, and today's exists.
  - `test_fewer_than_keep` (Review 5): with 3 dumps, after a run there are 4.
  - `test_ignores_other_files` (Review 5): `notes.txt` and `other.dump` survive.
  - `test_failed_dump_keeps_old`: `DUMP_CMD=false` exits non-zero, deletes
    nothing, and leaves no empty dump.

- [ ] **Step 2: Run them and watch them fail.**

- [ ] **Step 3: Implement.**
  - `set -euo pipefail`.
  - Dump to a `.partial` file and `mv` it on success.
  - Select retention with `ls -1 manga-*.dump | sort`, not listing order, and
    delete all but the last `KEEP`.

- [ ] **Step 4: Run until green.**

- [ ] **Step 5: Commit.**
      `jj commit -m "feat(deploy): nightly backup with retention"`

### Task 7: Smoke test and owner MFA enrollment

**Files:**

- Create: `scripts/deploy/smoke.py`, `scripts/deploy/owner_mfa.py` and
  `tests/deploy/test_smoke.py`.
- Modify: `mise.toml` (`deploy:smoke`) and `pyproject.toml` (dev group: `pyotp`,
  for tests only).

**Interfaces:**

- **`smoke.py`:**
  - `Check = tuple[str, Callable[[Context], None]]`; a check raises
    `CheckFailed(msg)` to fail.
  - `CHECKS: list[Check]`.
  - `run(ctx) -> int` prints `PASS <name>` or `FAIL <name>: <msg>` per check,
    and returns 1 if any check failed.
  - `Context` fields: `base_url`, `anon_key`, `email`, `password`,
    `otp: Callable[[], str]`, `dsn`.
  - CLI flags: `--url`, `--anon-key`, `--email` and `--dsn`, plus the env
    `SMOKE_PASSWORD`, and `--otp-command` (default
    `op item get "manga-megami" --otp`).
- **`owner_mfa.py`:**
  - `enroll(base_url, anon_key, email, password) -> tuple[str, str]` returns
    `(factor_id, otpauth_uri)`.
  - `verify(base_url, anon_key, token, factor_id, code) -> dict` returns the
    aal2 session.
  - CLI prints the URI and prompts for a code.
- **Checks, named exactly:**
  - `anon cannot read 体現形`
  - `sign-up refused`
  - `aal1 cannot read 体現形`
  - `aal2 reads purchase_list`
  - `aal2 runs isbn_lookup`
  - `requests run serializable`
  - `natural_sort orders 25.2 before 25.10` (over `--dsn`:
    `SELECT '25.2' < '25.10' COLLATE natural_sort`)
  - `studio not served on tailnet` (GET `/project/default` is not 200)
  - `sms factor refused` (enrolling `factor_type=phone` returns 422)

- [ ] **Step 1: Write the unit tests,** with no network: monkeypatch
      `requests.Session.request` with a table of canned responses.
  - `test_all_pass_exits_zero` (scenario: Healthy deployment passes, unit
    level).
  - `test_anon_read_leak_fails` (scenario: Anonymous leak fails): anon GET
    `/rest/v1/体現形` returns 200 `[]`. The output has
    `FAIL anon cannot read 体現形` and the exit is 1.
  - `test_one_failure_still_runs_rest`: every check name appears in the output.

- [ ] **Step 2: Run them and watch them fail.**

- [ ] **Step 3: Implement both scripts with `requests`.**
  - Sign in with `POST /auth/v1/token?grant_type=password`.
  - Then `POST /auth/v1/factors/{id}/challenge` and `/verify` with the OTP to
    get aal2.
  - Every request sends `apikey: <anon key>`.

- [ ] **Step 4: Run until green.**

- [ ] **Step 5: Commit.**
      `jj commit -m "feat(deploy): smoke test and owner TOTP enrollment"`

### Task 8: The compose stack, proven locally

**Files:**

- Create:
  - `deploy/compose.yaml`;
  - `deploy/compose.local.yaml`: no `ts`; publishes `api-gw` on
    `127.0.0.1:18000` for tests;
  - `deploy/envoy/` (from upstream, trimmed);
  - `deploy/tailscale/serve.json`;
  - `deploy/.env.example`;
  - `scripts/deploy/gen_keys.py`;
  - `tests/deploy/test_compose.py`;
  - `tests/deploy/test_stack.py`.
- Modify: `.gitignore` (`deploy/.env`, `deploy/volumes/`) and `pyproject.toml`
  (pytest marker `stack`).

**Interfaces:**

- Consumes everything above.
- Produces the service names `db`, `rest`, `auth`, `storage`, `imgproxy`,
  `api-gw`, `ts`, `studio` and `meta`, and the compose project `manga-megami`,
  so the db container is `manga-megami-db-1`, as Task 6 expects.
- Produces `gen_keys.py`, which prints `JWT_SECRET=…`, `ANON_KEY=…` and
  `SERVICE_ROLE_KEY=…` lines. It uses stdlib HMAC-SHA256 JWTs with roles `anon`
  and `service_role`, `iss=supabase`, and an expiry 10 years out.

- [ ] **Step 1: Record the upstream commit.** Fetch `supabase/supabase`
      `docker/` at the current `master` SHA (`gh api`), and write that SHA at
      the top of `deploy/README.md` (the README is completed in Task 9).

- [ ] **Step 2: Write the static tests** in `test_compose.py`. They parse
      `docker compose -f deploy/compose.yaml --profile studio config --format json`,
      using a dummy env file built from `.env.example`.
  - `test_no_wildcard_ports`: every published `host_ip` is `127.0.0.1`.
  - `test_services_trimmed`: the set of services equals the list in the
    Interfaces block; no realtime, functions, analytics, vector or supavisor.
  - `test_studio_behind_profile`: `studio` and `meta` have
    `profiles: ["studio"]`.
  - `test_images_pinned`: db is `supabase/postgres:17.12.0.006`, auth is
    `supabase/gotrue:v2.199.0`, and no image uses `latest`.
  - `test_auth_settings`: `GOTRUE_DISABLE_SIGNUP=true`;
    `GOTRUE_MFA_TOTP_ENROLL_ENABLED` and `…_VERIFY_ENABLED` are true; the
    WebAuthn enroll and verify settings are true; phone MFA is unset or false;
    `GOTRUE_EXTERNAL_PHONE_ENABLED=false`.
  - `test_pre_request_set`: `PGRST_DB_PRE_REQUEST=public.require_second_factor`.
  - `test_every_service_has_mem_limit`.
  - `test_serve_config_only_api`: `serve.json` proxies only 443, to the `api-gw`
    API listener, never port 8001.

- [ ] **Step 3: Write the stack test** in `test_stack.py`, marked `stack`, which
      runs only with `-m stack`. It:
  1. brings up `compose.yaml` plus `compose.local.yaml` with a temporary `.env`
     from `gen_keys.py`;
  2. waits for health;
  3. runs `migrate.main([... , "--storage", "supabase/storage/setup.sql"])`;
  4. creates a user through the admin API with the service key;
  5. enrolls TOTP with `owner_mfa.enroll`, and verifies with
     `pyotp.TOTP(secret).now()`;
  6. runs `smoke.run(ctx)` against `http://127.0.0.1:18000`, with
     `otp=lambda: pyotp…now()`, expecting 0 — every smoke check except
     `studio not served on tailnet`, which is skipped locally;
  7. uploads and then fails to download a Storage object at aal1;
  8. takes `docker compose down -v` in a finalizer.

  This covers the scenarios "Owner signs in", "Sign-up refused", "SMS factor
  refused", "Isolation seen through the API" and "Healthy deployment passes".

- [ ] **Step 4: Run both and watch them fail.**

  Run: `uv run --locked pytest tests/deploy/test_compose.py` and
  `uv run --locked pytest -m stack tests/deploy/test_stack.py`.

- [ ] **Step 5: Write the compose files, Envoy config, `serve.json`,
      `.env.example` and `gen_keys.py`.**
  - Start from upstream at the recorded SHA and remove what the design removes.
  - Envoy has an API listener on 8000 (`/auth/v1`, `/rest/v1`, `/storage/v1`)
    and a Studio listener on 8001, published `127.0.0.1:8001`.
  - `ts`:
    - `TS_HOSTNAME=manga-megami`, `TS_USERSPACE=true`,
      `TS_STATE_DIR=/var/lib/tailscale` (bind `./tailscale/state`);
    - `TS_SERVE_CONFIG=/config/serve.json`;
    - `TS_AUTHKEY=${TS_AUTHKEY}`.
  - `serve.json` proxies to `http://api-gw:8000`. If Task 9's live check shows
    userspace Serve can't reach a compose-network name, switch to
    `network_mode: service:ts` with `127.0.0.1:8000`, and ledger it.
  - `mem_limit` starting values: db 512m, rest 128m, auth 64m, storage 256m,
    imgproxy 256m, api-gw 128m, ts 64m, studio 512m, meta 128m. Tighten them
    after Task 9's measurement.

- [ ] **Step 6: Run both until green.** The stack test takes minutes; redirect
      its output to a uniquely named log in the scratchpad and read the tail.

- [ ] **Step 7: Measure locally** with `docker stats --no-stream` while the
      stack test pauses (an env flag holds the finalizer). Record the numbers in
      the ledger as a pre-deploy estimate (arm64).

- [ ] **Step 8: Commit.**
      `jj commit -m "feat(deploy): trimmed Supabase stack with Tailscale sidecar"`

### Task 9: Deploy to euterpe (owner runs root steps)

**Files:**

- Create: `deploy/README.md`, completed.
- Modify: `mise.toml` (`deploy:sync` and `deploy:tunnel`).

**Interfaces:**

- Consumes: Tasks 3–8.
- `deploy:sync` rsyncs `deploy/` and `scripts/deploy/backup.sh` to
  `ogd@euterpe:/volume1/docker/manga-megami/`.
  - It excludes `.env`, `tailscale/state` and `volumes/`.
  - It uses `--rsync-path=/usr/local/bin/rsync --iconv=utf-8-mac,utf-8`.
  - The target directory must already exist; it is created by OWNER step 2.
- `deploy:tunnel`: `ssh -N -L 15432:127.0.0.1:5432 ogd@euterpe`.

- [ ] **Step 1: Write the README.** It has the upstream SHA, the admin-console
      steps, and every OWNER command below in order. Each command shows its
      expected output, and the recovery steps (TOTP reset through the admin
      API). Run `mise run format`.

- [ ] **Step 2: OWNER, in the Tailscale admin console:**
  - enable HTTPS;
  - create `tag:manga-megami`;
  - make a one-off, pre-approved auth key for it.

- [ ] **Step 3: OWNER, on euterpe:**

  ```sh
  sudo mkdir -p /volume1/docker/manga-megami && sudo chown ogd /volume1/docker/manga-megami
  ```

  **Mac:** `mise run deploy:sync`.

  **OWNER:** create `.env` from `.env.example`, using `gen_keys.py` output and
  the auth key; `sudo chown root:root .env && sudo chmod 600 .env`.

- [ ] **Step 4: OWNER:**
      `cd /volume1/docker/manga-megami && sudo /usr/local/bin/docker compose up -d`,
      then `sudo /usr/local/bin/docker compose ps`.

  Expected: every service is healthy, and `manga-megami` appears in the tailnet.
  In the admin console, disable key expiry on that node.

- [ ] **Step 5: Mac.** Run `mise run deploy:tunnel` in the background, then
      `mise run deploy:migrate -- --dsn … --storage supabase/storage/setup.sql`
      with `op run`.

  Expected: every file is applied and the storage file applied. Then the OWNER
  sets the worker's password over the tunnel with psql's
  `\password discovery_worker`.

- [ ] **Step 6: OWNER, on euterpe:** create the account with the admin-API curl
      command from the README. Then, on the Mac:
      `uv run python scripts/deploy/owner_mfa.py`. Add the printed URI to the
      1Password item `manga-megami`, and enter a code.

- [ ] **Step 7: Mac:** `mise run deploy:smoke`.

  Expected: every check prints PASS. If `studio not served on tailnet` or any
  Serve check fails, apply the Task 8 fallback and ledger it.

- [ ] **Step 8: OWNER:** add `backup.sh` in DSM Task Scheduler (root, daily at
      04:00), then use "Run" once.

  Expected: a `manga-YYYYMMDD.dump` exists in `backups/`.

- [ ] **Step 9: OWNER:** `sudo /usr/local/bin/docker stats --no-stream`, and
      paste the output. Set `mem_limit` values to about 1.5× the measured
      values, sync, and `docker compose up -d` again.

- [ ] **Step 10: Mac:** `mise run deploy:storage-check`.

  Expected: `storage: consistent`, since no images exist yet.

- [ ] **Step 11: Commit** the README and any limit changes.
      `jj commit -m "feat(deploy): deploy procedure for euterpe"`

### Task 10: Documents and issues

**Files:**

- Modify:
  - `docs/adrs/adr-003-manga-megami-architecture.md`;
  - `docs/adrs/adr-007-*.md`;
  - `CLAUDE.md` (Commands, plus a short "Deployment" note; update "Last
    verified");
  - `openspec/changes/deploy-supabase-euterpe/tasks.md`.

- [ ] **Step 1: ADR-003, as an amendment note dated 2026-12-0X:**
  - §1: Envoy, not Kong; Auth included; the measured memory.
  - §2: sign-in with a second factor is the boundary; the `manga-megami`
    hostname.
  - The roadmap: gluetun moves to step 4.

- [ ] **Step 2: ADR-007:**
  - #8: requests run serializable, verified live by the smoke test.
  - #9: Studio and meta stay serializable and are retried by hand.

- [ ] **Step 3: CLAUDE.md:** the `deploy:*` tasks, plus a one-line pointer to
      `deploy/README.md`. Run `mise run format && mise run check`.

- [ ] **Step 4: Write the scenario → test map** at the end of `tasks.md`. Use
      the table below, updated with any rulings that moved a test.

- [ ] **Step 5: Commit.**
      `jj commit -m "docs: ADR-003 and ADR-007 deploy amendments; CLAUDE.md"`

- [ ] **Step 6: Issues, after merge,** done by the controller, not in a commit:
  - comment on #11 with the deferral;
  - #1 and #6–#10 close through the PR body's `Fixes` lines.

## Scenario → test map

| Spec       | Scenario                                    | Test                                                                           |
| ---------- | ------------------------------------------- | ------------------------------------------------------------------------------ |
| api-access | Catalogue read refused                      | `140_api_access.test.sql`; smoke `anon cannot read 体現形`                     |
| api-access | ISBN lookup refused                         | `140_api_access.test.sql`                                                      |
| api-access | New table left open to anon fails the check | `test_db_tasks.py::test_anon_check_names_open_table`                           |
| api-access | Purchase list visible when signed in        | `140`; smoke `aal2 reads purchase_list`                                        |
| api-access | Triage a discovered copy                    | `140`                                                                          |
| api-access | ISBN lookup shows ownership                 | `140`; smoke `aal2 runs isbn_lookup`                                           |
| api-access | Sign-up refused                             | smoke `sign-up refused` (`test_stack.py`, live)                                |
| api-access | Owner signs in                              | `test_stack.py` (aal2 after TOTP verify)                                       |
| api-access | Password-only session refused               | `140`; smoke `aal1 cannot read 体現形`                                         |
| api-access | Password-only session cannot read Storage   | `test_storage_setup.py::test_aal1_cannot_read_objects`; `test_stack.py`        |
| api-access | SMS factor refused                          | smoke `sms factor refused`                                                     |
| api-access | Role can log in                             | `140`                                                                          |
| api-access | No password in migrations                   | `test_db_tasks.py::test_no_password_in_migrations`                             |
| api-access | Isolation seen through the API              | smoke `requests run serializable`                                              |
| api-access | Worker sessions default to serializable     | `140`                                                                          |
| deployment | Only new migrations run                     | `test_migrate.py::test_only_new_migrations_run`                                |
| deployment | A failing migration stops the run           | `test_migrate.py::test_failing_migration_stops_run`                            |
| deployment | Missing object reported                     | `test_storage_check.py::test_missing_object_reported`                          |
| deployment | Orphaned object reported                    | `test_storage_check.py::test_orphaned_object_reported`                         |
| deployment | Retention                                   | `test_backup.py::test_retention`                                               |
| deployment | Healthy deployment passes                   | `test_smoke.py::test_all_pass_exits_zero`; `test_stack.py`; live run in Task 9 |
| deployment | Anonymous leak fails                        | `test_smoke.py::test_anon_read_leak_fails`                                     |
