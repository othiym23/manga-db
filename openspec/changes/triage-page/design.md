# Design: triage-page

**Gate 1 approved 2026-12-13** by the owner, with all five recommendations
below. The Gate 2 design follows the questions (D1–D8); **Gate 2 approved
2026-12-13**.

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

## Gate 1 notes (settled in D1–D8)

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

## Amendment 2026-12-13 (after Gate 3)

The owner asked for `queued` as a fourth action (label 後で / "Later"),
overriding question 4's recommendation: when starting a series they mark volume
1 `want` and the later volumes `queued`, a triage decision, not a shopping-list
one. It behaves like `want` and `research` (pending-only update, D4) and needs
no schema change. Plan Task 3b implements it.

## Gate 2 design

### D1. Serving: Tailscale Serve's directory handler

`deploy/tailscale/serve.json` gains a second handler beside the proxy:

```json
"Handlers": {
  "/triage/": { "Path": "/srv/triage" },
  "/": { "Proxy": "http://api-gw:8000" }
}
```

The `ts` service mounts `./triage:/srv/triage:ro`. Verified against the source
of the version we run (tailscale v1.106.4, `ipn/ipnlocal/serve.go` lines
1327–1390, read 2026-12-13), not against a live server:

- A directory is served by Go's `http.FileServer` through an `os.Root`, so
  `/triage/` gets `index.html`, and the Content-Type comes from the file
  extension (`.js` is `text/javascript`, `.css` is `text/css`).
- The mount prefix is stripped, and `/triage` (no slash) is matched to the
  `/triage/` handler, which redirects it to `/triage/` (`getServeHandler` and
  `serveFileOrDirectory`, v1.106.4). The page's address in the README and the
  spec is `/triage`; the live redirect is checked at deploy.
- Symlinks that leave the directory, and absolute symlinks, are refused. The
  directory is checked on each request, so a missing one is a 404, not a startup
  failure.
- The longest mount wins, so everything outside `/triage/` still goes to envoy.

The page and the API share one origin. That means no CORS, and the session token
never crosses origins. The sidecar's 96 MiB limit is unchanged: it now also
serves a few static files.

### D2. Files and configuration

```text
app/triage/
  index.html      markup, labels in both languages, the credit line
  triage.js       ES module: sign-in, list, actions (no framework)
  triage.css      one column, large touch targets, dark mode
  vendor/supabase.js        supabase-js UMD build, pinned (version and
                            sha256 recorded in vendor/README.md)
  config.js       NOT in git: export const anonKey = "…"
```

- **No build step** (Gate 1, question 2). The vendored file is the published
  `@supabase/supabase-js` UMD bundle at a pinned version. A pytest checks its
  sha256 against `vendor/README.md`, so it can't change unnoticed.
- **The anon key.** The page needs it, and it opens nothing (ADR-003 §2 as
  amended), but it isn't committed. `config.js` is gitignored, and on euterpe it
  is written once, by a root step the owner runs, from `ANON_KEY` in `.env` (the
  README gives the one-line command). `deploy:sync` has no `--delete`, so later
  syncs leave it alone. The API URL is the page's own origin.
- **`deploy:sync`** adds `app/triage` to its rsync sources. It lands at
  `/volume1/docker/manga-megami/triage/`, which is what the compose mount names.
  `config.js` is excluded from the copy.

### D3. Sign-in to aal2

1. If there is no session: the password form (email and password), then
   `auth.signInWithPassword`.
2. Then `auth.mfa.getAuthenticatorAssuranceLevel()`. If `nextLevel` is `aal2`
   and `currentLevel` isn't, the page shows the code field.
   `auth.mfa.listFactors()` gives the verified TOTP factor, and
   `auth.mfa.challengeAndVerify({factorId, code})` checks the code.
3. Only at `currentLevel === 'aal2'` does the page load the list. An `aal1`
   session sees the code field and nothing else, and PostgREST would refuse it
   anyway (`require_second_factor`).
4. The session lives in supabase-js's default `localStorage`, and the client
   refreshes it. A sign-out button calls `auth.signOut()`.
5. The code field uses `autocomplete="one-time-code"` and `inputmode="numeric"`,
   so 1Password on iOS can fill it.

