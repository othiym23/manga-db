# triage-page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** A phone-friendly page at `https://manga-megami.<tailnet>/triage/`. The
owner signs in with a password and TOTP, then keeps discovered volumes as `want`
or `research`, or dismisses them. It is ready before the trip.

**Architecture:** Static files (HTML, one ES module, CSS, and a vendored
supabase-js UMD bundle) served by the Tailscale sidecar's directory handler, on
the API's own origin (design D1–D2). Reads and status changes go through
PostgREST as the owner at `aal2`. Dismissal is one SECURITY INVOKER function
(D5).

**Tech Stack:** PostgreSQL 17 and pgTAP; vanilla JS with supabase-js (UMD,
pinned); Tailscale Serve; Python 3.14 pytest, with pytest-playwright (WebKit)
for the page.

**Spec:** `openspec/changes/triage-page/specs/` (binding: client/triage-page,
platform/api-access, platform/deployment), plus `design.md` (D1–D8) and
`proposal.md`.

## Global Constraints

- **Migrations:** `supabase/migrations/20261213000400_triage_dismissal.sql`.
  000300 belongs to the authority-lookup-attempts change. Never edit a deployed
  migration (ADR-005). Regenerate `manga.sql` with `mise run db:dump`.
- **pgTAP file:** `supabase/tests/200_triage_dismissal.test.sql`. 190 belongs to
  authority-lookup-attempts.
- **Function names:** `dismiss_discovered(p_copy_id integer) RETURNS jsonb` and
  `is_loaded_volume(巻_id integer) RETURNS boolean` (design D5).
- **SQLSTATEs:** `P0002` for a missing copy, and `55000` for a copy that isn't a
  pending discovery candidate.
- **The credit line, verbatim:** "Uses the NDL Search API
  (国立国会図書館サーチ). Forthcoming-book data from 出版情報登録センター
  (JPRO)."
- **Labels (D6):**
  - 新刊候補, 書名, 版, 巻次, 発売日, 出版社, ISBN;
  - buttons 欲しい (`want`), 後で (`queued`), 調べる (`research`), 見送り
    (dismiss);
  - サインイン, 確認コード, サインアウト;
  - 候補はありません / "No candidates".
- **The anon key** is never committed. `app/triage/config.js` is gitignored.
- **Secrets:** never read `.env` or print a DSN with a password. No live NDL
  requests.
- **VCS:** commit with jj only. If `jj commit` hasn't finished after about a
  minute, stop and report "not committed". Format with `mise run format`.

## Review Focus

1. **A double tap or a second tab:** `want` on a copy that is no longer
   `pending` must not overwrite it, and the card leaves with a note. Test:
   `test_triage_stale_copy_is_not_overwritten` (Task 3).
2. **Dismissing a volume the owner has since enriched** (a 書影 row on the
   体現形): the copy goes, and the 体現形, its series link and the 巻 stay.
   Test: pgTAP "enriched 体現形 kept" (Task 1).
3. **A 巻 from the Airtable load** under a discovered 体現形 is kept even when
   nothing else refers to it. Test: pgTAP "loaded 巻 kept" (Task 1).
4. **A session that has expired or dropped to `aal1`** while the page was open:
   the next action shows the code field again rather than a raw error. Test:
   `test_triage_aal1_session_asks_for_code` (Task 3), which signs in with the
   password only and reloads.
5. **An empty list** shows 候補はありません, not a blank page. Test: asserted in
   `test_triage_lists_candidates_at_aal2` before any candidate is inserted (Task
   3).

---

### Task 1: `dismiss_discovered`

**Files:**

- Create: `supabase/migrations/20261213000400_triage_dismissal.sql`
- Create: `supabase/tests/200_triage_dismissal.test.sql`
- Modify: `manga.sql` (via `mise run db:dump`), and
  `supabase/tests/000_harness.test.sql` only if it lists SECURITY DEFINER
  functions

**Interfaces:**

- Consumes: `is_loaded_manifestation(integer)`, `seen_identifier`, the discovery
  tables (`20261213000100_discovery_workers.sql`).
