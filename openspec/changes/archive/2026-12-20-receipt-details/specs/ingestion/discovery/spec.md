# Spec Delta: ingestion/discovery

## ADDED Requirements

### Requirement: Discovered volumes record their origin

When a run creates a 体現形 and its `pending` 個別資料 from a record, it SHALL
record, in the same transaction, discovery as the origin of both (spec
catalog/provenance), and for the 体現形 the run, the NDL record's identifier
(the OAI-PMH header identifier for a harvested record, the item's permanent link
for a search result) and the lane: the JPRO harvest, or the monthly search with
the discovery source searched. A record the database refuses, which goes to
review, SHALL leave no origin. Recording the origin SHALL NOT add an NDL
request.

#### Scenario: A harvested record becomes a candidate with its origin

- **WHEN** a harvested record is 巻次 8 of a followed series from its publisher,
  with an ISBN no 体現形 carries
- **THEN** the new 体現形 and `pending` 個別資料 have discovery as their origin,
  and the 体現形 names the run, the record's OAI-PMH identifier and the harvest

#### Scenario: A search result becomes a candidate with its origin

- **WHEN** a due search source returns a record that creates a volume
- **THEN** the new 体現形 names the run, the record's link and that source

#### Scenario: A refused creation leaves no origin

- **WHEN** the database refuses a matching record's volume
- **THEN** no 体現形, copy or origin is written, and the record goes to review
