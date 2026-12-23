# cover-attach Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** A desktop 表紙 page that attaches a cover to any owned, wanted, queued
or digital-only volume with none, from a pasted image URL, storing the bytes the
site served.

**Architecture:**

- **The browser fetches first.** When CORS refuses, the URL goes to a
  `cover_fetch` row, and a new compose service (`fetcher`, holding only the
  `cover_fetcher` role) fills in the bytes.
- **Saving:** the page uploads the bytes under the owner's session, and
  `attach_main_cover` makes them the main 書影.
- **The list:** the view `cover_gaps`.

**Tech Stack:**

- PostgreSQL 17 and pgTAP;
- Python 3.14 (psycopg 3 and the standard library's `http.client` and `ssl`);
- browser ES modules reusing `/shop/` modules, with pure rules tested in bun;
- Playwright WebKit for the stack suite.

**Spec:** `openspec/changes/cover-attach/` (proposal.md,
specs/client/desk-covers/spec.md, specs/platform/deployment/spec.md, and
design.md D1–D10). The design's numbers and names are binding.

## Global Constraints

**Version control and migrations:**

- jj only: `jj commit -m "$(cat <file>)"`. Never `git commit`, `checkout`,
  `stash`, `rebase` or `worktree`.
- One new migration, `supabase/migrations/20261223000300_cover_attach.sql`. No
  deployed migration is edited, and `manga.sql` comes only from
  `mise run db:dump`.
- Every new table, view, function, role and enum gets a `COMMENT ON` citing
  `(cover-attach Dn)`, plus `(ADR-003 §2)` where access is the point.
- Grants follow `candidate_decision`: first
  `REVOKE ALL … FROM anon, authenticated, service_role, discovery_worker`, then
  the grants. There is no RLS.

**Requests:**

- **No request to a real outside site from any test or check:** not Amazon, not
  a publisher, not NDL. Tests use a local `http.server`.
- **Secrets:** none on a command line. The fetcher's DSN comes from
  `COVER_FETCH_DSN`. No euterpe step is run, and `.env` is never read.

**Bytes:**

- The bytes are stored unchanged. No canvas, no `toBlob`, no resize, anywhere.
- Formats are judged by their first bytes: JPEG `FF D8 FF`, PNG
  `89 50 4E 47 0D 0A 1A 0A`, WebP `RIFF????WEBP`. MIME types are `image/jpeg`,
  `image/png` and `image/webp`.

**The page:**

- Every string comes in Japanese and English (client/app-design). Every control
  has a 44 px tap area.
- **Copy, verbatim:**
  - the chips: 「所有」「欲しい」「後で」「電子のみ」;
  - 「表紙なし」 and 「Amazonの仮表紙」;
  - 「画像のアドレスをコピーしてください」;
  - 「取得中…」;
  - 「小さい画像です（1000px未満）」;
  - 「サイズ指定を外した画像（W×H）」;
  - 「ブラウザで取得」 and 「サーバーで取得」;
  - 「保存」 and 「やめる」.

**Fixed values:**

| What                                      | Value                           |
| ----------------------------------------- | ------------------------------- |
| Size cap                                  | 10 MiB (10 × 1024 × 1024 bytes) |
| Connect timeout                           | 10 s                            |
| Total timeout                             | 30 s                            |
| Redirects                                 | at most 5                       |
| Reclaim a stale `fetching` row after      | 2 min                           |
| Delete finished rows after                | 1 day                           |
| Page poll interval                        | 500 ms                          |
| Page poll limit                           | 30 s                            |
| Small-image warning                       | long edge < 1000 px             |
| Fetcher wake when no notification arrives | every 30 s                      |
| Fetcher `mem_limit`                       | 128m                            |

- **Refused addresses:** loopback, private, link-local, multicast, reserved,
  unspecified, and `100.64.0.0/10`. `COVER_FETCH_ALLOW_LOOPBACK=1` allows
  loopback only (Task 2 ruling), with `COVER_FETCH_LOOPBACK_TO` naming the host
  a loopback URL is connected to. Only the tests set them.

## Review Focus

1. **A redirect from a public host to a private address** must be refused at the
   hop, not after it. This is pinned in Task 2,
   `test_redirect_to_private_refused`.
2. **A host that answers with no `Content-Length` and a 50 MiB body** must be
   cut at 10 MiB, and the connection dropped. Pinned in Task 2,
   `test_body_cut_at_cap_without_length`.
3. **A JPEG whose bytes the browser fetched through a redirect** must be stored
   by its bytes, not by the URL. Pinned in Task 5, by the stack test's sha256
   check, `test_cors_url_saved_byte_for_byte`.
4. **A second save for a volume that gained a cover in another tab** must not
   leave two mains, and must not lose the first. Pinned in Task 1,
   `attach_main_cover twice`.
5. **The fetcher restarting mid-fetch:** a row stuck in `fetching` is picked up
   again. Pinned in Task 2, `test_stale_fetching_reclaimed`.

---

## File map

| File                                                     | What it is                                                                                                                       |
| -------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `supabase/migrations/20261223000300_cover_attach.sql`    | The enums, `cover_fetch` with its trigger, the role `cover_fetcher`, the view `cover_gaps`, and the function `attach_main_cover` |
| `supabase/tests/420_cover_attach.test.sql`               | pgTAP for the above                                                                                                              |
| `scripts/fetch/__init__.py`, `__main__.py`               | The CLI: `python scripts/fetch serve`                                                                                            |
| `scripts/fetch/guard.py`                                 | URL and address checks, the pinned fetch, sniffing                                                                               |
| `scripts/fetch/queue.py`                                 | Claim, reclaim, finish, clean up, and the serve loop                                                                             |
| `tests/fetch/test_guard.py`, `tests/fetch/test_queue.py` | pytest: a local server, and a db:test-style throwaway Postgres for the queue                                                     |
| `deploy/fetcher/Dockerfile`                              | The fetcher's image. Its own file, a smaller diff than a stage in the worker's                                                   |
| `deploy/compose.yaml`                                    | The `fetcher` service, and the `ts` mount `/srv/desk`                                                                            |
| `deploy/tailscale/serve.json`                            | The `/desk/` handler                                                                                                             |
| `scripts/deploy/stage_apps.py`, `mise.toml`              | `desk` staged, synced and pruned; `deploy:fetcher-context`                                                                       |
| `scripts/deploy/smoke.py`                                | Fetches `/desk/covers/`                                                                                                          |
| `deploy/README.md`                                       | The owner's deploy step                                                                                                          |
| `tests/deploy/conftest.py`                               | The stack runs the fetcher with the loopback flag, and a local image host fixture                                                |
| `tests/deploy/test_compose.py`                           | Checks on the fetcher service and the desk mount                                                                                 |
| `app/desk/i18n.js`                                       | The desk's strings, in both languages                                                                                            |
| `app/desk/covers/index.html`, `covers.css`               | The page                                                                                                                         |
| `app/desk/covers/rules.js`                               | Pure rules: groups, URLs, sniffing, the size code, the larger pick, the warning                                                  |
| `app/desk/covers/covers.js`                              | The list, the attach flow and saving                                                                                             |
| `tests/app/test_desk_rules.py`                           | bun tests of rules.js                                                                                                            |
| `tests/deploy/test_desk_stack.py`                        | End to end                                                                                                                       |

---

### Task 1: The migration

**Files:**

- Create: `supabase/migrations/20261223000300_cover_attach.sql` and
  `supabase/tests/420_cover_attach.test.sql`
- Modify: `manga.sql` (regenerated)

**Produces:**

- **The enums:**
  - `cover_fetch_state` (`pending`, `fetching`, `done`, `refused`);
  - `cover_fetch_refusal` (`bad_scheme`, `private_address`, `not_found`,
    `not_image`, `too_large`, `timeout`, `network`).
- **The table `cover_fetch`:** `id bigint identity`, `体現形_id int` (references
  体現形, `ON DELETE CASCADE`), `url text`, `state`, `refusal`,
  `http_status int`, `bytes bytea`, `mime text`, `byte_size int`, `final_url`,
  `requested_at`, `claimed_at` and `finished_at`.
  - The checks are in design D4, plus `url ~ '^https?://'` and `mime` among the
    three types.
  - An AFTER INSERT trigger runs `pg_notify('cover_fetch', NEW.id::text)`.
- **The grants:**
  - `authenticated`: SELECT and DELETE on the table, and INSERT on (`体現形_id`,
    `url`) only.
  - The role `cover_fetcher` (LOGIN, NOINHERIT, with no password set in the
    migration): SELECT, DELETE, and UPDATE on the columns D4 names, plus USAGE
    on the sequence if one is needed. Nothing else in `public`.
- **The view `cover_gaps`** (security_invoker): the columns in design D2.
  `groups` is a `text[]` sorted as `owned`, `wanted`, `queued`, `digital`, from
  the status sets in D2. It is granted SELECT to `authenticated`.
- **The function
  `attach_main_cover(体現形_id int, image_path text, image_mime text) RETURNS int`:**
  security invoker, per design D7. It is granted EXECUTE to `authenticated`, and
  `authenticated` gets the INSERT and UPDATE on `書影` it needs, if it lacks
  them.

- [ ] **Step 1: Write `420_cover_attach.test.sql`** with these checks, each a
      named pgTAP assertion:
  - `cover_gaps lists a want-only volume with no cover`;
  - `… leaves out a volume with a main 書影`;
  - `… leaves out an in-cart-only volume`;
  - `… lists digital-only with groups {digital}`;
  - `attach_main_cover makes the new row main and the old not`;
  - `attach_main_cover re-marks an existing path` (the count of 書影 doesn't
    change);
  - `attach_main_cover twice`: two calls with two paths leave exactly one main,
    the second, and both rows;
  - `done without bytes fails` (`throws_ok`, 23514);
  - `pending with bytes fails`;
  - `a non-http url fails`;
  - `authenticated cannot insert state`
    (`throws_ok … 42501 on INSERT (体現形_id, url, state)`);
  - `cover_fetcher cannot select 体現形`
    (`has_table_privilege('cover_fetcher', '"体現形"', 'SELECT')` is false);
  - `cover_fetcher has no privilege outside cover_fetch`, a loop over `pg_class`
    in `public`;
  - `cover_fetcher cannot update url`;
  - `insert notifies`. Use `LISTEN cover_fetch` in the test session and check
    `pg_notification_queue_usage()` rises, or else assert the trigger exists
    with `has_trigger`.

- [ ] **Step 2: Run `mise run db:test`.** Expected: 420 fails (no migration).
- [ ] **Step 3: Write the migration;** run `mise run db:dump` and
      `mise run check:sql`.
- [ ] **Step 4: Run `mise run db:test`** and `mise run db:test -- --reverse`.
      Expected: all pass, and the snapshot is current.
- [ ] **Step 5: Commit**
      `cover-attach: cover_fetch, cover_gaps and attach_main_cover (D2, D4, D7)`.

### Task 2: The fetcher

**Files:**

- Create: `scripts/fetch/{__init__,__main__,guard,queue}.py` and
  `tests/fetch/{__init__,test_guard,test_queue}.py`

**Consumes:** Task 1's table and role.

**Produces:**

- `guard.fetch(url: str, *, allow_loopback: bool = False, resolver=socket.getaddrinfo) -> Fetched | Refused`:
  - `Fetched(bytes: bytes, mime: str, final_url: str)`;
  - `Refused(reason: str, http_status: int | None)`, where `reason` is a
    `cover_fetch_refusal` label.
- `guard.sniff(data: bytes) -> str | None`, returning a MIME type.
- `queue.claim(conn) -> tuple[int, str] | None`. It reclaims `fetching` rows
  older than 2 min first.
- `queue.finish(conn, id: int, result: Fetched | Refused) -> None`.
- `queue.clean(conn) -> int`.
- `queue.serve(dsn: str, *, allow_loopback: bool) -> NoReturn`: LISTENs, waits
  up to 30 s with `conn.notifies(timeout=30)`, then runs clean, and claims and
  finishes until it has nothing left.
- **The CLI:** `python scripts/fetch serve` reads `COVER_FETCH_DSN` and
  `COVER_FETCH_ALLOW_LOOPBACK`.

**How `guard.fetch` connects:** it parses the URL, resolves it with `resolver`,
and checks every address with `ipaddress`: `is_loopback`, `is_private`,
`is_link_local`, `is_multicast`, `is_reserved`, `is_unspecified`, or inside
`100.64.0.0/10`. With `allow_loopback`, only loopback and private pass. It then
opens `socket.create_connection((checked_ip, port), timeout=10)`, wraps it with
`ssl.create_default_context().wrap_socket(sock, server_hostname=host)` for
https, and sends a GET through an `http.client.HTTPConnection` whose `sock` is
that socket.

- **Headers:**
  - `Host`;
  - `Accept: image/avif,image/webp,image/png,image/jpeg,*/*;q=0.5`;
  - `User-Agent: cover-fetcher/1`.
- **Redirects:** 301, 302, 303, 307 and 308 restart with the resolved
  `Location`, at most 5 times.
- **The body:** read in chunks until the 10 MiB cap or the 30 s total.

- [ ] **Step 1: Write `tests/fetch/test_guard.py`** against an `http.server` in
      a thread, serving fixture bytes. A tiny JPEG, PNG and WebP are built in
      the test from literal bytes; no Pillow.
  - `test_jpeg_png_webp_returned_byte_for_byte`, parametrized over the three:
    `result.bytes == served` and `result.mime == expected`.
  - `test_bad_scheme_refused`: `ftp://x/a.jpg` gives `bad_scheme`.
  - `test_private_address_refused`: the resolver stub returns `10.0.0.5` and
    `allow_loopback=False`, which gives `private_address`, with no connection
    made. Assert this with a resolver that records the call and a server that
    sees no request.
  - `test_tailscale_range_refused`: `100.101.1.1` gives `private_address`.
  - `test_redirect_to_private_refused`: the local server (allowed) answers 302
    to `http://internal.test/`, whose stub resolves to `192.168.1.1`. The result
    is `private_address`.
  - `test_not_image_refused`: HTML gives `not_image`.
  - `test_http_error`: 403 gives `not_found` with `http_status == 403`.
  - `test_length_over_cap_refused_before_reading`: `Content-Length: 11534336`
    gives `too_large`, and the server's handler records under 64 KiB written.
  - `test_body_cut_at_cap_without_length`: chunked, endless, gives `too_large`.
  - `test_slow_body_times_out`: total over 30 s gives `timeout`. Patch the
    budget to 1 s through a module constant `TOTAL_TIMEOUT_S`.
- [ ] **Step 2: Write `tests/fetch/test_queue.py`,** using the db:test throwaway
      container fixture pattern (`tests/conftest.py`'s Postgres fixture, if one
      exists; otherwise the one `tests/deploy` uses for `storage_db`), with the
      migrations applied.
  - `test_claim_takes_oldest_pending`;
  - `test_stale_fetching_reclaimed`: `claimed_at = now() - 3 min` is claimed
    again;
  - `test_finish_done_and_refused`: the row's checks hold;
  - `test_clean_deletes_day_old_finished`, and keeps a pending row of any age;
  - `test_serve_wakes_on_notify`: insert, and the row is `done` within 3 s, with
    the serve loop in a thread against the local image server.
- [ ] **Step 3: Run** `uv run --locked pytest tests/fetch -q`. Expected: fails
      on import.
- [ ] **Step 4: Implement** guard.py, queue.py and the CLI.
- [ ] **Step 5: Run** the tests, then `mise run check`. Expected: pass.
- [ ] **Step 6: Commit**
      `cover-attach: the fetcher's guards and queue loop (D4, D5)`.

### Task 3: Deploy and the stack's fixtures

**Files:**

- Create: `deploy/fetcher/Dockerfile` (as `deploy/worker/Dockerfile`, copying
  `app/scripts/fetch`, with
  `CMD ["uv","run","--no-sync","python","scripts/fetch","serve"]`)
- Modify:
  - `deploy/compose.yaml`
  - `deploy/tailscale/serve.json`
  - `scripts/deploy/stage_apps.py` (`STAGED = ("shop", "triage", "desk")`)
  - `mise.toml`
  - `scripts/deploy/smoke.py`
  - `deploy/README.md`
  - `tests/deploy/conftest.py`
  - `tests/deploy/test_compose.py`
  - the stage and smoke tests that enumerate the apps
  - `.gitignore` for `deploy/fetcher/app/`

**Produces:**

- **The compose service `fetcher`:**
  - `build: ./fetcher`, `restart: unless-stopped`, `mem_limit: 128m`;
  - `depends_on: db: service_healthy`, `TZ: Asia/Tokyo`;
  - `COVER_FETCH_DSN: postgresql://cover_fetcher:${COVER_FETCHER_PASSWORD}@db:5432/postgres`;
  - no ports and no volumes.
- **The `ts` volume** `./desk:/srv/desk:ro`.
- **serve.json** `"/desk/": { "Path": "/srv/desk" }`, before `"/"`.
- **mise tasks:**
  - `deploy:fetcher-context`, like `deploy:worker-context`, filling
    `deploy/fetcher/app/` with pyproject.toml, uv.lock and `scripts/fetch`;
  - `deploy:sync` depends on it, and rsyncs `desk/` from the stage;
  - `deploy:sync-prune-desk`, as `deploy:sync-prune-triage`.
- **The stack fixture:**
  - it writes `COVER_FETCHER_PASSWORD` to the test `.env`, and sets the role's
    password as it does the worker's;
  - its `compose.test.yaml` override gives `fetcher` the environment
    `COVER_FETCH_ALLOW_LOOPBACK: "1"` and
    `extra_hosts: ["host.docker.internal:host-gateway"]`;
  - it builds the fetcher's context before `up`.
- **The session fixture `image_host`:** a threaded `http.server` on
  `0.0.0.0:<free port>`, serving:
  - `/cors/<name>`, with `Access-Control-Allow-Origin: *`;
  - `/plain/<name>`, without it;
  - `/redirect/<name>`, a 302 to `/cors/<name>`.

  It returns `{"base": "http://127.0.0.1:<port>", "files": {...}}`. The browser
  and the fetcher are given the same URL. The fetcher's test-only
  `COVER_FETCH_LOOPBACK_TO=host.docker.internal` (set with
  `COVER_FETCH_ALLOW_LOOPBACK`) makes it connect to that host, for a URL whose
  host is `127.0.0.1` or `localhost`, keeping the URL's `Host` header. Task 2's
  `guard.fetch` takes it as `loopback_to: str | None = None`, with one test,
  `test_loopback_to_redirects_connection`. `test_compose.py` also checks that
  `deploy/compose.yaml` doesn't set it.

- [ ] **Step 1: Extend `test_compose.py`:**
  - `test_fetcher_publishes_no_port`;
  - `test_fetcher_env_only_its_dsn` (the keys are exactly `COVER_FETCH_DSN` and
    `TZ`);
  - `test_fetcher_no_loopback_flag` (neither `COVER_FETCH_ALLOW_LOOPBACK` nor
    `COVER_FETCH_LOOPBACK_TO`);
  - `test_desk_mounted_read_only`;
  - `test_serve_has_desk_handler`.

  Add the smoke script's `/desk/covers/` check to its tests, failing and named
  when the path errors, as the shop's check does.

- [ ] **Step 2: Run** `uv run --locked pytest tests/deploy -m "not stack" -q`.
      Expected: the new tests fail.
- [ ] **Step 3: Implement** the files above, and the README step (design D10,
      written as single-line commands with no `sudo`, since the owner runs them
      as root).
- [ ] **Step 4: Run** the same tests, then
      `mise run check:stack -- -k "test_stack"` (the plain stack file) to prove
      the fetcher starts healthy. The `test_stack.py` service-list test gains
      `fetcher`.
- [ ] **Step 5: Commit**
      `cover-attach: the fetcher service, the desk on the tailnet, and the stack fixture (D1, D5, D10)`.

### Task 4: The page's list

**Files:**

- Create:
  - `app/desk/i18n.js`
  - `app/desk/covers/index.html`, `covers.css`, `rules.js` and `covers.js`
  - `tests/app/test_desk_rules.py`
  - `tests/deploy/test_desk_stack.py`

**Consumes:** `cover_gaps` (Task 1), and the shop's modules: `/shop/auth.js`
(`db`, `storedSession`, `assuranceView`, `signIn`, `verifyCode`),
`/shop/cover.js` (`amazonCode`, `coverUrlOf`, `isPlaceholder`), and the vendored
supabase-js as a classic script.

**Produces (rules.js, pure):**

- `groupOf(row) -> string[]`;
- `amazonLink(row) -> string`: `amazon_url` or
  `https://www.amazon.co.jp/s?k=<isbn>`;
- `publisherLink(row) -> string | null`: `publisher_url`, else `homepage_url`,
  else null;
- `ordered(rows) -> rows`: 出版社 › シリーズ, then natural 巻次 with
  `Intl.Collator("ja", { numeric: true })`.

**The page:**

- the sign-in when there is no aal2 session;
- the chips with their counts, the choice kept under the localStorage key
  `desk.covers.chip`, all chips on by default;
- group headings;
- each row: thumbnail, title and 巻次, 出版社 › シリーズ, ISBN, group labels,
  the two links (`target="_blank" rel="noopener noreferrer"`), and the URL
  field.

- [ ] **Step 1: Write the bun tests** in `test_desk_rules.py`: `amazonLink` with
      and without `amazon_url`, `publisherLink`'s three cases, `ordered` putting
      `25.2` before `25.10`, and `groupOf`.
- [ ] **Step 2: Write the stack tests:**
  - `test_desk_lists_want_without_cover`: the row shows 「欲しい」;
  - `test_desk_hides_volume_with_cover`;
  - `test_desk_chip_queued_only`;
  - `test_desk_links`: a stored `amazon_url` is the href;
  - `test_desk_not_signed_in_lists_nothing`;
  - `test_desk_stand_in_label`: the ISBN's thumbnail is routed by Playwright
    (`page.route`) to a 1×1 GIF for 「表紙なし」 and a 10×15 JPEG for
    「Amazonの仮表紙」. There's no request to Amazon.
- [ ] **Step 3: Run** them. Expected: fail.
- [ ] **Step 4: Implement** the page.
- [ ] **Step 5: Run** them, and `mise run check`. Expected: pass.
- [ ] **Step 6: Commit** `cover-attach: the 表紙 page's list (D1, D2)`.

### Task 5: Attaching and saving

**Files:**

- Modify: `app/desk/covers/rules.js`, `covers.js`, `app/desk/i18n.js`,
  `tests/app/test_desk_rules.py` and `tests/deploy/test_desk_stack.py`

**Consumes:** `cover_fetch` (Task 1), the fetcher (Tasks 2 and 3),
`attach_main_cover` (Task 1).

**Produces (rules.js):**

- `urlFromPaste(text: string) -> string | null`;
- `urlFromDrop(types: {uriList?: string, html?: string}) -> string | null`;
- `sniff(bytes: Uint8Array) -> string | null`;
- `withoutSizeCode(url: string, isAmazonHost = defaultAmazonHost) -> string | null`;
- `larger(a: {w,h}, b: {w,h}) -> "a" | "b"`, where a tie gives `"a"`;
- `isSmall({w,h}) -> boolean`, true when the long edge is under 1000;
- `objectPath(id: number, sha256hex: string, mime: string) -> string`, as
  `scripts/load/storage.py` `object_path`.

**covers.js:**

1. **Browser first,** then the queue on `TypeError` (design D3 and D4).
   - The queue poll selects `state,refusal,http_status`.
   - The bytes are read once with
     `db.from("cover_fetch").select("bytes").eq("id", id).single()` and
     `Accept: application/octet-stream`. If supabase-js can't set that, use
     `fetch` to `/rest/v1/cover_fetch?id=eq.<id>&select=bytes` with the
     session's headers.
2. **The preview,** per design D6.
3. **Saving,** per design D7. Afterwards the row is removed from the list, and
   the `cover_fetch` row is deleted.

- [ ] **Step 1: The bun tests:**
  - `urlFromPaste`: a URL; text that isn't a URL, which gives null;
  - `urlFromDrop`: a uri-list; the `src` from HTML; neither, which gives null;
  - `sniff`: the three formats, and HTML;
  - `withoutSizeCode`:
    - `https://m.media-amazon.com/images/I/81abc._SL500_.jpg` gives
      `https://m.media-amazon.com/images/I/81abc.jpg`;
    - `…/81abc._SX331_BO1,204,203,200_.jpg` gives `…/81abc.jpg`;
    - a non-Amazon host gives null;
    - no code gives null;
  - `larger`: a tie gives "a", and 764×1200 against 500×785 gives "a";
  - `isSmall`: 999×500 is true, 1000×1500 is false;
  - `objectPath(7, "ab…", "image/jpeg")` gives `7/ab….jpg`.
- [ ] **Step 2: The stack tests,** each against `image_host`:
  - `test_cors_url_saved_byte_for_byte`: paste `/redirect/cover.jpg`; the
    preview says 「ブラウザで取得」. Save. Then:
    - the object's sha256 (read back through Storage with the owner's session)
      equals the file's;
    - the 書影 is main;
    - the row is gone from the list.
  - `test_blocked_url_goes_through_queue`: paste `/plain/cover.png`. The preview
    says 「サーバーで取得」 within 10 s. After the save, the sha256 matches, and
    there are no `cover_fetch` rows.
  - `test_queue_refusal_shown`: `/plain/page.html` shows 「画像ではありません」.
  - `test_clipboard_image_refused`: dispatch a paste event with only a file, and
    check the message 「画像のアドレスをコピーしてください」 and that nothing is
    stored.
  - `test_drop_file_refused`: likewise for a drop.
  - `test_drop_from_tab_uses_url`: dispatch a drop with `text/uri-list`. The
    preview appears.
  - `test_small_image_warned`: a 300×450 JPEG
    shows 「小さい画像です（1000px未満）」, and saving still works.
  - `test_saved_cover_reaches_shop`: after saving for a wanted volume,
    `shop_copy` returns that `cover_path` for its copy (checked by SQL).
