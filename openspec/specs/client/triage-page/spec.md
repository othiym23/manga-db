# client/triage-page Specification

## Purpose

A page on the tailnet where the signed-in owner sorts the volumes discovery
added: keep them as `want`, `queued` or `research`, or dismiss them. It is the
first slice of the PWA (ADR-003 §3). It is served at `/triage` on the API's
origin; Tailscale Serve redirects that to `/triage/`.

## Requirements

### Requirement: The page lists discovered copies after a second factor

新刊 SHALL be a view of the shop app, reached from its ☰ menu (spec
`client/shopping-pwa`, requirement "A header menu reaches the purchase list"),
behind the app's own sign-in: the owner's password and then a TOTP code. It
SHALL show candidates only once the session is at `aal2`, and SHALL ask for no
sign-in of its own once the app is signed in. It SHALL list every row of
`discovery_candidates`, grouped and ordered as requirement "Candidates are
grouped by 出版社 and シリーズ" says, each with the 著作 title and 巻次, the
edition when it is not 単行本, the release date, the 出版社 and シリーズ, the
ISBN, its cover (requirement "Candidates show Amazon's cover", or the 書影 when
the 体現形 has one) and the effective 結合商標 when there is one. The list SHALL
be loaded each time the view is shown, and again when the owner pulls it down to
sync. Above the candidates, 新刊 SHALL show the app's list of adds and its
unlinked 出版社 names (spec `client/shopping-pwa`, requirements "Kept adds ask
for the owner" and "Unlinked 出版社 names ask for the owner"; owner, Gate 2,
2026-12-21), in the sections of requirement "新刊 shows its kinds apart".

#### Scenario: Password alone shows nothing

- **WHEN** the owner signs in with the password and does not enter a TOTP code
- **THEN** the app asks for the code and lists no candidates

#### Scenario: Candidates listed at aal2

- **WHEN** the owner has entered the password and a valid TOTP code, and two
  discovered copies are pending, and the owner chooses 新刊
- **THEN** the view lists both, each with its title, 巻次 and ISBN

#### Scenario: A candidate looks like the shop's card

- **WHEN** a candidate's 体現形 is in a シリーズ that has a mark, and its
  edition is 単行本
- **THEN** its card shows the 出版社 and the シリーズ, and the mark on its
  right, and shows no edition and no field labels

#### Scenario: One sign-in for the whole app

- **WHEN** the owner has signed in to the app on the shopping list, and then
  chooses 新刊
- **THEN** the candidates are listed, and no sign-in or TOTP form is shown

#### Scenario: A new candidate appears on return

- **WHEN** 新刊 is shown, the owner chooses 買い物リスト in the menu, a copy is
  discovered meanwhile, and the owner chooses 新刊 again
- **THEN** the new candidate is listed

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

### Requirement: The page credits its sources and speaks Japanese first

新刊 SHALL show the NDL credit line from `discovery-workers` (design D13). Its
labels SHALL be Japanese, using the glossary's terms, with English available.
Its language SHALL be the app's, chosen from the app's menu (spec
`client/shopping-pwa`, requirement "Japanese first"); it SHALL have no language
control of its own.

#### Scenario: Credit line present

- **WHEN** 新刊 is shown
- **THEN** it shows the NDL Search and JPRO credit line

#### Scenario: English from the app's menu

- **WHEN** 新刊 lists a candidate and the owner chooses "English" in the app's
  menu
- **THEN** the candidate's action buttons and field labels are shown in English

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

### Requirement: A kept candidate reaches the shopping list

When the owner sets a candidate to `want`, `queued` or `research`, the shopping
views SHALL show that copy with that status at once, from the device's copy of
the lists, before the decision is sent and whether or not there is a network. If
the server refuses the decision, the shopping views SHALL show the copy as the
server has it after the next sync.

#### Scenario: Wanted in 新刊, listed in the shop

- **WHEN** 新刊 lists a candidate, every request then fails, the owner chooses
  `want` on it, and then chooses 買い物リスト in the menu
- **THEN** 買い物リスト lists that copy as `want`, with no pull or 同期 from the
  owner

### Requirement: The old address leads to the app

`/triage/` SHALL serve a page that leads the owner to the app's 新刊 view and
lists no candidates. Opened in a browser tab, it SHALL go to `/shop/#triage` at
once. Opened as an installed Home Screen app, it SHALL say, in Japanese and
English, that 新刊 is now in 漫画女神, to open 漫画女神 from the Home Screen,
and that this icon can be deleted, and SHALL show no link: a link out of an
installed app opens the browser, where the owner is not signed in (Gate 2). No
candidate, session or anon key SHALL be read by it.

