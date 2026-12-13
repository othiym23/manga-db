# ADR-009: Creator authority records

**Status:** Accepted **Date:** 2026-12-11, accepted 2026-12-12 **Change:**
`adopt-creator-authority` **Supersedes:** ADR-001 §7 **Amends:** ADR-001 §10

## Context

ADR-001 §7 kept circle names and pseudonyms as attributes (`text[]` columns on
the creators table), and §10 required a katakana reading for every name. In
practice this lost information:

- A name as printed on one book (a pen name, a circle's credit) had no home
  except a free-text column on the credit.
- Pen names of one creator were unlinked strings, so a search for one name
  missed the others.
- A katakana-only rule flattens readings that NDL records in Latin letters,
  digits and symbols, and the owner has readings (U35, FLOWERCHILD) that no
  katakana rule can hold.
- Nothing tied a 個人 to NDL's own authority record.

NDL models each creator as an authority record (個人典拠) with a preferred name,
its reading and its 典拠ID. NCR2018 gives the vocabulary: 優先名称 (§6.1.1),
優先名称の読み (§6.1.5), 典拠形アクセス・ポイント (§21.1), and relationships
between persons, with 別名 as a designator (付録C.4 #C.4.1). The terms are in
`docs/domain/glossary.md`; NDL's reading rules are summarised in
`docs/domain/bibliographic-data.md`.

The owner set the decisions below at Gate 1 of the change, on 2026-12-08.

## Decision

### 1. Authority record and printed form are separate

A 個人 is the authority record: one 優先名称, its 優先名称の読み, its romanized
reading and its 典拠形アクセス・ポイント (the natural key, sticky). The name
printed on a particular 体現形 is kept per 体現形 and 個人 in `体現形_著者名`
(著者名 and its reading), not on the credit. `関連.credited_name` is dropped.
Where no printed name is recorded, the 個人's preferred name stands in. A
deferred constraint trigger proves that a printed name belongs to a person
credited on that 体現形, directly or through its 巻, 表現形, 著作 or contents.

### 2. Readings follow NDL's character sets

A 優先名称の読み uses NDL's four character sets (katakana, Latin letters, Arabic
digits, symbols), plus ー and ・. It must hold at least one katakana letter, so
a spoken reading is always written out (フラワーチャイルド, not FLOWERCHILD). It
holds no hiragana, kanji, full-width forms or half-width katakana. The loader
NFKC-normalizes a reading, converts hiragana to katakana and writes historical
kana as pronounced (NDL 「読みの基準」). Title readings keep `katakana_text`;
names use the new domain `name_reading`.

### 3. Comma form for family and given names

A name with family and given parts is written 「姓, 名」 (comma and one space)
in the name, the reading and the romanized reading alike (NDL個人AP ３－２－２).
A 個人 holds the comma in all three fields or in none, and at most once. The
loader derives the split where Airtable does not give it, and skips a record it
cannot split so that the owner adds the comma by hand. A function,
`romaji_display`, shows the romanized reading as 「SURNAME Givenname」.

### 4. Pen names are linked records

Each pen name is its own 個人. A table 個人と個人との関連 links two of them with
the relationship designator 別名 (NCR2018 付録C.4 #C.4.1), one row per unordered
pair (a unique index on the sorted pair), and a view `個人_別名` lists a
person's linked names in both directions. `個人.pseudonyms` is dropped.

### 5. Circles are records with members

A circle is a サークル row (a trade term, glossary) with its own reading,
romanized reading, 典拠形アクセス・ポイント and links (X, pixiv, BOOTH,
Melonbooks). 個人_サークル links members. A circle needs neither members nor
同人誌: a doujinshi may credit only its circle, a circle may be known from a
creator before any of its books, and a circle may be recorded ahead of an event
to visit its table (owner, 2026-12-12). A circle is not called 団体, which would
also cover 出版社. `個人.circle_names` is dropped. 団体 as creators on a credit
remains out of scope.

### 6. 典拠ID is found by ISBN and never guessed

`個人.典拠ID` (text, unique, 8 or 9 digits, nullable) is filled by
`load:authority`: for each person it looks up that person's books by ISBN in NDL
Search's SRU API and reads the creator's authority URI from the DC-NDL record.
It sets the ID only when one NDL record is enough and none of the records
checked disagrees, and the ID is not already held by another 個人. Differences
between NDL's name or reading and ours are reported and never applied. The
access point stays ours when an ID is set.

## Alternatives considered

- **Keep §7's arrays and add a text printed-name column.** Rejected: it leaves
  pen names unlinked and gives the printed name nothing to be checked against.
- **Hold the printed name on the credit, as `credited_name`.** Rejected: a
  credit is a role, and one 巻 with a 通常版 and a 特装版 has two printings, so
  the name belongs to the 体現形.
- **Katakana-only readings (ADR-001 §10 as written).** Rejected: NDL's readings
  use four character sets, and a katakana stand-in would replace a reading the
  owner wrote another way.
- **Foreign key from the printed name to one 関連 row.** Rejected: it ties the
  name to one role and cannot express a credit through contents.
- **Look up 典拠ID by creator name, or through id.ndl.go.jp.** Rejected: names
  return namesakes, and the JSON reply of id.ndl.go.jp is unverified.

## Consequences

- Four migrations follow, one capability each: name readings and 個人;
  個人と個人との関連; サークル and 個人_サークル; 体現形_著者名, the credit
  function, triggers and views. They cite this ADR as `ADR-009 §N` in
  `COMMENT ON`.
- ADR-001 §7 is superseded and §10 amended; each carries a pointer here.
- The Airtable restructuring (linked 別名, サークル as a link, サークル.ヨミ)
  and the readings the owner rewrites are documented in `deploy/README.md`.
- NDL data is reported, never applied: a wrong ID is worse than none, because
  nothing later re-checks it.
- The glossary rows for 個人と個人との関連, 別名, 典拠ID and サークル are
  `unverified` until the owner reviews them.