- Produces: `dismiss_discovered(p_copy_id integer) RETURNS jsonb`, which returns
  `{"体現形": bool, "巻": bool}` for whether each was deleted. EXECUTE goes to
  `authenticated` only.

- [ ] **Step 1: Write `200_triage_dismissal.test.sql`** (one transaction). Build
      fixtures the way `180_discovery_workers.test.sql` does: a
      表現形, then a 巻, a 体現形 with an ISBN, a `体現形_シリーズ` row, a
      `pending` 個別資料, and the ISBN in `seen_identifier`. Run as
      `authenticated` with `aal2` claims, using 180's role-switching helper.
      Assertions:
  - "Dismissal removes the discovered volume": the result is
    `{"体現形": true, "巻": true}`; the copy, the 体現形, the 巻 and the
    `体現形_シリーズ` row are gone; `seen_identifier` still has the ISBN.
  - "A shared 体現形 is kept": with a second copy on the 体現形, the result is
    `{"体現形": false, "巻": false}` and only the first copy is gone.
  - "Enriched 体現形 kept" (Review Focus 2): with a `書影` row on the 体現形,
    the result is `{"体現形": false, "巻": false}`; the copy is gone; the
    体現形, its series row and the 巻 remain.
  - "Loaded 巻 kept" (Review Focus 3): with an `ingest.load_source` row for
    the 巻 (target_table `巻`, target_key `{"id": …}`), the result is
    `{"体現形": true, "巻": false}`.
  - "A loaded copy cannot be dismissed": `throws_ok` `55000` for a copy whose
    体現形 has a ledger row, and for a `want` copy. Afterwards the counts are
    unchanged.
  - A missing id: `throws_ok` `P0002`.
  - "Other roles cannot dismiss": `function_privs_are` shows EXECUTE for
    `authenticated` only; `anon`, `discovery_worker` and `service_role` have
    none; and `throws_ok` `42501` when called as `anon` and as
    `discovery_worker`.
  - `is_loaded_volume` grants match `is_loaded_manifestation`'s: `authenticated`
    and `discovery_worker`.
- [ ] **Step 2: Run `mise run db:test`.** Expected: 200 fails (no such
      function).
- [ ] **Step 3: Write the migration** per design D5:
  - plpgsql, `SECURITY INVOKER`, `SET search_path = public, pg_temp`;
  - lock the copy `FOR UPDATE`;
  - put each of steps 3 and 4 in a
    `BEGIN … EXCEPTION WHEN foreign_key_violation THEN … END` sub-block;
  - `is_loaded_volume` is SECURITY DEFINER, with search_path
    `public, ingest, pg_temp`;
  - comments cite "spec platform/api-access; design D5";
  - grants as in Interfaces. Then run `mise run db:dump`.
- [ ] **Step 4: Run `mise run db:test` and `mise run check:sql`.** Expected:
      everything passes.
- [ ] **Step 5: Commit:**
      `feat(schema): dismiss_discovered for the triage     page`.

### Task 2: The page

**Files:**

- Create: `app/triage/index.html`, `app/triage/triage.js`,
  `app/triage/triage.css`, `app/triage/vendor/supabase.js`,
  `app/triage/vendor/README.md`
- Modify: `.gitignore` (add `app/triage/config.js`)
- Create: `tests/app/test_triage_vendor.py`

**Interfaces:**

- Consumes: `dismiss_discovered` (Task 1), the `discovery_candidates` view, and
  `個別資料`.
- Produces:
  - `index.html` loads `vendor/supabase.js` (classic script), then `config.js`
    and `triage.js` as modules.
  - `config.js` must be `export const anonKey = "<key>";`. Task 3's test and the
    README write it.
  - DOM hooks used by the Task 3 tests:
    - `#signin` (form with `input[name=email]`, `input[name=password]`);
    - `#otp` (form with `input[name=code]`);
    - `#list`, where each card is `article.candidate[data-copy-id]` with buttons
      `button[data-action=want|research|dismiss]` and an error slot `.error`;
    - `#empty`, `#credit`, `#lang` (the toggle) and `#signout`.

