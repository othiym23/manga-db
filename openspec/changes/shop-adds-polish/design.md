# Design: shop-adds-polish

Light path: this short design is approved together with the proposal, the spec
deltas and `tasks.md`, and there is no `plan.md`. That departs from the
project's config rules (brainstorming skill, plan.md, tasks named after plan
tasks), because the change is small and the trip is close (about 2026-12-25).
The owner approved #272 (`private-app-icons`) the same way on 2026-12-19.

## Context

See `proposal.md`, Why. The code as it stands on `main` (eb4bba36):

- **The worker keeps an add without its record.** `describe` reads one
  `Candidate` (`title`, `volume`, `creators`, `publisher`; `scripts/load/ndl.py`
  `Candidate`). It raises `_Keep` from `_one_publisher` (`adds.py:224-240`) or
  from later checks (edition, spin-off, several works, no volume, volume
  unclear). `_keep` calls `keep_add(id, reason, detail, publishers)`
  (`20261220000100_settle_kept_adds.sql:189-226`), and the candidate is dropped.
  `Candidate.publisher` is every `dc:publisher`, joined with " / ".
- **The add card** is `renderAdds` / `ownerNodes` in `app/shop/adds.js`. It
  shows the add's ISBN, title, note, state, reason and `detail` as given, then
  the 出版社 buttons (`publisher primary`), `retry primary` and `withdraw`, in
  one `.actions` row.
- **Sync triggers** are at `app/shop/app.js:1125-1136`: foreground, `online`,
  and 同期. Launch and every queued write sync too. `sync()` (`app.js:844`)
  sends the outbox, refreshes the snapshot and redraws (`renderQueue`, which
  already reads `knownAdds()`).