#### Scenario: In a browser tab

- **WHEN** `/triage/` is opened in a browser tab
- **THEN** the address becomes `/shop/#triage`

#### Scenario: From the old Home Screen icon

- **WHEN** `/triage/` is opened as an installed Home Screen app
- **THEN** it stays on `/triage/`, says 新刊 is now in 漫画女神 and to open
  漫画女神 from the Home Screen, and shows no link

### Requirement: 新刊 shows its kinds apart

新刊 SHALL show up to three sections, in this order, each with a heading naming
it and its count:

1. 要確認: the unlinked 出版社 names and the adds that need the owner. Each card
   SHALL lead with a band naming why it is there.
2. 追加した資料: the other adds, as rows with their state and no band. The
   section SHALL be closed until the owner opens it, and SHALL remember on the
   device whether it was opened.
3. 候補: the candidates, each with its four actions.

追加した資料 SHALL list an add while it is open or has a warning, and a settled
add (`added` with no warning, `withdrawn`, or kept as "already tracked") for 7
days after it settled, counted from when it reached that state, not from a later
change to the add. A settled `want` add SHALL be on the shopping list, with its
cart action, from the next sync, whether or not it is still listed here. A
section with nothing in it SHALL NOT be shown. Each heading SHALL stay visible
under the header while any of its section is in view. Only 要確認's cards and
候補's cards SHALL have actions, other than an add's status.

#### Scenario: Three kinds, three headings

- **WHEN** 新刊 has one unlinked 出版社 name, one add kept as "not found", two
  added adds and five candidates
- **THEN** it shows 「要確認 2」 with the name and the kept add, each led by a
  band; then 「追加した資料 2」, closed; then 「候補 5」 with the candidates

#### Scenario: The heading says which group

- **WHEN** 新刊 is scrolled so that 候補's heading is above the viewport and a
  candidate is in view
- **THEN** 候補's heading is visible directly under the header

#### Scenario: A settled add can go in the cart

- **WHEN** the owner adds an ISBN as `want`, the add settles as `added`, and the
  app syncs
- **THEN** the copy is on the want list with 「カゴに入れる」, and the add is
  still listed in 追加した資料

#### Scenario: A settled add leaves after 7 days

- **WHEN** an add settled as `added` with no warning 8 days ago
- **THEN** 追加した資料 does not list it

#### Scenario: Nothing to check

- **WHEN** no add needs the owner and no 出版社 name is unlinked
- **THEN** no 要確認 section is shown

### Requirement: Candidates are grouped by 出版社 and シリーズ

候補 SHALL group the candidates in blocks by 出版社, and within each block by
シリーズ, with one heading per シリーズ reading 「出版社 › シリーズ」
(「出版社 › レーベルなし」 for those with none), which SHALL stay visible under
候補's heading while its candidates are in view. The 出版社 blocks SHALL be
ordered by their first candidate in the chosen date order (requirement
"Candidates are ordered by release date"); the シリーズ groups inside a block
the same way, with the no-シリーズ group last in its block; and the candidates
inside a group by the chosen date order.

#### Scenario: Two シリーズ of one 出版社

- **WHEN** a 出版社 has candidates in two シリーズ and one with no シリーズ
- **THEN** 候補 shows three headings for it, together, the one with no シリーズ
  last

#### Scenario: Blocks by their first candidate

- **WHEN** newest first is chosen, 出版社 A's newest candidate is released on
  1月20日 and 出版社 B's on 1月25日, and A has an older candidate in a second
  シリーズ
- **THEN** B's block comes first, and both of A's シリーズ groups follow it
  together

### Requirement: A work's candidates fold into one row

When one 著作 has three or more candidates in one シリーズ, they SHALL be shown
as one row with the title, the range of their 巻次, their count and the mark,
closed until the owner opens it. Opened, it SHALL show each candidate's card
with its actions. A decision on one of them SHALL update the row's count and
range, and the row SHALL go when none is left.

#### Scenario: A long series folds

- **WHEN** a 著作 has 41 candidates, 巻次 1 to 41, in one シリーズ
- **THEN** 候補 shows one row reading its title, 「1–41巻」 and 「41冊」, and no
  card for them until the row is opened

#### Scenario: A short run doesn't fold

- **WHEN** a 著作 has two candidates in one シリーズ
- **THEN** each is shown as its own card

#### Scenario: Deciding inside a fold

- **WHEN** the owner opens a folded row of 41 and chooses `want` on 巻次 41
- **THEN** the row reads 「1–40巻」 and 「40冊」

