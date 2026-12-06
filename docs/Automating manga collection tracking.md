# Automating manga collection tracking: a technical landscape report

**The infrastructure for automating Japanese manga collection management is
surprisingly rich but deeply fragmented.** No single API covers all four problem
domains — release monitoring, metadata ingestion, shopping optimization, and
discovery filtering — but a carefully assembled pipeline of 4–5 data sources can
eliminate most manual toil. The most actionable finding: **openBD's ONIX API
provides kana readings for author names and imprint/label data**, which unlocks
publisher-organized shopping list generation that mirrors Japanese bookstore
shelf layouts. MangaUpdates' official v1 REST API, largely unknown in the
English-speaking developer community, offers the most comprehensive release
tracking for niche demographics. And CDJapan, with its systematically structured
URLs, RSS feeds, and affiliate-friendly data policies, serves as the single best
cross-publisher scraping target.

The landscape divides cleanly into English-community databases (MangaDex,
AniList, MAL) that excel at cross-referencing and cover art, Japanese
bibliographic infrastructure (NDL, openBD, JPRO) that excels at structured
metadata with kana readings, and commercial retailers (Amazon.co.jp, CDJapan)
that provide the most complete volume-level release data. For yuri, josei, and
seinen demographics specifically, MangaUpdates has the deepest catalog coverage,
while CDJapan's category system (`term.cat_id=UD-14-04` for seinen) enables
demographic-filtered browsing across all publishers.

---

## The manga metadata API ecosystem, mapped by capability

### MangaDex: best for cover art and cross-referencing, not for release tracking

MangaDex's v5 API (`api.mangadex.org`) is the most thoroughly documented manga
API available, with Swagger/Redoc interfaces and GitLab-hosted docs. Public read
access requires no authentication — only a `User-Agent` header. Key endpoints
include `/manga` for search with filters for `publicationDemographic[]` (seinen,
josei) and `includedTags[]` (yuri tag via UUID), `/manga/{id}/aggregate` for
volume/chapter summaries, `/cover` for per-volume cover art, and `/author` for
creator lookup.

The metadata model is rich in cross-references: the `links` field on manga
entries stores IDs for **AniList, MAL, MangaUpdates, Anime-Planet, BookWalker,
Kitsu**, plus full URLs for Amazon, eBookJapan, and CDJapan. This makes MangaDex
an excellent hub for building a cross-reference table. Cover images are served
at `uploads.mangadex.org/covers/{manga_id}/{fileName}` with `.256.jpg` and
`.512.jpg` thumbnail variants.

The critical limitation: **MangaDex does not track volume release dates or ISBN
data**. It tracks scanlation chapter uploads, not tankōbon publication
schedules. The `volume` field on chapters is just a label grouping scanlated
chapters by volume number. Publisher information is entirely absent from the
data model. Coverage of untranslated Japanese-only manga is sparse since the
database is driven by scanlation activity — niche yuri or josei titles with no
scanlation interest will often be missing. Rate limit is approximately **5
requests/second per IP**, with pagination capped at offset+size ≤ 10,000.

### MangaUpdates: the hidden powerhouse for release tracking and niche coverage

MangaUpdates (Baka-Updates) now has an **official REST API at
`api.mangaupdates.com/v1`** with OpenAPI documentation and auto-generated client
libraries (including a Python package `manga-updates-api-client`). This is a
relatively recent development — historically, the site offered no API at all.

The API exposes endpoints for series, authors, publishers, releases, and groups.
Series metadata includes titles with alternate romanizations, author/artist with
separate profiles, **publisher information** (both Japanese and international),
volume counts, licensed status, and comprehensive genre/category tagging. Author
profiles are particularly rich: **aliases, pen names, associated doujin circles,
URLs, and complete bibliographies**.

MangaUpdates' defining feature is its **release tracking system**, which
monitors both scanlation chapter releases and official volume publications —
including Japanese tankōbon release dates. This is the only English-language
manga database that systematically tracks JP volume releases. Authentication
appears token-based with many read endpoints available publicly. Rate limits are
not explicitly documented but appear permissive based on community usage
patterns.

For niche manga coverage, **MangaUpdates is the strongest option** among
English-language databases. It catalogs untranslated works, tracks small
publishers, and maintains a comprehensive yuri category. Because it functions as
a pure database rather than a reading platform, entries exist for series with no
scanlation activity whatsoever.

