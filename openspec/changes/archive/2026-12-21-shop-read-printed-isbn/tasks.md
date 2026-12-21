# Tasks

Light path: no `plan.md`; these tasks are the plan (`design.md`, 2026-12-20).
Each is test-first: write the failing test, watch it fail for the right reason,
then the change. Tick an item only when its behaviour is implemented and tested.
Estimates are for the work itself. The tasks follow the recommendations of
design calls G1–G5. No NDL request, Amazon request, euterpe command or Airtable
access is part of any task.

## 1. Before code (owner: about 5 minutes; Claude: about 15)

- [x] 1.1 OWNER, on the iPhone and the iPad, in the installed shop app: design
      D1's three steps. Record (a), (b) and (c) under "Device findings" in
      `design.md` and on #284. (a) yes on the device the owner shops with:
      groups 2–5 (A). (a) no on both: groups 2, 3, 6 and 5 (B), with group 6
      detailed from design D7 before it starts. Done 2026-12-20: (a) yes on the
      iPhone and the iPad (AutoFill → Scan Text), so A; B is not built.
- [x] 1.2 Rebase onto `main` (after #283 and PR #355 if merged, and onto #297's
      implementation if it is in flight). Re-run the open-findings search of
      design.md; note any new finding there. Done 2026-12-20 on main 76ad2a1
      (#283 and PR #355 merged; #297 is only proposed, no implementation in
      flight): #362 and #295 noted, left open.

## 2. Finding ISBNs in text (about 1 hour)

- [x] 2.1 Test first: the `findIsbns` rows of design D8 in
      `tests/app/test_shop_isbn.py`, plus a row with the exact text 1.1 (b)
      reported. Verify: they fail (no `findIsbns`).
- [x] 2.2 `app/shop/isbn.js` `findIsbns(text)` (design D2). Verify: the rows
      pass, and every existing row still passes.

## 3. The typed field takes pasted text (about 30 minutes)

- [x] 3.1 Test first: the pasted step in `test_typed_isbn_owned_offline`
      (`tests/deploy/test_shop_stack.py`, design D8). Verify: it fails with
      「ISBNが正しくありません」.
- [x] 3.2 `app/shop/scan.js` `submitTyped`: the whole-string path first, then
      `findIsbns` (one: `accept`; several: the choice of D5; none: as now).
      `app/shop/app.js`: the `paste` listener on `#isbn-input` that clears a
      field holding only `9784` (D3). Verify: the step passes; the other scan
      tests pass unchanged.

## 4. 「文字で読む」 with Live Text (A; about 2 hours with the test)

- [x] 4.1 Test first: `test_read_printed_isbn` in
      `tests/deploy/test_shop_stack.py`, and the added assertion in
      `test_scan_wanted_online` (design D8). Verify: they fail (no control).
- [x] 4.2 `app/shop/index.html`: the 「文字で読む」 button and the hidden
      `#text-read` panel (field, hint, 「もう一度」, 「バーコードに戻る」).
      `app/shop/scan.js`: entering text reading (`stopCamera`, panel shown,
      field focused), the input rule (more than one character at once, or
      submit) through `findIsbns`, the choice list
      (D5), 「ISBNが見つかりません」, and leaving (panel hidden, `startCamera`);
      leaving the scan view resets to barcode mode. `app/shop/i18n.js`: the keys
      of D6, the hint worded after 1.1 ("AutoFill → Scan Text" /
      「自動入力 → テキストをスキャン」). `app/shop/shop.css`: the panel and
      choice buttons, one size per row, one line at 320 px.
      `mise run shop:version`. Verify: both tests pass, and
      `mise run check:stack` passes as a whole.

## 5. Docs and deploy (about 15 minutes)

- [x] 5.1 `deploy/README.md` step 26 (design D9; renumber at merge if needed).
      `mise run format`, `mise run check`.
- [x] 5.2 Verify: `uv run --locked pytest tests/app`, `mise run check:stack`,
      `mise exec -- openspec validate shop-read-printed-isbn --strict`. The PR
      says "Part of #284" and which of A or B was built. The checks passed on
      2026-12-20 (175 app tests; full stack 100 passed, and the scan tests again
      after the review fixes); the PR says A was built.

## 6. Tesseract.js (B; only when 1.1 rules out A; about a day)

Not built: 1.1 confirmed A on both devices.

- [ ] 6.1 Detail this group from design D7 (exact versions, files, sha256s and
      sizes, read from the release, not from memory) and show it to the owner
      before starting, since its download size is new.
- [ ] 6.2 Test first: the fixture-image recognition test and the `sw.js`
      cross-cache case (design D8, "Under B only"). Verify: they fail.
- [ ] 6.3 The vendored files and `vendor/README.md` rows; the `PRECACHE`
      exclusion (`scripts/app/shop_files.py`, `tests/app/test_shop_files.py`);
      the first-tap download into `ocr-<hash>` with its progress note; the
      `sw.js` fallback; the one-frame recognition in place of group 4's text
      field, the loop paused and resumed. Verify: the tests pass, and
      `mise run check:stack` passes as a whole.
