# Tasks: shop-card-edit

One item per plan task (`plan.md`).

## 1. Gates

- [x] 1.1 Gate 1: owner approves the proposal and spec delta (2026-12-24)
- [x] 1.2 Gate 2: owner approves the design (2026-12-24)
- [x] 1.3 Gate 3: owner approves the plan and this list (2026-12-24, with three
      fixes)

## 2. Implementation (red first)

- [ ] 2.1 The note, rating and pending_status writes, with unit tests (plan
      Task 1)
- [ ] 2.2 The editor sheet, opening it, and status (plan Task 2)
- [ ] 2.3 In the cart, and pending copies (plan Task 3)
- [ ] 2.4 メモ, on the sheet and the card (plan Task 4)
- [ ] 2.5 成人指定, with the unchecked confirm (plan Task 5)
- [ ] 2.6 Undo, leaving the list, and a copy gone while open (plan Task 6)

## 3. Verify

- [ ] 3.1 Checks, check:stack, the scenario → test table and the #423 labels
      (plan Task 7)
- [ ] 3.2 Deployed to euterpe (`deploy:sync`), smoke passes
- [ ] 3.3 Gate 4 on the iPhone, including: メモ focused, 保存 visible above the
      keyboard
- [ ] 3.4 Archive with `/opsx:archive`
