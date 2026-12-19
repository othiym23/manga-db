# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: Kept adds ask for the owner

The app SHALL show, beside the unsent count, how many adds are kept for a reason
other than "already tracked", and the list of adds SHALL show those adds first.
Each kept add SHALL show its reason and detail, the 出版社 it names when several
matched, and, for a "not found" add, whether it is still retried and the last
day it will be. For each kept add the owner SHALL be able to retry it or
withdraw it, and, when it names several 出版社, to choose one of them (spec
`catalog/volume-drafts`). These writes SHALL go through the offline write queue,
and the add SHALL show the owner's action until the server's state replaces it.

#### Scenario: Kept adds counted and listed first

- **WHEN** the server has an add kept as "not found", an add kept as
  "ambiguous", an add kept as "already tracked" and an added add, the added one
  the oldest
- **THEN** the app shows two kept adds, and lists those two before the others

#### Scenario: Retry state shown

- **WHEN** an add recorded 3 days ago is kept as "not found"
- **THEN** the app shows it as still retried, with the last day it will be

#### Scenario: Retry from the app

- **WHEN** the owner retries a kept "ambiguous" add while online
- **THEN** the add is `queued` on the server, and the app shows one kept add
  fewer

#### Scenario: 出版社 chosen from the app

- **WHEN** a kept add names two 出版社 and the owner chooses one
- **THEN** the server's add is `queued` with that 出版社 chosen

#### Scenario: Withdrawn offline

- **WHEN** the owner withdraws a kept add with no network, and later returns to
  the app with a network
- **THEN** the add is `withdrawn` on the server, and the app no longer counts it
  as kept
