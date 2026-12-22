# Spec Delta: catalog/provenance

At archive, the source below joins the list in the requirement "Every new
体現形 and 個別資料 records its origin", as "shop issue" did.

## ADDED Requirements

### Requirement: A 同人誌 copy entered in the app records its origin

A 個別資料 created by the 同人誌 entry function (spec catalog/doujinshi, "A
同人誌 is entered in one call") SHALL record the source "doujinshi entry", in
the transaction that creates it, with the entry's operation id as its source
record, readable with the copy's other provenance. When it is recorded, a copy
with the source "doujinshi entry" SHALL be a copy of a 同人誌 that an entry's
operation id names.

#### Scenario: An entered copy records its origin

- **WHEN** the owner enters a 同人誌 with a `purchased` copy
- **THEN** the copy has the source "doujinshi entry", and its provenance names
  the entry's operation id

#### Scenario: An entry origin without its entry is refused

- **WHEN** a 同人誌 copy that no entry created is given the source "doujinshi
  entry"
- **THEN** the commit is refused
