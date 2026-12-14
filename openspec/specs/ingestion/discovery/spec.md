# ingestion/discovery Specification

## Purpose

Finds new volumes of followed series in NDL Search, which carries JPRO's
forthcoming records, and adds them as candidates for the owner to triage; keeps
volumes' ISBNs filled from NDL. Background is in
`docs/domain/bibliographic-data.md` and `docs/domain/source-access.md`.

## Requirements

### Requirement: JPRO's new records are harvested daily

Each run SHALL harvest NDL Search's JPRO paper-book records added or changed
since its start point, and SHALL match each record against the followed series:
Japanese 表現形 whose 著作 is neither 完結 nor 打ち切り. The start point SHALL
be the end of the last completed harvest, measured by NDL's reply time rather
than the worker's clock, minus one day of overlap. A harvest cut short SHALL
leave its progress unchanged, so the next run repeats the window it did not
finish. A window holding far more records than a normal day SHALL be split into
smaller windows, and one that cannot be split SHALL be skipped and reported
rather than retried forever.

#### Scenario: The next run starts a day before the last one ended

- **WHEN** a run completes a harvest whose last window NDL answered at
  2026-12-14T18:30Z, and the next run starts
- **THEN** the next run asks only for records from 2026-12-13T18:30Z on

#### Scenario: An interrupted harvest is retried

- **WHEN** a harvest's second page fails after every retry
- **THEN** the harvest's recorded progress is unchanged, and the next run asks
  for the same window again

#### Scenario: An oversized window is split

- **WHEN** a 24-hour window reports 300,000 records
- **THEN** the run does not page through it, and asks for smaller windows
  covering the same period instead

#### Scenario: A window that cannot be split is skipped

- **WHEN** a one-minute window still reports more records than the limit
- **THEN** the run moves its progress past that window, and the report lists it
  as skipped

### Requirement: Followed series have a monthly NDL search

Before checking sources, a run SHALL ensure that every followed series has one
`ndl_search` discovery source, its query built from the 著作 title and the
publisher of the 表現形's most recent 体現形. A source that already exists,
enabled or not, SHALL NOT be replaced or duplicated. A run SHALL query only
enabled sources on followed series not checked in the last 30 days, oldest check
first, and SHALL set a source's last-checked time after its query succeeds.

#### Scenario: A followed series gains a source

- **WHEN** a followed series has no `ndl_search` source and a run starts
- **THEN** after the run it has exactly one enabled `ndl_search` source

#### Scenario: A disabled source is left alone

- **WHEN** a series' `ndl_search` source has been disabled and a run starts
- **THEN** no source is created for it, and the disabled one is not queried

#### Scenario: A recently checked source waits

- **WHEN** a source was checked 10 days ago
- **THEN** the run does not query it

#### Scenario: Completed series are not searched

- **WHEN** a source belongs to a 著作 whose 連載状況 is 完結
- **THEN** the run does not query it

### Requirement: New volumes enter as pending

For a record, from the harvest or a search, whose title is a followed series'
著作 title followed only by a volume number, whose publisher matches the series'
publisher, which is a plain edition, which carries an ISBN that no
体現形 carries and that is not recorded as seen, and whose 巻次 no 巻 of that
表現形's edition run has, the run SHALL create on the 表現形 a 巻 with
that 巻次, a 体現形
carrying the ISBN and the record's date, and a 個別資料 with status `pending`.
It SHALL then record the ISBN as seen.

#### Scenario: A forthcoming volume becomes a candidate

- **WHEN** a harvested record is 巻次 8 of a followed series from its publisher,
  with an ISBN no 体現形 carries, and the 表現形 has 巻次 1 to 7
- **THEN** a 巻 8, a 体現形 with that ISBN and a `pending` 個別資料 exist on the
  表現形, and the ISBN is recorded as seen

#### Scenario: Another work's record is ignored

- **WHEN** a record's title is a followed series' title followed by other words,
  such as a fan book
