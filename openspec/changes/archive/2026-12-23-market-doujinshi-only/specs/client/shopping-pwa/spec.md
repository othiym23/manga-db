# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: Shopping presets, the market for 同人誌

The app SHALL offer three presets, each listing the copies with the statuses
below, plus copies `in cart`:

- **want list:** `want`, grouped by 出版社, then シリーズ (shown as レーベル),
  then 著作, in 巻次 order;
- **used bookstore:** `want`, `queued`, `research` and `out of print`, grouped
  by 出版社, then 著作, in 巻次 order;
- **market:** no book copy but those `in cart`, listed first in one group of
  their own, by 出版社, then 著作, in 巻次 order; then the wanted and `pending`
  同人誌 copies grouped by サークル, the `pending` ones after the wanted ones in
  each サークル and showing their status.

No preset SHALL list a copy that is `proxy request` or `ordered`.

#### Scenario: Committed copies never listed

- **WHEN** one copy is `want`, one is `proxy request` and one is `ordered`
- **THEN** the want list and used bookstore presets list the `want` copy, and no
  preset lists the other two

#### Scenario: Want list in shelf order

- **WHEN** wanted copies belong to two 出版社, and one 出版社's copies are in
  two シリーズ
- **THEN** the want list groups them by 出版社, then by シリーズ, with each
  著作's copies in 巻次 order

#### Scenario: Out of print at the used bookstore

- **WHEN** a copy is `out of print`
- **THEN** the used bookstore preset lists it, and the want list and market
  presets do not

#### Scenario: Queued at the used bookstore

- **WHEN** a copy is `queued`
- **THEN** the used bookstore preset lists it, and the want list does not

#### Scenario: Wanted doujinshi at the market

- **WHEN** a 同人誌 has a `want` copy
- **THEN** the market preset lists it under its サークル, and the want list does
  not

#### Scenario: An announced 同人誌 at the market

- **WHEN** a サークル has one 同人誌 with a `pending` copy and one with a `want`
  copy
- **THEN** the market preset lists both under that サークル, the `pending` one
  after the `want` one and marked with its status, and the want list lists
  neither

#### Scenario: The market lists no wanted book

- **WHEN** a book has a `want` copy, and a 同人誌 has a `want` copy
- **THEN** the market preset lists the 同人誌 and not the book, and a title
  search still finds the book

#### Scenario: A book in the cart is listed at the market

- **WHEN** a book's copy is `in cart`, and a 同人誌 has a `want` copy
- **THEN** the market preset lists the book's copy in a group
  headed 「カゴの中」, above the 同人誌's サークル group

#### Scenario: 同人誌 still grouped by サークル

- **WHEN** two サークル each have a 同人誌 with a `want` copy, and a book's copy
  is `in cart`
- **THEN** the market preset lists each 同人誌 under its own サークル's heading,
  the two サークル in サークル order, both after the cart group

## REMOVED Requirements

### Requirement: Presets per kind of shopping

**Reason**: The market no longer lists `want` and `out of print` books (owner,
2026-12-23). Its scenario "Out of print only at the market" states the opposite
of the new rule, and a MODIFIED block may not drop a scenario
(`openspec validate` refuses it), so the requirement is replaced rather than
modified, as take-ndl-turns-and-resume-lookups did.

**Migration**: "Shopping presets, the market for 同人誌" (above) replaces it. It
keeps every other scenario, doujinshi-entry's "An announced 同人誌 at the
market" included, rewords "Committed copies never listed" for the market, and
replaces "Out of print only at the market" with "Out of print at the used
bookstore".
