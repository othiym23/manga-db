# ADR-001: Manga Database Schema Design

**Status:** Accepted (in progress) **Date:** 2026-03-08 **Context:** Migrating a
personal manga collection database from Airtable to self-hosted
Supabase/PostgreSQL.

**Amended 2026-12-05** by the OpenSpec change `adopt-ncr2018-collection-model`
(§1, §2, §3, §6, §7, §9, §12, §14, §15 and the new §21). Each amended section
keeps its original decision and adds an **Amended** paragraph; where they
differ, the amendment governs. The change renamed the tables this ADR names:
`series` is now 著作, `volumes` 巻, `releases` 体現形, `items` 個別資料,
`creators` 個人, `publishers` 出版社, `imprints` シリーズ, `release_covers`
書影, `stores` 小売店 and `purchases` 購入 (NCR2018 terms; ADR-004). The other
tables keep their names, with their foreign keys re-pointed.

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

**Amended 2026-12-05 (`adopt-ncr2018-collection-model`):** the hierarchy follows
NCR2018's Group 1 entities (§0.3.1) and gains the level rejected above.

The chain is now **著作 → 表現形 → 巻 → 体現形 → 個別資料**.

The Airtable base holds about 170 English volumes, and a translation is a
different 表現形 (NCR2018 §0.3.1 b), so Series could no longer subsume
Expression. 表現形 records a 著作's language and whether it is the original;
each 表現形 numbers its own 巻, with each edition type (tankōbon, 文庫版, …) a
separate run. "What do I own of this 著作" now joins five tables; views
(`紙単行本`, `purchase_list`, `run_所持`) hide the joins.

**Amended 2026-12-06 (`apply-naming-rule`):** `run_所持` is now
`edition_run_holdings`, with the column 所蔵; 紙単行本 lists only 単行本, and
体現形_冊子 lists every paper release (ADR-008).

**Amended 2026-12-13 (`related-works`, Proposed in ADR-011):** an anthology is
a 著作, not an edition format of 巻; its volumes are 巻 of the anthology
著作 (ADR-011 §2).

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

**Amended 2026-12-05 (`adopt-ncr2018-collection-model`):** a 巻's contents
are 内容細目 entries (DC-NDL 2-29), not `volume_story` rows, which are dropped.
Each entry is a range of a 著作's numbered chapters, a whole 著作 (a one-shot,
or an anthology contribution), or a typed extra (afterword, 描き下ろし, …), in
position order. Overlap between editions is derived from these entries; contents
remain optional, and run counts are the fallback where none are entered. The
`stories` table remains, unlinked from 巻, for chapter-level detail after the
trip.

**Amended 2026-12-13 (`related-works`, Proposed in ADR-011):** anthologies leave
the edition types of 巻 (the `edition_type` value アンソロジー stays, unused).
An anthology 巻's contributions are 内容細目 of an anthology 著作, and the
anthology relates to its parent through `著作間の関連` (ADR-011 §1, §2).

---

## 3. Format-specific detail tables on releases, not volumes

**Decision:** Format-specific attributes live in extension tables keyed on
`release_id`, not `volume_id`:

- `physical_release_details` — page count, dimensions (logical sizes like A5,
  Viz standard trim – see §17), weight
- `digital_release_details` — storefront URLs (BookWalker, Kindle, Kobo).
  Storage location (device, file path) moved to `digital_item_details` at the
  item level per §18.

A `magazine_release_details` table may be added later if magazine releases
develop attributes not covered by the base `releases` table.

**Rationale:** Format is a property of publication, not of abstract content. The
same volume can have both a physical release (with page count, dimensions) and a
digital release (with storefront URLs). Keying on release places these
attributes at the level where they naturally vary.

**Alternatives considered:**

- Separate tables for physical and digital (Airtable model). Rejected because it
  prevents unified series-level queries without UNION.
- Single table with nullable format-specific columns. Rejected on normalization
  grounds — nullable columns for format-specific attributes are a code smell.
- Detail tables keyed on volume. Rejected because format is a property of
  publication — one volume can have both physical and digital releases.

