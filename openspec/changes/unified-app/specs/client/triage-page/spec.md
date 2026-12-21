# Spec Delta: client/triage-page

## MODIFIED Requirements

### Requirement: The page lists discovered copies after a second factor

新刊候補 SHALL be a view of the shop app, reached from its ☰ menu (spec
`client/shopping-pwa`, requirement "A header menu reaches the purchase list"),
behind the app's own sign-in: the owner's password and then a TOTP code. It
SHALL show candidates only once the session is at `aal2`, and SHALL ask for no
sign-in of its own once the app is signed in. It SHALL list every row of
`discovery_candidates`, newest first, with the 著作 title, edition, 巻次,
release date, publisher and ISBN. The list SHALL be loaded each time the view is
shown, and again when the owner pulls it down to sync.

#### Scenario: Password alone shows nothing

- **WHEN** the owner signs in with the password and does not enter a TOTP code
- **THEN** the app asks for the code and lists no candidates

#### Scenario: Candidates listed at aal2

- **WHEN** the owner has entered the password and a valid TOTP code, and two
  discovered copies are pending, and the owner chooses 新刊候補
- **THEN** the view lists both, the newer first, each with its title, 巻次
  and ISBN

#### Scenario: One sign-in for the whole app

- **WHEN** the owner has signed in to the app on the shopping list, and then
  chooses 新刊候補
- **THEN** the candidates are listed, and no sign-in or TOTP form is shown

#### Scenario: A new candidate appears on return

- **WHEN** 新刊候補 is shown, the owner chooses 買い物リスト in the menu, a copy
  is discovered meanwhile, and the owner chooses 新刊候補 again
- **THEN** the new candidate is listed

### Requirement: The page credits its sources and speaks Japanese first

新刊候補 SHALL show the NDL credit line from `discovery-workers` (design D13).
Its labels SHALL be Japanese, using the glossary's terms, with English
available. Its language SHALL be the app's, chosen from the app's menu (spec
`client/shopping-pwa`, requirement "Japanese first"); it SHALL have no language
control of its own.

#### Scenario: Credit line present

- **WHEN** 新刊候補 is shown
- **THEN** it shows the NDL Search and JPRO credit line

#### Scenario: English from the app's menu

- **WHEN** 新刊候補 lists a candidate and the owner chooses "English" in the
  app's menu
- **THEN** the candidate's action buttons and field labels are shown in English

## ADDED Requirements

### Requirement: 新刊候補 needs the network

新刊候補 SHALL keep no candidates or decisions on the device. With no network it
SHALL say it is offline and list no candidates, and SHALL load the list when the
network returns while the view is shown. A decision that fails for lack of
network SHALL be shown as offline, and the candidate SHALL stay listed. A
decision SHALL change the copy only while it is still pending, so a candidate
decided elsewhere meanwhile is not overwritten.

#### Scenario: Shown offline

- **WHEN** the app is opened with every request failing and the owner chooses
  新刊候補
- **THEN** the view says it is offline and lists no candidates

#### Scenario: Reloads when the network returns

- **WHEN** 新刊候補 is shown offline and the network returns
- **THEN** the candidates are listed without the owner asking

#### Scenario: A candidate decided elsewhere

- **WHEN** 新刊候補 lists a candidate, its copy is set to `want` elsewhere, and
  the owner then chooses `queued` on the stale card
- **THEN** the copy stays `want`, and the view says the candidate was handled
  elsewhere

### Requirement: A kept candidate reaches the shopping list

When the owner has set at least one candidate to `want` or `queued` and leaves
新刊候補 for a shopping view, the app SHALL run its sync, so the shopping views
show those copies without the owner asking.

#### Scenario: Wanted in 新刊候補, listed in the shop

- **WHEN** the owner, online, chooses `want` on a candidate in 新刊候補 and then
  chooses 買い物リスト in the menu
- **THEN** 買い物リスト lists that copy as `want` once the sync ends, with no
  pull or 同期 from the owner

### Requirement: The old address leads to the app

`/triage/` SHALL serve a page that leads to the app's 新刊候補 view and lists no
candidates. Opened in a browser tab, it SHALL go to `/shop/#triage` at once.
Opened as an installed Home Screen app, it SHALL say, in Japanese and English,
that 新刊候補 is now in 漫画女神, and SHALL link to `/shop/#triage`. No
candidate, session or anon key SHALL be read by it.

#### Scenario: In a browser tab

- **WHEN** `/triage/` is opened in a browser tab
- **THEN** the address becomes `/shop/#triage`

#### Scenario: From the old Home Screen icon

- **WHEN** `/triage/` is opened as an installed Home Screen app
- **THEN** it stays on `/triage/`, says 新刊候補 is now in 漫画女神, and links
  to `/shop/#triage`

## REMOVED Requirements

### Requirement: The page is installable with the owner's icon

**Reason**: 新刊候補 is a view of the shop app, which is the one install (spec
`client/shopping-pwa`, requirement "Installed with the owner's icon"). The page
at `/triage/` is now the moved page, with no manifest or icons of its own.

**Migration**: Open 漫画女神 from the Home Screen (install it from `/shop/` if
the device has only 新刊候補), and delete the old 新刊候補 icon. The owner's
`triage.png` art stays in the private folder, unused.
