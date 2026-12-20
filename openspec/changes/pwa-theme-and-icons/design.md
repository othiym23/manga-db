# Design: pwa-theme-and-icons

**Gate 1 approved 2026-12-18** (comment on #276). This is the Gate 2 design
(docs/workflow.md step 2), written 2026-12-19 on `main` at `cb48ce0` (after
#299, #301, #306 receipt-details, #308 and #313). Inputs: `proposal.md`, the
spec deltas in this folder, `app/shop/` and `app/triage/`,
`scripts/app/shop_files.py`, `mise.toml`, `tests/app/`,
`tests/deploy/test_shop_stack.py` and `tests/deploy/test_stack.py`, issues #276
and #272. The owner's colour lab artifact was not readable here; the colours
come from the issue and the proposal.

Each decision says who made it:

- **owner, 2026-12-18:** decided in #276 or #272, or answered at Gate 1;
- **design call:** made while writing this design, not yet seen by the owner.
  The real choices among them are numbered under "Design calls" at the end.

## Owner decisions carried in (owner, 2026-12-18)

- Accents `#5BCEFA` (primary) and `#F5A9B8` (secondary).
- Both apps follow `prefers-color-scheme`; the shop app gains a light theme.
- Buttons are variant A: pastel fills in the exact accents, in both themes, with
  near-black text `#1d1d1f`.
- One button style for the main action on a card, shared by the triage page's
  `want` button and the shop's カゴに入れる. Pink only for 「カゴの中 ✓」.
- Accent _text_: dark theme the exact accents; light theme `#4CADD2` and
  `#D3919E`, below WCAG AA by the owner's choice (2.56:1 and 2.53:1 on white,
  2.34:1 and 2.32:1 on `#f6f5f2`).
- `#111113` as `theme_color` and `background_color` in both manifests.
- The triage page's Home Screen name is 「新刊候補」.
- Icon sources in `app/icon-sources/`, one square PNG of at least 1024 px per
  app; the repo makes the sizes and commits them.

## What changed since Gate 1

- **#299 relabelled the triage `want` button 「買いたい」**
  (`app/triage/ triage.js:52`, `index.html:124`). Nothing in `app/`
  says 欲しい any more. The spec deltas named the button 欲しい; this design
  corrects them (D12).
- **receipt-details (#306) added accent and error uses on the 会計 board:** the
  「複本」 mark (`shop.css:514`, `#board-lines .mark`, accent), the new-store
  form's `aria-invalid` border (`shop.css:534`, error), the discount and tax
  rows and the pending-receipts list (muted). #308 added the time-clash notice
  `#board-notice` (`shop.css:674`, error) and `aria-invalid` on the store name
  (`app.js:380`). #296 added the storage line, whose warning state is
  `#storage.warn` in the accent (`shop.css:329`). #301's 「要確認」 uses the
  error colour (`shop.css:723`). All of these are token uses, so they follow the
  theme once the tokens do; D3 says which token each gets.
- **receipt-details also added a second 「カゴに入れる」:** the button on an
  owned copy's scan result (`scan.js:465`, class `cart-owned`), which puts
  another copy of a volume already owned on the board after a confirmation.
  Design call 3 asks whether it shares the primary style.
- **`shopping-pwa` was archived (#300):** `openspec/specs/client/shopping-pwa/`
  now exists, so the shop delta's ADDED requirements append to it directly. The
  delta's comment saying otherwise is corrected (D12).

## Today (file:line)

- **`app/shop/shop.css`** is dark only: `:root` sets `color-scheme: dark` and
  the dark tokens (`:4-13`), with `--accent: #ff6b74` (`:11`). Accent uses:
  `button[aria-pressed="true"]` border and text (`:78-81`: the bottom bar's view
  buttons, the presets, the filter chips and the cart button once in the cart),
  `#offline` (`:83-90`), `#free[open] summary` border (`:198`), `#list h3` (the
  レーベル headings, `:228-231`), `.card .status` (`:277-285`), `#storage.warn`
  (`:329`), `#board-lines .mark` (`:514`), `#board button[type="submit"]` fill
  with `color: var(--bg)` (`:589-595`), `#scan-result[data-kind="owned"] .kind`
  (`:650`), and the `owned` status in search and circle results (`:718-721`).
  Hard-coded colours: `#camera` background `#000` (`:320`, `:604`) and the
  full-size image's backdrop `rgb(0 0 0 / 0.85)` (`:308`).
- **`app/triage/triage.css`** has both themes (`:3-32`), `--accent #b5303a`
  light and `#ff6b74` dark. Accent fills: `form button[type="submit"]`
  (`:115-119`) and `.actions button[data-action="want"]` (`:209-213`), both with
  hard-coded `color: #fff`. `#notice` inverts text and background (`:128-138`).
- **No colour is set from JavaScript** in either app (no `.style.` or inline
  `style=`); JS sets only state attributes the CSS reads: `aria-pressed`
  (`app.js:190`, `:251`, `lists.js:272`, `:396`), `aria-invalid` (`app.js:380`,
  `cart.js:698-738`), `data-status`, `data-state` and `data-kind`
  (`lists.js:282`, `search.js:137`, `:286`, `adds.js:117`, `scan.js:442`), and
  `#storage`'s `warn` class (`app.js:145`).
- **Heads:** the shop's `index.html:9-15` has `color-scheme` `dark`, one
  `theme-color` `#111113`, `apple-mobile-web-app-capable` and `-title`
  (漫画女神), the manifest, and `apple-touch-icon` → `icon-192.png`. The triage
  page's `index.html:9` has `color-scheme` `light dark` and no manifest, icon or
  theme colour.
- **Manifest:** `app/shop/manifest.json` has `start_url` and `scope` `./`,
  `#111113` for both colours, and two icons (192, 512, no `purpose`). The icons
  are a coral ring on `#111113`, 8-bit RGB, no alpha.
- **Service worker:** `sw.js:5` `VERSION` is a content hash written by
  `mise run shop:version`; `PRECACHE` (`:6-29`) must name exactly the folder's
  files (`shop_files.py:31-68`, checked by `tests/app/test_shop_files.py`), so
  any new file under `app/shop/` must be listed, and any change to a listed file
  needs a new `VERSION`.
- **Deploy:** `deploy:sync` (`mise.toml:81-85`) rsyncs `app/triage` and
  `app/shop` whole, without `--delete`. A file kept out of those folders is
  never served; a file renamed inside them leaves the old one on euterpe.
- **Tests:** `ci.yml` runs `mise run check`, `pytest -q` (which includes
  `tests/app/`, no browser) and `db:test`. The WebKit tests
  (`test_shop_stack.py`, the triage section of `test_stack.py`) run in the
  `stack` workflow, which triggers on `app/**`.

## Decisions

### D1. Tokens: one palette, two semantic accent kinds (owner, 2026-12-18; names: design call)

Both CSS files get the same token block, light in `:root` and dark under
`@media (prefers-color-scheme: dark)`, as `triage.css` is laid out today:

| Token             | Light     | Dark      | Used for                                   |
| ----------------- | --------- | --------- | ------------------------------------------ |
| `--bg`            | `#f6f5f2` | `#111113` | page, header, bottom bar                   |
| `--card`          | `#ffffff` | `#1c1c1f` | cards, plain buttons, inputs               |
| `--text`          | `#1d1d1f` | `#ececef` | text                                       |
| `--muted`         | `#6b6b70` | `#9a9aa2` | secondary text                             |
| `--line`          | `#d8d6d0` | `#34343a` | borders                                    |
| `--error`         | `#b00020` | `#ff7b7b` | errors, refusals, warnings                 |
| `--primary`       | `#5BCEFA` | `#5BCEFA` | primary button fill                        |
| `--secondary`     | `#F5A9B8` | `#F5A9B8` | secondary fill (「カゴの中 ✓」)            |
| `--on-pastel`     | `#1d1d1f` | `#1d1d1f` | text on either fill                        |
| `--accent-text`   | `#4CADD2` | `#5BCEFA` | text and outlines drawn in the blue accent |
| `--accent-text-2` | `#D3919E` | `#F5A9B8` | the same in pink (unused for now; D3)      |

- **`--accent` is removed** from both files, so a leftover use is caught by the
  undefined-token check (D9) rather than silently falling back.
- **Why two kinds:** every accent use today is either a fill behind dark text
  (exact colours in both themes) or text and outlines (theme-dependent shade).
  Naming the kind, not the colour, lets #280, #281 and #316 pick the right one
  without reading this design.
- **`--accent-text-2` is defined though unused** (D3 puts no text in pink): the
  spec names both shades, and the next UI that wants pink text should find it
  with the right light value rather than reach for `--secondary` (1.87:1 on
  white).
- **The block is duplicated, not shared.** Rejected: one `app/theme.css` copied
  into both folders by a task (a chore, and drift between runs); a symlink
  (`deploy:sync`'s `rsync -l` would ship a dangling link); a third served path
  (`serve.json` and the shop's precache are per folder). A unit test (D9) keeps
  the two blocks equal.
- **`color-scheme: light dark`** in the shop's `:root` and its
  `<meta name="color-scheme">`, so form controls and scrollbars follow too.
- **Unchanged hard-coded colours:** the camera's `#000` and the full-size
  image's black backdrop stay black in both themes: they frame a photo, not the
  page. `#notice` (triage) keeps inverting `--text` and `--bg`.

### D2. One button rule per app: `button.primary` (design call)

```css
button.primary {
  border-color: var(--primary);
  background: var(--primary);
  color: var(--on-pastel);
}

button.primary[aria-pressed="true"] {
  border-color: var(--secondary);
  background: var(--secondary);
}
```

- **A class in the markup, not a list of selectors in the CSS.** The class goes
  on: the shop's sign-in and 確認 submits (`index.html:65`, `:82`), both card
  templates' cart buttons (`:413`, `:428`, `class="cart primary"`)
  and 購入を記録
  (`:373`); the triage page's sign-in and 確認 submits and its `want` button in
  the card template. New UI (#280, #281, #316) opts in with one word.
  `#board button[type="submit"]` keeps only its size and weight (`min-height`,
  `font-weight`); triage's two fill rules and their `color: #fff` go.
- **Pink is the pressed state of a primary button,** which is exactly
  「カゴの中 ✓」 today: `setCartButton` (`lists.js:268-273`) already sets
  `aria-pressed="true"` with that label, so no JavaScript changes. Its
  specificity (0,2,1) beats the generic pressed rule (0,1,1), so the in-cart
  button is filled pink with near-black text, not outlined.
- **Rejected:** selectors on existing attributes only (no markup change): a
  growing selector list in two files, and nothing for new UI to opt into. A
  `.secondary` class: nothing uses a pink button except as the pressed state.
- **Font weight, radius and size are unchanged** (non-goal: no redesign);
  購入を記録 keeps its 52 px height and bold.
- Blue and pink fills differ by hue only (1.04:1 between them); the in-cart
  state also changes the label and `aria-pressed`, so it does not rely on
  colour.

### D3. Which token each accent use gets (owner, 2026-12-18; storage line: design call)

| Element (shop.css line)                                                      | Token                                         |
| ---------------------------------------------------------------------------- | --------------------------------------------- |
| pressed buttons: bar views, presets, chips (`:78`)                           | `--accent-text` (border and text)             |
| `#offline` badge (`:83`)                                                     | `--accent-text`                               |
| `#free[open] summary` border (`:198`)                                        | `--accent-text`                               |
| レーベル headings `#list h3` (`:228`)                                        | `--accent-text`                               |
| status chips `.card .status` (`:277`), including 「カゴの中」                | `--accent-text`                               |
| 「複本」 `#board-lines .mark` (`:514`)                                       | `--accent-text`                               |
| 所蔵済み: `#scan-result[data-kind="owned"] .kind`, search and circle `owned` | `--accent-text`                               |
| `#storage.warn` (`:329`)                                                     | `--error` (design call 2)                     |
| 購入を記録 (`:589`), カゴに入れる, sign-in submits                           | `button.primary` (D2)                         |
| 「カゴの中 ✓」                                                               | `button.primary[aria-pressed="true"]` (D2)    |
| triage `want` (「買いたい」) and sign-in submits                             | `button.primary` (D2)                         |
| everything already on `--muted`, `--error`, `--line`                         | unchanged token, new light value for the shop |

- **All accent text is blue** (design call 1): Gate 1 kept pink for
  「カゴの中 ✓」 only, and one text colour keeps the status chip, the badge and
  the headings reading as one system.

### D4. Theme colour in the head (owner, 2026-12-18)

Both `index.html` heads carry:

```html
<meta
  name="theme-color"
  media="(prefers-color-scheme: light)"
  content="#f6f5f2"
/>
<meta
  name="theme-color"
  media="(prefers-color-scheme: dark)"
  content="#111113"
/>
```

and both manifests `"theme_color": "#111113"`, `"background_color": "#111113"`.
No `apple-mobile-web-app-status-bar-style` is added; the shop has none today.
How the installed apps' status bar looks in light mode is not verified here: the
owner sees it on the device at Gate 4, and the scenario is only that the tags
are present.

### D5. The triage page becomes installable (owner, 2026-12-18)

- New `app/triage/manifest.json`: `name` and `short_name` 「新刊候補」, `lang`
  `ja`, `start_url` and `scope` `./` (which resolve to `/triage/`, as the shop's
  `./` resolves to `/shop/`, and keep working under the stack tests' origin),
  `display` `standalone`, the two colours, and the icons of D6.
- Head: `<link rel="manifest">`,
  `<link rel="apple-touch-icon" href="icon-180.png">`,
  `<link rel="icon" type="image/png" sizes="192x192" href="icon-192.png">`,
  `apple-mobile-web-app-capable` `yes` and `apple-mobile-web-app-title`
  「新刊候補」.
- No service worker (non-goal). The installed page needs the network, as the
  page in Safari does today.
- **The installed page has its own storage on iOS,** separate from Safari, so
  the owner signs in once (password and code) after adding it to the Home
  Screen. This is part of installing, not a recurring step; the deploy note says
  it.

### D6. Icon files and names (owner, 2026-12-18; names and maskable padding: design call)

Per app, generated from `app/icon-sources/<app>.png` into `app/<app>/`:

| File                    | Size | Use                                      |
| ----------------------- | ---- | ---------------------------------------- |
| `icon-180.png`          | 180  | `apple-touch-icon` (iPhone and iPad)     |
| `icon-192.png`          | 192  | manifest, `purpose` `any`; `<link icon>` |
| `icon-512.png`          | 512  | manifest, `purpose` `any`                |
| `icon-maskable-512.png` | 512  | manifest, `purpose` `maskable` (Android) |

- **The shop's two existing names are kept,** so `deploy:sync` (no `--delete`)
  leaves no stale icon on euterpe, and the shop gains two files.
- **The maskable icon is padded, not cropped:** the source is scaled to 410 px
  and padded to 512 px with `#111113` (the manifest background), so the whole
  image sits inside the 80% safe zone whatever the owner draws. Rejected: the
  source as is, which needs the owner to keep everything important in the
  central 80% (#272's note), and is cut on Android if not. iOS ignores maskable
  icons, so this matters only off Apple devices.
- **The favicon** is the 192 px icon through `<link rel="icon">` in both heads.
  No `favicon.ico` and no extra size: Safari and Chrome scale it, and nothing
  serves `/favicon.ico` at the tailnet host's root today.
- **Precache:** `icon-180.png` and `icon-maskable-512.png` join `PRECACHE`; the
  existing check fails until they do.

### D7. The generator: `mise run icons` with `sips` (owner, 2026-12-18; script shape: design call)

`scripts/app/icons.py`, run by a new task `icons`
(`uv run --locked python scripts/app/icons.py`). For each of `shop` and
`triage`:

1. Read `app/icon-sources/<app>.png`'s PNG header (width, height, colour type)
   with the same small reader the tests use (`png_info`, no image library).
   Refuse a source that is not square or is smaller than 1024 px, naming the
   file and its size. A source with an alpha channel is accepted with a warning
   (iOS shows transparent areas black), since `sips` cannot flatten it.
2. `sips -s format png -z N N` for 180, 192 and 512; `-z 410 410` then
   `-p 512 512 --padColor 111113` for the maskable icon. Each writes into
   `app/<app>/`.
3. Check each output's header for its size.
4. Write `app/icon-sources/sources.json`, the sha256 of each source (design call
   5), and run `shop_files.write_version` so the shop's `VERSION` covers the new
   icons. One command does the whole job; nothing to remember after it.

- **Committed outputs:** CI, the stack tests and euterpe need no image tool. The
  task refuses to run off macOS with a one-line reason.
- **Rejected:** Pillow (a new dependency, for one task the Mac already covers);
  ImageMagick through mise (a large tool for four resizes); checked-in PNGs
  resized by hand (no record of how, and the 180 px one is easy to forget).

### D8. Before the owner's art arrives: placeholders, theme first (design call 4)

The change does not wait for the art. The implementation commits placeholder
sources in `app/icon-sources/` and generates every icon from them, so all of the
spec's icon scenarios pass and the triage page is installable at once. When the
owner's PNGs arrive, they replace the placeholders under the same names and
`mise run icons` makes one follow-up commit (Claude's step, not the owner's).

The placeholders (design call 4): the current ring, recoloured, at 1024 px: blue
`#5BCEFA` on `#111113` for the shop and pink `#F5A9B8` on `#111113` for the
triage page, so the two Home Screen icons can be told apart. They are drawn once
by a throwaway script during implementation; only the PNGs are committed.

### D9. Tests (each carries its weight)

**Unit, no browser (`tests/app/test_app_theme.py`, in `ci.yml`'s `pytest`):**

1. **Palette:** parse the light `:root` block and the dark media block of each
   CSS file into token maps. Both apps' maps are equal; the spec's surface
   values (bg, card, text) and the fills and shades are exactly as in D1.
2. **Contrast,** computed from the parsed tokens (WCAG relative luminance, about
   ten lines): `--muted` and `--error` at least 4.5:1 on `--bg` and `--card` in
   both themes; `--accent-text` and `--accent-text-2` at least 4.5:1 on both
   dark surfaces, and at least 2.5:1 on `#ffffff` and 2.3:1 on `#f6f5f2` in
   light; `--on-pastel` at least 4.5:1 on both fills.
3. **Every `var(--x)` used is defined** in its file. This catches a stray
   `--accent` and any typo in later UI (#280, #281, #316).
4. **Heads:** each `index.html` has the two `theme-color` tags with the right
   media and values (D4), `color-scheme` `light dark`, the manifest link, and an
   `apple-touch-icon` naming a 180×180 PNG.

**Unit, icons (`tests/app/test_app_icons.py`):** for each manifest, every icon
listed exists and its PNG header has the declared size, with one `maskable` 512
entry; the triage manifest's name, `start_url`, `scope` and `display`; no file
under `app/shop/` or `app/triage/` has a source's sha256 (the "source not
shipped" scenarios, robust to renames); and, if design call 5 is accepted,
`sources.json` matches the sources. The shop's precache scenario is the existing
`test_precache_matches` plus one assertion that `PRECACHE` names every icon the
manifest and head name.

**WebKit, assertions added to existing stack tests** (no new world, no new
test), each under `page.emulate_media(color_scheme="light")` and then `"dark"`
on the same page, reading `getComputedStyle` and computing contrast in Python
with the helper from the unit test:

- `test_launch_offline_shows_cache` (shop; already shows the cached want list
  and, offline, `#offline`): page and card backgrounds, card title, a レーベル
  heading, a status chip and the オフライン badge, both themes.
- `test_cart_add`: カゴに入れる blue with `#1d1d1f` in both themes; after the
  tap, 「カゴの中 ✓」 pink.
- `test_checkout_totals`: 購入を記録's fill and text, both themes.
- `test_refused_write_attention`: the attention heading's colour and its
  contrast on its surface, both themes; a card's muted line likewise.
- `test_triage_lists_candidates_at_aal2`: page, card and title colours, the
  「買いたい」 fill, and 後で, 調べる and 見送り on the card colour, both
  themes.
- `test_triage_failed_write_keeps_candidate`: the error text and a muted label,
  their contrast on the card, both themes.

**Not added:** a theme test per element or per screen (the token tests cover
values; these assertions cover the wiring), a pixel or screenshot test, or a
check that icons match their source's pixels (non-goal).

### D10. Deploy

`mise run deploy:sync`, as for any app change; the shop's new `VERSION` makes
installed copies update on next launch. Then, once, on the iPhone and the iPad:
delete and re-add both Home Screen icons (iOS caches the icon at install), and
sign in to the installed triage page (D5). This goes in the change issue's
"Before this closes" OWNER line with the deploy, so it is not a separate thing
to remember. No schema, migration, loader or worker change.

### D11. Later UI uses the tokens

#280 (choosing an add's status), #281 (settling kept adds) and #316 (a
transaction number on the 会計 board) add shop UI. They should use `--muted`,
`--error` and `--accent-text` for text and `button.primary` for a main action,
never a literal colour. D9's undefined-token test catches a wrong name; nothing
here needs to change in those issues' scope beyond that, so this design adds a
one-line note to each issue only when its design starts (not now: no issue edits
from this step).

### D12. Spec deltas edited by this design

- **`client/triage-page`:** the `want` button is 「買いたい」 since #299; the
  requirement and its scenario named it 欲しい. Renamed, with "the `want`
  action" for clarity. No behaviour change.
- **`client/shopping-pwa`:** the same rename where it refers to the triage
  button; "カゴに入れる SHALL use the primary style" narrowed to **a card's**
  カゴに入れる, pending design call 3 (the owned-copy button also reads
  カゴに入れる); the 「複本」 mark added to the list of accent text; the comment
  about the unarchived `shopping-pwa` replaced, since #300 archived it.
- **Not edited:** `proposal.md` (the Gate 1 record) still says 欲しい.

## Open findings on files this change touches

Searched with
`gh issue list -R othiym23/manga-db --state open --search '"<file>" in:title,body'`
for `shop.css`, `triage.css`, `index.html`, `lists.js`, `triage.js`,
`manifest.json`, `test_shop_stack`, `test_stack.py` and `shop_files`
(2026-12-19): only #276 and #272 (this change) and #295 (flaky
`test_cart_undo_restores_status`, a test this change does not touch; left open).

## Risks

- **Publisher marks drawn for one background.** A transparent, one-colour mark
  (`.card img.mark`) made for dark may vanish in light, and the reverse was
  already true in the dark-only shop. Not handled here (non-goal: no redesign);
  if the owner sees one, a plate behind marks is a small follow-up.
- **Pressed and accent text in light is faint by choice** (2.34:1 to 2.56:1):
  below WCAG 1.4.11's 3:1 for a state indicator too. Design call 6 offers a way
  to make pressed buttons stronger without changing the colours.
- **An installed icon updates only on re-add** (iOS). If the art lands after the
  owner installs, the re-add happens again.
- **Status bar look in light mode** is unverified until seen on the device (D4).

## Size

By the real work:

| Part                                                                  | Estimate  |
| --------------------------------------------------------------------- | --------- |
| Tokens and button rule in both CSS files, accent uses, markup classes | 1.5 h     |
| Heads, triage manifest, shop manifest, precache, `VERSION`            | 0.5 h     |
| `icons.py`, the task, placeholder sources, generated icons            | 1 h       |
| Unit tests (palette, contrast, tokens, heads, icons)                  | 1 h       |
| Stack assertions in six existing tests, one `check:stack` run         | 1.5 h     |
| **Total**                                                             | **5.5 h** |

Up from the proposal's half day by the unit test for token parity and contrast
and by the placeholder art. The owner's art is one `mise run icons` commit
later, about 10 minutes.

## Scenario → test plan

| Delta, scenario                                        | Test                                               |
| ------------------------------------------------------ | -------------------------------------------------- |
| shopping-pwa: Light theme, Dark theme                  | `test_launch_offline_shows_cache`; unit 1          |
| shopping-pwa: Muted and error text legible             | `test_refused_write_attention`; unit 2             |
| shopping-pwa: Theme colour per scheme                  | unit 4                                             |
| shopping-pwa: カゴに入れる in both themes, In the cart | `test_cart_add`                                    |
| shopping-pwa: 購入を記録                               | `test_checkout_totals`                             |
| shopping-pwa: Accent text in the light / dark theme    | `test_launch_offline_shows_cache`; unit 2          |
| shopping-pwa: Manifest icons at their declared sizes   | icons unit                                         |
| shopping-pwa: Home Screen icon                         | unit 4                                             |
| shopping-pwa: Icons precached, source not              | `test_precache_matches` + icons unit               |
| triage-page: Light theme, Dark theme                   | `test_triage_lists_candidates_at_aal2`; unit 1     |
| triage-page: Muted and error text legible              | `test_triage_failed_write_keeps_candidate`; unit 2 |
| triage-page: Theme colour per scheme                   | unit 4                                             |
| triage-page: 買いたい in both themes, Secondary plain  | `test_triage_lists_candidates_at_aal2`             |
| triage-page: Manifest icons, Home Screen icon          | icons unit; unit 4                                 |
| triage-page: Source image not shipped                  | icons unit                                         |

The plan gives each row its test names.

## Design calls

Made while writing this design; the owner has seen none of them. Each has a
recommendation.

1. **Accent text is all blue.** Status chips (including 「カゴの中」), the
   オフライン badge, レーベル headings, 所蔵済み, 「複本」 and pressed buttons
   all use the blue shade (`#4CADD2` light, `#5BCEFA` dark). Pink appears only
   as the 「カゴの中 ✓」 button's fill.
   - (a) All blue. **Recommended:** follows your Gate 1 "pink only for
     カゴの中 ✓", and one text colour reads as one system.
   - (b) Also pink for the in-cart status chip 「カゴの中」, so a card in the
     cart is pink twice.
   - (c) Pink for 「複本」 (a duplicate warning on the board), to stand apart
     from normal accent text.

2. **The storage warning line** (「保存領域: 永続でない …」, shown when iOS has
   not granted persistent storage) is drawn in the accent today.
   - (a) The error colour (`#b00020` light, `#ff7b7b` dark). **Recommended:** it
     is a warning to act on, and the error colour passes 4.5:1 in both themes.
   - (b) Blue accent text, as today's accent.

3. **The second 「カゴに入れる」**, on the scan result for a volume you already
   own (it puts another copy on the board after asking).
   - (a) Plain (card-coloured). **Recommended:** it buys a duplicate, so it
     should not look like the everyday main action.
   - (b) Primary blue, like every other カゴに入れる.

4. **Icons before your art arrives.** The change can land now, with placeholder
   icons you replace later by dropping two PNGs into `app/icon-sources/`.
   - (a) Today's ring recoloured: blue on near-black for the shop, pink on
     near-black for the triage page. **Recommended:** the two Home Screen icons
     can be told apart, about 15 minutes of work.
   - (b) Today's coral ring for both: no work, but the two icons look the same.
   - (c) Hold the icon half of the change until the art exists, and land the
     theme alone; the triage page stays uninstallable until then.

5. **A check that the icons were made from the current art.** The icon task
   records each source's checksum, and a unit test fails if a source changed
   without the icons being remade. This amends the proposal's non-goal "no check
   that committed icons match their source": it checks the source file, not the
   pixels.
   - (a) Add it. **Recommended:** a new PNG dropped in without `mise run icons`
     fails CI instead of shipping old icons; it costs a few lines and no tools
     in CI.
   - (b) Leave it out, as the proposal says.

6. **Pressed buttons in the light theme** (the bottom bar's current view, the
   chosen preset and filter chips) are shown only by a blue outline and blue
   text at 2.34:1 to 2.56:1, which is faint.
   - (a) Keep the colours you chose, and make the pressed outline 2 px instead
     of 1 px in both themes (no layout shift). **Recommended:** clearer at a
     glance without changing your colour decision.
   - (b) Leave it as specified.

## Owner's answers to the design calls (2026-12-19)

1. Accent text all blue; pink only as the 「カゴの中 ✓」 fill: "fine".
2. The storage warning in the error colour: "fine".
3. The duplicate's 「カゴに入れる」 plain: "good".
4. Placeholder icons until the art arrives, today's ring recoloured blue (shop)
   and pink (triage): "fine".
5. The icon-source checksum check, amending the proposal's non-goal: "yes".
6. A 2 px pressed outline in both themes: "good".
