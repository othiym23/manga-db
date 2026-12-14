# Spec Delta: ingestion/airtable-loaders

## ADDED Requirements

### Requirement: NDL loaders take turns through the NDL lock

`load:isbn` and `load:authority` SHALL hold the NDL lock (spec
`ingestion/discovery`) while they send NDL requests, one unit of work at a time:
for `load:authority` the lookup of one 個人 with all of that person's ISBNs, and
for `load:isbn` one NDL search with all of its pages. They SHALL release it
between units, and SHALL NOT send an NDL request without it.

A loader SHALL NOT start a unit while another session holds the NDL lock or
while a discovery run is waiting for it. It SHALL then wait with no time limit
and show the wait on its progress line until it takes the lock. It SHALL print
one INFO line when it takes the lock and one when it releases it. A loader SHALL
start its first request at least 30 seconds after a take that followed a wait,
and after its first take in a run. Both loaders SHALL print a progress line.

Loaders waiting for the lock SHALL take it in turn: a loader that has just
finished a unit SHALL NOT start another while a second loader is waiting.

A second `load:authority` run SHALL still exit at once while one is in progress;
that refusal is separate from the NDL lock.

#### Scenario: A loader waits between people, not within one

- **WHEN** `load:authority` is looking up a 個人 with three ISBNs and a
  discovery run starts waiting for the NDL lock after the first ISBN
- **THEN** all three ISBNs are looked up, and the run takes the lock before the
  next 個人 is looked up

#### Scenario: A search's pages are not split

- **WHEN** `load:isbn` is fetching a search whose results span two pages and a
  discovery run starts waiting for the NDL lock after the first page
- **THEN** the second page is fetched before the run takes the lock

#### Scenario: The wait is shown and each take and release is logged

- **WHEN** `load:authority` waits for the NDL lock across two progress intervals
  and then runs units
- **THEN** both progress lines show that it is waiting for the NDL lock, it
  prints no other line about the wait, and it prints one INFO line for each take
  and each release of the lock

#### Scenario: A loader resumes after the worker

- **WHEN** `load:isbn` is waiting for the NDL lock and the discovery run
  releases it
- **THEN** `load:isbn` takes the lock and starts its next search at least 30
  seconds later

#### Scenario: A loader's first request is spaced from its first take

- **WHEN** `load:isbn` starts and finds the NDL lock free
- **THEN** it takes the lock and starts its first search at least 30 seconds
  later

#### Scenario: Two loaders take turns

- **WHEN** `load:isbn` and `load:authority` run at the same time
- **THEN** no NDL request of one is sent while the other holds the NDL lock, and
  they alternate units

#### Scenario: A second authority run still exits

- **WHEN** a `load:authority` run is in progress and a second one starts
- **THEN** the second one exits with a message saying a run is in progress, and
  sends no NDL request
