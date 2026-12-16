# Spec Delta: ingestion/receipt-reconciliation

## Purpose

Enters the owner's past receipts after the fact: matches each receipt line to a
copy already in the catalogue, lists the lines that disagree with it, and, once
the owner confirms, records the receipt as a past receipt (spec
catalog/purchases).

## ADDED Requirements

### Requirement: Receipt lines are matched to copies

The reconciliation SHALL propose, for each line of a receipt, a copy or none:

- a line that prints an ISBN SHALL be matched by that ISBN, to the copy a past
  receipt would take (spec catalog/purchases, "ISBN-only lines");
- a line with a title and no ISBN SHALL be matched by title and volume number,
  after normalizing both the line and the catalogue the same way (NFKC, so
  half-width katakana and ASCII punctuation match their full-width forms) and
  reading the volume number from the notations receipts use, such as `(1)`,
  `(VOLUME1)`, `(だい4かん)`, or a number before the title (`2 凪のお暇`). A
  title match SHALL be only a proposal until the owner confirms it;
- a line printed with a category only (such as 「大人コミック」) SHALL get no
  proposal; the owner MAY pick a copy for it, or leave it unmatched;
- a line the owner marks as not a book (a bag, goods, a magazine) SHALL become
  an uncatalogued line.

#### Scenario: Half-width title with a volume notation (BOOK-OFF 秋葉原駅前店)

- **WHEN** a line reads `ｳｨｷｯﾄﾞｽﾎﾟｯﾄ(VOLUME1)` and the catalogue has one
  `purchased` copy of 巻次 1 of a 著作 titled ウィキッドスポット
- **THEN** the reconciliation proposes that copy, awaiting the owner's
  confirmation

#### Scenario: Volume in hiragana

- **WHEN** a line's title ends in `(だい4かん)`
- **THEN** it is matched as 巻次 4 of the title before it

#### Scenario: Category-only line

- **WHEN** a line reads 「大人コミック」 at ¥440
- **THEN** no copy is proposed, and the line stays unmatched unless the owner
  picks one

#### Scenario: ISBN line

- **WHEN** a line prints an ISBN whose 体現形 has one `purchased` copy with no
  purchase line
- **THEN** that copy is proposed without needing the owner's confirmation

### Requirement: Lines that disagree are listed before anything is written

Before recording a receipt, the reconciliation SHALL list each line that
disagrees with the catalogue, with the reason:

- its ISBN is in no 体現形 (it will become a bought add);
- its copy is in a status that says it was not bought, such as `queued` or
  `want` (it will become `purchased`);
- its only candidate copies already have a purchase line;
- its title matched no copy, or more than one;
- its copy's purchase date differs from the receipt's date.

Nothing SHALL be written until the owner confirms the receipt.

#### Scenario: 代官山 蔦屋書店

- **WHEN** a receipt's 7 ISBNs are four with `purchased` copies, one with a
  `shelved` copy and one with a `queued` copy, none with a purchase line, and
  9784065101384, which no 体現形 has
- **THEN** the list names the `queued` copy and 9784065101384, and nothing is
  written

#### Scenario: 丸善ジュンク堂書店 梅田店

- **WHEN** a receipt's 4 ISBNs are 9784832205697, with a `purchased` copy and no
  purchase line, and 9784867200902, 9784867200919 and 9784867200926, which no
  体現形 has
- **THEN** the list names the three absent ISBNs as future adds, and nothing is
  written

### Requirement: A confirmed receipt is recorded once

Once the owner confirms a receipt, the reconciliation SHALL record it as a past
receipt in one call (spec catalog/purchases), under an operation id fixed for
that receipt, so recording it again SHALL write nothing new. The amounts, tax
and lines SHALL be those of the receipt.

#### Scenario: Confirmed twice

- **WHEN** the owner confirms the アニメイト梅田店 receipt, and then confirms it
  again
- **THEN** one 購入 exists for it, with three lines
