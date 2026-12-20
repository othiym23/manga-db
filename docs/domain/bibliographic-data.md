# Bibliographic Metadata Standards and Infrastructure in Japanese Publishing

**Status:** draft

**Last verified:** 2026-12-11

## Overview

Japanese bibliographic data flows through a coordinated ecosystem of standards
bodies, registries, and data providers. This document maps the key standards,
systems, and field names used in Japanese book publishing, with emphasis on
areas relevant to manga collection management.

## Core Standards and Infrastructure

### JPO (日本出版インフラセンター, _Japan Publishing Infrastructure Center_)

[JPO](https://jpo.or.jp/) is a general incorporated association (一般社団法人)
established in 2002 to coordinate the modernization of publishing distribution
infrastructure in Japan. It operates as an industry consortium and
standard-setting body. JPO maintains the Publishing Information Registration
Center (JPRO) and sets data specifications for the publishing supply chain.

**Participants** include publishers, 取次会社 (_toritsugi_,
distributors/wholesalers), bookstores, and online retailers.

**Data flow:** Publishing metadata registered with JPRO is distributed to
distributors and bookstores, and also supplied to the National Diet Library
(NDL) and open platforms such as 版元ドットコム.

### JPRO (出版情報登録センター, _Publishing Information Registry Office_)

[JPRO](https://jpro2.jpo.or.jp/) is JPO's central registry for bibliographic
data. Publishers register book information with JPRO, which distributes it to
the supply chain and archives for public discovery.

**Scope** (as of 2024): Books, comics (コミック), magazines (定期誌),
supplements (増刊), e-books, and audiobooks. Approximately 3.9 million items in
the registry as of March 2024, with 2,831 participating publishers.

**Registration fields** (as per JPRO manual 2024):

- 書名 (_shoumei_: book title)
- 書名ヨミ (_shoumei yomi_: title in katakana)
- 著者名 (_chosha-mei_: author name(s))
- 著者名ヨミ (_chosha-mei yomi_: author name in katakana)
- ISBN / JAN code
- 出版社 (_shuppansha_: publisher)
- 発売(予定)日 (_hatsubai yotei-bi_: scheduled on-sale date)
- ページ数 (_peiji-suu_: page count)
- 本体価格 (_hontai kakaku_: net price excluding tax)
- 定価 / 本体価格 (_teikin_: list price / net price)
- Cコード (_C code_: content classification)
- NDC (日本十進分類法 classification number)
- 内容紹介 (_naiyou shoukai_: content synopsis)
- 対象読者 (_taishou dokusha_: target reader demographic)
- 巻次 (_kan-ji_: volume number for series/multi-volume works)
- シリーズ名 (_series-mei_: series name)
- レーベル名 (_reberu-mei_: imprint/label name)

**Data format:** JPRO uses ONIX for Books 3.0.x as its XML interchange format.
The JPO ONIX Data Specification (データ仕様 第3版) conforms to ONIX 3.0.x and
was documented by 2016. Data is submitted as ONIX XML documents and stored in a
database accessible via JPRO's web portal and APIs.

**Price fields:** JPRO registration uses 【本体】 (net price, tax-exclusive) as
the primary field. Tax rate is specified via 【税（税率）】with default 10%
(standard consumption tax as of October 2019); books are not eligible for the
reduced rate of 8%. This separation allows retailers to calculate the final
price and enables tax policy changes without re-registration. The
terms 本体価格 (net price) and 定価 (list price) appear in ONIX and publisher
guidance documents (JBPA), not as direct JPRO field labels.

**Katakana ヨミ conventions:** Author names, titles, and variant forms are
recorded in full-width katakana in the ヨミ fields. These follow NDL reading
standards (読みの基準, 2021年1月版):

- Full-width katakana, not hiragana, for all readings
- Particles ハ/へ/ヲ are recorded as `ワ`/`エ`/`オ` in katakana (e.g., author's
  pen name "太郎は" → `タロウ ワ`; "…へ" → `…エ`; "…を" → `…オ`)
- Long vowels (長音) follow specific rules per vowel class (NDL 読みの基準, §4):
  - ア列: ア (母さん → カアサン)
  - イ列: イ (兄さん → ニイサン)
  - ウ列: ウ (有数 → ユウスウ)
  - エ列: エ (姉さん → ネエサン)
  - オ列: ウ (労働法 → ロウドウホウ, 父さん → トウサン), or オ where modern kana
    orthography uses お (大阪 → オオサカ, 氷 → コオリ)
  - Long vowel mark ー IS used when the source displays ー or for established
    words (バレー → バレー, 珈琲 → コーヒー; but if source
    shows こうひい → コウヒイ)
- Spacing between family and given names (姓と名の間は半角スペース)

Source:
[JPRO Manual 2024](https://jpro2.jpo.or.jp/documents/jpro_manual_20240311.pdf),
[JPRO FAQ](https://jpro2.jpo.or.jp/faq/)

#### JPRO's forthcoming-book records (as of 2026-12-13)

JPRO is where publishers announce forthcoming books to retailers, and its
records reach retailers and NDL. Amazon.co.jp's pre-orders come from it
(`openspec/changes/discovery-workers/proposal.md`, observed 2026-12-12). What
this project relies on:

- **Registry and receivers.** Publishers register with JPRO (above). Receivers
  include distributors, bookstores, online retailers (Amazon.co.jp among them)
  and NDL.
- **In NDL Search.** NDL republishes JPRO's records as the data provider `jpro`;
  `jpro-book` is its subset of paper books, including forthcoming titles
  (repository `R100000137`), and `jpro-online` and `jpro-audiobook` cover
  e-books and audiobooks (NDL's data-provider table,
  <https://ndlsearch.ndl.go.jp/help/api/provider>, read 2026-12-13). All 21
  forthcoming volumes sampled on 2026-12-12/13 (Akita Shoten, Shogakukan,
  Shueisha, Kodansha; due up to six weeks out) were found there by an OpenSearch
  `isbn=` query. OAI-PMH serves the set as a feed: about 1,140 records on
  2026-12-11, 200 to a page. A record carries the title (with the volume in it;
  Kodansha writes 「…(014)」 and gives no `dcterms:issued`), publisher, ISBN,
  the レーベル as `dcndl:seriesTitle`, creators and price.
- **Terms.** The records are ○ for non-commercial use and △ for commercial use
  in that table (see `source-access.md`).
- **JPRO's own Web API** is paid, needs an application and a registered fixed
  IP, and allows 5,000 calls a day. It is built for distributors, so the project
  does not use it (discovery-workers design, Approaches 4).
- **Unverified:** that JPRO delivers to receivers twice a day, and that
  publishers are recommended to register about two months before release. Both
  came from the discovery-workers research brief without a recorded source;
  check them against the [JPRO FAQ](https://jpro2.jpo.or.jp/faq/) before relying
  on them.
- `dcterms:issued` in `jpro-book` is the sale date (発売日): three records'
  dates matched Amazon.co.jp's on-sale dates (9784065460795 and 9784065455470
  2026-12-11, 9784088433493 2026-12-23; checked by the owner, 2026-12-13).

### ONIX for Books (Japan Profile)

ONIX for Books is the international XML standard for book metadata, maintained
by EDItEUR. ONIX 3.0 was released in 2009, with a Japan-specific revision issued
in 2010.

**Key composite elements for manga:**

- **ProductIdentifier** — ISBN-13, EAN/JAN, ASIN. Each release (manifestation)
  has a unique identifier.
- **ProductForm / ProductFormDetail** — distinguishes physical formats
  (paperback, hardcover) from edition types. In manga context: tankōbon
  (単行本), bunkoban (文庫判), magazine (雑誌 as edition_type), anthology
  (アンソロジー).
- **Collection** — captures series (シリーズ), imprint/label (レーベル), and
  periodical title. The Japan ONIX profile uses Collection for both 叢書 (sōsho:
  series) and レーベル (label), distinguished by a collectionType attribute or
  nested elements.
- **TitleDetail** — primary title, subtitle (副書名), volume/part identifier
  (巻次). Includes a collationkey element for kana readings (カナ読み), used for
  correct sorting of Japanese titles.
- **Contributor** — creators (authors, illustrators, translators) with role
  codes. Role codes (ONIX Code List 17, per JPO ONIX specification) include:
  - A01: author (著者・文・その他)
  - A10: from an idea by (企画・原案)
  - A12: illustrated by (イラスト・作画)
  - A38: original author (原著)
  - B01: edited by (編集)
  - B06: translated by (翻訳)
  - B20: consultant editor (監修)
  - A08: photographer (写真)
  - A21: commentary (解説)
  - E07: read by (朗読)

  This is the complete JPO list of 著者区分 values. It has no dedicated category
  for the manga credits 原作 (story), 漫画 or 作画 (art). How publishers
  register them (for example 原作 as 原著 or 企画・原案, art
  as 著・文・その他 or イラスト) is not specified in the JPO ONIX spec or the
  JPRO manual.

  > **Unverified:** Actual publisher practice for registering 原作/作画 credits
  > in JPRO. Check real JPRO or NDL records for two-creator manga.

- **Publisher vs. Imprint** — Publisher is the company; Imprint (レーベル) is a
  brand within a publisher. Both are recorded in ONIX.
- **PublishingDate** — with role code to distinguish 発行日 (_hatsukoubi_:
  publication date in colophon) from 発売日 (_hatsubai-bi_: on-sale date
  announced to market). Different roles encode this.
- **Extent** — page count (ページ数), with a measure unit.
- **Price** — Currency code (JPY, USD), PriceAmount, and TaxRateCode (10%
  standard rate for books in Japan as of October 2019).

Sources: [EDItEUR ONIX for Books](https://www.editeur.org/),
[JPO ONIX Data Specification v3](https://jpo.or.jp/topics/data/20160113a_jpoinfo.pdf),
[OCLC Crosswalk: ONIX 3.0 to MARC 21](https://www.oclc.org/research/publications/2012/2012-04r.html)

### NDL (国立国会図書館, _National Diet Library_)

The National Diet Library operates Japan's legal deposit system (納本制度,
_nouhon-sei_) under which all published works must be deposited. NDL maintains
bibliographic records and provides public discovery via
[NDL Search](https://ndlsearch.ndl.go.jp/) and
[Web NDL Authorities](https://id.ndl.go.jp/).

#### DC-NDL Schema

NDL uses DC-NDL (Dublin Core with NDL extensions) as its RDF metadata format,
output via the [NDL Search API](https://ndlsearch.ndl.go.jp/renkei/dcndl)
(SRU/OpenSearch protocol).

**Key DC-NDL fields relevant to manga** (from DC-NDL RDF Format Specification
v3.0, 2026.04.01):

- `dcterms:title` — main title (item 2-1)
- `dcterms:alternative` — alternative/variant titles (item 2-2)
- `dcterms:issued` — publication/issue date (item 2-5)
- `dcterms:creator` — creator (author, artist, etc.) (item 2-6)
- `foaf:name` — human-readable name of creator (item 2-8)
- `dcndl:transcription` — katakana reading of title or creator name (item 2-3)
- `dcterms:extent` — physical extent (page count, etc.) (item 2-19)
- `dcterms:subject` — subject classification (includes NDC codes via `dcndl:NDC`
  or `dcndl:NDC9`) (item 2-26, 2-27, 2-28)
- `dcndl:seriesTitle` — series title with reading (item 2-14, 構造化 value +
  reading)
- `dcndl:volume` — volume/part number with reading (item 2-9, 構造化)
- `dcndl:volumeTitle` — volume/part name with reading (item 2-10, 構造化)
- `dcndl:price` — sales price as literal string (item 2-38, e.g., "2000円")
- `dcndl:volumeRange` — publication range for periodicals (item 2-43)
- `dcterms:isPartOf` — series or periodical relationship (with URI reference)
- `dcndl:ISBN`, `dcndl:ISSN`, `dcterms:identifier` — various identifiers (item
  2-32 onwards)
- `dc:type` — resource type (books, journals, etc.)

Sources:
[NDL DC-NDL RDF Format Specification v3.0 (PDF)](https://ndlsearch.ndl.go.jp/file/renkei/dcndl/version3/dcndl_rdf_format_ver.3.0_20260401.pdf),
[NDL Bibliographic Data Guide](https://www.ndl.go.jp/jp/data/)

#### Web NDL Authorities

[Web NDL Authorities](https://id.ndl.go.jp/) is NDL's controlled vocabulary
service for personal names, corporate bodies, geographic names, and subject
headings. Manga creators' names and pen names are recorded here.

**Name fields in authorities:**

- 名称 (_mēshō_: authorized name form)
- 名称のカナ読み (_kana yomi_: katakana reading of authorized form)
- 別名 / 別タイトル (_betsunamae_: variant names, pseudonyms, pen names)
- 別名のカナ読み (_variant kana reading_)
- 典拠ID (_tenkyo ID_: stable identifier for each person/entity)

Katakana readings are normalized during search (ギリシャ and ギリシヤ treated
equivalently). Names of foreign creators include biographical context (birth
year, death year, profession/specialty) to disambiguate same-name individuals.

Source: [Web NDL Authorities Help](https://id.ndl.go.jp/information/help/)

**Reading rules for personal names** (NDL 読みの基準, 2021年1月版,
and 個人に対する
典拠形アクセス・ポイントの選択・形式基準; the database applies them in ADR-009):

- A reading may use four character sets: katakana, Latin letters, Arabic digits
  and symbols, plus ー and ・. It is not katakana only. The database also
  requires at least one katakana letter, so a name written in Latin letters
  needs a spoken reading in katakana (フラワーチャイルド for FLOWERCHILD).
- Historical kana are written as pronounced
  (読みの基準 §7(1)–(3)): ヰ→イ, ヱ→エ,
  ヲ→オ, ヂ→ジ, ヅ→ズ, ヷ→ヴァ, ヸ→ヴィ, ヹ→ヴェ, ヺ→ヴォ. The name itself keeps
  its characters (あらゐけいいち).
- A person's name with a family and a given part is written 「姓, 名」: a comma
  and one half-width space, in the name, in the reading (§4(6)) and in the
  romanized reading alike (個人AP §3-2-1/2). A pen name with no such split is
  one unit (§3-3-1). Authority names carry a date qualifier after a
  further 「, 」 only to tell namesakes apart (「吉田, 桃子, 1982-」).
- NDL records no reading for a Latin-only name (FLOWERCHILD, entity `001261422`,
  checked 2026-12-08), so a missing `dcndl:transcription` is not a difference
  from ours.

**Authority URIs in DC-NDL records.** In a bibliographic record from the SRU
interface (`https://ndlsearch.ndl.go.jp/api/sru`, `recordSchema=dcndl`), each
`dcterms:creator` wraps one `foaf:Agent`. Its `rdf:about` is the creator's
authority URI, `http://id.ndl.go.jp/auth/entity/<典拠ID>` (entity IDs have been
seen with 8 digits, such as `00960195`, and with 9, such as `001261422`; the
典拠ID CHECK allows both), `foaf:name` is the
「姓, 名」 form and `dcndl:transcription` its reading. Publishers and libraries
are `foaf:Agent` too, but sit outside `dcterms:creator` and have no `rdf:about`.
A query `isbn=<13 digits> AND dpid=iss-ndl-opac` is accepted (checked live
2026-12-11; the fixture is `tests/load/fixtures/sru_isbn_9784591151662.xml`).
The record's own `recordSchema` says `info:srw/schema/1/dc-v1.1` although
`dcndl` was requested. The reply fixture is the evidence; the loader that reads
it is `mise run load:authority`.

#### NDC Classification

The Nippon Decimal Classification (日本十進分類法, _Nihon Jūshin Bunruihō_) is
Japan's primary library classification system. Manga falls under:

- **726** — 漫画・挿絵・童画 (manga, illustrations, children's drawings)
- **726.1** — manga proper (漫画)
- **726.107** — manga techniques/methods (技法)

Higher level context: 700s = Arts & Fine Art, 700–799; 72 = Painting; 726 =
Manga et al.

> **Unverified:** The exact definitions of NDC 726 and 726.1 could not be
> verified against current NDL primary sources; the reference PDF link is no
> longer available. Confirm classification codes with NDL Search or current NDL
> documentation.

### 版元ドットコム (Hanmoto.com)

[Hanmoto.com](https://www.hanmoto.com) is an industry platform operated by
publishers for sharing bibliographic and cover image (書影) metadata. It hosts
an API for programmatic access to ISBN-indexed book data.

**API** (as of 2024-2025): RESTful endpoint supporting ISBN lookup and keyword
search, with JSON response format. No authentication required for basic lookups.
Public license (CC-BY) for data distributed via the platform.

**Status:** Active and maintained. Hanmoto participates in the openBD project
(see below).

Source: [Hanmoto API Documentation](https://www.hanmoto.com/hanmotocom-webapi)

### openBD

[openBD](https://openbd.jp/) is a collaborative open-data platform for Japanese
bibliographic information, jointly operated by Calil (カーリル) and publishers
via Hanmoto.

**Status (as of 2026):**

- **openBD API v1** was discontinued in July 2023 due to changes in data supply
  agreements.
- **Replacement API** has been under development using open datasets from the
  National Diet Library (CC-BY licensed) and aims to maintain API compatibility
  with v1 for at least 60 months to allow migration time.
- As of 2026, the successor API status is not yet finalized; the project
  recommends checking [openBD News](https://openbd.jp/news/) for announcements.

Source: [openBD News 2023-07-25](https://openbd.jp/news/20230725.html),
[openBD Conference Coverage](https://current.ndl.go.jp/car/222938) (August 2024)

> **As of 2026-12-04:** `https://api.openbd.jp/v1/get` still answered, with full
> ONIX records for 19 of 22 manga ISBNs sampled, despite the 2023
> discontinuation notice. None of those manga records carried `TextContent`
> (no 目次 and no 内容紹介), so openBD is not a source for volume contents.

### Retail APIs (as of 2026-12-04)

- **Amazon:** PA-API 5 was retired on 2026-05-15. Its replacement, the Creators
  API, requires an approved Japanese associate account with at least 10
  qualifying sales in 30 days
  ([deprecation notice](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/paapiv5-deprecation),
  [JP requirements](https://affiliate.amazon.co.jp/creatorsapi)).
- **楽天ブックス書籍検索API:** requires an `applicationId`
  ([spec](https://webservice.rakuten.co.jp/documentation/books-book-search)).
- **Google Books:** answered a test ISBN query with HTTP 429. Its coverage of
  978-4 ISBNs is unverified.

### CiNii Books

[CiNii Books](https://support.nii.ac.jp/en/cib/manual_keyword) is the National
Institute of Informatics' (NII) book search service, aggregating holdings from
Japanese academic and public libraries.

**Status (as of 2026):**

- Integrated into CiNii Research platform (unified search across articles and
  books) as of March 30, 2026.
- OpenSearch API available for holdings and library search (fiscal year 2025
  additions).
- Links to e-book platforms: EBSCO eBOOKS and isho.jp.
- Note: Updates to "BOOK database" (Table of Contents data source) ended
  December 2025 due to contract expiration.

Source: [CiNii Support](https://support.nii.ac.jp/en/news/cinii/20260330)

## Bibliographic Field-Name Crosswalk

This table maps common bibliographic concepts to their standard names across
JPRO (入力マニュアル 2024-03-11), ONIX JP, NDL DC-NDL v3.0, and NDL Authorities.

| Concept                     | JPRO Field Label                     | ONIX JP Element Path                                                                                   | DC-NDL Element (item #)                                              | NDL Authorities | Notes                                                                                                                                                  |
| --------------------------- | ------------------------------------ | ------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------- | --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Main title                  | 【書名】                             | DescriptiveDetail/TitleDetail/TitleText                                                                | dcterms:title                                                        | 名称            | Text as printed; stored as-is with kanji                                                                                                               |
| Title reading (katakana)    | 【書名ヨミ】 or 【書名カナ】         | DescriptiveDetail/TitleDetail/TitleElement with collationkey                                           | dcndl:transcription (with dcterms:title)                             | —               | Full-width katakana; 書名ヨミ used in books section, 書名カナ in e-books. Used for sorting.                                                            |
| Subtitle                    | —                                    | DescriptiveDetail/TitleDetail/Subtitle                                                                 | dcterms:alternative                                                  | —               | Not explicitly split in JPRO basic registration                                                                                                        |
| Volume number               | 【巻次】 or 【書名巻次・誌名巻次】   | DescriptiveDetail/Collection/TitleElement with TitleElementLevel                                       | dcndl:volume (item 2-9, structured: value + reading)                 | —               | E.g., "第1巻", "上巻"; stored as text as-is                                                                                                            |
| Series name                 | 【シリーズ名】                       | DescriptiveDetail/Collection/TitleElement/TitleText                                                    | dcndl:seriesTitle (item 2-14, structured: value + reading)           | —               | Thematic grouping (e.g., "ハルヒ シリーズ"); may span imprints                                                                                         |
| Imprint / Label             | 【レーベル】                         | PublishingDetail/Imprint or Collection/TitleElement with collectionType                                | —                                                                    | —               | Publisher's sub-brand (e.g., 講談社文庫); defined in JPRO as "書店向けに棚を確保する際の『ブランド名』"                                                |
| Publisher                   | 【発行元出版社】 or 【発売元出版社】 | PublishingDetail/Publisher/PublisherName                                                               | dcterms:publisher                                                    | 出版者          | Distinguishes 発行元 (publisher of origin) from 発売元 (distributor)                                                                                   |
| On-sale date                | 【発売予定日】                       | PublishingDetail/PublishingDate, PublishingDateRole 01 【発売予定日】 (02 = 【発売協定日】) [JPO-ONIX] | —                                                                    | —               | Market announcement date; may predate delivery. For 委託銘柄: 搬入予定日 + 2 business days                                                             |
| Publication date (colophon) | 【発行年月日】                       | not found in JPO ONIX spec (2016)                                                                      | dcterms:issued                                                       | —               | Date in colophon/奥付; for magazines: 【雑誌】に印刷される発行年月日                                                                                   |
| Distribution delivery date  | 【取次搬入予定日】                   | (business logistics, not in ONIX)                                                                      | —                                                                    | —               | Separate from 【発売予定日】 and 【発行年月日】                                                                                                        |
| Author name                 | 【著者名(1)】                        | DescriptiveDetail/Contributor/PersonName                                                               | dcterms:creator / foaf:name (item 2-6, 2-8)                          | 名称            | Text as credited on work; 姓と名の間は半角スペース                                                                                                     |
| Author name reading         | 【著者名ヨミ(1)】                    | DescriptiveDetail/Contributor/PersonName with collationkey                                             | —                                                                    | 名称のカナ読み  | Full-width katakana; NDL conventions apply                                                                                                             |
| Creator role                | 【著者区分(1)】                      | DescriptiveDetail/Contributor/ContributorRole                                                          | dcndl:role (item 2-17-…, 関連指示子, literal e.g. 「著者」) [DC-NDL] | —               | JPRO uses [著-文-その他, 編集, 監修, 翻訳, イラスト, 原著, 企画-原案, 写真, 解説, 朗読]; maps to ONIX A01, B01, B20, B06, A12, A38, A10, A08, A21, E07 |
| Page count                  | 【ページ数】                         | DescriptiveDetail/Extent/ExtentValue                                                                   | dcterms:extent (item 2-19)                                           | —               | Physical volume only; numeric, no commas                                                                                                               |
| Net price (tax-excl.)       | 【本体】                             | ProductSupply/SupplyDetail/Price/PriceAmount                                                           | dcndl:price (item 2-38, literal "xxxx円")                            | —               | JPRO field used for ONIX Price/PriceAmount; combined with 【税（税率）】 for tax-inclusive calculation                                                 |
| Tax rate                    | 【税（税率）】                       | ProductSupply/SupplyDetail/Price/TaxRateCode                                                           | —                                                                    | —               | Default 10% (standard consumption tax); books not eligible for 8% reduced rate; cannot be changed per JPRO                                             |
| ISBN-13                     | 【ISBN】                             | ProductIdentifier (ProductIDType 15) [JPO-ONIX]                                                        | dcterms:identifier with rdf:datatype dcndl:ISBN [DC-NDL]             | —               | 13-digit form; see identifiers.md                                                                                                                      |
| JAN / EAN                   | 【JAN code】                         | ProductIdentifier (ProductIDType 03 GTIN-13?) — Unverified                                             | not found                                                            | —               | Retail barcode; 13-digit                                                                                                                               |
| C-code                      | 【Cコード】                          | DescriptiveDetail/Subject (classification system)                                                      | —                                                                    | —               | 4-digit content/format classification (販売対象・発行形態・内容)                                                                                       |
| NDC classification          | 【NDC】                              | DescriptiveDetail/Subject (NDC code)                                                                   | dcndl:NDC (item 2-26) or dcndl:NDC9 (item 2-27)                      | —               | Library classification; 726 = manga, 726.1 = manga proper                                                                                              |
| Content synopsis            | 【内容紹介】 (multiple versions)     | DescriptiveDetail/OtherText (type: description)                                                        | dcterms:description                                                  | —               | Brief summary; different lengths for different audiences (取次広報誌, オンライン書店, 図書館, etc.)                                                    |
| Target demographic          | 【対象読者】                         | DescriptiveDetail/AudienceCodeList                                                                     | —                                                                    | —               | E.g., "児童", "少年", "青年", "成人"; codified in JPRO                                                                                                 |

## Conventions for Manga-Specific Fields

### Which 出版社 a volume is recorded under

A record may name both a 発行元出版社 and a 発売元出版社 (for example 一迅社 /
講談社 (発売)). The 出版社 the collection records is the one that publishes the
volume's シリーズ (レーベル), whichever role the record prints it in (owner,
2026-12-19). The `(発売)` marker alone does not decide it: NDL records sometimes
list the 発売元 with no marker.

### Author/Creator Roles in Manga

Japanese manga often credits multiple types of creators with distinct roles:

- **著者 / 著作者** (_chosha_): broad term for author/creator
- **漫画家** (_mangaka_): manga artist (writer-illustrator, single author)
- **原作** (_gensaku_): original author/conceptor (story only, no artwork)
- **漫画** (_manga_): the manga (artwork), sometimes credited to distinguish
  visual creator when paired with 原作
- **作画** (_sakuga_): illustrator/artist (painting/drawing)
- **画家** (_gaka_): artist/painter (formal term)
- **イラスト** (_irasuto_): illustration (less formal)
- **訳** (_yaku_): translator

In ONIX, these map roughly to Contributor Role codes, but the exact mapping is
not fully standardized in the Japan profile. When a manga has separate writer
(原作) and artist (画), each is recorded as a distinct Contributor entry with a
role code. The database should store creator name + kana reading + role
classification.

### Series, Label, Imprint Distinctions

The Japanese publishing industry distinguishes between these concepts, though
they can overlap:

- **シリーズ** (_series_): a sequence of works sharing a common theme, world, or
  related narrative (e.g., "魔法少女まどか☆マギカ series"). May span multiple
  imprints.
- **叢書** (_sōsho_): a curated collection of thematic books, often academic or
  literary. A more formal term for a series with editorial intent.
- **レーベル** (_label_): a publisher's sub-brand or imprint, denoting a
  category of books under that publisher's name (e.g., 講談社 publishes
  under レーベル 講談社文庫, 講談社ノベルス, 電撃文庫). Imprints are typically
  publisher-specific and rarely cross publishers.
- **出版社** (_shuppansha_): the publisher company itself.

For manga, the distinction matters: a series may have releases under different
imprints (e.g., an original tankōbon from Shueisha, a bunkoban reprint from Jump
Remix), and each release has a distinct ISBN. JPRO and ONIX record both series
and imprint, so the hierarchy is: Shueisha (publisher) > Jump (imprint) > "JoJo"
series (series).

### Volume Number Expression

Volume numbers (巻次) in Japanese publication records follow the form used in
the colophon (奥付):

- **Numeric:** 第1巻, 第2巻, … (formal style) or simply 1, 2, 3, …
- **Ordinal kanji:** 上巻 (upper/first), 中巻 (middle), 下巻 (lower/last),
  or 甲巻, 乙巻
- **Roman numerals:** Vol. I, Vol. II (English-style)

JPRO and ONIX both store volume information as text (【巻次】field in JPRO,
collectionSequence element in ONIX), preserving the original form as it appears
in the colophon. No numeric conversion is done at registration; sorting must be
handled by the system consuming the data.

### 発行日 vs. 発売日 (Publication Date vs. On-Sale Date)

A critical distinction in Japanese publishing, where JPRO uses distinct field
labels:

**JPRO field labels:**

- **【発売予定日】** (on-sale date): The date when the book is announced to
  become available for purchase in bookstores. For 委託銘柄 (consignment
  products), calculated as 搬入予定日 (delivery to retailers) + 2 business days
  (excluding holidays and Sundays).
- **【発行年月日】** (publication date): The date printed in the colophon
  (奥付), on the verso of the title page. May be recorded as year-month-day
  (YYYYMMDD) or year-month (YYYYMM).
- **【発売協定日】** (on-sale agreement date): For certain publication types.
- **【取次搬入予定日】** (distributor delivery date): Separate logistics date
  for when merchandise is physically delivered to distributors.

In bibliographic records: JPRO distinguishes these multiple date fields to
support supply chain operations. NDL uses dcterms:issued for the official
publication date (typically the colophon date from 【発行年月日】).

Sources:
[JPRO Manual 2024-03-11](https://jpro2.jpo.or.jp/documents/jpro_manual_20240311.pdf),
[JBPA Price Display Standards](https://www.jbpa.or.jp/pdf/documents/kakakuhyouji.pdf)

## Identifiers

Identifier schemes (ISBN-13, JAN, Cコード, 雑誌コード) are covered in detail in
a separate document (`identifiers.md`). In summary:

- **ISBN-13:** Standard for books; always 13-digit form (convert ISBN-10 on
  ingest).
- **JAN / EAN:** Retail barcode (13-digit EAN/JAN for most products).
- **Cコード:** Japanese 4-digit content/format classification
  (販売対象・発行形態・内容); required for books.
- **雑誌コード / 定期刊行物コード:** Magazine-specific identifier.

See `identifiers.md` for detailed specifications.

## Sources

- [Japanese Publishing Infrastructure Center (JPO)](https://jpo.or.jp/)
- [JPRO (出版情報登録センター)](https://jpro2.jpo.or.jp/)
  - [JPRO Manual 2024-03-11](https://jpro2.jpo.or.jp/documents/jpro_manual_20240311.pdf)
  - [JPRO FAQ](https://jpro2.jpo.or.jp/faq/)
- [JPO ONIX Data Specification 第3版 (ONIX 3.0.x準拠)](https://jpo.or.jp/topics/data/20160113a_jpoinfo.pdf)
- [EDItEUR ONIX for Books](https://www.editeur.org/)
  - [ONIX Code List 17: Contributor Role](https://ns.editeur.org/onix/en/17/)
  - [OCLC: Mapping ONIX 3.0 to MARC 21 (2012)](https://www.oclc.org/research/publications/2012/2012-04r.html)
- [National Diet Library (NDL)](https://www.ndl.go.jp/)
  - [DC-NDL RDF Format Specification v3.0 (2026.04.01)](https://ndlsearch.ndl.go.jp/renkei/dcndl/version3)
  - [NDL Reading Standards (読みの基準, 2021年1月版)](https://www.ndl.go.jp/file/data/catstandards/characters/yomi_202101.pdf)
  - [NDL Search API / DC-NDL Format](https://ndlsearch.ndl.go.jp/renkei/dcndl)
  - [Web NDL Authorities](https://id.ndl.go.jp/)
  - [Web NDL Authorities Help](https://id.ndl.go.jp/information/help/)
  - [NDL Bibliographic Data Guide](https://www.ndl.go.jp/jp/data/)
- [Japan Book Publishers Association (JBPA, 日本書籍出版協会)](https://www.jbpa.or.jp/)
  - [Price Display Standards for Publications (2019)](https://www.jbpa.or.jp/pdf/documents/kakakuhyouji.pdf)
- [版元ドットコム (Hanmoto.com)](https://www.hanmoto.com)
  - [Hanmoto API Documentation](https://www.hanmoto.com/hanmotocom-webapi)
- [openBD Project](https://openbd.jp)
  - [openBD News: API v1 Discontinuation (2023-07-25)](https://openbd.jp/news/20230725.html)
- [CiNii Books](https://support.nii.ac.jp/en/cib/)
  - [CiNii Research Integration Announcement (2026-03-30)](https://support.nii.ac.jp/en/news/cinii/20260330)
