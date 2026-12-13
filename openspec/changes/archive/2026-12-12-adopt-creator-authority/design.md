# Design: adopt-creator-authority

Step 2 of the change (brainstorming, 2026-12-08). The scope and requirements are
the approved proposal and the four spec deltas in this folder. This document
says how to build them.

## Intent

Each creator name becomes an authority record, as at NDL. The name printed on a
book is kept per book. Pen names are linked records, circles are records with
members, and a person can carry NDL's 典拠ID. Names are settled once, before the
first real load on euterpe, so no second pass is needed later to restore what a
katakana-only rule would have flattened (owner, 2026-12-08).

## Goals, non-goals, anti-goals

- **Goals:** the four spec deltas. Additionally, the owner can prepare Airtable
  from written instructions, and `load:authority` fills 典拠ID for most
  NDL-catalogued creators without hand work.
- **Non-goals:** those in the proposal (団体 as creators, 異形名称, fetching
  `id.ndl.go.jp`, JPRO export, doujinshi credits, rewriting access points).
- **Anti-goals:**
  - Any code path that rewrites a name, reading or romaji that came from
    Airtable on NDL's say-so. NDL data is reported, never applied.
  - Loading a katakana stand-in for a reading the owner wrote another way.
  - A 典拠ID set on a guess. A wrong ID is worse than none, because nothing
    later re-checks it.

## Decisions made with the owner

From Gate 1 (2026-12-08). The owner approved the recommended answers to the open
questions.

1. **Group creators** (Magica Quartet, CLAMP) are 個人 (NDL 個人典拠 §2-1(1)).
2. **Access points stay sticky.** NDL's access point does not replace ours when
   a 典拠ID is set. A difference is reported for review.
3. **Every reading needs at least one katakana character.** The owner checked:
   the only non-katakana readings in 著者 are FLOWERCHILD, U35 and Magica
   Quartet, and all three have spoken readings (フラワーチャイルド, ウミコ,
   マギカカルテット). The owner will rewrite them in Airtable.
4. **One NDL record is enough** to set a 典拠ID, provided none of the records
   checked disagrees.
5. **サークル** is the table name: a trade term, with a cited glossary source.
   団体 is not used, because it would also cover 出版社.

Picked from the alternatives below (owner, 2026-12-08):

6. **Triggers** prove that a printed name belongs to a credited person.
7. **The 典拠ID is found by ISBN**, through NDL Search's SRU API.
8. **Pen-name pairs are order-blind**: a unique index on the sorted pair.

Proposed during brainstorming and not objected to:

9. **Printed names are listed per 体現形** in a new view, `体現形_関連`.
   `巻_関連` loses its name column, because a 巻 with a 通常版 and a 特装版 has
   two printings. The credits spec delta is reworded to match.

## Approaches considered

### Proving a printed name belongs to a credited person

| Approach                                   | Trade-off                                                                                                                    | Verdict    |
| ------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------- | ---------- |
| Deferred constraint triggers on both sides | Covers every path a credit can take: 体現形, 表現形, 著作, contents. More code.                                              | **Picked** |
| FK from the printed name to one 関連 row   | Simple and declarative, but ties the name to one role, which is the dependency being removed. Cannot express "via contents". | Rejected   |
| No check                                   | Orphan printed names would go unnoticed.                                                                                     | Rejected   |

### Finding the 典拠ID

| Approach                                         | Trade-off                                                                                                                        | Verdict    |
| ------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------- | ---------- |
| SRU by ISBN, `dpid=iss-ndl-opac`, DC-NDL records | The ISBN identifies the exact book, and NDL's own record carries the creator's authority URI. Fails only for uncatalogued books. | **Picked** |
| SRU by creator name                              | Returns namesakes, and needs more requests per person.                                                                           | Rejected   |
| Web NDL Authorities directly (`id.ndl.go.jp`)    | The JSON reply format is unverified: the label URLs tried on 2026-12-07 returned NDL's HTML home page.                           | Rejected   |

### Storing pen-name pairs

