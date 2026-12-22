# Spec Delta: catalog/purchases

## ADDED Requirements

### Requirement: A line may name a copy by the entry that created it

A purchase line SHALL be able to name a 個別資料 by the client operation id of
the 同人誌 entry that created it (spec catalog/doujinshi, "A 同人誌 is entered
in one call"), instead of by its id. The purchase function SHALL treat such a
line as a line for that copy, under the same rules as any 個別資料 line. An
operation id that no recorded entry has SHALL refuse the call, naming the line,
and nothing SHALL be written.

#### Scenario: A copy entered offline is bought

- **WHEN** an entry made a 同人誌 copy `in cart` under operation id A, and a
  purchase is then recorded with one line naming the copy by A, priced ¥500
- **THEN** one 購入 has a line for that copy priced ¥500, and the copy is
  `purchased` with the purchase's time as its purchase date

#### Scenario: An entry not yet recorded

- **WHEN** a purchase names a copy by an operation id that no recorded entry has
- **THEN** the call is refused, naming the line, and nothing is written
