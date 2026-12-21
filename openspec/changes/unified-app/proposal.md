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
reviewing both apps now; this change adds one entry to the ☰ menu it already
covers, and asks it for nothing new.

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

1. **新刊候補 becomes a view of the shop app.** The triage list, its four
   actions, its Amazon covers and its credit line move into the app at `/shop/`
   as one more view. The app keeps its name (漫画女神), its scope, its manifest,
   its icon and its service worker, which now precaches the 新刊候補 files as
   well.
2. **Navigation: one more ☰ entry** (owner, Gate 1, 2026-12-21). The ☰ menu
   gains 新刊候補 beside 買い物リスト, 検索, 会計 and 購入履歴. Choosing it
   shows the candidate list; choosing a shopping view from the menu returns to
   shopping. There is no other navigation between them. Kept from the first
   draft, because each still makes sense as a menu entry:
   - **the scan button hides on 新刊候補**: scanning is a shopping action, and
     on the iPad the button would cover the candidates' action buttons;
   - **the app reopens on 新刊候補 when it was shown last**: on the iPad, where
     triage is the main use, this saves opening the menu on every launch;
     otherwise the app opens on 買い物リスト, as now;
   - **`/shop/#triage` opens 新刊候補**: the moved page at `/triage/` (item 5)
     needs an address that lands on it.
3. **One sign-in, one language.** 新刊候補 uses the app's session (the shop's)
   and the app's language entries. Its own sign-in forms, EN toggle and sign-out
   button go.
4. **新刊候補's list stays online-only; its decisions are queued** (revised at
   Gate 2: the owner chose one write path, design "Approaches" B). Its
   candidates are not put in the snapshot: offline, the view says so and reloads
   when the network returns, as the page does today. Each decision is an outbox
   write, applied to the device's lists at once and sent by the same replay as
   every other write, so a `want` or `queued` is on the shopping list
   immediately. A decision another device beat lands in 要確認. A new RPC,
   idempotent by op id, makes a replay safe (design D10).
5. **The old address leads to the app.** `/triage/` serves a small page instead
   of the old one. In a browser tab it goes straight to `/shop/#triage`. Opened
   from the old 新刊候補 Home Screen icon, it says 新刊候補 is now in 漫画女神,
   to open 漫画女神 from the Home Screen, and that this icon can be deleted. It
   shows no link: a link out of an installed app opens Safari, where the owner
   isn't signed in (Gate 2; design D6).
6. **Kept adds and unlinked 出版社 names move into 新刊候補** (Gate 2; owner:
   "yes, consolidate it all"). The list of adds, with every kept-add action, and
   「未登録の出版社名」 move from 検索 to 新刊候補, above the candidates, and
   the 要確認の追加 count opens 新刊候補 there. They are moved, not duplicated,
   and work offline. This fixes #379 (design D19).
7. **The owner's choice beats the worker's release** (Gate 2; owner: "A"). A
   decision still applies when only the discovery worker's release has moved the
   copy since it was pending; the worker's function records its releases so the
   server can tell (design D18).
8. **Deploy:** one migration, applied by `deploy:migrate` before `deploy:sync`
   (revised at Gate 2; design D17), which `deploy:sync` now checks (Gate 2;
   design D20). No route or compose change. `deploy:stage-apps` stages only the
   moved page for `/triage/`, and makes no 新刊候補 icons. `deploy:smoke`'s
   `triage page served` check is rewritten for the moved page and the 新刊候補
   files under `/shop/`. `deploy/README.md` step 13 is rewritten.
9. **Tests:** the triage WebKit tests in `tests/deploy/test_stack.py` are
   retargeted at the 新刊候補 view of `/shop/`, and the stack tests gain the
   menu-entry, reopen and moved-page scenarios. The CI `stack` workflow runs
   them.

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

- **The look.** How the new menu entry and the 新刊候補 view look belongs to
  #335's design audit. This change specifies behaviour only.
- **A navigation bar or switch outside the ☰ menu** (the owner chose the menu
  entry at Gate 1).
- **Offline 新刊候補 candidates** (the list in the snapshot). A follow-up issue
  after the trip, if the owner wants it. Decisions are queued (revised at Gate
  2).
- **Moving the app to a new path** (`/` or `/app/`). That would start a new
  install with empty storage, losing an unsent outbox. Post-trip at the
  earliest.
- **Retiring `/triage/` altogether**, and the unused `triage/config.js` on
  euterpe. After the owner has deleted the old icons.
- **#270** (title filter and batch actions on 新刊候補). Its own change; it
  builds on the view this change makes.
- **A candidate count on the menu entry.**
- No loader or worker change. (Revised at Gate 2: one migration adds the
  decision RPC and its op-id table, design D10.)

## Capabilities

### New Capabilities

None. The navigation is the shop app's (`client/shopping-pwa`), and 新刊候補's
behaviour stays in `client/triage-page`, which now describes a view of that app.

### Modified Capabilities