### AniList and MAL: large databases with good filtering, moderate niche coverage

AniList's GraphQL API (`graphql.anilist.co`) requires no authentication for
public reads and returns deeply structured manga data: titles in three scripts
(romaji, English, native), staff entries with roles, **percentage-weighted
tags** (enabling nuanced filtering for "yuri" or "josei" as themes versus
demographics), volume/chapter counts, cover images in multiple sizes, relations,
and external links. The tag system supports queries like
`tag: "Yuri", tag_category_in: ["Theme"]`. Rate limit is **90 requests/minute**
(currently degraded to 30/min). Coverage of Japanese-only manga is moderate —
community-driven, so titles need at least some English-speaking interest to be
cataloged.

MAL's official API v2 (`api.myanimelist.net/v2`) requires a client ID and
provides manga search, details, and ranking endpoints. The Jikan unofficial
wrapper (`api.jikan.moe/v4`) adds more granular access including relations,
external links, and statistics at **60 requests/minute**. MAL has the largest
overall database but is weakest for truly obscure JP-only works. Python library
`jikanpy` covers the v4 API.

### Kitsu: lower priority, smaller database

Kitsu's JSON:API at `kitsu.io/api/edge` provides manga metadata with no auth
required for public reads. The database is significantly smaller than MAL or
AniList. Useful as a supplementary cross-reference source but not a primary data
source for niche manga tracking.

---

## Japanese bibliographic infrastructure delivers the richest structured metadata

### NDL Search API: free, authoritative, covers even the smallest publishers

The National Diet Library's search API at `ndlsearch.ndl.go.jp/api/` is the most
important free Japanese bibliographic data source. It supports SRU and
OpenSearch protocols, with ISBN lookup as simple as
`opensearch?isbn=9784088807232`. Japan's legal deposit law requires all
published works to be submitted within 30 days of publication, meaning **NDL
covers even tiny indie publishers and commercially-distributed doujinshi
circles** — a critical advantage for niche manga collecting.

Metadata returned in DC-NDL format includes title, author, publisher,
publication date, ISBN, **series name** (`dcndl:seriesTitle`), page count,
dimensions, price, NDC classification, and C-code. The `dpid=jpro` parameter
accesses near-publication data from JPRO for pre-release information. A
Thumbnail API provides cover images. The main limitation is a **1–2 week delay**
after publication before data appears, and pagination is capped at 500 results.
Non-commercial use requires no application; commercial use needs registration.

### openBD: the kana reading goldmine, but coverage has shrunk

openBD's original v1 API was the developer community's favorite: free, no auth,
batch lookups of up to 1,000 ISBNs at `api.openbd.jp/v1/get?isbn=`. The
ONIX-based JSON response included a `collationkey` field providing **kana
readings for both titles and author names** — data unavailable from any other
free API. Author names returned as
`"PersonName": {"content": "吾峠, 呼世晴", "collationkey": "ゴトウゲ, コヨハル"}`
with imprint data in `ImprintName` and series/label in `Collection.TitleDetail`.

However, **openBD v1 was terminated in July 2023** when JPRO withdrew data
access, citing redistribution concerns. A replacement v2 API was discussed at an
August 2024 conference but covers only Hanmoto member publishers (644
publishers, ~88K titles) plus consenting publishers and NDL supplements —
**dramatically reduced from the original 2.3M+ titles**. The API endpoint may
still work for titles within this reduced scope, and the data format (with kana
readings) appears preserved. Monitor the openBD project for coverage expansion
updates.

### JPRO: the most complete source, but paid and contractual

JPRO (Publishing Information Registration Center) provides the most
comprehensive and timely data with ~2.4M titles and **90%+ registration rate**
for new publications. It offers OAI-PMH and JSON APIs with ONIX-format responses
including all the same rich fields as openBD. Access requires a **paid contract
with IP whitelisting**, and data redistribution to third parties is prohibited.
For a personal project, this is likely overkill — but worth knowing exists if
you ever commercialize your tools.

### Books.or.jp has no API; CiNii Books is academic-focused