- [ ] **Step 1: Vendor supabase-js.** Download the UMD build of the latest
      `@supabase/supabase-js` 2.x (`dist/umd/supabase.js`) from the npm registry
      tarball (`npm pack`, or the registry URL). Commit it unmodified. In
      `vendor/README.md`, record the version, the source URL and its sha256.
- [ ] **Step 2: Write `test_triage_vendor.py`:**
  - `test_vendored_supabase_matches_readme`: the sha256 of
    `app/triage/vendor/supabase.js` equals the one in `vendor/README.md`.
  - `test_page_has_credit_line`: `index.html` contains the credit line (Global
    Constraints) verbatim, after whitespace normalisation.
  - `test_config_js_ignored`: `git check-ignore app/triage/config.js` exits 0.
    Run them. Expected: the credit test fails, since there's no `index.html`
    yet.
- [ ] **Step 3: Write the page** per design D3, D4 and D6:
  - sign-in to `aal2`;
  - `getAuthenticatorAssuranceLevel()` on every load, and again after any
    PostgREST 401 or 403, which sends the page back to `#otp` (Review Focus 4);
  - the list ordered by `created_at` descending;
  - `want` and `research` as a filtered update that requires `pending`, plus
    `.select('id')`; zero rows means the card leaves with 「他で処理済み」 /
    "Already handled elsewhere";
  - dismiss with `confirm()`, then `rpc('dismiss_discovered', {p_copy_id})`;
  - SQLSTATE `40001` retried up to three times;
  - errors in the card's `.error`, and the card stays;
  - the EN toggle and the `edition_type` label map;
  - a reload on `visibilitychange`.
- [ ] **Step 4: Run** `uv run --locked pytest tests/app -q` and
      `mise run check`. Expected: everything passes. Then open the page in a
      browser against nothing: it should load with no console errors except the
      failed sign-in fetch.
- [ ] **Step 5: Commit:** `feat(app): triage page`.

### Task 3: Page tests against the local stack

**Files:**

- Modify: `pyproject.toml` and `uv.lock` (dev dependency `pytest-playwright`)
- Modify: `tests/deploy/test_stack.py`

**Interfaces:**

- Consumes: Task 2's DOM hooks and `config.js` contract; the `stack`, `owner`
  and `fresh_code` fixtures in `test_stack.py`.

**Ruling:** the page tests live in `test_stack.py` itself, because the `stack`
fixture is module-scoped. A separate file would bring up a second stack, which
takes minutes.

- [ ] **Step 1: Add the dependency:** `uv add --dev pytest-playwright`, then
      `uv run playwright install webkit`. Note in `tests/deploy/README` or the
      module docstring that the stack tests need WebKit installed.
- [ ] **Step 2: Write the tests.** A fixture `triage_page(stack, owner, page)`:
  - routes `http://127.0.0.1:18000/triage/**` to files under `app/triage/`;
  - serves `config.js` from memory with `stack["keys"]["ANON_KEY"]`;
  - opens `/triage/` in WebKit. Candidates are inserted with SQL as postgres:
    a 表現形 → 巻 → 体現形 → `pending` 個別資料, with `created_at` set so their
    order is known.

  The tests:
  - `test_triage_password_alone_shows_nothing`: fill `#signin`; `#otp` is
    visible; `#list` has no `article.candidate`.
  - `test_triage_aal1_session_asks_for_code` (Review Focus 4): sign in with the
    password, reload, and `#otp` is visible again.
  - `test_triage_lists_candidates_at_aal2`:
    - before any insert, `#empty` reads 候補はありません (Review Focus 5);
    - insert two, enter `fresh_code(owner)` and reload: two cards, the newer
      first, each showing its title, 巻次 and ISBN.
  - `test_triage_want_sets_status`: click `want`; the card is gone, and the
    個別資料's status in SQL is `want`.
  - `test_triage_dismiss_removes_candidate`: accept the confirm dialog and click
    dismiss; the card is gone; the 個別資料 is gone; `seen_identifier` still has
    the ISBN.
  - `test_triage_failed_write_keeps_candidate`: route
    `PATCH **/rest/v1/個別資料*` to a 500 with a PostgREST error body; click
    `want`; the card stays, and its `.error` is non-empty.
  - `test_triage_stale_copy_is_not_overwritten` (Review Focus 1): set the status
    to `research` in SQL after the list loads, then click `want`; the card
    leaves with 他で処理済み, and the status in SQL is still `research`.
  - `test_triage_credit_line` (the client "Credit line present" scenario):
    `#credit` contains the verbatim credit line.
  - `test_triage_aal1_cannot_dismiss`: with an `aal1` token, POST
    `/rest/v1/rpc/dismiss_discovered` with `requests` → refused (the api-access
    "Other roles cannot dismiss" scenario, aal1 part).

  Sign in once per test with `fresh_code`, which waits for a new 30 s window. If
  wall time matters, share one signed-in browser context across the tests that
  need `aal2`.

