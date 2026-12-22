# Tasks: shop-native-chrome

Tests first: each group's stack tests (WebKit, 320 and 390 px, both languages)
are written and seen to fail before the code. Two PRs: groups 1–4 (header, pill,
menu, scan button), then 5–7 (list). About 6 h in all.

## 1. Measure first

- [x] 1.1 At 320 px in English, measure each preset label against a third of the
      column. If one does not fit its segment, comment on the change issue with
      the widths, for the label pass. Do not shorten it here.
- [x] 1.2 Record the header's height at 320 and 390 px in both languages, with
      and without the pill, for the sticky offset (design Risks).

## 2. Header and pill

- [x] 2.1 Tests: "The header names the view" (both scenarios), and every
      scenario of "A status pill shows only what needs the owner".
- [x] 2.2 The header's title follows `showPanel`. The views' `h2`s are visually
      hidden, not removed. 新刊's count goes in the bar.
- [x] 2.3 `#status-pill` (a button) replaces `#offline` and `#queue`. Its state
      comes from `renderQueue`, `online`/`offline` and the image run, with the
      two-second delay for 送信待ち. Tapping it opens the menu.
- [x] 2.4 New `LABELS` keys `pill.*` and `menu.*` (design, Label pairs), in both
      languages.

## 3. Menu

- [x] 3.1 Tests: every scenario of "A header menu reaches the purchase list",
      "The last sync's time is shown", "Storage status is shown" and "Image
      saving is shown", and app-design's "The header at 320 px".
- [x] 3.2 Move `#pending`, `#unsent`, `#kept-adds`, `#last-sync`, `#send`,
      `#images` and `#storage` into the menu's 同期 section. Hide counts of
      zero. 要確認の追加 still shows 新刊 at the adds.
- [x] 3.3 The language entries become a segmented control. Choosing one still
      closes the menu ("Japanese first" unchanged).
- [x] 3.4 サインアウト goes last, in the error colour. The image bar goes along
      the header's lower edge.

## 4. Scan button

- [x] 4.1 Tests: "Hidden while typing" and "A picker is not typing", with the
      existing scenarios still passing.
- [x] 4.2 `focusin`/`focusout` on the document feed `showScanButton`, for text
      inputs and textareas only.

## 5. List controls

- [x] 5.1 Tests: "The list's controls fit the first screen" (both scenarios),
      and "One height per row".
- [x] 5.2 `#presets` as a segmented control: 44 px buttons with an inner thumb,
      `aria-pressed`.
- [x] 5.3 小売店 as a pop-up button and 絞り込み's summary as a button, on one
      row. 売場 and 絞り込みを解除 stay below, shown as now.

## 6. Sections

- [x] 6.1 Tests: "One heading per シリーズ" and "The heading sticks".
- [x] 6.2 `renderList`: on the want list, one `h2` per シリーズ reading 「出版社
      › シリーズ」. On the used bookstore list, the 出版社. Both sticky, at the
      header's measured height.

## 7. Cards

- [x] 7.1 Tests: "Under its section heading", "Standing alone", "No status where
      every copy is wanted", and "Before and after" (the cart button).
- [x] 7.2 `renderCard` takes the context (list section or standalone). It leaves
      out 通常版, the 出版社 and シリーズ named by its heading, and the status
      `want` on the list.
- [x] 7.3 The ISBN in regular weight, muted. 「カゴに入れる」 is outlined;
      「カゴの中 ✓」 is filled.

## 8. Gate 4

- [x] 8.1 Scenario → test table on the change issue (#422, comment).
- [x] 8.2 Owner checks on the iPhone: the list's first screen, the menu open,
      会計 with the keyboard up, and the list in dark.
