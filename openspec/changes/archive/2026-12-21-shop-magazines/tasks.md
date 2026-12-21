# Tasks

The plan for this change (Gate 3, light path: no `plan.md`; design call 21,
approved 2026-12-20). `design.md` is the design; the spec deltas are the
authority, so if a task and a delta disagree, fix the task. Each group opens
with its tests, written to fail first (a red check disables only the fix, not
the whole file). Tick an item only when its behaviour is implemented and tested.
Scenario names are the spec deltas' `#### Scenario:` titles.

Size is the design's "Size" table: about 13 hours of work, then the owner's
steps. **Cut line:** group 9 is the last group before verification. If the work
runs past 2026-12-23, skip group 9 and ship groups 1 to 8, 10 and 11: the shop
still loads, scans and records magazines, but has no 「欲しい」 on an
uncatalogued issue. The `shop_issue` origin stays (a till line can create an
issue).

pgTAP is one file, `supabase/tests/380_magazines.test.sql`, built up across
groups 2 to 4 and 9 over one world (design, "Tests").

## 1. Base and the shared case file (about 1 h)

- [x] 1.1 Check what has landed. `git fetch`, then list `supabase/migrations/`,
      `gh pr view 355` and `gh issue view 316`. The migrations are the tax fix
      `20261221000300_tax_rate_calculated.sql` and PTN's `20261221000400_*.sql`.
      Rebase the workspace on `main`. Copy the body of `record_purchase` from
      the latest migration that defines it and keep it for 4.2; say in the PR
      which migration it came from. If neither has merged, follow design D1
      (copy the latest body on `main`; the later change copies this one's) and
      tell the owner before starting group 4. Name this change's two files after
      the highest timestamp present (the design expects `20261221000500` and
      `20261221000600`). Done 2026-12-21: both merged; `record_purchase` is last
      defined in `20261221000400_purchase_transaction_number.sql` (17
      arguments); main's highest migration is `20261221000800` (#309), so this
      change's files are `20261222000200_shop_issue_origin.sql` and
      `20261222000300_shop_magazines.sql` (first named `20261221000900` and
      `…1000`, renamed in the g5–6 fix round to sort after #406's deployed
      `20261222000100`), and the pgTAP file is `380` (`370` is
      kept-add-actions').
- [x] 1.2 `tests/magazine_code_cases.json`: read cases (`code`, `near`,
      `reading` or `null`), compose cases and designation-form cases (D4): the
      手引き's example (09971, 2026年1月号 → `4912099710165`), キャラット
      2027年1月号 (`4912186330177`), 百合姫 2025年6月号 (`4910137390652`) and
      2025年12月号 (`4910137391253`), the bad check digit `4919137391253`,
      a 増刊
      (`4912137400560`), a weekly-range code, 月号 `13`, Y1 = 2 with Y2 = 5, a
      pre-2026 code near each of two decades, a 978 ISBN and a 192 code. Work
      each expected code's check digit by hand before using it. (Scenarios: A
      2026 issue; A pre-2026 issue; The 月号's year, not the sale year; A 月号
      out of range; A 増刊 code.)
- [x] 1.3 Re-run the design's "Open findings" search for `isbn.js`, `scan.js`,
      `record_purchase` and `check_origin`; report new findings in the PR.

## 2. Schema 1: the side table, the check, the reading (about 1.5 h)

Files: `supabase/migrations/<ts>_shop_issue_origin.sql` (the enum value alone,
D7), `supabase/migrations/<ts>_shop_magazines.sql` (the rest, written across
groups 2 to 4 and 9), `supabase/tests/380_magazines.test.sql`.

- [x] 2.1 Tests first, in `380`: the world (百合姫 `13739`: 2026年4月号 owned
      with its code, 2026年5月号 `want` with its code, 2025年12月号 with no
      code; Kiss `02993` with `613号`; two issues ten years apart sharing a
      pre-2026 code). Assertions: a code recorded and read back, a 4-digit and a
      5-character code refused, a second magazine with the same code refused;
      the new CHECK (bad check digit refused, valid 491 stored, a repeated valid
      pre-2026 code allowed); the guard's 55000 and its DETAIL (insert a row
      with the CHECK dropped, in the test's transaction). (Scenarios: A
      magazine's code is recorded; Malformed code refused; One code, one
      magazine; Bad check digit refused; Valid magazine code stored; A repeated
      pre-2026 code is allowed.)
