# Proposal: triage-page

## Why

The discovery worker (`discovery-workers`, live on euterpe since 2026-12-13)
adds new volumes every night as `pending` 個別資料. During the Japan trip, from
about 2026-12-25, the owner needs to sort them from an iPad or iPhone. That
means marking the wanted ones `want`, so they reach the shopping list, and
dismissing the rest. Studio, today's only editing surface, is reached through an
SSH tunnel from a Mac and isn't on the tailnet (ADR-003). Issue #70 asks for a
minimal triage page, the first slice of the roadmap's step 5 PWA.

## What Changes

- **A mobile-friendly page** on the tailnet host `manga-megami` lists the
  `discovery_candidates` view: 著作 title, edition, 巻次, release date,
  publisher and ISBN, newest first.
- **Sign-in** uses the owner's password, then their TOTP code. The page works
  only once the session reaches `aal2`, as the API already requires (spec
  platform/api-access).
- **Each candidate** can be set to `want`, `queued` or `research`, or dismissed.
  (`queued` added 2026-12-13 at the owner's request, after Gate 3: starting a
  series means volume 1 `want` and the rest `queued`.) Dismissing removes the
  discovered copy, and with it the 体現形 and 巻
  discovery made for it when nothing else uses them. The ISBN stays recorded as
  seen, so discovery doesn't add it again.
- **A database function performs the dismissal** in one SERIALIZABLE
  transaction, so the page never leaves half a volume behind.
- **The page is static files** served on the same tailnet origin as the API, so
  it needs no CORS and no new exposure.
- **The page shows the NDL credit line** for data from NDL Search and JPRO.
- **The smoke test checks the page is served**, and that it shows no candidates
  without a second factor.

## Capabilities

### New Capabilities

- `client/triage-page`: the page. It covers sign-in to `aal2`, the candidate
  list, the status actions and dismissal, the credit line, and Japanese-first
  labels.

### Modified Capabilities

- `platform/api-access`: the owner at `aal2` may dismiss a discovered copy
  through the new function; other roles may not.
- `platform/deployment`: the page is served on the tailnet host, and the smoke
  test covers it.

## Impact

- **New files:** `app/triage/` holds the page (HTML, one JS module, CSS, and a
  vendored `supabase-js`). The design settles whether a build step is needed.
- **Schema:** one migration for the dismissal function, with its grants, pgTAP
  tests, and a regenerated `manga.sql`.
- **Deploy:** the Tailscale Serve configuration, the compose mount, the
  `deploy:sync` file list, README steps and `scripts/deploy/smoke.py`.
- **Memory on euterpe:** nothing new runs if the Tailscale sidecar serves the
  files itself (design question 1).

## Relies on / affects

- **ADR-003:**
  - §2 as amended (owner at `aal2`, `anon` opens nothing, Tailscale Serve
    HTTPS);
  - §3 (the PWA, of which this is the first slice);
  - the roadmap (step 5, started early for the trip).
- **ADR-007:** SERIALIZABLE writes, retried on 40001.
- **ADR-001:** RESTRICT foreign keys, which the dismissal deletes in order.
- **`discovery-workers`:**
  - design D12, the `discovery_candidates` view;
  - design D13, the NDL credit line;
  - the `seen_identifier` record that stops rediscovery.
- **Specs:** `platform/api-access` and `platform/deployment`.
- **`docs/domain/glossary.md`:** the UI labels use its terms (巻次, 体現形 and
  others). No new schema identifier is Japanese unless the glossary has it.

## Non-goals

- The full PWA: no offline cache, write queue, barcode scanning or purchase
  list. Those are step 5.
- Promoting discovered copies to `want` automatically (#17).
- Editing anything about a candidate except its status: no title, ISBN or date
  fixes.
- Publishing Studio on the tailnet. That was the fallback in #70, and this page
  replaces it.
- WebAuthn sign-in. TOTP is enough for the trip.
