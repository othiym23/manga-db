# Proposal: pwa-theme-and-icons

Change issues: #276 (theme) and #272 (icons). Both apps, one change, because
both touch the same files (each app's CSS, `index.html` head and manifest) and
the shop app's precache version.

## Why

The owner leaves for Japan about 2026-12-25 (milestone "Japan trip", due
2026-12-24) and will install both PWAs on the iPhone and iPad before then. Today
they look like two different apps:

- the shop app (`app/shop/shop.css`) is dark only, with `--accent: #ff6b74`;
- the triage page (`app/triage/triage.css`) follows the system theme, with
  `--accent: #b5303a` in light and `#ff6b74` in dark;
- the 欲しい button (triage) and the カゴに入れる button (shop) do the same job,
  the main action on a card, and look nothing alike.

Neither has a real icon. The shop app ships placeholder `icon-192.png` and
`icon-512.png` and uses the 192 px one as `apple-touch-icon`. The triage page
has no manifest and no icon, so Add to Home Screen on the iPad uses a screenshot
of the page. An installed icon updates only when the shortcut is re-added (iOS
caches it at install time), so the icons should land before the owner installs
the apps for the trip.

## Owner decisions (2026-12-18)

Decided in #276, using the colour lab artifact linked there:

1. **Accents:** `#5BCEFA` (accent) and `#F5A9B8` (second accent).
2. **Both apps follow `prefers-color-scheme`**: light and dark, switching with
   the system. The shop app gains a light theme.
3. **Buttons are variant A:** pastel fills in the exact accent colours, in both
   themes, with near-black text `#1d1d1f`.
4. **One button style for the main action:** 欲しい (triage) and カゴに入れる
   (shop) share it. Blue (`#5BCEFA`) is the primary action, pink (`#F5A9B8`) the
   secondary.

Decided in #272 (2026-12-18): the owner supplies one square PNG per app, at
least 1024×1024, and the repo generates the sizes from it.

## What Changes

- **One palette for both apps, light and dark.** The shop app takes the triage
  page's light neutrals (`--bg #f6f5f2`, `--card #ffffff`, `--text #1d1d1f`,
  `--muted #6b6b70`, `--line #d8d6d0`, `--error #b00020`) under
  `prefers-color-scheme: light`, and keeps its dark neutrals (`#111113`,
  `#1c1c1f`, `#ececef`, `#9a9aa2`, `#34343a`, `#ff7b7b`), which the triage
  page's dark theme already shares. The shop's `<meta name="color-scheme">`
  becomes `light dark`.
- **Accents replace `--accent`.** Every use of `var(--accent)` today is one of
  two kinds, and each gets its own token:
  - **fills** (buttons): the exact `#5BCEFA` or `#F5A9B8`, near-black text, in
    both themes. Today: triage's `form button[type="submit"]` and
    `.actions button[data-action="want"]` (white text), and the shop's
    `#board button[type="submit"]` (購入を記録, `var(--bg)` text). The
    カゴに入れる button (`.card button.cart`) has no fill today and gains the
    primary style.
  - **text and outlines drawn in an accent:** the shop's
    `button[aria-pressed="true"]` (pressed preset and filter buttons),
    `#offline` (the オフライン badge), `#free[open] summary`, `#list h3` (the
    レーベル headings), `.card .status` (status chips),
    `#scan-result[data-kind="owned"] .kind`, and the `owned` status in search
    and circle results (所蔵済み). The triage page has none today. Dark theme:
    the exact colours. Light theme: see open question 1.
- **Theme colour follows the scheme.** Each app's `index.html` carries two
  `<meta name="theme-color">` tags with `media="(prefers-color-scheme: light)"`
  and `media="(prefers-color-scheme: dark)"`, set to that theme's `--bg`. The
  manifest's `theme_color` and `background_color` hold one value each (open
  question 4).
- **Icons from an owner-supplied source.** A `mise run icons` task makes, from
  each app's source PNG, with macOS `sips`: a 180 px `apple-touch-icon`, 192 px
  and 512 px manifest icons, and a 512 px `maskable` icon. The generated PNGs
  are committed, so CI and euterpe need no image tools. Until the owner's
  sources arrive, the task runs on a placeholder source, so the wiring and tests
  land first and the art is one commit later.