- [x] 2.2 The enum migration: `ALTER TYPE origin_source ADD VALUE 'shop_issue'`
      in its own file, with the comment from D7.
- [x] 2.3 `著作_雑誌コード` (D2): PK `著作_id` to `magazine_details`,
      `雑誌コード` UNIQUE with the `^[0-9]{5}$` CHECK, audit columns and
      trigger, `COMMENT ON` citing ADR-006 §3.
- [x] 2.4 The CHECK on `体現形.書籍JANコード` (D3): the guard that raises 55000
      with the failing ids, then drop and re-add as
      `isbn13_is_valid(…) AND … ~ '^(192|491)[0-9]{10}$'`; the index on
      `体現形 (書籍JANコード)`.
- [x] 2.5 `magazine_code_reading`, `read_magazine_code(text, date)` and
      `magazine_issue(体現形)` (D4), IMMUTABLE, with explicit `GRANT EXECUTE` to
      `authenticated` and
      `REVOKE … FROM PUBLIC, anon, service_role, discovery_worker`.
- [x] 2.6 `tests/load/test_magazine_codes.py`, written first: the case file
      through `scripts/load/magazine_codes.py` (`read`, `compose`,
      `designation`) and, in one query on the pytest database fixture, through
      `read_magazine_code`. Then `scripts/load/magazine_codes.py`. This is the
      Python and SQL half of D4's three implementations.
- [x] 2.7 Glossary Schema column: fill 雑誌コード, 月号, 増刊 and the other rows
      D14 names with the identifiers now that they exist
      (`docs/domain/glossary.md`); the `db:test` glossary check needs them.
- [x] 2.8 `mise run db:test` (forward) and the case-file pytest green for this
      group.

## 3. Schema 2: lookup, issues made on demand, origins (about 1.5 h)

- [x] 3.1 Tests first, in `380`. `magazine_code_lookup`: the four row kinds
      (catalogued; catalogued with no stored code, found by 巻次; uncatalogued
      reading with `creatable`; nothing), the 192 and bad-check-digit errors
      (22023 with DETAIL), NULL input, two issues ten years apart both found, an
      older catalogued issue not hiding the uncatalogued current one.
      `numbered_by_date` true for 百合姫 and false for Kiss, so `creatable` is
      false for Kiss. `ensure_magazine_issue`: creates a 巻 and 冊子 体現形 with
      the latest issue's 出版社, reuses a codeless 巻 and stores its code,
      refuses Kiss, an unknown 雑誌コード, a 増刊 code and a `code_mismatch`.
      `check_origin`: a `shop_issue` 体現形 or copy without a 491 code is
      refused (23514), one with a code accepted. (Scenarios: Catalogued issue
      found; A catalogued issue with no stored code; An issue of a known
      magazine, not catalogued; An issue of a magazine numbered by 通巻; Unknown
      code; Bad check digit; Two issues share a pre-2026 code; An older
      catalogued issue shares the code; Shop issue without a code refused.) The
      refusals of acting on an unknown magazine or a 通巻 magazine's issue
      ("Unknown magazine refused", "A 通巻 magazine's issue refused") are
      asserted against `ensure_magazine_issue` here, and again through
      `want_magazine_issue` in 9.1.
- [x] 3.2 `numbered_by_date(magazine_details)` (D6).
- [x] 3.3 `magazine_code_lookup(text)` (D5), STABLE, rows in D5's order;
      explicit grants.
