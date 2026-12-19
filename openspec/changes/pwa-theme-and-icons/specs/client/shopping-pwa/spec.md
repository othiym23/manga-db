# Spec Delta: client/shopping-pwa

<!-- client/shopping-pwa is ADDED by the unarchived change shopping-pwa (#83).
     This delta only ADDs requirements, so it applies on top of that one;
     archive shopping-pwa first. -->

## ADDED Requirements

### Requirement: The app follows the system theme

The app SHALL follow the device's light or dark setting
(`prefers-color-scheme`), with the palette it shares with the triage page (owner
decision 2026-12-18, #276):

| Surface         | Light     | Dark      |
| --------------- | --------- | --------- |
| Page background | `#f6f5f2` | `#111113` |
| Card            | `#ffffff` | `#1c1c1f` |
| Text            | `#1d1d1f` | `#ececef` |

Muted text and error text SHALL each have a contrast ratio of at least 4.5:1
against the page background and the card, in both themes. The browser's theme
colour SHALL be the page background of the theme in use.

#### Scenario: Light theme

- **WHEN** the app is opened with `prefers-color-scheme: light` and shows the
  want list
- **THEN** the page background is `#f6f5f2`, a card's background is `#ffffff`,
  and a card's title text is `#1d1d1f`

#### Scenario: Dark theme

- **WHEN** the app is opened with `prefers-color-scheme: dark` and shows the
  want list
- **THEN** the page background is `#111113`, a card's background is `#1c1c1f`,
  and a card's title text is `#ececef`

#### Scenario: Muted and error text legible in both themes

- **WHEN** the app shows a card and the attention list, under each of
  `prefers-color-scheme: light` and `dark`
- **THEN** a card's muted text and the attention list's error heading each have
  a contrast ratio of at least 4.5:1 against the surface behind them

#### Scenario: Theme colour per scheme

- **WHEN** the app's head is read
- **THEN** it has a `theme-color` of `#f6f5f2` for
  `(prefers-color-scheme: light)` and one of `#111113` for
  `(prefers-color-scheme: dark)`

### Requirement: Pastel accent buttons

Buttons with an accent fill SHALL use exactly `#5BCEFA` (primary) or `#F5A9B8`
(secondary) with text `#1d1d1f`, in both themes (owner decision 2026-12-18,
#276). カゴに入れる SHALL use the primary style shared with the triage page's
欲しい button; once the copy is in the cart, the same button (「カゴの中 ✓」)
SHALL use the secondary style. The sign-in submit buttons and 購入を記録 SHALL
use the primary style.

#### Scenario: カゴに入れる in both themes

- **WHEN** a `want` copy's card is shown, under each of
  `prefers-color-scheme: light` and `dark`
- **THEN** its カゴに入れる button's background is `#5BCEFA` and its text is
  `#1d1d1f`

#### Scenario: In the cart

- **WHEN** the owner puts a copy in the cart
- **THEN** its card's button reads 「カゴの中 ✓」, with background `#F5A9B8` and
  text `#1d1d1f`

#### Scenario: 購入を記録

- **WHEN** the 会計 board shows a copy in the cart, under each of
  `prefers-color-scheme: light` and `dark`
- **THEN** the 購入を記録 button's background is `#5BCEFA` and its text is
  `#1d1d1f`

### Requirement: Accent text is legible in both themes

Text and outlines drawn in an accent colour (the レーベル headings, status
chips, the オフライン badge, 所蔵済み, pressed preset and filter buttons) SHALL
use, in the dark theme, the exact accent (`#5BCEFA` or `#F5A9B8`), and in the
light theme that accent's text shade (`#4CADD2` or `#D3919E`). In the dark theme
such text SHALL have a contrast ratio of at least 4.5:1 against the surface
behind it; in the light theme at least 2.5:1 against `#ffffff` and 2.3:1 against
`#f6f5f2` (the owner's choice, below WCAG AA).

#### Scenario: Accent text in the light theme

- **WHEN** the app is opened with `prefers-color-scheme: light`, shows the want
  list with a レーベル heading and a status chip, and is offline
- **THEN** the heading, the chip and the オフライン badge are each drawn in
  `#4CADD2` or `#D3919E`, with a contrast ratio of at least 2.5:1 against a card
  (`#ffffff`) and 2.3:1 against the page (`#f6f5f2`)

#### Scenario: Accent text in the dark theme

- **WHEN** the same list is shown with `prefers-color-scheme: dark`
- **THEN** the heading, the chip and the オフライン badge are each drawn in
  `#5BCEFA` or `#F5A9B8`

### Requirement: Installed with the owner's icon

The manifest SHALL list a 192×192 and a 512×512 PNG icon and a 512×512 PNG icon
with purpose `maskable`, and the app SHALL link a 180×180 PNG
`apple-touch-icon`. Each icon SHALL be generated from one owner-supplied square
source image, SHALL be committed, and SHALL be precached. The source image SHALL
NOT be precached or served under `/shop/`.

#### Scenario: Manifest icons at their declared sizes

- **WHEN** the shop app's manifest is read
- **THEN** it lists icons of 192×192, 512×512 and 512×512 `maskable`, and each
  file exists and is a PNG of exactly its declared size

#### Scenario: Home Screen icon

- **WHEN** the app's head is read
- **THEN** it links an `apple-touch-icon` that is a 180×180 PNG

#### Scenario: Icons precached, source not

- **WHEN** the service worker's precache list is compared with the icon files
- **THEN** every icon the manifest or the head names is precached, and the
  source image is neither precached nor under `app/shop/`
