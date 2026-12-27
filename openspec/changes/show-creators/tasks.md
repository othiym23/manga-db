# Tasks: show-creators

Light path: no `plan.md`. The spec deltas are the authority. Tests come first:
each group's tests are written and seen to fail before the code. One PR.

## 1. The views

- [x] 1.1 pgTAP: every scenario of "A volume's creators for display".
- [x] 1.2 Migration: the credit id on `体現形_関連`, `manifestation_creators`,
      `creators` on the four views and `isbn_lookup`, grants and comments (D1,
      D2). `mise run db:dump`.
- [x] 1.3 `EXPLAIN ANALYZE` of the four views on about 3,000 generated copies,
      before and after, reported in the PR.

## 2. The cards

- [x] 2.1 Unit tests for the formatting: comma form, Latin names, a reading that
      repeats the name (D3).
- [x] 2.2 Stack tests (WebKit): every scenario of "Volume listings name their
      creators" and the changed scenarios of "Cards show every value in full".
- [x] 2.3 `creators.js`, `lists.js`, `search.js`, `scan.js`, `edit.js`,
      `shop.css`, `i18n.js` (D3, D4).

## 3. 新刊

- [x] 3.1 Stack tests: every scenario of "Candidates name their creators".
- [x] 3.2 `triage.js` (D4).

## 4. Finish

- [ ] 4.1 `mise run shop:version`; `mise run check`, `mise run db:test` and the
      stack tests pass.
- [ ] 4.2 Scenario → test table on the change issue (#550).
- [ ] 4.3 Owner deploys from the laptop (`deploy:migrate`, then `deploy:sync`).
- [ ] 4.4 Gate 4: owner checks it on the iPhone.
