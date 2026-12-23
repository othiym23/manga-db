# Design: undo-bought

**Gate approved by the owner on 2026-12-23 (light path: proposal, spec deltas,
design and tasks together).** All five recommendations
accepted: 「買いたいに戻す」 on the row in circle browsing and title search, no
pop-up; always back to 買いたい (an unsent mark is simply
dropped); 購入済み copies only; 「送信待ち」 copies get the button once synced;
a copy on a 会計 購入 is refused into 要確認, and #481 decides the
per-day 購入 case.

Light path. Every decision below is a proposal for the gate (#482 holds the
facts). Built on doujinshi-entry D12 (「購入済みにする」, kind `bought`) and D15
(local rows).

## Decisions

### D1. Where: a button on the owned 同人誌, no toast

「買いたいに戻す」 (English "Back to Want") on an owned 同人誌 with a
`purchased` copy, in circle browsing (`renderCircles`,
where 「購入済みにする」 already lives) and in title search's 同人誌 results
(`renderResults`, `source` `doujinshi`, which today shows only a status line).

| Approach                                        | For                                                                                                                                          | Against                                                                                                                                   |
| ----------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| **A. Button on the owned 同人誌** (recommended) | works minutes or hours later, offline, on any device, and for a copy entered as `purchased` by the form (the form's default on an event day) | one more button on an owned row                                                                                                           |
| B. Toast after 「購入済みにする」               | right where the mistake is made                                                                                                              | gone after a few seconds, so useless for a tap noticed later; the shop has no toast (「削除を取り消す」 is an in-row toggle, not a toast) |
| C. Both                                         | covers both moments                                                                                                                          | a new component for the case A already covers                                                                                             |

It acts as 「削除を取り消す」 does: the row's own button
flips, 「買いたいに戻す」
↔ 「購入済みにする」. No confirmation sheet: the undo is itself undone by
「購入済みにする」, whose sheet asks the date again.

**Which copy:** the first `purchased` copy in copy order, by the device's status
where it has one (as `doujinshiState` reads them). A `shelved` copy never offers
it: 本棚 is a later, deliberate state, and Airtable loads 同人誌 as `shelved`.

**Labels for #423** (the label-pass list): `unmarkBought` 「買いたいに戻す」 /
"Back to Want" (in the row's button slot, beside 「購入済みにする」 / "Mark
bought"); `unbought.onPurchase` 「購入に記録済みのため戻せません」 / "On a
purchase: can't be put back" (an attention line). 買いたい is the glossary's
verified `status.want`; 購入 is the glossary's purchase.

### D2. What it writes: always back to `want`

The copy goes to `want`, `purchase_date` to null.

| Approach                                           | For                                                                                                                               | Against                                                                                   |
| -------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| **A. Always `want`** (recommended)                 | the button says where it goes; works on every device and for copies the form entered as `purchased`, which have no earlier status | a copy marked bought from 未定 comes back 買いたい, one tap from 未定 in the entry form   |
| B. The prior status, recorded at mark time (local) | exact                                                                                                                             | known only on the device that marked it, and only for 「購入済みにする」, not for entries |

The one exception is D5's drop, where nothing reached the server: the copy keeps
the status it had.

### D3. Kind `unbought`, queued

`unmarkBought(row)` in `entry-form.js`, beside `markBought`, queues kind
`unbought` with payload `{id, label}`. sync.js gains `REPLAY.unbought` (D4's
function), `REAPPLY.unbought` and `SETTLED.unbought` (the copy is `want` in
`doujinshi_purchase_list` or 同人誌_一覧). Applied locally, the copy is set to
`want`; once a refresh has dropped it from `doujinshi_purchase_list` (purchased
copies leave it), the local apply adds its row back from the 同人誌_一覧 row, as
`applyEntry` builds one, so the card returns to the market at once.

`attentionText`: a 55000 refusal with HINT `changed_elsewhere` is shown as the
existing "changed elsewhere (購入済み → 買いたい; now …)" line; HINT
`on_purchase` as `unbought.onPurchase`, from labels, not the server's English
(the rest of #399 stays open).

### D4. A server function, not a PATCH

`unmark_doujinshi_bought(copy_id integer) RETURNS jsonb`
(`{"個別資料_id", "replayed"}`), SECURITY INVOKER, GRANT to `authenticated` only
(as `record_doujinshi`). In one statement's lock (`SELECT … FOR UPDATE`):

- no copy, or `同人誌_id` null: 22023;
- a `purchase_item` row for the copy: 55000, HINT `on_purchase`;
- `want` with null `purchase_date`: `replayed: true`, no write;
- any status but `purchased`: 55000, HINT `changed_elsewhere`, DETAIL the
  status;
- else `status = 'want', purchase_date = NULL`.

| Approach                                                            | For                                                                                                                                                   | Against                                                                                        |
| ------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| **A. Function** (recommended)                                       | refuses a 同人誌 copy bought at 会計 (a PATCH would leave a 購入 line pointing at a `want` copy), and a book copy; one GRANT; the refusal is testable | a migration, pgTAP, `manga.sql`                                                                |
| B. `replayStatus` PATCH, `purchased` → `want`, `purchase_date` null | no server code, as D12 chose                                                                                                                          | can't see `purchase_item`: the client can't tell a 会計 copy, and PostgREST can't filter on it |

D12 chose the PATCH because nothing could go wrong that the compare-and-set
missed; here a 会計 purchase can, since market cards offer 「カゴに入れる」.

### D5. Offline: drop the waiting `bought` write, under the sync lock

If the copy's `bought` write is still in the outbox, the undo takes the
`shop-sync` Web Lock with `ifAvailable`. Granted, it deletes that entry and sets
the local status back to the entry's `from` in one transaction: nothing is sent.
Not granted (a send is under way and may be sending it), it queues `unbought`,
which the outbox sends after the `bought` write, so the end state is the same.
Without Web Locks it always queues. A `bought` write already in attention is
left there.

### D6. Not on a 同人誌 still waiting to be sent

A 同人誌 entered as `purchased` and still local (D15) shows 「送信待ち」 as now,
with no 「買いたいに戻す」: its id isn't the server's yet, and changing the
queued entry would need the same lock dance on a different payload. Once sent,
the button appears. Proposed for the gate, since the form's default on an event
day is `purchased`.

### D7. Once a copy is a line on an event day's 購入 (#481)

The function refuses any copy on a 購入 (D4). When #481 adds one 購入 per event
day, recommended: the undo removes the copy's line from that day's 購入 (and the
購入 when it was the last line), because that line came from the same tap; a
till purchase with a receipt stays refused. #481's design decides; nothing is
specified for it here.

## Risks

- **A copy undone on one device while another marks it bought:** both are
  compare-and-sets on `purchased`/`want`; the later one lands in attention.
- **The drop races a pass started a moment later:** the lock is held across the
  read and delete, so a pass can't read the entry meanwhile.
