# Tasks

Light path: no `plan.md`, and `design.md` is the design. The spec deltas are the
authority: if a task disagrees with them, fix the task. Scenario names are the
deltas' `#### Scenario:` titles.

No schema change, no migration, no NDL request.

## 1. Gate

- [x] 1.1 The owner approves the proposal, spec deltas, design and tasks
      together, and confirms the light path.

## 2. The regression tests (red first)

- [x] 2.1 Stack test, written before the fix, in
      `tests/deploy/test_shop_stack.py`:
      `test_refused_purchase_reaches_attention` (D4). Record a purchase of
      `world["a1"]` with `_record`. Queue a `purchase` naming `a1` in the app's
      outbox, then a cart write on `world["a2"]`, and sync. Expect the attention
      item with `(55000)`,
      「要確認 1」 and no 「オフライン」 in the header, an empty outbox, and
      `a2` `in cart`. Run it red against `deploy/compose.yaml` without `LANG`:
      expect 「オフライン」, with the purchase still queued.
- [x] 2.2 Stack test, red before the fix:
      `test_refusals_with_japanese_text_keep_their_code`. It signs in at aal2 as
      the other stack tests do (`owner_mfa`), then sends two requests through
      envoy. First, `record_purchase` naming the copy from 2.1's setup, already
      on a purchase line. Second, `create_publisher_for_variant` on a variant
      already linked to another 出版社. Each reply should be JSON with `code`
      `55000` and the Japanese DETAIL or MESSAGE unchanged, not
      `Something went wrong`. It checks the reply's shape only, so it is cheap
      beside 2.1.
- [x] 2.3 In `tests/deploy/test_compose.py`, assert that `rest` has
      `LANG: C.UTF-8` (D4). Red.

## 3. The fix

- [x] 3.1 In `deploy/compose.yaml`, add `LANG: C.UTF-8` to `rest.environment`,
      with a comment citing #488 and D1 (PostgREST's 5xx log line on an ASCII
      stderr). 2.1–2.3 go green.
- [x] 3.2 Red check for 2.1: remove only the `LANG` line, marked
      `# DISABLED FOR RED CHECK`, and rerun 2.1. Expect it to fail on
      「オフライン」. Restore the line, then
      `grep -rn "DISABLED FOR RED CHECK" deploy tests` should find nothing.

## 4. Deploy notes

- [x] 4.1 Add `deploy/README.md` step 34, "Refusals with Japanese text" (D5):
      `deploy:tunnel`, then `deploy:sync` (Mac). Then the OWNER, on euterpe:
      `/usr/local/bin/docker compose up -d rest`, then
      `/usr/local/bin/docker compose exec rest printenv LANG`, which should
      print `C.UTF-8`. Then the smoke test. One-line commands.

## 5. Verify

- [x] 5.1 Run the new stack test alone (`STACK_WORKERS=1`), then the whole of
      `test_shop_stack.py`, then `mise run check:stack`.
- [x] 5.2 Run `uv run --locked pytest -q`, `mise run check` and
      `mise exec -- openspec validate purchase-refusals --strict`.
- [x] 5.3 Add a scenario → test table below, covering every scenario in both
      deltas.

## Scenario → test map

| Capability          | Scenario                                               | Test                                                                                                                    |
| ------------------- | ------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------- |
| platform/api-access | A 55000 refusal with a Japanese DETAIL keeps its code  | `tests/deploy/test_shop_stack.py::test_refusals_with_japanese_text_keep_their_code` (record_purchase half)              |
| platform/api-access | A 55000 refusal with a Japanese message keeps its code | `tests/deploy/test_shop_stack.py::test_refusals_with_japanese_text_keep_their_code` (create_publisher_for_variant half) |
| client/shopping-pwa | Queue survives a relaunch                              | `tests/deploy/test_shop_stack.py::test_queue_survives_relaunch`                                                         |
| client/shopping-pwa | Partial failure keeps the rest                         | `tests/deploy/test_shop_stack.py::test_partial_replay`                                                                  |
| client/shopping-pwa | Serialization failure retried                          | `tests/deploy/test_shop_stack.py::test_40001_retried`                                                                   |
| client/shopping-pwa | Refused write kept for attention                       | `tests/deploy/test_shop_stack.py::test_refused_write_attention`                                                         |
| client/shopping-pwa | A refused purchase reaches 要確認, not offline         | `tests/deploy/test_shop_stack.py::test_refused_purchase_reaches_attention`                                              |
| client/shopping-pwa | A 新刊 decision made offline is queued                 | `tests/deploy/test_shop_stack.py::test_triage_offline_decision_queued`                                                  |

The setting itself: `tests/deploy/test_compose.py::test_rest_logs_utf8`.
