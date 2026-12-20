# Spec Delta: ingestion/receipt-reconciliation

## ADDED Requirements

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
