# Design: deploy-supabase-euterpe

## Intent

This change puts 漫画女神's database on euterpe, so the owner can use it in
Japan from about 2026-12-25 and the loaders, workers and PWA (ADR-003 steps 3–5)
have a real target.

Success: on the tailnet, the owner signs in with a password and a TOTP code, and
reads and edits the collection through the Supabase API. Nobody else can read
anything, including any other device on the tailnet.

## Goals, non-goals, anti-goals

- **Goals:**
  - The specs `platform/api-access` and `platform/deployment`.
  - Issues #1 and #6–#11 settled.
  - Memory measured against ADR-003's 1 GB target.
- **Non-goals:** gluetun and Mullvad (the workers change), loading data (step
  3), the PWA (step 5), off-site backups, multi-user access, and email.
- **Anti-goals:**
  - Anything reachable from the LAN or the internet. Every port binds to
    `127.0.0.1`; only Tailscale Serve faces the tailnet.
  - Secrets in the repository.
  - A deployment only its author can reproduce. Every step on euterpe is a
    command in `deploy/README.md`.
  - Drifting so far from upstream that a Supabase upgrade becomes a rewrite.
  - Locking out the Supabase CLI: `supabase db push` must stay usable later
    (owner, 2026-12-06).

## Constraints

- **euterpe:**
  - Synology DS1621+, x86_64, DSM kernel 4.4.
  - About 15 GB available on 2026-12-06. It already runs the `pvr` and `kagee`
    stacks under `/volume1/docker/`, plus native Plex.
  - Docker Compose v2.20.1.
  - Tailscale 1.106.4 (the Synology package), with no Serve config yet.
- **Root:** `docker` needs sudo with a password, so the owner runs every root
  step (owner, 2026-12-06).
- **Database work runs from the Mac.** The ssh user `ogd` can open tunnels, so
  anything that needs only a database connection runs through `ssh -L`, without
  root.
