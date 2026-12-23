# Tasks

Full path. Gate 1 and Gate 2 approved by the owner on 2026-12-23; `plan.md` is
for Gate 3. One box per plan task. The spec delta is the authority, so if a task
and the delta disagree, fix the task. Scenario names are the delta's
`#### Scenario:` titles.

Size: about 5.5 hours. No schema change, no NDL request.

## 1. Gates

- [x] 1.1 Gate 1: proposal and spec delta approved (owner, 2026-12-23)
- [x] 1.2 Gate 2: design approved (owner, 2026-12-23)
- [x] 1.3 Gate 3: `plan.md` approved (owner, 2026-12-23)

## 2. Implementation (plan tasks)

- [x] 2.1 Stack tests default to 1024 × 768; every 新刊 and 要確認 stack test
      still passes (plan Task 1)
- [x] 2.2 The split layout and compact rows at 1100 px:
      `test_triage_split_layout` (first part) and `test_header_names_the_view`
      (plan Task 2)
- [x] 2.3 The choice and the candidate pane: `test_triage_split_layout`,
      `test_triage_split_choice` (its reloads), and the split assertions in
      `test_triage_empty_list_says_so`,
      `test_triage_list_cleared_when_session_drops` and
      `test_triage_offline_says_so_and_reloads_on_reconnect` (plan Task 3)
- [x] 2.4 Deciding from the pane: `test_triage_split_choice`, and the split pass
      in `test_triage_decisions_set_status` (plan Task 4)
- [x] 2.5 要確認 items in the pane: the split passes in
      `test_kept_adds_ask_for_owner`, `test_publisher_variants_listed` and
      `test_kept_add_actions_offline` (plan Task 5)
- [x] 2.6 The keyboard: `test_triage_split_choice`, and the dialog keys in
      `test_kept_add_actions_offline` (plan Task 6)

## 3. Verify and ship

- [x] 3.1 Format, check, `tests/app`, `openspec validate --strict`, the whole
      stack suite with `STACK_WORKERS=1`, and the scenario map checked (plan
      Task 7)
- [x] 3.2 Deploy note (`deploy:sync` only, no README section) and the Gate 4
      checklist on the owner's iPad (plan Task 8)

- [x] 3.3 Gate 4 answer: a release date carries its year in the rows, the pane
      and one-column cards: `test_release_label`, `test_triage_split_layout` and
      `test_triage_groups_and_folds`

## Scenario → test map

| Scenario                              | Test                                                                   | Task |
| ------------------------------------- | ---------------------------------------------------------------------- | ---- |
| An iPad held landscape                | test_triage_split_layout                                               | 2.2  |
| A row's edition and missing date      | test_triage_split_layout (新装版 row, 未定 row)                        | 2.2  |
| An iPad held portrait                 | test_triage_split_layout (1024; 1099 and 1100)                         | 2.2  |
| Turned while a candidate is chosen    | test_triage_split_layout (1366, 1024, 1366)                            | 2.3  |
| A folded work chosen by a tap         | test_triage_split_layout (fold tap)                                    | 2.3  |
| Other views keep one column           | test_header_names_the_view (1180)                                      | 2.2  |
| A tap shows a candidate               | test_triage_split_layout (tap on 未定, on 新装)                        | 2.3  |
| Deciding from the pane                | test_triage_split_choice                                               | 2.4  |
| 見送り asks first in the pane         | test_triage_split_choice (cancelled, then confirmed)                   | 2.4  |
| A pane tap that spans a reload        | test_triage_decisions_set_status (1180 pass, via _press_across_reload) | 2.4  |
| A kept add in the pane                | test_kept_adds_ask_for_owner (1180 pass)                               | 2.5  |
| Shown with nothing chosen             | test_triage_split_layout (first show)                                  | 2.3  |
| Nothing listed                        | test_triage_empty_list_says_so (1180 assertion)                        | 2.3  |
| The next one is chosen                | test_triage_split_choice                                               | 2.4  |
| The last one decided                  | test_triage_split_choice                                               | 2.4  |
| Inside an open fold                   | test_triage_split_choice                                               | 2.4  |
| The next item is a closed fold        | test_triage_split_choice                                               | 2.4  |
| A name linked from the pane           | test_publisher_variants_listed (1180 pass, N1 to N3)                   | 2.5  |
| A kept add withdrawn offline          | test_kept_add_actions_offline (1180 pass, K1 to K3)                    | 2.5  |
| A sync keeps the choice and the place | test_triage_split_layout (insert above, 同期)                          | 2.3  |
| Chosen again after a relaunch         | test_triage_split_choice (reload, fold reopened)                       | 2.3  |
| Decided elsewhere meanwhile           | test_triage_split_choice (DB update, reload)                           | 2.3  |
| ↓ moves the choice                    | test_triage_split_choice (_split_keys)                                 | 2.6  |
| A key decides                         | test_triage_split_choice (_split_keys: L; IME and ⌘L/⌃D do nothing)    | 2.6  |
| A held key decides once               | test_triage_split_choice (_split_keys: held L; bounced L; double tap)  | 2.6  |
| ↓ onto a closed fold                  | test_triage_split_choice (_split_keys)                                 | 2.6  |
| Typing in a form                      | test_kept_add_actions_offline (keys in the 本から作成 dialog)          | 2.6  |
| Touch alone                           | test_triage_split_choice (調べる by tap)                               | 2.4  |
