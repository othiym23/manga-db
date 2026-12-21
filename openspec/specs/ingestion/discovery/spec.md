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
著作 title followed only by a volume number, whose 出版者 matches the series'
出版社 through the name view (spec catalog/collection-model, "A printed 出版社
name is a variant of a 出版社": its native name or a linked variant's name),
which is a plain edition, which carries an ISBN that no 体現形 carries and that
is not recorded as seen, and whose 巻次 no 巻 of that 表現形's edition run has,
the run SHALL create on the 表現形 a 巻 with that 巻次, a 体現形 carrying the
ISBN and the record's date, and a 個別資料 with status `pending`. It SHALL then
record the ISBN as seen.

#### Scenario: A forthcoming volume becomes a candidate

- **WHEN** a harvested record is 巻次 8 of a followed series from its publisher,
  with an ISBN no 体現形 carries, and the 表現形 has 巻次 1 to 7
- **THEN** a 巻 8, a 体現形 with that ISBN and a `pending` 個別資料 exist on the
  表現形, and the ISBN is recorded as seen

#### Scenario: A volume printed under a linked variant

- **WHEN** a followed series' latest 体現形 is of 出版社 105 「角川書店」, which
  has the linked variant 「ＫＡＤＯＫＡＷＡ」, and a record of its 巻次 8 prints
  the 出版者 「ＫＡＤＯＫＡＷＡ」
- **THEN** a 巻 8 with a `pending` copy is created, as for a record printed
  「角川書店」

#### Scenario: Another work's record is ignored

- **WHEN** a record's title is a followed series' title followed by other words,
  such as a fan book
- **THEN** nothing is created and nothing is listed for review for it

#### Scenario: Another publisher's record is ignored

- **WHEN** a record's title matches a followed series but its 出版者 matches
  another 出版社's name in the view
- **THEN** nothing is created for it, and no variant is recorded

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

### Requirement: Released pending copies move on

Each daily run SHALL move every discovered `pending` copy whose 体現形's release
date is on or before the run's date in Japan (Asia/Tokyo) to `want` or `queued`:

- `want` when the nearest earlier 巻 of the same 表現形 and edition run has a
  copy that is owned, `want`, `in cart`, `proxy request` or `ordered`;
- `queued` otherwise, including when there is no earlier 巻.

An earlier 巻 whose copy the same run moved SHALL count with its new status. A
discovered copy is one discovery created and that no Airtable record has since
taken over. The run SHALL NOT change a `pending` copy that discovery did not
create, a `pending` copy whose 体現形 has no release date or a release date
after the run's date in Japan, or a copy in any other status. The move SHALL
send no NDL request, and SHALL happen even when the run gets no turn at the NDL
lock or NDL does not answer. The run's report SHALL list each copy moved, with
its 著作 title, 巻次, release date and new status. A copy the run moved SHALL be
read, when later bought, as any copy in its new status is: a `want` copy's
purchase line is on the list (spec catalog/purchases).

#### Scenario: A released volume of a series being bought becomes wanted

- **WHEN** a discovered `pending` copy of 巻 8 has release date yesterday in
  Japan, and 巻 7 of the same 表現形 and edition run has a `shelved` copy
- **THEN** after the run the copy is `want`, and the report lists it

#### Scenario: Consecutive released volumes

- **WHEN** 巻 7 of a 表現形 and edition run has a `shelved` copy, and discovered
  `pending` copies of 巻 8 and 巻 9 both have release date yesterday in Japan
- **THEN** after the run both copies are `want`

#### Scenario: A released volume of a series bought later is queued

- **WHEN** a discovered `pending` copy of 巻 8 has release date today in Japan,
  and 巻 7's only copy is `queued`
- **THEN** after the run the copy is `queued`

#### Scenario: A moved copy, bought, was on the list

- **WHEN** the run moved a discovered copy to `want`, and the owner then buys it
  at checkout
- **THEN** its purchase line reads `on_list`

#### Scenario: A first volume is queued

- **WHEN** a discovered `pending` copy of 巻 1 has release date yesterday in
  Japan, and its 表現形 has no earlier 巻
- **THEN** after the run the copy is `queued`

#### Scenario: An unreleased volume stays pending

- **WHEN** a discovered `pending` copy has release date tomorrow in Japan
- **THEN** after the run the copy is still `pending`, and the report does not
  list it

#### Scenario: A volume without a release date stays pending

- **WHEN** a discovered `pending` copy's 体現形 has no release date
- **THEN** after the run the copy is still `pending`

#### Scenario: A loaded pending copy is left alone

- **WHEN** a `pending` copy loaded from Airtable has a release date last year
- **THEN** after the run the copy is still `pending`

#### Scenario: The owner's decision stands

- **WHEN** the owner set a discovered copy to `research` before its release
  date, and the date has passed
- **THEN** after the run the copy is still `research`

#### Scenario: Released copies move without NDL

- **WHEN** another client holds the NDL lock for the whole of a run, and a
  discovered `pending` copy's release date has passed
- **THEN** the copy is moved, no NDL request is sent, and the report says the
  NDL lock was held

### Requirement: Discovered volumes record their origin

When a run creates a 体現形 and its `pending` 個別資料 from a record, it SHALL
record, in the same transaction, discovery as the origin of both (spec
catalog/provenance), and for the 体現形 the run, the NDL record's identifier
(the OAI-PMH header identifier for a harvested record, the item's permanent link
for a search result) and the lane: the JPRO harvest, or the monthly search with
the discovery source searched. A record the database refuses, which goes to
review, SHALL leave no origin. Recording the origin SHALL NOT add an NDL
request.

#### Scenario: A harvested record becomes a candidate with its origin

- **WHEN** a harvested record is 巻次 8 of a followed series from its publisher,
  with an ISBN no 体現形 carries
- **THEN** the new 体現形 and `pending` 個別資料 have discovery as their origin,
  and the 体現形 names the run, the record's OAI-PMH identifier and the harvest

#### Scenario: A search result becomes a candidate with its origin

- **WHEN** a due search source returns a record that creates a volume
- **THEN** the new 体現形 names the run, the record's link and that source

#### Scenario: A refused creation leaves no origin

- **WHEN** the database refuses a matching record's volume
- **THEN** no 体現形, copy or origin is written, and the record goes to review

### Requirement: An unknown 出版者 on a followed series' record becomes a variant

When a record's title is a followed series' 著作 title followed only by a volume
number, and its 出版者 matches no name in the name view, the run SHALL record
the 出版者 as printed as an unlinked 出版社 variant unless the variant exists,
and SHALL suggest that series' 出版社 on it when the variant suggests none and
the record's title matches the series of exactly one 出版社. The run SHALL NOT
create a 出版社, a 巻, a 体現形 or a copy for the record, nor record its ISBN as
seen, so a later search can find it once the variant is linked. The report SHALL
list each variant the run recorded.

#### Scenario: An unknown 出版者 is recorded

- **WHEN** a followed series' latest 体現形 is of 出版社 105, and a record of
  its 巻次 8 prints the 出版者 「ＫＡＤＯＫＡＷＡ」, which no name in the view
  matches
- **THEN** an unlinked variant 「ＫＡＤＯＫＡＷＡ」 suggests 105, nothing else
  is created, the ISBN is not recorded as seen, and the report lists the variant

#### Scenario: Found again once linked

- **WHEN** the owner links that variant to 105, and the series' next search
  returns the same record
- **THEN** a 巻 8 with a `pending` copy is created, and the ISBN is recorded as
  seen
