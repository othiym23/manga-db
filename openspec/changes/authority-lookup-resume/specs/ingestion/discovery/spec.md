# Spec Delta: ingestion/discovery

Written against the main spec as it reads after `ndl-lock`'s archive
(2026-12-14). The NDL lock's rules apply to every NDL client; the loaders'
requirement (spec `ingestion/airtable-loaders`) refers to these.

## ADDED Requirements

### Requirement: NDL turns are recorded in the database

Every run of an NDL client (the discovery worker, `load:isbn`, `load:authority`)
SHALL be recorded in the database no later than its first take of the NDL lock:
which client, when it started, and the options it was given.

- Each turn SHALL be recorded when it ends, with when the lock was taken and
  released, how long the client waited for it, the requests sent and the replies
  read successfully, and what ended the turn: its third successful request, a
  refusal by kind (HTTP 429, any other status that was not 200, no reply, a 200
  it could not read), no more requests to send, or an interruption.
- When a run ends it SHALL record the end time and how it ended: finished,
  interrupted, stopped because NDL was not answering, stopped because it waited
  too long for the lock or for NDL's named wait, or failed on a database error.
- A query SHALL show which run holds the NDL lock now and since when, and which
  runs are waiting for it and since when.
- A run that ended without recording its end (a killed process, a dropped
  connection) SHALL be distinguishable by query from a run still in progress.
- The owner SHALL be able to read these records and SHALL NOT be able to change
  them. The discovery worker SHALL be able to add the records of its own runs
  and SHALL NOT be able to delete any.

#### Scenario: Turns are recorded

- **WHEN** a run with no other NDL client running sends five requests, all
  answered and read
- **THEN** two turns are recorded, the first with three requests and ended by
  its third successful request, the second with two requests and ended by having
  no more requests to send

#### Scenario: A refusal is recorded by kind

- **WHEN** a turn's second request is answered with HTTP 429
- **THEN** that turn is recorded with two requests, one reply read, and ended by
  an HTTP 429

#### Scenario: The holder and the waiters can be read

- **WHEN** `load:authority` holds the NDL lock and a discovery run is waiting
  for it
- **THEN** a query shows the `load:authority` run holding the lock since its
  take, and the discovery run waiting since it began to wait

#### Scenario: A dead run is told from a live one

- **WHEN** a run's process is killed without recording its end, while another
  run is still going
- **THEN** a query shows the killed run as not in progress and the other as in
  progress

#### Scenario: The records are read-only to the owner

- **WHEN** the owner's role reads and then tries to change a turn record, and
  the discovery worker's role tries to delete one
- **THEN** the read succeeds, and the change and the deletion are refused

## MODIFIED Requirements

### Requirement: Requests go only to NDL Search, paced

A run SHALL send requests only to NDL Search, one at a time, each starting at
least 30 seconds after the previous one ended. After HTTP 429, a timeout or a
server error, no NDL client (requirement "A run holds the NDL lock while it
talks to NDL") SHALL send a request for at least 60 seconds, or longer if the
reply names a longer wait. Each further refusal in a row, whichever client
receives it, SHALL double that wait, up to 240 seconds; a reply read
successfully by any client SHALL end the streak. A run SHALL retry a refused
request at most three times, and SHALL give up on it after that. If the wait a
reply names is longer than one hour, the run SHALL send no further requests and
SHALL report it; the wait still holds for every other client. After five
requests in a row have failed, the run SHALL make no further requests. A run
SHALL make no more requests than its budget. A failed request SHALL be reported
and SHALL NOT fail the run.

#### Scenario: Requests are spaced

- **WHEN** a run makes two requests
- **THEN** the second starts at least 30 seconds after the first ended

#### Scenario: A named wait is honoured

- **WHEN** NDL answers HTTP 429 asking the client to wait 120 seconds
- **THEN** the retry starts at least 120 seconds later

#### Scenario: A refusal pauses every client

- **WHEN** `load:authority`'s request is answered with HTTP 429 asking for a
  wait of 120 seconds, and a discovery run takes the NDL lock next
- **THEN** the run's first request starts at least 120 seconds after that
  refusal

#### Scenario: Refusals in a row lengthen the wait

- **WHEN** a discovery run's request is refused with no named wait, and the next
  request, sent by `load:isbn`, is refused too
- **THEN** no NDL client sends a request until at least 120 seconds after the
  second refusal

#### Scenario: A long named wait ends the run's requests

- **WHEN** NDL answers a discovery run's request with HTTP 429 asking for a wait
  of two hours
- **THEN** the run sends no further request, its report says so, it exits
  successfully, and no loader sends a request within those two hours

#### Scenario: Repeated failure ends the requests

- **WHEN** five requests in a row fail after their retries
- **THEN** the run makes no further requests, writes its report, and exits
  successfully

### Requirement: A run holds the NDL lock while it talks to NDL

The discovery worker, `load:isbn` and `load:authority` SHALL share one lock in
the database they write to, called the NDL lock. Only one session holds it at a
time, and it SHALL be released when the holder's database connection closes,
however the run ends. No NDL client SHALL send an NDL request without holding
it.

Every NDL client SHALL hold the lock in turns. A turn SHALL end after the
client's third successful request, after any request that failed (a refusal, no
reply, or a reply it could not read), or when the client has no more requests to
send, whichever comes first. The one exception is an OAI-PMH list continued by
resumption token, whose pages SHALL be fetched in one turn. After a turn, a
client with more requests SHALL wait for the lock again.

