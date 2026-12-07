# Proposal: deploy-supabase-euterpe

## Why

The owner leaves for Japan around 2026-12-25. Shopping with 漫画女神 there needs
a database that is reachable on the trip, and the loaders, the workers and the
PWA (ADR-003 roadmap steps 3–5) all need it as their target. This is roadmap
step 2.

The schema is finished enough to deploy: the NCR2018 model, discovery
bookkeeping and the ADR-008 names are merged. Six issues (#6–#11) were deferred
to "the deployment change". The most serious is #7: today `anon` can write to
almost every table. ADR-003 left out Supabase Auth, which would make `anon`'s
grants the only boundary inside the tailnet. A measurement on 2026-12-06 showed
Auth (GoTrue v2.199.0) uses about 12 MB idle and 24 MB after 200 logins. The
owner decided to include it, so the owner's signed-in session becomes the
boundary and `anon` gets nothing.

## What Changes

- **A trimmed Supabase stack on euterpe** under Docker Compose (ADR-003 §1):
  - Postgres (`supabase/postgres:17.12.0.006`, the image `db:test` uses),
    PostgREST, Kong, Auth (GoTrue), Storage and imgproxy.
  - Studio and pg-meta start only on demand.
  - No Realtime, Analytics or Edge Functions.
  - Auth has one account, the owner's, created on euterpe. Sign-up is then
    disabled, and no mail server is configured.
  - The compose file and its config live in the repo. Secrets live only on
    euterpe.
- **Reachable only over Tailscale**, with HTTPS from Tailscale Serve. No port is
  published on the LAN or the internet. The tailnet and the owner's sign-in are
  two separate layers.
- **A deploy procedure:**
  - Copy the repo's deploy files to euterpe with rsync.
  - The owner runs the root steps (`sudo docker compose …`) from commands this
    change prepares (owner decision, 2026-12-06).
  - Migrations are applied by a runner that records what it has applied and
    applies only new files, in name order.
- **API access (#6, #7, #10, #11):**
  - `anon` has no privilege on any table, view, sequence or function in
    `public`. A schema check fails if it gains one. So the anon key, which ships
    in the PWA, opens nothing.
  - The owner's signed-in session runs as `authenticated`. It reads and writes
    the collection, and 個別資料's existing `owner_full_access` policy covers it
    (#6).
  - Signing in takes a password and a second factor: TOTP from an authenticator
    app, with WebAuthn (Face ID / Touch ID) as an optional second factor. A
    session that signed in with only a password (Supabase's `aal1`) gets nothing
    from the database or Storage; the checks look for `aal2`. SMS factors and
    passwordless passkeys are not enabled.
  - Storage buckets are readable and writable by `authenticated` only.
  - `discovery_worker` can log in with a password set on euterpe (#10).
  - Its シリーズ-membership grants are reviewed for narrowing (#11).
- **Isolation (#8, #9):**
  - A live check that PostgREST requests run SERIALIZABLE.
  - A decision on Studio and pg-meta, which connect as `postgres` and don't
    retry on 40001.
- **Operations:**
  - A nightly `pg_dump` to `/volume1`, keeping 14 days.
  - A storage check that lists image paths with no object, and objects no row
    names (ADR-003 roadmap step 2).
  - A smoke test run against the live stack.
  - A measurement of the stack's memory against ADR-003's 1 GB target.
- **#1:** confirm ICU and the `natural_sort` collation on the deployed image,
  then close the issue.
- **ADR-003 is amended** (owner decisions, 2026-12-06):
  - §1 and §2: Auth is deployed, and the owner, signed in with a second factor,
    is the API's boundary instead of `anon`.
  - Roadmap: gluetun and the Mullvad JP egress move to the workers change
    (roadmap step 4), because only the workers use them.

## Non-goals

- gluetun, Mullvad, and any request to publisher or retailer sites (the workers
  change).
- Loading Airtable data (roadmap step 3) and the PWA (step 5).
- Multi-user access, sign-up, email (magic links, password reset), and public
  internet exposure.
- Off-site backups. The dump stays on euterpe's RAID until cutover; Airtable
  stays the source of truth until then (ADR-003 step 3).

## Capabilities

### New Capabilities

- `platform/api-access`: what each database role (`anon`, `authenticated`,
  `discovery_worker`) may do through the API, sign-in, and the isolation level
  requests run at.
- `platform/deployment`: the deployed stack, how migrations reach it, backups,
  the storage check and the smoke test.

### Modified Capabilities

None. `catalog/discovery-bookkeeping` keeps its requirements: the role's grants
change, not its behaviour, unless the #11 review narrows them. If it does, the
design step adds a delta.

## Japanese identifiers

None new. The proposal names existing tables only.

## Impact

- New: `deploy/` (the compose file, the Kong config, `.env.example`, and a
  README with the owner's root commands), `scripts/deploy/` (the migration
  runner, the storage check, and the backup and smoke scripts), and their tests.
- A new migration for grants and the `discovery_worker` login. It sets no
  password: passwords are set on euterpe.
- pgTAP tests for the grants. The `000_harness` checks gain an "anon has no
  privilege in public" check.
- `mise.toml` tasks for deploying, the smoke test and the storage check.
- ADR-003 (amendment), ADR-007 (#8, #9 findings), CLAUDE.md (deploy commands),
  `docs/domain/source-access.md` unchanged.
- Issues: #1, #6, #7, #8, #9, #10, #11.
- On euterpe: new containers, a Tailscale Serve entry, a cron job, and about 1
  GB of memory (Auth adds about 25 MB). About 15 GB was available on 2026-12-06.
