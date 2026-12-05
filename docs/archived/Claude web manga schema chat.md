# Systematizing manga collection tracking and discovery

**Created:** 3/7/2026 9:22:58  
**Updated:** 3/8/2026 20:08:28  
**Exported:** 3/8/2026 21:01:01  
**Link:** [https://claude.ai/chat/cf6a77fa-8be0-4cf9-8b3c-c77de8c83e2f](https://claude.ai/chat/cf6a77fa-8be0-4cf9-8b3c-c77de8c83e2f)

## Prompt:

3/7/2026, 9:22:59 AM

I have a laborious, ongoing personal maintenance project. I want to reduce toil
on this project, but it is one that I have found difficult to automate. I'm not
ready to start work on a solution, because I haven't completely captured all of
the interdependencies and requirements. I'm going to describe the problem, and
then I'd like to have a brainstorming conversation to capture all of the free
variables and to identify possible sources of metadata I could use to unify the
different aspects of the problem, create a single workstream, and then start to
apply some targeted interventions to make the process less error-prone and
effortful.

I collect manga, mostly but not entirely in Japanese. I am tracking about 100
series that are currently being published volume by volume, backfilling volumes
from 5-10 finished series, and looking for new series by authors who already
have volumes in my collection. The primary problem I am trying to solve is
knowing when new volumes are published in my tracked series, and being able to
either find them at online stores or while out shopping in person at book
storea. I'm also constantly adding information about those new volumes to a
sophisticated Airtable database that I have designed and built solely for this
purpose. With that many series (and their individual volumes) to track, I also
need to make sure that I don't order or purchase duplicates.

About once a week, I shop at a local Kinokuniya. Kinokuniya gets new volumes of
popular series as they're published and will occasionally get the volumes for an
older series I'm backfilling. Kinokuniya is primarily looking to serve an
expatriate Japanese audience, so they don't concentrate as much on the niche
titles I'm interested in (which are yuri, josei, and seinen works – I don't read
many shonen titles, which are of course the most popular and the ones on which
Kinokuniya lavishes the most end cap and display space). Kinokuniya adds about
40-80% markup over the volume prices (controlling for variation in JPY-USD
exchange rates – manga prices are set in yen, and are typically between ¥400 and
¥1200).

About once a quarter, I make large (40-60 volume) orders from one or both of
cdjapan and amazon.co.jp. Both charge list prices, but the overhead for shipping
(and recently, tariffs) adds a markup of 40-70% per volume when the shipping and
customs costs are distributed across the individual volumes in the purchase. I
order from both because they have different coverage, particularly of backlist
titles, and once a manga title enters backorder status, it is rare that it
becomes generally available again. Manga publishers only do reprints for big,
consistent sellers. For titles I really want, I will use either cdjapan's proxy
shopping service (for new volumes) or Amazon's marketplace (for used ones).

About once a year, I visit Japan and go to Shosen Book Tower and various BOOK
OFF, animate, Maruzen, Kinokuniya, and Tsutaya stores. This is when I do the
bulk of my manga shopping, because all of these stores charge list prices for
books (and BOOK OFF, being a used goods store, is frequently significantly
cheaper than list price, and Japanese manga fans take excellent care of their
books, so I prefer buying volumes used when I can find them). The primary cost
is when I overflow the capacity of my checked baggage and have to pay for a
second suitcase, which is about $70 a suitcase, typically aggregated over 50-100
volumes, so about a 10% overhead per volume.

These manga are published about about 40 different publishers, and each
publisher has a potentially large number of imprints. The imprint is more useful
to know than the publisher, because the visual branding that can be used to
identify volumes on shelves is tied to the imprint and not the publisher. Most
manga imprints are connected in some way to a magazine, so knowing the magazine
affiliated with a given imprint helps complete the connection between series,
imprint, and implicitly publisher. Some of the publishers are fan groups or
crowdfunded collectives, which is important because that means their works are
sometimes published without UPCs, ISBNs, or EANs. Each publisher has one or more
websites describing their products.Most of the larger publishers have some way
to map from author + title to UPC / ISBN, but not all do. Many of the series I
am interested in have information pages on mangaupdates.com, but lookup on that
site is by title, writer, or artist, and there is way that I have found look up
series by a volume UPC or ISBN. EANs are obviously primarily useful on
amazon.co.jp, which is a good source for volume metadata (publishing date,
scraping which magazine or imprint a volume is associated with, the
canonicalized Amazon URL for later reference) and also for volume cover images,
which are generally largest and highest-quality on Amazon. Publishers and
imprints vary _widely_ in terms of how they make series available for search and
browsing, from individual pages for volumes that have links to all of the
volumes to the series to one page for an entire series to basically having no
correlation between volumes of a series and doing text lookup by series name,
writer and / or artist name, and in some extreme cases by volume name, in cases
where individual volumes in a series share no common author credits or
searchable series name.

When shopping, Japanese bookstores follow a pretty consistent strategy for
organizing manga: new and used volumes are almost always in separate sections.
Those sections are organized first by publisher and then by imprint, although in
many cases there will be some interleaving of different imprints, because
imprints do not always have the most distinctive of identities. The final
collation is by 五十音 of the primary creator's (artist or writer) name in
Japanese. This also frequently gets a little mixed up, so when looking for a
title on a shelf, I really need to know what imprint the volume was purchased
under so I can look for its logo, after which I scan for titles and authors. I
also need to have a reference for the cover, so I know roughly what kind of type
and spine color I'm looking for.

Kinokuniya and Maruzen have in-store terminals for looking up whether volumes
are in stock and on which shelf they are theoretically located (volumes get
misfiled constantly). Tsutaya is good about organizing, but because they try to
give a boutique feel to their merchandising, they are constantly reorganizing
their manga sections. BOOK OFF adds an additional layer of complication in that
it has separate sections separated by price, with titles that sell slowly, are
in slightly worse shape, or which they have many copies being priced more
cheaply. Shosen Book Tower fucking rules, but their manga selection is spread
over four floors and they sometimes have a somewhat whimsical sense of what
series or imprints belong in yuri (the primary demographic I follow), seinen,
josei, shojo, or shonen. They also have some specialized sections like cooking
or pet-based manga. Shopping there is a full-day process. Also, all of these
stores have separate shelf space for volumes with nonstandard (larger) sizing
and a somewhat inconsistent rubric for which volumes end up shelved there.

