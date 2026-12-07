# Design: deploy-supabase-euterpe (stub)

Replaced at step 2 (brainstorm). Until then it records what is decided and what
is open.

## Decided

- Trimmed stack: Postgres, PostgREST, Kong, Auth, Storage, imgproxy; Studio and
  pg-meta on demand; no Realtime, Analytics or Edge Functions (ADR-003 §1,
  amended).
- Tailscale only, HTTPS by Tailscale Serve (ADR-003 §2).
- gluetun moves to the workers change (owner, 2026-12-06).
- The owner runs root steps on euterpe from prepared commands (owner,
  2026-12-06).
- Auth is deployed with one account, the owner's, and sign-up disabled. `anon`
  gets no privilege in `public`; the owner works as `authenticated` (owner,
  2026-12-06; GoTrue measured at about 12–24 MB).
- Sign-in needs a second factor: TOTP, plus optional WebAuthn. Password-only
  (`aal1`) sessions get nothing. No SMS, no passkeys for now (owner, 2026-12-06;
  GoTrue v2.199.0 enrolled both factor types in a local test, and its passkey
  support is present but off).

## Open

- The migration runner: Supabase CLI's `supabase_migrations` table, or our own
  table and Python runner. How the first deploy marks the existing files.
- The storage check: query `storage.objects` in Postgres, or the Storage API.
- Whether `authenticated` keeps Supabase's default grants (including TRUNCATE)
  or gets an explicit list; whether 個別資料's `owner_full_access` stays as it
  is.
- How the owner's account is created (GoTrue admin API with the service key, run
  once on euterpe) and how the PWA keeps its session offline.
- How `aal2` is enforced: a restrictive RLS policy on every table, which needs
  RLS turned on everywhere, or a PostgREST `db-pre-request` function that
  refuses `aal1` once per request. Storage needs its own policy on
  `storage.objects`.
- The WebAuthn relying-party ID: the Tailscale Serve hostname, which ties
  enrolled keys to the machine and tailnet names.
- How the smoke test gets a TOTP code: a dedicated test account on euterpe with
  its own secret, or the owner's secret kept beside the stack.
- Recovery if the TOTP device is lost: GoTrue's recovery codes, or resetting the
  factor with the service key on euterpe.
- #9: exempt Studio and pg-meta from SERIALIZABLE (a separate login role), or
  leave them and document the retry.
- #11: narrow `discovery_worker`'s 体現形_シリーズ inserts to rows it created,
  or accept the risk.
- Where secrets live on euterpe (a root-only `.env` beside the compose file: the
  JWT secret, the service key, and the Postgres and worker passwords).
- The compose project's memory limits, and how the 1 GB target is measured.
- Kong vs. PostgREST behind Tailscale Serve directly (Storage needs Kong's
  routing, or a second Serve path).
