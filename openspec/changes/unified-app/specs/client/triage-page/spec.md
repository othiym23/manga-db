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
shown, and again when the owner pulls it down to sync. Above the
candidates, 新刊候補 SHALL show the app's list of adds and its
unlinked 出版社 names (spec `client/shopping-pwa`, requirements "Kept adds ask
for the owner" and "Unlinked 出版社 names ask for the owner"; owner, Gate 2,
2026-12-21).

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

### Requirement: A candidate can be kept or dismissed

For each candidate 新刊候補 SHALL offer `want`, `queued`, `research` and
dismiss. `want`, `queued` and `research` SHALL set the 個別資料's status.
Dismiss SHALL ask for confirmation, then remove the candidate through the
dismissal function. Each decision SHALL be a write in the app's queue (spec
`client/shopping-pwa`, requirement "Offline write queue"), sent and retried as
every other write, and the candidate SHALL leave the list as soon as the
decision is queued, with or without the network. A candidate SHALL NOT be listed
while a decision on it waits to be sent. A decision SHALL change the copy only
while it is still a pending candidate, so a candidate decided meanwhile on
another device is not overwritten (Gate 2). A copy that only the discovery
worker's release (spec `ingestion/discovery`, "Released pending copies move on")
has moved since it was pending SHALL take the owner's decision (owner, Gate 2,
2026-12-21). A decision that finds the copy already at the status it sets SHALL
succeed. A decision the server refuses SHALL be listed as needing attention,
named by the candidate's title and 巻次, with the reason, and a candidate still
pending after its decision was refused SHALL be listed again. A decision the
server has already applied, when sent again, SHALL succeed and SHALL NOT be
listed as needing attention.

#### Scenario: Marking a candidate wanted

- **WHEN** the owner chooses `want` on a candidate
- **THEN** the candidate is no longer listed, and once the queue is sent that
  個別資料's status is `want`

#### Scenario: Queuing a later volume

- **WHEN** the owner chooses `queued` on a candidate
- **THEN** the candidate is no longer listed, and once the queue is sent that
  個別資料's status is `queued`

#### Scenario: Dismissing a candidate

- **WHEN** the owner chooses dismiss on a candidate and confirms
- **THEN** the candidate is no longer listed, and once the queue is sent its
  ISBN is still recorded as seen

#### Scenario: Handled elsewhere reaches 要確認

- **WHEN** 新刊候補 lists a candidate, its copy is set to `want` elsewhere, and
  the owner then chooses `queued` on the stale card
- **THEN** the copy stays `want`, 要確認 lists the decision by the candidate's
  title and 巻次 as handled elsewhere, and 買い物リスト shows the copy as `want`

#### Scenario: The owner's choice beats the worker's release

- **WHEN** 新刊候補 lists a candidate, the discovery worker then releases its
  copy to `want`, and the owner chooses `queued` on the card (Gate 2)
- **THEN** the copy is `queued`, and nothing is listed as needing attention

#### Scenario: A replay is not a conflict

- **WHEN** the owner chooses `want` on a candidate, the server applies it but
  its answer is lost, and the app sends the decision again
- **THEN** the copy is `want`, no write is waiting, and nothing is listed as
  needing attention

#### Scenario: A failed write keeps the candidate

- **WHEN** the owner dismisses a candidate whose copy has purchase records, and
  confirms, and the API refuses the dismissal
- **THEN** 要確認 lists the decision with that reason, and the candidate is
  listed again once the list reloads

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

新刊候補 SHALL keep no candidates on the device: its list SHALL be read from the
server each time it is loaded. With no network it SHALL say it is offline and
list no candidates, and SHALL load the list when the network returns while the
view is shown. Decisions do not wait for the network (requirement "A candidate
can be kept or dismissed"). The adds and 出版社 names shown above the candidates
SHALL be shown with no network, from the device's copy of the lists (Gate 2).

#### Scenario: Shown offline

- **WHEN** the app is opened with every request failing and the owner chooses
  新刊候補
- **THEN** the view says it is offline and lists no candidates, and still shows
  the kept adds

#### Scenario: Reloads when the network returns

- **WHEN** 新刊候補 is shown offline and the network returns
- **THEN** the candidates are listed without the owner asking

### Requirement: A kept candidate reaches the shopping list

When the owner sets a candidate to `want`, `queued` or `research`, the shopping
views SHALL show that copy with that status at once, from the device's copy of
the lists, before the decision is sent and whether or not there is a network. If
the server refuses the decision, the shopping views SHALL show the copy as the
server has it after the next sync.

#### Scenario: Wanted in 新刊候補, listed in the shop

- **WHEN** 新刊候補 lists a candidate, every request then fails, the owner
  chooses `want` on it, and then chooses 買い物リスト in the menu
- **THEN** 買い物リスト lists that copy as `want`, with no pull or 同期 from the
  owner

### Requirement: The old address leads to the app

`/triage/` SHALL serve a page that leads the owner to the app's 新刊候補 view
and lists no candidates. Opened in a browser tab, it SHALL go to `/shop/#triage`
at once. Opened as an installed Home Screen app, it SHALL say, in Japanese and
English, that 新刊候補 is now in 漫画女神, to open 漫画女神 from the Home
Screen, and that this icon can be deleted, and SHALL show no link: a link out of
an installed app opens the browser, where the owner is not signed in (Gate 2).
No candidate, session or anon key SHALL be read by it.

#### Scenario: In a browser tab

- **WHEN** `/triage/` is opened in a browser tab
- **THEN** the address becomes `/shop/#triage`

#### Scenario: From the old Home Screen icon

- **WHEN** `/triage/` is opened as an installed Home Screen app
- **THEN** it stays on `/triage/`, says 新刊候補 is now in 漫画女神 and to open
  漫画女神 from the Home Screen, and shows no link

## REMOVED Requirements

### Requirement: The page is installable with the owner's icon

**Reason**: 新刊候補 is a view of the shop app, which is the one install (spec
`client/shopping-pwa`, requirement "Installed with the owner's icon"). The page
at `/triage/` is now the moved page, with no manifest or icons of its own.

**Migration**: Open 漫画女神 from the Home Screen (install it from `/shop/` if
the device has only 新刊候補), and delete the old 新刊候補 icon. The owner's
`triage.png` art stays in the private folder, unused.
