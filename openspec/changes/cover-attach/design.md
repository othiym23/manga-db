# Design: cover-attach

Gate 2 draft. The proposal and the spec deltas were approved at Gate 1
(2026-12-22). This design says how they are built. The plan (`plan.md`) comes
after Gate 2.

## Approaches considered

How the page gets an image's bytes was the one real choice.

1. **The browser alone.** It's the simplest, and it works for Amazon. But the
   owner's test (2026-12-22) showed Kodansha's and Ichijinsha's image hosts send
   no CORS header. So a page can show their images but can't read them, and a
   canvas copy would be tainted and re-encoded. Ruled out on its own.
2. **The browser first, then a fetching proxy behind the gateway.** The result
   comes back at once. But the proxy needs the stack's JWT secret to check the
   owner's token, a route in the generated gateway config, and a URL fetcher
   reachable on the tailnet. Not chosen.
3. **The browser first, then a queue in the database.** This is **the owner's
   choice** (2026-12-22). The owner's request passes the same checks as every
   other write (PostgREST's second-factor pre-request), and the fetcher holds
   only a database role. It costs about a second of delay, and the bytes pass
   through Postgres, which is fine at the size of a cover.

## D1. The page and where it lives

- **The page:** `app/desk/covers/index.html`, served at `/desk/covers/` by a new
  `"/desk/": { "Path": "/srv/desk" }` handler in `deploy/tailscale/serve.json`,
  like `/shop/`. It is online only, with no service worker and no offline copy.
- **Reuse:** it imports the shop's modules by absolute path from the same
  origin:
  - `/shop/auth.js` for the Supabase client, the session and the second factor;
  - `/shop/config.js`, the anon key written on euterpe;
  - `/shop/vendor/` for supabase-js, loaded as a classic `<script>` before the
    modules, since `auth.js` calls `window.supabase.createClient`;
  - `/shop/cover.js` for Amazon's stand-in URL and the 1×1 placeholder test.

  Signing in on the desktop's shop page, or on the desk, signs in both, since
  they share one origin and its storage.

- **Its own files:** `app/desk/covers/covers.js` and
  `app/desk/covers/covers.css`, with `app/desk/i18n.js` holding its strings in
  both languages (client/app-design: Every string has both languages).
- **Staging:** the desk is a third staged app beside `shop` and `triage`:
  - `scripts/deploy/stage_apps.py` copies `app/desk/` to the stage;
  - `deploy:sync`'s rsync sends it to `/volume1/docker/manga-megami/desk/`, and
    a `deploy:sync-prune-desk` task prunes it, as `deploy:sync-prune-triage`
    does;
  - compose mounts it read-only at `/srv/desk` on the `ts` service, as it does
    `shop`.

  The desk needs no config.js of its own.

## D2. The list

- **A view, `cover_gaps`** (`security_invoker`). It has one row per 体現形 with
  no `is_main` 書影 and at least one 個別資料 whose status is in one of three
  groups:
  - owned: `purchased`, `shelved`, `boxed`, `stored`;
  - wanted: `want`;
  - queued: `queued`;
  - digital only: `digital-only` (the owner, Gate 2, 2026-12-22).

  `in cart` and `ordered` are not counted (Claude Code's call, shown at Gate 1).
  Magazine issues are not 体現形 (they are rows of 号), and 同人誌 have their
  own table, so neither appears.

- **Its columns:**
  - `体現形_id`, `著作の優先タイトル`, `巻次`, 出版社, シリーズ and `isbn`,
    joined from the view `体現形_一覧`. `shop_copy` is not a base: it lists only
    shopping statuses;
  - `groups`, an array of `owned`, `wanted`, `queued` and `digital`;
  - `amazon_url` and `publisher_url` from 体現形, and the 出版社's
    `homepage_url`.
- **The links:**
  - The Amazon link is `amazon_url`, or else
    `https://www.amazon.co.jp/s?k=<ISBN>`.
  - The publisher link is `publisher_url`, or else the 出版社's `homepage_url`.
  - With neither, there is no publisher link.
  - Links open in a new tab, with `rel="noopener noreferrer"`.
- **Order:** the rows are grouped 出版社 › シリーズ, with natural order of 巻次
  inside, as the shop's want list is. Filter
  chips 「所有」「欲しい」「後で」「電子のみ」
  narrow the list. Each chip has a count, and the choice is remembered in
  `localStorage`. A row with several groups shows under each chip.
- **Stand-in or nothing:** decided in the browser. A row whose ISBN has an
  Amazon code loads Amazon's image as its thumbnail. If the image is the 1×1
  placeholder, or has no code, the row reads 「表紙なし」;
  otherwise 「Amazonの仮表紙」. This is the shop's own test (`isPlaceholder`).
- **Size:** at hundreds of rows, the whole list is drawn at once, with lazy
  thumbnails. Paging can wait until it is needed.

## D3. Getting the bytes

Each row has a URL field that accepts a paste, and the whole row accepts a drop.

- **Paste:**
  - text that parses as an http(s) URL is used;
  - a paste with only an image (`clipboardData.files`) is
    refused: 「画像のアドレスをコピーしてください」;
  - other text is refused as not a URL.
- **Drop:**
  - the page reads `text/uri-list` first, then the `src` of the first `<img>` in
    `text/html`;
  - a drop with only files (from Finder, say) is refused with the same message.
    Uploading from disk is a non-goal.
- **The browser first:**
  - `fetch(url, { mode: "cors", credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store" })`;
  - success gives the bytes as an `ArrayBuffer`;
  - **a `TypeError`** (CORS refused, or a network failure) sends the URL to the
    queue (D4);
  - **an HTTP error from a host that allows CORS** is shown as it is (「404」),
    with no queue, since the fetcher would get the same answer.
- **The format comes from the bytes:** JPEG `FF D8 FF`, PNG
  `89 50 4E 47 0D 0A 1A 0A`, WebP `RIFF....WEBP`. Anything else is refused.
  These are the three types `書影.image_mime` allows.
- **Pixel size:** from `createImageBitmap(new Blob([bytes]))`. It decodes the
  image only; the bytes are never drawn back out.

## D4. The fetch queue

**The table** is `cover_fetch`. It is an English name, like `shop_add_state`,
for the app's own bookkeeping, and is not in the glossary. Its columns:

- `id`, and `体現形_id` (references 体現形, `ON DELETE RESTRICT` like every
  other key, so a volume with a request under a day old can't be deleted until
  the request goes; changed from CASCADE in Task 1);
- `url` (text, http or https only, by a check);
- `state`, an enum `cover_fetch_state` (`pending`, `fetching`, `done`,
  `refused`);
- `refusal`, an enum `cover_fetch_refusal`:
  - `bad_scheme`
  - `private_address`
  - `not_found`, any HTTP error, with `http_status` beside it
  - `not_image`
  - `too_large`
  - `timeout`
  - `network`
- `bytes` (bytea), `mime`, `byte_size`, and `final_url` after redirects;
- `requested_at`, `claimed_at` and `finished_at`.

Checks:

- `done` has bytes and a mime;
- `refused` has a refusal;
- `pending` has neither.

**Notification:** an insert trigger calls `pg_notify('cover_fetch', id::text)`.

**Who may do what.** There is no RLS: the stack has one owner, and
`candidate_decision` sets the pattern. The migration first runs
`REVOKE ALL … FROM anon, authenticated, service_role, discovery_worker`, then
grants:

- **The owner** (`authenticated`, behind the second-factor pre-request):
  - may INSERT `体現形_id` and `url` only, through a column grant; state
    defaults to `pending`;
  - may SELECT and DELETE rows;
- **The role `cover_fetcher`** (LOGIN, its password set by hand on euterpe as
  the worker's is):
  - may SELECT and UPDATE `cover_fetch`, through column grants, on `state`,
    `refusal`, `http_status`, `bytes`, `mime`, `byte_size`, `final_url`,
    `claimed_at` and `finished_at`;
  - may DELETE old rows;
  - has nothing else: no other table, view or function. The pgTAP file checks
    this with `has_table_privilege` over the schema.

**Claiming:**
`UPDATE … SET state = 'fetching', claimed_at = now() WHERE id = (SELECT id … WHERE state = 'pending' ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING id, url`.
A row left in `fetching` for more than 2 minutes is reclaimed on the next wake,
so a crash never leaves a request stuck.

**Clean-up:** each wake deletes rows finished more than a day ago. The bytes
only need to live until the page saves them.

**The page's side:**

- it inserts the request;
- it polls only `state`, `refusal` and `http_status` every 500 ms, for up to 30
  s;
- once the state is `done`, it reads `bytes` once, as PostgREST's hex JSON
  (`\x…`), decoded by `rules.js` `bytesFromHex`. PostgREST v14 refuses
  `Accept: application/octet-stream` on a table read (406, PGRST107; seen on the
  stack, Task 5), so the queue path costs twice the transfer. The browser path
  is unaffected;
- it shows 「取得中…」, then the image or the refusal, in words, for example
  「サイトが拒否しました（403）」 or 「画像ではありません」;
- after 30 s it says the fetcher hasn't answered, keeps the request, and says to
  paste the same address again. Pasting the same URL on the same row reuses that
  request: a `done` one is read, a `pending` or `fetching` one is polled again,
  and a `refused` one is deleted and asked afresh. A different URL replaces it.
  Nothing scans for kept requests when the page loads.

There is no Realtime service in the stack (removed, deploy/compose.yaml), so the
page polls.

## D5. The fetcher

**The code:** `scripts/fetch/`, a small Python package (psycopg 3 and requests,
both already dependencies). `python scripts/fetch serve`:

- LISTENs on `cover_fetch`;
- wakes on a notification, or every 30 s in case one was missed;
- claims and fetches one request at a time.

**Its guards, each a refusal reason:**

- **Scheme:** http or https only.
- **Address:** it resolves the host and refuses if any address is loopback,
  private, link-local, multicast, reserved, or the Tailscale CGNAT range
  `100.64.0.0/10`. It then connects to the address it checked, so DNS can't
  change in between. Each redirect, up to 5, is checked the same way. **How:**
  the standard library's `http.client` over a socket connected to the checked
  address, wrapped by `ssl` with `server_hostname` set to the URL's host, so SNI
  and certificate checks are those of the name. `requests` is not used for this,
  since pinning an address through it takes a custom adapter.
- **Size:** `Content-Length` over the cap is refused before reading. The body is
  streamed and abandoned at the cap. **The cap is 10 MiB**, well above any
  cover, and small enough for one read through PostgREST.
- **Type:** decided by the first bytes, as in D3, never by `Content-Type`.
- **Time:** 10 s to connect and 30 s in all.
- **Headers:**
  - no cookies and no `Referer`;
  - `Accept: image/avif,image/webp,image/png,image/jpeg,*/*;q=0.5`;
  - a plain `User-Agent` naming the fetcher and no person.

  Whether Kodansha's and Ichijinsha's hosts accept it is unverified until the
  owner's first real use (see Risks).

**Testing the guards:** `COVER_FETCH_ALLOW_LOOPBACK=1` lets tests reach a local
image server. It admits loopback only, never private addresses. With it,
`COVER_FETCH_LOOPBACK_TO` names the host a loopback URL is connected to (the
stack's `host.docker.internal`); without the flag a loopback host is refused
first, so that variable alone does nothing. Only the test compose override and
pytest set them. The deployment check fails if `deploy/compose.yaml` sets
either.

**The compose service:** `fetcher`.

- It is built like the worker. The worker's Dockerfile gains a second stage, or
  `deploy/fetcher/Dockerfile` copies `scripts/fetch` and runs it; the plan
  decides which, by the smaller diff.
- It has `mem_limit: 128m`, `restart: unless-stopped`, depends on `db`, and
  publishes no port.
- Its environment is `COVER_FETCH_DSN`, holding `cover_fetcher` and its password
  from `.env` (`COVER_FETCHER_PASSWORD`).
- **A correction to the proposal's wording:** that password is the one new value
  in `.env`. The proposal said "no new secret"; it means no new key with any
  power beyond the queue.

## D6. The check before saving

The preview shows:

- the image, at no more than 240 px high;
- its format, file size and pixel size;
- which way it came: 「ブラウザで取得」 or 「サーバーで取得」.

A long edge under 1,000 px adds the warning 「小さい画像です（1000px未満）」.
Saving is still allowed.

**Amazon's size code:**

- For a host matching `(^|\.)media-amazon\.com$`, `images-amazon\.com$` or
  `ssl-images-amazon\.com$`, a path ending `._<code>_.<ext>` also gets the URL
  without `._<code>_`.
- Both are fetched (Amazon allows the browser), and both decoded.
- The larger by pixel area is offered. A tie offers the pasted one.
- When the stripped one wins, the preview
  says 「サイズ指定を外した画像（W×H）」. The owner's test URL tied at 764×1200.

The preview has 「保存」 and 「やめる」.

## D7. Saving

1. **Hash and path:** sha256 of the bytes (`crypto.subtle.digest`). The path is
   `<体現形_id>/<sha256>.<ext>`, the loader's convention
   (`scripts/load/storage.py` `object_path`).
2. **Upload:**
   `db.storage.from("cover_image").upload(path, blob, { contentType: mime, upsert: false })`,
   under the owner's session; the Storage policy already allows the owner at
   aal2. An "already exists" answer counts as success, since the path is the
   content's hash.
3. **The 書影 row:** a function
   `attach_main_cover(体現形_id int, image_path text, image_mime text) RETURNS int`
   (`security invoker`, so the caller's grants and the second-factor pre-request
   apply). In one transaction:
   - set `is_main = false` on the volume's current main, if any;
   - insert the new 書影 with `is_main = true`, or, if that `image_path` is
     already one of the volume's 書影, mark that one main;
   - return the id.

   `書影_one_main_idx` keeps one main per volume.

4. **The request row:** the page deletes its `cover_fetch` row once saved. The
   row then leaves the list, and the next pass of the view no longer has it.

An upload that succeeds when the function fails leaves an object no 書影 names.
The storage consistency check (platform/deployment) reports such objects, and
saving again reuses the same path.

## D8. How the shop sees it

Nothing in the shop changes. `shop_copy`, `isbn_holding` and
`discovery_candidates` already read the main 書影, so the next sync carries the
new cover, and 「表紙を保存」 saves it to the device.

## D9. Tests

**pgTAP** (`supabase/tests/4NN_cover_attach.test.sql`):

- **The view:** lists a want-only volume with no cover, and leaves out one with
  a main 書影 and one whose only copy is `in cart`.
- **`attach_main_cover`:**
  - makes the new row main and the old one not;
  - re-marks an existing path rather than duplicating it.
- **`cover_fetch`'s checks:** `done` without bytes fails.
- **`cover_fetcher`'s grants:**
  - can't select 体現形 or any other table;
  - can't insert;
  - can update only the listed columns.
- **The owner** can't set `state` or `bytes` on insert.

**pytest** (`tests/fetch/`), against a local `http.server` and never a real
site:

- one test per refusal reason;
- byte-for-byte success for JPEG, PNG and WebP;
- a redirect to a private address refused;
- a `Content-Length` lie cut off at the cap;
- reclaiming a stale `fetching` row;
- the one-day clean-up.

Address checks are tested with a resolver stub, so the private-address cases
need no network.

**The stack suite** (`tests/deploy/test_desk_stack.py`):

- **The setup:** the stack's fetcher runs with `COVER_FETCH_ALLOW_LOOPBACK=1`,
  and a local image host serves two paths, one with
  `Access-Control-Allow-Origin: *` and one without.
- **The browser path:** a URL from the CORS path goes by the browser.
- **The queue path:** a URL from the other path goes through the queue.
- **Saving:** a saved cover's object sha256 equals the served file's, the row
  leaves the list, and `shop_copy` returns the cover for a wanted copy.
- **Refusals:**
  - a clipboard image paste;
  - a drop with a file;
  - a small-image warning;
  - an Amazon-style size-code URL. The local host serves a size-code path at 300
    px and the plain path at 1,000 px; the host-name match is injected for the
    test.
- **Sign-in:** without the second factor, nothing is listed.

**Deployment checks** (`tests/deploy/test_compose.py`):

- the fetcher publishes no port, has only its own DSN, and doesn't set the
  loopback flag;
- serve.json has `/desk/`;
- the smoke test fetches `/desk/covers/`.

## D10. Deploy

deploy/README.md gains a step for the owner:

1. Add `COVER_FETCHER_PASSWORD` (hex) to euterpe's `.env`.
2. Set the role's password in the database to the same value (as step 5 does for
   the worker).
3. Run `deploy:migrate` and `deploy:sync`.
4. `docker compose up -d --build fetcher`, and `docker compose up -d rest ts`:
   `rest` for its new 384m limit (#319), `ts` for the new mount.

## Risks

- **Geoblocking:** a publisher host may refuse euterpe's US address. The page
  shows the refusal with its HTTP status. Whether Kodansha and Ichijinsha accept
  the fetcher is unknown until the first real fetch. Per live-API-shapes, the
  first owner use is the check, and its result goes in
  docs/domain/source-access.md.
- **Hotlink protection:** a host may want a `Referer` from its own site. The
  fetcher sends none. If the first real use shows refusals that a Referer would
  fix, that's a follow-up, not a guess now.
- **Two tabs:** two saves for one volume race on the main flag. The unique index
  (or a serialization failure) makes the second fail. The page shows the error
  in 「保存できませんでした（…）」 and enables 「保存」 again; it doesn't reload
  the row. Saving again succeeds, since `attach_main_cover` unmarks the other
  tab's main.

## Left to the plan

- Whether the fetcher shares the worker's Dockerfile or has its own.
- The pgTAP file number.
