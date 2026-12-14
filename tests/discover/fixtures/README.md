# NDL OAI-PMH fixtures

Trimmed from one live reply of `https://ndlsearch.ndl.go.jp/api/oaipmh`
(read-only GET, User-Agent `manga-db/0.2`, no personal details). No test calls
NDL. The full capture is `data/captures/oai-jpro-book-2026-12-11-page1.xml`
(gitignored), made 2026-12-13T13:44:42Z (its `responseDate`) with:

```text
GET /api/oaipmh?verb=ListRecords&metadataPrefix=dcndl&set=jpro-book&from=2026-12-11&until=2026-12-11
```

It holds 200 records and `completeListSize` 1140. The envelope (OAI-PMH root,
`responseDate`, `request`, `ListRecords`, `resumptionToken` with its attributes)
is kept verbatim.

- `oai-jpro-book-page.xml`: three live records, then the resumption token. The
  records are 「貧乏家族の長男はやがて『魔王』に成り上がる 1」 (ISBN
  9784049525755, issued 2027-01-10, ＫＡＤＯＫＡＷＡ listed twice), a volume
  record (9784098550913, `dcndl:volume` ３) and an edition record
  (9784798078069, `dcndl:edition` '27年版). One hand-added record is a deleted
  header (`status="deleted"`, no metadata), as OAI-PMH defines it. The fixture
  has 4 `<record>` elements and the parser returns 3.
- `oai-jpro-book-last-page.xml`: the same envelope with two of the live records
  and an empty `<resumptionToken completeListSize="1140" cursor="1000"/>`, which
  is how OAI-PMH marks the last page. Hand-edited: the token is not a live
  reply.

Each record's `dcterms:abstract` (the publisher's 内容紹介) is replaced with
「（内容紹介は省略）」: it is the publisher's own text, no code reads it, and it
stays out of the repository (see `NOTICE`).

## NDL isbn= fixtures

Live replies to `https://ndlsearch.ndl.go.jp/api/opensearch` (read-only GET, one
request per ISBN, made by `discover capture-isbn`), kept unchanged. No test
calls NDL. Full captures are under `data/captures/` (gitignored).

- `ndl-isbn-wanted.xml`: query `isbn=9784785980597&cnt=200`, captured 2026-12-14
  by the owner. One record: サチとユーカ vol 3, creator 詩原, ヒロ,
  publisher 少年画報社, `titleTranscription` "サチ ト ユーカ". Two traps for the
  processor: `seriesTitle` is the label YKコミックス, not a シリーズ; and
  `dcterms:issued` is the partial date "2025.11" (year and month only), which
  must be stored as NULL (ruling F5).
- `ndl-isbn-oneshot.xml`: query `isbn=9784088448398&cnt=200`, captured
  2026-12-14 by the owner. One record: 環と周, a single volume with no
  `dcndl:volume`, publisher 集英社. Traps: `dc:creator` carries the creator's
  dates ("よしなが, ふみ, 1971-"), which the processor strips to
  "よしなが, ふみ"; `seriesTitle` is the label マーガレットコミックス;
  `dcterms:issued` is "2023.10".
- `ndl-isbn-notfound.xml`: query `isbn=9791000000008&cnt=200`, captured
  2026-12-14 by the owner. A valid ISBN NDL does not hold: `totalResults` 0 and
  no items.
