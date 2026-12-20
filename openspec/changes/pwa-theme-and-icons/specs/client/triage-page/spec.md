# Spec Delta: client/triage-page

## ADDED Requirements

### Requirement: The page follows the system theme

The page SHALL follow the device's light or dark setting
(`prefers-color-scheme`), with the palette it shares with the shop app (owner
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

- **WHEN** the page is loaded with `prefers-color-scheme: light`
- **THEN** the page background is `#f6f5f2`, a candidate card's background is
  `#ffffff`, and the title text is `#1d1d1f`

#### Scenario: Dark theme

- **WHEN** the page is loaded with `prefers-color-scheme: dark`
- **THEN** the page background is `#111113`, a candidate card's background is
  `#1c1c1f`, and the title text is `#ececef`

#### Scenario: Muted and error text legible in both themes

- **WHEN** the page shows a candidate and an error message, under each of
  `prefers-color-scheme: light` and `dark`
- **THEN** the muted labels and the error text each have a contrast ratio of at
  least 4.5:1 against the card behind them

#### Scenario: Theme colour per scheme

- **WHEN** the page's head is read
- **THEN** it has a `theme-color` of `#f6f5f2` for
  `(prefers-color-scheme: light)` and one of `#111113` for
  `(prefers-color-scheme: dark)`

### Requirement: The main action is a pastel accent button

The 「買いたい」 button (the `want` action) SHALL use the apps' shared primary
button style: a fill of exactly `#5BCEFA` with text `#1d1d1f`, in both themes.
The sign-in forms' submit buttons SHALL use the same
style. 後で, 調べる and 見送り SHALL keep the plain card-coloured style.

#### Scenario: 買いたい in both themes

- **WHEN** a candidate is shown, under each of `prefers-color-scheme: light` and
  `dark`
- **THEN** its 「買いたい」 button's background is `#5BCEFA` and its text is
  `#1d1d1f`

#### Scenario: Secondary actions stay plain

- **WHEN** a candidate is shown
- **THEN** its 後で, 調べる and 見送り buttons have the card's background

### Requirement: The page is installable with the owner's icon

The page SHALL link a web app manifest that names it 「新刊候補」, starts and is
scoped at `/triage/`, and displays standalone. The manifest SHALL list a 192×192
and a 512×512 PNG icon and a 512×512 PNG icon with purpose `maskable`, and the
page SHALL link a 180×180 PNG `apple-touch-icon`. Each icon SHALL be generated
from one owner-supplied square source image, and SHALL be committed. The source
image SHALL NOT be served under `/triage/`.

#### Scenario: Manifest icons at their declared sizes

- **WHEN** the triage page's manifest is read
- **THEN** it lists icons of 192×192, 512×512 and 512×512 `maskable`, and each
  file exists and is a PNG of exactly its declared size

#### Scenario: Home Screen icon

- **WHEN** the page's head is read
- **THEN** it links the manifest and an `apple-touch-icon` that is a 180×180 PNG

#### Scenario: Source image not shipped

- **WHEN** the files under `app/triage/` are listed
- **THEN** none is the source image
