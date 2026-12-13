# NDL Search OpenSearch fixtures

Recorded live replies from `https://ndlsearch.ndl.go.jp/api/opensearch`
(read-only GETs, one at a time, User-Agent `manga-db-loader/0.1`, no personal
details). No test calls NDL.

- `dandadan-shueisha.xml`: `title=ダンダダン&publisher=集英社&cnt=50`, captured
  2026-12-08 (the 2026-12-06 reply was never saved). 29 hits in one page.
  `ダンダダン 27` has its volume only in `dc:title` (ISBN 9784088854083, issued
  2027-01-04); volumes 1 to 26 carry `dcndl:volume` with a bare title;
  `ダンダダンダイズカン` is a spin-off; the last item is a magazine with no
  ISBN. ISBNs are hyphenated and plain.
- `shoujo-shumatsu-volume-field.xml`:
  `title=少女終末旅行&publisher=新潮社&cnt=50`, captured 2026-12-08. 6 hits, all
  with `dcndl:volume` (1 to 6).
- `kusuriya-lightnovel.xml`:
  `title=薬屋のひとりごと&publisher=主婦の友社&cnt=50`, captured 2026-12-08. A
  light novel (書籍 title). 25 hits: two records share volumes 9, 11, 12 and 16;
  one volume is bracketed (`[1]`); the publisher is
  sometimes 主婦の友インフォス or イマジカインフォス.
- `too-many-requests-429.xml`: the body of an HTTP 429 answer to the
  ダンダダン/集英社 query, captured 2026-12-08 (status line and headers are not
  stored; the status is 429, `content-type: text/xml;charset=UTF-8`).

- `bokuyaba-subtitled-and-spinoffs.xml`: 8 of the 158 items of the live
  OpenSearch reply for `title=僕の心のヤバイやつ&publisher=秋田書店&cnt=200`
  (`https://ndlsearch.ndl.go.jp/api/opensearch`, read-only GET, captured
  2026-12-13 as `data/captures/2026-12-13/bokuyaba.xml`, gitignored). Each
  `<item>` is byte-for-byte; the channel header (`totalResults` 158) is kept, so
  it does not match the item count. Items: volume 1, volume 13 (plain and
  特装版), the spin-offs `ラブコメディが始まらない` (space-separated and
  full-width-space-separated), a `【分冊版】　63` serial, the TV anime guidebook
  and `伊織の心がヤバイやつ : …コラボ写真集`.
- `tenmaku-subtitle.xml`: 2 of the 52 items of the live reply for
  `title=天幕のジャードゥーガル&publisher=秋田書店&cnt=200`, captured 2026-12-13
  (`data/captures/2026-12-13/search.xml`, gitignored), same method and caveat:
  volume 1 titled `天幕のジャードゥーガル : A Witch's Life in Mongol` (volume in
  `dcndl:volume`) and the `(話売り)　#1` serial.
