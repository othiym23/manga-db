# Spec Delta: catalog/volume-drafts

## MODIFIED Requirements

### Requirement: A bought add keeps its purchase

An add made by a purchase SHALL be linked to that 購入, with the price from the
receipt or none, and the line's discounts, in the purchase's currency, yen or
dollars, and with "ISBN not in the database" as what was known before the
purchase (spec catalog/purchases). When it is processed and added, its copy
SHALL be `purchased` rather than `want`, and the add's line on the purchase
SHALL become that copy's line, keeping its price and discounts and still
recording "ISBN not in the database" as what was known before the purchase.
Processing SHALL also record exactly one of: the add went to a 著作 the
processor created for it; to an existing 著作 that discovery follows (a
Japanese 表現形 with a 体現形 whose
著作's 連載状況 is neither 完結 nor 打ち切り), as it stands at that moment; or
to any other existing 著作. That record SHALL NOT change afterwards, and an add
not yet processed has none (spec catalog/purchases). A bought add's copy SHALL
be `duplicate`, not `purchased`, when an earlier line of the same purchase is a
copy of that 体現形 or an add of the same ISBN. When the ISBN's 体現形 already
exists by the time the add is processed, the line SHALL go to that 体現形's copy
in a want-list status, which becomes `purchased`; if it has none, a new
`purchased` copy SHALL be created for the line. A bought add is never kept as
"already tracked".

#### Scenario: Bought add processed

- **WHEN** a purchase records an unknown ISBN at ¥500, and the processor then
  finds it
- **THEN** its copy is `purchased`, and the 購入 has a line for that copy at
  ¥500

#### Scenario: Bought add whose volume arrived first

- **WHEN** a purchase records an unknown ISBN at ¥500, and before the processor
  reaches the add, discovery creates that 体現形 with a `want` copy
- **THEN** that copy becomes `purchased`, the 購入 has a line for it at ¥500,
  and the add is `added`, not kept as "already tracked"

#### Scenario: Bought add on a dollar receipt processed

- **WHEN** a purchase records an unknown ISBN at $44.99 with a discount of $4.50
  named "PROM DISC. 10%", and the processor then finds it
- **THEN** the 購入 has a line for its `purchased` copy at $44.99 with that
  discount, in dollars, recording "ISBN not in the database" as what was known
  before the purchase

#### Scenario: A processed add records where its work stands

- **WHEN** three bought adds are added: one to an existing 連載中 著作, one to
  an existing 完結 著作, and one to a 著作 the processor creates for it
- **THEN** the first is recorded as going to a followed 著作, the second as
  going to an existing 著作 that is not followed, and the third as to a new one

#### Scenario: A queued add has no work record

- **WHEN** a bought add is still `queued`
- **THEN** it has none of the three records, and its line appears in the view of
  lines awaiting resolution (spec catalog/purchases)

#### Scenario: Two bought adds of one ISBN

- **WHEN** one purchase has two lines of one unknown ISBN, and the processor
  then finds it
- **THEN** the first line's copy is `purchased` and the second's is `duplicate`
