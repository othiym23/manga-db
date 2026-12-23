# Tasks

Light path: no `plan.md`. `design.md` is the design. The spec deltas are the
authority, so if a task and a delta disagree, fix the task. Scenario names are
the deltas' `#### Scenario:` titles.

One migration, no NDL request.

## 1. Gate

- [x] 1.1 Owner approves the proposal, spec deltas, design and tasks together.

## 2. Implementation (red first)

- [x] 2.1 **The function (D4).** pgTAP `supabase/tests/450_undo_bought.test.sql`
      first, red: every scenario of catalog/doujinshi "A 同人誌 copy's purchase
      status is undone in one call" (a 会計 copy built with `record_purchase`;
      the repeat compares `modified_at`), and platform/api-access "Only the
      owner undoes a 同人誌 bought" (anon, aal1, `discovery_worker`). Then the
      migration `unmark_doujinshi_bought` with its `COMMENT ON` and GRANT,
      `mise run db:dump`, `mise run db:test`. Red check: disable only the
      `purchase_item` refusal, marked `-- DISABLED FOR RED CHECK`.
- [x] 2.2 **The client (D1–D3, D5, D6).** bun cases in
      `tests/app/test_shop_entry.py` (one bun process, stubs as there): which
      copy `undoableCopy` picks (first `purchased`, device status first; none
      for `shelved`, a local 同人誌 or a book); `REAPPLY.unbought` and
      `SETTLED.unbought` over snapshot rows; the replay's mapping of HINT
      `changed_elsewhere` and `on_purchase`. Red, then `entry-form.js`
      `unmarkBought` (with the drop under the lock), `sync.js`, `search.js`
      (both renderers), `app.js` (handlers, `attentionText`), `i18n.js`
      (`unmarkBought`, `unbought.onPurchase`), `mise run shop:version`.
- [x] 2.3 **Stack tests (WebKit),** in
      `tests/deploy/test_shop_doujinshi_entry.py`, red before 2.2's UI: "A
      mistaken tap put right online", "Offered in title search", "Undone before
      it was sent", "Undone offline after it was sent", "Bought at 会計", "Not
      offered on a shelved copy" (one world, assertions added where a test
      already builds it). Red check: disable only the drop in `unmarkBought` for
      "Undone before it was sent". Then replace deploy/README § 32's "undoing
      that needs Studio" with the app step, and comment D1's two labels on #423
      (posted by the dispatching session from the implementation report: no
      GitHub request from the implementer).

## 3. Verify

- [x] 3.1 `mise run db:test`; the changed stack file alone (`STACK_WORKERS=1`);
      `uv run --locked pytest -q`; `mise run check`;
      `mise exec -- openspec validate undo-bought --strict`.
- [x] 3.2 A scenario → test table below, for all 13 scenarios.

## Scenario → test

| Spec                | Scenario                                | Test                                                                                                                             |
| ------------------- | --------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| catalog/doujinshi   | A purchased 同人誌 copy is put back     | `supabase/tests/450_undo_bought.test.sql`: "A purchased 同人誌 copy is put back" (2 assertions)                                  |
| catalog/doujinshi   | A repeat changes nothing                | `450_undo_bought.test.sql`: "A repeat changes nothing" (2)                                                                       |
| catalog/doujinshi   | Refused for a copy on a 購入            | `450_undo_bought.test.sql`: "Refused for a copy on a 購入" (2)                                                                   |
| catalog/doujinshi   | Refused for a copy changed elsewhere    | `450_undo_bought.test.sql`: "Refused for a copy changed elsewhere" (2)                                                           |
| catalog/doujinshi   | Refused for a book copy                 | `450_undo_bought.test.sql`: "Refused for a book copy" (2)                                                                        |
| platform/api-access | The owner undoes a 同人誌 bought        | `450_undo_bought.test.sql`: "The owner undoes a 同人誌 bought" (2)                                                               |
| platform/api-access | Other roles cannot undo a 同人誌 bought | `450_undo_bought.test.sql`: "Other roles cannot undo a 同人誌 bought", "grants: unmark_doujinshi_bought"                         |
| client/shopping-pwa | A mistaken tap put right online         | `tests/deploy/test_shop_doujinshi_entry.py::test_undo_bought`; `tests/app/test_shop_entry.py::test_unbought_reapply_and_settled` |
| client/shopping-pwa | Offered in title search                 | `test_shop_doujinshi_entry.py::test_undo_bought`; `test_shop_entry.py::test_undoable_copy`                                       |
| client/shopping-pwa | Undone before it was sent               | `test_shop_doujinshi_entry.py::test_undo_bought`                                                                                 |
| client/shopping-pwa | Undone offline after it was sent        | `test_shop_doujinshi_entry.py::test_undo_bought`                                                                                 |
| client/shopping-pwa | Bought at 会計                          | `test_shop_doujinshi_entry.py::test_undo_bought`; `test_shop_entry.py::test_unbought_refusals`                                   |
| client/shopping-pwa | Not offered on a shelved copy           | `test_shop_doujinshi_entry.py::test_undo_bought`; `test_shop_entry.py::test_undoable_copy`                                       |