- **The triage page becomes installable:** a `manifest.json` (name, `start_url`
  `/triage/`, `scope` `/triage/`, `display` `standalone`, icons),
  `<link rel="manifest">`, the 180 px `apple-touch-icon`, and
  `apple-mobile-web-app-capable` / `-title`. It gets no service worker: being
  offline is not one of its requirements.
- **The shop app:** its manifest gains the maskable entry, `apple-touch-icon`
  points at the 180 px file, `sw.js`'s `PRECACHE` lists the new files, and
  `mise run shop:version` updates `VERSION` so installed copies pick up the new
  CSS and icons.
- **Tests:** a pytest checks each manifest's icons exist at their declared size
  (PNG header, no image library) and each `apple-touch-icon` is 180×180; the
  existing Playwright suites in `check:stack` gain colour checks under
  `page.emulate_media(color_scheme=…)` for both schemes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/triage-page`: adds requirements for following the system theme with
  the shared palette and button style, and for being installable with the
  owner's icon.
- `client/shopping-pwa`: adds the same requirements for the shop app, plus
  accent text that stays legible in both themes. **This capability exists only
  as a delta** in the unarchived change `shopping-pwa` (#83), which ADDs it;
  `openspec/specs/client/shopping-pwa/` does not exist yet. This change
  therefore ADDs new requirements to it and MODIFIES none of `shopping-pwa`'s,
  so neither change edits the other's text. Archive `shopping-pwa` first; then
  this change's requirements append to the spec it creates. Nothing in
  `shopping-pwa`'s spec delta says "dark": the dark-only theme is its design D8,
  which this change supersedes for the look.

## Impact

- `app/shop/`: `shop.css`, `index.html`, `manifest.json`, `sw.js` (`PRECACHE`,
  `VERSION`), the icon PNGs; `cart.js` or `app.js` only if the cart button's
  classes change.
- `app/triage/`: `triage.css`, `index.html`, new `manifest.json` and icon PNGs.
- `mise.toml`: the `icons` task. `scripts/app/shop_files.py` if the source image
  sits inside `app/shop/` (open question 3).
- Tests: `tests/app/` (manifest icons), `tests/deploy/test_shop_stack.py` and
  the triage section of `tests/deploy/test_stack.py` (computed colours).
- Deploy: `deploy:sync` as usual, then re-add both Home Screen shortcuts on each
  device. No schema, migration, loader or worker change; `serve.json` already
  serves every file under `/triage/` and `/shop/`.

## Relies on / affects

- ADR-003 §3 (the client is an installable PWA). No ADR change: the palette is a
  look, not a decision that outlives the change.
- `docs/domain/glossary.md`: レーベル (UI label for シリーズ). No new Japanese
  identifiers.
- `openspec/changes/shopping-pwa/design.md` D8 (dark theme): superseded for the
  shop app's colours.

## Non-goals

- A user-facing theme switch: the apps follow the system only.
- Redesigning layout, type, spacing or any screen beyond colour, the button
  style and icons.
- Designing the icon art: the owner supplies it.
- Generating icons on Linux or in CI, or checking that committed icons match
  their source (only their sizes).
- A service worker or offline support for the triage page.
- Splash screens (`apple-touch-startup-image`).

## Open questions for the owner (answered at Gate 1, owner, 2026-12-18)

The owner's answers, which the spec deltas follow:

1. **Accent text in the light theme:** lighter than recommended below, by the
   owner's choice: each accent darkened just far enough for 2.5:1 on `#ffffff`
   and 2.3:1 on `#f6f5f2` (the owner reads 10% darker comfortably; this is the
   compromise). Blue `#4CADD2` (16% darker than `#5BCEFA`; 2.56:1 and 2.34:1),
   pink `#D3919E` (14% darker than `#F5A9B8`; 2.53:1 and 2.32:1). This is below
   WCAG AA (4.5:1) on purpose. The dark theme keeps the exact colours.
2. **Pink only for 「カゴの中 ✓」**, as recommended, for the first iteration;
   the owner may refine it after use.
