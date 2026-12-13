# Design: authority-lookup-attempts

**Gate 1 approved 2026-12-13** by the owner, with all five recommendations
below. **Gate 2 approved 2026-12-13.** The design follows the questions.

## Context

- **The current loop.** `scripts/load/authority.py` reads every 個人 with no
  典拠ID, in id order, and takes `--limit N` as the first N of them. For each,
  it asks NDL SRU about every ISBN of their books. Replies are cached for the
  run only.
  - Each person ends in one of four ways: a 典拠ID set (possibly with review
    lines), review, "no ISBN to look up", or failed.
  - Every outcome but "set" leaves the 典拠ID NULL. The person is therefore
    picked again on the next run, along with every ISBN.
- **The ISBN lookup's pattern** (`discovery-workers`, design D5).
  `isbn_lookup_attempt` keeps one row per 体現形: `attempted_at` and an outcome
  of set, review, no-match or failed. The scheduled lookup skips a row under 30
  days old unless it failed; a manual `load:isbn` tries everything.
- **The race.** `_decide_one` reads which candidate IDs are in use, then runs
  `UPDATE 個人 SET 典拠ID = …`. `個人.典拠ID` is unique, so a concurrent writer
  in between conflicts with that read. The decision runs SERIALIZABLE, so the
  other transaction's committed ID raises 40001 and `retry_serializable` reruns
  the decision, which then sees the ID in use and writes the ordinary "already
  on another 個人" review line. A 23505 can only reach the UPDATE if `decide`
  was handed a stale in-use set (found during Task 3; see D4).

## Questions for Gate 1