No account without a factor can sign in to this page: if `listFactors` finds no
verified TOTP factor, the page says so and points to `owner_mfa.py`.

### D4. The list and the actions

- **Read:**
  `from('discovery_candidates').select('*').order('created_at', {ascending: false})`.
  Each row is one card: 著作の優先タイトル large; then edition, 巻次, release
  date, publisher and ISBN; then three buttons.
- **`want` / `research`:** `from('個別資料').update({status})`, filtered by
  `.eq('id', …).eq('status', 'pending')` and `.select('id')`. One row back means
  done, and the card leaves. No row back means the copy was already triaged
  elsewhere (Studio, another tab): the card leaves with a note. Requiring
  `pending` keeps a stale tap from overwriting a later decision.
- **Dismiss:** a `confirm()` naming the title and 巻次, then
  `rpc('dismiss_discovered', {p_copy_id})` (D5).
- **Errors:** any refused call leaves the card in place, with the error message
  on the card. SQLSTATE `40001` is retried up to three times, as ADR-007 asks of
  clients. Other errors are not retried.
- **Refresh:** a reload button, and a reload whenever the page becomes visible
  again (`visibilitychange`). No polling.
- **Empty state:** 「候補はありません」 / "No candidates".

Sketch (iPhone width):

```text
┌──────────────────────────────┐
│ 新刊候補 (3)        ⟳  EN  ⎋ │
├──────────────────────────────┤
│ しっぽと逆鱗                  │
│ 通常版 · 第3巻 · 2026-12-11   │
│ 講談社 · 9784065460795        │
│ [ 欲しい ] [ 調べる ] [ 見送り ]│
├──────────────────────────────┤
│ …                            │
├──────────────────────────────┤
│ Uses the NDL Search API …    │
└──────────────────────────────┘
```

### D5. `dismiss_discovered`

Migration `<timestamp>_triage_dismissal.sql`:

```sql
dismiss_discovered(p_copy_id integer) RETURNS jsonb
  LANGUAGE plpgsql SECURITY INVOKER SET search_path = public, pg_temp
```

In order:

