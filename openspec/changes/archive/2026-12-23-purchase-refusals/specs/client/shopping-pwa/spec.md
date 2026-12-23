# Spec Delta: client/shopping-pwa

## MODIFIED Requirements

### Requirement: Offline write queue

Every write the app makes, except adds, SHALL go through a queue stored on the
device. 新刊's decisions (spec `client/triage-page`, requirement "A candidate
can be kept or dismissed") SHALL go through it like every other write. The queue
SHALL survive closing the app and signing in again. It SHALL be sent in the
order written, whenever the app is opened or returns to the foreground, after
any successful request, and when the owner asks. Each item SHALL be removed only
after its own success. A serialization failure (40001) SHALL be retried. A
refusal that retrying cannot fix SHALL move the item to a list of writes needing
attention, with the reason, and SHALL NOT be dropped. A refusal SHALL NOT be
taken for the network failing, whatever language its text is in (#488): it SHALL
NOT leave the item queued, holding the writes after it. The app SHALL show how
many writes are waiting.

#### Scenario: Queue survives a relaunch

- **WHEN** the owner puts two copies in the cart offline, closes the app, and
  opens it again online
- **THEN** both copies are `in cart`, and no write is waiting

#### Scenario: Partial failure keeps the rest

- **WHEN** three writes are queued and the network fails after the first is sent
- **THEN** the first is not sent again, and the other two stay queued in order

#### Scenario: Serialization failure retried

- **WHEN** a queued write fails with SQLSTATE `40001` and then succeeds
- **THEN** the write takes effect once, and leaves the queue

#### Scenario: Refused write kept for attention

- **WHEN** the API refuses a queued write with a data error
- **THEN** the write leaves the queue, and is listed as needing attention with
  the reason

#### Scenario: A refused purchase reaches 要確認, not offline

- **WHEN** a queued purchase names a copy that is already on another purchase
  line, a later write is queued behind it, and the app syncs online
- **THEN** `record_purchase`'s refusal (SQLSTATE `55000`, Japanese in its
  DETAIL) moves the purchase to the writes needing attention, listed with code
  `55000`, the bar shows 「要確認 1」 and not 「オフライン」, and the later
  write is sent

#### Scenario: A 新刊 decision made offline is queued

- **WHEN** 新刊 lists a candidate, every request then fails, and the owner marks
  the candidate `queued`
- **THEN** the candidate leaves the list, one more write is waiting, and once
  requests succeed again the copy is `queued` and no write is waiting
