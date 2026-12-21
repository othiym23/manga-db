# Spec Delta: catalog/purchases

## ADDED Requirements

### Requirement: Lines that give a magazine code

Beside the lines of "Recording a purchase in one step", a purchase line SHALL be
able to give a magazine issue by its 491 code. The code SHALL be checked as
every 書籍JANコード is (spec catalog/magazines). The line SHALL be accepted only
when the code places exactly one issue, which is when the lookup by that code
(spec catalog/magazines, "Lookup by magazine code") gives exactly one result:

- a catalogued 体現形: the line's 体現形. When it has no 書籍JANコード, the code
  SHALL be stored on it;
- an issue not catalogued that can be created: it SHALL be created as in spec
  catalog/magazines, "Acting on an uncatalogued issue creates it", with the code
  as its 書籍JANコード, and that is the line's 体現形.

With its 体現形 found, the line SHALL take a copy and give it a status exactly
as a line with that 体現形's ISBN would. A code that places no issue, or more
than one, SHALL refuse the call, naming the line, and nothing SHALL be written:
such a code is recorded as an uncatalogued line of kind `magazine` instead. No
add SHALL be queued for a magazine code.

#### Scenario: A wanted issue bought by its code

- **WHEN** a line gives `4912137390564`, the code of a 体現形 with a `want`
  copy, priced ¥750
- **THEN** that copy is `purchased`, and the line is recorded for it at ¥750

#### Scenario: An uncatalogued issue bought by its code

- **WHEN** a line gives `4912137390175`, and コミック百合姫 (`13739`), whose
  issues are numbered by 年月次, has no 2027年1月号
- **THEN** 2027年1月号's 巻 and 体現形 exist, the 体現形's 書籍JANコード is
  `4912137390175`, and its one copy is `purchased` with the line recorded for it

#### Scenario: Issues sharing a code refused

- **WHEN** two 体現形 have the line's code
- **THEN** the call is refused, naming the line, and nothing is written

#### Scenario: Unknown magazine code refused

- **WHEN** a line gives a valid 491 code whose 雑誌コード is no magazine's
- **THEN** the call is refused, naming the line, no add is queued, and nothing
  is written

#### Scenario: Bad check digit refused

- **WHEN** a line gives `4919137391253`
- **THEN** the call is refused, and nothing is written
