# Spec Delta: ingestion/airtable-loaders

## ADDED Requirements

### Requirement: A store's name loads as its English and Japanese names

The store loader SHALL load an Airtable store's name as the 小売店's English and
Japanese names, split as the purchases spec splits a combined name (spec
catalog/purchases, "A store has an English and a Japanese name"), and SHALL find
the 小売店 by its English name and location. A store's time zone SHALL be its
country's default. Stores loaded before the names were split SHALL NOT be
reported as edited in Postgres on the next run.

#### Scenario: A combined name loaded

- **WHEN** an Airtable store is named `Comiket (コミケット)`
- **THEN** its 小売店 has the English name `Comiket` and the Japanese name
  `コミケット`

#### Scenario: Re-run after the split

- **WHEN** the store loader runs again after the names were split, with no
  Airtable store changed
- **THEN** it updates no 小売店 and reports none as edited in Postgres

### Requirement: Purchases load from Airtable

The loaders SHALL load each Airtable 購入 as a 購入, after the stores and the
volumes it links (owner, 2026-12-18; fixes the purchases loader's offsets). The
purchase SHALL be at the 小売店 its store links to, with its order id, order
URL, status, shipping method and notes, and a line for each linked copy of
a 紙単行本
or 書籍 record, each with no price, no status or kind before the purchase (that
was never captured), and the work fact of its copy's 著作 (followed or
collected) as of the load. The loader SHALL NOT change a copy's status, and
SHALL NOT make a `duplicate`: two owned copies of one volume stay as Airtable
has them. A purchase with no store link SHALL be skipped and reported.

The receipt currency SHALL be dollars when only a dollar total is set, yen when
only a yen total or shipping is set, and otherwise the store's country's
currency (dollars for the United States); a total in the other currency SHALL be
the settled amount. Its time SHALL be 12:00 on the Airtable date in the store's
time zone; when several purchases at one store on one day have no order id, each
after the first SHALL be one minute later than the one before, in the order they
were created, and a purchase with an order id SHALL keep 12:00. Two purchases
with one order id on one day SHALL be one, reported as merged. The owner-typed
name SHALL NOT be stored, and SHALL be compared with the date and store, a
disagreement being reported. A copy SHALL be on only one purchase line: the
earlier purchase keeps it, and the other is reported. Links to magazine issues
and digital volumes SHALL be counted in the report and not loaded. A second run
with no Airtable change SHALL write nothing and report no edit, including after
a receipt replaced a loaded purchase (spec ingestion/receipt-reconciliation).
The Airtable `fees` field SHALL NOT be loaded, and a purchase where it is not
empty SHALL be reported (owner, 2026-12-18). A loaded line SHALL have no
discovery fact unless discovery created its copy's 体現形 (spec
catalog/purchases).

#### Scenario: A purchase with its copies

- **WHEN** an Airtable purchase at Kinokuniya Shinjuku Main Store, dated
  2025-12-27, links three 紙単行本 records
- **THEN** a 購入 exists at that store at 2025-12-27 12:00 Tokyo time (03:00
  UTC) with three lines, no prices, no status or kind before the purchase, and
  each recording its copy's work fact (followed or collected) as of the load, no
  discovery fact, and no copy's status changes

#### Scenario: Collision offsets

- **WHEN** three Airtable purchases at one store on one day have no order id
- **THEN** they are loaded at 12:00, 12:01 and 12:02 that day, in the order they
  were created

#### Scenario: An order id tells purchases apart

- **WHEN** two purchases at one store on one day have different order ids
- **THEN** both are loaded at 12:00, and a third with no order id is loaded at
  12:00 beside them

#### Scenario: A dollar purchase

- **WHEN** an Airtable purchase at Kinokuniya SF has a dollar total of $87.93
  and no yen total
- **THEN** its 購入 is in dollars with that total

#### Scenario: The name disagrees

- **WHEN** an Airtable purchase named `2025-12-26 cdjapan` is dated 2025-12-27
  and linked to Kinokuniya
- **THEN** it is loaded as dated and linked, and the report names both values

#### Scenario: A copy on two purchases

- **WHEN** two Airtable purchases link one copy
- **THEN** the earlier purchase has its line, and the other is loaded without it
  and reported

#### Scenario: No store

- **WHEN** an Airtable purchase has no store link
- **THEN** it is skipped and reported, and nothing is written for it

#### Scenario: Linked issues are counted

- **WHEN** an Airtable purchase links two magazine issues
- **THEN** the purchase is loaded with no line for them, and the report counts
  two links not loaded

#### Scenario: Fees are not loaded

- **WHEN** an Airtable purchase has a `fees` value
- **THEN** the purchase is loaded with no amount from it, and the report names
  the purchase and the value

#### Scenario: Re-run

- **WHEN** the purchases are loaded again with no Airtable change
- **THEN** nothing is written, and no 購入 is reported edited

### Requirement: Loaded rows record their origin

When a loader step inserts a 体現形 or a 個別資料 for an Airtable record, it
SHALL record in the same transaction that the row was loaded from Airtable,
naming the step's source table and the record (spec catalog/provenance). A row
it only updates, and a discovered row it adopts, SHALL keep its origin.

#### Scenario: A new volume loaded

- **WHEN** a 紙単行本 record with no 体現形 yet is loaded
- **THEN** its 体現形 and copy record that they were loaded from that 紙単行本
  record

#### Scenario: An adopted volume keeps discovery

- **WHEN** a 紙単行本 record adopts a discovered 体現形 and its `pending` copy
- **THEN** both keep discovery as their origin
