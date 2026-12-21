# Proposal: shop-read-printed-isbn

Change issue: #284.

**Gate 1: approved by the owner on 2026-12-20,** every recommendation accepted
(see "Owner's answers" at the end). The design is `design.md` (Gate 2).

**Since this was written:** `shopping-pwa` (#83) archived on 2026-12-18 and
`shop-adds-polish` on 2026-12-20, so the scan view's requirements, "Scan a
barcode" among them, are in `openspec/specs/client/shopping-pwa/spec.md`. This
change still only adds requirements.

## Why

Some volumes the owner meets in shops carry no barcode: many 同人誌, and older
books. Their ISBN is printed as text, on the back cover as the 日本図書コード
(`ISBN978-4-949999-16-8 C3000 ¥2000E`, `docs/domain/identifiers.md`) or in the
奥付, and before 2007 as an ISBN-10 (`ISBN4-…`). Today the owner must type it.
The owner, 2026-12-18:

> It would be great if the barcode reader also looked for ISBNs formatted in the
> standard way (and maybe prefixed with `978-4`) along with the barcode, but the
> barcode reader worked nearly perfectly and I would rather keep it unchanged
> than replace it with something else that sort of does ISBN recognition if it
> loses the speed and ease of barcode recognition.

So the barcode reader is the constraint, not the thing to improve. This is
wanted before the Japan trip (~2026-12-25), but only if it leaves scanning as it
is.

## How scanning works today

`app/shop/scan.js` (design D11 of `shopping-pwa`):

- The camera stream lives only while the scan view is shown. Every 150 ms a
  frame goes to a `BarcodeDetector` for `ean_13`: the native one if the browser
  has it, else the vendored `barcode-detector` 3.2.6 ponyfill with ZXing-C++'s
  `zxing_reader.wasm` (about 940 KB), served from `vendor/` and precached. iOS
  Safari has no native `BarcodeDetector`, so the iPhone and iPad use the wasm.
- A `978`/`979` code is accepted after two identical reads in a row; `192` and
  `491` codes are dropped, and a `192` alone asks for the upper barcode
  (`isbn.js`, `acceptCode`).
- The accepted ISBN is looked up (`isbn_lookup` online, the snapshot offline)
  and shown as a result, with the list's card and 「カゴに入れる」 for a listed
  copy (#268).
- Typing is always possible: `normalizeIsbn` takes full-width digits, hyphens
  and an ISBN-10. It does **not** take a leading `ISBN` or any surrounding text,
  so pasting `ISBN978-4-…` today is refused as 「ISBNが正しくありません」.

## What Changes

- **A separate control,** 「文字で読む」 (English "Read printed ISBN"), in the
  scan view. Text recognition runs **only** after the owner chooses it, on one
  still image (a photo, or a frame taken when the control is tapped), never on
  the live barcode frames.
- **The barcode reader is unchanged.** Until the control is chosen, no text
  recognizer is loaded or run, and the frame interval, decoder, filters and
  two-read rule are as they are now. Returning from text reading resumes the
  barcode reader as it was. The issue's other trigger, "after no barcode has
  been read for a while", is left out: it would put text recognition next to the
  barcode loop (open question 2).
- **ISBN extraction from text,** a pure function beside `normalizeIsbn`:
  - finds ISBN-13s (`978`/`979`) and ISBN-10s, with or without the `ISBN`
    prefix, with hyphens or spaces, in full-width or half-width digits, and an
    ISBN-10's `X`;
  - accepts a candidate only if its check digit is right (EAN-13 mod 10, or
    ISBN-10 mod 11), and converts an ISBN-10 to its ISBN-13;
  - ignores the Cコード and price after it (`C3000 ¥2000E`) and any `192` code;
  - returns every valid ISBN found, once each.
- **The result is the scan's result.** One valid ISBN is looked up exactly as a
  scanned one is (owned / listed with its cards / waiting / untracked, and an
  add offered). More than one: the owner picks. None: the view says so, and
  offers another try and the typed field.
- **Pasted text works too.** The typed field accepts a pasted or dictated string
  that holds an ISBN (`ISBN978-4-…`), through the same extraction. This also
  serves iOS Live Text (option A below) with no other code.
- **Offline.** Recognition runs on the device; any recognizer files are cached
  for offline use (precached, or downloaded once on request: open question 3).

### Options for in-browser text recognition

None of these was tried for this proposal; sizes and support are from knowledge,
unverified, and are checked at design.

- **A. iOS Live Text into a text field.** iOS's own on-device OCR: in a text
  field, 「テキストをスキャン」 ("Scan Text") reads text from the camera and
  inserts it. The app needs only the extraction above and a field that takes
  free text.
  - For: no download, Apple's OCR quality on mixed Japanese and Latin print,
    works offline, nothing near the barcode loop, about 50 lines.
  - Against: unverified in a Home Screen web app's field; the menu path is a few
    taps; the existing field's `inputmode="numeric"` keypad may hide the option,
    so a second, plain-text field may be needed; iOS only.
- **B. Tesseract.js, vendored.** The WebAssembly build of Tesseract, run in a
  worker on a still frame, with a character whitelist (`0-9`, `X`, `-`, `ISBN`)
  and Latin ("eng") data only.
  - For: works in any browser, fully under the app's control, can be fed a
    cropped frame from the existing camera stream.
  - Against: download size, roughly 2–5 MB of core wasm plus about 4 MB for the
    fast "eng" data (about 12–15 MB for the best data), to precache or to fetch
    once; slower, about a second or more per frame on a phone (to be measured);
    weaker than Live Text on glossy or curved covers. Apache-2.0, vendored and
    pinned by sha256 like the barcode wasm.
- **C. The Shape Detection API's `TextDetector`.** Not on by default in any
  shipping browser, as far as is known: Chrome has it behind a flag, and
  WebKit's Shape Detection work is behind a feature flag, consistent with iOS
  Safari having no `BarcodeDetector` (D11). Unverified on iOS 27. Rejected as
  the main path; it could be used first when present, but no device of the
  owner's is known to have it.
- **D. A server or cloud OCR.** Rejected: it needs the network, and sends images
  to a third party.

**Recommendation:** A first, because it costs almost nothing and needs no
download: the extraction function, a free-text field (or the existing field made
to accept text), and an on-device check in the installed app at design. If Live
Text isn't usable there, B behind the 「文字で読む」 button, with its files
fetched once on request and cached. C and D are not pursued.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: a second, on-request way to read an ISBN, and a stated
  guarantee that the barcode reader is unchanged. This change only ADDs
  requirements; the existing "Scan a barcode" requirement is not modified.

## Impact

- **App code only:** `app/shop/isbn.js` (the extraction), `scan.js` and
  `index.html` (the control and the field), i18n strings; for option B, a new
  module, the vendored files with `vendor/README.md` rows and their sha256, and
  `sw.js` (precache or a separate cache).
- **No schema change, no deploy change, no external requests.**
- **Tests:** bun unit tests for the extraction (as `tests/app/test_shop_isbn.py`
  runs `isbn.js` now); a Playwright WebKit stack test that the barcode path
  loads and runs no recognizer, and, for option B, recognition of a fixture
  image of a printed 日本図書コード.
- **Owner, on device:** whether Live Text works in the installed app (option A),
  or the time per read (option B); and the existing 20-volume barcode trial
  repeated, to confirm it is unchanged.

## Relies on / affects

- **ADR-003 §3** (the client).
- **`shopping-pwa` design D11** (the decoder, filters and camera lifetime) and
  #268 (results as cards).
- **Docs:** `docs/domain/identifiers.md` (ISBN-13 and ISBN-10 check digits,
  ISBN-10 conversion, the 日本図書コード's printed form);
  `docs/domain/glossary.md` (日本図書コード, 奥付).
- **Issues:** #284, #83, #268.
- No new Japanese schema identifier.

## Non-goals

- Any change to the barcode reader: its decoder, frame rate, formats, filters or
  camera handling.
- Reading titles, 巻次 or any other text than an ISBN.
- 雑誌コード, and ISBN-like numbers with a wrong check digit.
- Recognition on every frame, or on a timer.
- A server or third-party OCR service.

## Size

By the real work. Option A: the extraction and its tests (~80 lines with tests),
the field and control (~40), half a day including the on-device check. Option B
adds vendoring, a worker module and caching (~150 lines), and a fixture test:
about a day more.

## Open questions for the owner (Gate 1)

1. **Which recognizer.** _Recommendation:_ try iOS Live Text (A) first, on the
   iPhone and iPad in the installed app, at design; fall back to Tesseract.js
   (B) only if A doesn't work there.
2. **Only on request?** The issue also allows "after no barcode has been read
   for a while". _Recommendation:_ on request only, a separate control, so the
   barcode loop is untouched, as the owner's words ask.
3. **If B: precache or download on request?** Precaching adds several MB to
   every install and update; downloading on first use needs the network once.
   _Recommendation:_ download on the first tap of 「文字で読む」 and cache it
   apart from the app's versioned cache, with a note in the view until it is
   ready; the owner taps it once before the trip.
4. **Confirm before the lookup?** A misread digit almost always fails the check
   digit, but not always. _Recommendation:_ look the ISBN up at once, as a scan
   does, with the ISBN shown large; an add still needs a tap, so a misread costs
   nothing.
5. **Which field.** Make the existing ISBN field accept pasted text (its numeric
   keypad stays), or add a second, plain-text field for Live Text?
   _Recommendation:_ both: the existing field extracts an ISBN from pasted text,
   and 「文字で読む」 opens a plain-text field (option A) or the photo step
   (option B).

## Owner's answers (Gate 1, 2026-12-20): all recommendations accepted

1. **Recognizer:** iOS Live Text (A) first, checked on the iPhone and iPad in
   the installed app; Tesseract.js (B) only if A doesn't work there.
2. **Trigger:** on request only, through 「文字で読む」; nothing runs beside the
   barcode loop.
3. **If B:** its files are downloaded on the first tap of 「文字で読む」 and
   cached apart from the app's versioned cache, with a note in the view until
   they are ready.
4. **Lookup:** at once, as a scan's, with the ISBN shown; an add still needs a
   tap.
5. **Fields:** both: the existing ISBN field extracts an ISBN from pasted text,
   and 「文字で読む」 opens a plain-text field (A) or the photo step (B).
