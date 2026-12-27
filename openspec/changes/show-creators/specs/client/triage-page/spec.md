# client/triage-page: changes from show-creators

## ADDED Requirements

### Requirement: Candidates name their creators

新刊 SHALL show each candidate's creators on its card and in the detail pane, in
the form the shop's cards use (spec `client/shopping-pwa`, requirement "Volume
listings name their creators"). A folded row SHALL show the creators of its
first candidate. The detail pane SHALL show every creator. A candidate with no
creators SHALL have no creator line and no placeholder.

#### Scenario: A new volume of a known series

- **WHEN** a discovered copy is of a new volume of a 著作 that credits a 個人
- **THEN** its card on 新刊 shows that 個人's name and reading

#### Scenario: A folded series

- **WHEN** a 著作 with a credited 個人 has 41 candidates in one シリーズ
- **THEN** the folded row shows that 個人's name and reading

#### Scenario: In the detail pane

- **WHEN** 新刊 is shown 1180 px wide and the owner chooses a candidate with
  four creators
- **THEN** the detail pane shows all four, each with its reading

#### Scenario: A new 著作 without credits

- **WHEN** a discovered copy's 著作 has no credits
- **THEN** its card has no creator line, and shows its title, 出版社 and ISBN as
  before
