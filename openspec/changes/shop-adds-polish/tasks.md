# Tasks

Light path: these tasks are the plan (no `plan.md`). Each group writes its tests
first, sees them fail for the right reason (disable only the fix for the red
check), then implements. Hours are the work itself; machine time for `db:test`
and `check:stack` is not counted. Total: about 6.75 hours. The six original
issues come to about 3.5 hours; #331 adds about 2 hours, and #332 and #333 about
0.5 hours each.

Work in `../manga-db-workspaces/shop-adds-polish`. No NDL request, nothing on
euterpe, no `op`, and no `.env`. Owner questions 1–3 are assumed answered as
recommended in `design.md`.

## 1. The record on a kept add: schema (#331; 1 h)

- [ ] 1.1 pgTAP first, in `supabase/tests/310_add_processing.test.sql` next to
      "keep_add names the matching 出版社". The assertions: `keep_add(…, found)`
      writes `shop_add_found` and `shop_add_state.found` shows
      `{title, creators, 出版者}`; a repeat replaces it; `found` NULL removes
      it; `retry_add` leaves it; and `authenticated` gets 42501 on INSERT and
      UPDATE of `shop_add_found`. Update `plan()`. Verify: `mise run db:test`
      fails only on these assertions. (0.25 h)
- [ ] 1.2 Migration `supabase/migrations/2026122100xxxx_shop_add_found.sql`
      (D1). It adds the table with the audit trigger, `COMMENT ON TABLE` and
      column comments citing this change; drops and recreates `keep_add` with
      `found jsonb DEFAULT NULL`, keeping its owner, comment and grants; appends
      `found` to `shop_add_state` and updates its comment; and adds the grants.
      Then `mise run db:dump`. Verify: `mise run db:test` green, including the
      harness (natural key, FD lines, no nullable column), and
      `mise run check:sql` clean. (0.75 h)

## 2. The record on a kept add: worker (#331; 0.5 h)

- [ ] 2.1 Tests first in `tests/discover/test_adds.py`.
      `test_adds_publishers_named` asserts the kept add's `found`: title with
      volume, creator without dates, and 出版者 naming both publishers; after
      the chosen-出版社 pass it is still there.
      `test_adds_not_found_retried_after_a_week` seeds `found` and asserts the
      re-keep clears it. Verify: both fail on `found`. (0.15 h)
- [ ] 2.2 `scripts/discover/adds.py` (D2): `_Keep` carries `found`. `_decision`
      attaches the one record to any keep raised inside `describe`, and `_keep`
      passes it to `keep_add`. Update the module docstring. Verify:
      `uv run --locked pytest tests/discover/test_adds.py` green;
      `mise run     check` clean. (0.35 h)

## 3. The add card (#331, #326, #327; 1 h)

- [ ] 3.1 Test first. `test_kept_adds_ask_for_owner` seeds its ambiguous add
      with `found` (`keep_add(…, '2 publishers', ARRAY[…], '{…}'::jsonb)`) and
      asserts the following: the `.found` lines show the title, creator and
      出版者; the item doesn't contain "publishers"; `.choices` holds 2 buttons;
      `.actions` holds `retry` without `primary` and `withdraw`; and buttons in
      `.choices` share one computed height, as do those in `.actions`. The
      bought and title_only check becomes `[["retry"],     ["withdraw"]]`.
      Verify: the test fails on these assertions. (0.25 h)
- [ ] 3.2 `app/shop/adds.js`: `knownAdds` carries `found`; `renderAdds` adds the
      `.found` block (D3) and leaves out `.detail` when the add names two or
      more 出版社 (D4); `ownerNodes` splits `.choices` from `.actions`, with
      `retry` not `primary` (D5). Add `shop.css` rules for `.found` and
      `.choices`. Verify: `test_kept_adds_ask_for_owner` green. (0.75 h)

## 4. Sync again while an add waits (#330; 1 h)

- [ ] 4.1 New test `test_add_answer_without_sync`, with `page.clock` installed
      before the reload. An add is sent and reads 処理待ち; the test keeps it as
      `not_found` in the database and runs the clock 30 s, after which it
      reads 要確認 / 該当なし with no tap. With no add waiting, 60 s pass with
      no API request. With an add waiting and the page made hidden, 60 s pass
      with no request. Verify: it fails on the first expectation. (0.4 h)
