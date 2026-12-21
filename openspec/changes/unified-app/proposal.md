# Proposal: unified-app

Change issue: #356 (its part 2; part 1, the ☰ menu, shipped with #354's
`shop-purchase-list`). Related: #335 (the design audit), #270 (triage filters).

## Why

The owner runs two installed web apps on the same origin: the shop (漫画女神, at
`/shop/`, mostly on the iPhone) and the triage page (新刊候補, at `/triage/`,
mostly on the iPad). They share a palette, a sign-in flow, `supabase.js` and
`cover.js`, but each has its own install, its own session, its own language
switch and its own header. The owner wants one app:

- 2026-12-20: "eventually I'd like there to be top nav that folds triage and
  shopping into a single app".
- 2026-12-21: "one big project I want to undertake before Thursday: unifying the
  shopping app and the triage list".

Why now: the owner leaves for Japan about 2026-12-25. Shopping and triage both
happen on the trip (new volumes keep arriving from the discovery worker), and
one install with one sign-in is less to carry. The Claude Design audit (#335) is
reviewing both apps now, so settling the navigation's behaviour before its
mockups are built avoids designing twice.

### What exists today

- **The shop** (`app/shop/`, about 10k lines): offline-first. A service worker
  precaches its files under a content-hash `VERSION` and reloads into a new
  version (spec "Sign-in, then offline launch"). Lists come from a snapshot in
  IndexedDB, and every write except adds goes through an outbox. Its session
  uses its own `storageKey` (`manga-megami-shop`). Its header has a ☰ menu with
  買い物リスト, 検索, 会計, 購入履歴, the two language entries and sign-out;
  scanning starts from a floating button (#354, Gate 4).
- **The triage page** (`app/triage/`, about 700 lines of HTML, CSS and JS):
  online only, with no service worker. It has its own sign-in (the default
  supabase-js session key), its own EN toggle, a ⟳ reload button, and its own
  manifest and icons. It already loads `/shop/cover.js`. Its writes are direct
  and conditional (`status = 'pending'`), so a stale card can't overwrite a copy
  someone else has changed.
- **Serving:** the `ts` sidecar serves `/srv/shop` at `/shop/` and `/srv/triage`
  at `/triage/` (`deploy/tailscale/serve.json`). `deploy:stage-apps` stages both
  folders with icons from the owner's private art, and the owner writes each
  folder's `config.js` on euterpe.

## What Changes

1. **新刊候補 becomes a section of the shop app.** The triage list, its four
   actions, its Amazon covers and its credit line move into the app at `/shop/`
   as a second top-level section beside shopping. The app keeps its name
   (漫画女神), its scope, its manifest, its icon and its service worker, which
   now precaches the 新刊候補 files as well.
2. **Top-level navigation.** While signed in, the header always offers the two
   sections, 買い物 and 新刊候補, one tap apart, with the current one marked.
   The ☰ menu keeps the shopping views; choosing one while 新刊候補 is shown
   returns to shopping. The floating scan button is hidden on 新刊候補. Each
   device reopens on the section it last showed, and `/shop/#triage` opens on
   新刊候補. The look (tabs, a segmented control, placement) is left to the
   design audit (#335).
3. **One sign-in, one language.** 新刊候補 uses the app's session (the shop's)
   and the app's language entries. Its own sign-in forms, EN toggle and sign-out
   button go.
4. **新刊候補 stays online-only inside the app.** Its candidates are not put in
   the snapshot, and its decisions are not queued: offline, the section says so
   and reloads when the network returns, as the page does today. A decision that
   sets `want` or `queued` is on the shopping list after the app's next sync,
   which the app runs when the owner leaves 新刊候補 after a decision.
5. **The old address leads to the app.** `/triage/` serves a small page instead
   of the old one. In a browser tab it goes straight to `/shop/#triage`. Opened
   from the old 新刊候補 Home Screen icon, it says 新刊候補 is now in 漫画女神
   and links there, so the owner can delete that icon.
6. **Deploy:** no route or compose change. `deploy:stage-apps` stages only the
   moved page for `/triage/`, and makes no 新刊候補 icons. `deploy:smoke`'s
   `triage page served` check is rewritten for the moved page and the 新刊候補
   files under `/shop/`. `deploy/README.md` step 13 is rewritten.
7. **Tests:** the triage WebKit tests in `tests/deploy/test_stack.py` are
   retargeted at the 新刊候補 section of `/shop/`, and the stack tests gain the
   navigation and moved-page scenarios. The CI `stack` workflow runs them.

### How an existing install migrates

- **漫画女神 on the iPhone and the iPad** (installed at `/shop/`): nothing to
  do. The next launch online finds the new `VERSION` and reloads into it, with
  its session, snapshot and outbox intact, because the scope and the storage key
  don't change.
- **新刊候補 on the iPad** (installed at `/triage/`): the next launch shows the
  moved page. The owner opens 漫画女神 and deletes the old icon. On iOS each
  Home Screen app has storage of its own, so the old icon's session is not the
  app's; this is read from Apple's documentation and is checked on the iPad at
  Gate 4. Nothing is lost either way: triage keeps nothing on the device.

## Non-goals

- **The look.** Colours, placement and the form of the section switch belong to
  #335's design audit. This change specifies behaviour only.
- **Offline 新刊候補** (candidates in the snapshot, decisions in the outbox). A
  follow-up issue after the trip, if the owner wants it.
- **Moving the app to a new path** (`/` or `/app/`). That would start a new
  install with empty storage, losing an unsent outbox. Post-trip at the
  earliest.
- **Retiring `/triage/` altogether**, and the unused `triage/config.js` on
  euterpe. After the owner has deleted the old icons.
- **#270** (title filter and batch actions on 新刊候補). Its own change; it
  builds on the section this change makes.
- **A candidate count on the section switch.**
- No schema, migration, RPC, loader or worker change.

## Capabilities

### New Capabilities

None. The navigation is the shop app's (`client/shopping-pwa`), and 新刊候補's
behaviour stays in `client/triage-page`, which now describes a section of that
app.

### Modified Capabilities

- `client/shopping-pwa`: one app with two sections and top-level navigation; the
  reopen-on-last-section and `#triage` rules; 新刊候補's decisions are the one
  exception to the offline write queue besides adds; the scan button is hidden
  on 新刊候補.
- `client/triage-page`: 新刊候補 is shown inside the app after the app's own
  sign-in; it uses the app's language; it is online-only and says so; a kept
  candidate reaches the shopping list; the old `/triage/` address leads to the
  app. The page's own install and icons are removed.

At archive, `client/triage-page`'s Purpose is updated by hand to say it is a
section of the shop app, and "the page" in its unchanged requirements (theme,
accent button, Amazon covers) reads as that section.

## ADRs and docs

- **ADR-003 §3** (the client is one installable PWA): this change brings the
  deployment back to one app. No ADR change.
- `openspec/changes/archive/2026-12-18-shopping-pwa/design.md` D8, D9, D12
  (storage key, service worker, sign-in reused from triage) and
  `…/2026-12-13-triage-page/design.md`: reread at design.
- `…/2026-12-21-shop-purchase-list/design.md` D8 (the ☰ menu).
- `deploy/README.md` steps 13 and 15; `docs/domain/`: none.
- **Japanese identifiers:** none in the schema. UI labels 新刊候補 (existing)
  and
  買い物 (new) live in `app/shop/i18n.js`; their final wording follows #335's
  label table.

## Impact

- `app/shop/`: `index.html` (the section's markup and the switch), a new module
  for the 新刊候補 section built from `triage.js`, `app.js` (sections, last
  section, `#triage`, sync after leaving), `i18n.js` (triage's labels), CSS from
  `triage.css`, `sw.js` (`PRECACHE`, `VERSION` by `mise run shop:version`).
- `app/triage/`: replaced by the moved page; its icons, manifest, CSS and JS are
  deleted.
- `scripts/deploy/stage_apps.py`, `scripts/deploy/smoke.py`, `mise.toml` task
  descriptions, `deploy/README.md`.
- Tests: `tests/deploy/test_stack.py` (triage tests),
  `tests/deploy/test_smoke.py`, `tests/deploy/test_deploy_tasks.py`,
  `tests/app/test_shop_files.py`, `tests/app/test_app_theme.py`,
  `tests/app/test_triage_vendor.py`.
- euterpe: `deploy:sync` only. No root step, no migration, no worker rebuild.

## Questions for Gate 1

Each with my recommendation; the owner's answer replaces it.

1. **One install and one service worker, or two?** _Recommend one: the shop's,
   at `/shop/`, named 漫画女神, with its icon._ The shop already has the service
   worker and the one-version reload, and triage has neither; two workers on one
   origin would mean two caches and two versions to keep in step.
2. **Does 新刊候補 work offline?** _Recommend no, not in this change._ It stays
   online-only inside the app and says so when offline. Making it offline means
   putting candidates in the snapshot and decisions in the outbox, with a rule
   for a candidate decided elsewhere meanwhile: about 3–4 more hours, and triage
   is an iPad-at-home task. File it post-trip if wanted.
3. **URLs: where does the app live, and what happens to `/triage/`?**
   _Recommend: the app stays at `/shop/`, and `/triage/` becomes the moved page
   (redirect in a browser tab, a link from the old icon)._ Moving the app to `/`
   or `/app/` would mean reinstalling it with empty storage, and an unsent
   outbox would stay behind in the old install. `/shop/` is a slightly wrong
   name for an app with two sections; renaming it can wait.
4. **Top navigation and the ☰ menu.** _Recommend: a two-entry section switch in
   the header (買い物 / 新刊候補), always visible when signed in; the ☰ menu
   keeps the shopping views, language and sign-out; the scan button hides on
   新刊候補; each device reopens on its last section._ Alternative: 新刊候補 as
   one more ☰ entry and no switch; cheaper by about half an hour, but it is not
   the "top nav" the owner asked for, and it hides triage two taps deep on the
   iPad. The switch's look is the design audit's.
5. **Sign-in.** _Recommend one sign-in: the shop's session._ The old triage
   session is abandoned; sign-out in the menu signs out of both sections.
6. **Deploy and icons.** _Recommend: no route change; `/triage/` is staged as
   the moved page only; the owner's `triage.png` art goes unused (kept in the
   private folder, not deleted); `triage/config.js` on euterpe stays until
   `/triage/` is retired._ No root step on euterpe.
7. **Tests.** _Recommend: move the existing triage WebKit tests onto the section
   rather than add new ones, and add one test each for the switch, the reopen
   rule, the moved page and the kept-candidate sync._
8. **Process.** _Recommend the light path_ (proposal, spec deltas, a short
   design.md and tasks.md approved together after this gate), so the build can
   start on 2026-12-22 and be on the devices by 2026-12-23.
