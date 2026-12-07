# ADR-007: Serializable transactions by default

**Status:** Accepted **Date:** 2026-12-05 **Change:**
`adopt-ncr2018-collection-model`

**Amended 2026-12-06** by `deploy-supabase-euterpe`: Decision 4 (the live check,
issue #8) and Decision 5 (Studio and pg-meta, issue #9).

## Context

漫画女神's first consumer is a PWA with a single user, plus a discovery worker
and re-runnable loaders that write alongside it. Postgres defaults to READ
COMMITTED. During review of the collection model, two concurrent transactions
each passed a cross-table rule (a 体現形's シリーズ must belong to its
出版社) and together committed a state the rule forbids. A last-write-wins
outcome like that is not acceptable for a catalogue the owner relies on.

The owner's principle (2026-12-05): the database follows strict ACID semantics.
Throughput is not a concern for one user.

## Decision

1. Every role that writes runs at SERIALIZABLE by default:
   `ALTER ROLE … SET default_transaction_isolation = 'serializable'` for
   `postgres`, `authenticator`, `authenticated` and `discovery_worker`, set in a
   migration so every environment gets it. PostgREST runs each request as one
   transaction, so app writes are serializable without client changes.
2. Clients retry on SQLSTATE `40001` (serialization failure). PostgREST does not
   retry, so the PWA, the loaders and the discovery worker each retry a failed
   transaction a bounded number of times before reporting it.
3. The row locks the cross-table rule functions take on the 体現形, シリーズ
   and 結合商標 rows they read (`FOR SHARE`, `FOR NO KEY UPDATE`) stay as a
   second line of defence for sessions that run at a weaker level, such as an ad
   hoc psql session.

4. **Verified live (issue #8, 2026-12-06).** Signed in at `aal2`, the smoke test
   calls `transaction_isolation()` through PostgREST on euterpe and gets
   `serializable`: requests inherit the `authenticated` role's setting.
5. **Studio and pg-meta stay at SERIALIZABLE (issue #9).** They connect as
   `postgres` and do not retry on `40001`. They run on demand for one user, so a
   serialization failure there just means retrying the action by hand. No role
   is exempted.

## Alternatives considered

- **REPEATABLE READ.** In Postgres this is snapshot isolation. It still lets two
  transactions read the same old state and both commit (write skew), which is
  the failure observed.
- **Row locks alone, at READ COMMITTED.** They fix the races reviewers found,
  but every new cross-table rule needs its own locking analysis. SERIALIZABLE
  covers rules nobody has analysed yet.
- **Setting the level per database.** `ALTER DATABASE` names a database that
  differs between environments; role settings travel with the migrations.

## Consequences

- Conflicting writes fail with `40001` instead of silently interleaving, and
  clients must handle the retry.
- SERIALIZABLE takes predicate locks and can abort transactions that would have
  been fine; with one user this is rare and cheap.
- Tests check the role settings and reproduce a conflicting pair at
  SERIALIZABLE.