Books.or.jp (the public-facing JPRO search) is web-only with no API. CiNii Books
(`ci.nii.ac.jp/books/`) has OpenSearch and JSON-LD APIs with free registration,
but indexes university library holdings — coverage of commercial manga is
inconsistent. Useful for older or academic manga, not a primary source.

---

## Amazon Japan is powerful but its API is sunsetting

The Amazon Product Advertising API 5.0 for Japan
(`webservices.amazon.co.jp/paapi5/`) provides the most commercially complete
volume-level data: titles, contributors, ISBNs/EANs, cover images in multiple
sizes, publication dates, binding type, page count, and pricing. Searching by
Japanese author name or series title works via the `SearchItems` endpoint. There
is **no direct ISBN lookup endpoint** — you pass ISBNs as keywords to
`SearchItems` and verify against `ItemInfo.ExternalIds.ISBNs` in the response.
Batching supports 10 ASINs per `GetItems` request.

Critical caveats: **PA-API 5.0 will be deprecated on April 30, 2026**, with
endpoint retirement on May 15, 2026. Amazon is migrating to the Creators API
with OAuth 2.0 authentication. Access requires a Japanese Amazon Associates
account at `affiliate.amazon.co.jp` with **3 qualifying sales within 180 days**
for approval. Rate limits start at 1 TPS / 8,640 TPD and scale with affiliate
revenue. Non-price product data can be cached for **24 hours**; prices must
refresh hourly.

Amazon.co.jp has **no series field** — series must be inferred from title
parsing. Japanese manga titles follow consistent patterns like
`[SeriesName] [VolumeNumber] ([ImprintName])`, making regex-based extraction
reliable. BrowseNodeInfo provides category hierarchy but not series grouping.

---

## CDJapan and publisher sites as scraping targets

### CDJapan is the single best cross-publisher data source

