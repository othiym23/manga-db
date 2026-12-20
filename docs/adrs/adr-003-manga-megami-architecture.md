# ADR-003: 漫画女神 architecture and trip-first roadmap

**Status:** Accepted (in progress) **Date:** 2026-12-04, accepted 2026-12-06
**Change:** none of its own. It governs the roadmap's changes: so far step 1
(`adopt-ncr2018-collection-model` through `rename-yomi`), step 2
(`deploy-supabase-euterpe`) and step 3 (`airtable-loaders`). §3–§5 and §8 bind
steps 3–5; steps 4 and 5 are not yet built.

**Amended 2026-12-06** by the OpenSpec change `deploy-supabase-euterpe` (§1, §2,
roadmap step 2, Consequences), on the owner's decisions of that date, and again
on acceptance (§4, §6, Consequences). Each amended section keeps its original
decision and adds an **Amended** paragraph; where they differ, the amendment
governs. The deploy procedure is `deploy/README.md`.

**Amended 2026-12-13** (owner, at the `discovery-workers` design; **Status:
Accepted** 2026-12-13) (§4, roadmap step 4). Discovery uses official channels
first: NDL Search, which republishes the registry JPRO's forthcoming-book
records (`jpro-book`), through its OAI-PMH harvest and a monthly search. The app
sends nothing to publishers or retailers in step 4, so the gluetun Japanese exit
and publisher-page scraping move to a later step. That step is needed only for
publishers whose books are missing from JPRO and NDL. Where this differs from §4
and its amendments, this amendment governs while it stands. Evidence and NDL's
terms are in `docs/domain/source-access.md` and
`docs/domain/bibliographic-data.md`.

**Amended 2026-12-19** (owner, at the `release-pending-copies` Gate 1,
2026-12-19) (§8). Released discovered copies move on by the owner's rule; see
§8.

## Context

The application is named **漫画女神**. Its owner travels to Japan around
2026-12-25 and wants it usable for manga shopping by then. The main use case is
書泉ブックタワー in Akihabara. There the owner needs to:

- browse the to-purchase list filtered by genre (百合 above all), then by
  出版社, then by レーベル, to match how the store shelves;
- scan or type an ISBN and learn whether the volume is owned, wanted, or
  untracked;
- receive newly discovered volumes of followed series as candidates to triage.

Forces:

- **Time.** About three weeks, for five pieces of work, each going through the
  ADR-002 gates.
- **Hosting.** euterpe is a Synology DS1621+ (Ryzen V1500B, 8 threads, 20 GB
  RAM; about 12 GB was free on 2026-12-04, before this stack). It already runs
  the pvr and kagee compose stacks and Plex, and is reachable over Tailscale. On
  the trip, the owner's devices join the tailnet through a GL.iNet Mudi 7 travel
  router.
- **Geoblocking.** Some sites refuse IPs outside Japan, giving security as the
  reason. Confirmed 2026-12-04/05: s-manga.net (Shueisha), melonbooks.co.jp and
  animate-onlineshop.jp. Others filter automated clients or refuse
  intermittently. NDL Search and openBD answered from the US. The dated record
  is `docs/domain/source-access.md`.
- **Data.** In the Airtable 紙単行本 table, 1,319 of 2,109 records carry a
  recoverable ISBN, taken from Amazon `/dp/` ISBN-10 ASINs or from ISBN-13s in
  publisher URLs. The rest have none.