My Japanese skills are constantly improving, but I would say that at best I am
an intermediate Japanese learner, so I rely on many heuristics when scanning
shelves at bookstores. Also, most good-sized Japanese bookstores have very large
manga selections, the vast majority of which I am uninterested in. I need all
the help I can get in finding the volumes I'm looking for. Maruzen, Kinokuniya,
and Tsutaya are my best options for finding things I want, but are also kind of
the worst for discovery, because there's just so much stuff there. Shosen Book
Tower has an amazing new arrivals section, which is great for discovery but
makes finding the actual volumes I'm looking for a laborious process, because my
shopping lists are naturally biased towards recent releases. Of the big
bookstores, BOOK OFF is the only one that doesn't shrinkwrap their volumes to
deter in-store reading. It is worth noting but not frequently material to my
shopping that most of the big chains (and especially animate and melonbooks,
which I know about but don't often visit) will have store-specific exclusive
purchase bonuses.

Again, my primary task is figuring out which of the unfinished series I'm
following have new volumes, and adding the necessary metadata about those
volumes to the shopping list in my manga database (for each volume, I want to
find its name, which series it belongs to, its index within the series, cover
image, publication date, Amazon URL, publisher / imprint URL, and complete
contributor list (which in the case of anthologies can be quite voluminous). The
series, creator, imprint, and publisher values are all normalized into separate
relations. One of the most laborious processes is bootstrapping a new series,
because I need to know its publisher, some kind of URL for the series as a whole
(so I can look up new volumes in in the series), how many volumes are in print,
whether there is a fan translation / scanlation of the work (and what its
scanlated title is and a URL at which the scanlation can be read), whether the
series is complete (so I can stop monitoring it), whether it has an American
license, who the American publisher is, and how many volumes have been published
in English. I would estimate that it takes me 20-40 minutes to do this for a new
series because I have to research stuff using some mixture of mangaupdates,
mangadex, the publisher / imprint websites, and amazon.co.jp. Adding a new
volume takes 2-5 minutes, because I have to go to the imprint site and
amazon.co.jp and find the pages for the individual volume and then copy the
necessary metadata and find the URL for the best-quality cover image, which I
then download using Airtable's image downloader. Anthologies can take up to an
hour if they have a long contributor list, because I have to populate the
metadata for any creators who are not already in the database. This metadata
includes the author's full name in Japanese, their name in hiragana (for sorting
purposes), their name in romaji (because several databases, like mangaupdates,
primarily index creators by the romaji versions of their names, and because this
is faster for me to read), the name of their doujinshi circle, a pseudonym if
they use one for publishing doujinshi, their X URL, their Bluesky URL, their
Pixiv URL, and their BOOTH URL. Most of this information can be extracted from
their mangaupdate pages, but those pages are somewhat freeform and you may have
to look around to e.g. find the Pixiv URL.

Discovery is a more or less random process for me. I discover new series by
seeing new scanlations on Mangadex, seeing mentions on Bluesky or Anime News
Network, occasionally I browse the new releases lists on cdjapan or
amazon.co.jp, and there is a wealth of information about new manga releases on
natalie.mu, but all of these sources are more or less firehoses, and I have to
sort through a lot of information about series, volumes, and authors I don't
care about to get to the stuff that I do.

All in all, this process is laborious and has resisted my attempts to automate
it. The publishing industry in general is not particularly sophisticated when it
comes to information system design, and unlike libraries, they don't spend a lot
of time thinking about organization or ontology beyond marketing purposes. This
is a hell of my own making, but I enjoy the process of categorizing and
organizing metadata and I really, really love manga. I am looking for ways to
systematize all of these things, and I think that's going to have to start by
putting together individual accelerators the ease various aspects of these
processes rather than assembling one unified solution.

Help me organize and distill the probem statement and brainstorm potential ways
to reduce toil around the two processes of staying on top of new releases of
series I'm already interested in and finding new series to read (while also
thinking about the problems related to finding the volumes I want while
shopping, both in person (primarily) and online (secondarily).

## Response:

3/7/2026, 9:23:16 AM

This is a fantastic problem statement — really thorough and well-articulated.
Before I dive into research on the available APIs, metadata sources, and
automation possibilities in the manga publishing ecosystem, let me ask a couple
of clarifying questions to make sure I focus on the right things:

1. **Your Airtable setup**: Is your database currently just a manual reference,
   or are you already using any Airtable automations, scripting blocks, or API
   integrations? This matters because the feasibility of certain accelerators
   depends on whether we can programmatically push data into your existing
   schema.

2. **Your technical comfort level**: When you say you've tried to automate — are
   we talking about "I wished there were an app for this" or "I've written
   scrapers and they broke because publisher sites are inconsistent"? Knowing
   where on the spectrum you are helps me calibrate whether to think about
   no-code tools, browser extensions, Python scripts, or something more
   involved.

3. **Shopping list format**: When you go to a physical store, what does your
   reference material look like right now? A printed list? Your phone with
   Airtable open? Screenshots of covers? This affects how I think about the
   "finding volumes on shelves" problem specifically.

```plaintext
Tool: Generating ask_user_input_v0...
```

These answers will help me tailor the research toward solutions that actually
fit your workflow and skill set. Once you respond, I'll kick off a deep dive
into the manga metadata ecosystem — publisher APIs, ISBN/EAN databases, scraping
feasibility for the major publisher sites, mangaupdates/mangadex APIs, and what
kinds of automation accelerators are realistic given the fragmented state of
manga publishing metadata.

## Prompt:

3/7/2026, 9:25:21 AM

Q: Are you using any Airtable automations or API integrations currently? A: some
automation, but my experience thus far has been that Airtable's integrations are
not suitable for the semi-automated nature of a lot of the scraping I need to
do.

Q: What's your technical comfort level for building solutions? A: Full-stack
developer

Q: What does your in-store shopping reference look like today? (Select all that
apply) A: Airtable on my phone, Screenshots of covers, Memory / mental list

## Response:

3/7/2026, 9:25:36 AM

Great — full-stack developer with Airtable experience and a hybrid
physical/digital shopping workflow. That gives us a lot of room to work with.

Before I start researching the metadata ecosystem and automation possibilities,
I want to make sure I understand the shape of the problem well enough to focus
the research productively. Let me reflect back what I think the core problem
domains are, and then I'll dig into the technical landscape.

**The way I see it, there are roughly four interlocking problem areas:**

**Monitoring** — knowing when new volumes drop for your ~100 tracked series.
This is currently a manual polling process across publisher sites, Amazon.co.jp,
and other sources, each with different structures and reliability.

**Metadata ingestion** — once you know a volume exists, populating your Airtable
with structured data (title, series, index, cover, dates, URLs, contributors).
This is the 2-40 minute per-item grind, and it's worse for anthologies and new
series bootstrapping.

**Shopping optimization** — translating your "volumes I need" list into
something actionable for both in-store browsing (where you need imprint logos,
spine colors, creator names in kana, and shelf location heuristics) and online
ordering (where you need ISBNs/EANs and availability across
CDJapan/Amazon.co.jp).

**Discovery** — filtering the firehose of new releases, scanlations, and social
media mentions down to things that match your taste profile (yuri, josei,
seinen, specific creators you follow).

Does that decomposition feel right, or am I missing a major axis? And one more
thing:

When you're adding contributor metadata for anthology creators — the Pixiv URLs,
BOOTH URLs, circle names, etc. — are you typically finding that on mangaupdates,
or are you having to chase it across multiple sites per creator? I'm trying to
understand whether there's a single "best source of truth" for creator metadata
or if it's always a multi-source assembly job.

With your answers, I'll launch into a thorough research pass on the manga
metadata landscape — APIs for mangadex, mangaupdates, Amazon Product Advertising
API (JP), ISBN databases, publisher site structures, and what kinds of
scraping/automation tooling other collectors have built.

## Prompt:

3/7/2026, 9:31:57 AM

That is a good distillation of the issue at hand. For URLs, mangaupdates almost
always has a Pixiv link if one exists (except for newer or more obscure artists,
where I have to use search indexes (sometimes multiple indexes) to get back to
their Pixiv URL (Pixiv's own search interface is rarely helpful for finding
specific creators). For BOOTH URLs, I typically have to go to a creator's Pixiv
site and look for their BOOTH store from there. When that doesn't work and I
know the artist does have a BOOTH store (because I know they're active in the
doujinshi scene), I will search for them by name and doujinshi circle, which
almost always finds the site if it exists and isn't linked from their Pixiv.
Circle names can be discovered from mangaupdates, BOOTH store names, and
Melonbooks and toranoana pages for doujinshi or creators, but this is a more or
less manual research projects. It's worth mentioning that mangaupdates was
originally designed to be a resource for scanlators and English-language manga
fans to learn about new releases of scanlation chapters. Its primary purpose is
not to be a general-purpos index of English-language information about manga,
although that is what it looks like. It is a site by and for a certain kind of
manga and anime fan, which means that it is neither complete nor entirely
reliable. About 10% of my collection has no information on mangaupdates.

## Response:

3/7/2026, 9:44:30 AM

That's really helpful context — so creator metadata is fundamentally a
multi-source assembly job with mangaupdates as the best starting point but far
from complete, and the chain typically goes mangaupdates → Pixiv → BOOTH, with
fallbacks to search engines and doujinshi marketplace sites when links are
missing. And 10% of your collection has no mangaupdates presence at all, which
means for those series you're working from publisher sites and Amazon.co.jp as
your primary metadata sources.

This is shaping up well. I have a solid understanding of the problem space now,
so let me go do a deep research pass on the technical landscape — what APIs and
data sources actually exist, what other collectors and developers have built,
and where the realistic automation opportunities are.

I'll be looking at things like the Mangadex and MangaUpdates APIs, Amazon's
Product Advertising API for the JP marketplace, ISBN/EAN lookup services for
Japanese publications, publisher site structures and scrapability for the major
imprints you're likely dealing with, and any existing tools or libraries in the
manga collecting/tracking space. I'll also look into what's possible with
Airtable's scripting and API capabilities as a platform for orchestrating
semi-automated workflows.

```plaintext
Tool: launch_extended_search_task
```

Your manga collection automation report is ready. It maps the full technical
landscape across release monitoring, metadata ingestion, shopping optimization,
and discovery filtering. The report covers API capabilities and limitations for
MangaDex, MangaUpdates, AniList, MAL, and Kitsu; Japanese bibliographic
infrastructure including NDL, openBD, and JPRO; commercial data sources like
Amazon Japan's PA-API and CDJapan; creator platforms Pixiv and BOOTH; and
frontend options from Airtable to custom Supabase/PWA stacks. It also details a
novel publisher/label-organized shopping list feature that mirrors Japanese
bookstore shelf layouts, and recommends a concrete multi-source pipeline
architecture.

**Automating Manga Collection Tracking: A Technical Landscape Report**

```markdown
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
```

## Prompt:

3/7/2026, 10:15:58 AM

I have about 20 relations with 10-30 attributes apiece in my Airtable manga
database. Airtable may have foreign keys, but they're abstracted as associations
between tuples and not exposed directly via the interface. I also have thousands
of attachments (cover images). As long as I can run it in Docker or Kubernetes
(which is to say that I can use Orbstack to orchestrate the application stack on
my laptop), I'm happy to self-host Supabase. What are the steps required to get
Supabase configured, export the database from Airtable, and import the exported
AirTable data into Supabase?

## Response:

3/7/2026, 10:17:58 AM

This is a substantial migration project, and there are some real gotchas in the
Airtable-to-Supabase pipeline that are worth thinking through carefully before
you start. Let me break this down.

The core challenge is that Airtable's data model and Postgres's data model don't
map cleanly onto each other. Airtable's "linked records" are symmetric
many-to-many relationships stored as arrays of record IDs, with no exposed join
tables. Airtable attachments are URLs pointing to expiring CDN links. And
Airtable's field types (like "Single Select," "Collaborator," "Barcode") need to
be mapped to appropriate Postgres column types. None of this is insurmountable,
but it means a naive CSV export/import will lose most of your relational
structure.

Let me research the current state of the tooling and then lay out a concrete
migration plan.

```plaintext
Web Search: Airtable export to Postgres migration tool 2024 2025
```

> **Free Airtable to PostgreSQL migration tool | UI Bakery**
> [uibakery.io](https://uibakery.io/move-airtable-to-postgresql)
>
> **How to integrate Airtable base with PostgreSQL | Airtable Community**
> [airtable.com](https://community.airtable.com/other-questions-13/how-to-integrate-airtable-base-with-postgresql-9367)
>
> **Connect Airtable to Postgres: 3 Easy Methods**
> [coefficient.io](https://coefficient.io/postgresql/airtable-to-postgres)
>
> **We made an Airtable to PostgreSQL migration tool. Check out and tell us what
> you think | Airtable Community**
> [airtable.com](https://community.airtable.com/t5/show-tell/we-made-an-airtable-to-postgresql-migration-tool-check-out-and/td-p/37264)
>
> **Airtable to PostgreSQL**
> [airtabletopostgresql.com](https://airtabletopostgresql.com/)
>
> **Automated Airtable to Postgres Migration with n8n | n8n workflow template**
> [n8n.io](https://n8n.io/workflows/4772-automated-airtable-to-postgres-migration-with-n8n/)
>
> **Airtable PostgreSQL Integration - Quick Connect - Zapier**
> [zapier.com](https://zapier.com/apps/airtable/integrations/postgresql)
>
> **How to Migrate from Airtable to PostgreSQL to Increase Your Data Stability
> and Power | Glide Blog**
> [glideapps.com](https://www.glideapps.com/blog/migrate-airtable-to-postgresql)
>
> **How to Load Data from Airtable to Postgres destination?**
> [airbyte.com](https://airbyte.com/how-to-sync/airtable-to-postgresql-destination)
>
> **How to Setup Airtable PostgreSQL Connection in 3 Steps?**
> [hevodata.com](https://hevodata.com/learn/airtable-postgresql-integration/)

```plaintext
Web Search: supabase self-hosted docker compose setup 2025
```

> **Self-Hosting with Docker | Supabase Docs**
> [supabase.com](https://supabase.com/docs/guides/self-hosting/docker)
>
> **Self-Hosting | Supabase Docs**
> [supabase.com](https://supabase.com/docs/guides/self-hosting)
>
> **supabase/docker/docker-compose.yml at master · supabase/supabase**
> [github.com](https://github.com/supabase/supabase/blob/master/docker/docker-compose.yml)
>
> **Self-Hosting Supabase on Docker Swarm · supabase · Discussion #27467**
> [github.com](https://github.com/orgs/supabase/discussions/27467)
>
> **How To Self-Host Supabase On Your Own Computer (Full Guide) | by Christopher
> Mathews | Medium**
> [medium.com](https://medium.com/@christopher.mathews/how-to-self-host-supabase-on-your-own-computer-full-guide-cceac9b740ea)
>
> **The ultimate Supabase self-hosting Guide**
> [activeno.de](https://activeno.de/blog/2023-08/the-ultimate-supabase-self-hosting-guide/)
>
> **Self-Host Supabase: Your Ultimate Setup Guide**
> [crown.edu](https://ccgit.crown.edu/cyber-reels/self-host-supabase-your-ultimate-setup-guide-1764805863)
>
> **How do I seed initial schema/data for self-hosted docker-compose setup? ·
> supabase · Discussion #12554**
> [github.com](https://github.com/orgs/supabase/discussions/12554)
>
> **How to Self-Host Supabase Docker Container | CentLinux**
> [centlinux.com](https://centlinux.com/supabase-docker/)
>
> **Self Hosting Supabase with Docker - Guide - DEV Community**
> [dev.to](https://dev.to/jasper-clarke/self-hosting-supabase-with-docker-guide-5ela)

```plaintext
Web Search: Airtable API export linked records attachments migration script Python
```

> **API Reference — pyAirtable documentation**
> [readthedocs.io](https://pyairtable.readthedocs.io/en/stable/api.html)
>
> **Migration Guide — pyAirtable documentation**
> [readthedocs.io](https://pyairtable.readthedocs.io/en/stable/migrations.html)
>
> **Attachment Fields In Airtable | Airtable Support**
> [airtable.com](https://support.airtable.com/docs/attachment-field)
>
> **How do you export attachments? | Airtable Community**
> [airtable.com](https://community.airtable.com/other-questions-13/how-do-you-export-attachments-11563)
>
> **Can Airtable's own "Export CSV" be triggered via a script? | Airtable
> Community**
> [airtable.com](https://community.airtable.com/development-apis-11/can-airtable-s-own-export-csv-be-triggered-via-a-script-3389)
>
> **Export all airtable data (including files, keeping file<>record relation) |
> Airtable Community**
> [airtable.com](https://community.airtable.com/other-questions-13/export-all-airtable-data-including-files-keeping-file-record-relation-19444)
>
> **Migrate An Airtable Base to SeaTable with this Script [Beta] - Admin Talk -
> SeaTable Forum**
> [seatable.com](https://forum.seatable.com/t/migrate-an-airtable-base-to-seatable-with-this-script-beta/740)
>
> **Automated CSV export via API? - Page 3 - Airtable Community**
> [airtable.com](https://community.airtable.com/t5/development-apis/automated-csv-export-via-api/td-p/46117?page=3)
>
> **Automate Airtable Attachments using Python and AWS | Medium**
> [medium.com](https://sungajiwala54.medium.com/automating-attachment-management-in-airtable-the-watchdog-file-uploader-project-b48cde44cb22)
>
> **Mastering the Art of Exporting Data From Airtable - Oreate AI Blog**
> [oreateai.com](https://www.oreateai.com/blog/mastering-the-art-of-exporting-data-from-airtable/c70ef60978d1bfe82137624068f4c2f3)

```plaintext
Web Search: Airtable API attachment URL expiration time temporary CDN
```

> **Airtable Attachment URL Behavior | Airtable Support**
> [airtable.com](https://support.airtable.com/docs/airtable-attachment-url-behavior)
>
> **How to solve the problem of Airtable attachment URLs expiring after 2 hours
> | Airtable Community**
> [airtable.com](https://community.airtable.com/automations-8/how-to-solve-the-problem-of-airtable-attachment-urls-expiring-after-2-hours-45254)
>
> **How to Fix Airtable Expiring Attachment URLs – Air CDN**
> [aircdn.io](https://aircdn.io/docs/blog/how-to-fix-airtable-expiring-attachment-urls)
>
> **Workaround for expiring attachment URLs - Airtable Questions - TableForums:
> The Airtable Discussion Community**
> [tableforums.com](https://air.tableforums.com/t/workaround-for-expiring-attachment-urls/582)
>
> **Expiring Download URL Attachment Filename | Airtable Community**
> [airtable.com](https://community.airtable.com/automations-8/expiring-download-url-attachment-filename-22737)
>
> **How to solve the problem of Airtable attachment URLs expiring after 2
> hours - Data Sources - Softr Community**
> [softr.io](https://community.softr.io/t/how-to-solve-the-problem-of-airtable-attachment-urls-expiring-after-2-hours/12729)
>
> **Airtable URL expiring - what is the solution? (Zapier x Airtable x Ghost) |
> Airtable Community**
> [airtable.com](https://community.airtable.com/automations-8/airtable-url-expiring-what-is-the-solution-zapier-x-airtable-x-ghost-45099)
>
> **Attachment URL issue. "The link you're trying to visit is not available." |
> Airtable Community**
> [airtable.com](https://community.airtable.com/other-questions-13/attachment-url-issue-the-link-you-re-trying-to-visit-is-not-available-18376)
>
> **Attachments via API After Nov 8 | Airtable Community**
> [airtable.com](https://community.airtable.com/other-questions-13/attachments-via-api-after-nov-8-17691)
>
> **Airtable expire URL images / expiring attachments - Questions - Make
> Community**
> [make.com](https://community.make.com/t/airtable-expire-url-images-expiring-attachments/5057)

Now I have a thorough picture of the landscape. Let me put together a
comprehensive migration plan.

**Airtable → Self-Hosted Supabase Migration Plan**

````markdown
# Airtable → Self-Hosted Supabase Migration Plan

## Overview

This migration has three phases: standing up Supabase, extracting everything
from Airtable via its API, and loading the data into Postgres with proper
relational structure. The critical complexity lives in phase 2 — Airtable's data
model doesn't export cleanly, and attachments require special handling because
their CDN URLs expire after ~2 hours.

---

## Phase 1: Stand up self-hosted Supabase in OrbStack

### 1.1 Clone and configure

```bash
git clone --depth 1 https://github.com/supabase/supabase
cd supabase/docker
cp .env.example .env
```

### 1.2 Generate secrets

You need four secrets. Generate a JWT secret (≥32 chars), then derive the two
API keys from it:

```bash
# Generate JWT secret
node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
```

Go to https://supabase.com/docs/guides/self-hosting/docker#generate-api-keys and
use the JWT tool to generate `ANON_KEY` and `SERVICE_ROLE_KEY` from your JWT
secret. Also generate a strong Postgres password.

### 1.3 Edit `.env`

Set these values (at minimum):

```
POSTGRES_PASSWORD=<your-strong-password>
JWT_SECRET=<your-jwt-secret>
ANON_KEY=<generated-anon-key>
SERVICE_ROLE_KEY=<generated-service-role-key>
SITE_URL=http://localhost:3000
API_EXTERNAL_URL=http://localhost:8000
DASHBOARD_USERNAME=supabase
DASHBOARD_PASSWORD=<your-dashboard-password>
```

### 1.4 Persistent storage

The current docker-compose.yml persists Postgres data in a Docker volume by
default. If you want the data directory outside the repo (recommended for future
Supabase version upgrades), add an explicit bind mount under the `db` service's
`volumes`:

```yaml
volumes:
  - /path/to/your/postgres-data:/var/lib/postgresql/data
```

### 1.5 Trim unnecessary services

For a personal manga database, you likely don't need Logflare/Analytics,
Realtime, or Edge Functions. You _do_ want: `db` (Postgres), `rest` (PostgREST),
`storage` (for cover images), `imgproxy`, `meta` (pg-meta), `studio` (the web
UI), and `kong` (API gateway). Comment out or remove `realtime`,
`analytics`/`logflare`, and `functions` from docker-compose.yml and their
corresponding `depends_on` entries.

### 1.6 Launch

```bash
docker compose pull
docker compose up -d
```

Studio will be at `http://localhost:3000`. The API is at
`http://localhost:8000`. Direct Postgres access is at `localhost:5432` (user
`postgres`, your password).

---

## Phase 2: Extract everything from Airtable

This is where most of the work lives. **Do not use CSV export** — it loses
linked record structure (replacing record IDs with display values), doesn't
handle multi-select or attachment fields well, and attachment URLs in CSVs
expire. Use the Airtable REST API via `pyairtable`.

### 2.1 Install dependencies

```bash
pip install pyairtable requests psycopg2-binary
```

### 2.2 Export strategy: full schema + data dump to JSON

The migration script needs to:

1. **Enumerate all tables** in your base via the Airtable Metadata API
   (`base.schema().tables`). This returns every table's fields with their types,
   options (for selects), and linked table references.

2. **Download all records** from every table, preserving Airtable record IDs
   (`rec...` strings) as a temporary key for resolving links later. The API
   paginates at 100 records per request and rate-limits at 5 req/sec.

3. **Download all attachments immediately.** This is the time-critical step.
   Airtable attachment URLs expire ~2 hours after you retrieve them via API.
   Your script must fetch the attachment URL and download the binary within the
   same pipeline run. Save files locally with a naming convention that preserves
   the association: `{table_name}/{record_id}/{field_name}/{filename}`.

Here's the core extraction logic:

```python
from pyairtable import Api
from pyairtable.metadata import get_base_schema
import requests, json, os, time

AIRTABLE_TOKEN = "pat..."
BASE_ID = "app..."

api = Api(AIRTABLE_TOKEN)
base = api.base(BASE_ID)

# Step 1: Get schema
schema = base.schema()
tables_meta = {t.name: t for t in schema.tables}

# Step 2: Dump all records
dump = {}
for table in schema.tables:
    tbl = base.table(table.name)
    records = tbl.all()
    dump[table.name] = records
    print(f"  {table.name}: {len(records)} records")
    time.sleep(0.5)  # be kind to rate limits

# Step 3: Download attachments
ATTACH_DIR = "./airtable_attachments"
for table_name, records in dump.items():
    table_meta = tables_meta[table_name]
    attach_fields = [
        f.name for f in table_meta.fields
        if f.type == "multipleAttachments"
    ]
    for record in records:
        for field_name in attach_fields:
            attachments = record["fields"].get(field_name, [])
            for att in attachments:
                url = att.get("url")
                filename = att.get("filename", "unknown")
                rec_id = record["id"]
                dest_dir = os.path.join(
                    ATTACH_DIR, table_name, rec_id, field_name
                )
                os.makedirs(dest_dir, exist_ok=True)
                dest_path = os.path.join(dest_dir, filename)
                if not os.path.exists(dest_path):
                    resp = requests.get(url)
                    with open(dest_path, "wb") as f:
                        f.write(resp.content)

# Step 4: Save the full dump for the loading phase
# Serialize records (pyairtable returns dicts)
with open("airtable_dump.json", "w") as f:
    json.dump(
        {name: [r for r in recs] for name, recs in dump.items()},
        f, ensure_ascii=False, indent=2, default=str
    )

# Also save schema for reference
with open("airtable_schema.json", "w") as f:
    json.dump(
        {t.name: {
            "fields": [{
                "name": fld.name,
                "type": fld.type,
                "options": getattr(fld, 'options', None)
            } for fld in t.fields]
        } for t in schema.tables},
        f, ensure_ascii=False, indent=2, default=str
    )
```

### 2.3 What you'll have after extraction

- `airtable_schema.json`: Complete field definitions for all 20 tables,
  including field types, select options, and linked table references
- `airtable_dump.json`: All records with Airtable record IDs preserved, linked
  record fields as arrays of `rec...` IDs
- `airtable_attachments/`: Directory tree of all cover images and other files,
  organized by table/record/field

---

## Phase 3: Design the Postgres schema and load data

### 3.1 Map Airtable field types to Postgres types

| Airtable Type                                 | Postgres Type                | Notes                                                       |
| --------------------------------------------- | ---------------------------- | ----------------------------------------------------------- |
| `singleLineText`, `multilineText`, `richText` | `text`                       |                                                             |
| `number`                                      | `integer` or `numeric`       | Check if decimal in Airtable options                        |
| `currency`                                    | `numeric(10,2)`              |                                                             |
| `percent`                                     | `numeric(5,4)`               | Store as decimal, e.g. 0.45                                 |
| `singleSelect`                                | `text` or enum type          | Consider a lookup table if shared across tables             |
| `multipleSelects`                             | `text[]` (Postgres array)    |                                                             |
| `date`, `dateTime`                            | `date` or `timestamptz`      |                                                             |
| `checkbox`                                    | `boolean`                    |                                                             |
| `url`                                         | `text`                       |                                                             |
| `email`                                       | `text`                       |                                                             |
| `phone`                                       | `text`                       |                                                             |
| `barcode`                                     | `text`                       | For ISBNs/EANs                                              |
| `autoNumber`                                  | `serial` or `integer`        | May want to keep Airtable's values                          |
| `rating`                                      | `smallint`                   |                                                             |
| `duration`                                    | `interval`                   |                                                             |
| `multipleAttachments`                         | Separate `attachments` table | See 3.3                                                     |
| `multipleRecordLinks`                         | Foreign key or join table    | See 3.2                                                     |
| `formula`, `rollup`, `count`, `lookup`        | **Do not migrate**           | Recompute as views, generated columns, or application logic |

### 3.2 Convert Airtable linked records to proper foreign keys

This is the single hardest part of the migration. Airtable's linked record
fields are symmetric many-to-many by default (creating a link in table A
automatically creates the reverse link in table B). You need to analyze each
link field and determine whether the actual relationship is:

- **Many-to-one** (e.g., Volume → Series): Add a `series_id` foreign key column
  to the volumes table. Most of your links are probably this type.
- **Many-to-many** (e.g., Volume → Creators for anthologies): Create a join
  table like `volume_creators(volume_id, creator_id, role)`.
- **One-to-one** (rare): FK on either side with a unique constraint.

The analysis process:

1. List all `multipleRecordLinks` fields from your schema dump
2. For each, check: does the field typically contain one linked record or
   multiple? (Query your dump to check max cardinality)
3. Decide on FK vs. join table
4. Note: Airtable creates _two_ link fields per relationship (one on each side).
   You only need to migrate one direction — the one you designate as the FK
   owner or the join table.

### 3.3 Handle attachments via Supabase Storage

Supabase Storage is built on top of Postgres with an S3-compatible API. The
plan:

1. Create a storage bucket for cover images: via Studio UI or API call to
   `http://localhost:8000/storage/v1/bucket` with
   `{ "id": "covers", "name": "covers", "public": true }`
2. Upload each attachment file from `airtable_attachments/` to the bucket, using
   a path that encodes the table and record:
   `covers/{table_name}/{new_record_uuid}/{filename}`
3. Store the Supabase Storage path (not a full URL) in a `cover_image_path text`
   column. Construct the full URL at query time:
   `{SUPABASE_URL}/storage/v1/object/public/covers/{path}`

This gives you permanent, non-expiring URLs — a major upgrade from Airtable.

### 3.4 The loading script

The loading phase works in three passes:

**Pass 1: Create tables and insert records (without links)**

```python
import json, psycopg2, uuid

# Load the dumps
with open("airtable_dump.json") as f:
    dump = json.load(f)
with open("airtable_schema.json") as f:
    schema = json.load(f)

conn = psycopg2.connect(
    host="localhost", port=5432,
    dbname="postgres", user="postgres",
    password="<your-password>"
)

# Build a mapping from Airtable record IDs to new UUIDs
id_map = {}  # rec_xxx -> uuid

for table_name, records in dump.items():
    for record in records:
        new_id = str(uuid.uuid4())
        id_map[record["id"]] = new_id
```

For each table, generate a `CREATE TABLE` statement from the schema mapping
(3.1), inserting scalar fields only. Populate records using the new UUIDs as
primary keys.

**Pass 2: Resolve links**

After all records exist with their new UUIDs, iterate through link fields. For
each linked record array, look up the target UUID in `id_map` and either set the
FK column or insert into the join table.

**Pass 3: Upload attachments**

Iterate through `airtable_attachments/`, upload each file to Supabase Storage,
and update the corresponding record's image path column.

### 3.5 Handle computed fields

Airtable formula, rollup, count, and lookup fields should **not** be migrated as
stored data. Instead:

- **Lookups**: Replace with JOINs in your queries or create Postgres VIEWs
- **Rollups/Counts**: Replace with aggregate queries or materialized views
- **Formulas**: Implement as Postgres generated columns (if simple) or computed
  in application code

---

## Phase 4: Verify and cut over

### 4.1 Verification checklist

- [ ] Record counts match across all tables
- [ ] Spot-check 10-20 records per table for data integrity
- [ ] All linked records resolve correctly (no orphaned FKs)
- [ ] Cover images load from Supabase Storage URLs
- [ ] Multi-select arrays preserved correctly
- [ ] Japanese text (kanji, hiragana, katakana) renders correctly (Postgres uses
      UTF-8 by default, so this should be fine, but verify)
- [ ] Date fields haven't shifted timezone

### 4.2 Build your schema's quality-of-life features

Once the data is in Postgres, you gain capabilities Airtable couldn't provide:

- **Full-text search** in Japanese using `pg_bigm` or `pgroonga` extensions (far
  better than Airtable's search for CJK text)
- **Materialized views** for complex aggregations (e.g., "series with missing
  volumes")
- **Row-level security** if you ever want to expose the API
- **Triggers** for computed fields that need to update when dependencies change
- **JSONB columns** for semi-structured metadata that varies across records

### 4.3 Parallel run

Keep Airtable active for 2-4 weeks after migration. During this period, any new
data entry goes into Supabase, but you can reference Airtable if you discover
missing or corrupted records.

---

## Key risks and mitigations

| Risk                                              | Mitigation                                                                                                                                   |
| ------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Attachment URLs expire before download completes  | Run extraction on a fast connection; parallelize downloads with asyncio/aiohttp; if a download fails, re-fetch the record to get a fresh URL |
| Airtable API rate limit (5 req/sec)               | Add `time.sleep(0.2)` between requests; for ~20 tables with thousands of records, expect extraction to take 15-30 minutes                    |
| Linked record analysis is wrong (FK vs. M2M)      | You know your data model best — review each link field manually before writing the schema DDL                                                |
| pyairtable schema API doesn't expose all metadata | Supplement with the REST API directly (`GET /v0/meta/bases/{baseId}/tables`) for full field option details                                   |
| Docker resource pressure on laptop                | Supabase's full stack uses ~2-4GB RAM; OrbStack is more efficient than Docker Desktop, so you should be fine on a modern Mac                 |

---

## Estimated timeline

| Step                                              | Time                                                       |
| ------------------------------------------------- | ---------------------------------------------------------- |
| Supabase setup + configuration                    | 1-2 hours                                                  |
| Write extraction script + test on one table       | 2-3 hours                                                  |
| Full extraction run (all tables + attachments)    | 30-60 minutes (automated)                                  |
| Design Postgres schema (analyze links, write DDL) | 4-8 hours (this is the most intellectually demanding part) |
| Write + test loading script                       | 4-6 hours                                                  |
| Upload attachments to Storage                     | 30-60 minutes (automated)                                  |
| Verification + cleanup                            | 2-4 hours                                                  |
| **Total**                                         | **~2-3 focused days**                                      |
````

Here's the full migration plan. Let me highlight the parts that are most
specific to your situation and where I'd focus your attention:

**The attachment problem is the scariest part.** Airtable attachment URLs expire
after approximately 2 hours, so your extraction script must download every cover
image within that window. With thousands of covers, you'll want to parallelize
the downloads with `asyncio`/`aiohttp` rather than doing them sequentially. The
good news is that once they're in Supabase Storage, you get permanent public
URLs — a genuine upgrade.

**Schema design is where you'll spend the most brain cycles.** With 20 relations
and 10-30 attributes each, the link field analysis is a real project. You know
better than any tool which of your Airtable links are truly many-to-many (like
Volume ↔ Creators for anthologies) versus many-to-one (like Volume → Series,
Series → Publisher, Series → Imprint). I'd suggest mapping those out on paper
first before writing any DDL. The plan includes a systematic approach: dump the
schema, check cardinality of each link field against your actual data, then
decide FK vs. join table.

**Skip formula/rollup/count/lookup columns entirely.** These are computed fields
in Airtable and should be recomputed in Postgres as views, generated columns, or
application-level queries. Migrating them as stored data is fragile and wrong.

**One thing the plan doesn't cover in detail but is worth mentioning**: once
you're in Postgres, you should seriously consider the `pgroonga` extension for
full-text search over Japanese text. Airtable's search is atrocious for CJK
characters, and having proper Japanese text search across your series names,
creator names (in kanji and hiragana), and imprint names would be a significant
quality-of-life improvement for the metadata workflows we discussed in the
earlier research.

What questions do you have? I'm also happy to dive deeper into any specific part
— for instance, I could help you design the actual Postgres schema if you want
to share your current Airtable table structure.

## Prompt:

3/7/2026, 10:24:35 AM

what (F)OSS tools are useful for the semi-freeform ETL tasks involved in
migrating from AirTable to Supabase?

## Response:

3/7/2026, 10:25:43 AM

Good question — you're looking for tools that can handle the messy middle ground
between "fully automated pipeline" and "I'm manually copying fields one by one."
Let me survey what's actually out there and useful for this specific kind of
migration.

```plaintext
Web Search: open source ETL tool semi-structured data migration Python 2024 2025
```

> **10 Best Python ETL Tools to Consider in 2025**
> [hevodata.com](https://hevodata.com/learn/python-etl-tools/)
>
> **dltHub: ELT as Python Code** [dlthub.com](https://dlthub.com/)
>
> **7 open-source ETL tools for data integration in 2024 – n8n Blog**
> [n8n.io](https://blog.n8n.io/open-source-etl-tools/)
>
> **A Beginner’s Guide to Automating ETL Pipelines with Open-Source Tools | by
> Mahitha Dodda | Medium**
> [medium.com](https://medium.com/@mahithadodda921/a-beginners-guide-to-automating-etl-elt-pipelines-with-open-source-python-tools-95784bb6deae)
>
> **Open Source Python ETL | Hacker News**
> [ycombinator.com](https://news.ycombinator.com/item?id=40723356)
>
> **The Best Free ETL Tools for Efficient Data Integration**
> [integrate.io](https://www.integrate.io/blog/the-best-open-source-etl-tools-for-efficient-data-integration/)
>
> **8 Best Open Source ETL Tools for Data Integration**
> [airbyte.com](https://airbyte.com/top-etl-tools-for-sources/open-source-etl-tools)
>
> **10 Python ETL Tools That'll Actually Matter in 2026 | Airbyte**
> [airbyte.com](https://airbyte.com/top-etl-tools-for-sources/python-etl-tools)
>
> **10 In-demand Python ETL Tools and Frameworks for 2025**
> [turing.com](https://www.turing.com/kb/top-10-python-etl-tools-and-frameworks)
>
> **Top Open Source ETL Frameworks in 2026 + Alternatives | Integrate.io**
> [integrate.io](https://www.integrate.io/blog/open-source-etl-frameworks-revolutionizing-data-integration/)

```plaintext
Web Search: dlt python "data load tool" Airtable source connector postgres
```

> **dlt: the data loading library for Python**
> [dlthub.com](https://dlthub.com/product/dlt)
>
> **GitHub - dlt-hub/dlt: data load tool (dlt) is an open source Python library
> that makes data loading easy 🛠️** [github.com](https://github.com/dlt-hub/dlt)
>
> **DLT is Great!. Learn the basics of dlt with this… | by Jordi Puig | Medium**
> [medium.com](https://medium.com/@jordipuig37/dlt-is-great-f90fea847e52)
>
> **Introduction to data load tool (dlt): A Python Library for Simple Data
> Ingestion**
> [substack.com](https://pipeline2insights.substack.com/p/introduction-to-data-load-tool-dlt)
>
> **dltHub: ELT as Python Code** [dlthub.com](https://dlthub.com/)
>
> **Introduction to dlt: An Open-Source Python Library for Data Ingestion**
> [substack.com](https://thedatatoolbox.substack.com/p/introduction-to-dlt-an-open-source)
>
> **Simplifying Data Loading with `dlt`: An Open-Source Solution for Live
> Datasets | by Nagilla Venkatesh | Medium**
> [medium.com](https://nagilla748.medium.com/simplifying-data-loading-with-dlt-an-open-source-solution-for-live-datasets-55dd2ed4eb71)
>
> **Python ELT with dlthub— why I both love and hate data load tool (dlt) | by
> Hugo Lu | Medium**
> [medium.com](https://medium.com/@hugolu87/python-elt-with-dlthub-why-i-both-love-and-hate-data-load-tool-dlt-93e6ec9d6272)
>
> **GitHub - dlt-hub/dlt-studio: data load tool (dlt) is an open source Python
> library that makes data loading easy 🛠️**
> [github.com](https://github.com/dlt-hub/dlt-studio)
>
> **Data Load Tool (dlt) Part 4: Using pre-built sources and destinations | by
> Nkem Onyemachi | Medium**
> [medium.com](https://medium.com/@Eva_Nkem/data-load-tool-dlt-part-4-using-pre-built-sources-and-destinations-9fb916770112)

```plaintext
Web Search: petl python ETL library table transformation semi-structured
```

> **GitHub - petl-developers/petl: Python Extract Transform and Load Tables of
> Data · GitHub** [github.com](https://github.com/petl-developers/petl)
>
> **10 Best Python ETL Tools to Consider in 2025**
> [hevodata.com](https://hevodata.com/learn/python-etl-tools/)
>
> **petl - Extract, Transform and Load (Tables of Data) — petl v0.11.1
> documentation**
> [pythonhosted.org](https://pythonhosted.org/petl/0.11.1/index.html)
>
> **petl - Extract, Transform and Load — petl 1.7.17.dev7 documentation**
> [readthedocs.io](https://petl.readthedocs.io/latest/)
>
> **Python for ETL: Frameworks, Methods, Use Cases and Tools**
> [portable.io](https://portable.io/learn/python-etl-tools)
>
> **PETL Vs Pandas | Pandas Vs PETL for ETL in Data Science**
> [analyticsvidhya.com](https://www.analyticsvidhya.com/blog/2021/05/pandas-vs-petl-for-etl/)
>
> **GitHub - IlamaranMagesh/PythonETL-Oracle: ETL process in Oracle database
> using a python library 'Petl'**
> [github.com](https://github.com/IlamaranMagesh/PythonETL-Oracle)
>
> **petl** [pypi.org](https://pypi.org/project/petl/)
>
> **10 Python ETL Tools That'll Actually Matter in 2026 | Airbyte**
> [airbyte.com](https://airbyte.com/top-etl-tools-for-sources/python-etl-tools)
>
> **PETL Powerhouse: Exploring the Versatility of Python’s ETL tool 🏭 | by
> Manoj Das | Medium**
> [medium.com](https://medium.com/@HeCanThink/petl-powerhouse-exploring-the-versatility-of-pythons-etl-tool-7f0248780c76)

```plaintext
Web Search: Airbyte Airtable connector postgres self-hosted open source
```

> **How to Load Data from Airtable to Postgres destination?**
> [airbyte.com](https://airbyte.com/how-to-sync/airtable-to-postgresql-destination)
>
> **ETL to Airtable | Open-source Data Integration | Airbyte**
> [airbyte.com](https://airbyte.com/connectors/airtable)
>
> **Postgres Connector | Airbyte Documentation**
> [airbyte.com](https://docs.airbyte.com/integrations/sources/postgres)
>
> **GitHub - airbytehq/airbyte: The leading data integration platform for ETL /
> ELT data pipelines from APIs, databases & files to data warehouses, data lakes
> & data lakehouses. Both self-hosted and Cloud-hosted. · GitHub**
> [github.com](https://github.com/airbytehq/airbyte)
>
> **ETL to Postgres | Open-source Data Integration | Airbyte**
> [airbyte.com](https://airbyte.com/connectors/postgresql)
>
> **Top ETL Tools for Airtable Integration in 2026 | Airbyte**
> [airbyte.com](https://airbyte.com/top-etl-tools-for-sources/airtable)
>
> **ETL to Postgres destination | Open-source Data Integration | Airbyte**
> [airbyte.com](https://airbyte.com/connectors/postgresql-destination)
>
> **airbyte/airbyte-integrations/connectors/source-postgres/src/main/java/io/airbyte/integrations/source/postgres/PostgresSource.java
> at master · airbytehq/airbyte**
> [github.com](https://github.com/airbytehq/airbyte/blob/master/airbyte-integrations/connectors/source-postgres/src/main/java/io/airbyte/integrations/source/postgres/PostgresSource.java)
>
> **Top Features to Look for in Open-Source Data Integration Tools | Airbyte**
> [airbyte.com](https://airbyte.com/data-engineering-resources/open-source-data-integration-tools)
>
> **Airtable Integrations for Seamless Data Sync | Airbyte**
> [airbyte.com](https://airbyte.com/integrations/airtable)

Now I have a clear picture of the tool landscape. Let me give you a practical,
opinionated assessment rather than a listicle.

The honest answer is that most of the FOSS ETL tools out there are designed for
a different problem than yours. The typical ETL pipeline moves data between two
well-structured systems on a recurring schedule. Your migration is a one-shot
process with a lot of human judgment involved — deciding which Airtable link
fields are M2M vs. FK, downloading expiring attachments, mapping freeform field
types to Postgres column types. That said, several tools are genuinely useful at
specific stages. Here's how I'd think about it:

**For the extraction layer: `pyairtable` is the right tool, and there's no
reason to abstract above it.** Airbyte has an Airtable source connector and a
Postgres destination connector, and it can be self-hosted as open source, but it
would flatten your data into a denormalized staging schema with no understanding
of your relational model. You'd still need to write all the transformation logic
to turn Airbyte's output into your target Postgres schema. For a one-shot
migration of 20 tables, the overhead of standing up Airbyte (which is itself a
multi-container Docker deployment) just to avoid writing `table.all()` loops in
Python isn't worth it. `pyairtable` gives you direct access to the Airtable
metadata API, field types, linked record IDs, and attachment URLs — all the raw
material you need.

**For the transformation layer, there are three tools worth considering:**

**`dlt` (data load tool)** is the most interesting option. It's a lightweight
open-source Python library designed to load data from messy sources into
structured datasets, with built-in schema inference, automatic normalization of
nested data, and a native Postgres destination. Where it shines for your case is
that it handles the grunt work of creating tables, managing types, and dealing
with nested JSON structures. You could feed it the raw Airtable API output and
it would auto-create a reasonable first-pass schema. The limitation is that its
auto-inferred schema won't match your ideal relational design — it would create
separate child tables for arrays (like multi-select fields and linked records)
rather than proper FK columns. So you'd use dlt for the initial bulk load into a
staging schema, then write SQL to reshape into your final schema. This two-phase
approach (load raw, then transform in Postgres) is actually quite clean.

**`petl`** is the opposite philosophy — a lightweight library with an
easy-to-use API for manipulating tabular data that is more memory efficient than
pandas because it doesn't load the entire dataset into memory on every
operation. It's great for the fiddly per-table transformation work: renaming
columns, converting types, resolving Airtable record IDs to UUIDs, splitting
multi-value fields into join table rows. It's streaming/lazy by default, which
is nice for large tables. The API is functional-style chaining
(`table | rename(...) | convert(...) | todb(...)`) which maps well to ETL
thinking. It won't help you with schema creation or the overall orchestration,
but for the actual row-by-row data munging, it's cleaner than raw pandas.

**Plain pandas + psycopg2/SQLAlchemy** is the pragmatic default. You already
know pandas. For a one-shot migration with your level of Python experience, the
overhead of learning a new library's API may not be worth the marginal
improvement in code cleanliness. Pandas `read_json` → transform → `to_sql` is a
perfectly valid approach, and SQLAlchemy gives you the `create_engine` +
`to_sql` path straight into Postgres.

**For the attachment migration specifically: `aiohttp` + `asyncio`** is what you
want. This isn't an ETL tool per se, but the attachment download is the most
time-sensitive part of the migration (2-hour expiry window, thousands of files).
A simple async download script that pulls 10-20 files concurrently will get
through your cover images in minutes rather than the hour-plus a sequential
approach would take.

**For the schema design and SQL transformation phase: raw SQL or `dbt-core`** —
but honestly, for a one-shot migration, raw SQL is simpler. `dbt` is designed
for recurring transformation workflows with version-controlled models, tests,
and documentation. That's overkill for a migration, but it could become very
useful _after_ the migration if you want to maintain materialized views for
things like "series with missing volumes" or "volumes I need that are available
on CDJapan." If you're already thinking about building the ongoing manga
tracking pipeline we discussed earlier, standing up dbt-core now and writing
your post-migration transforms as dbt models could pay off down the line.

**One tool I'd specifically recommend against for your case: n8n.** It shows up
in a lot of ETL tool lists and there's even a community template for
Airtable-to-Postgres migration, but n8n is a visual workflow automation tool
designed for recurring integrations, not a data migration tool. The visual
canvas becomes unwieldy for complex transformation logic, and it abstracts away
exactly the things you need fine-grained control over (link field resolution,
schema design decisions).

**My recommended stack for your specific migration:**

The extraction phase uses `pyairtable` for API access and `aiohttp` for parallel
attachment downloads. The transformation and loading phase uses `dlt` to do an
initial raw load into a `staging` schema in Postgres, preserving all the
Airtable field data as-is with auto-inferred types. Then you write SQL migration
scripts (potentially organized as dbt models if you want that structure) to
reshape the staging data into your final relational schema — creating proper FK
columns, building join tables for M2M relationships, mapping single-select
values, and so on. Finally, you use the Supabase Storage API (just HTTP PUTs
with `requests` or `aiohttp`) to upload the downloaded attachments and update
the relevant records with their storage paths.

This approach gives you a clean separation between "get the data out of Airtable
faithfully" and "reshape it into the schema I actually want," which means you
can iterate on the schema design without having to re-extract from Airtable
every time.

## Prompt:

3/7/2026, 10:36:20 AM

I'm a semi-obsessive database designer with considerable experience building SQL
DDL from scratch, creating ERDs for presentation and visualization of database
structure, and producing stepwise migration scripts to reshape data from one
schema into another. I like to take my schemas up to higher levels of
normalization (my general target is 5NF, just for fun). In fact, I frequently
get lost in the sauce and have to refocus on what I'm actually trying to do.
Professionally, I've cleaned up badly-normalized databases where there has been
conflation between online and historical data sets, denormalization to hundreds
of columns, and tables on which view materialization and ETL jobs have to run on
multi-billion row tables on a daily basis and run migrations where the
individual migration steps require multi-day (in some cases, multi-week) QA
processes. However, I actually know very little about pandas, and Python in
particular is a language and ecosystem in which I'm comparatively weak (and
would like to grow stronger). I've done what I can to build out my Airtable
database in a relational fashion, and you have clearly pointed to the primary
problem I've been dealing with, which is that projection and joins are limited
by the way that Airtable abstracts associations between relations. It sounds
like if I can produce PostgreSQL DDL with my ideal database shape, some mixture
of pyairtable, dlt, and your assistance in crafting the necessary Python will
get me where I want to go. Does this seem accurate to you?

## Response:

3/7/2026, 10:36:41 AM

Yes, that's exactly right, and your background makes this significantly easier
than I was originally calibrating for. A few thoughts on why:

The hardest part of this migration _for most people_ is the schema design phase
— figuring out what the relational model should actually look like,
understanding cardinality, deciding where to normalize and where not to. You've
already been doing that work inside Airtable's constraints for years, and you
clearly have strong opinions (correct ones, from what I can tell) about what the
schema _should_ look like. The fact that you've been frustrated by Airtable's
inability to express proper joins and projections means you've already been
mentally modeling the schema you want — you just haven't been able to build it.

So the plan is straightforward and plays to your strengths:

**You produce the DDL.** This is where your expertise lives. Design the target
schema in Postgres the way you've always wanted it — proper FKs, join tables for
M2M relationships, normalization to 5NF if that's what makes you happy,
appropriate check constraints, indexes for the query patterns you actually use.
You know the domain, you know the data, and you know what queries you're going
to run against it. I can review the DDL if you want a second pair of eyes, but
this is your wheelhouse.

**I help you build the Python extraction and loading pipeline.** This is where
`pyairtable` and `dlt` come in, and where my assistance is most useful. Given
your DDL, I can help you write a script that pulls everything out of Airtable
via the API (with parallel attachment downloads), stages it as intermediate
JSON, and then loads it into your target schema with proper FK resolution. Since
you're looking to grow your Python skills, this is actually a great learning
project — the code will be doing things like dictionary comprehension over API
responses, async I/O for the attachment downloads, and psycopg2 parameterized
queries for the inserts. Real, useful patterns rather than toy examples.

**The mapping layer is where we collaborate.** The part that requires both
domain knowledge and code is the transformation logic: which Airtable table maps
to which Postgres table(s), how linked record fields decompose into FKs versus
join table rows, how multi-select fields get normalized, and what to do about
the 10% of your collection that doesn't have MangaUpdates entries or ISBNs. You
know the answers to all of these questions at the domain level; I can translate
those answers into Python.

One practical suggestion about sequencing: before you start writing DDL, it
would be worth exporting your Airtable schema first (via the metadata API — just
the table names, field names, and field types, not the data). That gives you a
concrete inventory to work from, and it gives me the information I need to help
you build the mapping layer. You could paste the schema dump into our
conversation and we could work through the DDL design together, then move to the
extraction and loading code.

Want to start there?

## Prompt:

3/7/2026, 10:41:13 AM

Yeah, how do I export the schema? My credentials for Airtable are stored on a
different machine, so I either need a script I can plug variables in or a set of
steps I can cut and paste between machines.

## Response:

3/7/2026, 10:41:37 AM

Here's a self-contained script. You'll need to fill in two values: your personal
access token and your base ID.

**Airtable Schema Export Script**

```python
"""
Airtable Schema Export
======================
Exports your base's full schema (tables, fields, types, linked table
references) to a JSON file you can share for migration planning.

Prerequisites:
    pip install requests

Usage:
    1. Set the two variables below
    2. Run: python airtable_schema_export.py
    3. Output: airtable_schema.json in the current directory

Finding your credentials:
    - Personal Access Token: https://airtable.com/create/tokens
      (create one with schema.bases:read scope for your base)
    - Base ID: open your base in a browser, it's the "app..." string
      in the URL: https://airtable.com/appXXXXXXXXXXXXXX/...
"""

import requests, json, sys

# ============================================================
# FILL THESE IN
# ============================================================
AIRTABLE_PAT = "patXXXXXXXXXXXXXXXXXX"   # your personal access token
BASE_ID      = "appXXXXXXXXXXXXXX"        # your base ID
# ============================================================

OUTPUT_FILE = "airtable_schema.json"

def export_schema():
    url = f"https://api.airtable.com/v0/meta/bases/{BASE_ID}/tables"
    headers = {"Authorization": f"Bearer {AIRTABLE_PAT}"}

    resp = requests.get(url, headers=headers)
    if resp.status_code != 200:
        print(f"Error {resp.status_code}: {resp.text}", file=sys.stderr)
        sys.exit(1)

    raw = resp.json()
    tables = []

    for t in raw.get("tables", []):
        fields = []
        for f in t.get("fields", []):
            field_info = {
                "id": f.get("id"),
                "name": f.get("name"),
                "type": f.get("type"),
            }
            # Capture options — this is where linked table IDs,
            # select choices, formula expressions, etc. live
            if "options" in f:
                field_info["options"] = f["options"]

            # Capture description if present
            if "description" in f:
                field_info["description"] = f["description"]

            fields.append(field_info)

        tables.append({
            "id": t.get("id"),
            "name": t.get("name"),
            "description": t.get("description"),
            "primaryFieldId": t.get("primaryFieldId"),
            "fields": fields,
        })

    output = {
        "baseId": BASE_ID,
        "tableCount": len(tables),
        "tables": tables,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as fp:
        json.dump(output, fp, ensure_ascii=False, indent=2)

    # Also print a human-readable summary to stdout
    print(f"Exported {len(tables)} tables to {OUTPUT_FILE}\n")
    for t in tables:
        link_fields = [
            f for f in t["fields"]
            if f["type"] == "multipleRecordLinks"
        ]
        attach_fields = [
            f for f in t["fields"]
            if f["type"] == "multipleAttachments"
        ]
        print(f"  {t['name']}")
        print(f"    {len(t['fields'])} fields", end="")
        if link_fields:
            print(f", {len(link_fields)} links", end="")
        if attach_fields:
            print(f", {len(attach_fields)} attachment fields", end="")
        print()

if __name__ == "__main__":
    export_schema()
```

The only dependency is `requests` (`pip install requests`). The script hits the
Airtable metadata API, which returns the complete field definitions including
the `options` object on each field — that's where the important structural
information lives, like which table a linked record field points to, what
choices exist in single/multi-select fields, and what expressions drive formula
fields.

To get your credentials: the personal access token is created at
`airtable.com/create/tokens` — you'll need to give it the `schema.bases:read`
scope for your base. The base ID is the `appXXXXXXXX` string in your browser's
URL bar when you have the base open.

The output JSON preserves everything we need for the DDL design phase. When you
paste it back here, I'll be able to see every table, every field's type, which
link fields point where, and what your select options are — enough to work
through the schema mapping together.

## Prompt:

3/7/2026, 10:43:54 AM

I'm going to start building a Python project with utility scripts for doing the
migration. What's the standard way for bootstrapping a new venv-based uv
workspace for this kind of project? e.g. how do I set it up, how do I get
`requests` installed, and what elements of the configuration do I check into
version control? I'm learning `jj` and adjusting to its workflow, so that's the
VCS I'll be using for this project.

## Response:

3/7/2026, 10:44:15 AM

Good choices. `uv` has mostly replaced the `pip` + `venv` + `pip-tools` stack
for new Python projects. Here's the setup:

```bash
# Create the project directory and initialize it
mkdir manga-migration
cd manga-migration

# Initialize a uv project — this creates pyproject.toml, .python-version,
# a src layout, and a .venv in one shot
uv init

# Add your first dependency
uv add requests

# Verify it works
uv run python -c "import requests; print(requests.__version__)"
```

`uv init` creates this structure:

```text
manga-migration/
├── .python-version          # pinned Python version (e.g. "3.13")
├── .venv/                   # the virtual environment
├── pyproject.toml           # project metadata + dependencies
├── uv.lock                  # exact locked versions of all deps
├── src/
│   └── manga_migration/
│       └── __init__.py
└── main.py                  # stub entrypoint (you can delete this)
```

`uv add requests` does three things: adds `requests` to the
`[project.dependencies]` list in `pyproject.toml`, resolves the full dependency
tree, and writes the lockfile. When you later need `pyairtable`,
`psycopg2-binary`, `aiohttp`, etc., it's just
`uv add pyairtable psycopg2-binary aiohttp`.

To run any script in the project:

```bash
# uv run activates the venv automatically
uv run python src/manga_migration/export_schema.py

# or for one-off scripts you drop in the root
uv run python export_schema.py
```

You never need to manually activate the venv — `uv run` handles it. But if
you're in a shell and want tab completion or want to run things without the
`uv run` prefix, you can do `source .venv/bin/activate` just like classic venv.

For version control, here's your `.gitignore` (jj respects `.gitignore` for its
tracking):

```gitignore
# Virtual environment
.venv/

# Python bytecode
__pycache__/
*.pyc

# Credentials / local config
.env
```

The key thing: **check in both `pyproject.toml` and `uv.lock`**. The pyproject
declares what you depend on, the lockfile pins exact versions so the project
reproduces identically on another machine. This is analogous to `Cargo.toml` +
`Cargo.lock` or `package.json` + `package-lock.json`.

To initialize jj and make your first change:

```bash
# Initialize jj in the project directory
jj git init

# jj automatically tracks new files that aren't gitignored,
# so your first change already contains everything.
# Describe it:
jj describe -m "Initialize manga migration project with uv"
```

One thing worth knowing about `uv` that's different from pip: if you want to
store your Airtable PAT and base ID without checking them in, create a `.env`
file (which is in your `.gitignore`) and read it from your scripts:

```bash
# .env (not checked in)
AIRTABLE_PAT=patXXXXXXXXXX
BASE_ID=appXXXXXXXXXX
```

Then in your Python scripts:

```python
import os
from dotenv import load_dotenv

load_dotenv()

AIRTABLE_PAT = os.environ["AIRTABLE_PAT"]
BASE_ID = os.environ["BASE_ID"]
```

That requires `uv add python-dotenv`. Alternatively, if you want zero extra
dependencies, you can just `export` the variables in your shell before running
the scripts and use `os.environ` directly — a matter of preference.

## Prompt:

3/7/2026, 1:14:21 PM

Is there an easy way to make NeoVim aware of my uv environment without running
`uv run nvim <file_to_edit.py>` each time I update the file?

## Response:

3/7/2026, 1:14:37 PM

Yes. The core issue is that your LSP server (probably pyright or pylsp via
Mason) needs to know where the `.venv` Python interpreter lives so it can
resolve imports. There are a couple of approaches:

**Simplest: just tell Neovim to use the local `.venv` automatically.** If you're
using `neovim/nvim-lspconfig`, most Python LSP servers will auto-detect a
`.venv` in the project root. Pyright does this by default — it walks up from the
file being edited looking for a `.venv` directory and uses that interpreter. So
if your project structure is:

```text
manga-migration/
├── .venv/        ← pyright finds this automatically
├── pyproject.toml
└── ...
```

...then it should just work out of the box with no configuration. Open a `.py`
file in the project, and pyright will resolve `import requests`,
`import pyairtable`, etc. against the venv's site-packages.

**If auto-detection isn't working**, you can make it explicit by adding a
`pyrightconfig.json` to your project root:

```json
{
  "venvPath": ".",
  "venv": ".venv"
}
```

This is safe to check into version control since it's a relative path that will
work for anyone who has cloned the project and run `uv sync`.

**If you're using `basedpyright` or `pylsp` instead of `pyright`**, the same
`.venv` auto-detection generally works, but you can also set the Python path
explicitly in your `lspconfig` setup:

```lua
require('lspconfig').pyright.setup({
  settings = {
    python = {
      pythonPath = ".venv/bin/python",
    },
  },
})
```

The one thing to watch out for: if you `uv add` a new package while Neovim is
open, the LSP server won't immediately see the new package. A quick
`:LspRestart` will pick it up. Some people bind that to a keymap for
convenience.

## Prompt:

3/7/2026, 1:15:10 PM

I'm using whatever LazyVim uses out of the box

## Response:

3/7/2026, 1:15:17 PM

LazyVim ships with basedpyright as its default Python LSP (it switched from
pyright a while back). basedpyright auto-detects `.venv` in the project root the
same way pyright does, so if you're opening files from within your
`manga-migration/` directory, it should resolve your uv-managed dependencies
with no configuration at all.

If you hit a case where it's not picking things up, `:LspRestart` after a
`uv add` is the main thing to know. Otherwise you shouldn't need to touch
anything.

## Prompt:

3/7/2026, 1:18:50 PM

I ran `nvim scripts/airtable-schema-export.py` from the project root directory
and Pyright (via the LSP) is not picking up that I have dotenv added to the
venv. Is there anything I should look for in the output of :LspInfo?

## Response:

3/7/2026, 1:19:02 PM

When you run `:LspInfo`, the key thing to look for is the **"Root directory"**
line (sometimes labeled "root_dir" or "workspace folder"). If it shows your
`manga-migration/` project root, then basedpyright knows where to look for the
`.venv` and the issue is something else. If it shows something unexpected — like
your home directory, or the `scripts/` subdirectory — then it hasn't found your
project root, which means it's not finding your `.venv` either.

basedpyright (and pyright) determine the project root by walking up from the
open file looking for markers like `pyproject.toml`, `pyrightconfig.json`, or
`.git`. Since you initialized jj with `jj git init`, you should have a `.git`
directory (jj uses git as its storage backend), and you have `pyproject.toml` at
the root, so both markers should be present.

The most likely problem: check that you launched nvim from the project root, not
from inside `scripts/`. Even though you passed a relative path
`scripts/airtable-schema-export.py`, some LSP configurations can get confused
about the workspace root depending on your working directory.

If the root directory looks correct in `:LspInfo`, the next thing to check is
whether the detected Python path points to your `.venv/bin/python`. You can
verify what basedpyright is actually using by running this in nvim's command
mode:

```text
:lua print(vim.lsp.get_clients()[1].config.settings.python.pythonPath or "not set")
```

If it's not finding the venv Python, dropping a `pyrightconfig.json` in your
project root is the quickest fix:

```json
{
  "venvPath": ".",
  "venv": ".venv"
}
```

That eliminates any ambiguity about which environment to use.

## Prompt:

3/7/2026, 1:21:54 PM

how do I get into nvim's command mode?

## Response:

3/7/2026, 1:21:58 PM

Just type `:` in normal mode — that's command mode. The `:LspInfo` and
`:lua print(...)` commands I mentioned above are both entered that way. You'll
see the `:` appear at the bottom of the screen, then you type the rest and hit
Enter.

## Prompt:

3/7/2026, 1:23:44 PM

`vim.lsp.get_clients()[1].config.settings.python` is `nil`

## Response:

3/7/2026, 1:23:48 PM

That confirms basedpyright isn't finding your venv. Drop in the
`pyrightconfig.json`:

```json
{
  "venvPath": ".",
  "venv": ".venv"
}
```

Save that at your project root (next to `pyproject.toml`), then `:LspRestart` in
nvim. The `dotenv` import error should clear up.

## Prompt:

3/7/2026, 1:30:39 PM

Where do I look for the base ID for my Airtable database?

## Response:

3/7/2026, 1:30:43 PM

Open your base in a browser. The URL will look like:

```text
https://airtable.com/appXXXXXXXXXXXXXX/tblYYYYYYYYYYYYYY/...
```

The `appXXXXXXXXXXXXXX` part is your base ID.

## Prompt:

3/7/2026, 1:40:40 PM

> File: airtable_schema.json

Here's the Airtable schema:

## Response:

3/7/2026, 1:41:20 PM

This is a beautifully structured database — you've clearly been fighting
Airtable's limitations to maintain proper relational discipline. Let me reflect
back what I see so we can confirm my understanding before you start writing DDL.

**The core entity graph has 14 tables that decompose into a few clear domains:**

**Collection items (the things you own or want to own):**

- **漫画の巻** — physical manga volumes. The central table, linking to series,
  creators (M2M, for anthologies), imprint (FK), and purchase (FK). Has a rich
  status lifecycle from "research" through "shelved"/"boxed".
- **電子の巻** — digital manga volumes. Structurally almost identical
  to 漫画の巻 but with different statuses (nas, iPad, online-only) and an
  additional "last chapter" field. The parallelism between these two tables is
  striking — they share the same links to series, creators, imprint, and
  purchase.
- **本巻** — light novel / book volumes. Similar structure to manga volumes but
  with separate author and illustrator links to creators (a nice distinction —
  manga doesn't need this because the mangaka is typically both).
- **同人誌** — doujinshi. Links to creators, circles, and series, with content
  rating and event metadata. No purchase link to the purchases table (purchases
  tracked differently for doujinshi, or just not tracked?).
- **issues** — periodical issues (magazine issues). Links to periodical (FK),
  purchases, and stories. Has both a cover date and a sale date, which is a
  smart distinction.

**Bibliographic metadata:**

- **series** — the conceptual work spanning volumes. Tracks both JP and EN
  publication status (volume counts, licensed status, publisher on each side).
  Links out to all four volume-type tables plus stories. Has the `last checked`
  field you use for monitoring new releases. The "I am _not_ normalizing these
  into yet another habtm" comment on `US series page` made me laugh.
- **stories** — individual chapters/one-shots published in periodical issues.
  Links to publication (issues), mangaka, and series. This is how you track
  serialization — a story belongs to a series and appears in an issue.
- **periodicals** — magazines (Comic Yuri Hime, etc.). Has demographic,
  schedule, and publisher link. The bridge between publishers and the serialized
  content ecosystem.

**Industry entities:**

- **creators** — the people. Rich metadata: name in kanji, kana reading (音読み)
  for gojūon sorting, romaji, doujinshi pseudonym, circle name, and URLs for
  Baka Updates, Bluesky, X, Pixiv, and BOOTH. Links to manga volumes, digital
  volumes, books (as author and illustrator separately), doujinshi, and stories.
- **circles** — doujinshi circles. Separate from creators, with their own
  social/commerce URLs. Links to doujinshi.
- **imprints** — the shelf-level identity. Spine text (what you actually see on
  the shelf), imprint name, associated magazine, publisher FK, logotype image,
  and web URL.
- **publishers** — companies. Self-referential parent company link, country, and
  reverse links to imprints, series (both JP and US sides), and periodicals.

**Acquisition tracking:**

- **purchases** — orders/transactions. Links to store (FK) and to volumes across
  three item tables (manga, LN, issues) plus digital volumes. Tracks shipping
  method, costs in both yen and dollars, order status lifecycle.
- **stores** — where you buy. Simple reference table.

**A few observations and questions before you start the DDL:**

First, the 漫画の巻 / 電子の巻 split. These are structurally near-identical and
both link to the same series, creators, imprint, and purchase tables. In
Postgres, the cleanest approach is probably a single `volumes` table with a
`format` discriminator column (physical, digital) and nullable columns for
format-specific fields (`last_chapter` for digital). This eliminates the
duplication and lets you query across all volumes of a series without a UNION.
But you may have had good reasons for the split in Airtable — do digital volumes
have fundamentally different lifecycle semantics that justify separate tables,
or was this an Airtable workaround?

Second, 同人誌 doesn't link to purchases. Is that intentional (you track
doujinshi purchases differently) or just something you haven't gotten around to?

Third, the creator ↔ volume relationship. On 漫画の巻, `prefersSingleRecordLink`
is `false` on the creators link — confirming this is M2M for anthologies. But
for most non-anthology volumes, it's presumably one or two creators. Do you want
a simple join table (`volume_creators`) or do you want to track the creator's
role (artist, writer, story, letterer, etc.) on the join table?

Fourth, the `stories` ↔ `issues` relationship is M2M, and `stories` ↔ `series`
is marked `prefersSingleRecordLink: true`. So a story belongs to exactly one
series but can appear in multiple issues (reprints?), and an issue contains
multiple stories. Is that right?

Fifth, publishers has a self-referential `parent company` link. This is
currently M2M in Airtable (no `prefersSingleRecordLink`). Is that because a
publisher can genuinely have multiple parents, or should this be a simple
nullable FK in Postgres?

Get me answers to these and I'll be well-positioned to help review your DDL once
you start drafting it.

## Prompt:

3/7/2026, 2:06:27 PM

1. If people still did single-table inheritance / OOP with
   databases, 漫画の巻 and 電子の巻 would make sense as the RDBMS equivalent of
   a tagged union (with a `format` attribute as type discriminator, as you
   noticed. But I have two problems with that approach: I already have a lot of
   views on both tables, and those views have fundamentally different purposes.
   I do have a large collection of digital manga, but because they're digital,
   I'm searching for them rather than browsing them in stores. I still want to
   know when new digital volumes are available, but the shopping problem is much
   simpler: I just search and see if comiXology or Bookwalker (or BOOTH, for
   publications like ガレット) to see if the digital storefronts have them. The
   other is that the two volume types have some disjoint attributes, and the
   denormalization inherent in collapsing them into the same table kinda makes
   me squirm. In practice, I'm rarely viewing the two collections at the same
   time, but I would if I could – my habit is to buy physical volumes in
   Japanese, and buy digital volumes in English. Japanese print quality and
   package design is much better than what American publishers can do, but
   sometimes I just want to sit in bed and read on my iPad. So I often have both
   English and Japanese volumes, and it would be nice to see when I have the
   print Japanese volume for an English digital file, and vice versa.
2. I buy doujinshi directly from their creators at comic fairs like Comiket or
   COMITIA, and that's not really an interesting piece of metadata for me.
   Purchase date, and maybe event name at which a doujinshi was purchased, might
   be interesting, but more interesting would be to know what event a doujinshi
   was _published_ for, as that's typically how they're categorized online. In
   fact, I think I have a field for that already.
3. There are series with separate writers and artists, and today I just treat
   them as multiple creators associated with the volume. I think with both manga
   volumes and light novel volumes I would like to be able to denote the creator
   type for each artist on a volume via a M2M join table (among other things,
   this would allow me to accurately capture a common thing with light novel
   volumes, where there are separate authors, illustrators, and cover artists
   (and sometimes designers)). I also think that having creators associated at
   the volume level is logically correct but conceptually a little strange,
   because non-anthology series are typically filed as having creators
   associated at the series level – in fact, mangaupdates doesn't really break
   out independent volumes, so all creator information is associated at the
   series level (maybe it's different at the API level, I'm just talking about
   the presentation within the site).
4. Yes, a story belongs to a single series and can appear in multiple issues /
   anthologies / collections, and an issue contains multiple stories. There is a
   nuance here, which is that doujinshi (and many anthologies) have a
   child-parent relationship with another series or IP (for instance, the Yagate
   Kimi ni Naru anthologies are all stories by different creators set in the
   same setting as the Yagate Kimi ni Naru series, and I have many doujinshi set
   in the world of Mobile Suit Gundam: The Witch from Mercury, even though I
   don't track that series (as it's an anime) in the database itself. I'm kind
   of hacking around that in the Airtable database right now, but I would like
   to formalize that relationship a little more.
5. Viz (an American manga publisher) is in part a joint venture
   between 集英社 and 小学館, two Japanese publishers. And the relationship
   between the various business units of 角川書店 and 古谷社 is something that
   I'm still mapping out with the help of Japanese wikipedia. I'm not sure that
   even a tree structure is adequate to faithfully capturing this, and it is
   somewhat relevant due to the fact that different bookstores do occasionally
   decide that e.g. enterbrain should be shelved on its own, even though it's
   owned by Kadokawa, or that MediaFactory or ASCIIWorks stuff should be filed
   with the Kadokawa series, even though in many ways they're still freestanding
   companies. (The other area in which this is relevant is mapping out which
   parent company's web site is likely to have the index of metadata about their
   publications, which gets _really_ confusing with 角川書店 . Once I have the
   database in place, I'd love to have Claude help me map that out, as it really
   takes me to the edge of my Japanese ability.)

## Response:

3/7/2026, 2:07:09 PM

These are excellent answers and they significantly clarify the design. Let me
work through the implications:

**On the volume split (1):** Your reasoning is sound, and I think the right
Postgres design is actually neither single-table inheritance nor fully separate
tables, but rather a shared base table with format-specific extension tables.
Something like a `volumes` table that holds everything common (title, series FK,
imprint FK, volume number, cover, release date, status, Amazon/publisher URLs,
notes, timestamps) with a `format` enum column, and then
`physical_volume_details` and `digital_volume_details` tables that hold the
format-specific attributes with a FK back to `volumes`. This gives you the
ability to query across both formats when you want to ("show me everything I
have for this series"), while still letting you build format-specific views
cleanly without NULLable columns littering the base table. Light novel volumes
could be a third format, since 本巻 shares so much structure with the manga
volume tables — the main difference being the author/illustrator role
distinction, which moves to the join table anyway. Doujinshi are different
enough (event, content rating, circle link, no imprint) that they probably stay
as their own table.

**On doujinshi purchases (2):** Makes sense. You already have the `Event` field
on 同人誌 and a `Publication date`. If you want to capture purchase context at
all, a simple nullable `acquired_at` date column and maybe a text field for
acquisition notes would be lighter than routing through the full purchases
table. The event-as-published-for relationship is the more interesting metadata.

**On creator roles (3):** This confirms that a `volume_creators` join table with
a `role` column is the right call. Something like
`volume_creators(volume_id, creator_id, role)` where role is an enum of artist,
writer, story, illustrator, cover_artist, designer, etc. This handles
anthologies (many creators, all with role "artist" or "story"), manga with
separate writer/artist credits, and light novels with their more complex credit
structures.

Your observation about series-level vs. volume-level creator association is
important. The conceptually clean thing to do might be to have creator
associations at _both_ levels: a `series_creators` join table for the "this
series is by Nakatani Nio" relationship (which is what MangaUpdates models), and
`volume_creators` for volume-specific overrides or additions (guest artists,
anthology contributors, etc.). For non-anthology series, you'd populate
`series_creators` during series bootstrapping and only use `volume_creators`
when a volume deviates from the series-level credits. This avoids redundantly
associating the same creator with every volume of a 20-volume series.

**On the parent series / IP relationship (4):** What you're describing is a
`series` self-referential relationship — a "parent work" or "source material"
FK. A doujinshi anthology set in the Yagate Kimi ni Naru universe has a
relationship to the YagaKimi series even though the anthology is its own series
entry. And you'd want to be able to reference works that aren't fully tracked in
your database (like Witch from Mercury). Two possible approaches: a nullable
`parent_series_id` FK on the series table for works you _do_ track, plus maybe a
`source_material` text field for external IPs you don't want to create full
series records for. Or you create lightweight series stub records with a flag
indicating they're not actively tracked — just there as reference anchors. The
stub approach is more normalized and lets you accumulate doujinshi under an IP
without maintaining a separate text convention.

**On the publisher graph (5):** You're right that a tree isn't adequate — this
is a DAG at best, and arguably a general graph with ownership/venture
relationships. The Viz joint venture case alone breaks any tree model. I think
the right structure is a `publisher_relationships` join table:
`(publisher_id, related_publisher_id, relationship_type)` where
relationship_type is something like an enum of `parent`, `subsidiary`,
`joint_venture`, `imprint_owner`, `successor`. This lets you express that Viz is
a joint venture of Shueisha and Shogakukan, that Enterbrain is a subsidiary of
Kadokawa but historically operated independently, and so on. The
self-referential FK you have today becomes one specific relationship type in
this more general model. For the practical bookstore shelving problem, you could
then have a `shelving_group` or `filing_parent` FK on the publisher table that
represents "which publisher name do stores _actually_ file this under" — a
pragmatic denormalization that captures the real-world behavior you described
about Enterbrain sometimes being shelved with Kadokawa and sometimes on its own.

With all of this in mind, the entity list I'd expect to see in your DDL is
roughly: `volumes` (unified base), `physical_volume_details`,
`digital_volume_details`, `doujinshi`, `series`, `stories`, `issues`,
`periodicals`, `creators`, `circles`, `imprints`, `publishers`,
`publisher_relationships`, `stores`, `purchases`, plus join tables for
`volume_creators`, `series_creators`, `doujinshi_creators`, `doujinshi_circles`,
`story_creators`, `purchase_items` (polymorphic or separate FKs for the
different item types), and a few enum types.

Does this match your mental model? If so, this is probably a good point for you
to start drafting DDL. I'm here to review it, argue about normalization
tradeoffs, and then build the extraction/loading pipeline once the schema is
solid.

## Prompt:

3/7/2026, 3:04:14 PM

With current versions of PostgreSQL and modern PostgreSQL deployment
environments, is it still a best practice to prefer VARCHAR over TEXT for things
like titles and names?

## Response:

3/7/2026, 3:04:26 PM

No. In Postgres, `text` and `varchar(n)` have identical storage and performance
characteristics — there's no padding, no allocation difference, nothing. The
only thing `varchar(n)` gives you is a length check constraint, and if you need
that, a `CHECK (length(col) <= n)` on a `text` column does the same thing and is
easier to alter later.

The old advice to use `varchar` came from other databases (Oracle, MySQL, SQL
Server) where the type choice actually affects storage layout. In Postgres it
never has. The Postgres docs themselves are pretty clear that `text` is the
preferred string type and that `varchar(n)` is there mainly for SQL standard
compliance.

For your manga database, `text` everywhere is the right call. You have titles in
Japanese that can vary wildly in length, URLs that are unpredictable, and notes
fields that are already unbounded. There's no value in guessing at length
limits.

## Prompt:

3/7/2026, 5:42:34 PM

Why is sqlfluff giving me "Found unparseable section" errors?

## Response:

3/7/2026, 5:42:43 PM

sqlfluff's default dialect is ANSI SQL. If you're writing Postgres-specific
syntax (like `CREATE TYPE ... AS ENUM`, `text` as a type name,
`GENERATED ALWAYS AS IDENTITY`, etc.), you need to tell it to use the postgres
dialect.

Create a `.sqlfluff` file in your project root:

```ini
[sqlfluff]
dialect = postgres
```

That should clear up most of the parse errors. If you're also using
`sqlfluff fix`, you might want to add templater and rule configuration later,
but the dialect setting is almost certainly what's biting you right now.

## Prompt:

3/7/2026, 5:43:26 PM

I have a .sqlfluff file that contains exactly that. Here's the SQL I've got:

-- -- manga database schema
--

-- Starting from scratch, intended to be the destination for the data -- I
currently have stored in Airtable.
--

CREATE TABLE series ( id SERIAL PRIMARY KEY ); CREATE TABLE volumes ( id SERIAL
PRIMARY KEY, series_id INTEGER, title TEXT, FOREIGN KEY (series_id) REFERENCES
series (id) ); CREATE TABLE creators ( id SERIAL PRIMARY KEY,
名前 TEXT,
音読み TEXT, romaji TEXT ); CREATE TABLE roles ( id SERIAL PRIMARY KEY,
role_name TEXT ); INSERT INTO roles ( id, 'role_name' ) VALUES (1, 'artist'),
(2, 'writer'), (3, 'illustrator'), (4, 'cover artist'); CREATE TABLE
volume_creator ( volume_id INTEGER, creator_id INTEGER, role_id INTEGER, FOREIGN
KEY (volume_id) REFERENCES volumes (id), FOREIGN KEY (creator_id) REFERENCES
creators (id), FOREIGN KEY (role_id) REFERENCES roles (id) );

## Response:

3/7/2026, 5:43:33 PM

The parse error is in your `INSERT` statement. Column names in the column list
shouldn't be quoted with single quotes — single quotes are for string literals.
Change:

```sql
INSERT INTO roles (
    id, 'role_name'
)
```

to:

```sql
INSERT INTO roles (
    id, role_name
)
```

The values side is fine — `'artist'`, `'writer'`, etc. are string literals and
correctly use single quotes. It's just the column identifier that shouldn't be
quoted that way.

(If you ever do need to quote a column identifier in Postgres — like if it
contains special characters or is a reserved word — you'd use double quotes:
`"role_name"`. But in this case it doesn't need quoting at all.)

## Prompt:

3/7/2026, 5:44:42 PM

OK, I fixed that, now why isn't LazyVim + sqlfluff autoformatting my SQL? If I
run `sqlfluff fix` from the command line, it changes a bunch of stuff, but the
formatting still looks gnarly, and it's not doing anything inside the buffer

## Response:

3/7/2026, 5:44:52 PM

Two separate issues:

**sqlfluff fix not formatting nicely:** `sqlfluff fix` only fixes _linting rule
violations_ (like keyword capitalization, trailing whitespace, aliasing
conventions). It doesn't reformat layout the way a code formatter does. For
actual formatting — indentation, line breaks, alignment — you want
`sqlfluff format`, which was added more recently and does opinionated
reformatting similar to what `prettier` or `black` do. Try
`sqlfluff format schema.sql` from the command line and see if the output is
closer to what you want.

**LazyVim not running it in-buffer:** LazyVim uses `conform.nvim` for
formatting. You need to tell conform to use sqlfluff for SQL files. In your
LazyVim config (probably somewhere in `lua/plugins/` ), add:

```lua
return {
  {
    "stevearc/conform.nvim",
    opts = {
      formatters_by_ft = {
        sql = { "sqlfluff" },
      },
      formatters = {
        sqlfluff = {
          command = "sqlfluff",
          args = { "format", "--dialect", "postgres", "-" },
          stdin = true,
        },
      },
    },
  },
}
```

This tells conform to pipe the buffer through `sqlfluff format` when you format
a `.sql` file. After adding this, the standard LazyVim format-on-save or manual
format keymap (usually `<leader>cf`) should work.

## Prompt:

3/7/2026, 5:48:51 PM

OK, I've got that working, and I've decided that sqlfluff's default formatting
is ugly. How do I tweak it?

## Response:

3/7/2026, 5:49:02 PM

Everything goes in your `.sqlfluff` file. Here are the settings that control the
most visually impactful formatting choices:

```ini
[sqlfluff]
dialect = postgres

[sqlfluff:layout:type:comma]
# trailing commas (SQL standard) vs leading commas
# "trailing" or "leading"
line_position = trailing

[sqlfluff:indentation]
indent_unit = space
tab_space_size = 4
# indent contents of JOIN, WHERE, etc.
indented_joins = true
indented_using_on = true

[sqlfluff:rules:capitalisation.keywords]
# upper, lower, or capitalise
capitalisation_policy = upper

[sqlfluff:rules:capitalisation.types]
# upper, lower, or capitalise
capitalisation_policy = lower

[sqlfluff:rules:capitalisation.functions]
capitalisation_policy = upper
```

The `sqlfluff format` docs aren't great about listing every knob. The most
practical approach is to run `sqlfluff format` on your file, look at what you
don't like, and then check the
[rules reference](https://docs.sqlfluff.com/en/stable/rules.html) for the
specific rule code. Each formatting behavior maps to a named rule, and the
rule's config options go in `.sqlfluff` under `[sqlfluff:rules:RULE_NAME]`.

What specifically looks ugly to you? I can point you at the exact setting.

## Prompt:

3/7/2026, 6:37:03 PM

Holy bananas, this is hard. Can you find me some links to some sample sqlfluff
formatting styles that practitioners like?

## Response:

3/7/2026, 6:37:40 PM

```plaintext
Web Search: sqlfluff format configuration examples style guide .sqlfluff
```

> **Setting Configuration — SQLFluff stable_version documentation**
> [sqlfluff.com](https://docs.sqlfluff.com/en/stable/configuration/setting_configuration.html)
>
> **GitHub - sqlfluff/sqlfluff: A modular SQL linter and auto-formatter with
> support for multiple dialects and templated code. · GitHub**
> [github.com](https://github.com/sqlfluff/sqlfluff)
>
> **How we style our SQL | dbt Developer Hub**
> [getdbt.com](https://docs.getdbt.com/best-practices/how-we-style/2-how-we-style-our-sql)
>
> **Automating SQL code formatting with SQLFluff. | by Alice Thomaz | Medium**
> [medium.com](https://medium.com/@alice_thomaz/automating-sql-code-formatting-with-sqlfluff-4723779f19c6)
>
> **Lint and format your code | dbt Developer Hub**
> [getdbt.com](https://docs.getdbt.com/docs/cloud/studio-ide/lint-format)
>
> **Configuration — SQLFluff stable_version documentation**
> [sqlfluff.com](https://docs.sqlfluff.com/en/3.0.4/configuration.html)
>
> **Configuration — SQLFluff 1.4.5 documentation**
> [sqlfluff.com](https://docs.sqlfluff.com/en/1.4.5/configuration.html)
>
> **Configuration — SQLFluff 1.4.4 documentation**
> [sqlfluff.com](https://docs.sqlfluff.com/en/1.4.4/configuration.html)
>
> **SQL Style Guide | Meltano Handbook**
> [meltano.com](https://handbook.meltano.com/data-team/sql-style-guide)
>
> **Configuration — SQLFluff 2.3.4 documentation**
> [sqlfluff.com](https://docs.sqlfluff.com/en/2.3.4/configuration.html)

```plaintext
Web Search: dbt labs sqlfluff config file github .sqlfluff example
```

> **dbt templater — SQLFluff stable_version documentation**
> [sqlfluff.com](https://docs.sqlfluff.com/en/stable/configuration/templating/dbt.html)
>
> **jaffle-shop/.sqlfluff at main · dbt-labs/jaffle-shop**
> [github.com](https://github.com/dbt-labs/jaffle-shop/blob/main/.sqlfluff)
>
> **GitHub - sqlfluff/sqlfluff: A modular SQL linter and auto-formatter with
> support for multiple dialects and templated code. · GitHub**
> [github.com](https://github.com/sqlfluff/sqlfluff)
>
> **Add sqlfluff support to cloud cli doc · Issue #5715 ·
> dbt-labs/docs.getdbt.com**
> [github.com](https://github.com/dbt-labs/docs.getdbt.com/issues/5715)
>
> **dbt-github-workflow/.sqlfluff at main · slve/dbt-github-workflow**
> [github.com](https://github.com/slve/dbt-github-workflow/blob/main/.sqlfluff)
>
> **sqlfluff - Meltano Hub**
> [meltano.com](https://hub.meltano.com/utilities/sqlfluff/)
>
> **jaffle-shop-template/.sqlfluff at main · dbt-labs/jaffle-shop-template**
> [github.com](https://github.com/dbt-labs/jaffle-shop-template/blob/main/.sqlfluff)
>
> **sqlfluff github workflow - Help - dbt Community Forum**
> [getdbt.com](https://discourse.getdbt.com/t/sqlfluff-github-workflow/9331)
>
> **How we style our SQL | dbt Developer Hub**
> [getdbt.com](https://docs.getdbt.com/best-practices/how-we-style/2-how-we-style-our-sql)
>
> **Running SQLFluff fix on PRs as a GitHub Action with inline suggestions -
> Show and Tell - dbt Community Forum**
> [getdbt.com](https://discourse.getdbt.com/t/running-sqlfluff-fix-on-prs-as-a-github-action-with-inline-suggestions/4174)

The honest truth is that there aren't many curated "here's a beautiful sqlfluff
config" examples floating around — most people either use the defaults or fight
with it like you're doing. But here are the two most useful reference points:

**The dbt Labs style** is the closest thing to an industry-standard config.
Their jaffle-shop project has the canonical example:
[github.com/dbt-labs/jaffle-shop/.sqlfluff](https://github.com/dbt-labs/jaffle-shop/blob/main/.sqlfluff).
It uses all-lowercase for keywords, identifiers, functions, and literals,
trailing commas, 4-space indentation, and explicit aliasing. This is the "modern
lowercase SQL" school of thought — it reads more like code and less like COBOL.
The companion style guide is at
[docs.getdbt.com/best-practices/how-we-style/2-how-we-style-our-sql](https://docs.getdbt.com/best-practices/how-we-style/2-how-we-style-our-sql),
which explains the rationale for their choices.

**The sqlfluff docs' "starter project" config** at
[docs.sqlfluff.com](https://docs.sqlfluff.com/en/stable/configuration/setting_configuration.html)
takes the opposite approach — it shows a lowercase-everything config but notes
that if your organization has settled on uppercase keywords, you should set them
to upper. The docs explicitly recommend keeping your config minimal and only
overriding defaults where you have a deliberate opinion.

For DDL-heavy work like yours (as opposed to the SELECT-heavy dbt world those
configs are tuned for), I'd honestly suggest starting from the dbt Labs config,
switching the dialect to postgres, removing the dbt templater lines, and then
adjusting from there. Here's that adapted as a starting point:

```ini
[sqlfluff]
dialect = postgres
max_line_length = 120

[sqlfluff:indentation]
tab_space_size = 4
indent_unit = space

[sqlfluff:layout:type:comma]
spacing_before = touch
line_position = trailing

[sqlfluff:rules:capitalisation.keywords]
capitalisation_policy = upper

[sqlfluff:rules:capitalisation.identifiers]
extended_capitalisation_policy = lower

[sqlfluff:rules:capitalisation.functions]
capitalisation_policy = upper

[sqlfluff:rules:capitalisation.literals]
capitalisation_policy = lower

[sqlfluff:rules:capitalisation.types]
extended_capitalisation_policy = lower
```

I went with uppercase keywords / lowercase everything else since that's the
traditional DDL style you were already writing. If you hate it, flip
`capitalisation_policy` to `lower` on keywords and you get the dbt Labs look.
The `max_line_length = 120` gives your `FOREIGN KEY` and `REFERENCES` clauses
more room to breathe on single lines.

Beyond that, the unfortunate reality is that sqlfluff format is fairly
opinionated about layout and doesn't expose many knobs for things like "how
should CREATE TABLE bodies be indented" or "where should REFERENCES go relative
to the column definition." If the output still looks gnarly after this config,
it might be worth trying `sqlfmt` (`pip install shandy-sqlfmt`) as an
alternative — it's a zero-config opinionated formatter in the `black` /
`prettier` tradition, and some people find its output much more pleasant
precisely because there's nothing to configure.

## Prompt:

3/7/2026, 6:52:13 PM

so here's a design question I'm mulling over – I've gone ahead with the idea of
a `volumes` table and `physical_volume_details` and `digital_volume_details`.
Right now, `physical_volume_details` and `digital_volume_details` have `id`
column of their own, because they always belong to a `volume` . What I'm
thinking about is this – are the Japanese and English volumes fundamentally
representing the same thing? If so, then I would put some kind of ISO-compatible
`locale` (e.g. `en_US` ) column in the `*_volume_details` tables and then set a
uniqueness constraint on `volume_id` , `locale` ). I think that also means that
there would need to be a `localized_title` column in each of the
`*_volume_details` tables. This allows me to move beyond English and Japanese
and allows me to create the notion of a logical Volume that represents a set of
Chapters and / or Stories (I will probably need some kind of Edition
(`tankoubon`, `bunkoban`, `omnibus`, `wideban`) discriminator, which doesn't
really exist in the Airtable version.) What are the complications of this
design? Given that I'm eventually going to have the data at a fairly high normal
form, lots of join tables are already a given. What am I going to make difficult
with this design?

## Response:

3/7/2026, 6:52:45 PM

This is a really interesting design question, and I think your instinct is right
that a Japanese volume and its English counterpart are logically the same work —
they contain the same chapters/stories, just localized. But there are some real
complications worth thinking through before you commit.

**The good:** A logical volume that represents "chapters 1-5 of series X" with
locale-specific physical and digital manifestations is a clean, normalized
model. It lets you answer the question you said you wanted to answer: "do I have
both the Japanese print and the English digital version of this?" That becomes a
simple query against the details tables for the same `volume_id`. Adding the
edition discriminator at this level is also smart — a bunkoban and a tankoubon
of the same content are genuinely different physical manifestations of the same
logical volume.

**The complications:**

First, volume numbering doesn't always align across locales. English publishers
sometimes combine two Japanese volumes into one omnibus (which your edition
discriminator handles), but they also sometimes split volumes, reorder them, or
skip volumes entirely. Viz's English release of a series might be on volume 12
while the Japanese release is on volume 15, and English volume 8 might
correspond to Japanese volumes 8 and 9 combined. If the logical volume is
defined as "the Japanese tankoubon unit" (which is the most natural anchor,
since that's the original publication), then the English omnibus that combines
volumes 3 and 4 doesn't map cleanly to a single logical volume. You'd need a M2M
between the localized detail record and the logical volume, or you'd need to
accept that some English volumes don't have a 1:1 correspondence.

Second, your metadata is largely per-locale, not per-logical-volume. The cover
image, release date, Amazon URL, publisher page URL, ISBN, price — all of these
are properties of a specific locale+format manifestation, not of the logical
volume. The title is obviously locale-specific. Even the imprint can differ (a
series might be under one imprint in Japan and a completely different one in
English). So your logical `volumes` table ends up being quite thin — maybe just
`series_id`, `volume_number` (in the original numbering), and... not much else.
Almost everything you actually use day-to-day lives in the details tables.

Third, your shopping workflow is entirely locale-specific. When you're at
Kinokuniya scanning shelves, you care about the Japanese physical manifestation
— its imprint, its spine text, its cover, its kana reading of the creator name.
The logical volume abstraction doesn't help you there; it's one more join
between you and the data you need. Similarly, when you're building a CDJapan
order, everything is in the Japanese physical domain. The cross-locale view ("do
I have this in English too?") is something you do occasionally, not something
you do while shopping.

Fourth, the uniqueness constraint of `(volume_id, locale)` gets complicated by
editions. You could own both a Japanese tankoubon and a Japanese bunkoban of the
same logical volume. So the constraint would need to be
`(volume_id, locale, edition)` at minimum, and even that might not be unique if
you somehow end up with two copies (which your current `duplicate` status
suggests does happen).

**My suggestion:** I think the locale dimension is worth modeling, but I'd be
cautious about making it load-bearing in the initial migration. A pragmatic
middle ground: keep `volumes` as the logical unit, put `locale` and `edition` on
the details tables, but don't require that every detail record maps to a logical
volume that already has a detail record in another locale. Let the cross-locale
linkage be opportunistic rather than mandatory. Your initial migration just
loads the Japanese volumes and the English digital volumes as separate detail
records under their respective logical volumes, with the locale column
populated. The cross-referencing ("this English digital volume corresponds to
this Japanese physical volume") can be backfilled later, and will be imperfect
because of the numbering alignment issue.

You'll also want to think about whether the creator association lives on the
logical volume (series X, volume 3 was drawn by creator Y) or on the localized
manifestation (because English volumes sometimes have different cover artists,
or because an omnibus edition that combines two volumes has a different
contributor list than either individual volume). I think it belongs on the
logical volume for the primary credits and on the detail record for
manifestation-specific overrides, but that's another join to manage.

Does this match how you're thinking about it, or does the numbering alignment
problem change the calculus for you?

## Prompt:

3/7/2026, 7:00:35 PM

Well, a thing we haven't discussed yet is magazines. Manga magazines are
containers for two things: chapters from ongoing serializations, and oneshot
stories are compiled into anthologies or short story collections rather than
numbered volumes. And the localized editions with disparate numbers you're
talking about are another kind of container for chapters and stories. So perhaps
what I really want is a more abstract container that chapters and oneshots are
joined to via M2M join table. Perhaps there's another join table that denotes a
Work that can have multiple Editions, and those Editions, which are defined in
terms of the collection of Stories and Chapters they represent, can have
localized Releases. I know this starts to get complicated in terms of writing
queries for (materialized) views, and it does make the migration a little more
complicated, but it also unifies a bunch of disparate concepts in the Airtable
database, reduces the number of entity tables, and replaces them with a set of
views. What do you think?

## Response:

3/7/2026, 7:01:09 PM

I think you're converging on something that looks a lot like FRBR — the
Functional Requirements for Bibliographic Records model that librarians use. And
that's not a coincidence, because you're essentially building a library catalog
with acquisition tracking bolted on.

The FRBR hierarchy is: **Work** (the abstract intellectual creation) →
**Expression** (a specific realization — the Japanese text, the English
translation) → **Manifestation** (a specific published form — tankoubon,
bunkoban, digital) → **Item** (the copy you own). Your emerging model maps onto
this surprisingly well.

In your domain, that would be something like:

A **Series** is the top-level creative work. Yagate Kimi ni Naru is a series.

A **Story** is an atomic unit of content — a chapter, a oneshot, a side story.
Stories belong to a series (or are standalone).

A **Container** (or Edition, or whatever you want to call it) is an ordered
collection of stories. Volume 3 of YagaKimi is a container. Issue 47 of Comic
Yuri Hime is a container. An English omnibus combining volumes 3-4 is a
container. An anthology of stories set in the YagaKimi universe is a container.
This is where your edition type discriminator lives (tankoubon, bunkoban,
omnibus, magazine issue, anthology, etc.).

A **Release** is a locale-specific, format-specific published manifestation of a
container. The Japanese physical tankoubon of YagaKimi volume 3 is a release.
The English digital version from Seven Seas is a different release of the same
container. This is where ISBN, cover image, release date, price, imprint, Amazon
URL, and publisher page live — because all of those are properties of a specific
published artifact.

An **Item** is your copy — the thing on your shelf or in your iPad. This is
where your status lifecycle (want → ordered → purchased → shelved), purchase
link, and acquisition metadata live.

The **container_stories** join table connects containers to stories with an
ordinal position. A magazine issue has 15 stories at specific positions. A
tankoubon collects chapters 1-5. An omnibus collects chapters 1-10 (the same
chapters that appear in two separate tankoubon containers).

This is elegant and it does unify your four volume-type tables
(漫画の巻, 電子の巻, 本巻, issues) and your magazine issues into a single
conceptual pipeline. But I want to be honest about the costs:

**Query complexity goes up significantly.** The question "what manga do I need
to buy at Kinokuniya next week" currently hits one table. In this model, it
traverses items → releases → containers → series, with filters on locale,
format, edition type, and item status. That's a four-table join for your most
common daily operation. Materialized views absolutely solve the performance
problem, but you have to build and maintain them, and the view definitions
themselves become complex. You mentioned getting lost in the sauce with database
design — this is exactly the kind of model that invites that.

**The migration gets harder** because you're not just reshaping data, you're
decomposing records that were unitary in Airtable into multiple entities across
multiple levels. Each row in 漫画の巻 becomes a container, a release, and an
item. You have to synthesize the container and release records from data that's
currently flattened. And for your existing data, you probably don't have the
story-level granularity to fully populate the container_stories join table for
most of your volumes — you know you own volume 3, but you may not have a record
for each of chapters 1-5 individually.

**The stories-in-containers model requires you to have story data you may not
have.** For magazine issues, you clearly do track individual stories. But for
tankoubon volumes, do you know which chapters each volume contains? For most
volumes, the answer is probably "chapters N through M, roughly" and you'd have
to research the exact contents. That's a lot of bootstrapping work for data you
may not immediately need.

**My honest take:** The abstract model is correct and beautiful, and if you were
building this from scratch for a library, I'd say go for it. But you're
migrating an existing collection of ~100 tracked series with real data, and you
have a concrete near-term goal of reducing toil around shopping and new release
tracking. I'd suggest a staged approach: build the container/release/item
hierarchy now in the DDL, because it's the right long-term structure. But for
the initial migration, don't require story-level granularity for tankoubon
volumes — let a container exist without a fully populated container_stories
table. Backfill the story data incrementally over time, starting with the
magazine issues where you already have it. This gives you the unified model
without blocking the migration on a massive data enrichment project.

Does this framing help, or are you already ahead of me on the story-granularity
question?

## Prompt:

3/7/2026, 7:11:36 PM

well, if you look at the 電子の巻 table in Airtable, I already need to figure
out what chapters are in a volume so that I know what I have or haven't already
read. And thinking about the dependencies between keys, values, and relations, I
don't _have_ to populate `container_stories` when I create a volume. That can
come later, if I'm adding the data manually, or I can just have a process that
creates stub chapters for tankoubon volumes. You're right that adding all the
data for chapters / stories in magazines is quite labor-intensive, and
eventually I'd like to automate the process with scrapers. But in essence the
situation with this setup would be no different than what I have with magazines
and anthologies right now (and while I can associate artists with stories in
magazines with the current setup, I can't do it for anthologies in 漫画の巻 – I
know which artists contributed to an anthology, but not which stories they did
or even what pages their work is on). So I think I'm gonna suck it up and model
it this way, or at least see how complicated the draft of the schema looks

## Response:

3/7/2026, 7:11:43 PM

Go for it. You're right that the dependency analysis is sound — nothing in the
model _requires_ container_stories to be populated for a container to be useful.
A tankoubon container with no story records is still a perfectly valid container
that can have releases and items hanging off it. The story data is an enrichment
you add over time, not a prerequisite.

And your point about anthologies is a good one — this model actually _solves_ a
problem you can't solve today. Right now you know creator X contributed to
anthology Y but you can't express what they contributed. With stories as
first-class entities joined to containers with ordinals and to creators with
roles, that relationship becomes fully expressible.

Draft the schema. I'm here when you want a review.

## Prompt:

3/7/2026, 7:14:37 PM

is there a PostgreSQL type for ISO locale codes like `en_US` or `zh-tw`?

## Response:

3/7/2026, 7:14:47 PM

No, there's no built-in type for that. Your options are a `text` column with a
CHECK constraint, or an enum type if you know your set of locales is small and
stable.

Given your collection, you're probably looking at `ja`, `en`, `zh-tw`, `ko`, and
maybe `fr` — that's a small, slow-changing set. An enum is reasonable:

```sql
CREATE TYPE locale AS ENUM ('ja', 'en', 'zh-tw', 'ko', 'fr');
```

If you'd rather not deal with the annoyance of `ALTER TYPE ... ADD VALUE` every
time you pick up a volume in a new language, just use `text` with a check
constraint:

```sql
locale text NOT NULL CHECK (locale ~ '^[a-z]{2}(-[a-zA-Z]{2,})?$')
```

Either way, I'd use IETF language tags (`ja`, `en`, `zh-tw`) rather than POSIX
locales (`en_US`, `ja_JP`), since the country component doesn't really matter
for your use case — you're distinguishing by language, not by regional
publishing conventions. Seven Seas and Yen Press both publish in `en`,
regardless of whether they're technically US or Canadian companies.

## Prompt:

3/7/2026, 7:16:25 PM

Is there a cleaner way to deal with the fact that different countries that share
languages may have different localizations or names? Would associating that with
the publisher or edition make more sense than baking it into a locale code? I
don't have a firm enough grasp of the options to have a strong opinion.

## Response:

3/7/2026, 7:16:40 PM

You're right to question it. The locale code is trying to encode two different
things: the language of the text, and the market it was published for. Those
don't always align — a French publisher like Ki-oon publishes in French for the
French market, but Tonkam (also French) might publish something that Belgians or
Québécois also buy. And within English, Seven Seas and Yen Press publish for the
US market, but Tokyopop Germany published in German for the German market under
the same brand.

The cleaner decomposition is: **language lives on the release** (because it's an
inherent property of the text), and **market/territory lives on the publisher**
(because that's a property of the business entity). You already have a `country`
field on your publishers table in Airtable. So:

- Release has a `language text NOT NULL` — just the ISO 639-1 code (`ja`, `en`,
  `fr`, `ko`, `zh`)
- Publisher already carries the country/market information
- If you ever need to distinguish "this is the UK English edition vs. the US
  English edition," that distinction is fully captured by which publisher issued
  the release — you don't need a compound locale code at all

This also avoids a subtle problem with locale codes: `zh-tw` vs `zh-cn` is
really a script distinction (traditional vs. simplified Chinese), not a locale
distinction. If you ever collect traditional Chinese manga from Taiwan (Tong Li
Publishing) alongside simplified Chinese editions from a mainland publisher, the
meaningful difference is the script, not the country. Keeping language as a
simple code and letting the publisher carry the market context sidesteps that
entire mess.

So your release table might just have
`language text NOT NULL CHECK (language ~ '^[a-z]{2,3}$')` and the publisher FK
already tells you everything else you need to know about where it came from.

## Prompt:

3/7/2026, 7:20:21 PM

So that means that I'm going to need to associate each Release with an Imprint.
That makes sense to me and maps to my understanding of how Japanese and American
publishing work. I'm probably going to need a better domain-specific term than
Edition, then, because, for example, a Perfect Edition is something that
American manga publishers use to refer to a deluxe edition, sort of similar to a
wideban release in Japan (not that those are very common anymore).
"Manifestation" doesn't really map onto my mental model of all this. Unless you
have a suggestion, I'll continue to mull it over.

## Response:

3/7/2026, 7:20:41 PM

Yeah, "edition" is overloaded in publishing — it means both the abstract "which
collection of chapters is this" and the specific "deluxe hardcover reprint." And
you need to distinguish those two concepts.

Looking at how the Japanese publishing industry actually talks about this: the
thing that defines what content is in a volume is the **版型** (hankei) —
tankoubon, bunkoban, wideban, kanzenban, aizouban. That's the
format/size/packaging decision that determines which chapters go where and how
they're grouped. The thing that sits between the format and the physical object
on a shelf is what you're calling a release — a specific published artifact with
an ISBN, a cover, a price, a date, and a language.

In the English-language publishing world, the closest term for your container
concept — "a defined collection of stories in a particular packaging format" —
is probably **format** or **binding**. But those are also overloaded (format
could mean digital vs. physical).

A few options that are less ambiguous:

**Publication** — a specific packaged collection of content. "The tankoubon
publication of YagaKimi volume 3" vs. "the bunkoban publication of YagaKimi
volume 3." Neutral enough to cover magazine issues, anthologies, and collected
volumes. The Japanese equivalent would be roughly 刊行物.

**Compilation** — emphasizes that it's a gathering of stories/chapters into a
package. But it sounds weird applied to a magazine issue.

**Volume** — honestly, you could keep calling this level "volume" and call the
locale/format-specific published thing a "release." In everyday manga
conversation, "volume 3" already means "the abstract unit of content that is
volume 3," and people say things like "the Japanese release" or "the English
release" of a volume. That maps naturally to your model: volumes contain
stories, releases are how volumes get published.

I'd lean toward just keeping **Volume** for the container level and **Release**
for the published manifestation. It matches how you already think about your
collection, and it matches how manga fans actually talk. The edition type
(tankoubon, bunkoban, omnibus, etc.) becomes an attribute on the volume, since
that's what determines the content grouping. Then "Perfect Edition" or "wideban"
are just values of that attribute.

Does that sit right, or does it conflict with how you're using "volume"
elsewhere in the schema?

## Prompt:

3/7/2026, 7:24:42 PM

I think that makes sense, but that does collide with the issue you raised
earlier where, say, Volume 3 of the VizBig 2-in-1 release of Dragonball Z would
correspond to Volumes 5 and 6 of the original Japanese (and in some cases
American) tankoubon version (or more, I think those VizBig volumes are like 3 or
4 tankoubon volumes. But I think I can live with that, as long as I leave room
to determine the format or type of the Volume to differentiate the different
contents of the different types of Volumes

## Response:

3/7/2026, 7:24:53 PM

Right — the key insight is that a VizBig volume and a tankoubon volume are
_different volumes_ in your model, not different releases of the same volume.
They contain different sets of chapters, so they're different containers. The
VizBig volume 1 of Dragon Ball Z and tankoubon volumes 1-3 of Dragon Ball Z are
four separate volume records, all belonging to the same series, each with their
own edition type and their own content mapping in container_stories (once
populated).

The releases hanging off each of those volumes are then the
locale/format-specific published artifacts. The Japanese tankoubon volume 1 has
a Japanese release. The English tankoubon volume 1 has an English release (same
content, different language). The VizBig volume 1 only has an English release
(no Japanese equivalent exists in that format).

So the edition type on the volume tells you what kind of content grouping it is,
and it's what lets you distinguish "tankoubon volume 3" from "omnibus volume 1"
within the same series — even if they overlap in content. Two volumes of
different edition types can contain the same stories, and that's fine because
the story association is M2M.

You'll want a compound natural key or uniqueness constraint on volumes that
reflects this: something like `UNIQUE (series_id, edition_type, volume_number)`
so that you can have series X, tankoubon, volume 3 alongside series X, omnibus,
volume 1 without collision.

## Prompt:

3/7/2026, 7:28:35 PM

Do you know of any good rules of thumb to decide when to use a TYPE and when to
use a lookup table when designing a schema for PostgreSQL (to be explicit: once
I build this thing in PostgreSQL, I do not intend to make it database-neutral;
if that becomes necessary for whatever reason, I intend to design a new schema
for whatever application that turns out to be). I know that older versions of
PostgreSQL would sometimes create bitmap indexes in memory when joining on
columns of low enough cardinality; has that ever been codified into something
similar to Oracle's bitmap indexes?

## Response:

3/7/2026, 7:28:58 PM

**Enum type vs. lookup table:** The rule of thumb I use is:

Use an **enum type** when the values are definitional to the schema itself —
they're part of the domain model's vocabulary, they change rarely if ever, and
adding a new value is a schema migration event that you'd want to think about
anyway. Edition types (tankoubon, bunkoban, omnibus, wideban, kanzenban,
aizouban) are a good fit — they represent real publishing formats that have been
stable for decades, and a new one appearing would be genuinely noteworthy.

Use a **lookup table** when the values are data you or your users manage, when
they might need additional attributes beyond just a name, or when you want to
add new values without a schema change. Your creator roles are a borderline case
— you started with a lookup table and seed data, which is fine, but they'd also
work as an enum. Shipping methods are a clearer case for a lookup table if you
ever want to add a tracking URL pattern or cost formula per method.

The practical annoyances of Postgres enums push the boundary toward lookup
tables:

`ALTER TYPE ... ADD VALUE` can't run inside a transaction (prior to Postgres 14,
anyway — in 14+ it can, but only if the enum was created in the same
transaction, which is unhelpful for migrations). You can't remove or rename enum
values without recreating the type entirely. And ORM tooling sometimes handles
enums awkwardly.

That said, for a personal project where you're writing DDL by hand and you
control the migration process, enums are perfectly fine for stable vocabularies.
I'd use enums for things like edition type, language, demographic, format
(physical/digital), content rating, and story type (chapter/oneshot). I'd use
lookup tables for things like creator roles (because you may discover new roles
as you catalog more light novels — adapter, character designer, mechanical
designer), shipping methods, and purchase/item statuses (because those have
grown organically in your Airtable and might continue to evolve).

**On bitmap indexes:** Postgres has never added explicit bitmap index support as
a first-class index type the way Oracle did. What you're remembering is real,
though — the query planner will dynamically construct **bitmap index scans** at
runtime by combining multiple regular B-tree indexes. When it scans a
low-cardinality B-tree index, it builds a bitmap in memory, and it can AND/OR
multiple bitmaps together before hitting the heap. This happens automatically
when the planner decides it's cost-effective; you don't create a special index
type to get it.

For your use case with a few thousand volumes, none of this matters
performance-wise — a sequential scan on a table with 5,000 rows is effectively
instant. The indexes you'll want are the ones that support your foreign key
joins and your most common filtered views (like "all physical releases with item
status = 'want' for series I'm tracking"), and plain B-tree indexes on FK
columns will do everything you need. The place where index choice might
eventually matter is if you add full-text search on Japanese text with pgroonga,
but that's a separate concern from the schema design.

## Prompt:

3/7/2026, 7:33:21 PM

That last part is helpful advice, because I do have a tendency to think in terms
of very large databases with the constraints of pre-SSD storage appliances.
Right now I have about 1500 rows in the physical volumes table, 1000 in the
digital volumes table, 40 light and regular volumes, and a couple hundred
magazines AND I'm going to be running the database off an SSD. It's going to be
fine.

## Response:

3/7/2026, 7:33:27 PM

Exactly. At that scale, Postgres will keep your entire dataset in shared buffers
and everything will be a memory operation. You could have no indexes at all
except the primary keys and it would still feel instant. Build the schema you
want, add indexes later if a specific view or query feels slow (it won't), and
spend your optimization energy on the parts of this project that actually have
scaling problems — like the 40 publisher websites you need to monitor for new
releases.

Go write your DDL. I'm here when you're ready for a review.

## Prompt:

3/7/2026, 10:15:41 PM

I need a name for the column in story_volume that indicates the story's position
in the volume. "Sequence" and "order" feel too generic.

## Response:

3/7/2026, 10:15:49 PM

`ordinal` is the standard term for "position within an ordered collection." It's
precise, unambiguous, and won't collide with any SQL reserved words.

## Prompt:

3/7/2026, 10:23:51 PM

I kinda hate the conflation of "chapter" and "story", because chapters have an
ordering and stories don't (necessarily). I'm thinking about making a chapter a
kind of story, so every chapter would have a natural key of (story_id, language,
and chapter_number). Or is it overkill to put the language in there? I guess I
can't think of any examples where localizations change the chapter numbers

## Response:

3/7/2026, 10:24:01 PM

Chapters almost never get renumbered in localization — the chapter numbers are
part of the original work's structure. The rare exceptions (where an English
publisher combines two short chapters or splits a long one) are edge cases you
can handle with a note rather than a schema feature.

I'd model it as: a story has a `story_type` (chapter, oneshot, side story,
extra, afterword, whatever), and chapters have a `chapter_number` that's
nullable on the story itself — not in a separate table. A oneshot has no chapter
number; a chapter does. That keeps it simple without a whole extra entity:

```sql
CREATE TABLE stories (
    id serial PRIMARY KEY,
    series_id integer REFERENCES series (id),
    title text,
    story_type story_type NOT NULL,
    chapter_number numeric,
    CHECK (
        (story_type = 'chapter' AND chapter_number IS NOT NULL)
        OR (story_type != 'chapter' AND chapter_number IS NULL)
    )
);
```

The `numeric` rather than `integer` is deliberate — manga chapters are
occasionally numbered 13.5 or 7.1 for bonus/interstitial chapters.

## Prompt:

3/7/2026, 10:33:26 PM

does Postgres have a URI column type?

## Response:

3/7/2026, 10:33:30 PM

No. Just use `text`. There's no built-in URI/URL type, and the third-party
extensions that have attempted it have never gained traction. A CHECK constraint
with a regex is possible but not really worth the effort — URL validation is
surprisingly gnarly, and a malformed URL in your data is something you'd catch
at the application level, not the database level.

## Prompt:

3/7/2026, 10:35:30 PM

if I want to stick a list in a column, what's the current best practice for
doing so in Postgres?

## Response:

3/7/2026, 10:35:36 PM

Postgres has native array types. If you want a list of strings:

```sql
aliases text[]
```

That said, the usual normalization instinct is right — if the list items have
any structure, any attributes of their own, or any need to be queried
individually, they belong in a separate table. But for genuinely flat,
attribute-less lists like "alternate romanizations of a creator's name" or
"tags," an array column is clean and idiomatic Postgres.

What are you thinking of putting in one?

## Prompt:

3/7/2026, 10:40:25 PM

I'm thinking about doujinshi circles and artist pseudonyms. Most mangaka do not
publish under their real names, but the name under which they publish their work
is the only one that matters for people consuming the work. And artists belong
to multiple circles over the course of their creative lives, but most of those
circle names are only really important if artists publish with a specific circle
name because of a specific fandom they're participating in, like Touhou. Also,
very few circles have more than two members (CLAMP is one of the only ones I can
think of, and they're generally published as a unit) and the vast majority only
have one. The only argument I can think of in favor of normalizing circles out
of creators is the case of doujinshi anthologies, where groups of mangaka will
put out volumes together for markets, like Hyper Kettle Yesterday. But I can't
think of many examples where it's relevant that a mangaka has multiple
pseudonyms that should be treated as separate entities. What do you think?

## Response:

3/7/2026, 10:40:40 PM

I think you're talking yourself into collapsing circles and pseudonyms onto the
creator record, and I think that's the right call for your data.

Circles as a separate table made sense in Airtable because you couldn't put
structured data on a record any other way. But looking at your actual circles
table, it's just a name, some URLs, and a link to doujinshi. The URLs (Pixiv,
BOOTH, Twitter) are almost always the same as the creator's own URLs, because
it's one person operating under a circle name. The separate table is adding a
join without adding real information.

I'd put `circle_name text` on the creator record for their primary/current
circle, and if you need to track historical circle names, a
`circle_names text[]` array covers it. For the rare case of a multi-member
circle like CLAMP, you can just give each member the same circle name — or if
you really want to express the group relationship, a simple `circle_group text`
that you can GROUP BY on is enough.

For pseudonyms, same logic. A `doujinshi_pseudonym text` column is already on
your Airtable creator record and that's fine. If a creator has published under
three pen names, a `pseudonyms text[]` array handles it without a join table
that would have no attributes besides the name itself.

The doujinshi anthology case (multiple creators publishing together as a
temporary circle for one event) is really a property of the doujinshi itself,
not of the creators — "this doujinshi was published under the circle name Hyper
Kettle Yesterday" is metadata on the doujinshi record or on the
doujinshi-creator join table, not on the creator. You could put a
`circle_name text` on the `doujinshi_creators` join table for that purpose,
which captures "creator X participated in doujinshi Y under circle name Z"
without needing a circles entity at all.

## Prompt:

3/7/2026, 10:43:17 PM

Hyper Kettle Yesterday have done a few different doujinshi for different markets
(in this sense, "market" means Comiket / COMITIA, not the marketing / sales
sense of an addressable market), but like I said, there's only a few fandoms
that have persistent circles that are used by artists who publish other things
but use that particular circle name just for their Touhou or KanColle doujinshi

## Response:

3/7/2026, 10:43:22 PM

Right, so even Hyper Kettle Yesterday is just a handful of works. If you put
`circle_name text` on the doujinshi record itself, that covers it — the
doujinshi says "published by Hyper Kettle Yesterday" and the doujinshi_creators
join table tells you who the members were for that particular work. If you ever
want to see "all doujinshi published under Hyper Kettle Yesterday," that's a
simple `WHERE circle_name = 'Hyper Kettle Yesterday'` on the doujinshi table.

No entity table needed for something with single-digit instances and no
attributes beyond a name.

## Prompt:

3/7/2026, 10:46:51 PM

This is kind of a ridiculous question, but is there a CHECK clause that will
verify that a column is _only_ hiragana (although it looks like from the
research you did that NDL and / or JPRO prefer katakana for the gojuon spellings
of names – is that correct? and if so, is there a CHECK clause for that?)

## Response:

3/7/2026, 10:47:06 PM

Not ridiculous at all — Unicode has well-defined code point ranges for the kana
blocks.

For hiragana only (U+3040–U+309F, plus common punctuation like the interpunct
`・` and long vowel mark `ー`):

```sql
CHECK (音読み ~ '^[\u3040-\u309F\u30FC\u30FB\s]+$')
```

For katakana only (U+30A0–U+30FF):

```sql
CHECK (音読み ~ '^[\u30A0-\u30FF\u30FC\u30FB\s]+$')
```

On the NDL/JPRO question — yes, Japanese bibliographic databases use katakana
for reading fields. The NDL's `dcndl:transcription` field and JPRO/openBD's
`collationkey` both give readings in katakana. This is standard in Japanese
publishing and library practice; the kana reading of an author's name in Books
in Print (出版書誌データベース) is always katakana. Hiragana readings are more
of an informal/educational convention.

That said, your Airtable field `音読み` appears to be one you've been populating
manually. If you've been using hiragana, there's no reason to switch — the
gojūon sort order is the same for both scripts, and katakana would only matter
if you're planning to join against or validate against NDL/openBD data directly.
If you do eventually want to cross-reference, a conversion function is trivial
in Postgres:

```sql
CREATE FUNCTION hiragana_to_katakana(text) RETURNS text AS $$
    SELECT translate($1,
        'ぁあぃいぅうぇえぉおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん',
        'ァアィイゥウェエォオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン'
    );
$$ LANGUAGE sql IMMUTABLE;
```

So pick whichever script you've been using, add the appropriate CHECK, and
convert if you need to interop later.

## Prompt:

3/7/2026, 10:49:19 PM

I think I'll translate hiragana to katakana as part of the migration process; my
original decision was just to have a column that would have a deterministic
gojuon collation. I am pretty sure I _will_ end up joining against or querying
Japanese bibliographic databases, and in general I want to conform with accepted
information system practices for this project

## Response:

3/7/2026, 10:49:26 PM

That's a good call. Conforming now saves you a conversion step every time you
touch NDL or openBD data later. And since you're doing a migration anyway, it's
just a `translate()` call in the loading script rather than an ongoing tax.

You might also want to name the column `名前カナ` or `name_kana` rather than
`音読み` — what you're storing is the name's reading in kana
(よみがな/読み仮名), not its on'yomi. 音読み specifically means the
Chinese-derived reading of a kanji, which is a different concept. Japanese
bibliographic systems typically call this field `ヨミ` or `読み`.

## Prompt:

3/7/2026, 10:49:49 PM

good call, will do

## Response:

3/7/2026, 10:49:53 PM

Happy to help. Keep drafting — I'm here when you want a schema review or when
you're ready to start on the Python side.

## Prompt:

3/7/2026, 10:53:55 PM

what's the current best practice for audit columns (created / modifed) NOT NULL
DEFAULT NOW?

## Response:

3/7/2026, 10:54:05 PM

Yes, that's still the standard pattern:

```sql
created_at timestamptz NOT NULL DEFAULT now(),
modified_at timestamptz NOT NULL DEFAULT now()
```

`timestamptz` rather than `timestamp` — always. Postgres stores both as UTC
internally, but `timestamptz` does the timezone conversion on input/output,
which means you don't get bitten when you're entering data from San Francisco
and querying it from Tokyo.

For `modified_at`, you need a trigger to keep it current:

```sql
CREATE FUNCTION update_modified_at()
RETURNS trigger AS $$
BEGIN
    NEW.modified_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
```

Then apply it per table:

```sql
CREATE TRIGGER set_modified_at
    BEFORE UPDATE ON volumes
    FOR EACH ROW
    EXECUTE FUNCTION update_modified_at();
```

You'll need that trigger on every table that has `modified_at`. A bit
repetitive, but there's no way around it in Postgres — there's no built-in
auto-updating timestamp like MySQL's `ON UPDATE CURRENT_TIMESTAMP`.

One thing to decide: do you want to preserve the original `created_at` and
`modified_at` values from your Airtable data? If so, your migration INSERT
statements should explicitly set both columns (which overrides the DEFAULT), and
you only let the defaults and trigger take over for new records going forward.

## Prompt:

3/7/2026, 11:00:57 PM

Can you explain to me the Japanese publishing practice of putting two barcodes
on the back of printed material? It seems to be only on books, but I've seen it
on both manga and fiction, at least.

## Response:

3/7/2026, 11:01:12 PM

Japanese books carry two barcodes because the Japanese book trade uses a
two-part identification system.

The top barcode is the standard ISBN encoded as an EAN-13, same as you'd see on
books anywhere in the world. It starts with 978 or 979.

The bottom barcode is the **書籍JANコード** (shoseki JAN code), which is a
Japan-specific classification and pricing code. It starts with **192** (for
books) or **491** (for periodicals/magazines). This second barcode encodes the
**Cコード** (C-code) and the **本体価格** (list price before tax).

The C-code is a four-digit classification: the first digit indicates audience (0
= general, 1 = educational, 3 = specialized), the second indicates format (0 =
book, 1 = mook, 7 = picture book, 9 = comic), and the last two indicate subject
matter. So a manga tankoubon typically has a C-code of **0979** (general
audience, comic format, subject code 79 for "comics/manga"). A seinen manga
might use 0979 or 1979. Light novels tend to get 0193 (general audience, book
format, subject code 93 for "Japanese fiction").

The price encoded in the bottom barcode is the **税抜き価格** — the price before
consumption tax. This is why Japanese books have that little text under the
barcode that says something like `定価680円（本体619円）` — the sticker price
includes tax, but the barcode encodes the pre-tax amount.

This matters for your database because the bottom barcode gives you structured
metadata for free if you ever scan it: you get the C-code (which tells you
format and rough demographic) and the list price. And for your in-store
shopping, the C-code's format digit is what determines whether something is
shelved as a comic (コミック) or a book (文芸), which maps directly to the
bookstore organization problem you described.

## Prompt:

3/7/2026, 11:02:54 PM

so a release should have both an `ean` and a 書籍JANコード column, got it. Does
it make sense to put CHECKS on those for basic invariants like length, does it
make sense to validate the check digit, or are all of those application-level
concerns?

## Response:

3/7/2026, 11:03:05 PM

Length checks are worth doing — they're simple, stable, and catch data entry
errors at the source:

```sql
ean char(13) CHECK (ean ~ '^\d{13}$'),
shoseki_jan char(13) CHECK (shoseki_jan ~ '^(192|491)\d{10}$')
```

The `192`/`491` prefix check on the shoseki JAN is almost free and catches the
most common mistake of accidentally swapping the two barcodes.

Check digit validation I'd skip. The EAN-13 check digit algorithm is simple
enough to implement in PL/pgSQL, but it's solving a problem you don't really
have — you're either scanning a barcode (which the scanner validates) or copying
from Amazon/openBD (which already has the correct digit). A check digit
constraint that rejects a record on INSERT is more likely to annoy you when
you're entering partial data from a publisher website that only shows 12 digits
than it is to catch a real error.

One thing to consider: use `text` rather than `char(13)`. The `char(n)` type in
Postgres pads with spaces to the fixed length, which can cause subtle comparison
bugs. A `text` column with the regex CHECK gives you the same length enforcement
without the padding behavior.

## Prompt:

3/7/2026, 11:06:17 PM

I am sorry to say that occasionally I do type both codes in by hand from
photographs of receipts when I'm reconstructing what I've bought at a given
store. The receipts rarely list the titles, but do have both identifiers, which
is enough for me to search them in Amazon or sometimes just the publisher's
website. But again, that level of validation makes more sense to me at the
application layer, I'll just add the checks you've included here.

While we're talking about this, can you concisely characterize the relationship
and differences between UPC, ISBN, and EAN? And is there any value in me
tracking the ASIN for a release if I'm already grabbing its canonicalized Amazon
URL?

## Response:

3/7/2026, 11:06:35 PM

**UPC** is the 12-digit North American barcode system. **EAN** is the 13-digit
international superset — a UPC is just an EAN with a leading zero. **ISBN-13**
is an EAN with the 978 or 979 prefix specifically allocated to books. So every
ISBN-13 _is_ an EAN, and every UPC can be expressed as an EAN. For your
purposes, storing the EAN gives you the most general representation, and an
ISBN-13 is just an EAN that happens to start with 978/979.

ISBN-10 is the old format, still referenced on some older manga volumes and on
MangaUpdates. It can be mechanically converted to ISBN-13 by prepending 978 and
recalculating the check digit. If you encounter one, convert it on ingest and
store only the 13-digit form.

**On ASINs:** For physical books, the ASIN _is_ the ISBN-10 (Amazon just uses it
directly). For digital-only products or items without ISBNs (some
doujinshi-adjacent commercial publications you mentioned), the ASIN is a
proprietary Amazon identifier that starts with `B0`. So if you have the
EAN/ISBN, the ASIN for physical products is redundant. But for items that only
exist on Amazon and have no ISBN — which sounds like it applies to some of your
collection — the ASIN is the only stable identifier, and the Amazon URL already
contains it (`amazon.co.jp/dp/B0XXXXXXXX`). Since you're storing the URL anyway,
you can always extract the ASIN from it with a regex if you need it. I wouldn't
add a separate column for it.

## Prompt:

3/7/2026, 11:13:29 PM

does it make sense for a release to store both the publisher and the imprint?
it's a denormalization, but I've seen other databases do it and I wonder if
there may be situations where it simplifies capturing tricky relationships, like
collaborations between publishers

## Response:

3/7/2026, 11:13:40 PM

It's denormalized in the strict sense, but I think it's the wrong place to worry
about normalization. The imprint FK is the canonical relationship — a release is
published under an imprint, and the imprint belongs to a publisher. That's the
clean dependency chain, and the publisher is derivable via join.

The case you're thinking about — co-publications, collaborative imprints, or a
release where the publisher on the spine doesn't match the imprint's parent
company — is real but rare, and it's better captured as a property of the
imprint itself. If Kadokawa and another publisher create a joint imprint, that
imprint record can carry whatever publisher association makes sense (or even a
M2M if you go with the publisher_relationships table we discussed earlier).

Putting both on the release means you have to keep them in sync, and the moment
they disagree you don't know which one to trust. It's the kind of
denormalization that feels like it simplifies things until it creates a subtle
data quality problem six months later.

Keep just the imprint FK on the release. You're one join away from the
publisher, and at your data volumes that join is free.

## Prompt:

3/7/2026, 11:17:50 PM

what's the general thinking on storing smallish blobs (like, PNGS of logotypes,
12-40KB) as blob columns vs storing them separately on the filesystem with other
images? Airtable stores all binary objects in an object store (S3, most likely),
but it seems easier to just shove them in the table

## Response:

3/7/2026, 11:17:58 PM

At that size, putting them in the table is totally fine. Postgres handles small
blobs well — anything under ~100KB is comfortably below the page size threshold
where TOAST storage kicks in, and the overhead is negligible. You avoid the
complexity of managing file paths, storage permissions, and the risk of the
database and filesystem getting out of sync.

Use `bytea` for the column type. Store the MIME type alongside it so you know
how to serve it:

```sql
logotype bytea,
logotype_mime text CHECK (logotype_mime IN ('image/png', 'image/svg+xml'))
```

Cover images are a different story — you'll have thousands of them, they're
larger, and you'll want to serve them over HTTP for your shopping list PWA or
whatever frontend you build. Those belong in Supabase Storage. But imprint
logotypes, of which you probably have 30-50, are reference data that belongs
with the imprint record.

## Prompt:

3/7/2026, 11:23:46 PM

from a commonsense / community best practices point of view, when is it OK to
skip adding a surrogate key on a non-join table?

## Response:

3/7/2026, 11:23:57 PM

When the natural key is stable, compact, and already something you'd index. A
table like `languages` keyed on `char(2)` language code, or your `roles` table
keyed on the role name itself — there's no benefit to an integer surrogate
there. The natural key is what you'd always query by anyway, and adding a
surrogate just means every join has to go through an extra indirection to get to
the value you actually care about.

The heuristic I use: if you would never say the surrogate key out loud in
conversation, you probably don't need it. Nobody would say "give me all releases
with language_id 3" — they'd say "give me all Japanese releases." But people
absolutely would say "volume 1847" rather than trying to describe a volume by
its natural key tuple of (series, edition type, volume number, locale).

For your schema specifically, good candidates to skip the surrogate: stores,
publishers, periodicals, and any enum-like reference table. These have stable,
human-meaningful natural keys (store name, publisher name) and you'll have few
enough rows that the slightly wider join keys don't matter.

Keep surrogates on: volumes, releases, items, stories, series, creators —
anything with high row counts, compound natural keys, or where the natural key
might change (a series title getting corrected, a creator name being updated).

## Prompt:

3/7/2026, 11:24:56 PM

so if the natural key is a composite key, it should have a surrogate key and a
uniqueness constraint on the natural key?

## Response:

3/7/2026, 11:25:04 PM

Yes, exactly. A composite natural key as a PK means every table that references
it has to carry all the component columns as its FK, and that cascades outward
through every join table. That gets unwieldy fast.

So for something like volumes where the natural key is
`(series_id, edition_type, volume_number)`:

```sql
CREATE TABLE volumes (
    id serial PRIMARY KEY,
    series_id integer NOT NULL REFERENCES series (id),
    edition_type edition_type NOT NULL,
    volume_number numeric,
    UNIQUE (series_id, edition_type, volume_number)
);
```

Everything else in the schema just references `volumes(id)` — one integer column
instead of three. The uniqueness constraint still enforces that you can't
accidentally create two tankoubon volume 3s for the same series.

## Prompt:

3/7/2026, 11:26:13 PM

I am going to find some beautiful edge cases while working on this database

## Response:

3/7/2026, 11:26:21 PM

You absolutely are. Japanese publishing has been producing edge cases for over a
century. You're going to find volumes numbered 0, volumes numbered 14.5, series
that changed imprints mid-run, creators who changed their pen name between
volumes 6 and 7, tankoubon that collected chapters from two different magazines,
and at least one doujinshi that defies every assumption in your schema.

That's fine. Build for the 95% case now, leave your constraints loose enough to
not reject the weird stuff, and add a `notes text` column on everything. That
column is where the edge cases live until you've seen enough of them to know
whether they need a structural solution.

## Prompt:

3/7/2026, 11:28:52 PM

what common types am I missing from this enum?

```text
CREATE TYPE edition_type AS ENUM (
    'tankouban', 'bunkoban', 'wideban', 'copyban', 'omnibus', '2-in-1', 'chapbook', 'doujinshi'
);
```

## Response:

3/7/2026, 11:29:03 PM

A few:

- **kanzenban** (完全版) — the "perfect edition" / definitive edition with
  revised art, higher print quality. Dragon Ball kanzenban, Sailor Moon
  kanzenban, etc.
- **shinsoban** (新装版) — "new edition," typically a re-release with new covers
  but same content and sizing as tankoubon. Common when a series gets an anime
  adaptation.
- **aizouban** (愛蔵版) — collector's/deluxe edition, oversized with premium
  printing. Overlaps with wideban but implies more prestige.
- **magazine** — for your periodical issues, which are also containers for
  stories in your model.
- **anthology** — distinct from omnibus; an anthology collects stories from
  different creators around a theme or IP (like the YagaKimi anthologies you
  mentioned), while an omnibus collects sequential volumes of a single series.

Also a typo: `tankouban` should be `tankoubon` (単行本).

Whether you need all of these on day one is debatable — if you don't currently
own any kanzenban or aizouban, you can `ALTER TYPE edition_type ADD VALUE` when
you encounter one. But anthology and magazine are structural to your current
data model, so those should go in now.

## Prompt:

3/7/2026, 11:41:59 PM

> File:

this is not by any means done, but can you see any egregious faults in what _is_
there?

```sql

```

## Response:

3/7/2026, 11:42:17 PM

This is looking solid structurally. A few concrete issues:

**Typos that will fail on CREATE:**

- `REFERENCES publishes (id)` on imprints should be `REFERENCES publishers (id)`
- `REFERENCES voluems (id)` on volume_titles should be `REFERENCES volumes (id)`

**Inconsistent audit column naming:** You have `modified_on` everywhere but
`modified_at` in the trigger function. Pick one — `modified_at` pairs better
with `created_at`.

**`volume_creator` references `roles(id)` but roles has no `id` column** — you
(correctly) gave roles a natural key of `role_name text PRIMARY KEY`. The FK
should be `role_name text REFERENCES roles (role_name)`, matching the pattern
you already used on `story_creator`.

**`releases` is missing the `language` column** we discussed. Also missing
`imprint_id` FK constraint — you declared the column but didn't add
`FOREIGN KEY (imprint_id) REFERENCES imprints (id)`.

**`series_titles` and `story_titles` have no primary key or unique constraint.**
They need at minimum a composite key or uniqueness constraint so you can't
accidentally insert the same title twice. For `story_titles`, probably
`UNIQUE (story_id, title_language, title)` since a story could have multiple
titles in the same language (official vs. scanlation). For `series_titles`
similarly.

**`releases` should have a cover image column** — that was one of your most
important per-volume metadata fields in Airtable, and it's the thing you need
for your shopping list. Probably `cover_image_path text` referencing Supabase
Storage, since covers are too large and numerous for bytea.

**`releases` is also where the Amazon URL and publisher page URL should live** —
those are properties of a specific published manifestation, not of the logical
volume.

**`physical_volume_details` and `digital_volume_details` are empty shells right
now.** That's fine as a placeholder, but if they don't end up accumulating
format-specific attributes, you might reconsider whether you need them at all
and just put a `format` enum on the release instead.

**One design question:** `items` has `purchase_date` but no link to your
purchases/orders table. In Airtable you tracked which order a volume was part of
— do you still want that? If so, items needs a `purchase_id` FK.

None of this is egregious — it's the normal iterative process of drafting DDL.
The core structure of series → volumes → releases → items with stories joined
through volume_story is clean and correct.

## Prompt:

3/7/2026, 11:44:19 PM

great, I'll pick this up in the morning, but before I sign off for the night, is
there a SQL linter or validator that would have caught those typos? sqlfluff is
clean on this file as is. is there some kind of dry run mode for psql?

## Response:

3/7/2026, 11:44:30 PM

Unfortunately no — sqlfluff only parses SQL syntax, it doesn't validate that
your object references are consistent within or across statements. It'll catch
`INSERT INTO roles (id, 'role_name')` but not `REFERENCES voluems (id)`, because
`voluems` is syntactically valid as an identifier.

The most straightforward way to catch these is to just run the DDL against a
live Postgres instance. You don't need your full Supabase stack for this — you
can spin up a throwaway Postgres container:

```bash
docker run --rm -e POSTGRES_PASSWORD=test -p 5433:5432 postgres:17
```

Then in another terminal:

```bash
psql -h localhost -p 5433 -U postgres -f schema.sql
```

Postgres will stop at the first error with the line number and a clear message
like `relation "voluems" does not exist`. Fix, rerun, iterate. When the whole
file executes cleanly, your references are all consistent.

If you want to make that a one-liner you can repeat easily:

```bash
docker run --rm -e POSTGRES_PASSWORD=test postgres:17 \
    bash -c "pg_isready -t 30 && psql -U postgres" < schema.sql
```

That's effectively your dry run. There's no offline tool that validates
cross-statement referential consistency in DDL without actually executing it,
because in the general case it would need to simulate the entire catalog.

## Prompt:

3/7/2026, 11:47:04 PM

hm that gets me /var/run/postgresql:5432 - no response

## Response:

3/7/2026, 11:47:10 PM

The `pg_isready` inside the container is checking before the server is fully up.
The one-liner approach is finicky with startup timing. Just use two terminals:

Terminal 1:

```bash
docker run --rm -e POSTGRES_PASSWORD=test -p 5433:5432 postgres:17
```

Wait until you see `database system is ready to accept connections` in the
output.

Terminal 2:

```bash
psql -h localhost -p 5433 -U postgres -f schema.sql
```

When you're done iterating, Ctrl-C in terminal 1 and the container is gone
(`--rm` cleans it up).

## Prompt:

3/7/2026, 11:48:46 PM

I don't have postgres installed outside docker, what's the docker shell command
to log into the container and run psql there?

## Response:

3/7/2026, 11:48:52 PM

Give the container a name when you start it:

```bash
docker run --rm --name pgtest -e POSTGRES_PASSWORD=test postgres:17
```

Then in another terminal:

```bash
docker exec -it pgtest psql -U postgres -f /dev/stdin < schema.sql
```

Or if you want an interactive psql session to poke around:

```bash
docker exec -it pgtest psql -U postgres
```

## Prompt:

3/7/2026, 11:51:50 PM

I think there's a lil bug in that client command, because I get
`the input device is not a TTY` when I try to run it

## Response:

3/7/2026, 11:51:53 PM

Right — `-t` (allocate a TTY) conflicts with the stdin redirect. Drop the `-t`:

```bash
docker exec -i pgtest psql -U postgres -f /dev/stdin < schema.sql
```

## Prompt:

3/8/2026, 12:29:21 AM

what's the current best practice for representing currencies in postgres? for
now I'm tracking yen (which, to the best of my knowledge, are treated as
integers in Japanese systems) and USD. Is there a commonly-adopted currency
type?

## Response:

3/8/2026, 12:29:37 AM

Don't use Postgres's built-in `money` type — it's locale-dependent and widely
regarded as a mistake in the type system.

The standard practice is `numeric` with a fixed precision:

```sql
amount_jpy numeric(10, 0) NOT NULL,
amount_usd numeric(10, 2),
currency text NOT NULL CHECK (currency IN ('JPY', 'USD'))
```

You're right that yen are integers — no fractional yen exist. USD needs two
decimal places. If you store both on the same table (like your purchases table,
which had both `total ¥` and `total $` in Airtable), you can either keep them as
separate typed columns:

```sql
total_jpy numeric(10, 0),
total_usd numeric(10, 2)
```

Or normalize to a single amount column with a currency discriminator. The
separate-columns approach is pragmatic for your case since you'll almost always
have a yen amount and sometimes also have a dollar amount for the same purchase,
and you'd need both for cost analysis anyway. A single `amount + currency`
column would mean two rows per purchase to represent the same thing.

Use ISO 4217 currency codes (`JPY`, `USD`) if you add a currency column anywhere
— they're the universal standard and what every payment API and financial system
uses.

## Prompt:

3/8/2026, 12:31:40 AM

I have a plan to track down the transactions for many of my purchases in Japan,
which will allow me to fill in both total_jpy and total_usd and then calculate
the effective exchange rate at time of purchase (this is part of a long-running
experiment which is testing my theory that at least with current exchange rates,
it's always better to take the price in yen rather than letting stores choose
the exchange rate)

## Response:

3/8/2026, 12:31:47 AM

That's a great use for a generated column:

```sql
effective_rate numeric(8, 4) GENERATED ALWAYS AS (
    CASE
        WHEN total_jpy > 0 AND total_usd > 0
            THEN total_usd / total_jpy
        ELSE NULL
    END
) STORED
```

That gives you the USD-per-JPY rate automatically whenever both amounts are
populated, and NULL when you only have one side. No need to maintain it manually
or compute it in a view.

And yes, you're almost certainly right about the exchange rate — the dynamic
currency conversion markup that stores and card networks apply is typically 3-5%
above the interbank rate, and sometimes worse. Paying in yen and letting your
card issuer do the conversion is nearly always cheaper, especially if you have a
card with no foreign transaction fee.

## Prompt:

3/8/2026, 3:56:53 PM

If I want to add notes columns to tables, what type should they be?

## Response:

3/8/2026, 3:57:02 PM

`text`. Just plain `text`, nullable, no constraints. Notes are the escape valve
for everything that doesn't fit the schema — don't constrain them.

## Prompt:

3/8/2026, 3:57:26 PM

I was just wondering if there was a practical limit to their length after which
they should be some kind of lob

## Response:

3/8/2026, 3:57:34 PM

In Postgres, `text` _is_ the large object type for strings. There's no practical
distinction between `text`, `varchar`, and `clob` like there is in Oracle or SQL
Server. Postgres `text` columns can hold up to about 1GB per value, and anything
over ~2KB is automatically moved to TOAST storage (a separate backing table)
transparently — you don't have to do anything to enable this or choose a
different type. Reads and writes work exactly the same regardless of length.

So even if someone writes a novel in a notes field, `text` handles it fine.

## Prompt:

3/8/2026, 4:05:42 PM

I'm creating a table that captures relationships between publishers. I'm not
going full RDF on this, but these are essentially graph edges. I don't like
`parent_id` and `child_id` for the vertex names, because not all of the
relationships are hierarchical. What are some good alternatives?

## Response:

3/8/2026, 4:05:48 PM

For a generic graph edge table, `source_id` / `target_id` is the most common
convention — it implies directionality without implying hierarchy. `from_id` /
`to_id` works too but `from` is a SQL reserved word, which is annoying.

Since these are specifically publisher relationships, you could be more
domain-specific: `publisher_id` / `related_publisher_id`. That reads well in
context — "publisher X has a [joint venture] relationship with related publisher
Y."

I'd go with `publisher_id` / `related_publisher_id` for yours, since the table
is already scoped to publishers and the generic graph terminology would just
obscure that.

## Prompt:

3/8/2026, 4:31:35 PM

What is expert practitioner opinion on where to put foreign key declarations in
schema DDL? As REFERENCES in line? At the end of the column list? As a named
check after the creation of the table?

## Response:

3/8/2026, 4:31:51 PM

There's no strong consensus, but the most common patterns among people who care
about DDL readability:

**Inline `REFERENCES`** for simple single-column FKs that are obvious and need
no special behavior:

```sql
series_id integer NOT NULL REFERENCES series (id)
```

This is the most compact and readable when scanning a table definition — you can
see the column, its type, and what it points to in one line.

**End of column list** when you need `ON DELETE` / `ON UPDATE` behavior,
composite FKs, or when the FK target table hasn't been created yet and you want
to visually group all constraints together:

```sql
FOREIGN KEY (publisher_id, imprint_id)
    REFERENCES publisher_imprints (publisher_id, imprint_id)
    ON DELETE RESTRICT
```

**Separate `ALTER TABLE ADD CONSTRAINT`** for circular references (table A
references table B which references table A) where you literally can't declare
both inline because one table doesn't exist yet. Also useful when you want named
constraints for clearer error messages:

```sql
ALTER TABLE releases
    ADD CONSTRAINT fk_releases_imprint
    FOREIGN KEY (imprint_id) REFERENCES imprints (id);
```

Named constraints are nice when debugging —
`violates foreign key constraint "fk_releases_imprint"` is more informative than
`violates foreign key constraint "releases_imprint_id_fkey"` (the auto-generated
name). But for a personal project, this is a nice-to-have rather than a
necessity.

For your schema, I'd use inline `REFERENCES` for the straightforward cases
(which is most of them) and save the block `FOREIGN KEY` syntax for the ones
that need `ON DELETE RESTRICT` or are composite. You're already mixing both
styles — just be intentional about when you use which.

## Prompt:

3/8/2026, 4:37:31 PM

what is the Japanese list of content ratings for manga, anime, and games?

## Response:

3/8/2026, 4:37:51 PM

```plaintext
Web Search: Japan manga content rating system EIRIN age rating categories
```

> **Eirin - Wikipedia** [wikipedia.org](https://en.wikipedia.org/wiki/Eirin)
>
> **Eirin | Rating System Wiki | Fandom**
> [fandom.com](https://rating-system.fandom.com/wiki/Eirin)
>
> **Age rating system for North American manga releases | Rating System Wiki |
> Fandom**
> [fandom.com](https://rating-system.fandom.com/wiki/Age_rating_system_for_North_American_manga_releases)
>
> **R15+ (Eirin) | Rating System Wiki | Fandom**
> [fandom.com](<https://rating-system.fandom.com/wiki/R15%2B_(Eirin)>)
>
> **PG12 (Eirin) | Rating System Wiki | Fandom**
> [fandom.com](<https://rating-system.fandom.com/wiki/PG12_(Eirin)>)
>
> **Eirin and the Eirin Mark - The Kodama's Project**
> [thekodamasproject.com](https://thekodamasproject.com/eirin-and-the-eirin-mark/)
>
> **Age Ratings - Manga - SPSCC Library at South Puget Sound Community College**
> [spscc.edu](https://library.spscc.edu/c.php?g=1335176&p=9854565)
>
> **What Are the Age Ratings in Manga?**
> [liveabout.com](https://www.liveabout.com/introduction-to-age-ratings-2283001)
>
> **Video Rating System/Japan - NamuWiki**
> [namu.wiki](https://en.namu.wiki/w/%EC%98%81%EC%83%81%EB%AC%BC%20%EB%93%B1%EA%B8%89%20%EC%A0%9C%EB%8F%84/%EC%9D%BC%EB%B3%B8)
>
> **R18+ (Eirin) | Rating System Wiki | Fandom**
> [fandom.com](<https://rating-system.fandom.com/wiki/R18%2B_(Eirin)>)

Here's the thing — Japan doesn't have a unified content rating system for manga
specifically. There are separate systems for different media:

**Film (Eirin):** G (all ages), PG-12 (parental guidance for under 12), R15+
(prohibited for under 15), and R18+ (prohibited for under 18).

**Games (CERO):** A (all ages), B (12+), C (15+), D (17+), Z (18+ only).

**Manga has no official Japanese rating system.** Publishers self-regulate
through demographic targeting (the magazine system — shounen, shoujo, seinen,
josei — is itself an implicit age/gender targeting mechanism) and through retail
practices. Bookstores put shrinkwrap on volumes with sexual content, and R-18
doujinshi are sold in age-restricted sections at events and stores like
Toranoana and Melonbooks. But there's no formal body assigning ratings to manga
volumes the way Eirin rates films or CERO rates games.

**American manga publishers** have converged on an informal but consistent
system: All Ages, Teen (13+), Older Teen (16+), and Mature (18+). These vary
slightly by publisher — Seven Seas uses All Ages, Ages 10+, Teen (13+), Older
Teen (15+), and Mature (18+).

For your schema, I wouldn't try to unify these into one enum. The rating on a
release is a property of who rated it and when, and it varies by market. Your
doujinshi already have a content rating field with values like "All ages,"
"R-15," and "R-18" — that's the doujinshi convention at Comiket, which is yet
another system.

I'd go with a simple `content_rating text` on the release table rather than an
enum. The values are too inconsistent across publishers, markets, and time
periods to enumerate exhaustively, and a CHECK constraint would just get in your
way when you encounter the next edge case.

## Prompt:

3/8/2026, 4:54:22 PM

> File:

this still isn't done, but it's ready for another review. Take a look at how
I've handled publisher relationships and the relationship between releases,
items, and doujinshi. Also take a look at the organization and style of the DDL
– could I make it simpler, more explicit, or less redundant??

## Response:

3/8/2026, 4:54:58 PM

This has come together really well. The structure is clean and the modeling
decisions are consistent. Let me go through it systematically.

**Bug that will fail on CREATE:** `REFERENCES store (id)` on purchases should be
`REFERENCES stores (id)`.

**Duplicate enum value:** In the `territory` type, `'kr'` appears twice.

**The `ean` and `書籍jan` columns use `char(13)`** — we discussed earlier that
`text` with the regex CHECK is better to avoid the space-padding behavior of
`char(n)`.

**The items table with the `CHECK (num_nonnulls(release_id, doujinshi_id) = 1)`
is a nice pattern** — that's the cleanest way to express "exactly one of these
FKs must be set" in Postgres. Well done.

**On `volume_creator`:** This is missing a uniqueness constraint. You have one
on `story_creator` (`UNIQUE (story_id, creator_id, role_name)`) but not the
equivalent on `volume_creator`. Should have
`UNIQUE (volume_id, creator_id, role_name)`.

**On `releases`:** The `imprint_id` is `NOT NULL`, but there will be cases where
you don't know the imprint — especially for digital-only releases or English
releases where you know the publisher but not which specific imprint. Consider
making it nullable, or be prepared to create catch-all imprint records.

**On `series_publisher`:** No primary key or uniqueness constraint. Needs at
minimum `UNIQUE (series_id, publisher_id)` or a composite primary key, unless a
publisher can have multiple relationships to the same series (which seems
unlikely).

**On `series_titles`:** `series_id` is nullable (no `NOT NULL`). That's probably
unintentional — a title without a series isn't meaningful.

**On `volume_titles`:** Same issue — `volume_id` should be `NOT NULL`.

**On `doujinshi_creator`:** You have a `pseudonym` column here for the circle
pen name, which is good. But `doujinshi` also has a `circle_name` column. These
serve slightly different purposes — the circle name is the collective identity
under which the doujinshi was published, while the pseudonym is what an
individual creator used. That's fine, just make sure you're clear on which is
which during migration. A doujinshi by a solo creator would have the same value
in both; a group work would have the circle name on the doujinshi and
potentially different pseudonyms per creator.

**On `physical_volume_details` and `digital_volume_details`:** Still empty
shells. If you don't have concrete attributes to put in them yet, I'd honestly
drop them from this DDL and add them when you know what goes in them. Empty
tables are noise in the schema.

**Structural observation about `purchases`:** You have `purchase_date` on both
`items` and `purchases`. The purchase table represents an order/transaction,
which has a date. The item's `purchase_date` is redundant with the purchase date
reachable through `purchase_item → purchases`. Unless the item's `purchase_date`
represents something different (like "date I physically received this" vs. "date
the order was placed"), I'd drop it from items and derive it through the join.

**On style and organization:** The overall flow is good — functions, then types,
then lookup tables, then schema tables in dependency order. A few things that
would tighten it up:

The trigger creation pattern is repetitive. You can't really avoid this in
Postgres, but you could add a comment at the top noting the convention so a
reader knows to expect a trigger after every table with `modified_at`. Some
people group all triggers at the end of the DDL; I think your approach of
putting them immediately after each table is more readable.

You're inconsistent about `NOT NULL` on FK columns in join tables.
`story_creator` has `NOT NULL` on all three columns, `volume_creator` doesn't,
`volume_story` doesn't. For join tables, all FK columns should generally be
`NOT NULL` — a join table row with a null FK is meaningless.

`stores` is missing audit columns (`created_at`, `modified_at`) while every
other entity table has them. Probably just an oversight.

**One design question to think about overnight:** Your `items` table handles
both releases (published volumes) and doujinshi via the exclusive-FK pattern.
But doujinshi don't go through the volume → release pipeline at all — they have
their own table with their own structure. This means your purchase tracking has
two paths: `purchase_item → items → releases → volumes` for published works, and
`purchase_item → items → doujinshi` for doujinshi. That's workable, but it means
any view that asks "what did I buy in this purchase" needs to left-join through
both paths and COALESCE the results. Just make sure that tradeoff feels right to
you — the alternative would be separate `purchase_release` and
`purchase_doujinshi` join tables, which is more explicit but means purchases has
two different M2M relationships to manage.

## Prompt:

3/8/2026, 5:03:34 PM

it's kind of squishy, but the double purchase dates (on items and purchases)
aren't exactly a denormalization. I'm not requiring myself to have an aggregate
Purchase for every item, and want to give myself the wiggle room to put down a
rough date for a purchase (for things like sorted lists) without creating a
container for it.

## Response:

3/8/2026, 5:03:42 PM

That's a perfectly reasonable pragmatic choice. Not every acquisition has a
formal order with a transaction ID — you might pick up a volume at BOOK OFF and
the only metadata you have is "I bought this in Tokyo in March 2024." Forcing
that through the full purchases pipeline just to get a date on the item would be
annoying.

Keep both. The item's `purchase_date` is "when did I acquire this thing" and the
purchase's `purchase_date` is "when did this transaction happen." They'll agree
most of the time, but the item-level date is the fallback for casual
acquisitions that don't warrant a purchase record.

## Prompt:

3/8/2026, 5:10:19 PM

is there a dedicated editor that data modelers use for creating SQL? There was
something I used for Oracle a long time ago that had a UI only a DBA could love,
but it was super helpful for making sure that there were no typos or other basic
SQL errors. Since I'm using PostgreSQL, it's OK if it's a Postgres-only tool

## Response:

3/8/2026, 5:10:41 PM

```plaintext
Web Search: PostgreSQL DDL editor schema design tool DBA 2024 2025
```

> **Design Tools - PostgreSQL wiki**
> [postgresql.org](https://wiki.postgresql.org/wiki/Design_Tools)
>
> **pgModeler - PostgreSQL Database Modeler**
> [pgmodeler.io](https://pgmodeler.io/)
>
> **Top Free ER Diagram Tools for PostgreSQL in 2025**
> [dbschema.com](https://dbschema.com/blog/postgresql/top-free-er-diagram-tools/)
>
> **ChartDB - Database schema diagrams visualizer**
> [chartdb.io](https://chartdb.io/)
>
> **dbDiffo - The really free online database modeler**
> [dbdiffo.com](https://dbdiffo.com/)
>
> **AI Schema Generator: Best AI for Database Design & Management 2025**
> [index.dev](https://www.index.dev/blog/ai-tools-for-database-schema-generation-optimization)
>
> **Top 4 Free, Open Source Database Schema Diagram Tools to Visualize Database
> Easier in 2025**
> [bytebase.com](https://www.bytebase.com/blog/top-database-schema-diagram-tools/)
>
> **Top 10 Free Database Diagram Design Tools in 2025**
> [holistics.io](https://www.holistics.io/blog/top-5-free-database-diagram-design-tools/)
>
> **PostgreSQL Database Management & Design Tool**
> [dbschema.com](https://dbschema.com/database-designer/PostgreSQL.html)
>
> **Top 8 Free Database Design Tools for 2025**
> [dbschema.com](https://dbschema.com/2024/12/04/design/top-free-tools-for-database-design/)

The Oracle tool you're remembering is probably SQL Developer or TOAD. For
Postgres specifically, there are a few options worth knowing about:

**pgModeler** is the closest to what you're describing — it's an open source
data modeling tool built specifically for PostgreSQL. It has a visual ERD editor
that generates DDL, but it also works in reverse — you can import existing DDL
or connect to a live database and reverse-engineer the schema into a diagram. It
validates your model against Postgres-specific rules, so it would catch things
like referencing a nonexistent table or mismatched FK types. It's ugly in
exactly the way you'd expect from a DBA tool, and it's not free anymore
(one-time purchase, around $30), but it does the "validate my DDL before I run
it" thing well.

**pgAdmin** is the standard free Postgres management tool. It has a query editor
with syntax highlighting and will validate SQL against a live connection, but
it's not a modeling tool — it's more for administration and ad-hoc queries.
You'd use it the same way you're using the `docker exec psql` workflow, just
with a GUI.

**dbdiagram.io** is worth mentioning for a different reason — you can paste in
SQL and it renders an ER diagram instantly. It's browser-based and free for
public diagrams. It won't validate Postgres-specific syntax, but it's the
fastest way to get a visual of your schema for review purposes. You could paste
your DDL in right now and get a picture of all your tables and relationships,
which might be useful for spotting structural issues visually.

Honestly though, for your workflow — writing DDL by hand in Neovim, validating
against a throwaway Postgres container — adding a dedicated tool might just be
another thing to maintain. The `docker exec` validation loop catches everything
a modeling tool would catch and gives you the actual Postgres parser as your
validator, which is the most authoritative check possible. If you want the ERD
visualization (which is genuinely useful for spotting missing relationships and
reviewing the overall shape), dbdiagram.io or just running
`pg_dump --schema-only` and feeding it to one of these tools after the fact is
probably the lightest-weight approach.

## Prompt:

3/8/2026, 5:19:14 PM

Also, to return to your review feedback, I have purchased a few doujinshi from
e.g. Shosen Book Tower and animate (and I guess I also picked up a few things at
Mandarake). But I store thin books separately (in part because a lot of them
contain adult content, but mostly because they are too flimsy to shelve well) so
they kind of exist outside my normal purchase flow. And so far, the events where
I have acquired the most doujinshi have by far been the two Comikets I've
attended, through numerous cash transactions with the doujinshi mangaka
themselves. These aren't transactions that yield receipts, and I generally only
even have a rough idea of how many 10,000円札 I brought with me to the venue.
The two takeaways from this is that in my mind, the "purchase" aggregator is
more or less the event name (although I do get titles that creators made for
previous markets), and I don't intend to include doujinshi in purchases
generally. Given that, are there any other concerns that arise from having the
separate flow of connections through releases and doujinshi to items?

## Response:

3/8/2026, 5:19:28 PM

No, I think that clarification resolves my concern. The two paths through items
make sense given that doujinshi genuinely have a different acquisition model —
cash transactions at events with no receipts versus tracked online orders with
transaction IDs. Forcing doujinshi through the purchases pipeline would mean
creating fake purchase records with no meaningful data just to satisfy a
structural constraint.

The only practical concern that remains is query ergonomics. When you build
views like "all items I own" or "all items with status 'want'," you'll need to
join through both paths to get titles and cover images:

```sql
SELECT
    i.id,
    COALESCE(vt.title, d.title) AS title,
    i.status
FROM items i
LEFT JOIN releases r ON r.id = i.release_id
LEFT JOIN volumes v ON v.id = r.volume_id
LEFT JOIN volume_titles vt ON vt.volume_id = v.id
LEFT JOIN doujinshi d ON d.id = i.doujinshi_id
```

That's not terrible, but you'll write it often enough that it should be one of
the first views you create after the migration. Once it's a view, the bifurcated
path is invisible to everything that queries on top of it.

One small thing: make sure the `items` table has enough columns to be useful for
doujinshi items without needing to join back to the doujinshi table for basic
information. Right now `items` has status, purchase date, and storage location,
which is probably sufficient. But if you find yourself always joining items to
doujinshi just to get the title for display purposes, that's a sign you might
want a denormalized `display_title text` on items — populated at insert time,
not kept in sync. That's a judgment call you can make after living with the
schema for a bit.

## Prompt:

3/8/2026, 5:23:44 PM

I've been working with Claude Code on this schema as well, but there's a lot of
context in our conversation that I haven't shared with the agent. As such, I'd
like to condense the discussion we have into a few documents – a CLAUDE.md that
has useful information about the practical business of writing SQL for the
database, and other constraints that will be useful for agents, and something
that it similar in structure to an ADR that catalogs the design decisions,
alternatives considered, assumptions, and constraints that we've surfaced over
the course of this conversation. I've already added the plan you generated and
the research report you made to the project, but I'd like to have these other
two documents in a format that's going to be usable by Claude Code.

## Response:

3/8/2026, 5:25:48 PM

**CLAUDE.md**

````markdown
# CLAUDE.md

## Project overview

This is a manga collection management database, migrating from Airtable to
self-hosted Supabase (PostgreSQL). The owner collects Japanese manga (primarily
yuri, josei, and seinen demographics), digital manga, light novels, magazine
issues, and doujinshi. The database tracks ~100 actively followed series, ~1500
physical volumes, ~1000 digital volumes, ~40 books, and a few hundred magazine
issues.

## Technology stack

- **Database:** PostgreSQL 17, self-hosted via Supabase in Docker (OrbStack on
  macOS)
- **Migration tooling:** Python (uv-managed), pyairtable, dlt, aiohttp
- **SQL formatting:** sqlfluff with `sqlfluff format` via conform.nvim
- **VCS:** jj (uses .gitignore for tracking)
- **Editor:** Neovim (LazyVim) with basedpyright LSP

## SQL conventions

- **Dialect:** PostgreSQL. This schema will never be made database-neutral.
- **Formatting:** sqlfluff format with config in `.sqlfluff`. Keywords UPPER,
  identifiers lower, types lower, 4-space indent, trailing commas.
- **String types:** Always use `text`. Never use `varchar(n)` — Postgres has no
  performance difference, and `text` avoids arbitrary length limits. Never use
  `char(n)` — it pads with spaces and causes comparison bugs. Use `text` with
  regex CHECK constraints for length/format validation.
- **Timestamps:** Always `timestamptz`, never `timestamp`. Postgres stores both
  as UTC, but `timestamptz` handles timezone conversion on I/O.
- **Currency:** Use `numeric(10, 0)` for JPY (no fractional yen) and
  `numeric(10, 2)` for USD. Never use the `money` type. Use ISO 4217 codes (JPY,
  USD) if a currency discriminator is needed.
- **Audit columns:** Every entity table gets
  `created_at timestamptz NOT NULL DEFAULT now()` and
  `modified_at timestamptz NOT NULL DEFAULT now()` with a `BEFORE UPDATE`
  trigger calling `update_modified_at()`.
- **Identifiers:** Japanese column names (e.g. `名前`, `名前カナ`, `書籍jan`)
  are acceptable and used where the Japanese term is the natural domain term.
  Use snake_case for English identifiers.
- **Kana readings:** Creator name readings are stored in katakana (not
  hiragana), conforming to Japanese bibliographic database conventions (NDL,
  JPRO, openBD). Validated with CHECK constraint:
  `~ '^[\u30A0-\u30FF\u30FC\u30FB\s]+$'`.
- **ISBNs/EANs:** Store as `text` with regex CHECK, not `char(13)`. ISBN-10
  should be converted to ISBN-13 on ingest by prepending 978 and recalculating
  the check digit — store only the 13-digit form.
- **Booleans:** Use `boolean NOT NULL DEFAULT false` for flags, not nullable
  booleans.
- **Notes columns:** `text`, nullable, no constraints. Notes are the escape
  valve for edge cases.

## Schema design principles

- **Surrogate keys:** Use `serial PRIMARY KEY` on any table with a composite
  natural key or where the natural key might change. Skip surrogates on
  reference/lookup tables with stable, human-meaningful natural keys (e.g.
  `roles`, `events`, `stores`).
- **Natural keys:** When a surrogate key is used, add a `UNIQUE` constraint on
  the natural key (e.g. `UNIQUE (series_id, edition_type, volume_number)` on
  volumes).
- **Enums vs. lookup tables:** Use `CREATE TYPE ... AS ENUM` for stable
  vocabularies unlikely to change (edition_type, language, story_type). Use
  lookup tables for values that may evolve or need additional attributes (roles,
  shipping methods).
- **Foreign keys:** Use inline `REFERENCES` for simple single-column FKs. Use
  block `FOREIGN KEY` syntax when `ON DELETE` behavior is needed or for
  composite FKs. Use `ON DELETE RESTRICT` by default — this database should
  never cascade deletes.
- **NULL FK columns on join tables:** All FK columns in join tables should be
  `NOT NULL`.
- **Small blobs:** Imprint logotypes (12-40KB PNGs) are stored as `bytea` with a
  `logotype_mime text` column. Cover images go in Supabase Storage with a
  `cover_image_path text` reference.
- **Arrays:** Use `text[]` for flat, attribute-less lists where the items have
  no structure of their own (pseudonyms, circle names, nicknames). If list items
  need attributes or individual querying, normalize into a separate table.

## DDL validation

There is no offline SQL validator that catches cross-statement reference errors.
Validate DDL by running against a throwaway Postgres container:

```bash
# Terminal 1
docker run --rm --name pgtest -e POSTGRES_PASSWORD=test postgres:17

# Terminal 2
docker exec -i pgtest psql -U postgres -f /dev/stdin < sql/schema.sql
```

Note: use `-i` (not `-it`) when redirecting stdin.

## Scale context

This is a small personal database. ~3000 total items, ~500 creators, ~100
series, ~50 publishers, ~30 imprints. Everything fits in Postgres shared
buffers. Do not over-optimize — sequential scans are instant at this scale. Add
indexes only on FK columns (for join performance) and defer any further indexing
until a specific query demonstrates a need.

## File structure

- `sql/schema.sql` — DDL for the full schema, wrapped in a transaction
  (BEGIN/COMMIT)
- `scripts/` — Python utility scripts for migration and data extraction
- `.env` — Airtable credentials (not checked in)
- `docs/` — Architecture decision records and migration planning documents
````

**ADR: Schema Design Decisions**

```markdown
# ADR-001: Manga Database Schema Design

**Status:** Accepted (in progress) **Date:** 2026-03-08 **Context:** Migrating a
personal manga collection database from Airtable to self-hosted
Supabase/PostgreSQL.

---

## 1. Bibliographic hierarchy: FRBR-inspired model

**Decision:** The schema follows a layered model inspired by FRBR (Functional
Requirements for Bibliographic Records):

- **Series** — the abstract creative work
- **Volume** — an ordered collection of stories in a specific edition format
  (tankoubon, bunkoban, omnibus, magazine issue, anthology, etc.)
- **Release** — a locale/format-specific published manifestation of a volume,
  with ISBN, cover, imprint, date, and URLs
- **Item** — a specific copy owned or desired, with acquisition status and
  storage location

**Alternatives considered:**

- Flat per-format tables (the Airtable model: separate tables for physical
  manga, digital manga, light novels, magazine issues). Rejected because it
  duplicates structure and prevents cross-format queries.
- Single-table inheritance with a format discriminator. Rejected because
  physical and digital volumes have disjoint attributes and fundamentally
  different shopping/browsing workflows.
- Full FRBR with Work/Expression/Manifestation/Item. Rejected as over-engineered
  for the use case — the Series concept subsumes Work, and the Volume concept
  subsumes Expression.

**Consequences:** Querying "what do I own for this series" requires traversing
series → volumes → releases → items (4-table join). This is mitigated by
materialized views for common access patterns. At current data scale (~3000
items), the joins are negligible.

---

## 2. Volumes as containers for stories

**Decision:** A Volume is a container that holds Stories (chapters, oneshots,
etc.) via a `volume_story` M2M join table with ordinal position. Magazine
issues, tankoubon, omnibuses, and anthologies are all volumes of different
`edition_type`.

**Rationale:** This unifies the previously separate concepts of "manga volume,"
"magazine issue," and "anthology" under a single entity. A magazine issue and a
tankoubon are both ordered collections of stories — they differ only in edition
type and in how many series they span.

**Key constraint:** `UNIQUE (series_id, edition_type, volume_number)` — a VizBig
omnibus volume 1 and a tankoubon volume 1 of the same series are different
volume records because they have different edition types and contain different
stories.

**Consequences:**

- Story-level data is not required for a volume to exist. Volumes can be created
  with no `volume_story` rows and enriched later.
- For magazine issues, story data is valuable and partially exists in the
  Airtable data. For tankoubon, story data will be backfilled incrementally.
- Anthologies can now properly associate individual creators with individual
  stories, which was not possible in the Airtable schema.

---

## 3. Physical and digital volumes: separate detail tables vs. unified

**Decision:** The schema defines `physical_volume_details` and
`digital_volume_details` as extension tables keyed on `volume_id`. These are
currently empty shells and may be dropped if no format-specific attributes
materialize.

**Rationale:** Physical and digital volumes have different shopping workflows
(browsing shelves vs. searching storefronts), different status lifecycles, and
potentially disjoint attributes. However, they share enough structure (series,
creators, imprint, stories) that a unified `volumes` table with format-specific
extensions is cleaner than fully separate tables.

**Alternatives considered:**

- Separate tables for physical and digital (Airtable model). Rejected because it
  prevents unified series-level queries without UNION.
- Single table with nullable format-specific columns. Rejected on normalization
  grounds — nullable columns for format-specific attributes are a code smell.
- Format discriminator on the release rather than the volume. Still under
  consideration — it may turn out that format is a property of the release (a
  volume can have both physical and digital releases) rather than of the volume
  itself.

---

## 4. Doujinshi as a separate entity

**Decision:** Doujinshi have their own table rather than being modeled as
volumes with `edition_type = 'doujinshi'`.

**Rationale:** Doujinshi differ from commercial publications in several
structural ways:

- They often lack ISBNs, EANs, and imprints
- They are associated with events (Comiket, COMITIA) rather than publishers
- They have content ratings from a different system (event-based, not
  publisher-based)
- They are published by circles, not imprints
- Their acquisition model is fundamentally different (cash transactions at
  events, no receipts, no order tracking)

**Consequences:** The `items` table uses an exclusive-FK pattern
(`CHECK (num_nonnulls(release_id, doujinshi_id) = 1)`) to link an item to either
a release or a doujinshi, but not both. Views that query across all owned items
must LEFT JOIN through both paths and COALESCE.

---

## 5. Doujinshi are generally excluded from purchase tracking

**Decision:** Doujinshi items are not linked to the `purchases` table. The
`items.purchase_date` column serves as a lightweight acquisition date for
doujinshi.

**Rationale:** Doujinshi are primarily acquired through cash transactions at
doujinshi markets (Comiket, COMITIA). These transactions don't produce receipts,
don't have order IDs, and the total spend is only roughly known. The event name
on the doujinshi record serves as a rough grouping for acquisition context.
Forcing these through the purchases pipeline would create empty purchase records
with no useful metadata.

**Consequences:** Purchase cost analysis will only cover commercial
publications, not doujinshi.

---

## 6. Creator associations at multiple levels

**Decision:** Creator-to-work associations exist at three levels:

- `story_creator` — who created each individual story (most granular, for
  magazine/anthology tracking)
- `volume_creator` — who is credited on a volume (for volumes where story-level
  credits aren't tracked)
- `series_creator` — not yet implemented, but planned for "this series is by X"
  associations

**Rationale:** MangaUpdates and most bibliographic databases associate creators
at the series level. But for anthologies and magazine issues, creator credits
are per-story. Volume-level credits handle the common case where story-level
granularity isn't available or needed.

**Open question:** Whether `series_creator` should be added as a denormalization
for the common "who is the mangaka of this series" query, or whether this should
always be derived from volume/story-level credits.

---

## 7. Circles and pseudonyms as attributes, not entities

**Decision:** Circle names are stored as `text[]` on the creators table and as
`circle_name text` on the doujinshi table. Pseudonyms are stored as `text[]` on
the creators table and as `pseudonym text` on the `doujinshi_creator` join
table.

**Alternatives considered:**

- Separate circles table with M2M to creators (the Airtable model). Rejected
  because the vast majority of circles have one member, few circles have
  attributes beyond a name, and the join adds complexity without adding
  queryable information.

**Rationale:** Circles are best treated as searchable but opaque identifiers.
The rare multi-member circle (like CLAMP) can be represented by giving each
member the same circle name. For doujinshi anthologies where creators
collaborate under a temporary circle name, the circle name on the doujinshi
record captures the collective identity, and the `doujinshi_creator` join table
captures individual participation with optional pseudonyms.

---

## 8. Publisher relationships as a graph, not a tree

**Decision:** Publisher ownership/affiliation is modeled as a
`publisher_relationships` edge table with
`(publisher_id, related_publisher_id, relationship)` rather than a
self-referential `parent_id` FK on the publishers table.

**Rationale:** The Japanese publishing industry has non-tree relationships:

- Viz Media is a joint venture of Shueisha and Shogakukan (two parents)
- Kadokawa's corporate structure involves multiple semi-independent subsidiaries
  (Enterbrain, MediaFactory, ASCII Media Works) that bookstores sometimes shelve
  independently
- Publisher mergers and acquisitions create historical relationships that don't
  fit a simple hierarchy

**Consequences:** The relationship type is currently a free-text field
(`DEFAULT 'is owned by'`). This will likely become an enum once the full
taxonomy of relationships is understood after migration. A `filing_parent` FK or
`shelving_group` on the publisher table may be added later to capture "which
publisher name do bookstores actually file this under."

---

## 9. Language as a simple code, territory on the publisher

**Decision:** Releases carry a `language` column (ISO 639-1 code: `ja`, `en`,
`ko`, etc.). Country/market/territory is a property of the publisher, not the
release.

**Alternatives considered:**

- POSIX locale codes (e.g. `en_US`, `ja_JP`) on releases. Rejected because the
  country component conflates language with market, and the same English release
  serves the US, UK, and Canadian markets.
- IETF language tags with region (e.g. `zh-tw`, `zh-cn`). Retained in the
  language enum only for Chinese, where the tag encodes a genuine script
  distinction (traditional vs. simplified) rather than a market distinction.

**Rationale:** The question "which language is this release in?" and the
question "which market is this release for?" have different answers that come
from different places. Language is an inherent property of the text. Market is a
property of the publisher and its distribution agreements.

---

## 10. Katakana for name readings, conforming to bibliographic standards

**Decision:** The `名前カナ` field stores creator name readings in katakana, not
hiragana.

**Alternatives considered:**

- Hiragana (the Airtable convention used by the owner). Rejected in favor of
  conforming to Japanese bibliographic database standards.

**Rationale:** NDL (National Diet Library), JPRO, and openBD all use katakana
for name reading fields. Since the database will eventually interoperate with
these sources for automated metadata enrichment, conforming now avoids a
conversion step on every data exchange. Existing hiragana readings will be
converted to katakana during migration using PostgreSQL's `translate()`
function. The gojūon sort order is identical for both scripts.

---

## 11. Content ratings as free text, not an enum

**Decision:** Content ratings are stored as `text` on the release and doujinshi
tables, not as an enum.

**Rationale:** There is no unified content rating system for manga. Japanese
publishers self-regulate through demographic targeting (magazine system) and
retail practices (shrinkwrap). American publishers use an informal but
inconsistent system (All Ages / Teen / Older Teen / Mature) that varies by
publisher. Doujinshi markets use their own system (All ages / R-15 / R-18). An
enum would either be too restrictive or too large, and new values would require
schema migrations.

---

## 12. Two barcodes on Japanese releases

**Decision:** Japanese releases store both `ean` (the ISBN-13) and `書籍jan`
(the shoseki JAN code) as separate text columns with regex CHECK constraints.

**Rationale:** Japanese books carry two barcodes. The top barcode is the
standard ISBN/EAN-13. The bottom barcode is the 書籍JANコード, starting with 192
(books) or 491 (periodicals), encoding the C-code (audience/format/subject
classification) and the pre-tax list price. The shoseki JAN provides structured
metadata for free if scanned: the C-code's format digit determines whether
something is shelved as comic or book, and the price field gives the pre-tax
amount.

---

## 13. Amazon URLs over ASINs

**Decision:** Store the canonical Amazon URL on releases rather than a separate
ASIN column.

**Rationale:** For physical books, the ASIN is just the ISBN-10 (redundant with
the EAN). For digital-only products without ISBNs, the ASIN is embedded in the
Amazon URL (`amazon.co.jp/dp/B0XXXXXXXX`) and can be extracted with a regex if
needed. A separate ASIN column adds no information that isn't already in the URL
or ISBN.
```

There you go — two documents.

The **CLAUDE.md** is focused on practical "how to work on this project"
information: conventions, tooling, validation workflow, and constraints that an
agent needs to write correct SQL or Python for this codebase. It's the kind of
thing Claude Code will reference when generating or modifying code.

The **ADR** captures the 13 major design decisions we worked through, each with
the decision, rationale, alternatives considered, and consequences. It's
structured so that someone (or an agent) encountering the schema for the first
time can understand not just _what_ the design is, but _why_ — which is critical
for making good decisions about future changes.

One thing to note: the ADR reflects the schema as of your latest draft. As you
continue iterating (adding `series_creator`, figuring out whether
`physical_volume_details` earns its keep, etc.), you should update the ADR. The
open questions are flagged as such.

## Prompt:

3/8/2026, 5:39:09 PM

Does Anthropic have any recommendations of which of Claude on the web, Claude
Code in the terminal (outside devcontainers), Claude Code in the terminal
(inside devcontainers), or the Claude Code VS Code add-on is going to have the
most pleasant DX for most people?

## Response:

3/8/2026, 5:39:33 PM

```plaintext
Web Search: Anthropic Claude Code recommended setup terminal vs vscode devcontainer 2025
```

> **Using Claude Code Safely with Dev Containers | by Masato Naka | Medium**
> [medium.com](https://nakamasato.medium.com/using-claude-code-safely-with-dev-containers-b46b8fedbca9)
>
> **Setting Up Claude Code in VS Code Devcontainers (Docker)**
> [medium.com](https://medium.com/@michael.hannecke/setting-up-claude-code-in-vs-code-devcontainers-docker-b6f06a04a887)
>
> **Development containers - Claude Code Docs**
> [claude.com](https://code.claude.com/docs/en/devcontainer)
>
> **Claude Code in Devcontainers · Mitja Martini**
> [mitjamartini.com](https://mitjamartini.com/posts/claude-code-in-devcontainer/)
>
> **Using Containers for Claude Code Development Environments: Dev Container and
> Container Use**
> [zenn.dev](https://zenn.dev/tomioka/articles/77076660064cdc?locale=en)
>
> **Running Claude Code Safely in Devcontainers - Jökull Sólberg**
> [solberg.is](https://www.solberg.is/claude-devcontainer)
>
> **Claude Dev vs Claude Code: Which is Better for VS Code Users? - DEV
> Community**
> [dev.to](https://dev.to/mechcloud_academy/claude-dev-vs-claude-code-which-is-better-for-vs-code-users-6el)
>
> **GitHub - centminmod/claude-code-devcontainers · GitHub**
> [github.com](https://github.com/centminmod/claude-code-devcontainers)
>
> **Claude Code VS Code Extension: Setup & Integration Guide**
> [claudefa.st](https://claudefa.st/blog/tools/extensions/claude-code-vscode)
>
> **GitHub - anthropics/devcontainer-features: Anthropic Dev Container Features,
> including Claude Code CLI · GitHub**
> [github.com](https://github.com/anthropics/devcontainer-features)

Anthropic doesn't publish a "recommended setup" that ranks the options against
each other. The different modes exist because they serve different workflows.
Here's the practical breakdown:

**Claude Code in the terminal (no devcontainer)** is the simplest setup and what
most people start with. You install it globally, run `claude` in your project
directory, and it reads/writes files, runs shell commands, and sees your
CLAUDE.md. For your project — writing DDL, Python scripts, and working with a
local Docker Postgres container — this is probably the path of least resistance.
It has full access to your filesystem and tools, which is both its strength (it
can run `docker exec`, `uv add`, `sqlfluff format`, etc.) and its risk (it can
touch things outside your project).

**Claude Code in a devcontainer** is the recommended approach when you want
isolation. Anthropic's reference devcontainer restricts outbound connections to
whitelisted domains and isolates file access to your workspace. The main
advantage is that you can safely run `claude --dangerously-skip-permissions` for
unattended operation. The tradeoff: IDE integration features don't work out of
the box in this setup, meaning you lose easy access to IDE diagnostics, open
files, and selected line ranges. For your use case, the devcontainer would also
need to include or connect to your Postgres test container, adding
Docker-in-Docker complexity.

**The Claude Code VS Code extension** gives you the Claude Code terminal
experience embedded in a VS Code sidebar with inline diffs and accept/reject
buttons. If you were using VS Code, this would be the most integrated
experience. But you're using Neovim with LazyVim, so this isn't relevant to you.

**Claude on the web (this conversation)** is best for what we've been doing —
long, exploratory design conversations where you're thinking through tradeoffs,
asking questions, and iterating on decisions before committing to code. Claude
Code is better at "write this function" and "fix this file"; the web interface
is better at "help me think through this schema design."

**For your specific workflow,** I'd suggest: keep using the web interface for
design conversations and schema review (like this one), and use Claude Code in
the terminal (no devcontainer) for the implementation work — writing migration
scripts, generating boilerplate, fixing SQL errors, and building the Python
extraction pipeline. The devcontainer adds complexity you don't need for a
personal project on a trusted codebase. Point Claude Code at your CLAUDE.md and
ADR, and it'll have enough context to be useful for the mechanical work.

## Prompt:

3/8/2026, 5:54:32 PM

what's the most popular Markdown formatter for CLI, NeoVim, and VS Code use?

## Response:

3/8/2026, 5:54:46 PM

```plaintext
Web Search: markdown formatter CLI prettier mdformat conform.nvim 2025
```

> **GitHub - stevearc/conform.nvim: Lightweight yet powerful formatter plugin
> for Neovim · GitHub** [github.com](https://github.com/stevearc/conform.nvim)
>
> **Editing Markdown in a Neovim environment**
> [qmacro.org](https://qmacro.org/blog/posts/2025/06/03/editing-markdown-in-a-neovim-environment/)
>
> **Formatter for markdown - Neovim - Neovim Discourse**
> [discourse.group](https://neovim.discourse.group/t/formatter-for-markdown/2960)
>
> **GitHub - hukkin/mdformat: CommonMark compliant Markdown formatter · GitHub**
> [github.com](https://github.com/hukkin/mdformat)
>
> **<https://github.com/stevearc/conform.nvim> | Ecosyste.ms: Awesome**
> [ecosyste.ms](https://awesome.ecosyste.ms/projects/github.com/stevearc/conform.nvim)
>
> **conform.nvim/doc/formatter_options.md at master · stevearc/conform.nvim**
> [github.com](https://github.com/stevearc/conform.nvim/blob/master/doc/formatter_options.md)
>
> **How to Use Prettier to Format Quarto Documents – VM’s Numbers Station**
> [neocities.org](https://vm70.neocities.org/posts/2024-04-11-quarto-prettier/)
>
> **Neovim formatter with conform.nvim | Duy NG**
> [tduyng.com](https://tduyng.com/blog/neovim-formatter-conform/)
>
> **Markdown | LazyVim**
> [lazyvim.org](http://www.lazyvim.org/extras/lang/markdown)
>
> **stevearc/conform.nvim: Lightweight yet powerful formatter plugin for
> Neovim**
> [neovimcraft.com](https://neovimcraft.com/plugin/stevearc/conform.nvim/)

**Prettier** is the dominant choice. It works everywhere you need it: CLI
(`npx prettier`), Neovim (via conform.nvim), and VS Code (native extension).
LazyVim's built-in Markdown extra already configures conform to use prettier as
the primary Markdown formatter, so if you enable that extra, it should just work
in your editor.

Since you're using `uv` and might not want a Node.js dependency in your project,
**mdformat** is the Python-native alternative — it's an opinionated
CommonMark-compliant formatter that installs via pip with no Node.js
requirement. It's less popular than prettier but has fewer dependencies and is
arguably more correct with Markdown edge cases. conform.nvim supports it out of
the box.

For your setup, I'd just go with prettier since LazyVim already expects it.
Install it globally (`npm install -g prettier`) and you're done — your existing
conform.nvim setup will pick it up for Markdown files alongside your sqlfluff
configuration for SQL.

## Prompt:

3/8/2026, 6:00:51 PM

> File:

I've made some tweaks to the ADR to reflect decisions I've made while editing
the schema. Tell me what you think.

## Response:

3/8/2026, 6:01:10 PM

This is excellent. The new ADRs (3, 14, 15) are well-reasoned and the revisions
to the existing ones are clean.

**ADR 3 (format-specific details on releases)** is the right evolution — you've
correctly identified that format is a publication property, not a content
property. Moving the detail tables from volume to release resolves the
awkwardness of the empty shell tables and makes the model conceptually cleaner.

**ADR 14 (magazines as series)** is a smart unification that I should have
suggested earlier. The `volume_number` change to `text` is the right call for
magazine numbering — and honestly, it might also save you from edge cases with
regular volume numbering (volumes numbered "上" and "下" for two-part works, or
the occasional volume with no number at all). Worth checking whether this change
propagates cleanly through your
`UNIQUE (series_id, edition_type, volume_number)` constraint, since text
comparison semantics are different from numeric (e.g., `'2' > '10'`
lexicographically).

**ADR 15 (series_publisher join table)** is the correct generalization. The
Airtable design with separate JP/US publisher columns was a common
denormalization trap, and the join table with territory arrays handles the
real-world complexity well.

**One thing I noticed is missing:** ADR 14 mentions `magazine_details` linked
from the series for static magazine metadata (demographic, schedule), but I
don't see a corresponding ADR for how series differentiate between "this is a
manga series" and "this is a magazine." Is there a `series_type` discriminator,
or is the presence of a `magazine_details` record the implicit marker? If you're
relying on the existence of the detail record, that's fine, but it might be
worth a brief ADR entry since it affects how you query for "all magazines I
track" vs. "all manga series I track."

Also, now that `volume_number` is `text`, you'll want to think about sort order
for display. `ORDER BY volume_number` on a text column will give you
lexicographic ordering (`1, 10, 11, 2, 3...`). You'll likely want a helper
function or a separate `sort_key` column for natural ordering. Not urgent — this
is a view-layer concern — but worth noting in the ADR or as a TODO.

## Prompt:

3/8/2026, 6:08:32 PM

postgres has support for "natural" collations ("1", "2", "3", ... "10", "11",
..., "20", ... "100") for sorting text columns, right?

## Response:

3/8/2026, 6:08:46 PM

```plaintext
Web Search: PostgreSQL natural sort order text numbers COLLATE 2024 2025
```

> **Collations and string sort order in PostgreSQL - Redrock Postgres**
> [rockdata.net](https://www.rockdata.net/blog/collations-and-sort-order/)
>
> **Master natural sorting in Postgres with custom collations**
> [testdouble.com](https://testdouble.com/insights/natural-sorting-postgres-collation)
>
> **PostgreSQL: Documentation: 18: 23.2. Collation Support**
> [postgresql.org](https://www.postgresql.org/docs/current/collation.html)
>
> **PostgreSQL: Documentation: 17: 23.2. Collation Support**
> [postgresql.org](https://www.postgresql.org/docs/17/collation.html)
>
> **Humanized or natural number sorting of mixed word-and-number
> strings_mssql_Postgredaxiang-PostgreSQL**
> [csdn.net](https://devpress.csdn.net/postgresql/6304d0957e6682346619cc30.html)
>
> **PostgreSQL: Documentation: devel: 23.2. Collation Support**
> [postgresql.org](https://www.postgresql.org/docs/devel/collation.html)
>
> **Default Sort Order in Db2, SQL Server, Oracle & Postgres 17 | Ardent
> Performance Computing**
> [ardentperf.com](https://ardentperf.com/2024/05/22/default-sort-order-in-db2-sql-server-oracle-postgres-17/)
>
> **PostgreSQL: Documentation: 10: 23.2. Collation Support**
> [postgresql.org](https://www.postgresql.org/docs/10/collation.html)
>
> **Postgres sort numeric on text varchar column**
> [venusafe.com](https://venusafe.com/blog/postgres-sort-numeric-on-text-varchar-column)
>
> **Understanding Collations in PostgreSQL | by Adarsh Rajesh | Medium**
> [medium.com](https://medium.com/@adarsh2801/understanding-collations-in-postgresql-648e4fa333e1)

Not as a built-in collation, but yes — via ICU. You can create a custom
collation with the `colNumeric=yes` option, which sorts sequences of digits by
their numeric value, so that A-21 sorts before A-123:

```sql
CREATE COLLATION natural_sort (provider = icu, locale = 'en@colNumeric=yes');
```

Then use it per-query:

```sql
ORDER BY volume_number COLLATE natural_sort
```

Or define it on the column itself so it's the default for that column
everywhere:

```sql
volume_number text COLLATE natural_sort
```

That will give you `1, 2, 3, 10, 11, 20, 100` ordering on text. It also handles
your magazine numbering case — `25.10` will sort after `25.9` rather than after
`25.1`.

Since your Supabase Postgres is running in Docker, just verify that the
container has ICU support
(`SELECT * FROM pg_collation WHERE collprovider = 'i' LIMIT 1;`). The official
Postgres Docker images include ICU by default, so it should be there.

## Prompt:

3/8/2026, 6:31:15 PM

in terms of sizing, most doujinshi (including copybon) are printed at print
shops and are therefore the same size. Is that a standard A5 / B4 size?

## Response:

3/8/2026, 6:31:32 PM

```plaintext
Web Search: doujinshi standard size B5 A5 print dimensions Japan
```

> **A Confused Artists Guide to Sizing Manga Pages by AoiNicuil - Make better
> art | CLIP STUDIO TIPS**
> [clip-studio.com](https://tips.clip-studio.com/en-us/articles/8264)
>
> **Doujinshi Printing: Specs, Costs, and Mistakes to Avoid - MangaMakerLab**
> [mangamakerlab.com](https://mangamakerlab.com/doujinshi-printing-guide/)
>
> **Doujinshi Printing: How To Print Your Doujinshi**
> [chinaprinting4u.com](https://www.chinaprinting4u.com/blog/doujinshi-printing-how-to-print-your-doujinshi)
>
> **Passion // the Doujinshi (Dojinshi) Fanlisting // Doujinshi**
> [michiru.org](https://michiru.org/passion/doujinshi.php)
>
> **Manga Tutorial for Beginners 07 Considerations when setting up the canvas. |
> MediBang Paint - the free digital painting and manga creation software**
> [medibangpaint.com](https://medibangpaint.com/en/use/2021/11/mangatutorialforbeginners07/)
>
> **I would like to make doujinshi manuscripts in B5 size, but the dragonfly
> will go outside - CLIP STUDIO ASK**
> [clip-studio.com](https://ask.clip-studio.com/en-us/detail?id=16830)
>
> **Doujinshi - Fanlore** [fanlore.org](https://fanlore.org/wiki/Doujinshi)
>
> **Doujinshi: How to make a fancomic and not die by GYRHS on DeviantArt**
> [deviantart.com](https://www.deviantart.com/gyrhs/journal/Doujinshi-How-to-make-a-fancomic-and-not-die-562318015)
>
> **[For Beginners] Let's make a Fanzine using only MediBang Paint! | MediBang
> Paint - the free digital painting and manga creation software**
> [medibangpaint.com](https://medibangpaint.com/en/use/2021/07/how-to-make-a-doujinshi-using-only-medibang-paint/)
>
> **I would like to create an A5 size doujinshi manuscript with Crysta PRO.
> Which is correct? - CLIP STUDIO ASK**
> [clip-studio.com](https://ask.clip-studio.com/en-us/detail?id=80718)

Most doujinshi are printed in either B5 (176 × 250 mm) or A5 (148 × 210 mm). B5
is the standard size for manga doujinshi, giving panels enough breathing room.
A5 is smaller and cheaper to print, often used for text-heavy works or light
novels.

To be more precise: the standard doujinshi size is Japanese B5 (roughly 7 x 10
inches), and anthologies are typically A5 (roughly 6 x 8 inches). Note that
Japanese B5 (182 × 257 mm) is slightly different from ISO B5 (176 × 250 mm) —
Japan uses the JIS B series, which is based on a different mathematical basis
than the ISO B series. The difference is small but real.

Copybon are the wild card — they're self-printed and usually bound with staples,
made from lower-quality materials, so they can be basically any size, though
most people printing at convenience store copiers end up with A4 or B5 because
those are the standard paper sizes in Japanese copier trays.

So for your schema, if you're tracking doujinshi dimensions, the realistic set
of values is: JIS B5 (most common), A5 (anthologies and text-heavy works), A4
(occasional), and "weird" (copybon).

## Prompt:

3/8/2026, 6:34:55 PM

do VizBig omnibus release dimensions correspond to any standard size?

## Response:

3/8/2026, 6:35:08 PM

```plaintext
Web Search: VizBig omnibus manga dimensions size inches
```

> **Viz Goes Super-Size**
> [comicsalliance.com](https://comicsalliance.com/viz-goes-super-size/)
>
> **Dragon Ball Z VizBig Manga Dissection/Review • Kanzenshuu**
> [kanzenshuu.com](https://www.kanzenshuu.com/forum/viewtopic.php?t=15105)
>
> **Vagabond (VIZBIG Edition), Vol. 1: Inoue, Takehiko: 9781421520544:
> Amazon.com: Books**
> [amazon.com](https://www.amazon.com/Vagabond-Vol-VIZBIG-Takehiko-Inoue/dp/1421520540)
>
> **What do you guys think about the different sizes of Manga? [1/2] - Forum -
> Anime News Network**
> [animenewsnetwork.com](https://www.animenewsnetwork.com/bbs/phpBB2/viewtopic.php?t=1665270)
>
> **VIZ to launch new imprint with larger-format manga omnibus editions |
> SFScope**
> [sfscope.com](https://www.sfscope.com/2008/01/viz-to-launch-new-imprint-with-larger-format-manga-omnibus-editions/)
>
> **Vagabond Vizbig Editions Review – What Makes This Edition Unique?**
> [animecollective.com](https://animecollective.com/vagabond-vizbig-editions-review/)
>
> **VIZ Media Brings New Perspective To Manga Arena With Debut Of VIZBIG Edition
> Imprint | ComiPress**
> [comipress.com](https://www.comipress.com/press-release/2008/01/03/3068)
>
> **VIZ Gets BIG | License Global**
> [licenseglobal.com](https://www.licenseglobal.com/licensing-resources/viz-gets-big)
>
> **Vagabond (VIZBIG Edition), Vol. 1 by Takehiko Inoue, Paperback | Barnes &
> Noble®**
> [barnesandnoble.com](https://www.barnesandnoble.com/w/vagabond-takehiko-inoue/1136800995)
>
> **Viz Announces More Omnibus Editions as 3-in-1, Not Vizbig – Comics Worth
> Reading**
> [comicsworthreading.com](https://comicsworthreading.com/2011/04/23/viz-announces-more-omnibus-editions-as-3-in-1-not-vizbig/)

No, VizBig dimensions don't correspond to any standard paper size. They're 5¾ ×
8⅝ inches (approximately 146 × 219 mm), which falls between A5 (148 × 210 mm)
and B5 (176 × 250 mm) — close to A5 in width but taller. Standard US manga
tankoubon are roughly 5 × 7½ inches (127 × 190 mm), which is also a non-standard
size that doesn't correspond to any ISO or JIS paper format.

American manga publishing in general doesn't follow standard paper sizes. Each
publisher has their own trim sizes that are chosen for shelf presence and cost
optimization rather than conformance to ISO/JIS standards. So if you're tracking
physical dimensions on releases, you're better off storing raw width and height
in millimeters rather than trying to map to named paper sizes.

## Prompt:

3/8/2026, 6:38:40 PM

well, I don't really care about the precise dimensions when thinking about
shelving or boxing manga, so I think I'm going to go with "standard Viz trim",
"VizBig", "Yen trim" (which is almost but not quite standard Japanese tankoubon
size) and "Seven Seas trim", and then deal with the wacky French bandes
dessinees sizes later. but this conversation has taught me that I need to make
this a lookup table and not a type. To reiterate: I really don't care about
dimensions for particular releases, and I have a tough time wrapping my head
around dimensions as numbers. So capturing these as descriptive categories
rather than numbers works better fo rme

## Response:

3/8/2026, 6:38:46 PM

That makes total sense — you're modeling "which shelf does this go on" and "will
this fit in the box with the others," not running a print shop. A lookup table
with descriptive names is exactly right for that.

```sql
CREATE TABLE trim_sizes (
    name text PRIMARY KEY,
    notes text
);
```

Seed it with what you need now and add to it as you encounter new formats. The
notes column is where you can jot down the actual dimensions for reference
without having to think in millimeters when you're sorting volumes into boxes.

## Prompt:

3/8/2026, 6:48:18 PM

clarification: is it "copyban" (コピ版) or "copybon" (コピ本)? I've never seen
it in Japanese and don't know which is right

## Response:

3/8/2026, 6:48:29 PM

```plaintext
Web Search: コピー本 コピ本 doujinshi copybon meaning
```

> **Copybooks**
> [en-academic.com](https://en-academic.com/dic.nsf/enwiki/11578043)
>
> **Copybook (comics) - Wikipedia**
> [wikipedia.org](<https://en.wikipedia.org/wiki/Copybook_(comics)>)
>
> **コピ-本(白ﾌﾁあり) | 同人誌印刷ペンタロー**
> [pentaro.jp](https://pentaro.jp/products/doujinshi/nakacopy/)
>
> **doujinshi**
> [en-academic.com](https://wiktionary.en-academic.com/178851/doujinshi)
>
> **A website that allows you to calculate detailed commentary & expenses of
> doujinshi / copy book print on copier - GIGAZINE**
> [gigazine.net](https://gigazine.net/gsc_news/en/20160812-doujinshi-print/)
>
> **Doujinshi - Fanlore** [fanlore.org](https://fanlore.org/wiki/Doujinshi)
>
> **コピー - Wiktionary, the free dictionary**
> [wiktionary.org](https://en.wiktionary.org/wiki/%E3%82%B3%E3%83%94%E3%83%BC)
>
> *_(USED) Doujinshi - Gegege no Kitarou / Kitaro's Father x Mizuki (幕間
> *コピー本) / ハコブネコ | Buy from Otaku Republic - The largest Doujinshi
> online store.*_
> [otakurepublic.com](https://otakurepublic.com/product/product_page_8024513.html)
>
> **Entry Details for コピー [kopii] - Tanoshii Japanese**
> [tanoshiijapanese.com](https://www.tanoshiijapanese.com/dictionary/entry_details.cfm?entry_id=4712)
>
> **Engoo**
> [engoo.jp](https://engoo.jp/app/words/word/copy/zga0ELstQmCjlQAAAExPUA)

It's **copybon** (コピー本). A dōjinshi copybook or copybon (コピー本) is a
self-published and self-made work by fans or original fiction published using a
copy machine.

The 本 is _hon/bon_ — book. So コピー本 is literally "copy-book." You had it
right in the edition_type enum with `'copyban'` but the romanization should be
`'copybon'`. Fix the typo in your enum.

## Prompt:

3/8/2026, 7:22:22 PM

> File:

> File:

here's the updated ADR and schema. Tell me what you think.

## Response:

3/8/2026, 7:22:53 PM

This is really good. The schema is clean, the ADR is comprehensive and
well-maintained, and the new additions (ADRs 16-18, the detail tables, the
lookup tables) are all well-reasoned. A few things I noticed:

**The schema runs clean against Postgres, right?** Just want to confirm you've
been validating with the docker container, because I don't see any obvious
reference errors this time.

**`doujinshi` was removed from the `edition_type` enum**, which is correct since
doujinshi are their own entity now. Good catch.

**`read_status` on `volumes` is interesting.** You're tracking whether you've
read something at the volume level, not the item level. That makes sense — you
read the content, not a specific physical copy. But worth noting that if you own
both the Japanese physical and English digital of the same volume, you might
have read one but not the other. If that's a scenario you care about,
`read_status` might belong on `items` instead. If "I've read this content in
some form" is what you're tracking, then `volumes` is the right place.

**`volume_story` and `volume_creator` are missing `NOT NULL` on their FK
columns.** Both tables have FK columns that should never be null — a join table
row with a null FK is meaningless.

**`volume_titles` uses `PRIMARY KEY (volume_id, title_language)` which limits
you to one title per language per volume.** Your TODO comment acknowledges the
question. For volumes this is probably fine — unlike series, which can have
official and scanlation titles in the same language, a volume typically has
exactly one title per language.

**`story_titles.story_id` is nullable** — it's missing `NOT NULL`. A title
without a story is meaningless.

**`purchases` has a generated column opportunity:** You mentioned wanting to
calculate the effective exchange rate. Now would be the time to add it:

```sql
effective_rate numeric(8, 4) GENERATED ALWAYS AS (
    CASE
        WHEN total_jpy > 0 AND total_usd > 0
            THEN total_usd / total_jpy
        ELSE NULL
    END
) STORED
```

**One structural observation:** Your `physical_release_details` has `trim_size`
but your `physical_item_details` doesn't. That's correct — trim size is a
property of the release (all copies of a given release are the same size), not
of a specific item. Just confirming you thought this through, which clearly you
have.

**The ADR is thorough and well-organized.** ADR 16 (magazine vs. manga
distinguished by detail record) and ADR 18 (physical/digital item storage) are
particularly well-written — they clearly explain the decision, the alternatives,
and the consequences. The cross-references to section numbers throughout both
the ADR and the schema comments are a nice touch that will make this much easier
for Claude Code (or future you) to navigate.

Overall this is ready to move to the migration phase. The schema is solid enough
to start loading data. You'll discover edge cases during migration that require
tweaks, but the structural foundations are sound. Want to start on the Python
extraction scripts next time?

## Prompt:

3/8/2026, 7:30:20 PM

Yes, I have added to CLAUDE.md to load the schema whenever it's changed (and
it's coming up clean). Also, if you look at the actual read statuses, you'll see
that it covers _how_ I've read the manga – via the official translation, via
scanlation, or actually in Japanese. I think that's covered.

## Response:

3/8/2026, 7:30:26 PM

You're right — I missed the semantics of the enum values. `read in scanlation`,
`read licensed`, and `read in Japanese` aren't "which copy did I read" but "in
what form did I engage with this content." That's squarely a volume-level
concern and it's in the right place.

Good night. When you're ready to start on the Python extraction, bring your
Airtable credentials and we'll build the pipeline.

## Prompt:

3/8/2026, 7:33:17 PM

Is there any background reading on writing database migration scripts in Python?
Will the migration scripts be using Pandas? If so, is there good documentation I
can read to get up to speed?

## Response:

3/8/2026, 7:33:39 PM

For your specific migration, you probably won't need pandas at all. The pipeline
is: pull JSON from the Airtable API → transform the Python dicts in memory →
insert into Postgres. Pandas is great when you need to do columnar
transformations, aggregations, or joins on tabular data before loading it, but
your transformations are mostly structural (resolving Airtable record IDs to
Postgres FKs, splitting single records into multiple tables, converting hiragana
to katakana) rather than analytical. Python's built-in dicts and lists handle
that fine, and `psycopg2` (or `psycopg` v3) handles the database inserts.

The tools you'll actually be using and should read up on:

**pyairtable** — the Airtable API client. The docs at
[pyairtable.readthedocs.io](https://pyairtable.readthedocs.io) are solid. Focus
on the `Api`, `Base`, and `Table` classes, the `table.all()` method for fetching
records, and the metadata API (`base.schema()`) for introspecting field types.
The pagination and rate limiting are handled for you.

**psycopg2** (or psycopg v3) — the Postgres driver. The
[psycopg2 docs](https://www.psycopg.org/docs/) are the reference. The key things
to understand are `connect()`, cursors, `execute()` with parameterized queries
(never string interpolation for SQL — always `%s` placeholders), `executemany()`
for batch inserts, and transaction management with `conn.commit()` /
`conn.rollback()`. If you want to use the newer psycopg v3, the docs are at
[psycopg.org/psycopg3/docs/](https://www.psycopg.org/psycopg3/docs/) — the API
is similar but more Pythonic.

**asyncio + aiohttp** — for the parallel attachment downloads. The
[aiohttp docs](https://docs.aiohttp.org) cover the client session API. The
pattern you'll use is: create a `ClientSession`, build a list of download
coroutines, run them with `asyncio.gather()` with a semaphore to limit
concurrency (10-20 simultaneous downloads is reasonable without hammering
Airtable's CDN).

For general Python background, since you said you're looking to grow stronger
there, the things that will matter most for this project are: dict and list
comprehensions (you'll use these constantly for transforming API responses), the
`json` module (for serializing/deserializing the intermediate dump), `os` and
`pathlib` for file handling during attachment downloads, and basic exception
handling with try/except for resilient API calls.

You don't need to read a book on database migrations in Python — the concept is
simpler than the enterprise ETL tooling world makes it seem. Your migration
script is fundamentally: read all the data from source, build a mapping from old
IDs to new IDs, insert into the target schema in dependency order (publishers
before imprints before releases, etc.), and resolve foreign keys using the ID
map. We'll build it step by step.

## Prompt:

3/8/2026, 8:07:48 PM

> File:

> File:

> File:

OK, one last batch of changes. I believe that with this, everything from the
Airtable schema has been handled in the new schema. Do a complete review of the
schema, the ADR, and CLAUDE.md.

## Response:

3/8/2026, 8:08:28 PM

This is excellent work. The schema is mature, the ADR is comprehensive, and the
CLAUDE.md is a genuinely useful reference document. Let me do a thorough pass.

**Schema**

The DDL is clean and well-organized. The new additions — `series_scanlations`,
`purchase_status`, `shipping_methods`, the generated `effective_rate` column,
`cover_image_path` on doujinshi, `homepage_url` on publishers/stores,
`imprint_name` on imprints — are all good additions that fill gaps from the
Airtable schema.

Issues I found:

`series_scanlations` has a composite FK referencing
`series_titles (series_id, title_language, title)`. This is structurally correct
but means you can't create a scanlation record until the corresponding
series_titles row exists. That's probably the behavior you want (scanlation
titles should be registered as series titles first), but it also means that if a
scanlation uses a title that isn't in series_titles yet, your insert order
matters — you need to insert the title as a non-official series_title first,
then create the scanlation. Worth adding a comment in the DDL noting that
dependency.

`volume_titles.volume_id` and `volume_titles.title_language` are both nullable —
they're in the PRIMARY KEY but lack explicit `NOT NULL`. Postgres enforces NOT
NULL on PK columns implicitly, so this isn't a bug, but it's inconsistent with
your style elsewhere where FK columns have explicit `NOT NULL`. Adding it would
make the intent clearer.

`purchases.shipping_method` is `text` with a FK to `shipping_methods`, but it's
nullable. That's fine for purchases where shipping doesn't apply (in-person),
but you already have `'purchased in person'` in the lookup table, so you could
make it `NOT NULL DEFAULT 'purchased in person'` instead. A matter of taste —
nullable is also reasonable if you just don't know yet.

The `namae_romaji` CHECK constraint (`'^[A-Za-z0-9 ]+$'`) will reject romaji
names with hyphens, apostrophes, or macrons. Names like `Ōkubo` (with a macron),
`Natsuki Takaya` (fine), but also `Oh!great` (a real mangaka pen name) would
fail. Your comment "time will tell if this is overly restrictive" is apt — you
may want to loosen this to `'^[A-Za-z0-9 .!?''-]+$'` or just drop the CHECK and
rely on application-level validation.

Everything else in the schema is solid. The dependency ordering is correct, all
FKs resolve, the trigger pattern is consistent, and the join tables all have
appropriate constraints.

**ADR**

The 19 entries are well-written, consistent in structure, and cover every major
design decision. The cross-references between entries (§ notation) are useful
and used correctly throughout.

ADR 19 (scanlation tracking) is a good addition. The distinction between
`title_language` and `scanlation_language` is a subtle but important point that
would be easy to get wrong, and you've explained it clearly.

One gap: there's no ADR for the `purchase_status` type. This is a separate
lifecycle from `item_status` — purchases track order fulfillment (cart → placed
→ shipped → arrived → shelved) while items track collection management (want →
ordered → purchased → shelved). The distinction is worth documenting because
someone reading the schema might wonder why there are two overlapping status
enums with some shared values like 'shelved'.

Another small gap: ADR 3 mentions `digital_release_details` containing "storage
location (nas, iPad, online-only), storefront URLs" but the actual
implementation puts storage on `digital_item_details` and storefronts on
`digital_release_details`. The ADR text should be updated to reflect this —
storage location moved to the item level per ADR 18.

**CLAUDE.md**

This is a strong reference document. The TODO about verifying ICU support in the
Supabase Docker image is a good call — don't forget about it.

One addition I'd suggest: add a section on the migration pipeline and the Python
libraries that will be used, since you're about to start that work:

```markdown
## Migration tooling

- **pyairtable** — Airtable API client for extracting records and schema
- **psycopg2** (or psycopg v3) — Postgres driver for loading data
- **aiohttp** — async HTTP client for parallel attachment downloads
- **dlt** — optional, for initial staging load if needed

The migration pipeline is: extract via Airtable API → transform Python dicts in
memory → insert into Postgres in dependency order. Pandas is not used. Airtable
attachment URLs expire after ~2 hours, so attachment downloads must be
parallelized and completed within the same pipeline run as the data extraction.
```

The FK convention note is good — "Every FK should have an explicit
`ON DELETE RESTRICT`." Scanning the schema, this is consistently applied
everywhere, which is great.

One last thing: the file structure section lists `manga.sql` but the DDL
validation section also references `manga.sql`. Confirm that's the actual
filename (earlier in our conversation it was `schema.sql` and `sql/schema.sql`).
Consistency here matters since Claude Code will be looking for the file.

Overall, this is ready for migration. The schema handles everything in the
Airtable database, the design decisions are documented, and the working
conventions are clear. Nice work.

---

Powered by [Claude Exporter](https://www.ai-chat-exporter.net)
