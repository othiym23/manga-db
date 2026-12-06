# ADR-008: Naming authority and one language per name

**Status:** Accepted **Date:** 2026-12-06 **Change:** `apply-naming-rule`
**Supersedes:** ADR-004

## Context

ADR-004 made NCR2018 the naming authority for the taxonomy of published
materials, put trade terms (JPRO, JPO-ONIX, Cコード) second, and said: "Never
invent a term. An identifier stays English (snake_case) until
`docs/domain/glossary.md` has a row for it with a source."

Two things went wrong in practice:

- **"Source" was read as "a standard".** Words like 連載中, 完結 and 打ち切り
  are in ordinary use: publishers print them on series pages, and dictionaries
  define them. No cataloguing standard defines a serialization status, so
  `source-glossary-identifiers` renamed 連載状況 to `serialization_status` and
  added a label table to show the Japanese words again. That name was the only
  English one among the Japanese attributes around it, and the English said
  nothing useful to a reader except "no standard covers this".
- **Ordinary words had no path.** Most names that mix languages mix a domain
  noun with an ordinary word (check, summary, review, applied). Under ADR-004
  they could only become English, which would spell 体現形 as "manifestation" in
  some names and 体現形 in others.

The owner also set a rule that ADR-004 lacked (2026-12-06): a name is all
English or all Japanese.

What "never invent a term" protects against is two failures: a term that looks
standard but isn't the standard's (the table called 付録, where NCR2018 says
付属・付加), and a term nobody uses (a coined compound or a literal
translation). Neither needs an English fallback for words in established use.

## Decision

1. **Standards first.** For the taxonomy of published materials (levels,
   carriers, roles, relationships), use NCR2018's term. Its Group 1 entities are
   著作, 表現形, 体現形 and 個別資料 (§0.3.1 a–d). This project adds 巻 between
   表現形 and 体現形 for a numbered volume, from NCR2018's 巻次 and
   複数巻単行資料 (付録D) and DC-NDL's volume (2-9). Role designators come from
   appendix C.2 and relationship designators from appendix C.1. (Unchanged from
   ADR-004 §1.)
2. **Trade standards next.** Where NCR2018 has no term, use a trade standard's:
   JPRO, JPO-ONIX, Cコード, the ISBN/JAN 手引き. (Unchanged from ADR-004 §2.)
3. **Established usage where no standard covers the concept.** Use a term in
   established use, and cite where it is attested: a general dictionary
   (精選版日本国語大辞典, 大辞林), or publisher and trade usage such as series
   pages that mark a work 完結. Never coin a term that no source shows in use. A
   standard's term outranks usage wherever the standard covers the concept.
4. **English only when nothing is attested.** An identifier is English
   (snake_case) only when no standard or usage source gives a Japanese term.
5. **One language per name.** Every schema identifier (table, view, view output
   column, column, function, type, domain, enum value) is all English or all
   Japanese. Exempt:
   - PostgreSQL's naming patterns for constraints, indexes, triggers and
     sequences, `<table>_<descriptor>_<suffix>` (`_pkey`, `_fkey`, `_idx`,
     `_key`, `_check`, `_seq`), when their table and column parts comply;
   - the project's affixes `_id`, `_fk` and `set_…_modified_at`;
   - controlled-vocabulary codes in Latin letters, such as ISBN and JAN, which
     may stand inside a Japanese name (書籍JANコード).

   Romanized Japanese (`doujinshi`, `tankoubon`) is not English and is not
   exempt.

   **Amended 2026-12-06 (`naming-rule-followups`):** function input arguments
   are identifiers too, since PostgREST shows them to RPC callers (owner
   decision, #37).

6. **Every Japanese word in an identifier has a glossary row** with its source,
   and the row records whether that source is a standard or usage, so a reader
   can tell an authoritative term from an attested one. A check enforces the
   rows and rule 5 (spec `tooling/schema-tests`).
7. **UI labels may differ from identifiers.** The table シリーズ (§2.10) is
   shown as 「レーベル」, and the glossary row records the mapping. (Unchanged
   from ADR-004 §4.)

   The two serve different readers. An identifier is read by people and tools
   that work with catalogue data, so it uses the standard's term: that keeps the
   schema aligned with NDL and JPRO records and keeps each term's meaning fixed.
   A label is read by someone shopping or browsing, so it uses the word they
   know. The words can disagree: in NCR2018, シリーズ is the publisher's line
   printed on the volume (MFコミックス), which the trade and readers call a
   レーベル; in everyday speech, シリーズ means the manga work itself. Labelling
   the column シリーズ in the UI would invite that everyday reading.

## Alternatives considered

- **Keep ADR-004 and amend it.** The owner chose a superseding record, so
  ADR-004 keeps the decision as it was made and this one carries the revision.
- **Keep the English fallback for anything a standard doesn't define.** This is
  ADR-004 as applied. It led to an isolated English attribute and a label table
  that existed only to undo it, and it would split domain nouns across two
  spellings.
- **Allow any reasonable Japanese word, unsourced.** This drops the protection
  against coined terms, and the glossary stops being a record of where each word
  comes from.
- **Japanese for client-facing names, English for internal functions.** It keeps
  internal names short, but splits 体現形 across two spellings in exactly the
  code that is read when debugging.

## Consequences

- 連載状況 and its values 連載中, 完結, 打ち切り and 休載 return as identifiers,
  cited to usage; `serialization_status_label` is dropped (`apply-naming-rule`).
- Ordinary words in names (要約, 確認 and the like) get glossary rows cited to a
  dictionary.
- The glossary distinguishes standard sources from usage sources, and the check
  covers every Japanese word in the schema.
- ADR-004's consequence that "some identifiers stay English for a while" now
  applies only where nothing is attested.
- ADR-004's status becomes "Superseded by ADR-008" when this ADR is accepted.
