# Spec Delta: ingestion/airtable-loaders

Written against the main spec as it reads after `ndl-lock`'s archive
(2026-12-14), and re-checked once `authority-lookup-attempts` archives. The
requirement "NDL authority lookup links 典拠ID only on a sure match" is
unchanged: its rules still hold. The turns themselves, the shared wait after a
refusal and the records every NDL client keeps are in the `ingestion/discovery`
delta.

## ADDED Requirements

### Requirement: An authority lookup resumes from the replies already received

`load:authority` SHALL keep what it reads from each successful NDL reply for an
ISBN (the reply's records and the creators in each) across runs, from the moment
the reply arrives. It SHALL NOT keep NDL's reply document itself, nor a reply
that it could not read.

- A kept reply under 30 days old SHALL be used in place of a request, for every
  個人 credited on that ISBN. An older one SHALL be requested again, and the new
  reply SHALL replace it.
- A failed request, or an interrupted run, SHALL NOT discard the replies already
  kept, in this run or an earlier one. The next lookup of that 個人 SHALL
  request only the ISBNs without a kept reply under 30 days old.
- Where another requirement says a lookup asks about an ISBN (for example, when
  a new book brings a 個人 back), a kept reply under 30 days old for that ISBN
  counts as asking: the lookup decides from it without a new request.
- The decision for a 個人 SHALL be made only once every one of their ISBNs has a
  kept reply under 30 days old, and SHALL be the decision the same replies would
  give if they had all arrived in one run.
- The option that makes a run look up every 個人 whatever their history SHALL
  also request every ISBN again, whatever replies are kept.
- A 個人 whose lookup failed SHALL be listed for review with how many of their
  ISBNs have a kept reply and how many are still to request.

#### Scenario: A failed lookup resumes where it stopped

- **WHEN** a 個人 has four ISBNs, and a run received replies for the first two
  and then failed on the third
- **THEN** the next run requests only the third and fourth ISBNs, and decides
  from the replies for all four

#### Scenario: An interrupted run keeps its replies

- **WHEN** a run is interrupted after receiving replies for two of a 個人's five
  ISBNs
- **THEN** the next run requests only the other three ISBNs for that 個人

#### Scenario: People who share a book share its request

- **WHEN** two 個人 without a 典拠ID are credited on the same 体現形, and the
  first has been looked up
- **THEN** that 体現形's ISBN is not requested again for the second, in the same
  run or a later one within 30 days

#### Scenario: An old reply is requested again

- **WHEN** a 個人's ISBN has a kept reply from 31 days ago, and the 個人 is
  looked up
- **THEN** the ISBN is requested again, and the new reply replaces the kept one

#### Scenario: Kept replies give the same decision

- **WHEN** a 個人's three ISBNs were answered across two runs, and one record
  names the matching creator with a different authority identifier
- **THEN** no 典拠ID is set, and the review list shows both identifiers with
  their ISBNs, as when all three replies arrive in one run

#### Scenario: The option ignores kept replies

- **WHEN** the run is given the option to ignore the history, and a 個人's ISBN
  has a kept reply from yesterday
- **THEN** that ISBN is requested again

#### Scenario: A failed lookup reports its progress

- **WHEN** a 個人's lookup fails with two of their four ISBNs answered
- **THEN** the review list says the lookup failed with 2 of 4 ISBNs answered,
  and that the 個人 is left for the next run

### Requirement: An authority run is recorded in the database

`load:authority` SHALL record each run in the database, so that a run in
progress, finished, interrupted or dead can be read with a query instead of from
its terminal. Its run, its turns at the NDL lock and its end SHALL be recorded
as for every NDL client (requirement "NDL turns are recorded in the database",
spec `ingestion/discovery`); this requirement adds what is particular to
`load:authority`.

- When a run starts, before it waits for the NDL lock, it SHALL record the start
  time and its options (the limit, and whether it ignores the history).
- It SHALL keep these counts current after each 個人:
  - the 個人 without a 典拠ID it found, looked up, and skipped as recently
    looked up;
  - the 個人 looked up by outcome: set (and how many of those had differences
    listed), review, no ISBN to look up, and failed;
  - the number of review lines.
- A query SHALL give, for a run, the NDL requests sent and the refusals by kind
  (HTTP 429, any other status that was not 200, no reply, a 200 it could not
  read), its turns at the NDL lock, the time it waited for the lock, and the
  time it held it. These SHALL be current as of the run's last finished turn.
- For each 個人 without a 典拠ID, a query SHALL give the number of their ISBNs
  and how many of them have a kept reply under 30 days old.
- The owner SHALL be able to read these records and SHALL NOT be able to write
  them; the discovery worker SHALL have no access to the counts or the kept
  replies.
- The summary the run prints SHALL come from the same counts, SHALL count 個人
  by outcome, with the number of review lines given separately, and SHALL also
  be printed when the run is interrupted.

#### Scenario: A run in progress can be read

- **WHEN** a run has looked up three 個人 (one set, two for review) and is
  waiting for a reply for the fourth
- **THEN** a query shows the run with no end, three 個人 looked up with those
  outcomes, and the NDL requests of its finished turns

#### Scenario: Refusals are counted by kind

- **WHEN** NDL answers one ISBN's request with 429 twice, then gives no reply
  once, then answers 200
- **THEN** a query for the run gives four requests sent, two 429 refusals and
  one with no reply

#### Scenario: Turns at the lock are counted

- **WHEN** a run sends five requests, all answered, while a discovery run waits
  for the NDL lock once
- **THEN** a query for the run gives two turns, a time waited greater than zero,
  and a time held

#### Scenario: An interrupted run is recorded and summarized

- **WHEN** a run is interrupted after two 個人
- **THEN** the run record shows it ended as interrupted, with two 個人 looked
  up, and the summary is printed

#### Scenario: The summary counts people, not review lines

- **WHEN** a run sets two 典拠ID, one of them with a name difference listed,
  sends one 個人 to review, and finds one 個人 with no ISBN
- **THEN** the summary counts 2 set (1 with differences), 1 for review and 1
  without an ISBN, and gives the number of review lines separately

#### Scenario: Per-person progress can be read

- **WHEN** a 個人 has five ISBNs and replies for two of them are kept from
  yesterday
- **THEN** a query gives five ISBNs and two answered for that 個人

#### Scenario: The owner reads the records but cannot change them

- **WHEN** the owner's role reads and then tries to change a run's counts
- **THEN** the read succeeds and the change is refused, and the discovery
  worker's role can do neither

### Requirement: NDL loaders send requests in turns at the NDL lock

`load:isbn` and `load:authority` SHALL send NDL requests only in turns at the
NDL lock (requirement "A run holds the NDL lock while it talks to NDL", spec
`ingestion/discovery`). A turn MAY end between any two of their requests:
between two of a 個人's ISBNs for `load:authority`, and between two pages of a
search for `load:isbn`. `load:authority` SHALL NOT take the lock for a 個人
whose ISBNs all have kept replies under 30 days old.

While a loader waits for the lock, it SHALL wait with no time limit and show the
wait on its progress line until it takes the lock. It SHALL print one INFO line
when it takes the lock after a wait, saying how long it waited, and none for a
take without a wait or for a release; its turns are recorded instead. Both
loaders SHALL print a progress line.

A second `load:authority` run SHALL still exit at once while one is in progress;
that refusal is separate from the NDL lock.

#### Scenario: An authority lookup yields within a person

- **WHEN** `load:authority` looks up a 個人 with five ISBNs to request, all
  answered, while a discovery run is waiting for the NDL lock
- **THEN** three ISBNs are requested, the discovery run takes the next turn, the
  other two ISBNs are requested in `load:authority`'s turn after that, and the
  個人 is decided once all five replies have arrived

#### Scenario: A kept reply takes no turn

- **WHEN** `load:authority` looks up a 個人 whose ISBNs all have kept replies
  under 30 days old
- **THEN** it does not take the NDL lock for that 個人

#### Scenario: A long search is split between turns

- **WHEN** `load:isbn` fetches a search whose results span four pages while a
  discovery run is waiting for the NDL lock
- **THEN** three pages are fetched, the discovery run takes the next turn, and
  the fourth page is fetched in `load:isbn`'s turn after that, and the volume is
  decided from all four pages

#### Scenario: The wait is shown and logged once

- **WHEN** `load:authority` waits for the NDL lock across two progress intervals
  and then takes it
- **THEN** both progress lines show that it is waiting for the NDL lock, one
  INFO line says it took the lock and how long it waited, and no line is printed
  when it releases the lock

#### Scenario: A loader resumes after the worker

- **WHEN** `load:isbn` is waiting for the NDL lock and the discovery run
  releases it
- **THEN** `load:isbn` takes the lock and starts its next request at least 30
  seconds later

#### Scenario: A loader's first request is spaced from its first take

- **WHEN** `load:isbn` starts and finds the NDL lock free
- **THEN** it takes the lock and starts its first search at least 30 seconds
  later

#### Scenario: Two loaders take turns

- **WHEN** `load:isbn` and `load:authority` run at the same time, both with
  requests to send
- **THEN** no NDL request of one is sent while the other holds the NDL lock, and
  their turns alternate

#### Scenario: A second authority run still exits

- **WHEN** a `load:authority` run is in progress and a second one starts
- **THEN** the second one exits with a message saying a run is in progress, and
  sends no NDL request

## REMOVED Requirements

### Requirement: NDL loaders take turns through the NDL lock

**Reason**: Its units (one 個人 with all of that person's ISBNs, one search with
all of its pages) and the loaders' yielding to the worker are replaced by turns
of at most three successful requests for every NDL client, served in the order
they waited (owner, 2026-12-14, #237). Two of its scenarios, "A loader waits
between people, not within one" and "A search's pages are not split", state the
opposite of the new rule, so the requirement is replaced rather than modified.

**Migration**: "NDL loaders send requests in turns at the NDL lock" (above)
replaces it, with the turns themselves in spec `ingestion/discovery`
(requirement "A run holds the NDL lock while it talks to NDL"). Its other
scenarios carry over there.