- [ ] **Step 3: Run** them. Expected: fail.
- [ ] **Step 4: Implement** it.
- [ ] **Step 5: Run** `tests/app`, `tests/deploy/test_desk_stack.py` and
      `mise run check`. Expected: pass.
- [ ] **Step 6: Commit**
      `cover-attach: attach by URL, the check, and saving (D3, D4, D6, D7)`.

### Task 6: Verification, the scenario map and Gate 4

- [ ] **Step 1: Run every check:**
  - `mise run check`;
  - `mise run db:test` and `-- --reverse`;
  - `uv run --locked pytest -q`;
  - `mise run check:stack`;
  - `mise exec -- openspec validate cover-attach --strict`.
- [ ] **Step 2: Write the scenario → test map** in the PR body, one line per
      `#### Scenario:`:
  - **desk-covers:**
    - A volume with no cover is listed: `test_desk_lists_want_without_cover`
    - A volume with a cover is not listed: `test_desk_hides_volume_with_cover`,
      and pgTAP
    - Narrowed to queued: `test_desk_chip_queued_only`
    - Not signed in: `test_desk_not_signed_in_lists_nothing`
    - Stored links: `test_desk_links`
    - No stored Amazon link: bun `amazonLink`
    - Stored byte for byte: `test_cors_url_saved_byte_for_byte`
    - Dropped from another tab: `test_drop_from_tab_uses_url`
    - Clipboard image refused: `test_clipboard_image_refused`
    - A blocked host is fetched by the queue:
      `test_blocked_url_goes_through_queue`
    - A private address is refused: `test_private_address_refused` and
      `test_redirect_to_private_refused`
    - Not an image: `test_not_image_refused` and `test_queue_refusal_shown`
    - Too large: `test_length_over_cap_refused_before_reading` and
      `test_body_cut_at_cap_without_length`
    - Another role can't queue: pgTAP, and the pre-request (existing
      `platform/api-access` tests)
    - Small image warned: `test_small_image_warned`
    - Amazon size code: bun `withoutSizeCode` and `larger`
    - Same size without the code: bun `larger` tie
    - Saved and listed no more: `test_cors_url_saved_byte_for_byte`
    - Shown in the shop: `test_saved_cover_reaches_shop`
  - **deployment:**
    - Desktop page served: the smoke check
    - Desktop page missing fails the smoke test: the smoke test's own test
    - No published port: `test_fetcher_publishes_no_port` and
      `test_fetcher_env_only_its_dsn`
    - Role limited to the queue: pgTAP `cover_fetcher cannot select 体現形`
- [ ] **Step 3: The PR** has `Fixes #443` in its body. Push, open it, and watch
      both workflows.
- [ ] **Step 4: Gate 4, the owner, after the deploy:**
  - paste an Amazon cover URL, then a Kodansha or Ichijinsha one, on a wanted
    volume;
  - both save, and the wanted card shows the cover after a sync on the phone;
  - record in `docs/domain/source-access.md` whether each publisher host
    answered euterpe.