- [x] 3.4 `ensure_magazine_issue(text)` (D6): `INSERT … ON CONFLICT DO NOTHING`
      then a read, the 出版社 copied from the magazine's latest issue, the
      `shop_issue` origin on the 体現形; explicit grants. `want_magazine_issue`
      is group 9.
- [x] 3.5 `check_origin` re-created whole from `20261219000100_origins.sql`,
      keeping #302's DELETE firing, with the `shop_issue` rules (D7).
- [x] 3.6 `mise run db:test` green.

## 4. Schema 3: `jan` lines and the snapshot views (about 1.5 h)

- [x] 4.1 Tests first, in `380`. `record_purchase` with `jan` lines: an
      uncatalogued creatable issue created and recorded (体現形 origin
      `shop_issue`, copy origin `checkout`, `no_copy_to_attach`); a catalogued
      issue with a copy `in cart` taken, and a bought-again issue as a
      `duplicate`; a code shared by two issues refused (`not_placeable line=N`);
      an unknown 雑誌コード refused; a bad check digit refused; a 192 code
      refused (`price_barcode`); each refusal leaves no row. Also that
      `isbn_holding` and `shop_copy` carry `書籍JANコード`, `issue_year` and
      `著作_id`, that a catalogued issue with no copy stays in `isbn_holding`,
      and `shop_magazine`'s rows. (Scenarios: An uncatalogued issue bought by
      its code; Issues sharing a code refused; Unknown magazine code refused;
      Bad check digit refused; Buying an uncatalogued issue. "A wanted issue
      bought by its code" is completed in 9.1.)