1. Lock the copy (`SELECT … FOR UPDATE`). Missing: raise `P0002`. Not `pending`,
   or `is_loaded_manifestation(its 体現形)`: raise `55000` ("not a discovered
   copy awaiting triage"), and delete nothing.
2. Delete the copy.
3. If no other 個別資料 has that 体現形: in a sub-block, delete the 体現形's
   `体現形_シリーズ` rows and then the 体現形. If something else still refers to
   it (a cover, a credit, a lookup attempt), the RESTRICT key raises `23503`.
   The sub-block catches it and rolls back to its start, so the
   体現形 and its series links stay. This saves listing every referencing table,
   and stays right as tables are added.
4. If the 体現形 went, the 巻 has no other 体現形, and the ledger has no source
   for it: delete it the same way, in a sub-block that keeps it on `23503`. A
   new helper, `is_loaded_volume(巻_id)`, does the ledger check. It is SECURITY
   DEFINER, like `is_loaded_manifestation`, because the owner can't read
   `ingest`.
5. Return `{"体現形": deleted?, "巻": deleted?}`. The page ignores this. The
   tests read it.

- **Untouched:** `seen_identifier`, so the ISBN stays seen; `discovery_source`,
  which belongs to the 表現形, not the volume; and `discovery_harvest`.
- **Runs as the caller.** The owner already has DELETE on these tables (API
  access migration). The function adds no privilege; it only puts the steps in
  order inside one transaction. PostgREST runs it SERIALIZABLE (spec
  platform/api-access, "API requests run serializable").
- **Grants:** EXECUTE revoked from PUBLIC, `anon`, `service_role` and
  `discovery_worker`, and granted to `authenticated`. `is_loaded_volume` follows
  `is_loaded_manifestation`'s grants.
- **Comments** cite the spec and this design. The new function is listed where
  `000_harness` checks SECURITY DEFINER functions, if it keeps such a list.

### D6. Language

- **Japanese is the default.** An `EN` toggle swaps every label from one table
  in `triage.js`. The choice is kept in `localStorage`. `<html lang>` follows
  the toggle.
- **Labels:** 新刊候補, 書名, 版, 巻次, 発売日, 出版社, ISBN, 欲しい
  (`want`), 調べる (`research`), 見送り (dismiss), サインイン, 確認コード,
  サインアウト. The data labels are glossary terms. The button words are my
  call, for the owner to change at review.
- **Edition:** `edition_type` values are shown through a small label map, with
  the raw value as the fallback.
- **The credit line** is the D13 text, verbatim: "Uses the NDL Search API
  (国立国会図書館サーチ). Forthcoming-book data from 出版情報登録センター
  (JPRO)." It is shown in both languages, because it is a credit, not a label.

### D7. Tests

| Scenario                                        | Test                                                                                |
| ----------------------------------------------- | ----------------------------------------------------------------------------------- |
| api-access: Dismissal removes the volume        | pgTAP `200_triage_dismissal.test.sql`                                               |
| api-access: A shared 体現形 is kept             | pgTAP, same file                                                                    |
| api-access: A loaded copy cannot be dismissed   | pgTAP, same file (both the ledger case and a `want` copy)                           |
| api-access: Other roles cannot dismiss          | pgTAP (`anon`, `discovery_worker`), plus the stack test (`aal1`)                    |
| triage-page: Password alone shows nothing       | `tests/deploy/test_stack.py` (stack, Playwright WebKit)                             |
| triage-page: Candidates listed at aal2          | same file                                                                           |
| triage-page: Marking a candidate wanted         | same file                                                                           |
| triage-page: Dismissing a candidate             | same file                                                                           |
| triage-page: A failed write keeps the candidate | same file (route the PATCH to a 500 reply)                                          |
| triage-page: Credit line present                | same file                                                                           |
| deployment: Page served                         | `tests/deploy/test_smoke.py` (new check, faked reply) and `deploy:smoke` on euterpe |
| deployment: Page missing fails the smoke test   | `tests/deploy/test_smoke.py`                                                        |

- **Page tests:** `pytest-playwright` with **WebKit**, the engine of Safari on
  iPad and iPhone. They are a new dev dependency, plus a one-time
  `playwright install webkit` of about 100 MB. The tests run under the existing
  `stack` marker, against the stack fixture and its TOTP owner. The local stack
  has no Tailscale sidecar, so the test opens
  `http://127.0.0.1:<api-gw>/triage/` and answers `/triage/*` from `app/triage/`
  with `page.route`. That keeps one origin, as on euterpe. It writes its own
  `config.js` with the test stack's anon key.
- **Also:**
  - The vendored bundle's sha256 is checked (D2).
  - `test_compose.py` asserts the serve handler and the read-only mount.
  - `test_deploy_tasks.py` asserts `deploy:sync` copies `app/triage` but not
    `config.js`.
- **Not covered automatically:** the real TOTP fill on iOS, and Tailscale
  Serve's file handler itself. Both are checked by hand at deploy (D8), and
  `deploy:smoke` then covers the served path for good.

### D8. Deploy

1. `deploy:migrate` (dry-run first, one line) for the dismissal migration.
2. `deploy:sync`. Then the owner, as root on euterpe: write `triage/config.js`
   from `.env` (the README command), and `docker compose up -d ts` to reload the
   serve config.
3. Check `deploy:smoke`, and that `curl -sI …/triage/triage.js` reports
   `text/javascript`.
4. On the iPad, through the tailnet: sign in, enter the TOTP code from
   1Password, mark one real candidate `want`, and check it on the purchase list.

## Risks

- **Tailscale Serve file handling** is verified from source, not live. If
  `/triage/` misbehaves on euterpe, the fallback is a static handler in envoy's
  place: a small `static-web-server` container behind envoy, about 10 MiB. It
  costs one more service, and it doesn't need a respec.
- **iOS Safari storage:** WebKit may clear `localStorage` for a site unused for
  7 days. That costs a sign-in, not data.
- **Playwright in a dev dependency** grows the local toolchain. CI doesn't run
  `stack` tests, so CI is unaffected.
- **Ownership by RESTRICT:** a 体現形 the owner attached something to after
  discovery (a cover, say) is kept on dismissal. That is the safe side, but the
  catalogue keeps an unowned volume. Such leftovers are rare and visible in
  Studio.
