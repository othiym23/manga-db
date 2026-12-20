# Tasks

Light path: these tasks are the plan (no `plan.md`). Each group writes its tests
first, sees them fail for the right reason (disable only the fix for the red
check), then implements. Hours are the work itself; machine time for `db:test`
and `check:stack` is not counted. Required: about 6.8 hours (groups 1–8). The
six original issues come to about 3.5 hours; #331 adds about 2 hours, #333 about
0.5, #332 about 0.3 and the duplicate values about 0.25. Optional group 9 (the
Amazon cover) adds about 1 hour, done only if time allows before the trip.

Work in `../manga-db-workspaces/shop-adds-polish`. No NDL request, nothing on
euterpe, no `op`, and no `.env`. The tasks follow the owner's answers of
2026-12-19 (`design.md`, at the end). The only network request any task makes is
task 9.1's one live Amazon request, and only if group 9 is done.

## 1. The record on a kept add: schema (#331; 1 h)

- [x] 1.1 pgTAP first, in `supabase/tests/310_add_processing.test.sql` next to
      "keep_add names the matching 出版社". The assertions: `keep_add(…, found)`
      writes `shop_add_found` and `shop_add_state.found` shows
      `{title, creators, 出版者}`; a repeat replaces it; `found` NULL removes
      it; `retry_add` leaves it; and `authenticated` gets 42501 on INSERT and
      UPDATE of `shop_add_found`. Update `plan()`. Verify: `mise run db:test`
      fails only on these assertions. (0.25 h)
- [x] 1.2 Migration `supabase/migrations/2026122100xxxx_shop_add_found.sql`
      (D1). It adds the table with the audit trigger, `COMMENT ON TABLE` and
      column comments citing this change; drops and recreates `keep_add` with
      `found jsonb DEFAULT NULL`, keeping its owner, comment and grants; appends
      `found` to `shop_add_state` and updates its comment; and adds the grants.
      Then `mise run db:dump`. Verify: `mise run db:test` green, including the
      harness (natural key, FD lines, no nullable column), and
      `mise run check:sql` clean. (0.75 h)

## 2. The record on a kept add: worker (#331; 0.5 h)

- [x] 2.1 Tests first in `tests/discover/test_adds.py`.
      `test_adds_publishers_named` asserts the kept add's `found`: title with
      volume, creator without dates, and 出版者 naming both publishers; after
      the chosen-出版社 pass it is still there.
      `test_adds_not_found_retried_after_a_week` seeds `found` and asserts the
      re-keep clears it. Verify: both fail on `found`. (0.15 h)
- [x] 2.2 `scripts/discover/adds.py` (D2): `_Keep` carries `found`. `_decision`
      attaches the one record to any keep raised inside `describe`, and `_keep`
      passes it to `keep_add`. Update the module docstring. Verify:
      `uv run --locked pytest tests/discover/test_adds.py` green;
      `mise run check` clean. (0.35 h)

## 3. The add card (#331, #326, #327; 1 h)

- [x] 3.1 Test first. `test_kept_adds_ask_for_owner` seeds its ambiguous add
      with `found` (`keep_add(…, '2 publishers', ARRAY[…], '{…}'::jsonb)`) and
      asserts the following: the `.found` lines show the title, creator and
      出版者; the item doesn't contain "publishers"; `.choices` holds 2 buttons;
      `.actions` holds `retry` without `primary` and `withdraw`; and buttons in
      `.choices` share one computed height, as do those in `.actions`. The
      bought and title_only check becomes `[["retry"], ["withdraw"]]`. Verify:
      the test fails on these assertions. (0.25 h)
- [x] 3.2 `app/shop/adds.js`: `knownAdds` carries `found`; `renderAdds` adds the
      `.found` block (D3) and leaves out `.detail` when the add names two or
      more 出版社 (D4); `ownerNodes` splits `.choices` from `.actions`, with
      `retry` not `primary` (D5). Add `shop.css` rules for `.found` and
      `.choices`. Verify: `test_kept_adds_ask_for_owner` green. (0.75 h)

## 4. Sync again while an add waits (#330; 1 h)

- [x] 4.1 New test `test_add_answer_without_sync`, with `page.clock` installed
      before the reload. An add is sent and reads 処理待ち; the test keeps it as
      `not_found` in the database and runs the clock 30 s, after which it
      reads 要確認 / 該当なし with no tap. With no add waiting, 60 s pass with
      no API request. With an add waiting and the page made hidden, 60 s pass
      with no request. Verify: it fails on the first expectation. (0.4 h)
