# catalog/doujinshi: delta

## ADDED Requirements

### Requirement: A 同人誌 may have a JAN

A 同人誌 SHALL have at most one JANコード, and no two 同人誌 SHALL have the same
one. A JAN SHALL be 13 digits with a valid check digit, beginning 45 or 49 but
not 491. A 同人誌 with no JAN SHALL have no value standing for it. The list of
every 同人誌 and the doujinshi lookup SHALL give each 同人誌's JAN. Background
is in `docs/domain/identifiers.md`.

#### Scenario: A product JAN is kept

- **WHEN** a 同人誌 is given the JAN `4580595041115`
- **THEN** the list of every 同人誌 shows that 同人誌 with `4580595041115`

#### Scenario: The same JAN twice is refused

- **WHEN** one 同人誌 has the JAN `4580595041115` and another is given it
- **THEN** the write fails with a unique violation

#### Scenario: A bad check digit is refused

- **WHEN** a 同人誌 is given the JAN `4580595041116`
- **THEN** the write fails with a check violation

#### Scenario: A magazine code is refused

- **WHEN** a 同人誌 is given the 491 code `4912137390465`
- **THEN** the write fails with a check violation

### Requirement: An entry may carry a JAN

The function that enters a 同人誌 in one call SHALL take an optional JAN and
record it on the new 同人誌. A JAN that is malformed, or that another 同人誌
has, SHALL refuse the call, naming the JAN, and nothing SHALL be written. A call
without a JAN SHALL be recorded as before.

#### Scenario: Entered with its JAN

- **WHEN** the function is called with a title, a 成人指定, status `want` and
  the JAN `4580595041115`
- **THEN** the new 同人誌 has that JAN and one `want` 個別資料

#### Scenario: A taken JAN refuses the entry

- **WHEN** a 同人誌 has the JAN `4580595041115`, and an entry with a new
  operation id gives the same JAN
- **THEN** the call is refused, naming the JAN, and no 同人誌, サークル or
  個別資料 is written

#### Scenario: An entry queued before this change

- **WHEN** the function is called with no JAN
- **THEN** the 同人誌 is recorded and has no JAN

### Requirement: A 同人誌's JAN is given or taken off later

The owner SHALL be able to give a JAN to a 同人誌 that has none, and to take a
同人誌's JAN off. Giving a JAN to a 同人誌 that has a different one, or a JAN
another 同人誌 has, SHALL be refused, and nothing SHALL be written. Repeating
either call SHALL write nothing and succeed. Only a session running as
`authenticated` at `aal2` SHALL be able to do either: `anon`, an `aal1` session
and `discovery_worker` SHALL be refused.

#### Scenario: Given to a held 同人誌

- **WHEN** a 同人誌 has no JAN and the owner gives it `4580595041115`
- **THEN** the 同人誌 has that JAN, and its copies are unchanged

#### Scenario: A different JAN is not overwritten

- **WHEN** a 同人誌 has the JAN `4580595040187` and the owner gives it
  `4580595041115`
- **THEN** the call is refused, and the 同人誌 still has `4580595040187`

#### Scenario: Taken off

- **WHEN** the owner takes the JAN `4580595041115` off its 同人誌
- **THEN** no 同人誌 has that JAN, and it can be given to another

#### Scenario: Given twice

- **WHEN** the same JAN is given to the same 同人誌 twice
- **THEN** both calls succeed, and the 同人誌's modified time is as the first
  call set it

#### Scenario: Other roles are refused

- **WHEN** `anon`, `discovery_worker` or an `aal1` session gives a 同人誌 a JAN
- **THEN** the call is refused, and the 同人誌 is unchanged