- `client/shopping-pwa`: the ☰ menu gains 新刊候補; the reopen-on-新刊候補 and
  `#triage` rules; 新刊候補's decisions go through the offline write queue
  (revised at Gate 2); the scan button is hidden on 新刊候補; the kept adds and
  unlinked 出版社 names are shown in 新刊候補, reached from their count (Gate
  2).
- `client/triage-page`: 新刊候補 is shown inside the app after the app's own
  sign-in; it uses the app's language; its list is online-only and says so; its
  decisions are queued, and one handled elsewhere lands in 要確認 (revised at
  Gate 2); the owner's decision beats the worker's release (Gate 2); a kept
  candidate reaches the shopping list at once; the old `/triage/` address leads
  to the app, with a message and no link from the old icon (Gate 2). The page's
  own install and icons are removed.

At archive, `client/triage-page`'s Purpose is updated by hand to say it is a
view of the shop app, and "the page" in its unchanged requirements (theme,
accent button, Amazon covers) reads as that view.

## ADRs and docs

- **ADR-003 §3** (the client is one installable PWA): this change brings the
  deployment back to one app. No ADR change.
- `openspec/changes/archive/2026-12-18-shopping-pwa/design.md` D8, D9, D12
  (storage key, service worker, sign-in reused from triage) and
  `…/2026-12-13-triage-page/design.md`: reread at design.
- `…/2026-12-21-shop-purchase-list/design.md` D8 (the ☰ menu).
- `deploy/README.md` steps 13 and 15; `docs/domain/`: none.
- **Japanese identifiers:** none in the schema. the UI label 新刊候補 (existing)
  moves into `app/shop/i18n.js`; its final wording follows #335's label table.

## Impact

- `app/shop/`: `index.html` (the view's markup and its menu entry), a new module
  for the 新刊候補 view built from `triage.js`, `app.js` (the menu entry,
  reopening on 新刊候補, `#triage`; no sync on leaving, revised at Gate 2),
  `i18n.js` (triage's labels), CSS from `triage.css`, `sw.js` (`PRECACHE`,
  `VERSION` by `mise run shop:version`).
- `app/triage/`: replaced by the moved page; its icons, manifest, CSS and JS are
  deleted.
- `scripts/deploy/stage_apps.py`, `scripts/deploy/smoke.py`, `mise.toml` task
  descriptions, `deploy/README.md`.
- Tests: `tests/deploy/test_stack.py` (triage tests),
  `tests/deploy/test_smoke.py`, `tests/deploy/test_deploy_tasks.py`,
  `tests/app/test_shop_files.py`, `tests/app/test_app_theme.py`,
  `tests/app/test_triage_vendor.py`.
- `app/shop/sync.js` (the decision kind) and a new migration with its pgTAP file
  (revised at Gate 2; design D3, D10, D11).
- (Gate 2) `release_pending_copies` re-created in the same migration with a
  `copy_release` table; the adds sections moved from 検索 in `index.html` and
  `app.js`; `scripts/deploy/migrate.py --check` and a `deploy:migrated` task
  that `deploy:sync` depends on; the kept-add tests in
  `tests/deploy/test_shop_stack.py`; `tests/deploy/test_migrate.py`.
- euterpe: `deploy:migrate`, then `deploy:sync`. No root step, no worker
  rebuild.

## Owner's answers (Gate 1, 2026-12-21)

1. **One install and one service worker:** as proposed, the shop's, at `/shop/`,
   named 漫画女神.
2. **新刊候補 offline:** not needed; it stays online-only, as proposed. (Revised
   at Gate 2: the list stays online-only, but decisions are queued, the owner's
   approach choice B on 2026-12-21.)
3. **URLs:** as proposed. The app stays at `/shop/`; `/triage/` becomes the
   moved page.
4. **Navigation: changed.** 新刊候補 is one more entry in the ☰ menu, with no
   header switch. The scan button stays hidden on 新刊候補, and the reopen rule
   and `/shop/#triage` are kept (see What Changes, item 2).
5. **Sign-in:** one, the shop's session, as proposed. Sign-out in the menu signs
   out of the whole app.
6. **Icons and deploy:** as proposed. The 漫画女神 icon; the owner's
   `triage.png` art stays in the private folder, unused; no route change and no
   root step.
7. **Tests:** as proposed. The existing triage WebKit tests move onto the view
   rather than being duplicated, with one new test each for the menu entry, the
   reopen rule, the moved page and the kept-candidate sync.
8. **Process: changed.** The full process: Gate 2 approves `design.md`, written
   through brainstorming, and Gate 3 approves `plan.md`. No light path.

## Owner's answers (Gate 2, 2026-12-21)

1. **Approach:** "B", one write path: decisions are queued (design
   "Approaches").
2. **The worker's release:** "A". The owner's decision still applies when only
   the discovery worker's release has moved the copy; another device's decision
   still wins (design D18).
3. **Kept adds:** "yes, consolidate it all". The kept adds and unlinked 出版社
   names move into 新刊候補 (design D19), fixing #379.
