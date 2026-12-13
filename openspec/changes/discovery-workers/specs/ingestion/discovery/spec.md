# Spec Delta: ingestion/discovery

## Purpose

Finds new volumes of followed series and adds them as candidates for the owner
to triage, and keeps volumes' ISBNs filled from NDL. Background on the sources
is in `docs/domain/bibliographic-data.md` and `docs/domain/source-access.md`.

## ADDED Requirements

### Requirement: Due sources are checked and new volumes enter as pending

A discovery run SHALL check each due discovery source, oldest check first. It
SHALL collect the ISBNs the source lists. For each ISBN that is neither recorded
as seen for that source kind nor on any 体現形, it SHALL look the ISBN up by
ISBN. On a sure lookup it SHALL create, on the source's 表現形, a 巻, a 体現形
carrying that ISBN, and a 個別資料 with status `pending`, and record the ISBN as
seen. After checking a source it SHALL set the source's last-checked time.

#### Scenario: A new volume on a series page becomes a candidate

- **WHEN** a due series page lists an ISBN that no 体現形 carries and that is
  not recorded as seen, and the lookup finds its title and 巻次
- **THEN** a 巻, a 体現形 with that ISBN and a `pending` 個別資料 exist on the
  source's 表現形, and the ISBN is recorded as seen

#### Scenario: A known volume adds nothing

- **WHEN** a due series page lists an ISBN that a 体現形 already carries
- **THEN** nothing is created, the ISBN is recorded as seen, and the source's
  last-checked time is updated

#### Scenario: A seen ISBN is not looked up again

- **WHEN** a due series page lists an ISBN already recorded as seen for that
  source kind
- **THEN** no lookup is made for it and nothing is created

#### Scenario: Completed series are not checked

- **WHEN** a discovery source belongs to a 著作 whose 連載状況 is 完結
- **THEN** the run does not fetch it

### Requirement: Uncertain volumes go to review, not into the catalog

When the lookup for a new ISBN fails, finds nothing, or cannot tell its 巻次,
the run SHALL create nothing for it, SHALL NOT record it as seen, and SHALL list
it for review with the source and what was found, so that a later run tries it
again.

#### Scenario: An ISBN with no lookup result is retried later

- **WHEN** a new ISBN on a due series page has no record in any lookup source
- **THEN** nothing is created, the ISBN is not recorded as seen, and the run's
  review list names the ISBN and its source

### Requirement: A source that needs the Japanese exit is never fetched from elsewhere

A source marked as needing the Japanese exit SHALL be fetched only through a
Japanese exit. While none is configured, the run SHALL skip the source, report
it, and leave its last-checked time unchanged.

#### Scenario: A geoblocked source is skipped

- **WHEN** a due source needs the Japanese exit and no Japanese exit is
  configured
- **THEN** no request is made to its host, it is reported as skipped, and its
  last-checked time is unchanged

### Requirement: One failing source does not stop a run

A source whose fetch fails, is refused, or yields no ISBN SHALL be reported with
the reason, and the run SHALL go on to the next source. Its last-checked time
SHALL be set only when the fetch succeeded.

#### Scenario: A refused page is reported and the run continues

- **WHEN** one due source answers HTTP 403 and the next answers with a page
  listing a new ISBN
- **THEN** the first is reported as refused with its last-checked time
  unchanged, and the second's new volume is created

### Requirement: Requests are paced and identified

Requests to any one host SHALL be made one at a time, at least 2 seconds apart,
with the project's User-Agent, and SHALL back off on HTTP 429 or a server error
before giving up on that request.

#### Scenario: Two sources on one host are paced

- **WHEN** two due sources are on the same host
- **THEN** the second request starts at least 2 seconds after the first ends

### Requirement: Missing ISBNs are looked up on a schedule

Each scheduled run SHALL, after discovery, look up NDL ISBNs for 体現形 that
have none, `want` and `queued` first, under the same rules as the loaders' NDL
ISBN lookup: an ISBN is set only on a sure match and is never replaced.

#### Scenario: A volume without an ISBN gains one on a sure match

- **WHEN** a `want` 体現形 has no ISBN and NDL returns exactly one matching
  record with an ISBN that no other 体現形 carries
- **THEN** after the scheduled run the 体現形 carries that ISBN

### Requirement: Each run writes a report

Each run SHALL write a report listing the sources checked, skipped and failed,
the volumes created, and the ISBNs listed for review. The report SHALL be
written whether or not the run succeeded.

#### Scenario: A run with a failure still reports

- **WHEN** a run checks three sources and one fails
- **THEN** its report lists the two checked, the one failed with its reason, and
  any volumes created
