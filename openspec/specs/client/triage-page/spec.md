# client/triage-page Specification

## Purpose

A page on the tailnet where the signed-in owner sorts the volumes discovery
added: keep them as `want`, `queued` or `research`, or dismiss them. It is the
first slice of the PWA (ADR-003 §3). It is served at `/triage` on the API's
origin; Tailscale Serve redirects that to `/triage/`.

## Requirements

### Requirement: The page lists discovered copies after a second factor

The page SHALL ask for the owner's password and then a TOTP code, and SHALL show
candidates only once the session is at `aal2`. It SHALL list every row of
`discovery_candidates`, newest first, with the 著作 title, edition, 巻次,
release date, publisher and ISBN.

#### Scenario: Password alone shows nothing

- **WHEN** the owner signs in with the password and does not enter a TOTP code
- **THEN** the page asks for the code and lists no candidates

#### Scenario: Candidates listed at aal2

- **WHEN** the owner has entered the password and a valid TOTP code, and two
  discovered copies are pending
- **THEN** the page lists both, the newer first, each with its title, 巻次 and
  ISBN

### Requirement: A candidate can be kept or dismissed

For each candidate the page SHALL offer `want`, `queued`, `research` and
dismiss. `want`, `queued` and `research` SHALL set the 個別資料's status, and
the candidate SHALL leave the list. Dismiss SHALL ask for confirmation, then
remove the candidate through the dismissal function, and the candidate SHALL
leave the list. A failed write SHALL be shown, and the candidate SHALL stay.

#### Scenario: Marking a candidate wanted

- **WHEN** the owner chooses `want` on a candidate
- **THEN** that 個別資料's status is `want`, and the candidate is no longer
  listed

#### Scenario: Queuing a later volume

- **WHEN** the owner chooses `queued` on a candidate
- **THEN** that 個別資料's status is `queued`, and the candidate is no longer
  listed

#### Scenario: Dismissing a candidate

- **WHEN** the owner chooses dismiss on a candidate and confirms
- **THEN** the candidate is no longer listed, and its ISBN is still recorded as
  seen

#### Scenario: A failed write keeps the candidate

- **WHEN** the API refuses a status change
- **THEN** the page shows the error, and the candidate stays listed

### Requirement: The page credits its sources and speaks Japanese first

The page SHALL show the NDL credit line from `discovery-workers` (design D13).
Its labels SHALL be Japanese, using the glossary's terms, with English available
on the same page.

#### Scenario: Credit line present

- **WHEN** the page is loaded
- **THEN** it shows the NDL Search and JPRO credit line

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
page SHALL link a 180×180 PNG `apple-touch-icon`. The committed icons SHALL be
placeholders, each generated from one committed square placeholder source image.
When the owner's square source image for the page is present on the Mac at
deploy time, the deployed icons SHALL be generated from it under the same file
names, in place of the placeholders; otherwise the deployed icons SHALL be the
committed placeholders. The owner's source image and the icons generated from it
SHALL NOT be committed. No source image SHALL be served under `/triage/`.

#### Scenario: Manifest icons at their declared sizes

- **WHEN** the triage page's manifest is read
- **THEN** it lists icons of 192×192, 512×512 and 512×512 `maskable`, and each
  file exists and is a PNG of exactly its declared size

#### Scenario: Home Screen icon

- **WHEN** the page's head is read
- **THEN** it links the manifest and an `apple-touch-icon` that is a 180×180 PNG

#### Scenario: Source image not shipped

- **WHEN** the files under `app/triage/` are listed
- **THEN** none is the placeholder source image

#### Scenario: Deployed with the owner's icons

- **WHEN** the triage page is staged for deployment with an owner's source image
  present
- **THEN** each staged icon is the one generated from that source at its
  declared size, every other staged file is byte for byte the committed file,
  and no staged file is the owner's source image

#### Scenario: Deployed with the placeholders

- **WHEN** the triage page is staged for deployment with no owner's source image
- **THEN** every staged file is byte for byte the committed file of the same
  name, and no other file is staged

### Requirement: Candidates show Amazon's cover

For each candidate whose ISBN begins `978`, the page SHALL load Amazon's cover
image addressed by the ISBN's ISBN-10, sending no Referer, and SHALL show it on
the candidate's card, marked as Amazon's. An image whose natural width and
height are both at or below the placeholder's size SHALL count as no image, and
the card SHALL then show no image or placeholder. The page SHALL make no Amazon
request for a candidate whose ISBN begins `979` or that has no ISBN, and SHALL
NOT request any other Amazon resource.

#### Scenario: Candidate with an Amazon image

- **WHEN** a candidate's ISBN is 9784065460795, and Amazon's address for ISBN-10
  4065460794 answers with a cover image
- **THEN** the candidate's card shows that image, marked as Amazon's

#### Scenario: Candidate with the placeholder

- **WHEN** Amazon's address for a candidate's ISBN-10 answers with a 1×1 image
- **THEN** the candidate's card shows no image or placeholder

#### Scenario: Candidate with a 979 ISBN

- **WHEN** a candidate's ISBN begins `979`
- **THEN** the page makes no request to Amazon for it
