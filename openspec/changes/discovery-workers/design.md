# Design: discovery-workers

Pre-design for Gate 1. The full design is brainstormed after Gate 1 from the
answers below.

## Context

See proposal.md, Why. What exists on main and on euterpe (2026-12-12):

- **Schema.** `discovery_source` (表現形, kind, locator, enabled,
  `needs_jp_egress`, `last_checked_at`), `seen_identifier` (kind, identifier,
  unique), the view `due_discovery_source` (enabled sources on a 著作 that is
  neither 完結 nor 打ち切り, oldest check first), and `discovery_worker`: a
  NOLOGIN role in the migration, given a password in deploy step 5. It can
  insert 巻, 体現形 and 個別資料, the last only as `pending` (RLS policy
  `discovery_inserts_pending`), and update `discovery_source.last_checked_at`.
  The kinds are `publisher_series_page`, `ndl_search` and `openbd`.
- **Data on euterpe.** 466 `publisher_series_page` sources, 3 of them needing
  the Japanese exit (`s-manga.net`); 188 due. Of the 282 Japanese 表現形 on
  a 連載中
  著作, 94 have no source. The hosts with the most sources: kadokawa.co.jp (74),
  data.ichijinsha.co.jp (42), houbunsha.co.jp (35), shogakukan.co.jp (29),
  kodansha.co.jp (29), shueisha.co.jp (27), galetteweb.com (21); about 40 hosts
  in all.
- **Code to reuse.** `scripts/load/ndl.py` has the NDL client (paced, with
  backoff) and `run`, the `load:isbn` lookup. `scripts/load/isbn.py` validates
  and normalizes ISBNs. `scripts/load/db.py` retries serializable transactions.
- **openBD.** v1 was announced as discontinued in 2023, but answered for 19 of
  22 manga ISBNs on 2026-12-04 (`docs/domain/bibliographic-data.md`). It can go
  away without notice, so it can only be an extra lookup, never the only one.
- **NDL lag.** NDL records books once they are deposited, so it finds volumes
  that are already out, not announced ones. Publisher pages and 楽天ブックス
  list forthcoming volumes.

## Gate 1 (approved by the owner, 2026-12-12)

All five recommendations below were accepted as written: generic ISBN harvest
from series pages plus an NDL search source (楽天ブックス optional), gluetun
deferred, a daily `worker` service on euterpe at 05:30, discovered volumes
copying 出版社, シリーズ and credits from the series' latest volume, and UPDATE
on `体現形.isbn` as the one new grant.

## Questions for Gate 1 (as asked)

1. **Sources for this change.** Recommended: (a) the seeded publisher series
   pages, read generically by collecting every valid 978-4 ISBN-13 in the HTML,
   then looked up by ISBN; (b) an `ndl_search` source per due 表現形 by series
   title and publisher, which also covers the 94 with no series page. Optional:
   (c) 楽天ブックス書籍検索API, for forthcoming volumes. It needs an
   `applicationId` that you would register. Its reachability from the US is
   unverified.

   _Unverified, to check during design:_ how many of the top hosts' series pages
   list ISBNs in their HTML. A host whose pages carry none needs a parser, which
   would be a later change.

2. **The Japanese exit.** Recommended: defer gluetun. The 3 `s-manga.net`
   sources are skipped and reported, never fetched from the US. That amends the
   ADR-003 roadmap (gluetun moves out of step 4) and needs no VPN credentials
   now. The alternative is to build gluetun with Mullvad and/or ExpressVPN in
   this change, which also needs root steps on euterpe and your VPN credentials.
3. **Where it runs.** Recommended: a `worker` service in the euterpe compose
   stack, run daily at 05:30 (after the 04:00 backup, off the hour), connecting
   as `discovery_worker` over the stack's internal network. Reports go to a host
   folder you can read. The alternative is launchd on the Mac over the tunnel,
   which only runs while the Mac is awake and on the tailnet, not during the
   trip.
4. **What a discovered volume carries.** Recommended: the 体現形 gets title,
   ISBN, publication date and edition type 単行本, with
   the 出版社 and シリーズ taken from the 表現形's most recent 体現形.
   The 巻 gets the 巻次 from the lookup. Credits are copied from the 表現形's
   previous 巻. A new volume with no earlier
   体現形 to copy from goes to review.
5. **ISBN lookup permissions.** Recommended: grant `discovery_worker` UPDATE on
   `体現形.isbn` only, so the scheduled ISBN lookup does not run as `postgres`.
   This is the one schema change.

## To be designed after Gate 1

- How the 巻次 is read from a lookup result (NDL's 巻次 field, or the title
  after the series title, as `ndl.volume_of` does now).
- Whether discovery reuses `ndl.Client` as is or gets a per-host pacer for
  publisher sites.
- The report format and folder, consistent with `data/review/`.
- The compose service: image, schedule mechanism (a loop with sleep, or
  supercronic), secrets via the stack's `.env`.
