# Spec Delta: catalog/provenance

This capability is created by change `receipt-details` (#253), which this change
follows. At archive, the source below joins the list in its requirement "Every
new 体現形 and 個別資料 records its origin".

## ADDED Requirements

### Requirement: An issue created in the shop records its origin

A 体現形 created from a magazine issue's 491 code, when the owner wants the
issue or records a purchase line for it (spec catalog/magazines, "Acting on an
uncatalogued issue creates it"; spec catalog/purchases, "Lines that give a
magazine code"), SHALL record the source "shop issue", in the transaction that
creates it. A 個別資料 created for a want SHALL record the same source; a
個別資料 created for a purchase line SHALL record checkout (or reconciliation),
as any copy created for a purchase line does. When it is recorded, a row with
the source "shop issue" SHALL be, or be a copy of, a 体現形 that holds a 491
code.

#### Scenario: Wanting an uncatalogued issue

- **WHEN** the owner wants the uncatalogued まんがタイムきららキャラット
  2027年1月号
- **THEN** its new 体現形 and its `want` copy both have the source "shop issue"

#### Scenario: Buying an uncatalogued issue

- **WHEN** a purchase line gives the code of an uncatalogued issue of a known
  magazine
- **THEN** the new 体現形 has the source "shop issue", and its copy has the
  source checkout, its purchase line that line

#### Scenario: Shop issue without a code refused

- **WHEN** a 体現形 with no 書籍JANコード is given the source "shop issue"
- **THEN** the commit is refused