3. **Icon sources** in `app/icon-sources/`, as recommended.
4. **`#111113`** in both manifests, as recommended; the owner will judge it in
   practice.
5. **「新刊候補」** for the triage page, as recommended.

The questions as asked:

1. **Text drawn in an accent colour** (レーベル headings, status chips, the
   オフライン badge, 所蔵済み, pressed filter buttons). On the dark background
   the exact colours pass WCAG AA easily (`#5BCEFA` 10.47:1 on `#111113`, 9.43:1
   on the card `#1c1c1f`; `#F5A9B8` 10.10:1 and 9.11:1). On light they fail
   (`#5BCEFA` 1.80:1 on white, 1.65:1 on `#f6f5f2`; `#F5A9B8` 1.87:1 and
   1.71:1). **Recommendation:** dark theme uses the exact colours; light theme
   uses each accent scaled toward black (same hue) just far enough to pass 4.5:1
   on _both_ light surfaces, since accent text sits on the page (レーベル
   headings) and on cards (status chips):

   | Accent    | Light-theme text shade | on `#ffffff` | on `#f6f5f2` |
   | --------- | ---------------------- | ------------ | ------------ |
   | `#5BCEFA` | `#357892`              | 4.94:1       | 4.53:1       |
   | `#F5A9B8` | `#92646D`              | 4.92:1       | 4.52:1       |

   The shades first estimated before this proposal, `#377D98` and `#976872`,
   pass on white (4.62:1, 4.63:1) but not on the page background (4.23:1,
   4.24:1), so they would fail under the レーベル headings. The spec deltas
   below are written for this recommendation; if the owner keeps the exact
   colours in light too, the "accent text is legible" requirement is dropped.

2. **Which buttons are pink.** Blue is the primary action: 欲しい, カゴに入れる,
   and (recommended) the sign-in submit buttons and 購入を記録, which have an
   accent fill today. **Recommendation:** pink for the "already done" state of a
   primary button: the cart button once it reads 「カゴの中 ✓」, so a card in
   the cart is visible at a glance. Triage's 後で, 調べる and 見送り stay plain
   (card-coloured). The spec deltas assume this.

3. **Where the source images live.** #272 names `app/shop/icon-source.png` and
   `app/triage/icon-source.png`. In `app/shop/` the shop's file check requires
   every file to be in `sw.js`'s `PRECACHE`, so a ≥1024 px source would be
   downloaded by every install; and `deploy:sync` copies both folders whole, so
   both sources would be served. **Recommendation:** keep the sources out of the
   served folders, as `app/icon-sources/shop.png` and
   `app/icon-sources/triage.png`. (Keeping #272's paths works too, at the cost
   of an exclusion in `shop_files.py` and in `deploy:sync`, and a change to the
   "Source image not shipped" scenarios.) The spec deltas assume the
   recommendation.

4. **The manifest's single `theme_color` and `background_color`.** A manifest
   holds one value for each; iOS uses the `theme-color` meta tags (which follow
   the scheme) and ignores both for its own splash. **Recommendation:** the dark
   `#111113` in both manifests, so the worst case is a dark flash in light mode
   rather than a white flash in a dark shop.

5. **The triage page's Home Screen name.** **Recommendation:** 「新刊候補」, its
   `<title>` and heading; the shop app stays 「漫画女神」.

## Notes

- Pastel fills against the light page (1.65:1 to 1.87:1) are fine for WCAG
  1.4.11: the button's text label identifies it, and that text is near-black on
  the fill (`#1d1d1f` on `#5BCEFA` 9.34:1, on `#F5A9B8` 9.02:1).
- The existing muted and error colours already pass in both themes: light
  `--muted #6b6b70` 5.30:1 on white and 4.86:1 on `#f6f5f2`; light
  `--error #b00020` 7.33:1 and 6.72:1; dark `--muted #9a9aa2` 6.75:1 on
  `#111113` and 6.09:1 on `#1c1c1f`; dark `--error #ff7b7b` 7.52:1 and 6.78:1.
  They stay as they are.

## Size

By the real work: two CSS files' colour tokens and a dozen selectors, two
`index.html` heads, one new manifest, a short `sips` task, one pytest and a
handful of Playwright assertions. About half a day, plus the owner's art.
