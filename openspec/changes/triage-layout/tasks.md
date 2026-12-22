# Tasks: triage-layout

One item per `plan.md` task (docs/workflow.md step 3), tests first in each.

## 1. Measure

- [x] 1.1 The owned cover total measured (owner's query, local estimate) and
      recorded in D9 (plan Task 1)

## 2. Schema

- [x] 2.1 `discovery_candidates`, `isbn_holding`, `shop_add_state` with columns
      appended; `isbn_lookup` recreated with its grants; pgTAP 410; `manga.sql`
      (plan Task 2)

## 3. Pure rules

- [x] 3.1 `candidates.js` (order, 百合を先に, folds, 巻次 range, release dates)
      and `addSection` (7 days); bun tests (plan Task 3)

## 4. Sections

- [x] 4.1 新刊 in three sections: 要確認 with bands, 追加した資料 as rows, 候補;
      sticky headings (plan Task 4)

## 5. Candidates

- [x] 5.1 Candidates as the shop's cards, grouped by 出版社 › シリーズ, folded
      at 3 or more (plan Task 5)

## 6. Sort

- [x] 6.1 The sort menu: 新しい順, 古い順, 百合を先に, remembered (plan Task 6)

## 7. Owned images

- [ ] 7.1 An owned result's cover and mark; 「表紙を保存」, the room check and
      the prune rule (plan Task 7)

## 8. Verify

- [ ] 8.1 Every check, the scenario → test map, the PR body and Gate 4's device
      steps (plan Task 8)
