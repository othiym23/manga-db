# Tasks: cover-attach

One item per task in `plan.md`.

## 1. The migration

- [x] 1.1 `cover_fetch` with its trigger, the role `cover_fetcher`, the view
      `cover_gaps` and `attach_main_cover`, with pgTAP 420 and `manga.sql`

## 2. The fetcher

- [x] 2.1 `scripts/fetch`: the guards, the pinned fetch and the queue loop, with
      `tests/fetch`

## 3. Deploy and the stack's fixtures

- [x] 3.1 The `fetcher` service, the `/desk/` handler and mount, staging and
      sync, the smoke check, the README step, and the stack's `image_host`

## 4. The page's list

- [x] 4.1 `/desk/covers/`: sign-in, the chips, the groups, the links and the
      stand-in label

## 5. Attaching and saving

- [x] 5.1 Paste and drop, browser first then the queue, the check, the size
      code, and saving

## 6. Verification

- [x] 6.1 Every check, the scenario → test map, the PR, and Gate 4 on the
      owner's machine
