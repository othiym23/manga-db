# Design: show-creators

Short design for the light path.

## Decisions

**D1. The creators travel in the rows the app already reads.** Each of
`shop_copy`, `shop_pending_copy`, `isbn_holding`, `discovery_candidates` and
`isbn_lookup` gains a last column, `creators`: a JSON array of
`{"name", "reading"}`, empty when there are none. The views use
`CREATE OR REPLACE`; `isbn_lookup` is dropped and created again with its grants,
as triage-layout did. An app still cached on a phone ignores the new key, and
the new app draws no line when the key is missing.

- _Rejected: a separate snapshot source, joined on the device._ An online scan
  and 新刊, which reads its rows live, would each need a second request, and a
  volume added since the last sync would have no names.

**D2. One helper view decides who is listed and in what order.**
`manifestation_creators` has one row per 体現形 with credits, built from
`体現形_関連`, so the printed name wins where one is recorded. The other views
join it.

- **Who:** each 個人 once, whatever roles they hold, except someone credited
  only as 装丁者 or レタラー. Those two roles are book design, not authorship.
- **Order:** credits on the 著作 first, then on the 体現形, then on the 表現形,
  then on the 著作 in the volume's contents, and by the credit's id within each.
  The loader writes the credits, so id order is load order. Nothing records the
  order printed on the cover.
- `体現形_関連` has no credit id, so the migration appends one to it.
- _Rejected: a `display_order` on 関連_, as 同人誌_関連 has. It needs a loader
  change and a reload, and nobody has seen a wrong order yet. It can be added
  later without touching the app.

**D3. Names are shown as printed on a book, not as filed.** The database keeps
「仲谷, 鳰」 and 「ナカタニ, ニオ」 (ADR-009 §3). The app shows 「仲谷鳰」 and
「ナカタニ ニオ」, the form JPRO's 著者名ヨミ uses. A name with no Japanese
characters keeps its comma, since 「Smith, John」 can't be joined without
guessing. The views send the stored form, and one module, `creators.js`, formats
it for every screen.

- **A reading that repeats the name is left out.** 「くずしろ」 would only be
  followed by 「クズシロ」. The comparison ignores spaces and treats hiragana as
  katakana.
- _Rejected: furigana over the name (`<ruby>`)._ The reading is for the whole
  name, at best split into 姓 and 名, and ruby at card size is too small to read
  in a shop.

**D4. The line and its fold.** The line follows the title and 版表示, in the
imprint's text size. A creator and its reading stay on one line where they fit,
else the line breaks before the reading. A name stays with its 「、」, so no
line starts with one. With more than three creators, the line shows three and a
button 「ほか9名」 (English "+9 more"). A tap opens the rest in place and
doesn't open the card's editor. The editor's sheet shows everyone. A
folded 新刊 row holds one 著作, so it shows its first candidate's creators.

## Risks

- **Slower views.** `体現形_関連` joins four sources over every 体現形. The
  helper is joined once per query, as the 統制語 are, not once per row. The
  stack test's seeded catalogue is far smaller than the real one, so the PR
  reports `EXPLAIN ANALYZE` on about 3,000 generated copies.
- **Taller cards.** Fewer fit on a screen. The stack tests check the 320 px
  layout.
- **Gaps look like bugs.** A card with no creator line may be a missing credit
  (#377) or a magazine, and the app doesn't say which.

## Open review findings on these files

Not fixed here: #457 (taps landing on another card, 新刊) and #423 (the label
pass, which 「ほか9名」 joins).
