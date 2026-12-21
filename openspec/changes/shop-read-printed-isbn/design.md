# Design: shop-read-printed-isbn

Change issue: #284. Gate 1 approved by the owner on 2026-12-20, every
recommendation accepted (`proposal.md`, "Owner's answers"): iOS Live Text (A)
first, Tesseract.js (B) only if A fails; on request only, through
「文字で読む」; under B, its files downloaded on the first tap; the lookup at
once; and both fields. This is the Gate 2 design, small enough for the light
path: `tasks.md` is written as the plan, so the owner may approve Gates 2 and 3
together.

## How the barcode loop runs today (main, 2026-12-20)

`app/shop/scan.js` (shopping-pwa D11, shop-adds-polish D10, #332):

- `startCamera()` asks for the rear camera when the scan view opens (`app.js`),
  sets `#camera`'s `srcObject`, and `resumeStream()` starts `nextFrame()`: a
  `setTimeout` chain every `FRAME_INTERVAL_MS` (150 ms) that, while the scan
  view is shown and the video has data, passes the video to `detectFrame()` (the
  native `BarcodeDetector`, or the vendored ZXing wasm ponyfill on iOS) and the
  codes to `handleCodes()`.
- `handleCodes()` prefers a 978/979 code; `acceptCode()` (`isbn.js`) drops
  192/491 and accepts an ISBN on two identical reads; a new ISBN goes to
  `accept()`, which either hands it to the 会計 board's target (`scanInto`) or
  looks it up and draws `#scan-result` in `#scan-output`.
- `stopCamera()` ends every track at once when the scan view is left (the light
  goes out); `pauseCamera()` only for a hidden page.
- The typed path: `#isbn-form` with `#isbn-input` (`inputmode="numeric"`, starts
  `9784`, reset after each taken ISBN, × clears it). `submitTyped(raw)` runs
  `normalizeIsbn` on the whole string: a 192 code asks for the upper barcode,
  anything else that isn't a valid 978/979 ISBN shows
  「ISBNが正しくありません」, and a valid one goes to `accept()`.

## Decisions

### D1. First, a five-minute check on the owner's devices, before any code

Whether A works is a fact about the installed app on iOS, and it can be found
before anything is built: the shop app already has plain text fields.

On the iPhone and the iPad, in the installed 漫画女神 shop app:

1. Open スキャン, then 検索 (so the camera was just held and released). Tap the
   書名 field. Look for 「テキストをスキャン」 ("Scan Text"), in the field's
   callout (tap the field again, or long-press) or as the keyboard's Live Text
   button.
2. Point it at a book's back cover with `ISBN978-4-…` printed, and insert. The
   field should hold the printed line, perhaps with the Cコード and price.
3. Also tap スキャン's ISBN field (`9784`, numeric keypad) and note whether the
   option appears there too.

The owner reports (a) whether step 1 offers it, (b) what step 2 inserts, and (c)
step 3. That is task 1.1. With (a) yes, A is built (D3–D6) and B is not. With
(a) no on both devices, B is built (D7). The answers go on #284 and into this
design's "Device findings".

### D2. The extraction: `findIsbns(text)` in `isbn.js`

A pure function beside `normalizeIsbn`, so bun tests it with the others. Returns
the valid ISBN-13s found, in order of first appearance, each once.

1. NFKC and upper-case the text (full-width digits, `ＩＳＢＮ`, `Ｘ`); treat the
   dashes `normalizeIsbn` already folds (U+2010–U+2015, U+2212, U+30FC) as `-`.
2. Split into **tokens**: maximal runs of digits (and an `X`) joined by `-`.
   Anything else ends a token, so `ISBN` before and `C3000 ¥2000E` after are
   never joined to the number. A space keeps tokens in the same **run** (Live
   Text may read hyphens as spaces); any other character ends the run.
3. Candidates are the concatenations of consecutive whole tokens of one run with
   10 or 13 characters: a hyphenated token is never split. A 13-character
   candidate must begin 978 or 979 and pass the EAN-13 check; a 10-character one
   must pass the mod-11 check (an `X` only last) and is converted to its
   ISBN-13. A 10-character candidate whose run has a `978` or `979` token just
   before it is skipped: it is the tail of a 13-digit ISBN written with spaces,
   and its own check would pass once in 11 times by chance.
4. Duplicates (an ISBN-13 and its own ISBN-10) are reported once.

So the 日本図書コード `ISBN978-4-949999-16-8 C3000 ¥2000E` gives `9784949999168`
alone, `ISBN4-06-546079-4` gives `9784065460795`, and `ISBN978-4-949999-16-0`
gives nothing (one 13-character token, bad check; no sub-window, since tokens
aren't split). A 192 or 491 code is never a candidate.

Rejected: a regular expression over the text (it can't keep "whole tokens only"
and would find ISBN-10s inside longer numbers); trying every 10- or 13-digit
window (finds false ISBN-10s inside a misread 13).

### D3. The typed field takes pasted text (`scan.js`, `app.js`)

- `submitTyped(raw)` first does exactly what it does now with the whole string
  (`normalizeIsbn`; the 192 hint; and, after #297 merges, its 491 path). Only
  when that finds nothing valid does it call `findIsbns(raw)`: one ISBN goes to
  `accept()`; several show D5's choice; none shows
  「ISBNが正しくありません」 as now. A typed ISBN, a 192 code and a magazine
  code therefore behave exactly as before.
- **A paste replaces the untouched start.** The field starts as `9784`; a paste
  into it while it holds just `9784` replaces it (a `paste` listener that clears
  the field first), so `9784` is never glued to the pasted text. A paste into
  anything else inserts as usual.
- The numeric keypad stays (answer 5); paste works with it.

### D4. 「文字で読む」 under A: a text field, the camera released

- **The control.** A 「文字で読む」 button ("Read printed ISBN") under the ISBN
  form, the same size as the form's buttons.
- **Tapping it** calls `stopCamera()` (the barcode loop stops and every track
  ends, so iOS's Live Text camera is free and the camera light goes out), hides
  the video and the ISBN form, and shows `#text-read`: a plain text field
  (`type="text"`, `autocomplete="off"`, `autocapitalize="off"`,
  `spellcheck="false"`, `enterkeyhint="search"`), focused within the tap so the
  keyboard opens; a one-line hint in the iOS UI's own terms (D1's finding: the
  option sits under AutoFill in the field's callout),
  「欄をタップして「自動入力 → テキストをスキャン」を選びます」 ("Tap the field,
  then AutoFill → Scan Text"); 「もう一度」
  ("Try again"), which empties the field and focuses it; and
  「バーコードに戻る」 ("Back to barcode").
- **When text arrives,** extract at once (answer 4): an `input` event that grows
  the value by more than one character (a Live Text insertion or a paste; one
  typed key doesn't), or a submit, runs `findIsbns`. One ISBN goes to
  `accept()`, the same function a scan uses, so the result is a scan's result
  (and on the 会計 board's 「＋ スキャンして追加」, the board takes it, as it
  takes a scan). Several: D5. None: 「ISBNが見つかりません」 ("No ISBN found")
  in `#scan-hint`, with 「もう一度」 and the typed field one tap away
  (「バーコードに
  戻る」 shows it). Typing key by key waits for submit, so a half-typed number
  never looks up a wrong ISBN-10.
- **Leaving text reading** (「バーコードに戻る」, or leaving the scan view,
  which already stops the camera): `#text-read` hides, the form and video show,
  and `startCamera()` asks for the camera again and resumes `nextFrame()`, as an
  opening of the scan view does now. The next opening of the scan view always
  starts in barcode mode.
- **Nothing else in the loop changes:** `FRAME_INTERVAL_MS`, `detectFrame`,
  `handleCodes`, `acceptCode` and the camera constraints are untouched. The text
  path never calls `detectFrame` and the loop never sees text. That is the
  requirement "The barcode reader is unchanged": under A there is no recognizer
  in the app to load.
- **Offline:** nothing to download; `accept()` already looks up offline from the
  snapshot.

Rejected: keeping our stream while Live Text runs (iOS would have two users of
one camera; at best the light stays on, at worst Live Text gets no camera);
asking the owner to use the existing numeric field for Live Text (step 3 of D1
may show it doesn't offer the option, and a free-text field there would cost the
numeric keypad).

### D5. Several ISBNs: the owner picks

`#scan-output` shows 「どのISBNを照会しますか」 ("Which ISBN?") and one button
per ISBN, hyphenated for reading (`978-4-…`), in the order found. A tap calls
`accept()` with it. Used by both fields.

### D6. Labels and layout (`index.html`, `i18n.js`, `shop.css`)

New keys in both languages: `readText` 「文字で読む」 / "Read printed ISBN",
`readTextHint` 「欄をタップして「自動入力 → テキストをスキャン」を選びます」 /
"Tap the field, then AutoFill → Scan Text" (iOS's own menu names, D1),
`readTextRetry` 「もう一度」 / "Try again", `readTextBack`
「バーコードに戻る」 / "Back to barcode", `noIsbnFound`
「ISBNが見つかりません」 / "No ISBN found", `chooseIsbn`
「どのISBNを照会しますか」 / "Which ISBN?". Buttons follow "Buttons share one
size"; each label stays on one line at 320 px.

### D7. B, only if D1 says A fails: Tesseract.js on one frame

Built only on D1's "no". Sketched so its cost is known; its details are checked
when it is built (versions and sizes are from knowledge, unverified).

- **Files.** tesseract.js (v5 or later, Apache-2.0) and its LSTM core wasm, and
  the fast `eng` traineddata, vendored under `app/shop/vendor/ocr/`, each pinned
  by sha256 in `vendor/README.md`, like the ZXing wasm. Excluded from `PRECACHE`
  (`scripts/app/shop_files.py` and `test_shop_files.py` learn the exclusion).
- **Downloaded on the first tap** (answer 3): the page fetches the files into a
  cache named `ocr-<hash of the files>` (outside the `shop-` prefix), showing
  「文字認識の準備中…」 with a count until done; `sw.js`'s fetch handler falls
  back to `caches.match()` across caches before the network for `/shop/` files,
  so they then load offline. The owner taps 「文字で読む」 once before the trip.
- **One frame.** The tap draws the current video frame to a canvas (the camera
  is already running), pauses `nextFrame()` (`clearTimeout`, tracks left on),
  and recognises it in tesseract's own worker with a whitelist of
  `0123456789-XISBN`. The text goes through `findIsbns` and D4's result rules.
  「もう一度」 takes a new frame; 「バーコードに戻る」 resumes the loop. No
  frame is read while recognition runs, and none afterwards.
- **#285 (receipt OCR)** would reuse the same vendored files with `jpn` data;
  noted on #285, not built here.
- **Cost:** about a day more than A (D9), and a download of several MB.

### D8. Tests (each carries its weight)

- **bun, `tests/app/test_shop_isbn.py`:** `findIsbns` cases in the existing bun
  process: the 日本図書コード; the ISBN-10 with prefix; a bad check digit; two
  ISBNs in one text; an ISBN-13 and its own ISBN-10 (once); spaces in place of
  hyphens; a misread 13 written with spaces whose 10-digit tail is valid (not
  found); full-width text; an `X` check; a 192 and a 491 code (not found). About
  11 rows, no new process.
- **WebKit stack, `tests/deploy/test_shop_stack.py`, one new test,**
  `test_read_printed_isbn`, with `FAKE_CAMERA`: open スキャン;
  tap 「文字で読む」: every track has ended and `#text-read` is shown; fill the
  field with the
  日本図書コード (one input event, as Live Text inserts): the result is the
  listed copy's card; 「もう一度」, then two ISBNs: two choice buttons, the tap
  looks up the chosen one; 「もう一度」, then a bad check digit:
  「ISBNが見つかりません」; offline (`context.set_offline(True)`), the
  日本図書コード again: the result from the snapshot; 「バーコードに戻る」: the
  camera is asked for again, and `handleCodes` twice with another ISBN shows its
  result.
- **The existing `test_typed_isbn_owned_offline`** gains one step: the
  日本図書コード pasted into `#isbn-input` while it holds `9784`, then 照会: the
  result for that ISBN. (Playwright's `insert_text` after a dispatched `paste`
  event; the field's `9784` is cleared by the listener.)
- **The existing `test_scan_wanted_online`** gains one assertion: `#text-read`
  is hidden and no request went to `vendor/ocr/` (pins "Scanning loads no text
  recognition" for B as well as A).
- **Under B only:** a stack test that recognises a committed fixture image of a
  printed 日本図書コード (a generated image of text, not a photo of a real
  cover), and a `test_shop_sw.py` case for the cross-cache fallback.
- **On the device (owner):** D1, and after deploy the 20-volume barcode trial
  repeated (proposal), to confirm scanning is unchanged.

### D9. Deploy

Shop files only: no migration, no worker change. `mise run shop:version`.
`deploy/README.md` step 26 (main ends at 24 and #309 takes 25; renumber at merge
if needed): Mac `mise run deploy:sync`; on the phone, once the shop has
updated: 「文字で読む」 reads a back cover's ISBN; 「バーコードに戻る」
and a barcode scan still read at once; the 20-volume trial. Under B also: the
first tap's download, then airplane mode and a read.

## Device findings

The owner, 2026-12-20, in the installed shop app, iOS in English (comments on
#284):

- **(a) Offered, on both devices.** The field's callout shows Paste, AutoFill
  and Siri; 「テキストをスキャン」 is not in the callout itself but under
  **AutoFill → Scan Text** (Japanese UI: 「自動入力 → テキストをスキャン」). It
  is offered in a plain text field (検索's 書名 field) and in a number-pad
  field.
- **(b) A text field, English-edition back cover:** it inserted the whole
  printed line, prices and the 5-digit add-on included:
  `$13.99 USA ($18.99 CAN) ISBN 979-8-89863-067-6 51399>`. So the extraction
  must take an ISBN out of surrounding text, and a hyphenated 979 ISBN is one of
  the shapes. This text is a `findIsbns` row (task 2.1).
- **(c) A number-pad ISBN field, Japanese volume:** with only the ISBN selected,
  it inserted bare digits, `9784065443576` (no `ISBN`, no hyphens). Also a
  `findIsbns` row. The field checked was 検索's add-form ISBN field
  (`inputmode="numeric"`), not the scan view's `#isbn-input`, which has the same
  `inputmode` and no `type`, so the same callout is expected there; D3's paste
  rule covers that field.
- **iPad:** the same as the iPhone in both fields, but awkward: holding the iPad
  to scan takes both hands.

**Outcome:** design A (D3–D6) is built; B (D7, task group 6) is not. The hint
(D4, D6) names iOS's own path, "AutoFill → Scan Text" /
「自動入力 → テキストをスキャン」.

## Deviations at implementation (2026-12-20, main 76ad2a1)

- **D3's paste rule is an insertion rule.** Not a `paste` listener that clears
  the field: a `beforeinput` listener notes when the field holds just `9784`
  with nothing selected, and the `input` that follows, if it inserted more than
  one character, keeps only the inserted text. Finding (c) showed Live Text
  inserting into a number-pad field, which a `paste` listener may not see. Text
  put over a selection (select-all, then paste) is left as it is.
- **D4's panel** has its own 照会 (submit) beside the field, labelled ISBN, so a
  typed text can be submitted. 「文字で読む」 sits under the ISBN form. While
  text is read, `scanShown()` answers false, so a return from the background or
  a camera grant that arrives late cannot restart the barcode camera under Live
  Text; the frame loop, decoder, filters and two-read rule are untouched. Since
  #387 the scan view opens from `#scan-fab`, and any change of view
  (`showPanel`) ends text reading, so the view reopens on barcodes.
- **D5's buttons show the 13 digits unhyphenated:** the app has no ISBN range
  table to hyphenate by.
- **D8's tests** put text with Playwright's `keyboard.insert_text` (one input
  event, as a paste or Live Text makes) rather than a dispatched `paste` event;
  the typed-field step checks the field holds the pasted text alone before 照会.
- **D9:** `deploy/README.md` step 26, not 21 (renumber at merge if needed).
- **Review fixes (2026-12-20).**
  - D2: a 10-character candidate from one hyphenated token must have 4 groups
    with a one-character last group, so a 奥付's phone number (`03-5395-3606`)
    is never an ISBN-10; or 3 groups whose last is 7 characters, the check digit
    joined (`4-06-5443571`).
  - D3: when nothing is found and the typed text starts with `9784`, the rest is
    searched too (`typedIsbns`), so Live Text's digits glued to the 9784
    (`97849784065443576`) still find the ISBN if no `beforeinput` replaced it.
    Only a 13-digit 978/979 rest is taken: `9784` before a valid ISBN-10 is a
    mistyped number. The insertion rule acts only on insert `inputType`s outside
    an IME composition.
  - D4: the text field waits for a composition to end before looking up; it lets
    go of the keyboard after a read (an ISBN taken or a choice shown) and keeps
    focus when none is found; a camera grant that arrives while text is read
    leaves the video hidden.

## Spec deltas

Unchanged by this design. The three ADDED requirements fit A and B. Their header
no longer says `shopping-pwa` is unarchived.

## Open findings on files this change touches

Searched 2026-12-20 (`gh issue list --state open`, by file name and topic) for
`scan.js`, `isbn.js`, `app.js`, `index.html`, `i18n.js`, `shop.css`: none names
them. #285 is related (D7).

Re-run 2026-12-20 at implementation (task 1.2), on main 76ad2a1 (after #387,
#388, #390), with `gh issue list --state open --search "<file> in:title,body"`
for `scan.js`, `isbn.js`, `app.js` and `index.html`:

- **#362** (flaky `test_kept_adds_ask_for_owner`: an add card's cover box read
  as None) names `scan.js` and `app.js` only as the files a failing commit
  touched; the fix is in the test's `bounding_box()` reads. **Left open:** not
  this change's code.
- **#295** (flaky `test_cart_undo_restores_status`) names `app.js`'s
  `controllerchange` reload as a suspect. **Left open:** cart code, untouched
  here.
- `isbn.js`, `index.html`: none.

## Ordering with the changes in flight

- **#297 (shop-magazines)** changes `acceptCode` and `submitTyped` (491 codes)
  and adds bun cases to `test_shop_isbn.py`: the closest overlap. D3 keeps
  `submitTyped`'s whole-string path first, so 491 handling is untouched by
  either order. If #297's implementation is in flight, this change rebases onto
  it and keeps its 491 branch ahead of `findIsbns`.
- **PR #355 (receipt-details)**, **#316** and **#354**: `app.js`, `index.html`,
  `i18n.js`, `shop.css`, `sw.js` (VERSION). Textual conflicts only; VERSION is
  regenerated (`mise run shop:version`), never merged by hand.
- **#283 (pwa-amazon-covers, this workspace):** `isbn.js` cases file and
  `adds.js`; independent. Recommended after #283 (which needs no device answer
  first), with D1 asked of the owner meanwhile.
- **The scan follow-up (covers on the 会計 board's lines):** no shared code;
  D4's text path feeds the board through `accept()` as a scan does.

## Risks

- **Live Text in a Home Screen app** may differ from Safari's; D1 checks the
  installed app, not Safari.
- **Live Text's insertion** may hold line breaks or odd spacing (`ISBN 978 4…`);
  D2's runs and tokens take spaces; a line break ends a run, so an ISBN split
  across lines is missed. D1's (b) shows the real shape, and becomes a bun row.
- **The camera hand-off:** `startCamera()` after Live Text may prompt again
  (iOS, #332), as any reopening of the scan view may now.
- **A misread that passes a check digit:** one wrong digit always fails both
  checks, but two wrong digits can pass, and so can an ISBN-13 with two
  neighbouring digits swapped that differ by 5. The result shows the ISBN, and
  an add still needs a tap (answer 4).
- **Under B:** download size, time per read (unmeasured), and glare on covers.

## Size

By the real work, under A: `findIsbns` and its bun rows, 1 hour; `submitTyped`
and the paste rule, 20 minutes; the 「文字で読む」 panel, camera hand-off,
choice list, labels and CSS, 1.25 hours; the stack test and the two added steps,
1 hour; README step, 10 minutes. About 3.75 hours, plus the owner's five minutes
for D1. B, if needed, adds about a day (vendoring and pinning, the download
cache and its UI, the worker call, the `sw.js` fallback, a fixture image and two
tests).

## Scenario → test plan

| Scenario (delta)                                                    | Test                                                  |
| ------------------------------------------------------------------- | ----------------------------------------------------- |
| The barcode reader is unchanged: Scanning loads no text recognition | `test_scan_wanted_online` (added assertion)           |
| The barcode reader is unchanged: Barcodes again after text reading  | `test_read_printed_isbn` (last step)                  |
| An ISBN is found in text: A 日本図書コード                          | bun `findIsbns`                                       |
| An ISBN is found in text: An older ISBN-10                          | bun `findIsbns`                                       |
| An ISBN is found in text: A wrong check digit                       | bun `findIsbns`; `test_read_printed_isbn` ("says so") |
| An ISBN is found in text: Pasted into the typed field               | `test_typed_isbn_owned_offline` (added step)          |
| Read a printed ISBN on request: A printed ISBN read                 | `test_read_printed_isbn`                              |
| Read a printed ISBN on request: Two ISBNs read                      | `test_read_printed_isbn`; bun `findIsbns`             |
| Read a printed ISBN on request: Nothing read                        | `test_read_printed_isbn`                              |
| Read a printed ISBN on request: Offline                             | `test_read_printed_isbn` (offline step)               |

## Design calls for Gate 2

- **G1. D1 before code.** The owner's five-minute check decides A or B, and B
  follows this design without another gate. _Recommendation:_ yes; the owner
  does D1 as soon as convenient, before implementation starts.
- **G2. The camera is released for Live Text** (D4), and asked for again on
  「バーコードに戻る」, which may prompt on iOS. _Recommendation:_ yes; keeping
  the stream risks Live Text getting no camera.
- **G3. Look up at once only on an insertion** (more than one character in one
  input event) or a submit; typing key by key waits for submit.
  _Recommendation:_ yes; it is answer 4 without wrong lookups mid-typing.
- **G4. A paste replaces the untouched `9784`** in the existing field (D3).
  _Recommendation:_ yes.
- **G5. Light path.** _Recommendation:_ approve Gates 2 and 3 together, with
  `tasks.md` as the plan.
