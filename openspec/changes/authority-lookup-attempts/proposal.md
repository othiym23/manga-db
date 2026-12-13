# Proposal: authority-lookup-attempts

## Why

`load:authority` looks up NDL's 典拠ID for every 個人 without one, on every run,
asking NDL about every ISBN each person is credited on (#62). Under the paced
NDL client (at least 30 s between requests), a full pass takes about 18 hours.
The backfill in #75 therefore has to run in chunks, and today every chunk asks
again about every person an earlier chunk could not settle. NDL is shared and
rate-limited, so each repeated request also takes a slot from the nightly
discovery worker.

A second bug from #62 is in the same code. Suppose another writer sets the same
典拠ID between the run's "is this ID in use?" read and its UPDATE. The unique
constraint then raises 23505, which is not retried, and the run exits 1.

Found during implementation (Task 3): the decision runs SERIALIZABLE, so a real
race raises 40001, which `retry_serializable` reruns into the ordinary review
line. The 23505 branch only fires if `decide` was given a stale in-use set.

## What Changes

- **Remember each person's last lookup.** A new bookkeeping table records the
  last `load:authority` lookup for each 個人: when it ran, its outcome, and the
  ISBNs it covered. The outcome is one of: set, review, no ISBN to look up, or
  failed.
- **Skip people settled recently.** A run SHALL skip a 個人 whose last lookup is
  recent and didn't fail, unless the person has since been credited on a book
  with an ISBN the lookup didn't cover. "Recent" means under 30 days, matching
  the ISBN lookup's wait. A failed lookup is retried on the next run.
- **`--limit` counts lookups, not people.** Skipped people don't count, so each
  chunk does new work.
- **An option to ignore the history.** For example, after NDL's authority data
  improves, so that every 個人 without a 典拠ID is looked up again.
- **A 典拠ID taken mid-run becomes a review line.** The run reports "典拠ID
  already on another 個人", as `decide` already does when it sees the clash
  itself, and carries on instead of exiting.
- **Report the skips.** The summary line counts the people skipped as recently
  looked up.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ingestion/airtable-loaders`: the requirement "NDL authority lookup links
  典拠ID only on a sure match" gains the history, the wait, the new-book
  exception, `--limit` counting lookups, the option to ignore the history, and
  the race outcome.

## Impact

- **Code:** `scripts/load/authority.py` and `scripts/load/__main__.py`, which
  hold the run, the arguments and the summary.
- **Schema:** one new table, through a new migration with pgTAP tests and a
  regenerated `manga.sql`. It sits beside `isbn_lookup_attempt`: the owner may
  read it, only the loader writes it, and its foreign key to 個人 is RESTRICT.
- **Deployment:** `deploy:migrate` on euterpe. The worker image doesn't change
  (the worker doesn't run `load:authority`).
- **Operations:** the #75 backfill can then run in chunks with no repeated work.

## Relies on / affects

- **ADR-009 §6 (creator authority):** the rule that a 典拠ID is set only on a
  sure match is unchanged.
- **ADR-007:** SERIALIZABLE writes, retried on 40001.
- **ADR-001:** every foreign key is RESTRICT.
- **ADR-005:** migrations are the schema's source of truth.
- **ADR-008:** the table and column names are English, like
  `isbn_lookup_attempt`, so no new Japanese identifier is introduced.
- **`discovery-workers` (PR #79):** this change builds on its NDL client and the
  `isbn_lookup_attempt` pattern. It is branched from that change and will be
  rebased onto main after #79 merges.
- **`docs/domain/source-access.md`:** NDL's pacing and the shared limit.

## Non-goals

- Changing how a 典拠ID is matched, or what goes to review.
- Caching NDL's SRU replies per ISBN across runs (see design.md, alternatives).
- Running `load:authority` from the discovery worker or on a schedule.
- Setting 山田, Ｊ太's 典拠ID by hand (#64).
- Running the backfill itself (#75), which happens after this change is
  deployed.
