# 漫画女神

A manga collection manager, moving from Airtable to a self-hosted Supabase
(PostgreSQL) database. See `CLAUDE.md` for the project's rules and workflow, and
`docs/adrs/` for its architecture decisions.

## Apps

Both are static web apps on the tailnet, meant to be added to the Home Screen of
an iPhone or iPad: Safari clears a website's stored data after seven days
without a visit, and Home Screen web apps are exempt.

- **Shopping app**, `https://manga-megami.<tailnet>.ts.net/shop/`: works offline
  in a shop. Purchase lists by store and section, a barcode or typed ISBN lookup
  that says whether a volume is owned, wanted or listed, a cart and checkout
  board, and adds of untracked volumes for the worker to settle. Setup:
  `deploy/README.md`, step 15.
- **Triage page**, `https://manga-megami.<tailnet>.ts.net/triage`: decide what
  to do with newly discovered releases (買いたい, later, research or dismiss).
  Setup: `deploy/README.md`, step 13.

## Platform

- **Database:** PostgreSQL 17 in self-hosted Supabase (Docker Compose) on a
  Synology NAS, reachable only over Tailscale (ADR-003). The schema follows
  NCR2018 (著作 → 表現形 → 巻 → 体現形 → 個別資料) with Japanese identifiers
  (ADR-001, ADR-008); migrations in `supabase/migrations/` are its source of
  truth (ADR-005).
- **API:** PostgREST and Supabase Auth (owner-only, TOTP second factor), Storage
  for covers, imgproxy for renditions, behind a Tailscale sidecar.
- **Discovery worker** (`scripts/discover`, the compose `worker` service): a
  daily run at 03:30 JST harvests forthcoming-book records (JPRO, through NDL
  Search's OAI-PMH), matches them to followed series, searches NDL for series it
  has no news of, and fills missing ISBNs. Between runs it settles the shop
  app's adds every minute. New volumes land as `pending` copies for the triage
  page.
- **NDL as a shared resource:** the worker and the Mac-side loaders take short
  turns at one NDL lock and share one back-off after a refusal (ADR-012).
- **Loaders** (`scripts/load`, run from the Mac): the Airtable migration, ISBN
  lookups, and NDL authority IDs for creators.

## Credits

Uses the NDL Search API (国立国会図書館サーチ). Forthcoming-book data from
出版情報登録センター (JPRO).

## License

The project's own code and documentation are licensed under the
[Parity Public License 7.0.0](LICENSE) (SPDX `Parity-7.0.0`): free to use,
change and share, provided software built on it is published under the same
terms. Quoted definitions, standards' terms, NDL Search data in test fixtures
and vendored files belong to their owners; see [NOTICE](NOTICE).
