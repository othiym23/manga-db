# Design: authority-lookup-attempts

**Gate 1 approved 2026-12-13** by the owner, with all five recommendations
below. The full design is brainstormed for Gate 2.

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
  in between causes 23505. It isn't 40001, so `retry_serializable` doesn't catch
  it, and the run exits 1.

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

## To be designed after Gate 1

- **Storing the covered ISBNs.** A `text[]` with a CHECK against empty strings,
  or a child table.
- **How the skip query compares sets.**
- **Transactions.** Writing the attempt in the same transaction as the decision,
  so a crash can't record an attempt without its result.
- **Test layout:** the pgTAP file and the pytest fixtures.
