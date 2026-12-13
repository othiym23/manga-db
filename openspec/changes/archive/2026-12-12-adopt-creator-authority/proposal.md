# Proposal: Creator authority records (NDL model)

## Why

The airtable-loaders dry run (2026-12-07, #54) skipped 9 著者. Their Airtable
readings follow NDL practice: ヤマダJタ, マポロ３ゴ, U35's ウミコ. The schema
rejects them because `個人.優先名称の読み` allows katakana only.

Fixing that one column would leave the rest of the person model short of what
NDL does:

- Pen names are a `text[]` on 個人, not linked authority records.
- Circles are another `text[]`.
- The name as printed is stored per credit, not per book.
- There is no link to NDL's authority data.
- Readings can't take NCR2018/NDL comma form (#29).

The owner prefers to settle names once, before the first real load, rather than
load katakana stand-ins and restore them later. The trip schedule has room for
it (owner, 2026-12-08).

## What Changes

- **Readings follow NDL.** NDL's rules are in 「読みの基準（2021年1月）」 and
  個人典拠 §3-2-2.
  - A 個人's 優先名称の読み may contain katakana, Latin letters, Arabic numerals
    and symbols. It is never empty, and it must contain at least one katakana
    character, so katakana is used wherever a name has a spoken reading.
  - Title readings keep the katakana-only domain.
- **Comma form.** A name with a family/given structure is recorded as
  「姓, 名」 in 優先名称, its reading and its ローマ字読み形. NDL's examples are
  「山田, J太」 / 「ヤマダ, Jタ」. A name without that structure is one unit, as
  イチロー is. The loader derives the comma form from romaji written
  「SURNAME Givenname」, splitting the name and reading to match, and lists each
  split for review; names it cannot split are skipped and reported, and only
  those are typed in comma form by hand. This resolves #29.
- **Pen names are separate 個人, linked to each other** (NDL 個人典拠 §5-1).
  - A new 個人と個人との関連 table links two 個人 as 別名, once per pair.
  - **BREAKING:** `個人.pseudonyms` is dropped.
- **Circles become records.**
  - A new サークル table has a name, a reading (the same rules as a person's)
    and URLs. A new 個人_サークル table records membership.
  - **BREAKING:** `個人.circle_names` is dropped.
  - `同人誌.circle_name` stays as it is until the doujinshi change.
- **The name as printed is recorded per book.**
  - A new 体現形_著者名 table holds 著者名 and 著者名の読み for one 個人 on one
    体現形, using JPRO's terms. Its reading is katakana only, as JPRO requires.
  - A row exists only where the printed name differs from the 優先名称.
  - **BREAKING:** `関連.credited_name` is dropped. Derived credit views take the
    printed name from the new table.
- **NDL 典拠ID.**
  - 個人 gains an optional, unique 典拠ID.
  - A new command, `mise run load:authority`, fills it in. For each 個人 without
    one, it looks up the NDL-catalogued records of their 体現形 by ISBN (NDL
    Search SRU, `dpid=iss-ndl-opac`, DC-NDL). It takes the creator's authority
    URI only when the name matches and there is no conflict.
  - It reports where NDL's name, reading or comma form differs from the record,
    and never rewrites Airtable-sourced values. The owner fixes Airtable, which
    stays the source of truth.
- **Loader changes for Airtable's 著者 and サークル.**
  - A new 著者 self-link field, 別名, becomes 個人と個人との関連.
  - A 名前 that still holds several names (「クズシロ／カツラギハジメ」) is
    skipped until the owner splits it in Airtable.
  - 著者's サークル text field becomes a link to the サークル table.
  - サークル records gain a ヨミ field. A circle lacking a reading is skipped.
    Every other circle loads, with or without members or 同人誌 (owner,
    2026-12-12).
  - The `doujinshi pseudonym` field is no longer read.
- **レーベル load under their spine text** (folded in 2026-12-12). The loader
  named each シリーズ by `imprint name`, falling back to `spine text`, and keyed
  it on that name, so five pairs of distinct labels that share an imprint name
  were merged (BIG COMICS and BIG COMICS SPECIAL, KADOKAWA and 角川書店, …), and
  their volumes linked to the wrong label. The シリーズ name is the spine text,
  as the NCR2018 change decided and the column comment says. `imprint name` is
  still read for the 版型 of 文庫 imprints.
- **A new ADR** supersedes ADR-001 §7 (circles and pen names as attributes) and
  amends ADR-001 §10 (katakana readings).

## Capabilities

### New Capabilities

- `catalog/creator-authority`: pen names as linked 個人, circles and membership,
  and the NDL 典拠ID.

### Modified Capabilities

- `catalog/collection-model`: "A person's preferred name and its reading". This
  covers NDL's character sets, at least one katakana character, and comma form.
- `catalog/credits`: "Name as credited" becomes the name as printed on a
  体現形, with its reading.
- `ingestion/airtable-loaders`: new requirements for loading pen names, circles
  and NDL-form names, and for the `load:authority` lookup.

## Impact

- **Schema.** New migrations for:
  - a reading domain for names, kept separate from `katakana_text`;
  - 個人.典拠ID;
  - the tables 個人と個人との関連, サークル, 個人_サークル and 体現形_著者名;
  - dropping 個人.pseudonyms, 個人.circle_names and 関連.credited_name;
  - the derived credit views `巻_関連` and the per-person views.

  `manga.sql`, the pgTAP suites, and the `000_harness` natural-key and RESTRICT
  checks need updates.

- **Loaders.** `scripts/load/people.py` (readings, comma form, 別名, サークル),
  a new `scripts/load/authority.py`, and the CLI, mise tasks and tests.
- **Owner's Airtable work before the next load** (done 2026-12-11):
  - split combined pen-name records;
  - add and fill 著者.別名;
  - convert 著者.サークル to a link field;
  - add サークル.ヨミ;
  - write romaji as 「SURNAME Givenname」 where the name has a family/given
    structure (the loader splits all three fields), and type comma form by hand
    only for a name the loader reports it cannot split.

  The method goes in `deploy/README.md` and #54.

- **No deployed data is affected.** euterpe has no loaded 個人 rows yet.

## Non-goals

- Corporate bodies (団体) as creators. Group names are 個人, as NCR2018 allows
  (see the open question in design.md). 出版社 stays its own table.
- Variant names (異形名称) beyond the printed forms that 体現形_著者名 records.
- Fetching NDL authority records themselves (`id.ndl.go.jp`). The lookup reads
  the authority URI carried by catalogue records.
- A JPRO/ONIX export, or a separate katakana-only reading on 個人.
- Doujinshi credits (`同人誌_関連.credited_name`, `同人誌.circle_name`) and
  cleaning up the circle data. Both wait for the doujinshi change.
- Rewriting existing access points. They stay sticky, and none is deployed yet.

## ADRs and domain docs

- **Relies on:**
  - ADR-001 §1 and §6 (hierarchy, credits at levels)
  - ADR-004 and ADR-008 (naming authority, language)
  - ADR-005 (migrations)
  - ADR-006 (normalization, no NULL relationships)
  - ADR-007 (SERIALIZABLE)
- **Affects:**
  - ADR-001 §7 (superseded) and §10 (amended) — through a new ADR
  - `docs/domain/bibliographic-data.md` (NDL reading rules and the SRU authority
    link)
  - `docs/domain/glossary.md`
  - `docs/domain/source-access.md` (NDL access terms found on 2026-12-07)

## Japanese identifiers

| Identifier                   | Glossary entry                         | Status                                |
| ---------------------------- | -------------------------------------- | ------------------------------------- |
| 個人, 優先名称               | existing                               | ok                                    |
| 優先名称の読み               | existing; definition says katakana     | update the definition to NDL's rule   |
| 典拠形アクセス・ポイント     | existing                               | ok                                    |
| 関連指示子                   | existing                               | ok                                    |
| 個人と個人との関連           | missing (NCR2018 relationship chapter) | add, with its source                  |
| 別名                         | missing (NDL 個人典拠 §5-1 example)    | add, with its source                  |
| 典拠ID                       | missing (Web NDL Authorities)          | add, with its source                  |
| サークル                     | missing (no NCR2018 term)              | add, as a trade term, citing a source |
| 著者名                       | existing (JPRO 【著者名】)             | ok                                    |
| 著者名の読み                 | 著者名ヨミ exists; ADR-008 sets 読み   | add the column form                   |
| 体現形_著者名, 個人_サークル | compound names of existing terms       | follow ADR-008's join-table naming    |

Adding the missing glossary rows, with sources, is an implementation task.
