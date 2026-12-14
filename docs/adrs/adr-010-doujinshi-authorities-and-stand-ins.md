# ADR-010: Doujinshi term authorities, stand-in records and loanwords

**Status:** Accepted **Date:** 2026-12-13, accepted 2026-12-14 **Change:**
`doujinshi` **Applies:** ADR-008 §1–§3 **Amends:** ADR-006 §3, ADR-008 §5

## Context

Doujinshi sit outside the trade that NDL and JPRO standardize. Neither has terms
for sale events or circle placements, though NCR2018 treats an event as a 団体
and NDL catalogues events that way (`docs/domain/doujinshi.md`, "Controlling
authorities"). ADR-008 orders sources as standard, then trade standard, then
attested usage, but doesn't say which usage source wins for this field.

Doujinshi also often print no circle, and the owner records books before having
a copy to check. The 同人誌 natural key needs a circle (owner, Gate 1 Q2: title,
サークル and event). ADR-006 §3 says a missing relationship is a missing row,
with "not yet known" kept in a review table, never a NULL. That leaves no circle
for the key to name.

ADR-008 §5 bans romanized Japanese from English identifiers (`doujinshi` is not
English). But the English for the doujinshi want list has no good native word,
and English-speaking fandom uses "doujinshi" and "doujin" as ordinary words.

## Decision

1. **Authorities for doujinshi and event terms**, in ADR-008's order:
   1. NCR2018 第8章 for an event's attributes (回次, 開催地, 開催年);
   2. JPRO for the adult designation (【成人指定】, B0610);
   3. コミックマーケット準備会's published documents (申込書セット, アピール,
      マニュアル) for doujinshi trade usage (即売会, 頒布物, 配置場所, 参加日,
      成年向け). Other events' usage is checked against them where it differs.

   Approved by the owner, Gate 1 round 2, 2026-12-13.

2. **Stand-in records.** Where a key needs a link that the source can't supply,
   the schema may seed a fixed stand-in row in the target table, marked in a
   side table. The first use is the circles **unknown** (no copy yet to check)
   and **unlisted** (none printed). A stand-in:
   - has a bracketed name and access point, as NCR2018 brackets supplied
     information;
   - is never deleted or renamed, and takes no part in authority work (no
     members, no lookups, no merging);
   - is linked alone: a row linked to a stand-in links nothing else of that
     kind.

   - stores its name in the schema's language (Japanese) and uses it in keys,
     and may carry an English display name on its side-table row for the app to
     choose (owner, Gate 2: `[unknown]`, `[unlisted]`).

   Replacing a stand-in with the real target is an ordinary edit, and rebuilds
   the key.

3. **同人誌 and 同人 are loanwords.** `doujinshi` and `doujin` may appear in
   English identifiers, as in `doujinshi_purchase_list` (owner, Gate 2,
   2026-12-13): they are effectively loanwords in fandom. This is an exception
   to ADR-008 §5 for these two words only. Other romanized Japanese stays
   banned, and a Japanese identifier still writes 同人誌.

## Alternatives considered

- **For the authorities: one usage source per term, chosen case by case.**
  Rejected: terms from different events would conflict, and Comiket's documents
  are dated, public and consistent from one edition to the next.
- **For missing circles: a NULL circle.** Rejected by ADR-006 §3.
- **No link, plus a review table** (ADR-006 §3's pattern). Rejected: the key
  would lack a circle, and the PWA would need a second path for books without
  one.
- **A boolean column on サークル.** Rejected: a column on every circle for two
  rows, where ADR-006 prefers a side table.
- **For the want list's name: an English paraphrase**
  (`self_published_purchase_list`). Rejected by the owner as stilted, when
  fandom's own word is in English use.

## Consequences

- Two different books with the same title, circle (or stand-in) and event share
  a base key; the second gets a numeric qualifier, as for 著作 and 個人, and the
  doujinshi loader keeps it stable and reports it.
- Other places where a source omits a required link (a magazine issue with no
  printed number, say) can use the same pattern, rather than a NULL.
- The naming check, if it ever learns to spot romanization, must allow
  `doujinshi` and `doujin`.
- Glossary rows for the doujinshi terms cite the sources above, and stay
  `unverified` until the owner checks them.
