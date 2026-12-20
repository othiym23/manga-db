# Spec Delta: ingestion/discovery

## ADDED Requirements

### Requirement: Released pending copies move on

Each daily run SHALL move every discovered `pending` copy whose 体現形's release
date is on or before the run's date in Japan (Asia/Tokyo) to `want` or `queued`:

- `want` when the nearest earlier 巻 of the same 表現形 and edition run has a
  copy that is owned, `want`, `in cart`, `proxy request` or `ordered`;
- `queued` otherwise, including when there is no earlier 巻.

An earlier 巻 whose copy the same run moved SHALL count with its new status. A
discovered copy is one discovery created and that no Airtable record has since
taken over. The run SHALL NOT change a `pending` copy that discovery did not
create, a `pending` copy whose 体現形 has no release date or a release date
after the run's date in Japan, or a copy in any other status. The move SHALL
send no NDL request, and SHALL happen even when the run gets no turn at the NDL
lock or NDL does not answer. The run's report SHALL list each copy moved, with
its 著作 title, 巻次, release date and new status. A copy the run moved SHALL be
read, when later bought, as any copy in its new status is: a `want` copy's
purchase line is on the list (spec catalog/purchases).

#### Scenario: A released volume of a series being bought becomes wanted

- **WHEN** a discovered `pending` copy of 巻 8 has release date yesterday in
  Japan, and 巻 7 of the same 表現形 and edition run has a `shelved` copy
- **THEN** after the run the copy is `want`, and the report lists it

#### Scenario: Consecutive released volumes

- **WHEN** 巻 7 of a 表現形 and edition run has a `shelved` copy, and discovered
  `pending` copies of 巻 8 and 巻 9 both have release date yesterday in Japan
- **THEN** after the run both copies are `want`

#### Scenario: A released volume of a series bought later is queued

- **WHEN** a discovered `pending` copy of 巻 8 has release date today in Japan,
  and 巻 7's only copy is `queued`
- **THEN** after the run the copy is `queued`

#### Scenario: A moved copy, bought, was on the list

- **WHEN** the run moved a discovered copy to `want`, and the owner then buys it
  at checkout
- **THEN** its purchase line reads `on_list`

#### Scenario: A first volume is queued

- **WHEN** a discovered `pending` copy of 巻 1 has release date yesterday in
  Japan, and its 表現形 has no earlier 巻
- **THEN** after the run the copy is `queued`

#### Scenario: An unreleased volume stays pending

- **WHEN** a discovered `pending` copy has release date tomorrow in Japan
- **THEN** after the run the copy is still `pending`, and the report does not
  list it

#### Scenario: A volume without a release date stays pending

- **WHEN** a discovered `pending` copy's 体現形 has no release date
- **THEN** after the run the copy is still `pending`

#### Scenario: A loaded pending copy is left alone

- **WHEN** a `pending` copy loaded from Airtable has a release date last year
- **THEN** after the run the copy is still `pending`

#### Scenario: The owner's decision stands

- **WHEN** the owner set a discovered copy to `research` before its release
  date, and the date has passed
- **THEN** after the run the copy is still `research`

#### Scenario: Released copies move without NDL

- **WHEN** another client holds the NDL lock for the whole of a run, and a
  discovered `pending` copy's release date has passed
- **THEN** the copy is moved, no NDL request is sent, and the report says the
  NDL lock was held