**Amended 2026-12-05 (`adopt-ncr2018-collection-model`):** the detail tables are
keyed on `体現形_id`. 体現形 now records its carrier as キャリア種別 (冊子 or
オンライン資料, NCR2018 §2.16), so `physical_release_details` belongs to a 冊子
体現形 and `digital_release_details` to an オンライン資料 one; that pairing is
not yet enforced by a constraint.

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

**Amended 2026-12-06 (`apply-naming-rule`):** the table is now 同人誌, with
同人誌_関連 and 同人誌_書影, and the column 個別資料.同人誌_id (ADR-008); the
decision is unchanged.

---

## 5. Doujinshi are generally excluded from purchase tracking

**Decision:** Doujinshi items are not linked to the `purchases` table. The
`items.purchase_date` column serves as a lightweight acquisition date for
doujinshi.

**Rationale:** Doujinshi are primarily acquired through cash transactions at
doujinshi markets (Comiket, COMITIA). These transactions don't produce receipts,
don't have order IDs, and the total expenditure is only roughly known. The event
name on the doujinshi record serves as a rough grouping for acquisition context.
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

**Amended 2026-12-05 (`adopt-ncr2018-collection-model`):** this is settled.
Credits are 関連 rows (NCR2018 ch. 44) between a 個人 and exactly one 著作,
表現形 or 体現形, under a 関連指示子 (NCR2018 付録C.2) valid at that level:

- 著作: 著者, 美術制作者, 編纂者;
- 表現形: 訳者, 編者, 挿絵者, レタラー;
- 体現形: 装丁者.

"Who is the mangaka of this series" is a 著作-level credit, so no
`series_creator` table is needed. `volume_creator` is dropped: a 巻's credits
are derived (`巻_関連`) from its 著作, the 著作 in its contents, its 表現形 and
its 体現形. `story_creator` remains, with its role a 著作-level 関連指示子 in
place of the dropped `roles` table.

**Amended 2026-12-13 (`related-works`, Proposed in ADR-011):** 挿絵者 is also
valid on a 体現形, for a light novel's per-volume illustrator, and an
anthology's contributors are `unknown` credits on the 体現形 that prints them
(ADR-011 §3).

---

## 7. Circles and pseudonyms as attributes, not entities

**Superseded 2026-12-11 by ADR-009 §4–§5:** pen names are linked 個人 records
and circles are サークル records with members.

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

**Amended 2026-12-05 (`adopt-ncr2018-collection-model`):** a pseudonym used on
one work is the name as credited: `関連.credited_name` on a credit, and
`doujinshi_creator.credited_name` (formerly `pseudonym`) on a doujinshi.
`個人.pseudonyms` and `個人.circle_names` remain searchable arrays.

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

**Decision:** Releases carry a `release_language` column (from the `language`
enum: `ja`, `en`, `ko`, `rj`, `zh-tw`, `zh-cn`). Country/market/territory is
modeled as a `territory` enum (`jp`, `us`, `ca`, `uk`, `fr`, etc.) used on
`publishers.country`, `stores.country`, and
`series_publisher.licensed_territories[]`.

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

**Amended 2026-12-05 (`adopt-ncr2018-collection-model`):** language moves from
the release to the 表現形: `表現形.language` replaces `release_language`, since
a translation is a different 表現形, not a different release. Territory remains
on 出版社 and 小売店 (`country`); `series_publisher.licensed_territories` is
gone with `series_publisher` (§15).

---

## 10. Katakana for name readings, conforming to bibliographic standards

**Amended 2026-12-11 by ADR-009 §2–§3:** a name reading uses NDL's four
character sets with at least one katakana letter, and the 「姓, 名」 comma form.

**Decision:** The `名前カナ` field stores creator name readings in katakana, not
hiragana.

**Amended 2026-12-06 (`source-glossary-identifiers`):** the column is now
`個人.優先名称の読み`, NCR2018's term (§6.1.5); the decision is unchanged.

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

**Amended 2026-12-05 (`adopt-ncr2018-collection-model`):** `ean` is renamed
`isbn` and holds the ISBN-13 only: normalized on write (ISBN-10 converted),
checked by its check digit, and unique, so a scanned barcode finds at most
one 体現形. `書籍jan` stays on 体現形 as the second barcode. A scanned 192… code
is recognized as the price barcode and rejected with a hint to scan the upper
one.

