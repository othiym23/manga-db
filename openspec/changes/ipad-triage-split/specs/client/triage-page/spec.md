# Spec Delta: client/triage-page

## ADDED Requirements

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
