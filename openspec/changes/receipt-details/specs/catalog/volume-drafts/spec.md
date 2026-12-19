# Spec Delta: catalog/volume-drafts

## MODIFIED Requirements

### Requirement: A bought add keeps its purchase

An add made by a purchase SHALL be linked to that 購入, with the price from the
receipt or none, and the line's discounts, in the purchase's currency, yen or
dollars, and with "unknown ISBN" as what was known before the purchase (spec
catalog/purchases). When it is processed and added, its copy SHALL be
`purchased` rather than `want`, and the add's line on the purchase SHALL become
that copy's line, keeping its price and discounts and still recording "unknown
ISBN" as what was known before the purchase. Processing SHALL also record
whether the add went to a 著作 that already existed or to one the processor
created for it, and that record SHALL NOT change afterwards. When the
ISBN's 体現形 already exists by the time the add is processed, the line SHALL go
to that 体現形's copy in a want-list status, which becomes `purchased`; if it
has none, a new `purchased` copy SHALL be created for the line. A bought add is
never kept as "already tracked".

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
  discount, in dollars, recording "unknown ISBN" as what was known before the
  purchase

#### Scenario: A processed add records whether its work existed

- **WHEN** one bought add is added to an existing 著作, and another to
  a 著作 the processor creates for it
- **THEN** the first is recorded as going to an existing 著作 and the second as
  to a new one
