# Tasks

One item per task in `plan.md`. Check an item only when its behaviour is
implemented and its tests pass. Before 1.1, rebase the workspace onto main
(`jj rebase -b @ -d main`; plan, Global Constraints).

## 1. Core schema

- [x] 1.1 Reshape 同人誌 with the 成人指定 lookup and fanwork links, and drop
      the harness exemption (plan Task 1); verify: `mise run db:test` passes
      `210_doujinshi.test.sql` and `000_harness.test.sql`
- [x] 1.2 Add circle links, stand-in circles and their triggers (plan Task 2);
      verify: `mise run db:test` passes `211_doujinshi_circles.test.sql`
- [x] 1.3 Add 即売会, iterations and the 同人誌 event link (plan Task 3);
      verify: `mise run db:test` passes `212_doujinshi_events.test.sql`
- [x] 1.4 Add the access-point function (plan Task 4); verify:
      `mise run db:test` passes `213_doujinshi_access_point.test.sql`
- [x] 1.5 Add the unchecked-designation mark and its trigger (plan Task 5);
      verify: the mark tests in `210_doujinshi.test.sql` pass
- [x] 1.6 Add the lookup, the list, the wanted list and the grants (plan Task
      6); verify: `mise run db:test` passes
      `220_doujinshi_read_surface.test.sql`, and `manga.sql` is regenerated

## 2. Core loader

- [x] 2.1 Tally the live Event and rating values, then add the report kinds,
      config, Event parser and rating map (plan Task 7); verify:
      `uv run --locked pytest tests/load/test_doujinshi_parse.py` passes
- [x] 2.2 Add `ledger.withdraw` (plan Task 8); verify: the `withdraw` tests in
      `tests/load/test_ledger.py` pass
- [x] 2.3 Plan 同人誌 rows, circles and access points (plan Task 9); verify: the
      pure tests in `tests/load/test_doujinshi.py` pass
- [x] 2.4 Add the 同人誌 step and register it (plan Task 10); verify:
      `uv run --locked pytest tests/load` passes, Docker tests included
- [x] 2.5 Add `load remove-moved`, a dry run unless given `--apply` (plan Task
      11); verify: `tests/load/test_remove_moved.py` and `test_cli.py` pass

## 3. Core, first to drop (ask the owner before dropping: the spec changes)

- [x] 3.1 Add the optional event schedule `即売会_回次_開催` and `開催年` (plan
      Task 12); verify: `mise run db:test` passes `214_event_schedule.test.sql`
- [x] 3.2 Add the `access_point_drift` view (plan Task 13); verify:
      `mise run db:test` passes `215_access_point_drift.test.sql`

## 4. Core close-out

- [x] 4.1 Fill the glossary's Schema column (rows stay `unverified`), add the
      smoke checks and deploy steps, and run the full verification (plan Task
      14); verify: `db:test`, `pytest`, `mise run check` and
      `openspec validate doujinshi --strict` pass, and the scenario → test table
      is in the report
- [x] 4.2 The owner verifies the twelve glossary rows before merge; verify:
      their Status reads `verified`

## 5. Cut line A (only if the core passes Gate 4 by about 2026-12-17)

- [x] 5.1 A1: add circle placements at an event iteration (plan Task 15);
      verify: `mise run db:test` passes `290_circle_placements.test.sql`
- [x] 5.2 A2: load Series links as fanwork links (plan Task 16); verify: the
      Series tests in `tests/load/test_doujinshi.py` pass