---

## 13. Amazon URLs over ASINs

**Decision:** Store the canonical Amazon URL on releases rather than a separate
ASIN column.

**Rationale:** For physical books, the ASIN is just the ISBN-10 (redundant with
the EAN). For digital-only products without ISBNs, the ASIN is embedded in the
Amazon URL (`amazon.co.jp/dp/B0XXXXXXXX`) and can be extracted with a regex if
needed. A separate ASIN column adds no information that isn't already in the URL
or ISBN.

---

## 14. Magazines as series

**Decision:** Periodicals (Comic Yuri Hime, Manga Time Kirara, etc.) are modeled
as series. Each issue is a volume with `edition_type = 'magazine'`. The physical
or digital copy is a release + item, following the same hierarchy as any other
publication.

**Amended 2026-12-06 (`apply-naming-rule`):** the `edition_type` value is now
雑誌 (ADR-008); the decision is unchanged.

**Rationale:** A magazine issue is an ordered collection of stories, just like a
tankoubon — it differs only in edition type and in how many series it spans.
Unifying them avoids duplicating the volume → release → item chain and allows
magazine issues to participate in the same purchase tracking and creator
attribution as any other volume.

**Consequences:**

- `volume_number` must be `text`, not `numeric`, to support magazine numbering
  conventions like Kirara's `25.10` (year.month) or academic-style volume/issue
  numbering. Numeric would interpret `25.10` as `25.1`, dropping the trailing
  zero.
- Magazine-specific metadata that is static across a periodical's lifetime
  (demographic, publication schedule) belongs in a `magazine_details` table
  linked from the series, not repeated on each volume.

**Amended 2026-12-05 (`adopt-ncr2018-collection-model`):** a magazine is a
著作, and each issue is a 巻 of `edition_type` `magazine` under the magazine's
表現形, with 内容細目 entries for what it contains. `magazine_details` is keyed
on `著作_id`. Its `demographic` column is dropped: a magazine's audience is a
対象利用者 term assigned to the 著作 (付与), like any other 著作's. 巻次 is
`text` sorted by an ICU natural collation, so `25.2` sorts before `25.10`.

---

## 15. Series-publisher relationships replace per-territory columns

**Decision:** The relationship between series and publishers is modeled as a
`series_publisher` join table with `(series_id, publisher_id)` as the primary
key, plus `original_publisher boolean`, `licensed_territories territory[]`, and
`series_url text`.

**Rationale:** The Airtable schema had separate `Japanese publisher` and
`American publisher` link fields on the series table. This doesn't scale — a
series might be published in Japan by Kadokawa, in the US by Yen Press, in
France by Ki-oon, and in Taiwan by Kadokawa Taiwan. The join table handles any
number of publisher relationships per series, distinguishes the original
publisher from licensees, and attaches the territory-specific series page URL to
the correct publisher relationship rather than cluttering the series table with
per-territory URL columns.

**Consequences:** Querying "who publishes this series in the US" requires
joining through `series_publisher` and filtering on
`licensed_territories @> '{us}'` or checking the publisher's country, rather
than reading a single column.

**Amended 2026-12-05 (`adopt-ncr2018-collection-model`):** `series_publisher` is
dropped. Each 体現形 links its 出版社 directly (`体現形.出版社_id`), so "who
publishes this 著作 in the US" follows its English 表現形's 体現形. A
publisher's series page becomes a `discovery_source` locator on the 表現形 it
lists.

---

## 16. Magazine vs. manga series distinguished by detail record, not discriminator

**Decision:** There is no `series_type` column on the `series` table. Whether a
series represents a manga or a magazine is determined by the presence or absence
of a `magazine_details` row for that series.

**Alternatives considered:**

- A `series_type` enum discriminator column (e.g. `'manga'`, `'magazine'`,
  `'light novel'`). Rejected because it creates two sources of truth — the
  discriminator column and the detail record — that could drift out of sync. It
  also imposes a taxonomy that may not hold up: some series blur the boundary
  (e.g. a webcomic anthology that publishes on a regular schedule with issue
  numbering).

