# Tasks

One item per `plan.md` task (docs/workflow.md step 3).

## 1. Schema

- [x] 1.1 出版社 name variants, the name view, link and create, kept variant,
      backfill (plan Task 1)
- [x] 1.2 Separate-work and edition-run choices, `kept_add_offers`,
      `shop_add_state` columns (plan Task 2)
- [x] 1.3 `apply_add` edition types and the ISBN-less 体現形, awaiting NDL, make
      from the book (reusing an ISBN-less 体現形, warning on a 出版社
      disagreement), the add warnings table, snapshot views, `manga.sql` (plan
      Task 3)

## 2. Worker

- [x] 2.1 A title match is confirmed by the label or the 出版社 (#292; plan
      Task 4)
- [x] 2.2 The add processor matches through variants, takes the owner's work
      choice and warns on a 出版社-only match (plan Task 5)
- [x] 2.3 The awaiting-NDL lookup in the add tick (plan Task 6)
- [x] 2.4 Discovery classifies through the names and records variants (plan
      Task 7)

## 3. App

- [x] 3.1 Kept-add actions, forms, variant list, outbox kinds and warning lines
      in the shop app (plan Task 8)

## 4. Verify and deploy

- [x] 4.1 Stack tests, the deploy/README step (step 25), the scenario → test map
      (plan Task 9; the map is in `plan.md`, and names a test for all 93
      scenarios, each checked to exist)
