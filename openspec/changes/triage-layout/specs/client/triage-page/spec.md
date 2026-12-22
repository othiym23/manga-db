# Spec Delta: client/triage-page

## MODIFIED Requirements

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

## ADDED Requirements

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
add (`added` with no warning, or `withdrawn`) for 7 days after it settled. A
settled `want` add SHALL be on the shopping list, with its cart action, from the
next sync, whether or not it is still listed here. A section with nothing in it
SHALL NOT be shown. Each heading SHALL stay visible under the header while any
of its section is in view. Only 要確認's cards and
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

候補 SHALL group the candidates by 出版社, then by シリーズ, with one heading
per シリーズ reading 「出版社 › シリーズ」 (「出版社 › レーベルなし」 for those
with none, last within the 出版社), which SHALL stay visible under 候補's
heading while its candidates are in view. Groups SHALL be ordered by their first
candidate, and candidates within a group by release date, as requirement
"Candidates are ordered by release date" says.

#### Scenario: Two シリーズ of one 出版社

- **WHEN** a 出版社 has candidates in two シリーズ and one with no シリーズ
- **THEN** 候補 shows three headings for it, the one with no シリーズ last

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

候補 SHALL order the candidates by release date, newest or oldest first, chosen
from a menu in its heading, newest first until the owner chooses. The choice
SHALL be remembered on the device. Candidates with no release date SHALL come
last, in the order they were discovered.

#### Scenario: Oldest first

- **WHEN** the owner chooses oldest first, and later opens 新刊 again
- **THEN** within each group the earliest release date comes first, both times

#### Scenario: No date last

- **WHEN** a group has a candidate with no release date
- **THEN** it comes after the dated ones in both orders

### Requirement: Yuri candidates can come first

候補's heading SHALL have a switch, 「百合を先に」, on until the owner turns it
off, and remembered on the device. While it is on, the groups whose candidates
carry the term 百合 among their effective terms (a シリーズ default included)
SHALL come before the other groups, and within a group the 百合 candidates
before the rest, each part in the chosen date order.

#### Scenario: A yuri シリーズ comes first

- **WHEN** the switch is on, and 候補 has a group in a シリーズ whose default
  terms include 百合 and an older-released group with no 百合 candidate
- **THEN** the 百合 group comes first in both date orders

#### Scenario: Turned off

- **WHEN** the owner turns the switch off, and later opens 新刊 again
- **THEN** the groups are in date order alone, both times
