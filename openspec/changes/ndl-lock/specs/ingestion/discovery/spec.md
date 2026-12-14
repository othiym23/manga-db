# Spec Delta: ingestion/discovery

## ADDED Requirements

### Requirement: A run holds the NDL lock while it talks to NDL

The discovery worker, `load:isbn` and `load:authority` SHALL share one lock in
the database they write to, called the NDL lock. Only one session holds it at a
time, and it SHALL be released when the holder's database connection closes,
however the run ends.

A discovery run SHALL take the NDL lock before its first NDL request and SHALL
hold it until it has sent its last one. While a loader holds the lock, the run
SHALL wait for it, ahead of any loader's next unit of work. If it has not
obtained the lock after one hour, the run SHALL send no requests, SHALL add a
report line saying the NDL lock was held and nothing was requested, and its exit
status SHALL be unaffected.

A run SHALL start its first request at least 30 seconds after it took the lock,
whether or not it had to wait: the lock may have been freed moments earlier by a
client that has since exited.

#### Scenario: A loader cannot start while the worker holds the lock

- **WHEN** a discovery run holds the NDL lock and `load:authority` reaches its
  next 個人
- **THEN** `load:authority` sends no NDL request until the run has released the
  lock

#### Scenario: The worker waits for the unit in flight, then goes first

- **WHEN** `load:authority` holds the NDL lock for one 個人 and a discovery run
  starts
- **THEN** the run takes the lock as soon as that 個人's lookup ends, and
  `load:authority` starts no further lookup until the run has released it

#### Scenario: Spacing holds across the hand-off

- **WHEN** a discovery run takes the NDL lock, after a wait or at once
- **THEN** its first NDL request starts at least 30 seconds after it took the
  lock

#### Scenario: A lock held too long skips the day's run

- **WHEN** another session holds the NDL lock for more than one hour after a
  discovery run starts waiting
- **THEN** the run sends no NDL request, its report says the NDL lock was held,
  and it exits successfully

#### Scenario: A crashed holder frees the lock

- **WHEN** the session holding the NDL lock ends without releasing it
- **THEN** a waiting discovery run takes the lock
