# catalog/credits: changes from show-creators

## ADDED Requirements

### Requirement: A volume's creators for display

The schema SHALL give each 体現形's creators as one ordered list, from its
derived credits (requirement "Name as credited"). Each 個人 SHALL be in the list
once, whatever roles they hold, with the printed name and its reading recorded
for that 体現形, or else their 優先名称 and its reading. A 個人 credited only as
装丁者 or レタラー SHALL NOT be in the list. Credits on the 著作 SHALL come
first, then those on the 体現形, on the 表現形, and on the 著作 in the volume's
contents, each in the order they were recorded. The views and the ISBN lookup
that the app lists volumes from SHALL all carry this list, and it SHALL be
empty, not missing, for a 体現形 with no such credit.

#### Scenario: Two creators of a series

- **WHEN** a 著作 credits one 個人 and then another, and has a volume with a
  `want` copy
- **THEN** the copy's row lists both in that order, each with name and reading

#### Scenario: Several roles, listed once

- **WHEN** one 個人 is credited on a 著作 as both 著者 and 美術制作者
- **THEN** each of its volumes lists that 個人 once

#### Scenario: Printed name listed

- **WHEN** a 体現形 has a printed name recorded for a credited 個人
- **THEN** its list has the printed name and that name's reading, and the
  著作's other volumes have the 優先名称 and its reading

#### Scenario: Book design left out

- **WHEN** a 体現形 credits one 個人 as 装丁者 only, and its 著作 credits
  another as 著者
- **THEN** the list has only the 著者

#### Scenario: One volume's contributors

- **WHEN** 巻 1 and 巻 2 of an anthology each credit their own contributor on
  their 体現形
- **THEN** each volume lists its own contributor and not the other's

#### Scenario: No credits

- **WHEN** a 体現形 has no credits
- **THEN** its list is empty and its row is still returned

#### Scenario: Same creators from the lookup

- **WHEN** the ISBN of a 体現形 with two creators is looked up
- **THEN** the answer lists the same creators, in the same order, as the
  体現形's row in the views
