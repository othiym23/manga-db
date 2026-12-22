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
last, in the order they were discovered.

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