### Requirement: Candidates are ordered by release date

候補's heading SHALL hold its name, its count and one sort button, 「並べ替え」,
on a single line at 320 px in either language. The button SHALL open a menu
offering 新しい順 and 古い順, with a check on the chosen one, and 百合を先に as
a checked item (requirement "Yuri candidates can come first"). 候補 SHALL order
the candidates by release date, newest first until the owner chooses, and SHALL
remember the choice on the device. Candidates with no release date SHALL come
last, newest discovered first.

#### Scenario: Oldest first

- **WHEN** the owner chooses 古い順 in the sort menu, and later opens 新刊 again
- **THEN** within each group the earliest release date comes first, both times,
  and the menu shows the check on 古い順

#### Scenario: No date last

- **WHEN** a group has a candidate with no release date
- **THEN** it comes after the dated ones in both orders

#### Scenario: The heading keeps one line

- **WHEN** 新刊 is shown at 320 px wide, in Japanese and in English, with 46
  candidates
- **THEN** 候補's heading, its count and the sort button are on one line

### Requirement: Yuri candidates can come first

The sort menu's 百合を先に SHALL be checked until the owner unchecks it, and
SHALL be remembered on the device. While it is checked, 候補 SHALL order its
groups in two passes of the rule in requirement "Candidates are grouped by
出版社 and シリーズ": first every group with a candidate that carries the
term 百合
among its effective terms (a シリーズ default included), then every other group.

#### Scenario: A yuri シリーズ comes first

- **WHEN** 百合を先に is checked, and 候補 has a group in a シリーズ whose
  default terms include 百合 and a newer-released group with no 百合 candidate
- **THEN** the 百合 group comes first, in both date orders

#### Scenario: One 出版社 in both passes

- **WHEN** 百合を先に is checked, and one 出版社 has a 百合 シリーズ group and a
  group with no 百合 candidate
- **THEN** its 百合 group is in the first pass and its other group in the second

#### Scenario: Unchecked

- **WHEN** the owner unchecks 百合を先に, and later opens 新刊 again
- **THEN** the groups are in the one-pass order alone, both times

### Requirement: 新刊 splits on a wide window

While the window is at least 1100 CSS pixels wide (Gate 1 answer 1), 新刊
SHALL show two panes side by side: a list pane and a detail pane (requirement
"The detail pane shows the chosen item"). The list pane SHALL hold 新刊's
sections, their headings, the 出版社 › シリーズ groups, the folds and the
「並べ替え」 menu, as requirements "新刊 shows its kinds apart" to "Yuri
candidates can come first" say. In it each candidate SHALL be a compact row
showing its cover, its title with its 巻次, its edition when it is not 単行本,
its release date with its year, or 「発売日未定」 when it has none, and its
mark, with no action buttons (Gate 2 answer 2). A folded work SHALL open in
place to its candidates' rows. A release date SHALL carry its year
wherever 新刊 shows it: in a row, in the detail pane and on a card in one column
(Gate 4 answer). A tap on a candidate's row SHALL choose it, and the chosen row
SHALL be marked. While the window is narrower, 新刊 SHALL be shown as one column
of cards, each with its actions, as it is without this requirement. The change
between the two SHALL follow the window's width as it changes, and SHALL keep
the chosen item (requirement "The choice survives a sync and a reload"): in one
column the chosen item's card SHALL be scrolled into view, and back in the split
the same item SHALL be chosen.

#### Scenario: An iPad held landscape

- **WHEN** 新刊 lists three candidates in a window 1180 px wide
- **THEN** it shows a list pane with a row for each candidate, with no action
  buttons in the list, and a detail pane beside it

#### Scenario: A row's edition and missing date

- **WHEN** 新刊 is shown 1180 px wide with a 新装版 candidate released on
  2027年1月24日 and a 単行本 candidate with no release date
- **THEN** the first row reads 「新装版 · 2027年1月24日」, and the second reads
  「発売日未定」 with no edition

#### Scenario: An iPad held portrait

- **WHEN** 新刊 lists three candidates in a window 1024 px wide
- **THEN** it shows one column of cards, each with its four actions, and no
  detail pane

#### Scenario: Turned while a candidate is chosen

- **WHEN** 新刊 is shown 1366 px wide with the fifth candidate chosen, and the
  window becomes 1024 px wide
- **THEN** 新刊 is one column of cards with their actions, with the fifth
  candidate's card in view
- **WHEN** the window then becomes 1366 px wide again
- **THEN** the split is shown with the fifth candidate chosen in the detail pane

#### Scenario: A folded work chosen by a tap