| Approach                                                     | Trade-off                                                                                           | Verdict    |
| ------------------------------------------------------------ | --------------------------------------------------------------------------------------------------- | ---------- |
| PK on the columns, plus a unique index on `least`/`greatest` | Either order can be inserted, by the loader or by hand in Studio. The reverse pair is still caught. | **Picked** |
| `CHECK (個人_id < 関連個人_id)` and a plain PK               | Simplest, but inserting the pair the "wrong" way round fails, so every writer must sort the pair.   | Rejected   |

## Schema

Four migrations in this order, one capability each. All follow
`.claude/rules/schema.md`:

- RESTRICT foreign keys;
- audit columns and the `update_modified_at` trigger on entity tables;
- `FD:` lines where needed;
- `COMMENT ON` that cites spec requirements, and the new ADR where it explains a
  construct.

Grants come from the default privileges in `20261206001400_api_access.sql`.
Check that new tables and views show up through PostgREST like the existing
ones.

### 1. Name readings and 個人

- **Domain `name_reading`** (English name: ADR-008 has no sourced Japanese term
  for a domain), over `text`. A value is valid when all of these hold:
  - it contains at least one katakana letter, U+30A1–U+30FA (ー and ・ alone do
    not count);
  - it contains no hiragana (U+3040–U+309F), no CJK ideographs (U+3400–U+4DBF,
    U+4E00–U+9FFF, U+F900–U+FAFF), no full-width forms (U+FF01–U+FF5E, including
    `，`) and no half-width katakana (U+FF61–U+FF9F);
  - every `,` is followed by exactly one half-width space, and 「, 」 occurs at
    most once;
  - there is no leading or trailing white space, and no control character.

  Write the regex escapes with Python and `chr(92)`, then check them with
  `grep -c u30A1`. `katakana_text` is unchanged, and title readings keep it.

- **On 個人:**
  - `優先名称の読み` changes type to `name_reading`.
  - Add `典拠ID`: text, nullable, UNIQUE, `CHECK (典拠ID ~ '^[0-9]{8,9}$')`.
    NDL's entity IDs have been seen with 8 digits and with 9 (live run
    2026-12-11). **Name:** use `典拠ID` if the harness's script-mixing check
    treats `ID` as an allowed code, as it does ISBN and JAN. Otherwise use
    `ndl_authority_id`. The builder check found no general script-mixing check
    in `db:test`, and `体現形.書籍JANコード` already mixes scripts, so `典拠ID`
    it is.
  - Add a table CHECK: the number of 「, 」 in `優先名称`, `優先名称の読み` and
    `優先名称_ローマ字読み形` is equal, and is at most 1. It is a structural
    check, not a romaji spelling check, so it is a deliberate exception to the
    rule "no CHECK on romaji". Say so in the CHECK's comment.
  - Drop `pseudonyms` and `circle_names`.

### 2. 個人と個人との関連

- **Columns:** `個人_id`, `関連先_個人_id` (both NOT NULL FKs to 個人), and
  `関連指示子` (text, NOT NULL, `CHECK (関連指示子 IN ('別名'))`), plus notes
  and the audit columns. `関連指示子` is a CHECK rather than an FK, because the
  existing 関連指示子 vocabulary holds resource-level roles with a level column,
  which doesn't apply here.
- **Keys:**
  - PK (`個人_id`, `関連先_個人_id`);
  - `CHECK (個人_id <> 関連個人_id)`;
  - a unique index on `(least(個人_id, 関連先_個人_id), greatest(…))`.
- **View `個人_別名`:** every pair in both directions (`個人_id`,
  `別名_個人_id`, `関連指示子`). It answers "list A's linked names".

### 3. サークル and 個人_サークル

- **サークル:**
  - `id serial`;
  - `優先名称` (text, NOT NULL, not blank);
  - `優先名称の読み` (`name_reading`, NOT NULL);
  - `典拠形アクセス・ポイント` (text, NOT NULL, UNIQUE). It is the natural key,
    built like a 個人's (name, plus `(2)` … on collision) and sticky.
  - `優先名称_ローマ字読み形` (text, nullable, no CHECK: romaji is validated in
    the application, as for 個人; from Airtable's サークル `romaji name`, added
    by the owner 2026-12-11);
  - `x_url`, `pixiv_url`, `booth_url`, `melonbooks_url` (text, nullable; these
    match Airtable's X, pixiv, BOOTH and メロンブックス fields, the last added
    by the owner 2026-12-11). Loaded as typed and not fetched or
    checked: メロンブックス blocks non-Japanese IPs
    (`docs/domain/source-access.md`);
  - notes and the audit columns.
