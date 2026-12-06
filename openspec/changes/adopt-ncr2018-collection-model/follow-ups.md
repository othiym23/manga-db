# Follow-ups: adopt-ncr2018-collection-model

Work this change leaves to later changes or to the owner, carried forward from
the implementation ledger and the final review (2026-12-05).

## Deploy change

- `anon` needs a policy on `個別資料`. The PWA runs as `anon` without user auth
  (ADR-003), and with row-level security on and no `anon` policy it currently
  sees 0 rows.
- Narrow `anon`'s broad default write grants. supabase/postgres's default
  privileges give it INSERT, UPDATE, DELETE and TRUNCATE on most tables.
- Verify live that PostgREST applies role isolation after `SET ROLE`.
- Studio and pg-meta run as `postgres`, which defaults to SERIALIZABLE
  (ADR-007), and do not retry on `40001`.
- Give `discovery_worker` a login (migration 0600 creates it NOLOGIN).
- Consider narrowing the worker's grants so it cannot attach the owner's 体現形
  to a シリーズ (also a lock-contention surface).

## Loaders

- Build 典拠形アクセス・ポイント for 著作, 表現形 and 個人 (natural keys,
  ADR-006 §2).
- Default 版表示 to 通常版.
- Purchases loader: Airtable dates have no time, so offset same-store, same-day
  collisions by one minute; the owner corrects them from receipts.
- Re-runs overwrite manual edits with Airtable values, NULLs included.
- `migrate-publishers.py`: a parent-not-found warning in pass 2 does not affect
  the exit status.

## Post-trip

- Automate the pending → want promotion of discovered copies.
- Doujinshi natural key, from some subset of title, circle, venue of sale and
  associated 著作 (ADR-006 §7).
- The stories natural key, in the 掲載 (magazine contents) change.
- Optionally decompose the discriminator tables (ADR-006 §7, rule 5).
- Doujinshi on the shopping list: wanted doujinshi copies are not on
  `purchase_list` (its INNER JOIN to 体現形). Owner decision 2026-12-05:
  post-trip, with its own design pass, since every store (even different
  Mandarake branches) arranges doujinshi differently and the views are
  undecided. May move earlier if the pre-trip work finishes early.
- `isbn_normalize` rejects a typed `ISBN` prefix (`ISBN978-…`); strip it in the
  PWA or the function.
- Release-detail tables are not checked against the 体現形's キャリア種別.
- `巻_関連` has no 体現形 column, so 体現形-level credits merge across editions.

## Owner, before deploy

- Check the Airtable store names and 会社名 for duplicates: there is no branch
  field, so `store_location` is always NULL.
- Settle 付録 versus 付属・付加 (NCR2018 defines 付録 only between 著作 and
  表現形).
- Settle the reading of 編者 (ヘンシャ or ヘンジャ).
- Find sources for 連載状況 and its values.
- Find a local source for 結合商標.
- Verify the unverified glossary rows. A rename after deploy needs a migration.

## CI

- After the first push, record the URL of the first green run here: it is the
  evidence for the scenario "Clean pull request passes CI".
- Set `test` as a required status check on `main`, with `enforce_admins`
  (owner-approved 2026-12-05), and verify it with `gh api`. This also verifies
  the "cannot be merged" half of "Migration without a natural key fails CI".
