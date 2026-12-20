# Design: release-pending-copies

**Gate 1 approved 2026-12-19** (comment on #282, Option B). This is the Gate 2
design (docs/workflow.md step 2), written 2026-12-19 on `main` at `cb48ce0`
(after #306 receipt-details, #308 and #313). Inputs: `proposal.md` and its Gate
1 answers, the spec deltas in this folder, issues #282, #17, #310 and #178,
ADR-003 (§8), ADR-006, ADR-007 and ADR-012, `scripts/discover/__main__.py`,
`runner.py` and `create.py`, `scripts/load/volumes.py` (the hand-over),
`scripts/load/report.py`, the migrations `20261206000600_discovery.sql`,
`20261213000100_discovery_workers.sql`, `20261219000100_origins.sql` and
`20261219000300_purchase_views.sql`, `app/triage/triage.js`,
`tests/discover/test_runner.py` and
`supabase/tests/180_discovery_workers.test.sql`.

Each decision says who made it:

- **owner, 2026-12-19:** answered at Gate 1;
- **design call:** made while writing this design, not yet seen by the owner.
  The real choices among them are numbered under "Design calls" at the end.

## Owner decisions carried in (owner, 2026-12-19)

- Keep `pending` ("discovered, not yet decided"); the worker's daily run moves
  released discovered copies on: "As long as that's handled by the system, I'm
  fine with this."
- The status at release: `want` when the nearest earlier 巻 of the same 表現形
  and edition run has a copy that is owned or on its way (`want`, `in cart`,
  `proxy request`, `ordered`), else `queued`.
- Only discovered copies with a full release date. The Airtable 保留 copies are
  left to the one-off clean-up #310.
- A moved copy, then bought, reads `on_list`.
- The first run moves the whole backlog, after a read-only count the owner runs
  in Studio before the deploy; "running SQL in Studio is only a bridge strategy
  until we get the whole app built out."
- "Released" is the run's date in Japan.

## Today (file:line)

- **Discovery's copies.** `create_volume` inserts the 巻, 体現形 (release date
  only from a full `dcterms:issued`, `scripts/discover/create.py:16-19`) and a
  `pending` 個別資料, with `release_origin` and `item_origin` `discovery`
  (`:59-90`).
- **The worker's role on 個別資料:** an INSERT policy for `pending` only, a
  SELECT policy, no UPDATE (`manga.sql:13008`, `:13036`; migration
  `20261206000600_discovery.sql:130-145`).
- **Origins** (`20261219000100_origins.sql`): `item_origin.source` is
  `discovery` for a copy discovery made since origins began, and for older ones
  the backfill could date to their 体現形's first sighting (`:652-685`). A copy
  it could not date has no origin row. Nothing rewrites an origin when the
  loaders take a copy over.
- **The loaders' hand-over** (`scripts/load/volumes.py:1114-1139`): an Airtable
  record takes over a discovered, unloaded `pending` copy; the copy enters the
  load ledger with the record's status (保留 stays `pending`), and its origin
  stays `discovery`.
- **Triage's set** `discovery_candidates`: `pending` copies whose 体現形 is not
  in the load ledger (`20261213000100_discovery_workers.sql:188-232`). The
  triage page writes a status only while the copy is still `pending`
  (`app/triage/triage.js:292-301`); zero rows back reads as "already handled"
  (`:339`).
- **The daily run** (`scripts/discover/__main__.py:150-167`) takes its first
  turn at the NDL lock before any phase; if the turn does not come within
  `WAIT`, it reports `ndl-lock-held` and runs no phase at all (`:158-165`;
  `runner.stopped`, `runner.py:55-87`). The phases (`runner.run`, `:28-52`) are
  one database-only step (`search.ensure_sources`) and three NDL lanes.
- **Purchase facts:** a line's listing is `not_on_list` only when its copy was
  `pending` before the purchase (`20261219000300_purchase_views.sql:146-163`),
  so a moved `want` copy is `on_list` with no change.

## Decisions

### D1. "Discovered": origin `discovery`, and not taken over by the load (design call 1)

The run touches a `pending` copy only when:

- its `item_origin.source` is `discovery`; and
- neither it nor its 体現形 has a source in the load ledger
  (`ingest.load_source`, `target_table` `個別資料` or `体現形`).

Why both:

- **The origin says discovery made it** (receipt-details D22). Triage's own
  test, `NOT is_loaded_manifestation`, also takes a `pending` copy someone made
  by hand, or one with no origin, which are not the worker's to decide.
- **The ledger says no Airtable record has taken it over.** The hand-over leaves
  the origin as `discovery` (`volumes.py:1114-1139`), so origin alone would move
  a 保留 copy the owner made in Airtable: exactly what Gate 1 question 3 leaves
  alone. The copy-level check matters because a record can take over a pending
  copy on a 体現形 it did not itself adopt (`_report_copy_taken`,
  `volumes.py:1174-1191`), so the 体現形 check alone could miss it.
- **What falls out:** a pre-origins discovered copy the backfill could not date
  has no origin and stays `pending`, on the triage page as today. The pre-deploy
  count (D7) lists how many, so the owner knows before the first run.

The function is SECURITY DEFINER with `ingest` on its search path, as
`is_loaded_manifestation` is (`20261213000100_discovery_workers.sql:188-203`),
so the worker role gains no grant on `ingest`.

### D2. The rule, per copy, in 巻次 order (owner, 2026-12-19; order: design call 3)

For each copy the run moves, the nearest earlier 巻 is the 巻 of the same
`表現形_id` and `edition_type` with the greatest 巻次 below this one's,
by 巻次's `natural_sort` collation (`manga.sql:4185`), so `25.2` comes before
`25.10`. The copy becomes `want` when any copy of any 体現形 of that 巻 is
`is_owned`, `want`, `in cart`, `proxy request` or `ordered`; else `queued`, as
it does when there is no earlier 巻 or that 巻 has no copy.

- **The copies are taken in order** of 表現形, edition run and 巻次, and each is
  updated before the next is judged. So when 巻 7 is owned and 巻 8 and 巻 9 are
  both released and `pending`, 巻 8 becomes `want` and 巻 9, judging 巻 8 as it
  now is, becomes `want` too. Judged all at once, 巻 9 would see 巻 8 still
  `pending` and be `queued`. The delta gains this sentence and a scenario (D10).
- **`duplicate` and `damaged` are not owned** (`is_owned`,
  `manga.sql:1463-1467`, is `purchased`, `shelved`, `boxed`, `stored`,
  `superseded`): a `duplicate` copy sits beside an owned one anyway.
- **"Released"** is `release_date <= (now() AT TIME ZONE 'Asia/Tokyo')::date`,
  computed inside the function from the database's clock, whatever the worker
  container's `TZ`.

### D3. One SECURITY DEFINER function, no argument (owner, 2026-12-19; shape: design call)

```sql
CREATE FUNCTION release_pending_copies()
RETURNS TABLE (
    個別資料_id integer,
    著作の優先タイトル text,
    巻次 text,
    release_date date,
    status item_status
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, ingest, pg_temp
```

- **A loop over the copies D1 selects,** `ORDER BY` 表現形, edition run, 巻次
  and copy id, `FOR UPDATE OF` the copy; for each, the D2 query, one `UPDATE`,
  one `RETURN NEXT`. Owned by `postgres`; EXECUTE revoked from PUBLIC, `anon`,
  `authenticated` and `service_role`, granted to `discovery_worker`, as
  `apply_add` is. The worker's RLS policies and grants on 個別資料 are
  unchanged: a direct UPDATE by the worker is still refused (spec scenario "The
  worker cannot set a copy's status directly").
- **No date argument.** A caller-supplied "as of" date would let the worker move
  a copy whose release is next week (scenario "The worker cannot move an
  unreleased copy"). Tests set release dates relative to the database's date in
  Japan instead.
- **The 著作 title** is `著作.title`, as `discovery_candidates` reads it under
  the name `著作の優先タイトル`, so the report and the triage page name a volume
  the same way.
- **Concurrent triage.** The owner's triage write is a compare-and-set on
  `pending` (`triage.js:292-301`). If it commits first, the function's row lock
  waits and, at SERIALIZABLE, fails with 40001; the worker retries (ADR-007),
  and the retry no longer sees the copy as `pending`. If the function commits
  first, the triage write changes no row and the card reads 「対応済み」, as it
  does today for any copy changed elsewhere.
- **Rejected:** a plain `UPDATE … FROM` judged all at once (D2's chain); a
  column grant and RLS UPDATE policy for the worker (a policy can check the new
  status, but not "released" or "nearest earlier 巻", so the rule would live in
  Python); a view plus a Python loop (the same).

### D4. Where it runs: after the NDL phases, whatever they did (design call)

`scripts/discover/__main__.py`, inside `with conn, lock_conn:`, after the
`with locks.ending_run(client):` block (`:158-167`), so after the run's last
turn is released and whether the first turn came or not:

```python
with locks.ending_run(client):
    try:
        client.gate.take(client)
    except (locks.LockWaitExpired, locks.NdlWaitTooLong) as stop:
        client.stopped = stop
        runner.stopped(client, rep, first=True)
    else:
        runner.run(conn, client, rep)
release.run(conn, rep)  # no NDL, no lock held (ADR-012 untouched)
```

- **After, not before,** so a volume the same run discovered with a release date
  already past moves in this run rather than tomorrow's (but see design call 2).
- **Not inside `runner.run`:** that function is the NDL run, entered only with a
  turn; the release step is the database's.
- **The other database-only phase** (`search.ensure_sources`, adding missing
  search sources) stays inside `runner.run`, skipped with the first turn: it
  only prepares searches, which need NDL. Only the release step has an effect of
  its own.
- **A database failure in the NDL phases** (a `psycopg.Error`) still ends the
  run with status 1 before the release step, as today; the spec's "even when the
  run gets no turn or NDL does not answer" is about NDL, which never raises.
- **The module docstring** (`:17-23`, "a first turn not obtained skips the run")
  is corrected to say the release step still runs.

### D5. `scripts/discover/release.py` and the report (design call)

A small module: `run(conn, report)` calls
`SELECT * FROM release_pending_copies()` under `db.retry_serializable`
(ADR-007), commits, and adds one report line per copy:

| Field          | Value                                             |
| -------------- | ------------------------------------------------- |
| `kind`         | new `Kind.PENDING_RELEASED`, `"pending-released"` |
| `source_table` | `discover` (`runner.SOURCE`)                      |
| `record_id`    | the 個別資料 id                                   |
| `target`       | `<著作の優先タイトル> <巻次>`                     |
| `detail`       | `released <YYYY-MM-DD>: pending -> want`          |

It prints `release: N moved (W want, Q queued)` to stdout, so the worker's log
shows the step ran even when nothing moved. Nothing is written when nothing
moved: a run's report keeps its present shape on ordinary days.
`Kind.PENDING_RELEASED` is not in `report.FAILING`.

### D6. ADR-003 §8 amendment (proposed text)

Added under §8 by the implementation PR, with a line in the header's amendment
list:

> **Amended 2026-12-NN** (owner, at the `release-pending-copies` Gate 1,
> 2026-12-19): discovery still enters a copy only as `pending`, and the worker's
> role still cannot set a copy's status itself. `pending` means "discovered, not
> yet decided". Once a volume is released, that is once its 体現形's release
> date is on or before the day's date in Japan, the worker's daily run decides
> for the owner, by the owner's rule: a discovered `pending` copy that no
> Airtable record has taken over becomes `want` when the nearest earlier 巻 of
> its edition run has a copy owned or on its way, and `queued` otherwise. It
> does so through one SECURITY DEFINER function, and needs no NDL request.
> Copies loaded from Airtable as 保留, and discovered copies with no full
> release date, stay `pending` until the owner decides.

The Status line keeps "Accepted (in progress)". No new ADR: the decision is a
narrowing of §8, not a new pattern.

### D7. The pre-deploy count (owner, 2026-12-19; a bridge, by the owner's caveat)

Read-only, run once in Studio before `deploy:migrate` (Studio connects as
`postgres`, which can read `ingest`). It uses no function this change adds, so
it runs on today's schema:

```sql
WITH today AS (SELECT (now() AT TIME ZONE 'Asia/Tokyo')::date AS d),
p AS (
    SELECT
        c.id,
        t.release_date,
        k.表現形_id,
        k.edition_type,
        k.巻次,
        o.source,
        EXISTS (
            SELECT 1 FROM ingest.load_source AS l
            WHERE
                (l.target_table = '個別資料' AND l.target_key = jsonb_build_object('id', c.id))
                OR (l.target_table = '体現形' AND l.target_key = jsonb_build_object('id', t.id))
        ) AS loaded
    FROM 個別資料 AS c
    INNER JOIN 体現形 AS t ON c.体現形_id = t.id
    INNER JOIN 巻 AS k ON t.巻_id = k.id
    LEFT JOIN item_origin AS o ON c.id = o.個別資料_id
    WHERE c.status = 'pending'
)
SELECT
    CASE
        WHEN p.loaded THEN 'stays: loaded from Airtable'
        WHEN p.source IS DISTINCT FROM 'discovery'
            THEN 'stays: origin ' || coalesce(p.source::text, 'none')
        WHEN p.release_date IS NULL THEN 'stays: no release date'
        WHEN p.release_date > (SELECT d FROM today) THEN 'stays: not yet released'
        WHEN EXISTS (
            SELECT 1
            FROM 個別資料 AS c2
            INNER JOIN 体現形 AS t2 ON c2.体現形_id = t2.id
            WHERE
                t2.巻_id = (
                    SELECT k2.id FROM 巻 AS k2
                    WHERE
                        k2.表現形_id = p.表現形_id
                        AND k2.edition_type = p.edition_type
                        AND k2.巻次 < p.巻次
                    ORDER BY k2.巻次 DESC
                    LIMIT 1
                )
                AND (is_owned(c2.status) OR c2.status IN ('want', 'in cart', 'proxy request', 'ordered'))
        ) THEN 'moves: want'
        ELSE 'moves: queued'
    END AS outcome,
    count(*) AS copies
FROM p
GROUP BY 1
ORDER BY 1;
```

- **The "moves" total is exact; the want/queued split is a floor for `want`:**
  it judges every copy at once, so a chain of released volumes (D2) counts some
  as `queued` that the run will make `want`.
- **The "stays: origin none" line** is the number of pre-origins discovered
  copies D1 leaves on the triage page.
- It goes in the change issue's "Before this closes" OWNER line (already there)
  with this design's link, not in `deploy/README.md`: it is run once.

### D8. No in-app view of what moved (design call 4)

The moved copies appear on the shop app's lists in their new status (買いたい
or 購入保留中) and leave the triage page; the run's report lists each one.
Nothing new is built to show "moved at release" in the app. Proposal "Relies on"
already ruled out a per-copy move record (ADR-006: no new table).

### D9. Tests (each carries its weight)

- **pgTAP, new `supabase/tests/360_release_pending.test.sql`:** one world, one
  表現形 with a 単行本 run of 巻 1, 7, 8, 9, 10, 11 and a second 表現形, built
  once and judged by one call to `release_pending_copies()` as
  `discovery_worker`: owned 7, released discovered `pending` 8 and 9 (the
  chain), released 1 with nothing before it, tomorrow's 10, undated 11, a loaded
  `pending` copy and a taken-over one (copy in the ledger, 体現形 not), a
  discovered copy the owner set to `research`, and in the second 表現形 a
  released copy whose earlier 巻 is only `queued`. The returned rows and each
  copy's status are the assertions. Grants beside it: the worker's direct UPDATE
  refused (42501), `authenticated` refused EXECUTE.
- **pgTAP, `350_purchase_facts.test.sql`:** its world gains one released
  discovered `pending` copy, moved by the function, then bought through
  `record_purchase`: listing `on_list`. One assertion, in a world that already
  buys copies.
- **Python, `tests/discover/test_runner.py`:**
  - `test_turn_waits_expire` part (1), the lock held from the start: the seed
    gains a released discovered `pending` copy; the report's kinds become
    `["ndl-lock-held", "pending-released"]`, `session.urls` stays empty, and the
    copy is `want` or `queued` in the database.
  - `test_report_lists_checked_failed_created`: the run's report includes a
    `pending-released` line for a seeded copy, with its target and detail.
- **Not added:** a unit test of `release.py` alone (two lines of SQL and a loop
  over its rows, covered by the runner tests), or a second chain test.

### D10. Spec deltas edited by this design

- **`ingestion/discovery`, "Released pending copies move on":**
  - "A discovered copy is one discovery created" becomes "one discovery created
    and that no Airtable record has since taken over" (D1). The hand-over keeps
    a copy's discovery origin, so "created" alone would include the owner's
    保留 copies that Gate 1 question 3 leaves alone.
  - Added: "An earlier 巻 whose copy the same run moved counts with its new
    status", and the scenario "Consecutive released volumes" (巻 7 shelved, 巻 8
    and 巻 9 released and `pending`: both `want`) (D2).
- **`platform/deployment`:** unchanged.
- **Not edited:** `proposal.md` (the Gate 1 record).

### D11. Order with other changes

- **receipt-details:** either order (proposal); this change reads its origins
  and purchase facts and changes neither.
- **settle-kept-adds:** no shared file but `scripts/discover/` (`adds.py` there,
  `__main__.py` and `release.py` here); no conflict expected.

### D12. Deploy

1. Owner, before the deploy: the D7 count in Studio, read-only.
2. `deploy:migrate` (dry run, then apply, over `deploy:tunnel`), `deploy:sync`,
   the worker rebuilt and restarted (`deploy/README.md` step 12).
3. The next daily run (03:30 JST) moves the backlog. Its report CSV and the
   worker log's `release: N moved` line are the check; the moved copies are on
   the shop lists and gone from the triage page.

All three are already lines in #282's "Before this closes".

## Open findings on files this change touches

Searched with
`gh issue list -R othiym23/manga-db --state open --search '"<name>" in:title,body'`
for `__main__.py`, `runner.py`, `scripts/discover`, `pending`,
`discovery_candidates`, `180_discovery_workers`, `test_runner`, `ADR-003`,
`release_date` and `report.py` (2026-12-19):

- **#282, #17:** this change; #17 closes with it.
- **#310** (the one-off clean-up of Airtable 保留 copies): left open, by Gate 1.
- **#178** (how a pending discovered copy gets purchase or details rows): left
  open. The release step only changes a status; it adds no rows and does not
  touch the paths #178 asks about.
- **#82** (progress logging for long-running processes): left open. D5 adds one
  log line; the logging scheme is #82's.
- **#254, #292** (add tick, add matching) and **#311** (同人誌 loads, which
  names `scripts/load/__main__.py`, not this one): not in files this change
  edits.
- **#68** (row-level security): left open; this change keeps the worker's
  policies as they are and adds a function.
- **#188, #189, #270** (triage page features): not touched; the triage page is
  unchanged.

## Risks

- **JPRO's `issued` may not be the on-sale date** (discovery-workers design D3,
  unverified). A copy may move a few days before or after the book is in shops.
  Moving early puts a `want` on the list before it can be bought; the owner sees
  the release date on the card.
