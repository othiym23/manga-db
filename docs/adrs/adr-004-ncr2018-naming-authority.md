# ADR-004: NCR2018 as the naming authority for material taxonomy

**Status:** Superseded by ADR-008 (2026-12-06) **Date:** 2026-12-05 **Change:**
`adopt-ncr2018-collection-model`

## Context

Goal 1 renames the schema to the standard Japanese terms of publishing and
bookselling. Several vocabularies compete for the same concepts:

- NCR2018 (日本目録規則2018年版), the national cataloguing code, which NDL
  applies to its records;
- JPRO and JPO-ONIX, the publishing trade's registry and data format;
- colloquial trade usage, such as レーベル, which often has no codified
  definition.

Some trade terms are ambiguous inside a catalogue. In everyday use, シリーズ
means a manga work, while in NCR2018 it means a publisher's series printed on
the volume. Identifiers chosen ad hoc would drift. The owner, who is using this
project to learn the industry, wants standard terms and nothing invented
(2026-12-04).

## Decision

1. For the taxonomy of published materials (levels, carriers, roles,
   relationships), use NCR2018's term. Its Group 1 entities
   are 著作, 表現形, 体現形 and 個別資料 (§0.3.1 a–d). This project
   adds 巻 between 表現形 and 体現形 for a numbered volume, from
   NCR2018's 巻次 and 複数巻単行資料 (付録D) and DC-NDL's volume (2-9); NCR2018
   has no 巻 entity; its role designators come from appendix C.2 and its
   relationship designators from appendix C.1.
2. Use a trade term (JPRO, JPO-ONIX, Cコード) only where NCR2018 has none, for
   example 出版社 or 小売店.
3. Never invent a term. An identifier stays English (snake_case) until
   `docs/domain/glossary.md` has a row for it with a source.
4. User-interface labels may use the familiar trade term where it differs from
   the identifier. The table シリーズ (§2.10) is shown as 「レーベル」, and the
   glossary row records the mapping.

## Alternatives considered

- **Trade terms first.** They are what publishers and stores use, but many are
  colloquial and uncodified, and some collide with catalogue meanings.
- **English identifiers throughout, Japanese only in the UI.** This defeats goal
  1. The 2026-12-05 spike showed that Japanese identifiers work through
     PostgREST and Supabase's type generator, so there is no technical reason.

## Consequences

- Every new Japanese identifier needs a glossary row first, which slows naming
  but keeps it defensible.
- Some identifiers stay English for a while (`vocabulary`, `term`, `logotype`).
- The UI has to keep its own label table where identifier and trade term differ.
- Glossary rows drafted from secondary sources are to be re-sourced from the JLA
  text of NCR2018.