- **個人_サークル:** PK (`個人_id`, `サークル_id`), both RESTRICT FKs, plus the
  audit columns. Deleting a サークル that has members is refused through
  RESTRICT.

### 4. 体現形_著者名, credits and views

- **体現形_著者名:**
  - PK (`体現形_id`, `個人_id`);
  - `著者名` (text, NOT NULL, not blank);
  - `読み` (`katakana_text`, NOT NULL; JPRO's ヨミ form, named 読み as on 著作,
    表現形 and シリーズ, since 著者名の読み has no glossary source);
  - notes and the audit columns.
- **Credit function.**
  `is_credited_on_manifestation(個人_id integer, 体現形_id integer) → boolean`
  (English, because a mixed name fails the naming check; `LANGUAGE sql`) is true
  when the 個人 has a credit on that 体現形, on its 巻's 表現形, on
  that 表現形's 著作, or on a 著作 in its 巻's contents.
- **Deferred constraint triggers** (`DEFERRABLE INITIALLY DEFERRED`), so a
  transaction may replace a credit by deleting and re-inserting it:
  - on 体現形_著者名 INSERT/UPDATE: the new row must pass the function;
  - on DELETE/UPDATE of 関連, 内容細目, 体現形.巻_id, 巻.表現形_id and
    表現形.著作_id: every 体現形_著者名 row reachable from the old row must
    still pass.

  Under SERIALIZABLE (ADR-007) these cross-row checks are safe from write skew.

- **Drop `関連.credited_name`.** Recreate `巻_関連` and `関連_不明` without it.
  Grep the migrations and `manga.sql` for any other view that selects it, or
  selects `pseudonyms` or `circle_names`.
- **New view `体現形_関連`:**
  - **Columns:** `体現形_id`, `巻_id`, `個人_id`, `関連指示子`, `came_from`,
    `著作_id`, `著者名`, `読み`.
  - **Name and reading** are coalesced: from 体現形_著者名 where a row exists,
    otherwise the 個人's `優先名称` and `優先名称の読み`. `読み` can therefore
    hold Latin letters when it falls back. Say so in the column comment.
  - **Pitfall:** build it with its own four branches, not by joining `巻_関連`
    to 体現形. Otherwise a 体現形-level credit (装丁者 of the 特装版) leaks onto
    sibling 体現形 of the same 巻.

**Spec delta reworded:** in catalog/credits, "Derived credits for a 巻 SHALL
report the printed name recorded on that 巻's 体現形" becomes a requirement that
each 体現形's derived credits report its printed name.

## Loaders

- **Trimmed at fetch** (owner, 2026-12-11): `source.fetch` strips every string
  field of every record and drops a field that strips to empty, so it reads as
  missing; lists (links, attachments) are left alone. Leading and trailing white
  space is significant in no Airtable data. The loaders' own `.strip()` calls
  stay and are harmless.

`airtable_schema.json` was re-exported on 2026-12-11, after the owner finished
the restructuring, and the field names below are confirmed against it. The diff
from the 2026-12-04 export:

- 著者: `doujinshi pseudonym` and the text `サークル` removed; `別名` and its
  mirror 「From field: 別名」 added (self-links); `サークル` added as a link to
  サークル; `notes` (rich text) added.
- サークル: `ヨミ`, `romaji name`, `メロンブックス` (URL) and `著者` (the mirror
  of 著者.サークル) added; `Twitter` renamed `X`.
- 同人誌: the lookup `doujinshi pseudonym (from 作家)` removed (nothing read
  it).
- 書籍: `巻数` precision changed from 0 to 1 decimal place. `format_巻次`
  already handles decimal 巻数, so no change is needed.

