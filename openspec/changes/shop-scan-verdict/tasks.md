# Tasks: shop-scan-verdict

Tests first: each group's stack tests (WebKit, 320 and 390 px, both languages,
both themes) are written and seen to fail before the code. One PR, about 3 h.

## 1. Band

- [x] 1.1 Tests: every scenario of "A scan's result leads with its verdict".
- [x] 1.2 `scan.js`: a `verdict(kind, status)` that makes the band (icon and
      word, by label key) as the first child of `#scan-result`, in
      `renderVolume`, `renderIssues` and the uncatalogued issue's lines. The
      `.kind` and `.status` lines it replaces go.
- [x] 1.3 The title before the ISBN, and the ISBN in regular weight, muted. A
      card in the result leaves out the status its band names (test: "A card's
      status and its cart button").
- [x] 1.4 `shop.css`: the bands (design D2) and the sheet (D7), in both themes.

## 2. Owned copies

- [ ] 2.1 Tests: "Two on the shelf, one in a box" and "Offline".
- [ ] 2.2 The owned statuses line from `item_statuses`, and the new key pair
      `copies` 「×{n}」 / "×{n}".

## 3. Add

- [ ] 3.1 Test: "The choice and the add".
- [ ] 3.2 `statusChoice` gets the segmented control's class; 「追加」 is filled,
      full width.

## 4. 文字で読む on the camera

- [ ] 4.1 Tests: "A wanted volume's result in view" and "Reading text".
- [ ] 4.2 `#read-text` moves into a wrapper with `#camera`, positioned over its
      lower right. It hides with the camera. The field's 「ISBN」 caption is
      visually hidden.

## 5. Gate 4

- [ ] 5.1 Scenario → test table on the change issue.
- [ ] 5.2 Owner scans on the iPhone: an owned volume, a wanted one, an untracked
      ISBN, and one in the cart at the till.
- [ ] 5.3 File the follow-up: covers and 結合商標 on owned and known results
      (`isbn_holding`, `isbn_lookup`).
