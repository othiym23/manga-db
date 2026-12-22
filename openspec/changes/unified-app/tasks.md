# Tasks: unified-app

One item per `plan.md` task (docs/workflow.md step 3), tests first in each.

## 1. Schema

- [x] 1.1 `candidate_decision`, `copy_release`, `decide_candidate`,
      `release_pending_copies` re-created; pgTAP 400; `manga.sql`; the aal1
      refusal (plan Task 1)

## 2. The outbox kind

- [x] 2.1 The `triage` kind in `sync.js`: replay, local apply and re-apply
      joined per transaction, `SETTLED`, `classifyError`, the 要確認 text (plan
      Task 2)

## 3. The view

- [x] 3.1 新刊 as a view of the shop app, with its ☰ entry, styles, labels and
      precache (plan Task 3)

## 4. Decisions

- [x] 4.1 Decisions from the cards through the outbox (plan Task 4)

## 5. Reopen rule

- [x] 5.1 Reopening on 新刊, and `/shop/#triage` (plan Task 5)

## 6. Adds

- [x] 6.1 The adds and 出版社 names moved into 新刊 (#379; plan Task 6)
- [x] 6.2 The view the owner sees is named 「新刊」 / "Newly published" (plan
      Task 6b); internal names such as `triage` are unchanged

## 7. Sign-in tests

- [x] 7.1 The triage page's sign-in and loader tests retargeted onto the shop
      (plan Task 7)

## 8. The moved page

- [x] 8.1 `/triage/` as the moved page; staging, icons and the smoke check
      (#318; plan Task 8)

## 9. Deploy

- [x] 9.1 `migrate.py --check`, `deploy:migrated` before `deploy:sync`, and
      `deploy/README.md` steps 13 and 29 (plan Task 9)

## 10. Verify

- [ ] 10.1 Every check, the scenario → test map, the PR body and Gate 4's device
      steps (plan Task 10)