Clients waiting for the lock SHALL be served in the order they began to wait. A
client that has just ended its turn SHALL therefore go after every client
already waiting: two clients that both have requests to send alternate turns,
and no waiting client is passed over.

A client SHALL start the first request of each turn at least 30 seconds after it
took the lock, whether or not it had to wait (the lock may have been freed
moments earlier by a client that has since exited), and not before any wait
after a refusal has ended (requirement "Requests go only to NDL Search, paced").

A discovery run SHALL wait for each of its turns for at most one hour. If it has
not obtained the lock for its first turn by then, it SHALL send no requests and
SHALL add a report line saying the NDL lock was held and nothing was requested.
If a later turn's wait runs out, it SHALL send no further requests and SHALL add
a report line saying so. Its exit status SHALL be unaffected either way.

#### Scenario: The worker and a loader alternate

- **WHEN** a discovery run and `load:authority` both have NDL requests to send
- **THEN** the NDL lock passes between them after every turn, and no turn of
  either has more than three successful requests

#### Scenario: A loader cannot start while the worker holds the lock

- **WHEN** a discovery run holds the NDL lock for a turn and `load:authority`
  has a request to send
- **THEN** `load:authority` sends no NDL request until the run has released the
  lock

#### Scenario: The worker waits for the unit in flight, then goes first

- **WHEN** `load:authority` holds the NDL lock for a turn and a discovery run
  starts waiting for it
- **THEN** the run takes the lock as soon as that turn ends, before
  `load:authority`'s next turn

#### Scenario: A client that ends its turn goes behind the waiters

- **WHEN** `load:authority` ends a turn with more requests to send, while a
  discovery run and then `load:isbn` are waiting for the NDL lock
- **THEN** the discovery run takes the next turn, `load:isbn` the one after, and
  `load:authority` the one after that

#### Scenario: A failed request ends the turn

- **WHEN** a client's request is refused while another client is waiting for the
  NDL lock
- **THEN** the client releases the lock, and the waiting client takes the next
  turn

#### Scenario: A client alone keeps its pace

- **WHEN** a discovery run is the only NDL client and sends seven requests
- **THEN** it takes the lock three times, and every request starts at least 30
  seconds after the previous one ended

#### Scenario: A harvest list is not split

- **WHEN** a run harvests a window whose OAI-PMH list has four pages, and a
  loader is waiting for the NDL lock
- **THEN** all four pages are fetched in one turn before the loader takes the
  lock

#### Scenario: Spacing holds across the hand-off

- **WHEN** a discovery run takes the NDL lock, after a wait or at once
- **THEN** its first NDL request starts at least 30 seconds after it took the
  lock

#### Scenario: A lock held too long skips the day's run

- **WHEN** another session holds the NDL lock for more than one hour after a
  discovery run starts waiting
- **THEN** the run sends no NDL request, its report says the NDL lock was held,
  and it exits successfully

#### Scenario: A later turn that does not come ends the run's requests

- **WHEN** a discovery run has sent ten requests and then waits more than one
  hour for its next turn
- **THEN** it sends no further NDL request, its report says it waited too long
  for the NDL lock, and it exits successfully

#### Scenario: A crashed holder frees the lock

- **WHEN** the session holding the NDL lock ends without releasing it
- **THEN** the client that waited longest takes the lock