- [x] 4.2 `record_purchase` by `CREATE OR REPLACE` with the argument list 1.1
      found (PTN's 17), copied from the body 1.1 recorded, with
      `ELSIF v_line ? 'jan'` in each pass (D8). Diff the new body against the
      source migration's and confirm only the `jan` branches and the comment
      line differ (the design's risk, three changes re-creating
      `record_purchase`).
- [x] 4.3 `isbn_holding` and `shop_copy` by `CREATE OR REPLACE VIEW` (appended
      columns, D9); `shop_magazine` (`security_invoker`) with its grants.
- [x] 4.4 `mise run db:test` green, then `mise run db:dump` to regenerate
      `manga.sql`, and `mise run check:sql`.

## 5. The discovery worker skips magazines (about 0.5 h)

- [x] 5.1 Test first, in `tests/discover/test_series.py`: a 雑誌 巻 whose
      体現形 has no ISBN yields no Run and no awaiting volume, beside an
      ordinary series that still does (the NDL client faked, as there; no NDL
      request).
- [x] 5.2 `scripts/discover/series.py`: `_LATEST` and `_VOLUMES` exclude
      `edition_type = '雑誌'` (D15).
- [x] 5.3 (review g5–6) The same test also asserts no `ndl.py` `_SELECT` row and
      no `ndl_search` source for the magazine; `_SELECT` excludes
      `edition_type = '雑誌'`, and `search.py` `_FOLLOWED` excludes a 著作 with
      a `magazine_details` row, which `discovery_worker` may now read (D15).

## 6. The loader step for 雑誌 and 号 (about 3 h)

- [x] 6.1 Read Airtable (reads are pre-approved; no `.env`, never a write):
      re-export the schema to a scratch path and diff it against
      `airtable_schema.json`; read every 号's `volume number` by magazine (the
      Comic Market catalogue's `C107`-style values, Design call 7), the ガレット
      names and record ids, the `demographic` and `status` values in use, and
      whether the census's code errors were fixed and 号 added since 2026-12-18.
      Report the findings in the PR, and add any form the parser needs to the
      cases. No raw data is committed (`data/` is gitignored).
- [x] 6.2 Tests first. `tests/load/test_magazines.py`: the step's plan as pure
      functions over the census cases (百合姫 2026年9月号 keeps its code and
      11月号 loses it; Kiss 613号 and 626号 both lose a shared code;
      `parse_volume_number`'s forms; a 増刊; each report kind), and one database
      test that loads and re-loads, extending the `test_load_end_to_end.py`
      world. Run it red first, with the step missing. (Scenarios: A monthly
      issue loads; The magazine and its code; A freestyled volume number only
      identifies the issue; An issue numbered by 通巻; An unreadable volume
      number; An issue with an ISBN; A 458 JAN is reported; GaletteWorks' titles
      wait for the 同人誌 move; A digital issue is not loaded; Re-run; and, in
      the same file, Bad check digit; One code on two issues; Shared code with
      no pattern to decide; A sale date a year early; Failing codes fail the
      run.)
- [x] 6.3 `scripts/load/config.py`: `AIRTABLE_TABLES` gains `雑誌` and `号` (ids
      from 6.1), `PRIMARY_FIELD`, `DOUJINSHI_MAGAZINES`, and the `STEPS` entry
      after `書籍` and before `購入`.
- [x] 6.4 `scripts/load/magazines.py`: `step(conn, records, report)` and
      `parse_volume_number` (D12): 著作, 表現形, `magazine_details`,
      classification 付与, `著作_雑誌コード`, 巻 and
      `edition_run`, 体現形, 個別資料
      and origins (`airtable_load`, side row `号`).
- [x] 6.5 `scripts/load/report.py`: the kinds `awaiting-doujinshi`,
      `digital-not-loaded`, `jan-not-stored`, `magazine-code-disagrees`,
      `code-withheld` (failing) and `issue-date-suspect`;
      `scripts/load/__main__.py` accepts `--only 雑誌 号`.
- [x] 6.6 `mise run check:py` and
      `uv run --locked pytest tests/load tests/discover` green.

## 7. The shop app: scan, lookup and results (about 2 h)

- [x] 7.1 Tests first. `tests/app/test_shop_isbn.py`: the case file through
      `isbn.js` (`readMagazineCode`, `issueDesignation`), and `acceptCode` and
      `pickCode` cases (a 491 code read twice; 491 with its 192; a ムック's 978
      with its 192; 192 alone still hints `upper`), in the one bun process the
      file already runs; the 通巻 render case. (Scenarios: Price bar under a
      magazine code; A ムック scanned; Issue of a magazine numbered by 通巻; the
      reading scenarios of 1.2.) Then WebKit test 1 in
      `tests/deploy/test_shop_stack.py`, on the `world` fixture extended with
      百合姫 and its issues: online, type an owned issue's code (owned);
      offline, a wanted issue's code (its card); an unknown code
      (「データベースにありません」); a キャラット-style
      2027年1月号 (「未登録の号」
      with 「カゴに入れる」; 「欲しい」 is added in 9.1). Typed after clearing
      the default ×. (Scenarios: Owned magazine issue scanned; Wanted magazine
      issue scanned offline; Issue of a known magazine, not catalogued; Unknown
      magazine code; Magazine code typed after clearing the default.) The
      existing scan scenarios are covered by the existing tests, which must stay
      green.
- [x] 7.2 `app/shop/isbn.js`: `acceptCode`, `pickCode`, `readMagazineCode`,
      `issueDesignation` (D10, D4).
- [x] 7.3 `app/shop/cache.js`: `shop_magazine` in `SNAPSHOT_SOURCES`;
      `app/shop/scan.js`: `submitTyped` accepts a 491 code, `accept` routes it
      to `lookupMagazine` (online `rpc('magazine_code_lookup')`, offline from
      `isbn_holding` and `shop_magazine`, mirroring D5's steps).
- [x] 7.4 The results: a catalogued row renders as a volume's does (owned with
      「カゴに入れる」 behind the confirmation); the uncatalogued reading as
      `{magazine} {年月次}`, 「未登録の号」, `yearInferred`, the cart button
      when `creatable`; no row as 「データベースにありません」.
      `app/shop/i18n.js`: the D13 keys except `wantIssue`, and `invalidCode`.
- [x] 7.5 「カゴに入れる」 on an uncatalogued issue writes a board line in the
      `cart` store as `jan:<code>:<uuid>` (D10); nothing is written to the
      database. (Scenarios: An uncatalogued issue put in the cart; Into the
      cart, asserted in 8.1.)

## 8. The 会計 board: magazine lines (about 1.5 h)

- [x] 8.1 Tests first: WebKit test 2 in `tests/deploy/test_shop_stack.py`. On
      the board, scan the listed issue's code, an uncatalogued creatable issue's
      code, the shared pre-2026 code and an unknown one; record; read each
      line's copy or uncatalogued row (the shared and unknown codes become
      uncatalogued `magazine` lines with the code, prefilled where the reading
      names the magazine); an owned issue bought again with the confirmation.
      Assert the creatable issue has no row before the purchase is recorded.
      (Scenarios: A listed issue scanned at the till; An owned issue bought
      again; A shared code at the till; Unknown magazine code at the till; Into
      the cart.)
- [x] 8.2 `app/shop/cart.js` and `app/shop/receipt.js`: classify a 491 code from
      the snapshot (D11): one row, catalogued or creatable, makes a `jan` line
      with the 「複本」 mark and further-copy confirmation; anything else an
      uncatalogued `magazine` line with the code and a prefilled label. The line
      key is `jan:<code>:<uuid>`, sent as `{"jan": code}`; a refusal goes
      to 要確認 and 「ボードに戻す」 restores the board.
- [x] 8.3 `mise run shop:version` (`tests/app/test_shop_files.py` checks it);
      bun and WebKit stack tests for groups 7 and 8 green.

## 9. 「欲しい」 (below the cut line; about 1 h)

If the work runs past 2026-12-23, skip this whole group, say so in the PR, and
leave a follow-up issue for it (design, "Pre-trip scope"). Everything above
stands without it.

- [x] 9.1 Tests first. In `380`: `want_magazine_issue` creates the issue and a
      `want` copy with `shop_issue` origins; a replay returns the same copy; an
      existing copy in apply_add's tracked set is returned unchanged; Kiss and
      an unknown code refused; a wanted issue bought by its code takes the
      `want` copy. WebKit test 1 gains tapping 「欲しい」 on the
      2027年1月号 result, going online and reading the new 巻 and `want` copy.
      (Scenarios: Wanting an uncatalogued issue, in magazines and in provenance;
      Repeated operation; Unknown magazine refused; A 通巻 magazine's issue
      refused; A wanted issue bought by its code.)
- [x] 9.2 `want_magazine_issue(text)` in `<ts>_shop_magazines.sql` (D6), with
      explicit grants; `mise run db:test` and `db:dump` again.
- [x] 9.3 The `issue_want` outbox kind in `app/shop/`, replayed as
      `rpc('want_magazine_issue', payload)` through `withRetry`; a 22023 goes
      to 要確認 labelled `{magazine} {年月次}`; 「欲しい」 and 「欲しい ✓」 on
      the uncatalogued result; `wantIssue` in i18n; `mise run shop:version`.

## 10. Docs (about 0.5 h)

- [x] 10.1 `docs/domain/identifiers.md`: the pre-2026 layout and year rule, the
      増刊 odd/even rule and the ムック note, each with its 手引き page (D14).
- [x] 10.2 `deploy/README.md`: step 28 (`main`'s steps run to 27,
      kept-add-new-work's), every command one line, from the design's Deploy
      section, with the worker rebuild before the load, and a rollback
      paragraph.
- [x] 10.3 `CLAUDE.md`: the `Last verified` date, and the loader command line if
      `--only 雑誌 号` belongs there.
- [ ] 10.4 `gh`: add this change's census section to #54 (D12), and keep the
      change issue's Stage, Status and `## Before this closes` checklist current
      (docs/workflow.md rule 7). Before Gate 4, append the "Glossary
      verification (Gate 4)" section for the glossary rows this branch adds
      (順序表示, 年月次, 月号, 本誌, 増刊 and 通巻) or changes (雑誌コード,
      定期刊行物JANコード). The census section is on #54 (section 11,
      2026-12-21).

## 11. Verify (about 1 h plus the runs)

- [x] 11.1 `mise run db:test` in both orders (forward, then `--reverse`), green;
      `mise run db:dump` leaves `manga.sql` unchanged.
- [x] 11.2 `uv run --locked pytest` green (load, discover and app tests), and
      the stack tests this change touches (`tests/deploy/test_shop_stack.py`,
      and any other file changed) run locally, then CI's `stack` workflow after
      the push.
- [x] 11.3 `mise run check`, `mise run format` (every Markdown file), and
      `mise exec -- openspec validate shop-magazines --strict`.
- [x] 11.4 The completion report lists the scenario → test mapping for every
      `#### Scenario:` in the four spec deltas (catalog/magazines,
      catalog/purchases, catalog/provenance, client/shopping-pwa,
      ingestion/airtable-loaders), checked against the deltas, not this file.
- [x] 11.5 Findings made along the way are filed as sub-issues of #297
      (docs/workflow.md rule 2).
- [x] 11.6 Push the branch, open the PR, and read CI to the end before saying it
      is green. The PR body says `Part of #297` and writes no closing keyword
      for #357, which stays open. Squash-merge with the message set by hand once
      CI passes (CLAUDE.md), then run the `tracking-changes-on-github` drift
      check. Archive after receipt-details (design, "Ordering" 4).
- [x] 11.7 Gate 4 fix (owner, 2026-12-21): a 号 with no 491 code whose
      `volume number` reads as neither a year and month nor a number keeps it as
      typed for its 巻次, with an `issue-number-as-typed` report line (not
      failing); a 号 with a code must still read (design D12). Tests in
      `tests/load/test_magazines.py`; README 28.5 to 28.7 updated.

## 12. OWNER: deploy (README step 28)

Stage is `deploying` (label `owner`) while these wait on the owner.

Each command is one line. Order matters: the migration before the app, and the
worker rebuild before the load.

- [x] 12.1 OWNER, Mac: `mise run deploy:tunnel`, then
      `deploy:migrate -- --dry-run`; expect the two files listed and nothing
      applied. The guard is expected to find nothing; if it stops, it names
      the 体現形 ids to fix in Studio. Then the real run.
- [x] 12.2 OWNER, Mac: `mise run deploy:sync` (the shop files). The shop updates
      through its version check.
- [x] 12.3 OWNER, euterpe: rebuild and restart the worker (step 28.4), so the
      discovery run skips magazines. Check the worker's log shows the next run
      scheduled. **Before 12.5.**
- [x] 12.4 OWNER, Airtable: the census fixes (design D12, #54): 百合姫
      2025年12月号's check digit (`4919137391253` → `4910137391253`); the codes
      on 百合姫 2026年11月号, キャラット 2026.04 and Kiss 626号; キャラット
      2025.12 and 2025.6's sale dates; リスアニ！ `50.5` and YOUNG MAGAZINE USA
      `2025.08.08` now load as typed (11.7); an empty 号 is fixed or left for
      `--allow-skips` (#54 section 11). Then re-export `airtable_schema.json`
      for Claude to diff.
- [x] 12.5 OWNER, Mac: the whole load (`--no-images`) into a throwaway database
      (README 28.6: the 雑誌 step needs the 出版社 loaded), then
      `mise run load -- --no-images --only 雑誌 号` against euterpe (README
      28.7). The step makes no NDL request. Read the report: ガレット's records
      as `awaiting-doujinshi`, nothing failing (or `--allow-skips`, knowingly).
- [ ] 12.6 OWNER, check: a real 百合姫 issue's code scanned in the shop shows
      所蔵済み; the read-only query of `著作_雑誌コード` (README 28.8) lists the
      magazines' codes; the next worker run's report names no magazine. Claude
      then comments "Deployed to euterpe" on the change issue; the archive PR is
      last. Phone check done 2026-12-21 (28.9); worker report (28.10) checked by
      the owner after 2026-12-23.