CDJapan has **no public API** (they state they're "considering" one) but its
site architecture is remarkably scrape-friendly. URL construction is fully
parametric: category browsing via `term.cat_id=UD-14-04` (seinen manga),
publisher filtering via `/maker/{ID}` (e.g., `/maker/1076` for Ichijinsha),
series grouping via `/series/{ID}`, and date-range filtering via
`range.rel=YYYY/MM/DD,YYYY/MM/DD`. Weekly and monthly new release pages exist at
predictable URLs.

**RSS feeds are confirmed available** for new releases by genre, and CDJapan's
affiliate FAQ explicitly states: _"We fully welcome users with a technical
background to use this XML data in whatever way they please."_ Bulk product data
is available by special request to approved affiliates. Product pages contain
ISBNs, publisher/label, prices in JPY and USD, release dates, cover images, and
category breadcrumbs. Coverage spans **680+ manga titles per month** across all
Japanese publishers, including niche ones like Ichijinsha (Yuri Hime), Houbunsha
(Kirara family), and smaller labels.

### Publisher websites lack APIs but have scrapable structures

No major Japanese manga publisher provides a public API. **Kodansha** has the
best-structured site: clean URL slugs at `kodansha.co.jp/comic/labels/{slug}`
(e.g., `afternoon`, `be-love`) and a date-parameterized release calendar at
`/comic/calendar/YYYYMM`. **Kadokawa** uses numeric label IDs in query
parameters (`/product/search/?label=106`) covering 40+ comic imprints.
**Houbunsha** uses PHP-style parameters (`/search/labeldetail.php?p=houbunsha`).

None provide RSS feeds, JSON-LD, or structured data markup. **Natalie.mu**
(`comic.natalie.mu`) offers an RSS feed at `natalie.mu/comic/feed/news`
returning ~50 entries per fetch with new volume announcements, serialization
news, and adaptation announcements across all publishers. However, it provides
**no filtering by demographic, author, or publisher** — it's a single firehose
requiring text-based filtering after parsing.

---

## Creator platform APIs require unofficial access

**Pixiv has no official public API** — the Public-API was deprecated in 2022.
The community uses the reverse-engineered App API (`app-api.pixiv.net`) via the
`pixivpy` Python library, requiring OAuth2 authentication with a refresh token.
The `user_detail` endpoint returns creator profile data including `webpage`
(often their BOOTH store URL), `twitter_account`, `twitter_url`, and
`pawoo_url`, plus work counts and workspace details. This is the best available
method for **programmatically linking manga creators to their commercial
storefronts and social media**.

**BOOTH has no official API.** The `BoothPM-SDK` TypeScript package provides
scraping-based access with methods for listing products (with filters for
category, sort order) and getting product details including price, images,
shop/creator info, and tags. BOOTH shops can be discovered from Pixiv profile
`webpage` fields. Both platforms carry instability risk: Pixiv's unofficial API
can break with app updates, and BOOTH scraping can trigger IP blocks.

---

## Airtable can work but a custom stack offers more power

Airtable's Scripting Extension runs locally with **no time limits** and supports
external HTTP requests via `remoteFetchAsync` (subject to CORS). Users report
making 200+ external API calls in a single execution. The Barcode field type
supports EAN-13 scanning in the mobile app. Automation scripts have stricter
limits: **30-second timeout, 50 fetch requests, 512MB memory**. The REST API
rate-limits at **5 requests/second per base**.

For a full-stack developer, the strongest alternative is **Supabase**
(PostgreSQL with auto-generated REST/GraphQL APIs, realtime subscriptions, no
rate limits when self-hosted). A Supabase backend with a React/Next.js PWA
frontend gives full control over the data model, unlimited query complexity, and
no vendor lock-in. **Baserow** is a compelling middle ground: open-source
Airtable-like UI with an API-first architecture, built-in automation engine, and
self-hosted option with no rate limits.

For barcode scanning in a custom PWA, **Quagga2** (`@ericblade/quagga2`) and
**ZXing-JS** (`@zxing/library`) both support EAN-13 via browser camera APIs. The
workflow: scan ISBN → batch lookup via openBD → check against collection
database → add to shopping list. PWA requires HTTPS for `getUserMedia` camera
access.

---

## Shopping list optimization is a novel, buildable feature

Japanese bookstores organize manga by **publisher → imprint/label → author
family name in kana 50音 order**. Large chains (Kinokuniya, Tsutaya, MARUZEN)
follow this strictly, while specialty stores (Animate, Toranoana, Melonbooks)
may prioritize genre sections. New releases get face-out display (平積み);
backlist is spine-out (棚差し).

**No existing tool generates publisher/label-organized shopping lists.** But
openBD provides every data field needed: `ImprintName` for publisher,
`Collection.TitleDetail` for label (e.g., "ジャンプコミックス"),
`PersonName.collationkey` for author kana reading (e.g., "ゴトウゲ, コヨハル"),
and `thumbnail` for cover images. The algorithm is straightforward: query
wanted-but-unowned volumes from the database, enrich via openBD batch API (100
ISBNs per request), sort by publisher → label → author kana → volume number, and
render with section headers, kana readings for shelf-scanning, and cover
thumbnails for visual identification. A comprehensive label-to-publisher mapping
can be bootstrapped from the Japanese Wikipedia page "漫画レーベル一覧."

---

## Recommended data pipeline architecture

The optimal multi-source pipeline chains these services by purpose:

- **Release monitoring**: MangaUpdates API (JP volume releases) + CDJapan RSS
  feeds (cross-publisher new releases) + Natalie.mu RSS (news/announcements),
  with text-based filtering for target demographics and publishers
- **Metadata ingestion**: openBD for kana readings and imprint data (where
  coverage exists) → NDL Search API for authoritative bibliographic data
  including series names → Amazon Creators API for cover images and commercial
  metadata → MangaDex `links` field for cross-referencing IDs across databases
- **Shopping optimization**: openBD batch lookup for kana readings and label
  data → custom sort algorithm mirroring bookstore shelf organization → PWA with
  barcode scanning for in-store ownership checking
- **Discovery filtering**: AniList GraphQL with tag-weighted queries for
  demographic/theme filtering → MangaUpdates for comprehensive niche catalog
  browsing → Pixiv App API for creator profile linking and BOOTH store discovery

The most impactful quick wins are CDJapan RSS monitoring (immediate, no scraping
infrastructure needed), openBD batch enrichment of existing Airtable ISBNs
(single script execution), and a barcode-scanning PWA that checks ISBNs against
the collection database. The MangaUpdates API's release tracking capability,
combined with CDJapan's category-filtered URLs, can replace manual new-release
monitoring almost entirely for yuri, josei, and seinen demographics.
