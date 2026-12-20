# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: An add says which status its copy gets

The add form, from a title search and from a scan, SHALL offer the three
statuses an add may carry (spec `catalog/volume-drafts`): `want`, `queued` and
`research`, labelled as the app labels those statuses elsewhere, with `want`
chosen until the owner picks another. The chosen status SHALL be saved with the
add on the device and sent with it. A volume added while checking out SHALL NOT
offer the choice: it is bought. Each add that is not bought, `added` or
`withdrawn` SHALL show its status, and the owner SHALL be able to change it; the
change SHALL go through the offline write queue.

#### Scenario: Default is want

- **WHEN** the owner adds an untracked ISBN without touching the status
- **THEN** the add the server receives has status `want`

#### Scenario: Added for research

- **WHEN** the owner picks `research` in the add form and adds an untracked ISBN
- **THEN** the add the server receives has status `research`, and the add is
  listed with that status

#### Scenario: Chosen offline

- **WHEN** the owner adds an ISBN with status `queued` with no network, and
  later returns to the app with a network
- **THEN** one add with that ISBN and status `queued` exists on the server

#### Scenario: A kept add's status set to research

- **WHEN** the owner sets a kept "not found" add's status to `research`
- **THEN** the add's status on the server is `research`, and it is still kept

### Requirement: Kept adds ask for the owner

The app SHALL show, beside the unsent count, how many adds are kept for a reason
other than "already tracked", and the list of adds SHALL show those adds first.
Each kept add SHALL show its reason and detail, the 出版社 it names when several
matched, and, for a "not found" add, the date of its next lookup. For each kept
add the owner SHALL be able to retry it, withdraw it unless it was bought, and,
when it names several 出版社, to choose one of them (spec
`catalog/volume-drafts`). These writes SHALL go through the offline write queue,
and the add SHALL show the owner's action until the server's state replaces it.

#### Scenario: Kept adds counted and listed first

- **WHEN** the server has an add kept as "not found", an add kept as
  "ambiguous", an add kept as "already tracked" and an added add, the added one
  the oldest
- **THEN** the app shows two kept adds, and lists those two before the others

#### Scenario: Next retry shown

- **WHEN** an add was kept as "not found" 2 days ago
- **THEN** the app shows it with the date of its next lookup, 5 days from now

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