- [ ] **Step 3: Run**
      `uv run --locked pytest -m stack tests/deploy/test_stack.py -k triage`.
      Expected: everything passes. If a test fails because the page is wrong,
      fix it in `app/triage/`, and say so in the report.
- [ ] **Step 4: Commit:** `test(app): triage page against the local stack`.

### Task 3b: The `queued` action (owner amendment, 2026-12-13)

**Files:**

- Modify: `app/triage/index.html`, `app/triage/triage.js` (labels, the button)
- Modify: `tests/deploy/test_stack.py`

**Interfaces:**

- Consumes: Task 2's pending-only status update and DOM hooks; Task 3's
  `triage_page` fixture and candidate helpers.
- Produces: a fourth button `button[data-action=queued]`, labelled 後で /
  "Later", placed between 欲しい and 調べる.

- [ ] **Step 1: Write `test_triage_queued_sets_status`** (scenario "Queuing a
      later volume"): click `queued`; the card is gone, and the 個別資料's
      status in SQL is `queued`.
- [ ] **Step 2: Run**
      `uv run --locked pytest -m stack     tests/deploy/test_stack.py -k triage_queued`.
      Expected: it fails (no such button).
- [ ] **Step 3: Implement** the button through the same update path as `want`
      and `research`, with the label in both languages.
- [ ] **Step 4: Run**
      `uv run --locked pytest -m stack     tests/deploy/test_stack.py -k triage`
      and `mise run check`. Expected: everything passes.
- [ ] **Step 5: Commit:** `feat(app): queued action on the triage page`.

### Task 4: Serving, smoke test and docs

**Files:**

- Modify:
  - `deploy/tailscale/serve.json` (the handler, design D1)
  - `deploy/compose.yaml` (`ts` gains the mount `./triage:/srv/triage:ro`)
  - `mise.toml` (`deploy:sync`: add `app/triage` to the sources and
    `--exclude=config.js`)
  - `scripts/deploy/smoke.py` (a new check)
  - `tests/deploy/test_compose.py`, `tests/deploy/test_deploy_tasks.py` and
    `tests/deploy/test_smoke.py`
  - `tests/deploy/test_stack.py` (`test_smoke_passes` skips the new check)
  - `deploy/README.md` (the steps in design D8)
  - `README.md` (one line on the page and its URL)

**Interfaces:**

- Produces: the smoke check `("triage page served", triage_page_served)`. It
  GETs `/triage/` with no auth and expects a 200 and the credit line, then GETs
  `/triage/triage.js` and expects a 200 with a Content-Type starting
  `text/javascript`.

- [ ] **Step 1: Write the failing tests:**
  - `test_compose.py::test_triage_served_by_ts`:
    - `serve.json`'s handlers map `/triage/` to `{"Path": "/srv/triage"}` and
      `/` to the api-gw proxy;
    - `ts`'s volumes include `./triage:/srv/triage:ro` (after compose
      normalisation: target `/srv/triage`, `read_only: true`).
  - `test_deploy_tasks.py::test_sync_copies_triage_not_config`: the
    `deploy:sync` run line includes `app/triage` and `--exclude=config.js`.
  - `test_smoke.py`:
    - `test_triage_page_missing_fails`: FakeAPI answers `/triage/` with a 404;
      the run exits 1, and the output names "triage page served".
    - `test_triage_js_wrong_type_fails`: `text/plain` fails.
    - Extend FakeAPI's defaults so `test_all_pass_exits_zero` still passes.
    - Extend `test_check_names` with the new name.