- **Newly discovered, already released volumes skip triage** (design call 2):
  the backlog and the search lane's older finds go straight to the lists.
- **The first run moves the whole backlog at once,** unseen until the report is
  read. The D7 count says how many beforehand.
- **A 巻次 that sorts oddly** (`上`/`下`, `特装版` as a 巻次) may find a
  surprising "nearest earlier 巻". The worst case is `queued` instead of `want`,
  which the owner can change on the card.

## Size

By the real work:

| Part                                                                 | Estimate   |
| -------------------------------------------------------------------- | ---------- |
| Migration: the function, grants, comment; `manga.sql`                | 1 h        |
| pgTAP: `360_release_pending` world and assertions, one in `350`      | 1.5 h      |
| `release.py`, `__main__.py`, `Kind`, docstring; the two runner tests | 1 h        |
| ADR-003 amendment                                                    | 0.25 h     |
| **Total**                                                            | **3.75 h** |

## Scenario → test plan

| Delta, scenario                                                                                                                                                           | Test                                                                     |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| discovery: A released volume of a series being bought becomes wanted                                                                                                      | 360: 巻 8 (巻 7 `shelved`) → `want`, returned                            |
| discovery: A released volume of a series bought later is queued                                                                                                           | 360: second 表現形, earlier 巻 only `queued`, released today → `queued`  |
| discovery: Consecutive released volumes (D10)                                                                                                                             | 360: 巻 9 after 巻 8 → `want`                                            |
| discovery: A moved copy, bought, was on the list                                                                                                                          | 350: moved, then `record_purchase` → `on_list`                           |
| discovery: A first volume is queued                                                                                                                                       | 360: 巻 1 → `queued`                                                     |
| discovery: An unreleased volume stays pending                                                                                                                             | 360: 巻 10 (tomorrow in Japan) still `pending`, not returned             |
| discovery: A volume without a release date stays pending                                                                                                                  | 360: 巻 11 still `pending`                                               |
| discovery: A loaded pending copy is left alone                                                                                                                            | 360: the loaded copy and the taken-over copy still `pending`             |
| discovery: The owner's decision stands                                                                                                                                    | 360: the `research` copy still `research`                                |
| discovery: Released copies move without NDL                                                                                                                               | `test_turn_waits_expire` part (1)                                        |
| deployment: The worker cannot want on the owner's behalf, cannot add a publisher page source, cannot edit other columns, can fill an ISBN, cannot change or clear an ISBN | existing (180)                                                           |
| deployment: The worker cannot set a copy's status directly                                                                                                                | 360: `UPDATE 個別資料 SET status = 'want'` as `discovery_worker` → 42501 |
| deployment: The worker cannot move an unreleased copy                                                                                                                     | 360: the same call as `discovery_worker`; 巻 10 still `pending`          |