**Rationale:** The `magazine_details` table already exists to hold
magazine-specific metadata (demographic, schedule). Its presence is a sufficient
and unambiguous marker. Querying "all magazines I track" is
`SELECT * FROM series WHERE id IN (SELECT series_id FROM magazine_details)`, or
equivalently an `EXISTS` subquery or `JOIN`. A view can wrap this for
convenience.

**Consequences:** Any code that needs to branch on series type must check for
the detail record rather than reading a column. This is slightly more expensive
than a column check but negligible at current scale, and avoids the invariant
maintenance cost of keeping a discriminator in sync.

---

## 17. Trim sizes as descriptive names, not dimensions

**Status:** Implemented.

**Decision:** Physical release dimensions are captured as a `trim_size` text
column on `physical_release_details`, referencing a `trim_sizes` lookup table.
Values are descriptive names rather than millimeter measurements:

- JIS paper sizes: `A6` (bunkoban), `B6` (standard tankoubon), `A5`
  (wideban/kanzenban/aizouban), `B5` (magazine), `A4` (doujinshi/コピー本)
- Other Japanese trims: `shinsho` (shinsho-ban, some older tankoubon)
- US publisher trims: `standard Viz`, `VizBig`, `Yen trim`, `Seven Seas trim`
- Catch-alls: `oversized`, `weird`

**Alternatives considered:**

- Millimeter dimensions (height_mm, width_mm, depth_mm). Rejected because exact
  dimensions are hard to visualize and the primary use case is thinking about
  shelving and boxing, where "is this B6 or A5?" matters more than "is this
  128mm or 148mm wide."
- An enum type. Rejected because new publisher trims or uncommon sizes will
  appear over time, and a lookup table can be extended with INSERT rather than
  requiring a schema migration.

**Rationale:** The combination of `edition_type` (what kind of publication) and
`trim_size` (how big it is) captures everything needed for shelving decisions. A
lookup table rather than an enum allows adding new trim sizes as they're
encountered without DDL changes.

---

## 18. Physical and digital item storage as separate detail tables

**Status:** Implemented.

**Decision:** Storage attributes live in `physical_item_details` and
`digital_item_details` extension tables keyed on `item_id`, not on the `items`
table itself. The `items` table carries only shared attributes (status,
purchase_date, the exclusive FK to release/doujinshi).

- `physical_item_details` — `storage_location` (shelf name, box label) and
  `storage_ordinal` (position within that location)
- `digital_item_details` — `device_name` (FK to `devices` lookup table) and
  `file_path` (optional, for local files)

The `devices` lookup table captures where digital files are stored (NAS, iPad,
Kindle, online-only). This was previously overloaded into the Airtable status
field, conflating acquisition lifecycle with storage location.

**Rationale:** Physical and digital items have fundamentally different storage
models. Physical items have a location and an ordinal position within it (spine
order on a shelf, stacking order in a box). Digital items are stored on a device
at an optional file path — no ordinal, no spatial position. Putting both sets of
attributes on `items` would mean nullable columns that are mutually exclusive,
which is the same pattern that motivated the release detail tables (§3).

**Alternatives considered:**

- Flat columns on `items` (the previous schema). Rejected because
  `storage_location` + `storage_ordinal` are meaningless for digital items, and
  `device_name` + `file_path` are meaningless for physical items.
- Device as an enum. Rejected because devices change over time (new tablets, new
  NAS, new reading apps) and a lookup table can be extended with INSERT.

**Consequences:** The `devices` lookup table seeds with values from the Airtable
digital volume status field: NAS, iPad, Kindle, online-only. These are no longer
conflated with `item_status`, which now purely tracks acquisition lifecycle.

---

## 19. Scanlation tracking as a separate table

**Decision:** Scanlation links are stored in a `series_scanlations` table keyed
on `scanlation_url` (the natural key), rather than as a URL column on the
`series` table.

**Rationale:** A series can have multiple scanlations — different teams,
different languages, mirrors. A single `scanlation_url` column on `series`
cannot represent this. The table links to both `series` (which series is being
scanlated) and `series_titles` (which title the scanlation is published under,
via a composite FK on `(series_id, title_language, title)`).

