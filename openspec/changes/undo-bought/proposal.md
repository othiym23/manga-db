# Proposal: undo-bought

**Light path** (docs/workflow.md § The light path): the proposal, the spec
deltas, a short `design.md` and `tasks.md` are approved together at one gate. No
`plan.md`. No NDL request.

## Why

「購入済みにする」 (doujinshi-entry part one, #479) marks a 同人誌 copy
`purchased` with a purchase date, and the app can't take it back. On 2026-12-23
the owner's Gate 4 test copy needed a database command
(`UPDATE 個別資料 SET status = 'want', purchase_date = NULL …`), and
deploy/README § 32 says "undoing that needs Studio". Studio fixes are a bridge,
not a workflow. At Comiket 109 (2026-12-29 to 31) a mistaken tap, noticed
minutes or hours later and possibly offline, must be put right on the phone
(#482).

## What Changes

- **「買いたいに戻す」 (English "Back to Want")** on an owned 同人誌 that has a
  `purchased` copy, in circle browsing and in title search's 同人誌 results. One
  tap puts the copy back to `want` with no purchase date (design D1–D3).
- **A server function** does it in one call: only for a 同人誌 copy, only from
  `purchased`, and never for a copy on a 購入 (bought at 会計); a repeat writes
  nothing (D4). Owner-only, as entering a 同人誌 is.
- **Queued, kind `unbought`,** so the pending and attention lists name it. If
  the `bought` write it undoes is still waiting to be sent, the undo drops that
  write instead (D5).
- Not on a 同人誌 still waiting to be sent, nor on a `shelved` copy (Airtable
  loads 同人誌 as `shelved`), nor on a book copy.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: ADDED "A 同人誌 marked bought is put back to 買いたい".
- `catalog/doujinshi`: ADDED "A 同人誌 copy's purchase status is undone in one
  call".
- `platform/api-access`: ADDED "Only the owner undoes a 同人誌 bought".

All three are ADDED: no current requirement changes. **Overlap:**
doujinshi-entry (active; part one merged as #479) ADDS "A held 同人誌 is marked
bought at the event", which this change builds on but does not modify, so
docs/workflow.md § Two changes modifying one requirement does not apply.
doujinshi-entry should archive first, so the main spec holds 「購入済みにする」
before its undo.

## Non-goals

- Undoing a book copy's status, or a purchase recorded at 会計 (a 購入 with its
  receipt).
- Undoing an entry still waiting to be sent (D6).
- A toast after 「購入済みにする」 (D1).
- One 購入 per event day (#481). D7 records only how the undo should behave once
  it exists.
- Server-text translation for every refusal (#399 stays open; this change's own
  refusal is shown from labels).

## Relies on / affects

- ADRs: ADR-005 (migrations are the schema's source; `manga.sql` regenerated),
  ADR-003 (deployment via `deploy:migrate`).
- docs/domain/glossary.md: 買いたい (`status.want`, verified), 購入済み
  (`status.purchased`), 購入, 会計. No new Japanese identifier: the function and
  its keys use the existing column names.
- openspec/changes/doujinshi-entry/design.md D12 (「購入済みにする」, the
  `bought` kind), D15 (local rows).
- deploy/README § 32 (the "needs Studio" note is replaced by the app step).

## Impact

- `supabase/migrations/`: one new migration with `unmark_doujinshi_bought` and
  its GRANT; `supabase/tests/`: pgTAP; `manga.sql` regenerated.
- `app/shop/sync.js` (kind `unbought`: REPLAY, REAPPLY, SETTLED; the drop),
  `entry-form.js` (`unmarkBought` beside `markBought`), `search.js`
  (`renderCircles`, `renderResults`), `app.js` (click handlers,
  `attentionText`), `i18n.js` (two labels). `mise run shop:version`.
- Tests: bun in `tests/app/test_shop_entry.py` (or a sibling), stack tests in
  `tests/deploy/test_shop_doujinshi_entry.py`.
- Deploy: one migration (`deploy:migrate`), then `deploy:sync`.