- [x] 4.2 `app/shop/app.js` (D6): one repeat timer set after each `sync()` while
      the app is shown, visible and an add is `queued`; cleared on hidden, on
      leaving the app view, and when none waits. Update the comment on the sync
      triggers. Verify: the new test green, and `test_manual_sync` and
      `test_add_online_sent` still green. (0.6 h)

## 5. Pull down to sync (#325; 1 h)

- [x] 5.1 Test first, in `test_manual_sync` (its context with `has_touch`).
      After its 同期 part, a second add fails to send. A pull on the scan view,
      made with synthetic `TouchEvent`s past 64 px, leaves `#unsent-adds` at 1.
      The same pull on the list sends the add (0 unsent, server `queued`).
      Verify: it fails at the list pull. (0.3 h)
- [x] 5.2 `app/shop/app.js`, `index.html`, `shop.css` and `i18n.js` (D7):
      passive touch listeners, and the `#pull` strip with 「引っぱって同期」 /
      「離して同期」 and English labels. The pull calls `sync()` past 64 px, and
      is off on the scan view, with a dialog open, or when scrolled. Verify:
      `test_manual_sync` green. (0.7 h)

## 6. The camera light (#332; 0.3 h)

- [x] 6.1 Test first. Rename `test_camera_asked_once_per_launch` to
      `test_camera_off_away_from_scan`: right after leaving the scan view every
      track is `ended`, and opening it again makes a new `getUserMedia` call.
      Rewrite its comment (#332 replaces #277). Verify: it fails on `ended`.
      (0.1 h)
- [x] 6.2 `app/shop/app.js` `showPanel` calls `stopCamera()` off the scan view;
      `app/shop/scan.js` stops a stream that arrives off the scan view instead
      of keeping it disabled, and keeps `pauseCamera` for the hidden page only
      (D10). Update the comments that promise one request per launch. Verify:
      the test green. (0.2 h)

## 7. Layout and labels (#328, #333, #329; 1 h)

- [x] 7.1 Tests first. `test_isbn_not_truncated_320px` seeds one kept add and
      asserts that, at 320 px, each `#queue` item and `#send` are one line high
      (`getBoundingClientRect().height` below 1.5 × the computed line-height, or
      the 44 px control height for `#send`). It also asserts that the header's
      buttons share one height, as do `#queue`'s and the scan view's ISBN row's.
      `test_scan_wanted_online` asserts the result card's `.status` has
      `border-top-width` `0px` and a transparent background.
      `test_language_toggle` asserts that `addState.queued` and `status.queued`
      differ in both languages, and that English reads "Waiting for lookup".
      Verify: each fails on its new assertion. (0.3 h)
- [x] 7.2 `app/shop/shop.css` (D8, D9): the control tokens in `:root` and the
      base `button` rule, with per-control sizes removed; the `#queue` wrap and
      nowrap; `.card .status` as text, keeping `--accent-text`. In
      `app/shop/i18n.js`, `addState.queued` becomes "Waiting for lookup" (D11).
      Verify: the three tests green, and the theme checks still green
      (`tests/app/test_app_theme.py`, and `test_launch_offline_shows_cache`,
      which runs `_check_theme_offline` on the status chip). (0.7 h)
- [x] 7.3 No duplicated values (owner's answer 5). Tests first:
      `test_scan_wanted_online` asserts the result's text holds the ISBN once
      (the card's); `test_kept_adds_ask_for_owner` gives one add a `found` title
      equal to its own title and asserts it shows once. Then `renderResult`
      (`app/shop/scan.js`) adds its ISBN line only when no card follows, and
      `renderAdds` skips a record title equal to the add's own after NFKC and
      white-space folding (D3). Verify: both tests green. (0.25 h)

## 8. Deploy step and verification (0.75 h)

- [x] 8.1 `deploy/README.md` step 18, "Shop adds polish" (design, Migration
      Plan): migrate (dry run, then real), `deploy:sync`, the worker rebuild,
      then the on-device checks (再照会 on 9784825101210, no-tap update, pull,
      the camera light out as soon as the owner leaves the scan view). One line
      per command. Verify: `mise run check:md-lint -- deploy/README.md`. (0.25
      h)
- [x] 8.2 Verify the whole change: `mise run format`, `mise run check`,
      `mise run db:test`, `uv run --locked pytest`, and `mise run check:stack`.
      Write the scenario → test table for every `#### Scenario:` in both spec
      deltas into the PR body. If group 9 was not done, first delete the
      requirement "An add's cover, when shown, is never stored" from the
      shopping-pwa delta (D13). Then run
      `mise exec -- openspec validate shop-adds-polish --strict`. Verify: all
      green, and the table has no gaps. (0.5 h) Done: the owner approved Gate 4
      on 2026-12-20 (comment on #336); the record display on a kept add is
      deferred to #350.

## 9. Optional, if time allows: an Amazon cover on add cards (answer 2; 1 h)

Done only if groups 1–8 are merged-ready with time to spare before the trip.
Otherwise leave these boxes empty, say so in the PR, and file a follow-up.

- [x] 9.1 Confirm the source (D13; `~/.claude/rules/live-api-shapes.md`). The
      owner made the live GETs with curl on 2026-12-20, using the legacy pattern
      `https://images-na.ssl-images-amazon.com/images/P/<ISBN-10>.09.LZZZZZZZ.jpg`:
      4088725093 gave 200, `image/jpeg`, 61608 bytes, 299 × 475 px, no redirect,
      so the pattern holds; 4825101210 (the ISBN first named here) and a made-up
      ISBN-10, 4999999994, each gave 200, `image/gif`, 43 bytes, 1 × 1, the
      host's placeholder. The repository is public, so no real cover is
      committed: `tests/deploy/make_cover_fixtures.py` writes a plain 299 × 475
      JPEG and the 43-byte 1 × 1 GIF89a to `tests/deploy/fixtures/`, and its
      comments and the stack test's record the live facts. Verify: two fixtures,
      the placeholder's size noted. (0.25 h)
- [x] 9.2 Test first, in `test_kept_adds_ask_for_owner`, with the Amazon host
      routed to the fixtures (no network). Online, the add with ISBN
      9784088725093 shows the cover in its fixed box. The no-cover fixture
      leaves no visible image and the same card height. Offline, no request
      reaches the host. `caches` holds no Amazon URL, and `sw.js`'s precache
      list has none. Verify: it fails on the first expectation. (0.25 h)
- [x] 9.3 `app/shop/adds.js` and `shop.css`: ISBN-13 (978) to ISBN-10, and a
      lazy, no-referrer `<img>` in a fixed 52 × 74 px box, set only when online.
      `onerror` or `naturalWidth <= 1` hides it. A 979 ISBN gets no image.
      Verify: the test green; `mise run check` clean. (0.5 h)

## 10. Sync feedback and the last sync's time (D15; owner, 2026-12-20; 1 h)

- [x] 10.1 Tests first, in `test_manual_sync`: the texts written to `#pull`
      after
      同期 (「同期中…」, 「同期しました」) and after a pull (「引っぱって同期」,
      「離して同期」, 「同期中…」, 「同期しました」), each once; `#last-sync`
      reads 「最終同期 hh:mm」 and keeps its text across a reload with every API
      request aborted;
      offline, 同期 shows 「同期できませんでした（オフライン）」; a stored time
      from yesterday 07:47 shows its date; the spinner's animation is
      `pull-spin`, and `none` under reduced motion.
      `test_isbn_not_truncated_320px` adds `#last-sync` to its one-line checks.
      Verify: both fail on their new assertions. (0.3 h)
- [x] 10.2 `app/shop/app.js`, `index.html`, `shop.css`, `i18n.js` (D15):
      `sync({ feedback })` and the strip's states, the spinner and its
      reduced-motion rule, `#last-sync` stored in `prefs`. Verify: both tests
      green; `mise run shop:version`; `uv run --locked pytest tests/app`;
      `mise run check`. (0.5 h)
- [x] 10.3 `deploy/README.md` step 18: 18.4 expects no `adds:` line until an add
      is due; 18.5 says the record shows only on an add NDL finds with two
      出版社 (9784825101210 is settled); a new 18.6 for this fix (`deploy:sync`
      only, then the phone checks). Verify:
      `mise run check:md-lint -- deploy/README.md`;
      `mise exec -- openspec validate shop-adds-polish --strict`. (0.2 h)
