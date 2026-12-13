# Design: triage-page

Provisional, for Gate 1: the questions below, each with a recommendation. The
full design is brainstormed after Gate 1.

## Context

- **How the stack is reached.** The tailnet host `manga-megami` is the Tailscale
  sidecar (`ts`). Tailscale Serve terminates HTTPS and proxies `/` to envoy
  (`api-gw:8000`), which routes `/rest/v1`, `/auth/v1` and `/storage/v1`
  (`deploy/tailscale/serve.json`).
- **The rules a client must meet.** `anon` has no privilege. A session at `aal1`
  gets nothing from PostgREST (`require_second_factor`). The owner at `aal2` may
  update 個別資料, so `want` and `research` need no new grant (spec
  platform/api-access, "Triage a discovered copy").
- **The view.** `discovery_candidates` (security_invoker) lists the `pending`
  copies with no ledger source, newest first.
- **Seen ISBNs.** Discovery records an ISBN in `seen_identifier` when it creates
  the volume (`scripts/discover/create.py`). Deleting the 体現形 later therefore
  doesn't bring the volume back.
- **Foreign keys.** All are RESTRICT (ADR-001). Dismissing must delete the copy
  first, then the 体現形 (after its `体現形_シリーズ` rows), then the 巻, and
  only when nothing else refers to them.
- **The device.** An iPad or iPhone in Safari, through the Mudi 7, on the
  tailnet. The owner's TOTP is in 1Password.

## Questions for Gate 1

1. **Where are the files served from?** Recommended: Tailscale Serve itself. The
   built files are mounted read-only into the `ts` container, with a second
   handler `"/triage/": {"Path": "/srv/triage"}` beside the `/` proxy. The page
   then shares the API's origin: no CORS, no new container, no new memory on
   euterpe.
   - Rejected: a small static server (nginx or Caddy) behind envoy. It costs
     another container and more envoy configuration.
   - Rejected: envoy direct responses. They don't fit files.
   - To verify in the design: Tailscale Serve's `Path` handler serves a
     directory, with `index.html` for the directory.
2. **What is the page built with?** Recommended: no build step. That means one
   `index.html`, an ES module of a few hundred lines, CSS, and a vendored,
   pinned `supabase-js` ESM bundle with its SHA recorded. This is quick to build
   before the trip, easy to audit, and has no toolchain on euterpe.
   - Alternative: start the real PWA's stack now (for example Vite with Svelte
     or plain TypeScript). It is more work before the trip, but the code would
     carry over to step 5.
   - Recommended: no build now. The step-5 PWA can reuse the API calls and
     replace the page.
3. **What does dismiss remove?** Recommended: the copy, plus its 体現形 and 巻
   when discovery made them and nothing else uses them. The ISBN stays in
   `seen_identifier`.
   - Rejected: deleting only the copy. That leaves ownerless 体現形 and 巻 rows
     in the catalogue.
   - Rejected: a new `dismissed` status. It keeps everything, but `item_status`
     would gain a value whose only purpose is hiding rows.
   - The work happens in a `SECURITY INVOKER` function,
     `dismiss_discovered(個別資料_id)`, run at SERIALIZABLE. It refuses anything
     that isn't `pending` and ledger-less.
4. **Which actions?** Recommended: `want`, `research` and dismiss.
   - `queued` and the purchase statuses belong to the shopping list, not to
     triage.
   - Undo is a non-goal. A mistaken `want` can be set back in Studio or the
     later PWA.
5. **Language?** Recommended: Japanese labels from the glossary, with an English
   toggle stored in `localStorage`. CLAUDE.md asks for a Japanese-first UI with
   English available.

## To be designed after Gate 1

- **Sign-in flow:** `signInWithPassword`, then `mfa.challengeAndVerify` with the
  enrolled TOTP factor. Where the session lives (supabase-js `localStorage`),
  and how sign-out works.
- **The page's configuration:** the API URL is its own origin, and the anon key
  is public by design (ADR-003 §2 as amended).
- **Retries:** a 40001 retry for the status update, and the function's own
  retry.
- **Tests:**
  - pgTAP for the function;
  - a small pytest or Playwright check of the page against the local stack
    (`tests/deploy/test_stack.py`);
  - a smoke-test check for the path.
- **Deploy:** the mount in `compose.yaml`, `deploy:sync` copying `app/triage/`,
  and the README steps.