- **The camera** (`app/shop/scan.js:136-227`): `showPanel` calls `pauseCamera()`
  off the scan view (`app.js:197`), which disables the tracks and keeps the
  stream. A hidden page stops the stream after `HIDDEN_STOP_MS` (5 min). iOS
  keeps the capture session, and so the light, while the stream is held (#332).
- **Buttons** share one base rule (`shop.css:80-89`: `min-height: 44px`, padding
  `0.5rem 0.9rem`, radius 10px), but nothing stops a label from wrapping, so a
  button grows when its text breaks (同 / 期, #328). `.card .status`
  (`shop.css:308-316`) is a 0.75rem pill with an accent border.

## Goals / Non-Goals

**Goals:** the owner can choose a kept add's 出版社 from the card alone; the add
list stays current while the app is open; the card and its rows read clearly in
both languages at phone width; the camera light goes out.

**Non-goals** (beyond the proposal's): no new NDL request or NDL client (ADR-012
is unchanged); no change to which adds are kept or why; no change to the
snapshot or outbox design.

## Decisions

### D1. The record goes in a side table, `shop_add_found`, written by `keep_add` (#331)

Table `shop_add_found`:

- `shop_add_id`: primary key, references `shop_add` (RESTRICT).
- `title text NOT NULL`: the record's title, with its volume appended when NDL
  gives it separately.
- `creators text[] NOT NULL DEFAULT '{}'`: each `dc:creator` without its dates
  (`creator_name`).
- `出版者 text NOT NULL`: `Candidate.publisher` as printed, every `dc:publisher`
  included.
- `created_at`, `modified_at`, and the `update_modified_at` trigger.

All columns are NOT NULL, as ADR-006 rule 3 asks, and the primary key is the
natural key. The `COMMENT ON TABLE` cites this change. `出版者` is the
glossary's term for the publisher as printed, which `体現形.出版者` already
uses.

`keep_add` gains a fifth argument, `found jsonb DEFAULT NULL`
(`{title, creators, 出版者}`). With a value, it upserts the row. With NULL, it
deletes the row, because the add was kept without a single record. The function
is dropped and recreated in the new migration, keeping its grants (EXECUTE for
`discovery_worker` only) and its four-argument calls, which still work. Nothing
else deletes the row: `apply_add`'s adding, retry, publisher choice and
withdrawal leave it, so a 処理待ち card after 再照会 still shows the title.
Every keep without a record deletes it, `apply_add`'s `already_tracked` keep
included (that keep reads no record). `authenticated` and `discovery_worker` get
SELECT only, like `shop_add_kept_publisher`.

`shop_add_state` gets one new column at the end, `found jsonb`, built from the
row (`CREATE OR REPLACE VIEW` can only append). It is one jsonb column, like
`publishers`, because a column name may not mix English and Japanese (ADR-008),
and `found_出版者` would. The app reads `select: "*"`, so an app deployed before
the migration just shows nothing.

_Alternatives._ (a) Store the record on `shop_add_kept`. Rejected: retry deletes
the kept row, and the card would lose the title while it waits. (b) A separate
`note_add_record()` function. Rejected: it is a second write the worker could
forget, and keeping without a record must clear a stale one in the same
statement. (c) Columns for `巻次` and `issued`. Rejected for now: the volume is
appended to the title, which is what the owner reads, and `issued` doesn't help
choose a 出版社. Both would be nullable, which ADR-006 asks new tables to avoid.

### D2. The worker attaches the record to every keep raised inside `describe`

`_decision` wraps `describe(conn, record, …)`, so that a `_Keep` raised inside
it carries `found` from that one record. `_keep` passes it on. Keeps with no
single record pass NULL: `not_found`, "N records", `title_only`, an unreadable
reply, and a database refusal. The worker's `detail` strings and its report
lines are unchanged.

### D3. The card: the owner's words first, then the record's (#331)

Under the add's ISBN, title and note, the card shows the record's title, then
its creators joined with 「、」, then 出版者 as printed, as muted lines in a
`.found` block. Both titles are kept. The owner's title is what they typed,
often in another form, and it is how they recognise their own add. The record's
title is the evidence for choosing a 出版社, and when the owner typed no title
(every scanned add), it is the only title. When the two are the same after NFKC
and white-space folding, only the owner's is shown (answer 5: no duplication).

### D4. The "N publishers" detail is dropped, not rewritten (#326)

When an add names two or more 出版社, the app leaves out the `detail` line.
「出版社を選ぶ」 and one button per 出版社 already say that several matched, and
the 出版者 line (D3) says what NDL printed. Rewriting it
as 「出版社 2 社」 would repeat what the buttons show. It would also mean
parsing a worker string, or keeping a count the buttons already carry. Every
other detail is still shown as it is (owner question 4).

### D5. Choices in one row, actions in another (#327)

`ownerNodes` builds `.choices` (the 出版社 buttons, still `primary`, after the
「出版社を選ぶ」 line) and a separate `.actions` row with 再照会 (`retry`, no
longer `primary`) and 取り下げる (`withdraw`). The pastel then means "pick one
of these", and only the choices have it.

### D6. A 30 s repeat while an add waits (#330)

`renderQueue` already has `knownAdds()`. After each `sync()`, the app keeps one
timer: if the app is shown and visible, and some add has `state === "queued"`
(sent and not answered: 処理待ち), it sets `setTimeout(sync, 30_000)`. Otherwise
it clears the timer. `visibilitychange` to hidden and leaving the app view clear
it. The next sync decides again. Unsent adds are not counted, because `online`,
the foreground and 同期 already send them. An add whose owner action is queued
(送信待ち) is left to the outbox too.

Each repeat is a full snapshot refresh, the same as 同期. The worker's add tick
runs every 60 s, and a lookup takes up to a few minutes under the NDL lock, so a
wait usually costs 2–10 refreshes, only while the screen is on. There is no cap.
If the worker is down, the app polls while it is open and something waits. That
costs data and battery, and the owner can see it in 処理待ち. A busy pass
(another tab holds the lock, #314) is simply tried again 30 s later.

_Alternatives._ Realtime (Supabase's `postgres_changes`): rejected, because it
needs a websocket through the tailnet sidecar and a new exposed publication, for
one view. Back-off (30 s, 60 s, 120 s, and so on): rejected for now, because
waits are short and a fixed 30 s is easier to test.

### D7. Pull to sync with touch events, off on the scan view (#325)

Passive `touchstart`, `touchmove` and `touchend` listeners on `document`. A pull
starts only when `document.scrollingElement.scrollTop === 0`, the app view is
shown, the scan view is hidden, and no `dialog[open]` is open. A `#pull` strip
at the top of `#app` follows the finger, capped. It reads 「引っぱって同期」,
and past 64 px 「離して同期」, with English labels. Letting go past 64 px calls
the same `sync()` as 同期. No `preventDefault`: iOS's own rubber band stays. The
scan view is excluded because the gesture would fight the camera view and the
ISBN field; the 会計 board is a form, and a pull there is harmless.

_Alternative._ Pointer events. Rejected: iOS sends `pointercancel` once a native
pan starts, which is exactly the overscroll here.

### D8. The outbox row: no breaks inside an item (#328)

`#queue` gets `flex-wrap: wrap` with a row gap. Each item (the `#pending`
summary, `#unsent`, `#kept-adds`) is `white-space: nowrap`, with its label and
count inline. 同期 is `flex: none` and nowrap. At 320 px the row may wrap
between items, but never inside one.

### D9. One button rule (#333)

In `:root`: `--control-height: 44px`, `--control-pad: 0.5rem 0.9rem` and
`--control-radius: 10px`. The base `button` rule uses them, with
`display: inline-flex`, `align-items: center`, `justify-content: center`,
`white-space: nowrap` and `line-height: 1.2`. So every button is 44 px high,
whatever its label, and no per-control size remains. The audit removes local
sizes from `#lang`, `#signout`, `#isbn-clear`, the lookup button, `.add-status`,
`.choices` and `.actions`. The one exception is `#board-lines button.remove`, a
lone text link at 32 px, alone on its row. That is allowed, because the spec
speaks of buttons sharing a row. Filter chips (36 px, wrapping) are excluded in
the spec too, pending the design audit (#335). Colours stay the theme's tokens
(`pwa-theme-and-icons`).

`.card .status` becomes text: no border, no padding, no background,
`font-weight: 600`, and still `color: var(--accent-text)`. So the theme's
"accent text is legible" check on the status chip still holds, and only the
outline goes.

### D10. The camera: released at once on leaving the scan view (#332)

The owner chose this over a grace period (answer 1). `showPanel` calls
`stopCamera()` off the scan view, as it did before #287, so every track ends and
the light goes out. A stream that arrives after the owner has left (the request
was still open) is stopped at once too, not kept disabled. `pauseCamera` stays
only for the hidden page, which keeps its 5 min timer: iOS suspends capture in
the background anyway, and the next foreground on the scan view resumes without
asking. Opening the scan view asks again, and iOS may prompt each time. That is
accepted; #277's "once per launch" is withdrawn by this change. The scenario
keeps its name, "Camera asked for once", because OpenSpec won't let a MODIFIED
block drop a scenario; it now means once for each opening of the scan view.

### D11. English label (#329)

`addState.queued` in English becomes "Waiting for lookup". The Japanese 処理待ち
is unchanged, and so are `status.queued` (購入保留中 / "Queued") and the other
labels.

### D12. Tests: folded into existing tests, fake clock for timers

The suite rule is "tests must carry their weight": assertions go into tests that
already build the world.

- **pgTAP** (`310_add_processing`, next to the existing "keep_add names the
  matching 出版社" block): with `found`, the row is written and shown in
  `shop_add_state.found`; a repeat replaces it; NULL removes it; `retry_add`
  leaves it; `authenticated` cannot insert into or update `shop_add_found`.
  About 5 assertions, no new file.
- **Worker** (`tests/discover/test_adds.py::test_adds_publishers_named`): the
  kept add's `found` from the stub record (title with volume, creator without
  dates, both publishers). Its re-run with a chosen 出版社 still shows it.
  `test_adds_not_found_retried_after_a_week` seeds its kept add with `found`,
  and asserts that the not-found re-keep clears it.
- **Stack**: `test_kept_adds_ask_for_owner` seeds its ambiguous add with
  `found`, and asserts D3, D4 and D5: the `.found` lines, no "publishers" text,
  `.choices` holding the 2 buttons, and `.actions` holding a `retry` that is not
  `primary`. Its `["retry primary"]` assertion becomes `["retry"]`. It also
  asserts that buttons within each row share a height.
  `test_isbn_not_truncated_320px` adds kept-add and outbox checks at 320 px:
  each item's text and 同期 on one line (height under 1.5 × line-height), and a
  shared height for the header's and `#queue`'s buttons.
  `test_scan_wanted_online` asserts that `.card .status` has a 0px border and a
  transparent background. `test_language_toggle` compares `addState.queued` with
  `status.queued` in both languages. `test_manual_sync` adds the two pull
  scenarios (synthetic `TouchEvent`s; the context needs `has_touch`).
  `test_camera_asked_once_per_launch` becomes `test_camera_off_away_from_scan`:
  right after leaving the scan view every track is `ended`, and opening it again
  makes a new `getUserMedia` call (no clock needed). `test_scan_wanted_online`
  also asserts the result shows its ISBN once (answer 5). One new test,
  `test_add_answer_without_sync`, covers #330's three scenarios with
  `page.clock`. That is the only new test, since no existing test has a clock
  and a waiting add.

### D13. Optional, last: an Amazon cover on add cards (answer 2)

Title, creators and 出版者 are the requirement. If time allows before the trip,
group 9 of `tasks.md` adds a cover; otherwise the change ships without it, and
the "An add's cover, when shown, is never stored" requirement is deleted from
the delta before archive, so the spec never claims what wasn't built.

- **Source.** Amazon's image host, keyed by the ISBN-10, which is usually the
  ASIN of a Japanese printed book. The commonly cited legacy pattern is
  `https://images-na.ssl-images-amazon.com/images/P/<ISBN-10>.09.LZZZZZZZ.jpg`.
  The owner verified it live on 2026-12-20 (task 9.1): 4088725093 returns 200,
  `image/jpeg`, 61608 bytes, 299 × 475 px, with no redirect. 4825101210, the
  ISBN this design first named, returns the host's placeholder, as does a
  made-up ISBN-10: 200, `image/gif`, 43 bytes, 1 × 1. The test fixtures are
  generated stand-ins of the same shapes, since the repository is public. A 979
  ISBN has no ISBN-10 and gets no cover.
- **Loading.**
  `<img loading="lazy" referrerpolicy="no-referrer" decoding="async">` in a
  fixed 52 × 74 px box on the `.found` block, set only when `navigator.onLine`.
  `onerror`, or `naturalWidth <= 1` on load, hides the image and keeps the box
  empty, so nothing moves.
- **Not stored.** The service worker already ignores cross-origin requests
  (`sw.js` fetch handler: `url.origin !== scope.origin` returns), and the host
  is never in the precache list; the task adds an assertion for both. The
  browser's own HTTP cache may still hold an image, which is not the app storing
  it. The shop has no CSP today (no `<meta>` in `index.html`, none set by the
  `ts` sidecar), so there is no `img-src` to extend. If a CSP is added later, it
  must name this host.
- **Tests.** The stack test routes the Amazon host to the fixture (never the
  network): a cover shows online; a 1 × 1 reply leaves no image and the same
  card height; offline, no request to the host.

### D14. Word breaks in the rows this change touches (answer 4)

The owner wants a later polish pass on wrapping and label length, filed
separately. This change only keeps its own rows from breaking mid-word: every
button is `white-space: nowrap` (D9) and each outbox item is nowrap (D8). That
already stops 同 / 期. No `word-break: keep-all` is added: on the card's text
lines (titles, 出版者) it would leave long unspaced Japanese titles with no
break point, and they would overflow at 320 px, which
`test_isbn_not_truncated_320px` forbids. Those lines keep
`overflow-wrap: anywhere` until the polish pass. The new labels are short:
「引っぱって同期」 / 「離して同期」 ("Pull to sync" / "Release to sync"); the
`.found` block has no labels, only values. "Waiting for lookup" (#329, the
owner's own example) is a full-width status line, not a button.

### D15. Sync feedback and the last sync's time (owner, 2026-12-20)

Added after the merge of PR #342, before the archive. On the iPhone the owner
found that "pull to sync works … but a pull (or 同期) gives no sign that it
synced", and approved the fix: "go ahead, fold it into shop-adds-polish". What
was approved: after letting go, the strip stays with a spinner and 「同期中…」
until the sync ends, then 「同期しました」 for about a second (or the
error); 同期
shows the same; the outbox row shows the last successful sync time
(「最終同期 07:47」). The page's iOS bounce is left to #335.

- **One strip for both.** `sync({ feedback: true })` is what letting go and 同期
  call; the app's own syncs (launch, foreground, `online`, the 30 s repeat, the
  cart) pass nothing and show no strip, so the strip means "you asked, and this
  is the answer". While the strip shows feedback, a new pull does not start (the
  strip has one owner at a time).
- **States.** `#pull` has one `data-state` (`pullToSync`, `releaseToSync`,
  `syncing`, `synced`, `syncFailed`, `syncOffline`), and its text is written
  only when that changes: the strip is `aria-live`, and a rewrite of the same
  text is spoken again. Letting go does not pass back through
  「引っぱって同期」: the strip goes from 「離して同期」 straight
  to 「同期中…」. `synced` shows for 1 s, a failure for 2 s (longer to read),
  then the strip closes. A sync that ends `ok` is done; `offline` reads
  「同期できませんでした（オフライン）」; `refused` or a thrown error read
  「同期できませんでした」 (the error itself still goes to the message line);
  `auth` closes the strip (the app leaves for sign-in); `busy` (another tab's
  pass) closes it without a verdict, since this tab cannot tell how that pass
  ended.
- **Spinner.** A CSS `::before` ring on `#pull[data-state="syncing"]`, turned by
  `@keyframes pull-spin`; under `prefers-reduced-motion: reduce` it has no
  animation (the text 「同期中…」 still says it). The strip keeps a fixed height
  while it shows feedback.
- **The last sync's time.** A sync that ends `ok` stores `Date.now()` in the
  `prefs` store under `lastSync` (IndexedDB, where the app keeps its other
  state), so it survives a reload and shows offline. `#last-sync` in the outbox
  row reads 「最終同期 hh:mm」, 24-hour local time; a time not from today gets
  `M/D` before it, and a year not this one `YYYY/M/D`. It is redrawn after every
  sync and on a language change, and is hidden until the first sync. Like the
  other outbox items it is `white-space: nowrap` (D8), so at 320 px the row may
  wrap before it, never inside it.
- **Tests** (D12's rule): assertions in `test_manual_sync`, which already syncs
  by 同期 and by a pull. A `MutationObserver` records every text written to
  `#pull`, so a repeated write fails the test; the reload and the failure run
  with every API request aborted; the stored time is set to yesterday 07:47 in
  IndexedDB to check the date form; the spinner's `animationName` is read with
  and without emulated reduced motion. `test_isbn_not_truncated_320px` adds
  `#last-sync` to its one-line checks.

_Alternative._ A toast or the message line. Rejected: the owner asked for the
strip the pull already opens, and the message line is for errors that stay.

## Risks / Trade-offs

- **[`page.clock` stalls something the test waits on]** Playwright's fake clock
  also fakes `requestAnimationFrame`, which `wait_for_function`'s default
  polling uses. → Use `polling=100`, or `run_for` before each expectation. If it
  still fights supabase-js's own timers, read both delays from one exported
  constant, which the test overrides before load. That is a fallback, not the
  plan.
- **[Synthetic touches are not iOS]** The stack test proves the wiring, not the
  feel. → On-device check in the deploy step: pull on the list, then on the scan
  view.
- **[The camera is asked for at every scan]** iOS may show its permission prompt
  each time the scan view opens (#277 comes back). → The owner's choice (answer
  1): battery and the light over the prompt. The owner notes a native shell
  would solve this and more; not in this change.
- **[Archive order]** This change modifies "Kept adds ask for the owner" and
  "Scan a barcode", which exist only in `settle-kept-adds`' and
  `receipt-details`' unarchived deltas. → Archive both first. If this change is
  archived early, the archive fails with "requirement not found", which is safe.
- **[The live add's record]** 9784825101210 was kept before this change, so it
  has no `found` row until it is kept again, which takes the owner's 再照会: an
  NDL request by the worker, under the lock. → A deploy-step note.

## Migration Plan

New step 18 in `deploy/README.md`, written like step 17. Every command is one
line.

1. Mac: `mise run deploy:tunnel`, then `deploy:migrate -- --dry-run`, then
   `deploy:migrate` (new migration `2026122100xxxx_shop_add_found.sql`). The old
   worker works on the new schema, because its 4-argument calls keep working.
2. Mac: `mise run deploy:sync` (the shop files and the worker's build context).
3. Owner on euterpe: `build worker`, then `up -d worker`, then
   `logs --tail 20 worker` (as in step 17).
4. Owner on the phone: the app updates. 再照会 on 9784825101210. Within about 2
   minutes, with no 同期, the card shows the record's title, creators
   and 出版者, and the 出版社 in their own row. Pull down on the list to sync.
   Leave the scan view, and the light goes out at once.

Rollback: the app and worker can go back to the previous commit (`deploy:sync`
and a rebuild), and the table and column can stay. A deployed migration is never
edited.

## Open review findings on the files touched

From `gh issue list --state open --search "<file> in:title,body"` on 2026-12-19:

- `app.js`: #314 (a busy sync pass is not retried across tabs) is **left open**.
  D6's repeat re-tries one only while an add waits; the general fix belongs to
  the sync lock. #295 (a flaky cart-undo test) is **left open**: it may be
  #290's `controllerchange` reload, unrelated to this change.
- `adds.js`, `scan.js`, `shop.css`, `index.html`, `adds.py`: their open issues
  are this change's own: #326, #327, #328, #331, #332 and #333. Two more are
  **left open**: #292 (a same-titled work matches the wrong 著作), a matching
  problem beyond this change, and #254 (NDL priority and add-pass queueing),
  ADR-012 work.
- #276 (theme) and #272 (icons) are open only for their archive or
  implementation PRs. #272 also edits `index.html`'s `<head>`, a textual overlap
  only.
- `sync.js` and `i18n.js`: none.

## Owner questions at the gate

As asked before the answers; the owner's answers follow at the end, and
`tasks.md` follows the answers.

1. **The camera after leaving the scan view (#332).** iOS keeps the light on as
   long as the app holds the stream, so "off but kept" (#277's fix) can't put
   the light out. Options: (a) release it at once on leaving the scan view, and
   iOS may ask for the camera again at every return; (b) release it 30 s after
   leaving, so quick hops keep the grant and the light goes out within 30 s; (c)
   another delay. **Recommended: (b), 30 s.**
2. **A cover image on the card (#331, #74).** Options: (a) none: title, creators
   and 出版者 are enough to choose a 出版社; (b) openBD's cover
   (`cover.openbd.jp`), loaded by the phone. It is not NDL, but it is a
   third-party request that sends the ISBN, its coverage is partial, and it
   needs a CSP `img-src` entry; (c) NDL's thumbnail, loaded by the phone. That
   is an NDL request from outside the lock (ADR-012), so it is a policy change
   and needs your OK; (d) the worker fetches the thumbnail under the lock and
   stores it in Storage. That is more NDL requests and about 2 more hours of
   work. **Recommended: (a) in this change. Decide (b) against (d) in #74 after
   the trip.**
3. **Let the worker choose the 出版社 when NDL marks one
   as 発売 (distributor).** The repo's own live NDL fixtures show both shapes.
   `tests/load/fixtures/ndl/kusuriya-lightnovel.xml:1068-1069` has
   `主婦の友インフォス` and then `主婦の友社 (発売)`, marked. Lines 1256-1257
   have `イマジカインフォス` and then `主婦の友社`, unmarked, so the marker is
   not always there. Whether 9784825101210's record has it is unknown (no NDL
   request was made). After this change, its `shop_add_found.出版者` shows the
   string once you 再照会 it. Also for you: which of 発行 and 発売 do you file
   as the 出版社, for example 一迅社 or 講談社? **Recommended: not in this
   change.** Once the live string is seen, a follow-up issue can let the worker
   choose the unmarked name when exactly one matched name is marked `(発売)`,
   with that reply as its test fixture. Unmarked pairs still ask.
4. **The worker's other English details** ("several works", "volume unclear", "N
   records", "edition 新装版", "spin-off: …", "database refused (…)") still show
   as they are in the Japanese UI. **Recommended: leave them for now.** With the
   record on the card they matter less. If you want them in Japanese, a
   follow-up can have the worker write a code and the app write the words.
5. **The scan result shows the ISBN twice**, in the result's header and again
   inside the card. **Recommended: drop the header's copy when a card follows.**
   It's about 15 minutes, but it wasn't asked for, so it is not in `tasks.md`
   unless you say so.

## Owner's answers (2026-12-19)

The questions above are answered. Approved by the owner 2026-12-19
("shop-adds-polish approved"): proposal, design and tasks together, the light
path.

1. **Camera:** "release the camera at once, I'll take the battery life over the
   annoyance of having to re-grant permission (I still think a native shell
   would be a good idea for this and many other reasons)". Folded in as D10 and
   the modified "Scan a barcode".
2. **Cover:** "Title, authors, and publisher should be sufficient, but I also
   think fetching a cover image from Amazon (as a direct request, not caching)
   if there's bandwidth available would be an ideal solution here". Folded in as
   D13 and optional task group 9.
3. **発売 auto-pick:** deferred, as recommended. "for publisher, what I care
   about is which publisher is the publisher for the series (label)". So the
   出版社 the owner wants on a volume is the one that publishes its シリーズ
   (レーベル), whether NDL prints it as 発行 or 発売. The follow-up should
   choose by the レーベル's 出版社 when the record's `seriesTitle` names a
   known シリーズ, rather than by the `(発売)` marker alone, and should still be
   built on a live reply.
4. **Worker English details:** leave them. "I would like to do another polish
   pass after we get all the functionality working; right now text is wrapping
   mid-word and the app does not feel native at all, which I would like it to do
   (and which will require careful choices of label text because a lot of the
   current labels are simply too long to fit...)". The polish pass is a separate
   issue; this change's own scope is D14.
5. **Duplicate ISBN:** "yeah, eschew duplication when possible". Folded in as
   task 7.3: the scan result drops its own ISBN line when a card follows, and
   the add card drops a record title that repeats the owner's (D3).