1. **Should the history apply by default?** Recommended: yes, with an option
   (`--all`) to ignore it. This is the reverse of `load:isbn`, where the manual
   command tries everything. But `load:authority` is run by hand in chunks
   (#75), and skipping is the point.
2. **What brings a person back early?** Recommended: a book with an ISBN the
   last lookup didn't cover. The covered ISBNs are stored with the attempt.
   Rejected alternatives:
   - **Count only:** a replaced ISBN would be missed.
   - **A content hash:** it says nothing about which ISBN is new.
3. **How long to wait?** Recommended: 30 days for every outcome but failed, the
   same as the ISBN lookup.
   - Rejected: never re-asking about a "review" person. NDL's authority records
     do change, and the owner may fix a name so it matches.
4. **What does the race produce?** Recommended: catch the unique violation on
   that UPDATE only, roll back, and list the person for review as "典拠ID … is
   already on another 個人". That is the same line `decide` writes when it sees
   the clash itself. Store the attempt as review.
   - Rejected: retrying the person. The ID is now really taken, so a retry ends
     in the same review line one request later.
5. **Where does the table live, and who can touch it?** Recommended:
   `public.authority_lookup_attempt`, beside `isbn_lookup_attempt`, with the
   same rules:
   - the owner (`authenticated`) may only read it;
   - the loader writes it as `postgres`;
   - `discovery_worker` has no grant;
   - its foreign key to 個人 is RESTRICT.

## Alternatives considered

- **Cache SRU replies per ISBN across runs.** One row per ISBN with NDL's reply
  would let people who share books (author and artist) share requests, too. It
  was rejected for now:
  - it stores NDL's XML in the database;
  - it needs its own expiry;
  - it doesn't remove the per-person re-decision that #62 is about. The
    per-person table solves #62. A reply cache could still be added later.
- **A `--since DATE` argument.** It is simpler, but the owner would have to
  track dates by hand between chunks, and a failed lookup would need its own
  rule.

## Design (Gate 2)

### D1. The table

`public.authority_lookup_attempt`, one row per 個人, in a new migration
`20261213000300_authority_lookup_attempts.sql`:

- `個人_id integer PRIMARY KEY REFERENCES 個人 (id) ON DELETE RESTRICT`.
- `attempted_at timestamptz NOT NULL`.
- `outcome text NOT NULL`, with a CHECK limiting it to `set`, `review`,
  `no-isbn` and `failed`.
- `isbns text[] NOT NULL DEFAULT '{}'`: the ISBNs the lookup covered, as stored
  on 体現形 (13 digits). A CHECK rules out NULL and empty elements
  (`array_position(isbns, NULL) IS NULL AND array_position(isbns, '') IS NULL`).
  A child table was rejected: the set is only ever read and written whole, and
  only to test containment, so a child table would add a join and a delete cycle
  for nothing.
- `created_at` and `modified_at`, with the project's `update_modified_at`
  trigger.
- `COMMENT ON TABLE`, with the RESTRICT note and the `FD:` line the harness
  requires (`FD: 個人_id -> attempted_at, outcome, isbns`), plus column
  comments, citing this design.
- **Grants**, as for `isbn_lookup_attempt`: REVOKE ALL from `anon` and
  `authenticated`, then GRANT SELECT to `authenticated`. `discovery_worker` gets
  nothing. The loader writes as `postgres`.

The table is named in English (ADR-008), like its sibling.

### D2. Which people a run looks up

The candidates are, as today, every 個人 with a NULL 典拠ID, in id order. For
each, the run first reads their ISBNs with the existing query. It then skips the
person when all of these hold, and `--all` was not given:

- an attempt row exists;
- its outcome is not `failed`;
- `attempted_at` is under 30 days old (`ndl.RETRY_AFTER`, imported: `ndl`
  doesn't import `authority`, so there is no cycle);
- every current ISBN is in the stored `isbns`.

So a new book brings the person back, and so does a "no ISBN" person who gains
an ISBN. A replaced ISBN counts as new. A removed ISBN does not bring anyone
back.

`--limit N` stops after N people have been looked up; skipped people don't
count. The ISBN read stays per person, so a skip costs one cheap query and no
request.

### D3. Writing the attempt

The attempt is written in the same transaction as the decision, so a crash can't
leave a decision without its attempt or an attempt without its decision. It is
an upsert on `個人_id` that replaces `attempted_at`, `outcome` and `isbns`.

| Outcome                                   | `outcome` | `isbns`                  | When written                   |
| ----------------------------------------- | --------- | ------------------------ | ------------------------------ |
| 典拠ID set (with or without review lines) | `set`     | all ISBNs looked up      | in `_decide_one`'s transaction |
| review (no ID set)                        | `review`  | all ISBNs looked up      | in `_decide_one`'s transaction |
| no ISBN to look up                        | `no-isbn` | `{}`                     | its own short transaction      |
| a request failed                          | `failed`  | the ISBNs read before it | its own short transaction      |
| the person is gone or got an ID meanwhile | none      | none                     | nothing is written             |

The no-isbn and failed paths don't re-check 典拠ID, so a person given an ID
mid-run can still get an attempt row there. That is harmless: they are no longer
a candidate.

When the client has given up, the run stops as today. The person whose request
failed is recorded as `failed`; the rest of the people are not touched.

### D4. The race

In `_decide_one` the UPDATE runs inside a savepoint (`with conn.transaction():`
nested in the SERIALIZABLE transaction). A `psycopg.errors.UniqueViolation`
rolls back to the savepoint. The person then gets the same line `decide` writes
for an ID it sees in use: "典拠ID … is already on another 個人", and outcome
`review`. Nothing is retried. A 40001 still goes to `retry_serializable`, as
today.

Task 3's tests showed which path a real race takes. Because `_decide_one` runs
SERIALIZABLE, an ID committed by another transaction raises 40001;
`retry_serializable` reruns the decision, which now sees the ID in use and
writes the ordinary review line (`test_id_taken_meanwhile_goes_to_review` hits
40001). The savepoint's 23505 branch is therefore defensive: it fires only when
`decide` was given a stale in-use set
(`test_unique_violation_on_set_goes_to_review`).

### D5. The command line and the summary

- `load:authority --all` looks up every candidate, whatever their history. The
  attempts are still written.
- The summary becomes
  `authority: N set, M for review, K skipped (looked up recently)`.
- Skipped people get no report line: listing them would repeat the last review's
  lines on every run.
- `scripts/load/__main__.py`'s usage text gains `[--all]`.

### D6. Tests

- **pgTAP, a new `supabase/tests/190_authority_lookup_attempts.test.sql`:**
  - the table, its columns and both CHECKs;
  - RESTRICT on the foreign key;
  - `authenticated` may read but not write;
  - `discovery_worker` has no privilege;
  - `anon` has none. The schema-wide harness (000) covers names, `FD:` lines and
    RESTRICT.
- **pytest, in `tests/load/test_authority.py`:** one test per new scenario,
  using the file's existing `migrated_db` fixture and fake client. The fake
  client counts requests, so "no request" can be asserted. The race test commits
  a 典拠ID from a second connection between the in-use read and the UPDATE, by
  wrapping `decide` so it writes before returning.

### D7. Deployment and the backfill

- `deploy:migrate` on euterpe, over the tunnel. The worker isn't touched.
- The #75 backfill then runs from the Mac in chunks, `--limit` sized to finish
  well before the worker's 10:30 PST run. A chunk of about 40 people takes
  roughly an hour, judging by the average of a few ISBNs per person at 30 s per
  request.

## Risks / trade-offs

- **A review stays quiet for 30 days.** If the owner fixes a 個人's name so it
  now matches NDL, the next run won't notice for up to 30 days. Mitigation:
  `--all`, or a later run after the wait.
- **A removed ISBN never triggers a lookup.** That is deliberate: the remaining
  books were already looked up.
- **`isbns` holds the 13-digit form.** The 体現形 normalizer guarantees it, so
  containment is exact.