- **THEN** nothing is created and nothing is listed for review for it

#### Scenario: Another publisher's record is ignored

- **WHEN** a record's title matches a followed series but its publisher does not
- **THEN** nothing is created for it

### Requirement: Known volumes add nothing

The run SHALL create nothing for a record whose ISBN a 体現形 already carries or
is recorded as seen, or whose 巻次 a 巻 of the 表現形 already has. An ISBN found
on a 体現形 SHALL be recorded as seen.

#### Scenario: An owned volume is recorded as seen

- **WHEN** a matching record's ISBN is carried by a 体現形
- **THEN** nothing is created and the ISBN is recorded as seen

#### Scenario: A volume known without its ISBN is not duplicated

- **WHEN** a matching record is 巻次 5 with a new ISBN, and the 表現形 already
  has a 巻 5 whose 体現形 has no ISBN
- **THEN** no 巻 is created, and the report lists it as a known volume awaiting
  its ISBN

### Requirement: Uncertain volumes go to review

A record that matches a followed series but whose 巻次 cannot be read, which is
a special edition, whose edition run cannot be told, or whose creation the
database refuses, SHALL be listed for review with its series, title, edition and
ISBN. Nothing SHALL be created for it and it SHALL NOT be recorded as seen.

#### Scenario: A record for one of several runs is reviewed

- **WHEN** a series has a 単行本 run and a 新装版 run, and a matching record's
  title names neither
- **THEN** nothing is created and the review list names it

#### Scenario: A special edition is reviewed

- **WHEN** a matching record is a 特装版 of a new volume
- **THEN** nothing is created, the ISBN is not recorded as seen, and the review
  list names it

### Requirement: Requests go only to NDL Search, paced

A run SHALL send requests only to NDL Search, one at a time, each starting at
least 30 seconds after the previous one ended. After HTTP 429, a timeout or a
server error it SHALL wait at least 60 seconds, or longer if the reply names a
longer wait, before retrying, and SHALL give up on the request after three
retries. After five requests in a row have failed, the run SHALL make no further
requests. A run SHALL make no more requests than its budget. A failed request
SHALL be reported and SHALL NOT fail the run.

#### Scenario: Requests are spaced

- **WHEN** a run makes two requests
- **THEN** the second starts at least 30 seconds after the first ended

#### Scenario: A named wait is honoured

- **WHEN** NDL answers HTTP 429 asking the client to wait 120 seconds
- **THEN** the retry starts at least 120 seconds later

#### Scenario: Repeated failure ends the requests

- **WHEN** five requests in a row fail after their retries
- **THEN** the run makes no further requests, writes its report, and exits
  successfully

### Requirement: Missing ISBNs are looked up on a schedule

After discovery, a run SHALL spend what remains of its request budget looking up
NDL ISBNs for paper 体現形 that have none, `want` and `queued` first, under the
same rules as the loaders' NDL ISBN lookup: an ISBN is set only on a sure match
and is never replaced. A 体現形 whose lookup found no sure match SHALL NOT be
looked up again for 30 days.

#### Scenario: A volume without an ISBN gains one on a sure match

- **WHEN** a `want` 体現形 has no ISBN and NDL returns exactly one matching
  record with an ISBN no other 体現形 carries
- **THEN** after the run the 体現形 carries that ISBN

#### Scenario: A volume without a match waits 30 days

- **WHEN** a 体現形's lookup found no sure match 10 days ago
- **THEN** the run does not look it up

### Requirement: Each run writes a report

Each run SHALL write a report listing the harvest windows covered and skipped,
the sources checked and failed, the volumes created, the known volumes awaiting
an ISBN, the records listed for review, and the ISBNs set. The report SHALL be
written whether or not the run succeeded.

#### Scenario: A run with a failure still reports

- **WHEN** a run checks three sources and one fails
- **THEN** its report lists the two checked, the one failed with its reason, and
  any volumes created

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