- **The store's layout.** 書泉ブックタワー's official floor guide
  (<https://www.shosen.co.jp/tower/>, undated) differs from the owner's
  recollection. Shelving within a floor is unconfirmed.

## Decision

1. **Hosting.** Run a trimmed self-hosted Supabase stack on euterpe under Docker
   Compose. Run Postgres, PostgREST, Kong, Storage, and imgproxy. Start Studio
   and pg-meta only on demand. Omit Realtime, Analytics/Logflare, Edge
   Functions, and Auth. Target: under 1 GB RSS for the whole stack. Measure this
   after deployment.

   **Amended:** the gateway is Envoy, as upstream Supabase now ships it, not
   Kong. Auth (GoTrue) is deployed (see §2); it idles at about 11 MiB. Studio
   and pg-meta sit behind a compose profile on a separate Envoy listener that is
   published on euterpe's loopback only and reached through an ssh tunnel.
   Measured on euterpe on 2026-12-06, idle after the smoke test, the stack used
   404 MiB in all (db 115, imgproxy 79, storage 73, rest 46, Tailscale sidecar
   42, Envoy 37, auth 11), well under the 1 GB target.

2. **Access control is the tailnet.** The app is reachable only over Tailscale.
   It is single-user, so GoTrue/Auth is not deployed. Tailscale Serve provides
   the HTTPS that the camera API requires.

   **Amended:** the boundary is the owner, signed in with a second factor. The
   tailnet still limits who can reach the API, but `anon` has no privilege in
   `public`, and a schema check fails if it gains one, so the anon key that
   ships in the PWA opens nothing. Signing in takes a password plus TOTP, with
   WebAuthn as an optional second factor; SMS factors and passkeys are off, and
   sign-up is disabled. A password-only (`aal1`) session gets nothing: PostgREST
   refuses it in a pre-request function (`require_second_factor`), and the
   Storage policy requires `aal2`. The API has its own tailnet name,
   `manga-megami`, served by a Tailscale sidecar container with Tailscale Serve
   for HTTPS.

3. **Client.** The client is an installable, offline-first web app (PWA) using
   `supabase-js` against PostgREST. It caches the purchase list and owned ISBNs
   in IndexedDB, queues writes while offline, and scans barcodes in the browser
   with a JS decoder. It reads the EAN-13 starting 978 and ignores the
   192 書籍JAN second barcode. This follows the earlier `manga-db-automation`
   PWA. A native Swift client may come later; this design does not rule it out.
4. **Lookup and discovery workers** are Python (uv, psycopg 3), matching the
   migration tooling. Every request to a publisher or retailer site leaves
   through a Japanese exit: a gluetun container on Mullvad WireGuard, using
   Mullvad-owned Tokyo servers (`OWNED_ONLY=yes`). Workers join gluetun's
   network namespace. NDL Search and openBD are called directly. Routing is per
   source class, not per failure, because the blocks are intermittent.

   **Amended:** the Japanese exit is Mullvad (WireGuard) and/or ExpressVPN
   (OpenVPN); gluetun supports both. Different geoblocks catch different VPNs,
   and the owner has recently had to switch between the two within a single
   transaction. So a source may need a second provider when the first is
   refused, and one lookup may span both. Each exit is still Japanese: falling
   back means another provider's Tokyo exit, never a non-JP IP. How the workers
   choose and switch providers is step 4's design.

5. **The store layout is data.** Floors and their genre, demographic, and
   レーベル assignments are rows the owner can edit from the phone. They are not
   code.
6. **The four-level model stays.** The ADR-001 series → volume → release → item
   hierarchy is kept. Airtable's per-format tables (紙単行本, 電子単行本, 書籍)
   become formats at the release level, not tables. The Japanese name for each
   level comes from `docs/domain/glossary.md`.

   **Amended:** superseded in part. The hierarchy is now NCR2018's five levels,
   **著作 → 表現形 → 巻 → 体現形 → 個別資料** (ADR-001 §1 as amended
   2026-12-05), named under ADR-008. The point that per-format Airtable tables
   become formats rather than tables still holds, at the 体現形 level.

7. **Genre is separate from demographic.** 少年/青年/少女/女性 audience
   classifications and genres such as 百合 are modeled separately. Both are
   pre-filled from レーベル where possible.
8. **Discovered volumes enter as `pending`**, the owner's existing triage
   status, never directly as `want`.

   **Amended 2026-12-19** (owner, at the `release-pending-copies` Gate 1,
   2026-12-19): discovery still enters a copy only as `pending`, and the
   worker's role still cannot set a copy's status itself. `pending` means
   "discovered, not yet decided". Once a volume is released, that is once its
   体現形's release date is on or before the day's date in Japan, the worker's
   daily run decides for the owner, by the owner's rule: a discovered `pending`
   copy that no Airtable record has taken over becomes `want` when the nearest
   earlier 巻 of its edition run has a copy owned or on its way, and `queued`
   otherwise. It does so through one SECURITY DEFINER function, and needs no NDL
   request. Copies loaded from Airtable as 保留, and discovered copies with no
   full release date, stay `pending` until the owner decides.

### Roadmap (trip-first)

Each item is a separate OpenSpec change. Items 1 and 2 may run in parallel.

1. Japanese renames: glossary rows, schema renamed to the four-level Japanese
   names, the new Airtable fields, genre and demographic tags, store-layout
   tables, discovery bookkeeping, and the pgTAP harness.
2. Supabase on euterpe, plus the gluetun JP egress. Storage objects
   (結合商標 and cover images) have no foreign key to the rows that name them,
   so this step adds a check for missing and orphaned images. Writes run at
   SERIALIZABLE (ADR-007), so the PWA and loaders retry on SQLSTATE `40001`.

   **Amended:** the gluetun JP egress moves to step 4, because only the workers
   use it. The Storage buckets take the tables' English glossary names
   (`cover_image`, `doujinshi_cover_image`, `composite_mark`): Storage refuses
   non-ASCII bucket names.

3. Re-runnable loaders for 出版社, レーベル, 作品, 著者, 紙単行本, and covers,
   with ISBN recovery from URLs and an NDL lookup for the rest. Airtable stays
   the source of truth until cutover.
4. Discovery and ISBN-lookup workers.
5. The PWA.

Deferred until after the trip: 電子単行本, 書籍, 同人誌, サークル, 雑誌, 号,
掲載, and 購入/小売店 history.

**Amended 2026-12-06** (owner, at the `airtable-loaders` proposal): 書籍 moves
into step 3. Few light novels are licensed in the US, and the owner is hunting
several in Japan.

**Amended 2026-12-12** (owner): the trip's main purpose is Comiket 109. サークル
came forward with `adopt-creator-authority`. 同人誌 may come forward too, as a
stretch goal: if steps 3 and 4 (the loaders run on euterpe, and the discovery
and ISBN-lookup workers) are done by 2026-12-16, a doujinshi change (circle
link, event relation, credits, covers) runs before the PWA. Otherwise it stays
after the trip.

After the trip, a contents-enrichment change will populate the per-巻 contents
lists automatically. Entering them by hand is prohibitively laborious (owner,
2026-12-05). Candidate sources:

- publisher product pages (収録話);
- e-book stores' chapter lists;
- NDL's 内容細目;
- OCR of the 目次 page, from the owner's digital files on euterpe or from a
  phone photo.

## Alternatives considered

- **Server-rendered Python app talking straight to Postgres.** The fastest to
  build, but it doesn't work offline in the store and isn't a Supabase app (goal
  4).
- **Native Swift app now.** It has the best scanner, but it adds a third
  language and a TestFlight pipeline within three weeks. Deferred, not rejected.
- **Hosting on the owner's Mac.** It would have to stay awake and online for the
  whole trip.
- **Hosted Supabase.** It splits the system, because the JP-egress workers would
  still need a host.
- **VPN only for sources seen to fail.** Rejected: intermittent blocks would
  make lookups fail unpredictably.
- **Tailscale's Mullvad exit-node add-on instead of gluetun.** It routes a whole
  node rather than one container's traffic, and the add-on is in beta. It
  remains a fallback.
- **Mirroring Airtable's tables.** It duplicates columns across 紙単行本 and
  電子単行本 and loses the special-edition modeling.
- **A full Supabase stack.** It idles at about 2–3 GB on a NAS that is already
  using swap.

## Consequences

- PostgREST runs without user auth, so the anon role's grants **are** the
  security boundary inside the tailnet. Keep it read-mostly, and give writes
  only to the tables the PWA edits.

  **Amended:** superseded by §2 as amended. `anon` has no grants; the owner's
  `authenticated` session at `aal2` reads and writes.

- The PWA must be served over HTTPS (Tailscale Serve) for `getUserMedia`.
- A Mullvad and/or ExpressVPN subscription is needed (§4 as amended). The
  workers must handle a VPN tunnel that is down: fail closed and retry, never
  fall back to a US IP.
- About 790 volumes need an ISBN lookup before the barcode check can match them.
  Prioritize the 232 `want`/`queued` volumes.
- `issue #1` (ICU in the Supabase Postgres image) must be resolved in change 2.
