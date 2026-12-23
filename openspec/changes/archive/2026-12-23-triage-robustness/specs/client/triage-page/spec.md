# Spec Delta: client/triage-page

## MODIFIED Requirements

### Requirement: A candidate can be kept or dismissed

For each candidate 新刊 SHALL offer `want`, `queued`, `research` and dismiss.
`want`, `queued` and `research` SHALL set the 個別資料's status. Dismiss SHALL
ask for confirmation, then remove the candidate through the dismissal function.
Each decision SHALL be a write in the app's queue (spec `client/shopping-pwa`,
requirement "Offline write queue"), sent and retried as every other write, and
the candidate SHALL leave the list as soon as the decision is queued, with or
without the network. A candidate SHALL NOT be listed while a decision on it
waits to be sent, and a load of the list that read the server before the
decision SHALL NOT draw it again. A tap on a decision SHALL count when a load of
the list redraws it between the tap's press and its release. A decision SHALL
change the copy only while it is still a pending candidate, so a candidate
decided meanwhile on another device is not overwritten (Gate 2). A copy that
only the discovery worker's release (spec `ingestion/discovery`, "Released
pending copies move on") has moved since it was pending SHALL take the owner's
decision (owner, Gate 2, 2026-12-21). A decision that finds the copy already at
the status it sets SHALL succeed. A decision the server refuses SHALL be listed
as needing attention, named by the candidate's title and 巻次, with the reason,
and a candidate still pending after its decision was refused SHALL be listed
again. A decision the server has already applied, when sent again, SHALL succeed
and SHALL NOT be listed as needing attention.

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

- **WHEN** 新刊 lists a candidate, its copy is set to `want` elsewhere, and the
  owner then chooses `queued` on the stale card
- **THEN** the copy stays `want`, 要確認 lists the decision by the candidate's
  title and 巻次 as handled elsewhere, and 買い物リスト shows the copy as `want`

#### Scenario: The owner's choice beats the worker's release

- **WHEN** 新刊 lists a candidate, the discovery worker then releases its copy
  to `want`, and the owner chooses `queued` on the card (Gate 2)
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

#### Scenario: A tap that spans a reload

- **WHEN** the owner presses 「後で」 on a candidate, a load of the list comes
  back and is due to redraw it while the owner holds the press, and the owner
  then lets go
- **THEN** the candidate is no longer listed, and once the queue is sent that
  個別資料's status is `queued`

#### Scenario: A load already on its way does not bring the card back

- **WHEN** a load of the list has read the server, and the owner chooses
  `queued` on a candidate before that load draws the list
- **THEN** the candidate is not listed again at any point, and once the queue is
  sent that 個別資料's status is `queued`

### Requirement: 新刊 needs the network

新刊 SHALL keep no candidates on the device: its list SHALL be read from the
server each time it is loaded. With no network it SHALL say it is offline and
list no candidates, and SHALL load the list when the network returns while the
view is shown. When the app view comes up with 新刊 shown, at launch or after
signing in, 新刊 SHALL load its list then, whatever the sync that follows ends
in, so it never stays at 「読み込み中…」 once the app view is up. Decisions do
not wait for the network (requirement "A candidate can be kept or dismissed").
The adds and 出版社 names shown above the candidates SHALL be shown with no
network, from the device's copy of the lists (Gate 2).

#### Scenario: Shown offline

- **WHEN** the app is opened with every request failing and the owner chooses
  新刊
- **THEN** the view says it is offline and lists no candidates, and still shows
  the kept adds

#### Scenario: Reloads when the network returns

- **WHEN** 新刊 is shown offline and the network returns
- **THEN** the candidates are listed without the owner asking

#### Scenario: Launched onto 新刊 while another page holds the sync

- **WHEN** 新刊 was the view last shown, the device has a cached shopping list,
  another page of the app holds the sync lock past the time a pass waits for it,
  and the owner launches the app
- **THEN** the candidates are listed, and 「読み込み中…」 is not shown once they
  are

#### Scenario: Signed in again on 新刊

- **WHEN** 新刊 is shown, the owner signs out and signs in again, and the sync
  that follows does not end ok
- **THEN** the candidates are listed