**Key design choices:**

- `scanlation_language` is separate from `title_language`. The title used to
  find a scanlation is frequently a romaji transliteration (`rj`) of the
  Japanese title, but the scanlation itself is in a different language
  (typically `en`). Conflating these into a single language column would
  misrepresent one or the other.
- `scanlation_team` is `text[]` rather than a separate table, following the same
  rationale as circles and pseudonyms (§7) — most scanlations have one team, few
  teams have attributes worth tracking, and the array is searchable but opaque.
- A CHECK constraint enforces that `title_language` and `scanlation_language`
  must match, with one exception: romaji (`rj`) titles can pair with English or
  Japanese scanlations, since romaji transliterations are used as lookup titles
  for scanlations in either language.
- The composite FK to `series_titles` means the scanlation title must exist as a
  `series_titles` row before the scanlation record can be created. By
  implication, every series with a scanlation must have a title in a language
  compatible with the scanlation language.

**Alternatives considered:**

- A `scanlation_url` column on `series`. Rejected because it only supports one
  scanlation per series.
- A `scanlation_url` column on `series_titles`. Rejected because the scanlation
  language and the title language are independent — a scanlation published under
  a romaji title is not a romaji-language scanlation.

**Consequences:** The Airtable `scanlation` and `scanlation title` fields on
series migrate into `series_scanlations` rows, with the scanlation title matched
to an existing `series_titles` entry (or created as a new one with
`official = false`).

---

## 20. Separate status enums for purchases and items

**Decision:** Order fulfillment and collection management use separate status
enums: `purchase_status` on `purchases` and `item_status` on `items`.

**Rationale:** These track different lifecycles with different semantics:

- `purchase_status` tracks **order fulfillment**: cart → placed → shipped →
  arrived → in luggage → brought home → shelved. This is the lifecycle of a
  transaction with a store — when did I order it, has it shipped, has it
  arrived.
- `item_status` tracks **collection management**: want → research → queued → in
  cart → proxy request → ordered → purchased → shelved → boxed → stored. This is
  the lifecycle of a desired or owned object — do I want it, have I bought it,
  where is it now.

The two enums share some values (`shelved` appears in both), but they mean
different things: a purchase is "shelved" when the physical act of unpacking and
shelving is complete (the order is fully resolved), while an item is "shelved"
when it is currently living on a shelf (its storage state). A single purchase
can contain multiple items that end up in different states (some shelved, some
boxed).

**Alternatives considered:**

- A single unified status enum. Rejected because the two lifecycles are
  independent — an item can be "want" with no purchase, and a purchase can be
  "shipped" while its items are still "ordered." Merging them would either
  require composite states or lose information about one lifecycle.
- Free text status fields. Rejected because the vocabularies are stable and
  enumerable, and typos in status values would break filtering and reporting.

**Consequences:** Queries that ask "what's the status of my order" use
`purchases.status`, while queries that ask "where is this volume" use
`items.status`. The two can be joined through `purchase_item` when needed.

---

## 21. Images in Supabase Storage, not bytea

**Status:** Implemented 2026-12-05 (`adopt-ncr2018-collection-model`).

**Decision:** Every image is an object in Supabase Storage, referenced by an
`image_path` column with an `image_mime` column: covers (書影,
`doujinshi_covers`) and the marks of シリーズ and 出版社 (結合商標, which
replace imprint logotypes). No image is stored as `bytea`.

**Amended 2026-12-06 (`apply-naming-rule`):** `doujinshi_covers` is now
同人誌_書影 (ADR-008).

**Rationale:** The Airtable census found 129 label images totalling 40 MB,
mostly JPEG photos of spines up to 1 MB, not small blobs. As `bytea` they would
travel base64-encoded inside JSON and could not be cached by the PWA's service
worker. From Storage they are plain HTTP resources, and imgproxy can serve
shelf-sized thumbnails.

**Alternatives considered:**

- `bytea` with a MIME column (the previous convention for logotypes). Rejected
  for the reasons above.

**Consequences:** Loaders upload images to Storage within the same run as the
Airtable export, because attachment URLs expire after about two hours.
