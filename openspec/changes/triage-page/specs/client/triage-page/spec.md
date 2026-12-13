# Spec Delta: client/triage-page

## Purpose

A page on the tailnet where the signed-in owner sorts the volumes discovery
added: keep them as `want`, `queued` or `research`, or dismiss them. It is the
first slice of the PWA (ADR-003 §3). It is served at `/triage` on the API's
origin; Tailscale Serve redirects that to `/triage/`.

## ADDED Requirements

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