- **Postgres image:** `supabase/postgres:17.12.0.006`, the one `db:test` uses
  and whose ICU was verified (#1). Upstream ships 17.6.1.136; we keep ours.
- **Upstream reference:** the `docker/` directory of `supabase/supabase`, at the
  commit we copy from, recorded in `deploy/README.md`. Its gateway is now Envoy
  (`envoyproxy/envoy:v1.39.6`), not Kong.
- **Deadline:** land well before 2026-12-20, so the loaders have a target before
  the trip.

## Approaches

The owner chose the recommended option for each of three decisions (2026-12-06).

1. **API gateway.**
   - **Chosen: Envoy, trimmed from upstream.** Upgrades stay a diff against
     Supabase's own files, and Studio expects a gateway.
   - **Rejected: no gateway**, with Tailscale Serve routing paths to each
     service. It saves one container, but the wiring would be ours, Studio would
     need workarounds, and whether Serve strips the path prefix was unverified.
   - **Rejected: Kong.** Upstream has moved off it.
2. **Second-factor enforcement.**
   - **Chosen: a PostgREST pre-request function** that refuses `authenticated`
     tokens that are not `aal2`. It covers every table, including future ones.
     Storage gets one restrictive policy.
   - **Rejected: a restrictive policy on every table.** It needs row-level
     security on every table and a harness check for missed ones, and it also
     affects `discovery_worker`.
3. **Migration runner.**
   - **Chosen: our own small Python runner** that writes the Supabase CLI's
     history table, so `supabase db push` sees the same state.
   - **Rejected for now: the CLI itself.** It adds a binary, and whether it
     commits each file separately was unverified.

## Design

### Repository layout

- **`deploy/`:**
  - `compose.yaml`: the trimmed stack.
  - `envoy/`: the trimmed Envoy config.
  - `.env.example`: every variable, without values.
  - `README.md`: the upstream commit, the first-deploy procedure, and the
    owner's root commands.
- **`scripts/deploy/`** (Python, run with `uv run`):
  - `migrate.py`: the migration runner.
  - `storage_check.py`.
  - `smoke.py`.
  - `owner_mfa.py`: enrolls and verifies TOTP.
  - `backup.sh`: runs on euterpe.
- **`mise.toml` tasks:**
  - `deploy:sync`: rsync `deploy/` to euterpe.
  - `deploy:tunnel`.
  - `deploy:migrate`.
  - `deploy:smoke`.
  - `deploy:storage-check`.
- **Tests:** `tests/deploy/` (pytest), and new pgTAP files in `supabase/tests/`.

### The stack (`deploy/compose.yaml`)

- **Services:** `db`, `rest` (PostgREST), `auth` (GoTrue v2.199.0), `storage`,
  `imgproxy`, `api-gw` (Envoy) and `ts` (Tailscale; see Reaching it). `studio`
  and `meta` belong to the compose profile `studio`, so they start only with
  `--profile studio`.
- **Removed from upstream:**
  - Services: realtime, analytics/vector, functions and supavisor.
  - Their Envoy routes.
  - Their init SQL: `realtime.sql`, `logs.sql` and `pooler.sql`, plus
    `_supabase.sql` if nothing else needs it.
- **Project:** the compose project `manga-megami`, in
  `/volume1/docker/manga-megami/`. Database data and Storage files are bind
  mounts under that directory, so the backup job and DSM snapshots see them.
- **Ports:** `db` publishes `127.0.0.1:5432` for the tunnel. Envoy's API
  listener is reached by the `ts` sidecar, not through a host port. Envoy's
  Studio listener publishes `127.0.0.1:8001` only. Nothing binds to `0.0.0.0`.
- **Studio is never on the tailnet:** it has full database access behind only a
  dashboard password. Envoy serves it on a second listener (port 8001) that the
  sidecar does not publish, so the owner reaches it only through
  `ssh -L 8001:127.0.0.1:8001 ogd@euterpe`. The smoke test checks that
  `/project/default` (Studio) is not served on the tailnet hostname.
- **Memory:** every service gets a `mem_limit`, including Studio and meta. The
  values come from the first measurement, plus headroom. An over-budget result
  (above ADR-003's 1 GB) is recorded and answered by tightening limits or
  dropping imgproxy; it does not block the deploy. _My call._
- **Auth:**
  - `DISABLE_SIGNUP=true`, no SMTP, `ENABLE_PHONE_SIGNUP=false`,
    `ENABLE_ANONYMOUS_USERS=false`.
  - TOTP and WebAuthn enrollment and verification are on; phone MFA is off.
  - `GOTRUE_WEBAUTHN_RP_ID` and `RP_ORIGINS`, `API_EXTERNAL_URL`, `SITE_URL` and
    `SUPABASE_PUBLIC_URL` all use the dedicated hostname (see Reaching it).
  - Passkeys stay off.
- **PostgREST:** `PGRST_DB_SCHEMAS=public` and
  `PGRST_DB_PRE_REQUEST=public.require_second_factor`.
- **Keys:** a symmetric `JWT_SECRET` (HS256), with `ANON_KEY` and
  `SERVICE_ROLE_KEY` signed from it. No asymmetric keys.

### Reaching it

The app has its own tailnet machine, **`manga-megami`**, so its address is
`https://manga-megami.<tailnet>.ts.net/` (owner, 2026-12-06). The address is
permanent in practice: WebAuthn factors, Auth's URLs and the installed PWA are
tied to it. A dedicated name moves with the app if it ever leaves euterpe, and
leaves euterpe's own tailnet name alone.

- **The `ts` service:** the official `tailscale/tailscale` image in this compose
  project, with:
  - `TS_HOSTNAME=manga-megami` and userspace networking (DSM's 4.4 kernel);
  - state in a bind mount (`./tailscale/`), so the node keeps its identity
    across restarts;
  - `TS_SERVE_CONFIG`: a Serve config, in the repo, that proxies HTTPS 443 to
    Envoy's API listener (port 8000) and nothing else;
  - its auth key from `.env` (`TS_AUTHKEY`), used only on the first start.
- **How the sidecar reaches Envoy:** either `api-gw` shares the sidecar's
  network namespace (`network_mode: service:ts`) and Serve proxies to
  `127.0.0.1:8000`, or Serve proxies to `http://api-gw:8000` on the compose
  network. The plan's first task checks which works in userspace mode; upstream
  Tailscale's docs show the first. _Left to the builder._
- **Owner, once, in the Tailscale admin console:**
  - enable HTTPS certificates;
  - create a tag (`tag:manga-megami`) and a one-off, pre-approved auth key for
    it;
  - disable key expiry on the new node, so it doesn't drop off mid-trip.
- **Memory:** the sidecar adds about 20–30 MB (estimate; measured with the
  rest).
- **Not used:** Tailscale Serve on euterpe itself, which stays unconfigured.

### Secrets

- **On euterpe:** `/volume1/docker/manga-megami/.env`, mode 600, owned by root.
  It holds:
  - the Postgres password;
  - `JWT_SECRET`, the anon key and the service key;
  - the dashboard password;
  - Storage's tenant settings.
- **discovery_worker's password** lives only in Postgres. The owner sets it over
  the tunnel with psql's `\password`, which sends a hash.
- **On the Mac:** the Postgres password for the tunnel, and the owner's
  credentials for the smoke test, come from 1Password through `op read` or
  `op run`. Nothing is written to disk.

### First deploy, in order

1. **Owner:** create the directory and `.env`, then `sudo docker compose up -d`.
   The db container initializes, and Storage and Auth run their own schema
   migrations.
2. **Mac:** `mise run deploy:migrate` through the tunnel, applying every file in
   `supabase/migrations/`.
3. **Mac:** apply the Storage SQL (see Storage below).
4. **Owner:** create the owner account:
   - with the admin API, using the service key, from a curl command in the
     README, run on euterpe;
   - then `owner_mfa.py` signs in, enrolls TOTP and prints the `otpauth://` URI
     for 1Password, and the owner verifies a code.
5. **Owner:** confirm `manga-megami` appears in the tailnet with HTTPS, then add
   the backup task in DSM Task Scheduler.
6. **Measure:**
   - **Mac:** `mise run deploy:smoke`.
   - **Owner:** `sudo docker stats --no-stream`. The numbers go into ADR-003.

### Migration runner (`scripts/deploy/migrate.py`)

- **Interface:** `migrate.py --dsn DSN [--dir supabase/migrations] [--dry-run]`.
  It exits 0 when nothing fails.
- **History table:** it ensures
  `supabase_migrations.schema_migrations (version text PRIMARY KEY, name text, statements text[])`,
  created exactly as the Supabase CLI creates it: `CREATE SCHEMA IF NOT EXISTS`
  and `CREATE TABLE IF NOT EXISTS`, then `ADD COLUMN IF NOT EXISTS`. Source:
  `apps/cli/src/command-internal/migration-history.ts`, checked 2026-12-06.
- **Which files:**
  - Files matching `^(\d+)_(.+)\.sql$`, sorted by name.
  - `version` is the digits and `name` is the rest, as the CLI parses them.
  - Files whose version is already in the table are skipped.
- **Applying a file:** one transaction per file.
  1. Run the file's text.
  2. In the same transaction, insert `(version, name, statements)`, where
     `statements` is a one-element array holding the whole file.
  3. Commit.
  4. On any failure, roll back, print the file and the error, and exit 1 without
     touching later files.
- **Session:** `SET LOCAL lock_timeout = '4s'`, as the CLI does. Transactions
  run SERIALIZABLE, the `postgres` default (ADR-007), which is harmless for DDL.
- **Tests** (pytest, against `db:test`'s throwaway container via `lib.sh`):
  - only new files run;
  - a failing middle file leaves the first recorded and the rest unapplied;
  - the table's columns match the CLI's;
  - a rerun does nothing.
- **Compatibility caveat:** the CLI's `migration fetch` would rebuild each file
  from the one-element `statements`. As of the source read, nothing else in the
  CLI depends on statements being split.

### Grants and the second factor (one new migration)

- **anon:**
  - `REVOKE ALL` on every table, view, sequence and function in `public`.
  - Revoke `EXECUTE` from `PUBLIC` on every function in `public`: functions are
    executable by PUBLIC by default, and anon inherits that.
  - `ALTER DEFAULT PRIVILEGES` (for `postgres` and `supabase_admin`) so that
    future objects grant nothing to anon or PUBLIC.
- **authenticated:**
  - SELECT, INSERT, UPDATE and DELETE on every table; SELECT on every view;
    USAGE on sequences.
  - EXECUTE on the functions the API and the CHECK constraints call. CHECK and
    trigger functions run with the caller's EXECUTE privilege, so
    `authenticated` and `discovery_worker` both need EXECUTE on functions such
    as `isbn13_is_valid`.
  - TRUNCATE, REFERENCES and TRIGGER are revoked.
  - Default privileges are set to match.
  - 個別資料's `owner_full_access` policy stays.
- **`public.require_second_factor()`:**
  - Returns void. Not SECURITY DEFINER. Executable by `authenticated` and
    `service_role` only. anon gets no EXECUTE, as the spec requires, so every
    anon request fails at this check with 42501 before reaching a table. That is
    the intended outcome, and the smoke test's anon checks expect a refusal.
  - When `current_user = 'authenticated'` and
    `current_setting('request.jwt.claims', true)::jsonb ->> 'aal'` is not
    `aal2`, it raises SQLSTATE `42501` with `second factor required`, which
    PostgREST returns as 403. Other roles pass.
  - PostgREST runs it before every request, RPCs included.
- **`public.transaction_isolation()`:** returns
  `current_setting('transaction_isolation')`, for the smoke test (#8). EXECUTE
  is granted to `authenticated` only.
- **discovery_worker:** `ALTER ROLE discovery_worker LOGIN`, with no password.
  The workers connect to Postgres directly with psycopg (ADR-003 §4), not
  through PostgREST, so the role is not granted to `authenticator`. Its
  SERIALIZABLE default is the role setting from ADR-007, tested at the role
  level. How the worker containers reach `db` (a shared compose network) is the
  workers change's.
- **pgTAP:**
  - A harness check that anon holds no privilege on any object in `public`,
    naming offenders: tables, views and sequences through `has_*_privilege`,
    functions through `has_function_privilege`.
  - The `platform/api-access` scenarios, run with `SET ROLE` and
    `set_config('request.jwt.claims', …)`. The aal1 cases call
    `require_second_factor()` directly.
  - `discovery_worker` has LOGIN.
  - A grep test that no migration sets a password.

### Storage

- **Why it isn't in `supabase/migrations/`:** the Postgres image has no
  `storage` tables (checked 2026-12-06). The Storage service creates them on its
  first start.
- **Where it goes:** `supabase/storage/setup.sql`, idempotent.
  - **Buckets**, all private: `書影`, `同人誌_書影` and `結合商標`, named after
    the tables whose `image_path` points into them. Whether bucket names accept
    non-ASCII is checked first. If they don't, the buckets take the tables'
    English glossary names.
  - **Policies** on `storage.objects`: `authenticated` may select, insert,
    update and delete in those buckets when `auth.jwt() ->> 'aal' = 'aal2'`.
    anon gets nothing.
- **When it runs:** the runner applies it after the migrations, with
  `--storage`, at every deploy. It is idempotent, so that's safe.
- **Risk, checked first in the plan:** can `db:test` run the storage-api image
  once, as a migrator against the throwaway database? If so, `setup.sql` gets
  pgTAP tests. If not, only the smoke test covers it, and the plan says so.
- **`storage_check.py`:**
  - Over the tunnel, it compares the union of `image_path` from 書影,
    同人誌_書影 and 結合商標 with `storage.objects (bucket_id, name)`.
  - It prints the missing and orphaned lists, and exits 1 if either is
    non-empty.
  - Tested with pytest against fixture rows.

### Isolation (#8, #9)

- **#8:** signed in, the smoke test calls `transaction_isolation()` and expects
  `serializable`.
- **#9 (my call):** Studio and pg-meta stay at SERIALIZABLE. They run on demand
  for one user, so a 40001 just means retrying a click. ADR-007 records this.

### #11: discovery_worker's シリーズ grants (my call)

The grants are reviewed, and narrowing is deferred to the workers change, which
writes the worker and can pair the narrowing with its tests. The workers are our
own code, and the owner is the only user. A comment on #11 records this; the
issue stays open.

### Backups

- **Job:** `scripts/deploy/backup.sh`, run by DSM Task Scheduler as root at
  04:00.
- **Output:** `docker exec manga-megami-db-1 pg_dump -Fc -U postgres postgres`
  writes `/volume1/docker/manga-megami/backups/manga-YYYYMMDD.dump`.
- **Retention:** deletes every `manga-*.dump` but the newest 14, ordered by
  sorted name, not the listing order.
- **Tests:** pytest runs the script with a fake dump command and checks
  retention, including against a reversed listing.
- **Storage files** are not in the dump. DSM snapshots or Hyper Backup of the
  directory cover them, and the README says so.

### Smoke test (`scripts/deploy/smoke.py`)

- **Runs from the Mac** against the Serve URL, with the anon key and the owner's
  email, password and TOTP. `op read` supplies the password, and
  `op item get --otp` the current code.
- **Account (my call):** the owner's own account, since 1Password holds its
  TOTP. There is no second account; this replaces my earlier idea of a test
  account.
- **Checks:**
  - **Signed in at aal2:**
    - `purchase_list` reads;
    - `isbn_lookup` runs;
    - `transaction_isolation()` returns `serializable`;
    - an RPC or query shows `'25.2' < '25.10'` under `natural_sort`.
  - **As anon:** reading 体現形 is refused, and so is sign-up.
  - **At aal1** (password only): reading 体現形 is refused.
- **Output:** each check prints PASS or FAIL with its name. The script exits
  non-zero if any check fails.

### Recovery from a lost TOTP device (my call)

The TOTP secret lives in 1Password, which syncs. If the factor is lost anyway,
the owner deletes it with GoTrue's admin API (service key, on euterpe) and
enrolls again. GoTrue's recovery codes are used only if they turn out to be
enabled in this version.

### Documents

- **ADR-003:** amend §1 (Envoy, not Kong; Auth included), §2 (sign-in plus a
  second factor is the boundary), the roadmap (gluetun moves to step 4), and
  record the measured memory.
- **ADR-007:** the #8 result and the #9 decision.
- **CLAUDE.md:** the deploy commands.
- **Issues:**
  - Close #1 once the smoke test confirms ICU on the deployed image.
  - Close #6, #7, #8, #9 and #10 on merge.
  - Comment on #11.

## Left to the builder

- Which upstream Envoy routes to keep beyond `/auth/v1`, `/rest/v1` and
  `/storage/v1` on the API listener, and the Studio dashboard on the Studio
  listener.
- How the sidecar reaches Envoy (see Reaching it).
- The exact `mem_limit` values, after measuring.
- How the JWT secret and keys are generated. A short stdlib Python script is
  fine.
- The wording of the README's commands.