- **WHEN** 新刊 is shown 1180 px wide, a work has four candidates in
  one シリーズ, and the owner taps its closed fold
- **THEN** the fold opens in place to its four candidates' rows, and its first
  candidate is chosen in the detail pane

#### Scenario: Other views keep one column

- **WHEN** 買い物リスト is shown in a window 1180 px wide
- **THEN** it is shown in one column, as at 390 px

### Requirement: The detail pane shows the chosen item

In the split (requirement "新刊 splits on a wide window"), the detail pane SHALL
show the chosen candidate: a large cover, its title with its 巻次, its edition
when it is not 単行本, its release date with its year, its 出版社 and シリーズ,
its ISBN and its mark, with its four actions together at the pane's foot in the
card's order, 買いたい,
後で, 調べる and 見送り, 買いたい the main one (Gate 2 answer 1). The actions
SHALL behave as a card's do (requirement "A candidate can be kept or
dismissed"): 見送り SHALL ask first, each decision SHALL be queued in the
outbox, and a tap on an action SHALL count when a load of the list redraws
between its press and its release. A 要確認 item (an unlinked 出版社 name or a
kept add) SHALL be chosen by a tap as a candidate is, and the pane SHALL then
show it with its band and every action and form it has in the single column
(Gate 1 answer 5). The rows of 追加した資料 SHALL NOT be chosen. When 新刊 is
shown and no item is chosen, the first item in list order SHALL be chosen, so
the pane is not blank while anything is listed. With nothing listed, the pane
SHALL say 「候補はもうありません」.

#### Scenario: A tap shows a candidate

- **WHEN** 新刊 is shown 1180 px wide and the owner taps the row of a candidate
  whose edition is 新装版
- **THEN** the detail pane shows its title, 巻次, 新装版, release date, 出版社,
  シリーズ and ISBN, with 買いたい, 後で, 調べる and 見送り

#### Scenario: Deciding from the pane

- **WHEN** the owner chooses a candidate's row and taps 後で in the detail pane
- **THEN** its row leaves the list, and once the queue is sent that 個別資料's
  status is `queued`

#### Scenario: 見送り asks first in the pane

- **WHEN** the owner taps 見送り in the detail pane and cancels the question
- **THEN** the candidate is still listed and still chosen, and nothing is queued

#### Scenario: A pane tap that spans a reload

- **WHEN** the owner presses 後で in the detail pane, a load of the list comes
  back and redraws while the owner holds the press, and the owner then lets go
- **THEN** the candidate is no longer listed, and once the queue is sent that
  個別資料's status is `queued`

#### Scenario: A kept add in the pane

- **WHEN** 新刊 is shown 1180 px wide with an add kept as naming several
  出版社, and the owner taps it in 要確認
- **THEN** the detail pane shows its band and 「出版社を選ぶ」 with each
  出版社, and choosing one does what it does on the single column's card

#### Scenario: Shown with nothing chosen

- **WHEN** 新刊 is first shown 1180 px wide with two candidates and nothing in
  要確認
- **THEN** the first candidate in list order is chosen in the detail pane

#### Scenario: Nothing listed

- **WHEN** 新刊 is shown 1180 px wide with no candidate and nothing in 要確認
- **THEN** the detail pane says 「候補はもうありません」

### Requirement: A decision chooses the next item

