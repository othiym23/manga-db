# Domain knowledge: Japanese publishing and bookselling

Last verified: 2026-12-13

This directory explains how the Japanese publishing industry works, independent
of this system. It serves three purposes:

1. It is the source of truth for terminology. `glossary.md` decides Japanese
   identifiers in the schema and Japanese labels in the UI.
2. It supplies background that specs and ADRs cite instead of restating.
3. It is the owner's study material for working in the industry.

## Curation rules

- **Claude drafts, the owner approves.** New or substantially revised files
  carry `Status: draft` at the top until the owner changes it to
  `Status: reviewed (YYYY-MM-DD)`.
- **Cite everything.** Every non-obvious factual claim gets a source link.
  Prefer primary sources: JPO/JPRO
  (出版情報登録センター), 日本図書コード管理センター, ISBN agency publications,
  NDL, 日本出版インフラセンター (JPO), distributor and publisher documentation,
  statutes, and 公正取引委員会 rulings. Use secondary sources (news, Wikipedia,
  blogs) only to find primary ones, or label them as secondary.
- **Mark uncertainty.** Use `> **Unverified:**` callouts for claims you couldn't
  confirm. Don't smooth over gaps.
- **Japanese first, then English.** Introduce a term as 用語 (ようご, _gloss_)
  on first use in each file, and add it to `glossary.md`.
- **Describe the world, not the system.** A file here never says what this
  database does. If a fact drives a design decision, the ADR cites the file.
- **Date your facts.** Industry infrastructure changes (openBD v1 was announced
  as ending in 2023 but still answered in December 2026; Amazon PA-API was
  retired in May 2026). Put an "as of" date on anything about services, APIs, or
  market structure.

## Planned topics

The status column tracks research progress. Files are created when their
research starts, not before.

| File                      | Scope                                                                                                                             | Status      |
| ------------------------- | --------------------------------------------------------------------------------------------------------------------------------- | ----------- |
| `glossary.md`             | 用語集: every Japanese term used in the schema, specs, or UI, with reading, gloss, definition, and source                         | drafted     |
| `identifiers.md`          | ISBN-13, 日本図書コード, Cコード (販売対象・発行形態・内容), 書籍JANコード, 雑誌コード / 定期刊行物コード, ASIN/JAN for digital   | draft       |
| `bibliographic-data.md`   | JPRO and its fields, ONIX for Books (JP usage), NDL Search / DC-NDL, openBD status, 書誌 terminology                              | draft       |
| `formats-and-editions.md` | 判型 (B6, A5, 新書判, …), 単行本 / 文庫 / 新装版 / 愛蔵版 / 完全版, 特装版・限定版, レーベル vs. 叢書 vs. 出版社, 雑誌 vs. ムック | not started |
| `distribution.md`         | 取次 (日販, トーハン), 委託販売, 再販売価格維持制度, 返品, 配本, 発売日 vs. 搬入日, 書店 operations                               | not started |
| `manga-production.md`     | 連載 → 単行本 pipeline, 掲載誌, 編集部, レーベル structure at major manga publishers, 電子書籍 distribution                       | not started |
| `doujinshi.md`            | 同人誌即売会 (コミックマーケット, COMITIA), サークル, 委託販売 at 同人ショップ, 成年向け labeling                                 | not started |
| `source-access.md`        | Which publisher and retail sites refuse access from outside Japan or from automated clients, with dated observations              | draft       |
| `classification.md`       | How libraries (NCR2018, NDL) and the trade (Cコード, 成年コミック, stores) classify manga by audience, genre and form             | draft       |
| `industry-it.md`          | Industry IT initiatives: JPO/JPRO, 出版VAN, 書店 inventory sharing, RFID trials, publisher-distributor data exchange              | not started |

## How research gets done

Research needs no OpenSpec change. Each topic goes through these steps:

1. **Find the primary documents first.** Download the governing PDFs or pages
   (manuals, code tables, specs) to the session scratchpad and extract the text
   with `pdftotext -layout` or `-raw`. Hand those files to the research agent.
   Don't let the agent work from search-result snippets.
2. **Draft from the documents.** One topic per pass, using
   `ed3d-research-agents:internet-researcher`. Code tables and field names are
   copied from the document, never paraphrased, and cited with a page or section
   number. A table cell that can't be traced says `not found`.
3. **Verify before accepting.** The orchestrating session spot-checks the draft
   against the extracted primary text: every code table, every worked example
   (recompute check digits with a script), and every Japanese reading. Send
   widespread or structural errors back for a revision pass, with the exact
   corrections and source locations. Patch isolated errors you have verified
   directly.
4. **Merge the glossary.** New terms go into `glossary.md` as `unverified`.
5. **Owner review.** The owner changes the file to `Status: reviewed`. Glossary
   rows are verified through the change issue's checklist (`docs/workflow.md`,
   Gate 4); outside a change, the owner flips them to `verified` or names them
   for Claude to flip.

**Why:** in the first research round (2026-09-30), drafts written from search
snippets contained confident errors:

- invented DC-NDL element names
- wrong Cコード tables
- wrong katakana readings
- a fabricated "NDL convention" copied from this project's own CLAUDE.md
