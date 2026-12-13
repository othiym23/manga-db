# Proposal: doujinshi

## Why

The trip's main purpose is Comiket 109 (ADR-003 roadmap, amended 2026-12-12),
yet no 同人誌 reaches Postgres. The loaders skip the Airtable 同人誌 table, and
the Postgres `同人誌` table is a placeholder from the early schema. It has free
text where a circle and an event belong, and no natural key (#18; exempted in
`000_harness.test.sql` until this change). The #66 checkpoint is met: the
loaders run on euterpe and the discovery worker runs daily. The shopping PWA
(#83), the main pre-trip deliverable, comes after this change, and everything
must be done by 2026-12-24. So this change must be small. It should do what
Comiket shopping needs and leave the rest for after the trip.

## What Changes

### Core: must land before the PWA

1. **同人誌 gets a natural key (#18)**, and its key exemption is removed from
   the harness. Which columns form the key is owner question 2. _Size: S, about
   2 hours, with the schema work in item 3._
2. **同人誌 links サークル.** The free-text `circle_name` gives way to a link to
   the サークル rows that `adopt-creator-authority` loads. A doujinshi may name
   no circle, or (if the owner confirms; question 3) more than one. A missing
   link is a missing row, never a NULL (ADR-006). _Size: S, about 2 hours._
3. **The event relation (#65).** An event series (COMIKET, COMITIA, …) and an
   event (series plus its number, with date and venue as needed) replace today's
   `events` table and `同人誌.event_name`. A 同人誌 links at most one event: one
   sold only online or through shops has none. _Size: M, half a day with the
   pgTAP tests and `manga.sql`._
4. **Airtable 同人誌 loads.** A new loader step loads each record as one
   同人誌 and its 個別資料 (the exclusive FK, ADR-001 §4). It loads the サークル
   links, the title, the publication date, the content rating, the purchase link
   and the notes. It also parses the `Event` text into series and number (`C107`
   → COMIKET 107, `コミティア150` → COMITIA 150), reporting what it cannot parse
   rather than dropping it. Re-runs follow the existing ledger rules. _Size:
   M–L, about a day._ It is blocked by owner question 1: the Airtable table has
   **no status field**, so nothing says whether a doujinshi is owned or wanted.
5. **The four records the owner moved from 紙単行本** (YORITA Miyuki's
   彼女のくちづけ 感染するリビドー ①–③ and あのこがわたしを女にする) load as
   同人誌. The loader already reports them "gone from Airtable; kept in
   Postgres", so their old 体現形, 巻 and 個別資料 stay on euterpe and would
   duplicate the new 同人誌. They have to be removed, by the loader or by hand
   (question 6). _Size: S, about 2 hours._
6. **A read surface for the PWA (#21).** The owner at `aal2` can list wanted
   doujinshi (title, circle, event, status) and look up whether a doujinshi or
   circle is owned, by title or circle name, because doujinshi have no ISBN.
   Whether this is a view beside `purchase_list` or rows within it is
   question 4. _Size: S–M, half a day._

**Core total:** about 3 working days, plus the four gates. To leave the PWA a
week, it has to be implemented by about 2026-12-17.

### Cut line A: take only if the core lands early (by about 2026-12-17)

7. **The Series link.** Airtable `Series` (→ 作品) fills `同人誌.著作_id`, which
   already exists, from the 作品 → 著作 ledger. Records with more than one
   Series are reported. _Size: S, about 2 hours._ It is cheap, but shopping
   doesn't need it.

### Cut line B: after the trip (new sub-issues of #66)

8. **Credits through 作家.** Airtable `作家` (→ 著者) becomes `同人誌_関連` rows
   to 個人, with the credited name. Function terms and pen-name handling need
   their own design against ADR-009. _Size: M._
9. **Covers.** Airtable `Cover` attachments go to the `doujinshi_cover_image`
   bucket as `同人誌_書影` rows, and the Storage check covers them. These are
   Airtable attachments, so #74 (choosing an outside cover source for 体現形)
   does not block loading them. #74 does decide how the PWA shows covers, so
   they wait for the PWA's design. _Size: M, since the attachment and Storage
   code from the 紙単行本 step can be reused._
10. **Event detail beyond series and number:** the C109 catalogue as a 雑誌, and
    the organisers' NDL authority records (コミックマーケット準備会 00542776,
    コミケット 00288767; #65).

**Recommendation:** commit to the core (1–6) and nothing more. Take cut line A
only if the core passes Gate 4 by 2026-12-17. File cut line B as sub-issues of
#66 at Gate 1. If question 5 adds circle placements for C109, they replace item
6 in the core, not join it.

## Capabilities

### New Capabilities

- `catalog/doujinshi`: the 同人誌 entity. It covers the natural key,
  the サークル
  link, the event series and event relations, the 同人誌 ↔ 個別資料 rule and the
  read surface.

### Modified Capabilities

- `ingestion/airtable-loaders`: the requirement "Each source record has one
  defined target" gains 同人誌. A new requirement covers parsing `Event`, with
  unparseable values reported. "Pen names and circles load as links" gains the
  同人誌 → サークル link. The spec's Purpose names 同人誌.
- `platform/api-access`: the owner at `aal2` reads the new doujinshi surface,
  and other roles cannot.
- `catalog/collection-model`: only if question 4 puts wanted doujinshi into
  `purchase_list`, which today joins 体現形 only.

`openspec validate doujinshi --strict` cannot pass until these spec deltas are
written. Gate 1 approves this proposal first.

## Impact

- **Schema:** one or two migrations. They reshape `同人誌`, replace `events`
  with the event series and event relations, add the 同人誌 ↔ サークル link,
  drop `circle_name` and `event_name`, and add the read surface and its grants.
  They also bring pgTAP tests, a harness change (the 同人誌 key exemption is
  removed) and a regenerated `manga.sql`. `同人誌` is empty on euterpe, so the
  reshape moves no data.
- **Loaders:** a new step in `scripts/load/` (beside `circles.py`), added to
  `STEPS` after サークル. Following CLAUDE.md, re-export and diff
  `airtable_schema.json` before writing it: the owner may have added a status
  field.
- **Deploy:** `deploy:migrate`, then `mise run load -- --only 同人誌` on
  euterpe, plus removing the four moved records (item 5).
- **PWA (#83):** builds on item 6.

## Relies on / affects

- **ADR-001 §4:** 同人誌 is a separate entity, with the exclusive FK
  on 個別資料.
- **ADR-003:** the roadmap, its 2026-12-12 amendment and #66's checkpoint.
- **ADR-005:** a new migration; `manga.sql` regenerated.
- **ADR-006:** the natural key, a missing link as a missing row, and `FD:`
  lines.
- **ADR-007:** loader and API writes at SERIALIZABLE.
- **ADR-008:** every new Japanese identifier needs a sourced glossary row (see
  question 7).
- **ADR-009 §5:** circles are records with members, and a circle may exist
  without 同人誌.
- **`docs/domain/glossary.md`:** 同人誌 and サークル (rows exist, `unverified`).
- **`docs/domain/source-access.md`:** メロンブックス blocks non-JP IPs. Nothing
  here fetches it.
- **Issues:** #66 (change issue), #65, #18, #21, #83, #74, #54 (Airtable data
  fixes).

## Non-goals

- Fetching doujinshi data from Comiket's web
  catalogue, メロンブックス, とらのあな
  or BOOTH. The owner picks circles from the catalogue by hand.
- Discovery for doujinshi. The worker stays ISBN- and NDL-based.
- Editing doujinshi from the app. That is #83's design.
- Cut line B (credits, covers, event detail), and cut line A unless the core
  lands early.
- 団体 as creators, which ADR-009 keeps out of scope.

## Open questions (blocking design, most important first)

1. **Status:** the Airtable 同人誌 table has no status field. Should every
   loaded doujinshi be one owned copy (`shelved`?), or will you add a status
   field in Airtable before the load?
2. **Natural key (#18):** is (title, event) enough, with "no event" counted as a
   value? Or must it also include the circle or the publication date (for
   reprints, or the same title at another event)?
3. **Circles per doujinshi:** can one doujinshi have several circles (a 合同誌
   from two circles), or at most one?
4. **Shopping list (#21):** should wanted doujinshi show in `purchase_list` with
   the books, or in a separate doujinshi list in the PWA?
5. **Comiket placements:** do you want each circle's C109 placement (day, hall,
   space) recorded so the PWA can sort circles to visit? Or do you keep that in
   the Comiket web catalogue? (+M if yes, and it needs a glossary term.)
6. **The four moved records:** may the change delete their old 体現形, 巻 and
   個別資料 on euterpe, or will you delete them?
7. **Names for the new tables (ADR-008):** may the event relations take English
   names (`event_series`, `event`)? A Japanese name needs a sourced glossary row
   first, and the candidates are unsourced so far: 即売会 or 同人誌即売会 for
   the event, 回次 for its number, and 開催日 and 開催地 for its date and venue.
   One possible source is NCR2018's treatment of events (会議, 催し)
   as 団体 with a
   回次, date and place, which would need checking and citing.
8. **Content rating:** keep Airtable's `All ages` / `R-15` / `R-18` as a fixed
   CHECK list or enum, or leave it free text as today?