In the split, when an action in the pane takes the chosen item off the list (a
decision on a candidate), or queues a link of a 出版社 name or a withdrawal of a
kept add, the item after it in list order SHALL be chosen at once, or, when it
was the last, the item before it (Gate 1 answer 6; Gate 2 answer 4). After any
other action on a kept add, the choice SHALL stay on it until it leaves the
list. The order SHALL be the list pane's as drawn (sections, groups, the chosen
sort, and the candidates inside an open fold). A closed fold SHALL be one item
in that order: choosing it, by a tap, by a key (requirement "A hardware keyboard
moves the choice and decides") or as the next item after an action, SHALL open
it and choose its first candidate (Gate 1 answer 4). When nothing is left, the
pane SHALL say 「候補はもうありません」.

#### Scenario: The next one is chosen

- **WHEN** 新刊 lists candidates A, B and C in that order, A is chosen, and the
  owner taps 買いたい
- **THEN** B is chosen in the detail pane

#### Scenario: The last one decided

- **WHEN** A, B and C are listed, C is chosen, and the owner taps 後で
- **THEN** B is chosen in the detail pane

#### Scenario: Inside an open fold

- **WHEN** a work's fold is open with 巻次 7 and 8, 巻次 7 is chosen, and the
  owner taps 後で
- **THEN** 巻次 8 is chosen

#### Scenario: The next item is a closed fold

- **WHEN** candidate A is chosen, the next item in list order is a closed fold
  of 巻次 1–4, and the owner taps 買いたい
- **THEN** the fold opens and its first candidate is chosen

#### Scenario: A name linked from the pane

- **WHEN** 要確認 lists unlinked 出版社 names N1 and N2, N1 is chosen, and the
  owner confirms its suggested 出版社 in the pane
- **THEN** N2 is chosen at once, and once the link is sent N1 is no longer
  listed

#### Scenario: A kept add withdrawn offline

- **WHEN** 要確認 lists kept adds K1 and K2, every request fails, K1 is chosen,
  and the owner taps 取り下げる in the pane and confirms
- **THEN** K2 is chosen at once, and K1 is still listed, reading 送信待ち

### Requirement: The choice survives a sync and a reload

In the split, the chosen item and the list pane's scroll position SHALL stay as
they are when the list is redrawn by a sync, a load or a sort choice. A
candidate newly listed above the chosen one SHALL NOT change the choice. The
choice SHALL be remembered on the device by the item's id (a candidate's copy,
an add's or a 出版社 name's), as it is made, and after a reload or a relaunch
onto 新刊 the same item SHALL be chosen, its fold opened if it is in one. A
redraw SHALL NOT reopen a fold the owner closed, and a choice inside it SHALL be
kept. When the remembered item is no longer listed, for example because it was
decided on another device, the item now at its place in list order SHALL be
chosen. The rule for which view the app reopens on (spec `client/shopping-pwa`,
"The app reopens on 新刊 when it was shown last") is unchanged.

#### Scenario: A sync keeps the choice and the place

- **WHEN** 新刊 is shown 1180 px wide, scrolled down with a candidate chosen,
  and a sync that lists a new candidate at the top redraws the list
- **THEN** the same candidate is chosen, and the chosen row is where it was on
  the screen

#### Scenario: Chosen again after a relaunch

- **WHEN** the owner chooses the third candidate in 新刊, closes the app at once
  and launches it again in a window 1180 px wide
- **THEN** 新刊 is shown with the third candidate chosen

#### Scenario: Decided elsewhere meanwhile

- **WHEN** candidate B is chosen between A and C, B is set to `want` on another
  device, and the app is reloaded
- **THEN** C is chosen

### Requirement: A hardware keyboard moves the choice and decides

In the split, with a hardware keyboard, ↓ SHALL choose the next item in list
order and ↑ the one before, scrolling the list pane to keep the chosen row in
view, and one key per decision SHALL decide the chosen candidate as the pane's
action does; 見送り's key SHALL ask first. Each press SHALL act at most once: a
key held down SHALL decide only the candidate chosen when it was pressed, and
SHALL NOT decide the items chosen after it. No key SHALL act while a text field
has the focus or a menu or dialog is open, and a key SHALL NOT clear the choice.
Every action SHALL stay available by touch alone (owner, 2026-12-23). The
decision keys SHALL be W for 買いたい, L for 後で, R for 調べる and D
for 見送り, read by the key's position, so the keyboard's layout and input
source don't change them, and SHALL NOT act with ⌘, ⌃ or ⌥ held (Gate 2 answer
3).

#### Scenario: ↓ moves the choice

- **WHEN** 新刊 is shown 1180 px wide with A chosen of A, B and C, and the owner
  presses ↓ twice and ↑ once
- **THEN** B is chosen

#### Scenario: A key decides

- **WHEN** A is chosen of A, B and C, and the owner presses the key for 後で
- **THEN** A leaves the list and B is chosen, and once the queue is sent A's
  個別資料's status is `queued`

#### Scenario: A held key decides once

- **WHEN** A is chosen of A, B and C, and the owner holds down the key for 後で
  until the keyboard repeats it
- **THEN** only A is queued as `queued`, and B is chosen and still listed

#### Scenario: ↓ onto a closed fold

- **WHEN** candidate A is chosen, the next item is a closed fold, and the owner
  presses ↓
- **THEN** the fold opens and its first candidate is chosen

#### Scenario: Typing in a form

- **WHEN** a kept add is chosen, the owner opens 本から作成 on it in the detail
  pane, and types ↓ and the key for 後で while the dialog's work search field
  has the focus
- **THEN** the choice does not move and nothing is queued

#### Scenario: Touch alone

- **WHEN** no keyboard is attached, and the owner chooses a candidate by a tap
  and taps 調べる
- **THEN** the candidate leaves the list, the next is chosen, and once the queue
  is sent its 個別資料's status is `research`