The plan gives each row its assertion name.

## Design calls

Made while writing this design; the owner has seen none of them. Each has a
recommendation.

1. **Which `pending` copies count as "discovered".** The run must leave your
   Airtable 保留 copies alone. When the loader matches an Airtable record to a
   copy discovery made, the copy keeps its "made by discovery" label, so that
   label alone would move your 保留 copies.
   - (a) Made by discovery, and not matched to any Airtable record since.
     **Recommended:** exactly the copies discovery made that you have not
     claimed. Older discovered copies with no "made by" label (made before that
     label existed) stay on the triage page; the pre-deploy count shows how
     many.
   - (b) The triage page's own test: everything on the triage page. Also takes
     any `pending` copy made by hand.
   - (c) Made by discovery only: would move 保留 copies matched to discovered
     ones.

2. **Volumes found already released.** The JPRO harvest mostly finds books
   before release, but the monthly search and the first run's backlog find books
   already out. Under the Gate 1 rule these go straight to 買いたい or
   購入保留中 and never appear on the triage page.
   - (a) Move them at once, as Gate 1 reads. **Recommended:** "handled by the
     system"; each lands as 購入保留中 unless you are buying the series, and you
     can change it on the card.
   - (b) Give every discovered copy a week on the triage page first, then move
     it if still undecided. Changes the spec; you see every new find once.

3. **Two or more released volumes in a row** (you own 巻 7; 巻 8 and 巻 9 both
   came out while you were away).
   - (a) Judge them in order: 巻 8 becomes 買いたい, so 巻 9 does too.
     **Recommended:** what "you're buying this series" means; the spec gains
     that sentence and a scenario.
   - (b) Judge each against the list as it was before the run: 巻 9 sees 巻 8
     still undecided and becomes 購入保留中.

4. **Seeing what moved.** Moved copies show up on the shop lists in their new
   status and leave the triage page; each run's report lists them, and the
   worker log says how many.
   - (a) No new screen. **Recommended:** nothing needs you; the lists are where
     you act.
   - (b) A 「発売で移動」 note on moved cards for a week: needs a record of each
     move, which Gate 1 left out (a new table).

## Owner's answers to the design calls (2026-12-19)

1. "Discovered" = made by discovery and not taken over by an Airtable record
   since: accepted.
2. Volumes found already released move at once: accepted.
3. Consecutive released volumes judged in order: accepted (the delta's chain
   sentence and scenario stand).
4. No new screen: accepted.