- [ ] 4.2 `app/shop/app.js` (D6): one repeat timer set after each `sync()` while
      the app is shown, visible and an add is `queued`; cleared on hidden, on
      leaving the app view, and when none waits. Update the comment on the sync
      triggers. Verify: the new test green, and `test_manual_sync` and
      `test_add_online_sent` still green. (0.6 h)

## 5. Pull down to sync (#325; 1 h)

- [ ] 5.1 Test first, in `test_manual_sync` (its context with `has_touch`).
      After its 同期 part, a second add fails to send. A pull on the scan view,
      made with synthetic `TouchEvent`s past 64 px, leaves `#unsent-adds` at 1.
      The same pull on the list sends the add (0 unsent, server `queued`).
      Verify: it fails at the list pull. (0.3 h)
- [ ] 5.2 `app/shop/app.js`, `index.html`, `shop.css` and `i18n.js` (D7):
      passive touch listeners, and the `#pull` strip with 「引っぱって同期」 /
      「離して同期」 and English labels. The pull calls `sync()` past 64 px, and
      is off on the scan view, with a dialog open, or when scrolled. Verify:
      `test_manual_sync` green. (0.7 h)

## 6. The camera light (#332; 0.5 h)

- [ ] 6.1 Test first. `test_camera_asked_once_per_launch` installs `page.clock`
      before its reload. It leaves the scan view, runs 10 s (tracks live and
      disabled), and returns (no new `getUserMedia` call). It leaves again and
      runs 31 s, after which every track is `ended`. Opening the scan view then
      asks again. Update its comment (#277 and #332). Verify: it fails on
      `ended`. (0.2 h)
- [ ] 6.2 `app/shop/scan.js` (D10): `pauseCamera` starts a 30 s release timer
      that calls `stopCamera`; `startCamera` and `resumeStream` clear it. Update
      the comments in `scan.js` and in `showPanel` (`app.js`) that say the light
      goes out. Verify: the test green. (0.3 h)

## 7. Layout and labels (#328, #333, #329; 1 h)

- [ ] 7.1 Tests first. `test_isbn_not_truncated_320px` seeds one kept add and
      asserts that, at 320 px, each `#queue` item and `#send` are one line high
      (`getBoundingClientRect().height` below 1.5 × the computed line-height, or
      the 44 px control height for `#send`). It also asserts that the header's
      buttons share one height, as do `#queue`'s and the scan view's ISBN row's.
      `test_scan_wanted_online` asserts the result card's `.status` has
      `border-top-width` `0px` and a transparent background.
      `test_language_toggle` asserts
      `t("addState.queued") !==     t("status.queued")` in both languages, and
      "Waiting for lookup" in English. Verify: each fails on its new assertion.
      (0.3 h)
- [ ] 7.2 `app/shop/shop.css` (D8, D9): the control tokens in `:root` and the
      base `button` rule, with per-control sizes removed; the `#queue` wrap and
      nowrap; `.card .status` as text, keeping `--accent-text`. In
      `app/shop/i18n.js`, `addState.queued` becomes "Waiting for lookup" (D11).
      Verify: the three tests green, and the theme checks still green
      (`tests/app/test_app_theme.py`, and `test_launch_offline_shows_cache`,
      which runs `_check_theme_offline` on the status chip). (0.7 h)

## 8. Deploy step and verification (0.75 h)

- [ ] 8.1 `deploy/README.md` step 18, "Shop adds polish" (design, Migration
      Plan): migrate (dry run, then real), `deploy:sync`, the worker rebuild,
      then the on-device checks (再照会 on 9784825101210, no-tap update, pull,
      the camera light out within 30 s). One line per command. Verify:
      `mise run check:md-lint -- deploy/README.md`. (0.25 h)
- [ ] 8.2 Verify the whole change: `mise run format`, `mise run check`,
      `mise run db:test`, `uv run --locked pytest`, and `mise run check:stack`.
      Write the scenario → test table for every `#### Scenario:` in both spec
      deltas into the PR body.
      `mise exec -- openspec validate shop-adds-polish     --strict`. Verify:
      all green, and the table has no gaps. (0.5 h)