- [ ] **Step 2: Run** `uv run --locked pytest tests/deploy -q -m "not stack"`.
      Expected: the new tests fail.
- [ ] **Step 3: Implement** the serve handler, the mount, the sync change and
      the smoke check (appended to `CHECKS`). Make `test_smoke_passes` pass
      `skip=frozenset({"triage page served"})`, with a comment: the local stack
      has no Tailscale sidecar, and the page tests cover the page. Write the
      README steps from design D8, including the one-line root command that
      writes `triage/config.js` from `ANON_KEY` in `.env` without printing it.
      For example:
      `sudo sh -c 'umask 022; printf "export const anonKey = \"%s\";\n" "$(sed -n "s/^ANON_KEY=//p" .env)" > triage/config.js'`
- [ ] **Step 4: Run** `uv run --locked pytest -q -m "not stack"` and
      `mise run check`, then
      `uv run --locked pytest -m stack     tests/deploy/test_stack.py` once, as
      CLAUDE.md asks after changing `deploy/`. Expected: everything passes.
- [ ] **Step 5: Commit:** `feat(deploy): serve the triage page on the tailnet`.

### Task 5: Deploy (owner present)

- [ ] **Step 1:** Run `deploy:migrate -- --dry-run` over the tunnel. It should
      list only `20261213000400_triage_dismissal.sql`, plus 000300 if
      authority-lookup-attempts hasn't been deployed yet. Then apply it.
- [ ] **Step 2:** Run `deploy:sync`. The owner, as root on euterpe: write
      `config.js` (the README command), then `docker compose up -d ts`.
- [ ] **Step 3:** Run `deploy:smoke`, and
      `curl -sI https://manga-megami.<tailnet>/triage/triage.js`, which should
      report `text/javascript`.
- [ ] **Step 4:** On the iPad: sign in, enter the TOTP code from 1Password, and
      mark one real candidate `want`. Check it in `purchase_list`.

## Scenario → test mapping

| Spec scenario                                       | Test                                                                                                                                            |
| --------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| triage-page: Password alone shows nothing           | `test_stack.py::test_triage_password_alone_shows_nothing`                                                                                       |
| triage-page: Candidates listed at aal2              | `test_stack.py::test_triage_lists_candidates_at_aal2`                                                                                           |
| triage-page: Marking a candidate wanted             | `test_stack.py::test_triage_want_sets_status`                                                                                                   |
| triage-page: Queuing a later volume                 | `test_stack.py::test_triage_queued_sets_status`                                                                                                 |
| triage-page: Dismissing a candidate                 | `test_stack.py::test_triage_dismiss_removes_candidate`                                                                                          |
| triage-page: A failed write keeps the candidate     | `test_stack.py::test_triage_failed_write_keeps_candidate`                                                                                       |
| triage-page: Credit line present                    | `test_stack.py::test_triage_credit_line`; `test_triage_vendor.py::test_page_has_credit_line`                                                    |
| api-access: Dismissal removes the discovered volume | `200_triage_dismissal.test.sql`                                                                                                                 |
| api-access: A shared 体現形 is kept                 | `200_triage_dismissal.test.sql`                                                                                                                 |
| api-access: A loaded copy cannot be dismissed       | `200_triage_dismissal.test.sql`                                                                                                                 |
| api-access: Other roles cannot dismiss              | `200_triage_dismissal.test.sql` (anon, discovery_worker); `140_api_access.test.sql` and `test_stack.py::test_triage_aal1_cannot_dismiss` (aal1) |
| deployment: Page served                             | `test_compose.py::test_triage_served_by_ts`; `deploy:smoke` on euterpe (Task 5)                                                                 |
| deployment: Page missing fails the smoke test       | `test_smoke.py::test_triage_page_missing_fails`                                                                                                 |
