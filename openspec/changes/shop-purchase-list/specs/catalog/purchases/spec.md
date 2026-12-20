# Spec Delta: catalog/purchases

## ADDED Requirements

### Requirement: A view reads a purchase's lines for the app

A read-only view `shop_purchase_line` SHALL give one row per `purchase_line`:
its 購入 id, line number, currency, price, the sum of its discounts, its kind
(`copy`, `add` or an `uncatalogued_kind` value), its title or label, and, for a
copy, the 個別資料 id, the ISBN, the copy's status and its prior status when one
was captured. It SHALL be `security_invoker`, store nothing, and be readable by
`authenticated` and `service_role` only. `purchase_summary` SHALL remain
readable by the same roles, and the app SHALL read it with the caller's rights.

#### Scenario: Lines of one purchase

- **WHEN** `shop_purchase_line` is read for a purchase with one copy line, one
  discounted line and one uncatalogued line
- **THEN** it returns three rows in line order, the copy's with its ISBN and
  statuses, the discounted one with its discount sum, and the uncatalogued one
  with its label and no ISBN

#### Scenario: Anonymous access refused

- **WHEN** the `anon` role selects from `shop_purchase_line` or
  `purchase_summary`
- **THEN** the read is refused