The first implementation task re-exports and diffs again, in case the owner has
added fields since (CLAUDE.md goal 2).

- **`people.py`:**
  - Readings are NFKC-normalized, then hiragana is converted to katakana. NFKC
    turns 「マポロ３ゴウ」's full-width ３ into 3 and half-width katakana into
    full-width.
  - Historical kana are then written as pronounced
    (NDL 「読みの基準」 §7(1)–(3)):
    ヰ→イ, ヱ→エ, ヲ→オ, ヂ→ジ, ヅ→ズ, ヷ→ヴァ, ヸ→ヴィ, ヹ→ヴェ, ヺ→ヴォ, and
    the voiced-mark spellings ワ゛, ヰ゛, ヱ゛ and ヲ゛ likewise (NFKC may have
    composed some of them already). Each conversion is a review line in the
    report (owner, 2026-12-08). The 名前 keeps its historical kana as printed
    (あらゐけいいち).
  - **Comma form is derived** where Airtable doesn't give it (owner,
    2026-12-08). The owner writes romaji as 「SURNAME Givenname」, after
    MangaUpdates, and one-word pen names as 「Mononym」. The capitalised word
    marks the surname:
    - Any field already containing 「, 」: all three are taken as typed (the
      owner's override).
    - Romaji matching `^([A-Z][A-Z'-]+) +(\S.*)$`, with the rest not all
      capitals: split the ヨミ at the prefix whose Hepburn romanization equals
      the surname. Try an exact match first, then one with long vowels folded
      (oh → o, m → n before a labial, and wi/we/wo → i/e/o on both sides, so the
      owner's ARAWI, after MangaUpdates, matches the reading アライ; the long
      vowels ou, oo, uu and ei fold on the kana side only, so SATO matches
      サトウ but SATOU is never cut short; aa → a and ii → i fold only where ー
      wrote them, so アヤーネロ matches AYANERO but ヤザワ|アイ stays split).
      Then split 名前
      at the point where the kana reading of either half equals that half of
      the ヨミ, or either half equals it literally (kana names). If neither
      gives a single split, fall back to the romanized prefix of 名前 against
      the surname. When the ヨミ has several candidate splits (long vowels
      folded), keep the one candidate pair of ヨミ and 名前 splits that fits;
      candidate pairs backed by the name's kana (its dictionary reading or its
      literal kana) are preferred; only without one does a romanized prefix of
      the name decide. None or several is a skip. Kana taken from the 名前 side
      (literal kana, or the dictionary's reading of kanji) goes through the same
      normalization as the reading (hiragana → katakana, historical kana) before
      it is compared, so 水瀬はづき's はづき matches ハズキ. A split point never
      leaves ー or ・ at the start of the second part (さいとー栄 splits
      as さいとー, 栄; オリタ・リオ as オリタ, リオ, with the ・ dropped at the
      comma). The romaji is stored as `surname.title() + ", " + rest`.
    - Anything else loads as one unit.
    - **No single split in the ヨミ or the 名前: SKIPPED**, so the owner adds
      the comma by hand before the euterpe load. Access points are sticky, so an
      unsplit name loaded once would keep its unsplit access point.
    - Every derived split is a review line in the report (informational: it does
      not fail the run).
  - **Prototype, 2026-12-08** (read-only, against the live 著者 table:
    `/private/tmp/claude-501/s/112933945359/scratchpad/check_airtable/simulate_names.py`,
    which applies every rule above). Of 552 records (second run, after the
    owner's first fixes): 322 split cleanly in all three fields, 199 were one
    unit, 2 had typed comma form, and 29 would be skipped. 13 readings had
    historical kana converted. The 33 failures were data errors
    (サクララザワ, 生肉 /
    キサラギソナミ, イノウエ / INOUE Koharu, swapped romaji such as TOMOKO
    Machinery) or unusual readings (海星なび, 三巷文). Port the prototype's
    matcher with tests built from those cases.
  - **New dependency: `pykakasi`** (2.3.0, GPL-3.0-or-later), for the kana
    reading and romanization of kanji. The owner accepted the licence for a
    private loader script (2026-12-08). Add it to the uv lockfile.
  - A record is SKIPPED when:
    - its reading fails the `name_reading` rules (checked in Python with the
      same rules, so the report gives the reason);
    - the three fields disagree on comma form;
    - its `名前`, `ヨミ` or romaji contains `／` or `/` (in the 2026-12-07 dry
      run, くずしろ's ヨミ was 「クズシロ／カツラギハジメ」).
  - `doujinshi pseudonym` and the old text `サークル` are gone from Airtable;
    the code that read them (`people.py`'s `pseudonym`) is
    removed. 著者.サークル
    is now the link field read by the サークル step.
  - The new rich-text `notes` field (owner, 2026-12-09) loads into `個人.notes`
    as Markdown, as `works.py` does with `Notes`. The owner uses it for, among
    other things, variant readings that are out of scope here (東河みそ: MIKAWA
    Miso).

  The spec delta's "unchanged apart from converting hiragana" gains "and NFKC
  normalization of the reading" (builder's call, recorded here).

- **Pen names** (in `people.py` or a new `aliases.py`, the builder's choice):
  - Read each 著者's 別名 links. Airtable mirrors a self-link into a second
    field (「From field: 別名」, checked 2026-12-08), so every pair appears in
    別名 on exactly one of its records: read 別名 only. Collect unordered pairs
    of record IDs where both records loaded.
  - Emit one `Desired` per pair: `source_table` 著者, `source_record` the
    smaller record ID, target 個人と個人との関連, `part` the other record ID,
    natural key the sorted pair of 個人 IDs.
  - A link to a record that didn't load is reported as UNRESOLVED.
- **New step サークル**, running after 著者:
  - Load every サークル record, with or without members or 同人誌 (owner,
    2026-12-12: a doujinshi may credit only its circle, a circle may be known
    from a creator before any of its books, and a circle may be recorded ahead
    of an event). This replaces the original rule, "load only circles linked
    from a loaded 著者", which would have dropped such circles without a report.
  - Build the access point with `access_points.assign`, sticky, as for 個人.
  - Airtable's サークル `notes` (long text) loads into `サークル.notes`, and
    `romaji name` into `優先名称_ローマ字読み形`, as typed (no comma derivation:
    circle names have no family/given split).
  - The owner has about 100 doujinshi still to enter (2026-12-11), so many
    circles will have members but no 同人誌 yet.
  - A サークル without a valid ヨミ is SKIPPED, and its memberships are
    reported, not loaded.
  - Memberships are `Desired` rows: source 著者 record, `part` = the サークル
    record ID.
  - If 著者.サークル is still a text field (its value is a string, not a list of
    record IDs), report one problem telling the owner to convert it, and load no
    circles.
- **Ordering:** add the steps to the CLI's step list after 著者. Add サークル to
  `config.AIRTABLE_TABLES` and `PRIMARY_FIELD`, so `--only` accepts it.
- **A pair entered the other way round in Studio** (builder check). The ledger
  finds rows by natural key, column by column, so it would miss a reversed pair,
  and its insert would hit the order-blind index and abort the 著者 step. Before
  planning rows, the loader reads the existing pairs; where a pair exists
  reversed, the `Desired` row uses the stored orientation as its natural key, so
  the ledger adopts the row instead of inserting. A test pins this. (Claude's
  call.)
- **Ledger rows written before the drop** (builder check). `ingest.load_target`
  stores each row's written values, and 個人 rows there include `circle_names`
  and `pseudonyms`. Once the columns are gone, the ledger's read of those keys
  errors. Migration 1 removes the two keys from the stored JSON of
  every 個人 ledger row (no-op where there are none, as on euterpe). The same
  applies to `credited_name` in migration 4 if any 関連 ledger row holds it.
  (Claude's call.)

### レーベル key (folded in 2026-12-12)

- `labels.py` names and keys each シリーズ by `spine text` alone; the natural
  key stays `(出版社_id, name)`. A record with no spine text is SKIPPED ("no
  spine text"). On the 2026-12-12 data all 173 labels have one, and none share
  one within a 出版社, so nothing merges.
- Cause: the airtable-loaders plan took `imprint name`, else `spine text`,
  against the NCR2018 change's decision ("`imprint name` is dropped;
  `spine text` is the シリーズ name as printed"). Five label pairs that share an
  imprint name were MERGED (#54 §4), and their volumes linked to the twin's
  シリーズ and logos.
- `imprint name` stays in `works.label_info` and `volumes.LabelRef`, where
  `config.IMPRINT_EDITION` maps 文庫 imprints to their 版型; it names no row.
- A database loaded under the old key is **not** repaired by a rerun: neither
  twin wants the shared row's old name any more, so ledger.apply keeps the row
  and reports TWIN_DISAGREES every run. Only throwaway dry-run databases were
  loaded under the old key (euterpe holds no catalog load), so the fix is a
  fresh load, not ledger code.

## Romaji display form

`romaji_display(個人) → text` is a function over the row type (ADR-006: derived
values are functions, not stored). It returns `upper(surname) || ' ' || given`
for a value containing 「, 」, and the value unchanged otherwise. PostgREST
exposes it as a computed field. The English name follows ADR-008, because no
sourced Japanese term exists for this display form.

## `load:authority`

- **Module:** `scripts/load/authority.py`, subcommand `authority`, mise task
  `load:authority` ("Link NDL 典拠ID for loaded people (LOAD_DSN)"), with
  `--limit N` like `load:isbn`.
- **Transport:** reuse `ndl.Client` after a small refactor: it is tied to the
  OpenSearch `ENDPOINT` and `search()`, but its `_get(params)` is generic, so
  give it an endpoint parameter or a sibling method. Otherwise as today (one
  request at a time, ≥2 s apart, backoff on 429 and errors, User-Agent
  `manga-db-loader/0.1`). The endpoint is `https://ndlsearch.ndl.go.jp/api/sru`
  with:
  - `operation=searchRetrieve`, `version=1.2`;
  - `recordSchema=dcndl`, `recordPacking=xml`;
  - `query=isbn=<13 digits> AND dpid=iss-ndl-opac`.

  **Unverified:** the combination of `isbn=` and `dpid=` in one query. Capture
  one live reply (read-only) before writing the parser. Use it as the test
  fixture, with the request date in the module docstring
  (`~/.claude/rules/live-api-shapes.md`). The 山田J太 reply from 2026-12-08
  (creator query) shows the record shape.

- **Parsing:** each `dcterms:creator/foaf:Agent` gives:
  - the ID, from `rdf:about` matching
    `^http://id\.ndl\.go\.jp/auth/entity/([0-9]+)$`;
  - `foaf:name`;
  - `dcndl:transcription`.

  Agents without `rdf:about` are ignored.

- **Candidates:**
  - Every 個人 with no 典拠ID, in id order.
  - Their ISBNs come from the 体現形 reachable through `体現形_関連` (which
    includes contributions through contents; the spec delta says so too), oldest
    `publication_date` first (nulls last, then 体現形.id).
  - Every ISBN of the person is looked up, so a disagreeing ID in any book is
    seen (owner, 2026-12-12; this replaces "at most 3 requests per person,
    stopping at the first matching book"). Replies are cached for the run, so a
    book shared by co-creators costs one request, and a full run costs about one
    request per ISBN in the catalogue.
  - A person whose books have no ISBN is listed as "no ISBN to look up".
- **Match:**
  - A creator matches when NFKC(name) with spaces and commas removed, then
    casefolded, equals the same transform of `優先名称`.
  - Before matching and before the difference report, a trailing date qualifier
    is removed from NDL's name and transcription: a final
    「, 」 followed by a year, a hyphen and an optional year (「吉田, 桃子,
    1982-」 → 「吉田, 桃子」). NDL adds these only to tell namesakes apart, and
    the 2026-12-08 sample of 34 creators had none. The date is shown in the
    review line, but on its own it is not a difference.
  - Stop at the first book that has a matching creator.
  - Set the ID only when:
    - every matching creator on that book carries the same ID;
    - no matching creator on any book already fetched for this person carries a
      different ID;
    - no other 個人 holds that ID.
  - Every other outcome goes to review, with the IDs, names and ISBNs found.
- **Differences reported** (review, never applied): `foaf:name` ≠ `優先名称`
  (exact comparison, so the comma form counts) and `dcndl:transcription` ≠
  `優先名称の読み`. An agent with no `dcndl:transcription` (NDL records no
  reading for a Latin-only name: FLOWERCHILD, entity `001261422`, checked
  2026-12-08) is not a reading difference.
- **Writes:**
  - One transaction per person, retrying on `40001`.
  - Only `UPDATE 個人 SET 典拠ID = … WHERE id = … AND 典拠ID IS NULL`.
  - Setting 典拠ID does not make the 著者 loader treat the row as owner-edited
    (`KEPT_EDITED`): the ledger compares only the columns in `Desired.values`,
    and 典拠ID is not one of them (builder check). A regression test pins it.
- **Failure:** if NDL cannot be reached, print a message, change nothing
  further, and exit 0.

## Documentation and the ADR

- **ADR-009 "Creator authority records"** (Status: Proposed):
  - It supersedes ADR-001 §7 and amends ADR-001 §10. ADR-001 gets pointer lines
    at both sections.
  - It covers the authority/printed-form split, readings in NDL's sets with the
    katakana-character rule, comma form, linked pen names, circles as records,
    and the 典拠ID-by-ISBN lookup.
  - It is cited from `COMMENT ON` for the domain, 体現形_著者名 and
    個人と個人との関連.
- **Glossary rows, with sources:**
  個人と個人との関連, 別名, 典拠ID and サークル. (著者名の読み needs no row: the
  column is named 読み, which is sourced.) Revise 優先名称の読み's definition.
  Do not guess a source: if none is found for a term, ADR-008 says that name
  stays English. Report it.
- **`docs/domain/bibliographic-data.md`:** NDL's reading rules (four character
  sets, comma form) and how authority URIs appear in DC-NDL records.
- **`docs/domain/source-access.md`:** NDL's access behaviour as observed (the
  429 of 2026-12-06, the 429 body captured on 2026-12-08 and the SRU reply of
  2026-12-11); no terms-of-use page is read, so no published limit is recorded.
- **Owner's Airtable instructions** go in `deploy/README.md` beside step 11,
  with a comment on #54. They cover:
  - splitting combined records and moving their work links;
  - adding the 別名 self-link;
  - converting 著者.サークル to a link;
  - adding サークル.ヨミ;
  - comma form typed by hand only for the names the loader cannot split;
  - the three readings in decision 3.

  Then re-export the schema.

- **CLAUDE.md:** add `mise run load:authority` to Commands, and update the
  katakana CHECK line in `.claude/rules/schema.md` to mention `name_reading`.

## Tests

- **pgTAP:**
  - a new `supabase/tests/0NN_creator_authority.test.sql` for the
    creator-authority delta;
  - person-reading scenarios where the current 個人 tests live;
  - 040_credits rewritten for 体現形_著者名 and `体現形_関連`, including the
    sibling-体現形 pitfall and a deferred-trigger case (delete and re-insert a
    credit in one transaction);
  - the 000_harness natural-key and FD checks must pass without new exemptions.
- **pytest:**
  - `tests/load/test_people.py` (readings, NFKC, comma form, ／, and the
    comma-form derivation, using the prototype's real cases: success, override,
    one unit, undecidable, long-vowel surnames such as ITOU and SATOU, kana
    given names, swapped romaji);
  - pen-name and サークル tests (a one-sided link, a link made from both sides,
    a circle with no members, a member circle without a reading, サークル
    still a text field);
  - `tests/load/test_authority.py` against the live fixture, plus synthetic
    variants (a conflicting ID, a non-NDL record, an ID already taken, a reading
    difference, NDL down, the KEPT_EDITED check).
- **Scenario mapping:** every scenario in the four deltas maps to a test before
  the change is verified (workflow).

## Left to the builder

- Module boundaries in the loader: aliases and circles may share a file or not.
- Constraint, index and trigger names, per ADR-008.
- The exact report wording.
- Whether `is_credited_on_manifestation` is SQL or PL/pgSQL (built as SQL).
