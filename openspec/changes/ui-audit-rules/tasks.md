# Tasks

Light path: no `plan.md`. `design.md` is the design; the spec deltas are the
authority, so if a task and a delta disagree, fix the task. Each group opens
with its tests, written to fail first. Tick an item only when its behaviour is
implemented and tested. Scenario names are the spec deltas' `#### Scenario:`
titles.

Size: about 5 hours, most of it in groups 2 and 3. No schema change, no NDL
request.

## 1. Base and the measuring helpers (about 1 h)

- [x] 1.1 Rebase the workspace on `main`. List the rules in `app/shop/shop.css`
      (新刊's styles included) that set `overflow-wrap`, `word-break` or
      `white-space`, and say in the PR which ones this change touches.
- [x] 1.2 A helper for the stack tests (WebKit, as the shop's stack tests use)
      that, for a page and a viewport width, returns each visible control with:
      its label's line-box count (`Range.getClientRects()` over its text nodes),
      whether its content is wider than it (`scrollWidth > clientWidth`), and
      its tap area (bounding box, plus any `::after` hit extension measured with
      `elementFromPoint` at its edges).
- [x] 1.3 A helper that, for an element, says whether two given text ranges
      share a line box, and whether a range starts a line (for 「·」 and
      「。、ー」 checks).

## 2. A label stays on one line (about 1.5 h)

- [x] 2.1 Tests, red first: "新刊's actions with a cover at 390 px" (kept as a
      test even if 1.1 finds 「買いたい」 no longer wraps, so the wrap can't
      come back unseen), "Every label in the shop at 320 px" (Japanese, then
      English), "The header at 320 px". The seeded world needs a candidate with
      an Amazon cover (the cover fixtures already exist for #388) and
      a 会計 board with two lines.
- [x] 2.2 新刊: `white-space: nowrap` on its buttons if 1.1 finds it missing;
      the actions row as a wrapping flex row, so a button that doesn't fit moves
      whole. Keep "The main action is a pastel accent button" passing.
- [x] 2.3 The shop: fix whatever 2.1 finds. Buttons already have `nowrap`; check
      menu entries, `summary` elements and the outbox row's labels.

## 3. A name breaks only between its parts (about 1.5 h)

- [x] 3.1 Tests, red first: "A long title at 320 px", "An imprint at 320 px",
      "An ISBN at 320 px", and the modified "ISBN whole on a narrow screen".
      Seed a title long enough to fill two lines at 320 px, with 巻次 `12`, and
      the imprint 「ASCII Media Works」 · 「ASCII MEDIA WORKS」 (sample data; no
      owner data in fixtures).
- [x] 3.2 Wherever a title is drawn with its 巻次: the title's last character
      and the 巻次 in one span with `white-space: nowrap` (lists.js card
      template, the 会計 board's lines in cart.js, search.js, scan.js and
      purchases.js). A no-break space alone isn't enough (design D3).
- [x] 3.3 Imprint lines: each part in its own span, `inline-block` with
      `max-width: 100%`, the separator ending the first span (design D3).
- [x] 3.4 Running text: `line-break: strict` and `overflow-wrap: break-word` in
      place of `overflow-wrap: anywhere`, except where 1.1 shows a reason to
      keep it; identifiers `nowrap` with `tabular-nums`.

## 4. Tap areas (about 0.5 h)

- [x] 4.1 Tests, red first: "Controls on the list", "新刊's controls".
- [x] 4.2 Filter chips: keep them 36 px tall to the eye; extend the tap area to
      44 px (design D5). Fix any other control 4.1 finds.

## 5. Both languages (about 0.5 h)

- [x] 5.1 Test, red first: "A key in one language only", over the shop's
      `LABELS` (a unit test in `tests/app/`, no stack).
- [x] 5.2 Add whatever forms are missing. If a missing form is one #399 already
      tracks, link it there rather than wording it here.

## 6. Verify

- [x] 6.1 `mise run check`; the shop stack tests;
      `mise exec -- openspec validate ui-audit-rules --strict`.
- [x] 6.2 Scenario → test table in the PR, one row per `#### Scenario:` in the
      two deltas.
- [ ] 6.3 Gate 4: the owner checks on an iPhone (390 px), in Japanese and
      English: the list, the 会計 board, 新刊 with covers, and the header with
      the ☰ menu open.
