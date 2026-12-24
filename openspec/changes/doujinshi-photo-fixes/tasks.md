# Tasks

Light path: no `plan.md`. `design.md` is the design. The spec delta is the
authority, so if a task and the delta disagree, fix the task. Scenario names are
the delta's `#### Scenario:` titles.

No migration, no NDL request.

## 1. Gate

- [x] 1.1 Owner approves the proposal, spec delta, design and tasks together
      (2026-12-24: "include 517").

## 2. Implementation (red first)

- [x] 2.1 **Capture Storage's reply to an expired token** from the local stack
      (read-only), and save it beside `storage_duplicate.json` as a fixture
      (design Risks). If it answers "403", adjust D3 before 2.3.
- [x] 2.2 **Stack tests, red,** in `tests/deploy/test_shop_doujinshi_entry.py`:
  - "A second tap blurs it again" in `test_photo_blur`;
  - "A photo lost before sending": delete the photo from IndexedDB, send, and
    check the app's message and that no cover item is queued;
  - the kept 403 → auth behaviour (#516 withdrawn, design D3):
    `test_photo_upload_retried`'s first upload gets Storage's live RLS reply
    (400 with `statusCode` "403"), and the cover stays queued, not in 要確認;
  - #513: dismiss the refused entry while its cover's replay is held by a routed
    upload, then release the upload; check there is no cover attention row and
    no photo left.

  Each fails on today's code, except the first and the 403 pin, which pin
  existing behaviour.

- [x] 2.3 **The app (D2, D4; D3 keeps 403 as auth):** entry-form.js, sync.js,
      i18n.js (`entry.photoLost`, in ja and en), `mise run shop:version`. The
      tests in 2.2 pass. Red check per fix: disable only that fix, see its test
      fail, restore, and grep for the marker.
- [x] 2.4 **#518, #519 (D5).** `mise run db:test` passes, and 110 still fails
      for an `attach_doujinshi_other` name. Show that with a throwaway
      migration, not committed.
- [x] 2.5 **#517:** `test_attach_cover_first_is_main_race` in
      `tests/tooling/test_concurrency.py`, built on `_race`: session 1 attaches
      a cover to a 同人誌 with none and holds its transaction; session 2
      attaches another and waits on the row lock (`_waiting_on_lock`); session 1
      commits; both succeed, the 同人誌 has two covers, and exactly one is main,
      session 1's. Red check: drop only the `FOR UPDATE` in a throwaway copy of
      the function, and see the test fail (two mains are refused by the unique
      index, so expect session 2's 23505), then discard it.
- [ ] 2.6 Post the two labels to #423 (the dispatching session).

## 3. Verify

- [ ] 3.1 `STACK_WORKERS=1 mise run check:stack`;
      `uv run --locked pytest tests/app -q`; `mise run db:test`;
      `mise run check`;
      `mise exec -- openspec validate doujinshi-photo-fixes --strict`.
- [ ] 3.2 A scenario → test table in the PR, for the 3 new scenarios and the
      changed ones.
- [ ] 3.3 Gate 4 on the iPhone after `deploy:sync`: the second tap re-blurs.
- [ ] 3.4 Archive with `/opsx:archive`.
