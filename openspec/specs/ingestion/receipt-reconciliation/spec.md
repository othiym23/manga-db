# ingestion/receipt-reconciliation Specification

## Purpose

Enters the owner's past receipts after the fact: reads the receipts' CSV
transcriptions, matches each receipt line to a copy already in the catalogue,
lists the lines that disagree with it in a review workbook the owner fills in,
and, once the owner confirms, records the receipt as a past receipt (spec
catalog/purchases).

## Requirements

### Requirement: Receipts are reviewed in a workbook before they are recorded

The reconciliation SHALL read receipts transcribed as CSV: one file listing the
receipts (store, time on the store's clock, currency, total, tax basis), one
listing their tax per rate, and one per receipt listing its lines. A review run
SHALL only read the database, and SHALL write an xlsx workbook with one row per
receipt and one per line, giving each line's proposal, candidates and the reason
it is listed, and columns for the owner to fill in: per receipt, whether to
record it; per line, a decision from a fixed list (accept the proposal, use a
named copy, not a book with its kind, leave unmatched). A record run SHALL read
the filled-in workbook, and SHALL write nothing unless asked to apply. Before
recording a receipt, it SHALL match the receipt's lines again, and SHALL skip
the receipt, naming the lines, when a proposal has changed since the review or a
title or category line has no decision.

#### Scenario: A review writes nothing to the database

- **WHEN** the owner runs the review over the seven Japanese receipts
- **THEN** a workbook is written with a row per receipt and per line, and the
  database is unchanged

#### Scenario: A record run without apply

- **WHEN** the owner runs the record step on a filled-in workbook without asking
  to apply
- **THEN** it reports what each confirmed receipt would record, and nothing is
  written

#### Scenario: The catalogue changed since the review

- **WHEN** a line's proposed copy is bought on the board after the review, and
  the owner then records that receipt
- **THEN** the receipt is skipped, naming the line, and nothing is written for
  it

#### Scenario: A title line left undecided

- **WHEN** a receipt marked to record has a title line with no decision
- **THEN** the receipt is skipped, naming the line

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
- a line the owner marks as not a book (a bag, goods, a magazine, a 同人誌)
  SHALL become an uncatalogued line of that kind, and a line the owner leaves
  unmatched SHALL become an uncatalogued line of unknown kind, so the receipt's
  lines still add up to its total;
- a line printed with a quantity above 1 SHALL become that many lines, each with
  an equal part of the price; the lines of one ISBN are several copies of it, as
  recorded by spec catalog/purchases, with no further confirmation.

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

#### Scenario: A 同人誌 picked by the owner

- **WHEN** a line prints an in-store code starting 258 at ¥2,750, and the owner
  names a `purchased` 同人誌 copy with no purchase line for it
- **THEN** the receipt records a line for that copy at ¥2,750

#### Scenario: Two of one book

- **WHEN** a line prints an ISBN with quantity 2 at ¥1,320
- **THEN** it becomes two lines at ¥660 each, for two copies of that ISBN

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
- its copy's purchase date differs from the receipt's date;
- the receipt's lines don't add up to its printed total.

Three things SHALL also be listed, which are not disagreements and stop nothing
(owner, 2026-12-18, after Gate 2): an ISBN line whose 体現形 has an owned copy
and no copy for the line to take, which will be recorded as a new `duplicate`
copy; a further line of one ISBN, after an earlier line of the receipt took a
copy of it and none is left, which will also be recorded as a new `duplicate`
copy; and a line whose only candidate copy is `in cart`, which a past receipt
leaves for the board.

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

### Requirement: A receipt replaces the loaded purchase it matches

Where a purchase loaded from Airtable (spec ingestion/airtable-loaders) is at
the receipt's store on the receipt's local day and shares a copy with one of the
receipt's lines, the review SHALL show it with the receipt, and recording the
receipt SHALL replace it, in the same transaction: the loaded purchase's lines
with their work facts, tax rows and 購入 are removed, the receipt is recorded,
the replaced purchase's store order id, order URL, shipping method and notes are
kept on the new 購入, and the loaded records' ledger entries point at the
new 購入, so that the next load of purchases changes nothing. The receipt's time
SHALL replace the loaded time. A loaded purchase at the same store and day that
shares no copy with the receipt SHALL be left as it is, and listed. A receipt
may replace several loaded purchases.

#### Scenario: A receipt replaces the loaded purchase

- **WHEN** a loaded purchase at 書泉ブックタワー on 2025-12-25 at 12:00 has 40
  copies, and the receipt for that store and day has 47 lines matching those 40
  copies and 7 others
- **THEN** after recording, one 購入 exists for that store and day, at the
  receipt's time, with 47 lines, the loaded purchase's order id carried over,
  and no 購入 at 12:00

#### Scenario: Same day, no shared copy

- **WHEN** a loaded purchase at the same store and day shares no copy with the
  receipt
- **THEN** it is left as it is, and the review lists it

#### Scenario: The loader runs again

- **WHEN** after a receipt replaced a loaded purchase, the purchases are loaded
  again with no Airtable change
- **THEN** no 購入 or line is written, and none is reported edited

### Requirement: A receipt's transaction number is recorded with it

When a transcription gives a receipt's transaction number, recording the receipt
SHALL record the purchase with that number in the same call (spec
catalog/purchases), so two receipts at one store and minute with different
numbers SHALL both be recorded. When a receipt is refused because a 購入 at its
store and time is already recorded, the refusal SHALL name that 購入, whether it
has a number or not. When the receipt has no number, the order id of a loaded
purchase it replaces SHALL still be kept on the new 購入 (see "A receipt
replaces the loaded purchase it matches").

#### Scenario: Two receipts in one minute

- **WHEN** two confirmed receipts at one store at 2025-12-27 15:20, numbered
  `0012` and `0013`, are recorded
- **THEN** two 購入 exist at that store and time, numbered `0012` and `0013`

#### Scenario: The same minute without numbers

- **WHEN** two confirmed receipts at one store at 2025-12-27 15:20, with no
  number, are recorded
- **THEN** the first is recorded, and the second is refused, naming the first's
  購入

#### Scenario: A numbered receipt clashes

- **WHEN** a confirmed receipt numbered `0012` is recorded at the store and time
  of a 購入 already numbered `0012`
- **THEN** it is refused, naming that 購入
