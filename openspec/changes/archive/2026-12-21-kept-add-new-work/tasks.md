# Tasks

Light path: there is no `plan.md`, and these tasks are the plan (`design.md`).
Each is test-first: write the failing test, watch it fail for the right reason,
then make the change. Tick an item only when its behaviour is implemented and
tested. No task makes an NDL, Amazon, euterpe or Airtable request: the pytest
cases use the stub NDL client.

## 1. Before code

- [x] 1.1 Create the workspace from `main`, and re-run the open-findings search
      in `design.md`. Note any new finding there. Verify: the table is current.

## 2. Schema (design D2, D3)

- [x] 2.1 Test first, in a new `supabase/tests/NNN_kept_add_new_work.test.sql`:
      the `new` rows of `kept_add_offers`; `choose_add_new_work`'s refusals
      (P0002, 55000, 22023 for the offer, a non-9784 ISBN, a blank title or
      巻次) and its 42501 for `discovery_worker`; same-choice replay writing
      nothing; a new-work choice replacing a separate-work choice, and the
      reverse (through `choose_add_separate_work` and `file_add_under_run`);
      `shop_add_state`'s `work_choice` `{kind: new}` and its `offers` filter.
      Verify: `mise run db:test` fails on them.
- [x] 2.2 The migration (one number after main's latest): `shop_add_new_work`,
      `choose_add_new_work`, the replaced `kept_add_offers`,
      `choose_add_separate_work`, `file_add_under_run` and `shop_add_state`, the
      grants, and the COMMENTs. Add the harness lists if a check names the
      table, then run `mise run db:dump`. Verify: `mise run db:test` and
      `mise run check:sql` pass.

## 3. Worker (design D4)

- [x] 3.1 Test first, in `tests/discover/test_adds.py` with the stub: the glued
      「管狐のモナカ２」 record with a choice gives the owner's title, 巻次 2
      and the linked variant's 出版社; the access point is qualified " (2)" on a
      collision; 「第02巻」 is reduced to 「2」; the reading is used and its
      trailing number stripped only when it fits the title; an unknown 出版者
      is kept "unknown publisher" and settled once linked. Add one Docker case
      for the first, end to end through `apply_add`. Verify: they fail.
- [x] 3.2 `scripts/discover/adds.py`: `NewWork`, `Add.new_work`, the `_DUE`
      join, and `_describe`'s new-work branch and reading rule; update the
      module docstring. Verify: `uv run --locked pytest tests/discover` passes,
      `tests/discover/test_offers.py` included.

## 4. Shop app (design D5, D6)

- [x] 4.1 Test first, in `tests/app/test_shop_adds.py`: the `newWorkPrefill`
      rows (glued full-width number, spaced number, 第3巻, 「試験 : 副題」, a
      decimal, no number, no `found`), the `normalizeVolume` rows (「02」,
      「第２巻」, 「(2)」, 「2.5」, 「別巻」, 「00」), and `settleProblem` for
      mode `new`. Verify: they fail.
- [x] 4.2 `app/shop/adds.js` (`newWorkPrefill`, `normalizeVolume`, mode `new` in
      `openSettle`, `settleProblem`, `submitSettle`, `chooseNewWork`,
      `ACTIONS`); `sync.js` (`add_new`'s replay and settled rule); `index.html`
      (the title field); `i18n.js` (the four 著作 labels, plus `newWork`,
      `title` and `titleNeeded` in both languages); and the bumped `sw.js` cache
      version. Verify: the bun tests pass.
- [x] 4.3 Stack: add the new-著作 flow and the 別の著作 label to the existing
      kept-add WebKit test in `tests/deploy/test_shop_stack.py`, without reading
      the cover box (#362). Verify: it fails before 4.2 and passes after, under
      `mise run check:stack`.

## 5. Deploy notes (design "Migration Plan")

- [x] 5.1 `deploy/README.md`: fix step 25.8's add-7 line, and add step 27 "A
      new 著作 from the book" before "## Studio", with one-line commands and no
      `sudo` in the OWNER steps. Verify: `mise run check` and `mise run format`
      pass.

## 6. Verify

- [x] 6.0 Gate 4 fix (owner, 2026-12-21: 「新しい著作」 was easy to overlook as
      an item in the list): it is its own full-width primary button above the
      list, with a 「既存の著作から選ぶ」 heading and a divider over the list.
      Verify: the kept-add stack test checks the button is outside the list and
      precedes it.

- [x] 6.1 Write the scenario → test map for every scenario in both spec deltas;
      run `mise run check`, `mise run db:test`, `uv run --locked pytest` and
      `mise exec -- openspec validate kept-add-new-work --strict`. Verify: all
      pass, and the PR says `Fixes #394` and "Part of #403". Run 2026-12-21: the
      map is in `design.md`; `db:test` and `--reverse` green, `db:dump` current,
      pytest not stack 1449 passed, `tests/app` 190 passed, `mise run check`,
      `mise run format` and `openspec validate --strict` clean. `check:stack`:
      101 passed, 2 failed
      (`test_cart_undo_unknown_earlier_status_returns_want`, `test_plan_fees`,
      load average about 5), both passed alone on a rerun with the kept-add
      test. Red checks: the pgTAP file and the worker and bun cases failed
      before the code; the reading-fit rule, the 巻次 reduction and the
      「新しい著作」 button each switched off alone failed their test.
