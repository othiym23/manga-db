# Proposal: shop-magazines

Change issue: #297. Depends on `shopping-pwa` (#83) being archived first, like
the other shop proposals: its deltas modify `client/shopping-pwa` and add to
`catalog/purchases`, which exist only once that archive merges. Overlaps
`receipt-details` (#253); see "How this fits with receipt-details".

## Why

The owner is backfilling コミック百合姫 issues and buys magazines in Japan, from
about 2026-12-25. The shop app cannot help with either:

- **No magazines are loaded.** euterpe has no 巻 with `edition_type` `雑誌`: the
  loaders never read Airtable's 雑誌 and 号 tables.
- **The scanner drops magazine codes (#297).** On 2026-12-18 the owner scanned
  まんがタイムきららキャラット's barcode, `4912186330177`, and the app ignored
  it: it keeps only 978/979 codes and drops 491 like the 192 price bar.

The schema already models magazines (ADR-001 §14, §16): a magazine is a 著作
with a `magazine_details` row, each issue is a 巻 with `edition_type` `雑誌`,
and `体現形.書籍JANコード` accepts `^(192|491)[0-9]{10}$` (ADR-001 §12).

## What Changes

### 1. Load Airtable's 雑誌 and 号

- A new loader step reads 雑誌 and 号 through the ledger, as the other steps do
  (`config.AIRTABLE_TABLES`, `ingest.load_source`, re-runs keep Postgres edits).
- **A 雑誌 record** becomes a 著作 (title 雑誌名) with its Japanese 表現形 and a
  `magazine_details` row with its schedule and notes. Its `demographic` becomes
  a 対象利用者 term, as ADR-001 §14 says. Its 雑誌コード is recorded when the
  issues' codes agree on one.
- **A 号 record** becomes a 巻 (`edition_type` `雑誌`) of its magazine's
  表現形, with a 冊子 体現形 of the magazine's 出版社 and one 個別資料 in the
  号's status (`want`, `ordered`, `purchased`, `shelved`, `boxed`). The 体現形
  takes the 号's dates, and its 491 code as `書籍JANコード`.
- **The issue's 巻次 defers to NCR2018 and NDL (Q6; owner, 2026-12-18).**
  Airtable's `volume number` was freestyled and may be discarded entirely. The
  loader uses it only to identify the issue (its year and month, when it gives
  them). The form of the 巻次 follows NCR2018's numbering of serials (順序表示:
  巻次 and 年月次) and NDL's practice for 雑誌 issues. The exact rule is a Gate
  2 design item: research it in the NCR2018 text (in `docs/` or on the web) and
  cite it. No NDL request is made for it, and any NDL request needs the owner's
  OK.
- **Codes are checked, never loaded silently (Q7, accepted; owner,
  2026-12-18).** A 491 code is kept only when its check digit is right and no
  other issue claims it. When the magazine's
  雑誌コード and the issue's 月号 are known, the code must also match the
  pattern. A code that fails is left off the issue and listed in the run's
  report. The owner fixes it in Airtable and the loader runs again. The issue's
  other fields still load.
- **Before the loader runs, the owner re-exports `airtable_schema.json`, and the
  export is diffed against the committed one** (CLAUDE.md goal 2). This is a
  task in the plan.

**Airtable census (read-only, 2026-12-18):** 11 雑誌 and 75 号. Of the 号:

- 32 hold a 491 code, and 1 of those has a bad check digit;
- 22 hold a 458 JAN (ガレット, ガレットmeets), 7 an ISBN and 1 an ASIN;
- 13 are empty.

The census also found these code problems:

- **Bad check digit:** コミック百合姫 2025年12月号, `4919137391253`, as the
  owner reported.
- **One code on two issues**, 3 times:
  - コミック百合姫 2026年9月号 and 11月号 (the owner's report);
  - まんがタイムきららキャラット 2026.03 and 2026.04;
  - Kiss 613号 and 626号.
- **Sale dates a year early:** キャラット 2025.12 and 2025.6.

Schedules: 5 monthly, 3 quarterly, and 1 each semiannual, annual and irregular.
By format: 43 physical, 20 both, 11 digital and 1 blank. Neither table is loaded
today.

**ガレット (owner's note, 2026-12-18).** The owner wants eventually a complete
set of ガレット, and is unsure whether it is a magazine or a 同人誌. It is
crowdfunded and not distributed through magazine channels, and its 22 codes are
458… JANs. This is an open question for Gate 2 (Q11 in `design.md`); this change
does not decide it. Until then the loader treats Airtable's ガレット records as
the 雑誌 they are filed under.

### 2. Look up a 491 code in the shop app (#297)

- **Scanned or typed, a 491 code is looked up as a code**, not refused as an
  invalid ISBN. Its check digit is verified, as an ISBN's is. The 192 price bar
  stays ignored.
- **A 491 code reads as a 雑誌コード, a 月号 and a year** (the layout is cited
  below). This is what identifies an issue that is not catalogued, and it is the
  one use of the layout that the app and database need.
- **A catalogued issue** shows as a result like a volume's: owned, on a list
  with its status, or known only. Its cart button is there when a copy can go in
  the cart. Codes made before 2026 repeat every ten years, so one code can match
  two issues; each is shown.
- **An issue of a magazine whose 雑誌コード is known, but which isn't
  catalogued** shows as that magazine's 月号, not in the database,
  with 「欲しい」
  and the cart button (Q2, accepted; owner, 2026-12-18). For example,
  キャラット `4912186330177` is 2027年1月号: the magazine is in Airtable with 9
  issues, but this issue is not. A code made before 2026 carries only the year's
  ones digit, so it is read as the latest year before 2026 with that digit, and
  the result states the year (a Gate 2 item to confirm: Q2).
- **Any other 491 code** shows as not in the database, with no add. Adds go
  through NDL's ISBN search, which doesn't cover magazine issues.
- **Typing a code uses the × button (Q9; owner, 2026-12-18).** The `9784`
  default (#279) stays, with no toggle. To type a 491 code the owner clears the
  field with the × button from #279 and types the code; the typed field accepts
  a 13-digit 491 code. There is no 17-digit reading of `9784` plus a code.
- **A ムック scans as an ISBN, not as a 491 code (Q4; owner's question,
  2026-12-18).** The owner asked whether a ムック has a separate JAN prefix. It
  does not. A 雑誌扱い コミックス or ムック prints a 雑誌コード (category digit
  6 for ムック, 4 or 5 for コミックス; its issue part is the 通巻, 01–99) and an
  ISBN, and its barcode is the two-tier 書籍JAN (978… above, 192… below), not a
  491 定期刊行物JANコード. So a ムック is looked up as an ISBN and needs nothing
  new here. Source: the 手引き (below), p. 1 (the table of codes by kind of
  publication, and its note), p. 2 (category digits 4–6 and the 通巻), p. 3 (its
  note that コミックス and ムック use the two-tier 書籍JAN) and p. 15 (the codes
  printed on 雑誌扱い コミックス and ムック).
- **Offline, the snapshot carries what the lookup needs:** each 体現形's 491
  code, and each monthly magazine's 雑誌コード.
- **On the 会計 board,** a scanned 491 code of a catalogued issue is a copy
  line: its listed copy, or a new one, as an ISBN line is today. An unknown 491
  code is refused, saying it is not in the database, until `receipt-details`
  adds uncatalogued lines; then it becomes a `magazine` line with the code
  filled in.

### 3. Acting on an issue that is not catalogued

- **Only when the owner acts is a row made (Q1 (c), accepted; owner,
  2026-12-18).** 「欲しい」 or 「カゴに入れる」 on a scanned, uncatalogued
  issue, or a scan on the 会計 board, creates its 巻, 体現形 and 個別資料,
  offline through the write queue, once per magazine and 月号 (and year).
- **The code is stored,** because it was read from the issue (scanned or typed).
  It is checked against the magazine's 雑誌コード before the row is made.
- **Nothing is made for issues nobody acts on.** There is no list of missing
  issues and no stored want rows for them (ADR-006 §6).

**Source for the code layout:**
雑誌コード管理センター (日本出版インフラセンター),
[雑誌コード／定期刊行物JANコード登録とソースマーキングの運用の手引き 2025年版](https://jpo.or.jp/magcode/data/magcodeguide2025.pdf)
(2025-06). Pages are as printed:

- **p. 1:** the table of codes by kind of publication, and the 2026 change. The
  reserved digit becomes the year's tens digit, so codes no longer repeat every
  ten years.
- **p. 2:** the 雑誌コード. A monthly's 本誌 has an odd last digit, and its
  増刊 add 1 to it. A monthly's 月号 is two digits, 01–12. Category digits 4–6
  are コミックス and ムック, with a 通巻 of 01–99.
- **p. 3:** コミックス and ムック use the two-tier 書籍JAN.
- **pp. 4–5:** the 13-digit layout ① to ⑥ and the 5-digit price add-on.
- **p. 10:** the check digit (モジュラス10 ウエイト3), with the worked example
  09971 / 2026年1月号 → `4912099710165`.
- **p. 15:** the codes printed on 雑誌扱い コミックス and ムック.

The census confirms the pre-2026 form (`4910137390652`, 百合姫 2025年6月号), and
the owner's scan of キャラット 2027年1月号 confirms the year rule.
`docs/domain/identifiers.md` already gives the 2026 layout, citing pp. 3–5. This
change adds the pre-2026 form, the year rule, and the ムック note to it, with
these citations.

### How this fits with receipt-details (#253)

- `receipt-details` adds uncatalogued receipt lines, and `magazine` is one of
  their kinds. Here, a 491 code that **is** catalogued (or reads as an issue of
  a known magazine, per Q2) is a copy line, so the purchase reaches the
  issue's 個別資料. The uncatalogued `magazine` line stays the fallback for a
  code the database doesn't know.
- Its Airtable purchase loader counts 号 links and does not load them. Once both
  changes are in, those links can load as lines for the issues' copies (Q8).
- Both changes edit the shop's purchase surfaces. This change adds new
  requirements, and modifies only "Scan a barcode", which `receipt-details`
  leaves alone. Whichever change is archived second rebases its deltas on the
  other.
- If `receipt-details` lands first, the rows this change creates record their
  origin, as its provenance spec requires.

## Capabilities

### New Capabilities

- `catalog/magazines`: a magazine's 雑誌コード, a checked 491 code on its
  issues, lookup by 491 code, reading a 491 code as 雑誌コード, 月号 and year,
  and creating an uncatalogued issue when the owner acts on it.

### Modified Capabilities

- `ingestion/airtable-loaders`: adds the 雑誌 and 号 step and its code checks.
- `client/shopping-pwa` (created by `shopping-pwa`'s archive): "Scan a barcode"
  accepts 491 codes, typed or scanned. Added: magazine codes on the 会計
  board.
- `catalog/purchases` (created by `shopping-pwa`'s archive): adds lines that
  give a magazine code.

## Impact

- **Schema (one migration):**
  - a table holding each magazine's 雑誌コード (Q10; reasoning below);
  - a CHECK that a 書籍JANコード has a valid check digit (nothing writes the
    column today; the migration checks first);
  - lookup by 491 code, by extending `isbn_lookup` or a sibling function
    (design), including reading the code as 雑誌コード, 月号 and year;
  - a function that creates an uncatalogued issue idempotently;
  - 491 lines in `record_purchase`;
  - the code column in the snapshot's views (`isbn_holding`);
  - pgTAP tests and a regenerated `manga.sql`.
- **Loaders:** a new step for 雑誌 and 号 (`scripts/load/`, with
  `config.AIRTABLE_TABLES` and `PRIMARY_FIELD` entries), its code checks and
  report kinds, and pytest tests.
- **App (`app/shop/`):**
  - `isbn.js` and `scan.js`: accept 491 codes;
  - lookup and result rendering, including an uncatalogued issue;
  - snapshot sources in `cache.js`, the write-queue op, the board line;
  - `i18n.js` labels;
  - WebKit and bun tests.
- **Docs:** `docs/domain/identifiers.md` (pre-2026 layout, the year rule, the
  ムック note, the citations), and `docs/domain/glossary.md` (the 雑誌コード row
  gains its schema identifier; the 定期刊行物JANコード row covers both layouts).
- **Deploy:** `deploy:migrate` and `deploy:sync`. Then the owner runs the loader
  against euterpe (`deploy/README.md` step 11) after fixing the Airtable typos.
  The loader makes no NDL request.
- **Size, by the real work after Gate 3** (smaller since the missing-issue list
  left scope, owner, 2026-12-18):
  - loader: about half a day;
  - migration and its tests: about half a day;
  - app: about half a day;
  - total: about a day and a half. The Gate 2 research on the 巻次 rule, the
    owner's Airtable fixes, re-export and load run are extra.

### Where the 雑誌コード lives (Q10; owner's question, 2026-12-18)

The owner asked why the 雑誌コード is a side table, and whether that follows
other publication types. It does, and the recommendation stays:

- `magazine_details` is already the side table that marks a 著作 as a magazine
  (ADR-001 §14, §16): no row, not a magazine.
- A 雑誌コード column there would be NULL for every magazine without one:
  ガレット, and magazines whose issues carry no code. ADR-006 §3 says a missing
  relationship is a row in a side table, never a NULL, so the code goes in its
  own table keyed by the 著作. A magazine with no code has no row.
- It is the same pattern as other optional facts, for example `体現形_結合商標`
  in `manga.sql`: the mark a 体現形 bears, when recorded, and a 体現形 with none
  has no row.
- Honest note: `magazine_details.schedule` is itself a nullable column. It
  predates ADR-006 §3, and §4 tolerates optional attributes until the rework. A
  column on `magazine_details` would therefore be tolerated, not wrong, but §3
  applies to new facts "from now on", so a new nullable column would add to the
  debt. I conclude the side table is still right.

## Relies on / affects

- **ADR-001** §12 (two barcodes; `書籍JANコード` holds the 491 code), §14 and
  §16 (magazines as 著作 with `magazine_details`; issues are 巻 of
  `edition_type` `雑誌`; `巻次` is text with natural order). A candidate
  amendment to §14: an uncatalogued issue gets a row only when the owner acts
  (design decides).
- **ADR-006** §3 (the 雑誌コード is a side-table row, not a nullable column) and
  §6 (no row is stored for an issue nobody has acted on).
- **ADR-007:** the new functions run SERIALIZABLE, and the app retries on 40001.
- **ADR-008:** Japanese identifiers come only from the glossary.
- **ADR-012:** no NDL client is involved.
- **NCR2018** (the numbering of serials, for the 巻次 form; Q6) and **ADR-010**
  (同人誌, which Q11 asks about for ガレット).
- **docs/domain/identifiers.md**
  (雑誌コード, 定期刊行物JANコード, 書籍JANコード) and
  **docs/domain/glossary.md**.
- **openspec/changes/shopping-pwa/** design D9 (snapshot), D10 (views), D11
  (decoder), D17 (the `9784` field, pending copies in results).

**Japanese identifiers introduced:**

- `雑誌コード` (glossary row 雑誌コード, ザッシコード, standard, unverified;
  source 雑誌コード2025). The row gains the schema identifier. A glossary row
  for the 巻次 form's terms (年月次, 順序表示) is a Gate 2 item (Q6).

Every other new name is English. A missing glossary entry needed by the design
is added with a source as a task, never guessed.

## Non-goals

- **A missing-issues list in the app (owner, 2026-12-18).** The only magazine
  the owner wants back issues of is コミック百合姫, and ad-hoc queries, by the
  owner or by Claude, are enough. The change keeps only the ability to read a
  491 code as a 雑誌コード, a 月号 and a year, which Q2 needs.
- **Magazine contents** (掲載, the `stories` table): the post-trip
  magazine-contents change (ADR-006 §7).
- **Digital issues** (format `digital`, and the digital half of `both`; Q5,
  accepted, owner, 2026-12-18): they wait for digital volumes (電子単行本 isn't
  loaded either). **Follow-up:** the owner wants to track digital copies of
  magazines eventually ("I have a bad habit of buying the digital issues of
  ガレット multiple times"), with a warning before buying one already owned. A
  follow-up issue records this, and relates to the unloaded 電子単行本.
- **Codes other than 491 in the shop:** the 458 JANs on ガレット issues (Q4,
  accepted) and the 192 price bar. A ムック needs no new code: it scans as an
  ISBN (section 2).
- **Adding a magazine issue from an unknown 491 code through NDL,** or any NDL
  request.
- **Loading the 号–購入 links** (Q8, accepted; owner, 2026-12-18), and Airtable
  writes of any kind. Owner's note for that follow-up: Amazon is one of few
  reliable sources of back issues, because CDJapan needs proxy shopping for
  anything older than about two months.
- **Deciding how ガレット is catalogued** (Q11, a question for Gate 2).
