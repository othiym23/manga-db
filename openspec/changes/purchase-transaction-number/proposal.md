# Proposal: purchase-transaction-number

Change issue: #316 (an optional transaction number on the 会計 board, so
same-second receipts at one store both record). Follows #307, fixed by #308,
which asks the owner to change the seconds when two purchases clash. Related:
#253 (`receipt-details`, merged in #306, not yet archived), #291 (a `/receipts/`
page).

## Why

Two receipts printed at one register within one second (a 免税 split, a second
receipt for a forgotten item, back-to-back receipts at Comiket) can't both be
recorded from the 会計 board without editing the time. The board sends no
transaction number, so both purchases carry the same store, time and no number,
and the second is refused. #308 made that refusal readable and asks for other
seconds; this change lets the receipt's own number tell them apart.

### What the code does today

- **The column and key exist.** `購入.store_transaction_id` is nullable `text`
  ("The store's opaque transaction id, copied from the receipt"), and the
  natural key `購入_natural_key` is
  `UNIQUE NULLS NOT DISTINCT (小売店_id, purchased_at, store_transaction_id)`
  (`supabase/migrations/20261206000700_deferred_domains.sql:339-371`;
  `manga.sql:530`, `:10458`). Two purchases at one store and second with
  different numbers, or one with a number and one without, are already distinct
  rows. No migration of the table is needed.
- **`record_purchase` takes no number.** Its signature has 14 arguments, from
  `op_id` to `new_store_country`, none of them the number
  (`supabase/migrations/20261219000200_receipt_details.sql:1060-1075`). It
  writes the 購入 with `小売店_id`, `purchased_at`, status, currency, total and
  the two tax flags (`:1197-1208`), so every purchase it makes has no number. A
  replay returns the first call's 購入 before reading anything else
  (`:1121-1129`). Its comment documents 23505 on `購入_natural_key` as "same
  store and time under another op_id" (`:1524-1561`); it is granted only to
  `authenticated` (`:1563-1571`).
- **The board builds the payload without one.** `readAll` returns the
  `record_purchase` arguments but `op_id` (`app/shop/cart.js:637-686`), and
  `recordPurchase` queues them through the outbox (`cart.js:759-786`), which
  adds a fresh `op_id` (`app/shop/sync.js:152-169`) and replays with
  `db.rpc("record_purchase", { ...payload, op_id })` (`sync.js:219-224`). The
  board's head holds the store, the 日時 (`datetime-local`, `step="1"`) and the
  currency (`app/shop/index.html:251-266`).
- **#308's time clash.** A refusal is classified `attention` (`sync.js:33-58`);
  `isTimeClash` recognises 23505 naming `購入_natural_key`
  (`app/shop/receipt.js:183-187`); `attentionText` then shows `timeClash`
  (`app/shop/app.js:812-828`; `app/shop/i18n.js:57-58`, `:212-213`).
  「ボードに戻す」 (`app.js:965-1045`) restores the time and, through
  `restoreBoard`, holds that exact second invalid (`clashedTime`,
  `cart.js:392-433`, checked in `readAll` at `:656-658`) until the owner changes
  the time or the store (`app.js:350-352`) or the board is reset
  (`cart.js:361-376`). The hold looks at the time only.
- **The old-payload translation (pre-flight C8)** turns a payload queued before
  receipt-details into the new shape, and returns any payload that names its
  `currency` as it is (`receipt.js:154-181`; applied in `sync.js:67-80`). A
  payload without a number is valid for the new argument once it has a default.
- **A request the server doesn't understand is kept.** A named argument
  `record_purchase` does not have yet is PostgREST's "function not found" (a
  `PGRST` code, HTTP 404), which `classifyError` treats as `stop`: the purchase
  stays queued, not refused (`sync.js:39-58`).
- **The receipts loader path also clashes.** `receipts:record` calls
  `record_purchase` without the number (`scripts/receipts/record.py:383-438`)
  and sets it afterwards with an `UPDATE` (`_copy_over`, `record.py:505-532`),
  so the 購入 is inserted with none. Transcriptions give `purchased_at` to the
  minute (`receipt-details` design D14) and carry a `store_transaction_id`
  column (`scripts/receipts/transcripts.py:13-17`, `:217`), so two transcribed
  receipts from one store and minute clash at the insert even when their numbers
  differ. `_holder`, which names the clashing 購入, looks only at purchases with
  no number (`record.py:535-552`).
- **The Airtable purchases loader** fills the column from `store order ID`,
  trimmed, blank as none (`scripts/load/purchases.py:180`, `:206`, `:324`), and
  treats two records with one order id at one store on one day as one purchase
  (`purchases.py:249-268`). It writes through the ledger, not `record_purchase`,
  and is unchanged here.
- **Specs.** `catalog/purchases` "Recording a purchase in one step" and
  `client/shopping-pwa` "Checkout records the purchase" say nothing of a number;
  neither describes #308's clash notice, which shipped as a fix without a spec
  change.

## What Changes

- **`record_purchase` takes an optional transaction number** and stores it in
  `購入.store_transaction_id`. It is trimmed of white space (full-width spaces
  included) and normalised to NFKC, so 「０１２３」 is stored as `0123`; a blank
  number is none (questions 2 and 3). A call without it behaves as today.
- **The 会計 board gets an optional field** beside 日時, labelled
  「レシート番号（任意）」, "Receipt no. (optional)" (question 1). It is blank
  by default, never prefilled or remembered per store, cleared when a purchase
  is recorded, and put back by 「ボードに戻す」. The pending and attention lists
  show it with the store and time.
- **The board sends it only when given**, so a purchase without a number is the
  same request as today, and an app updated before `deploy:migrate` holds only
  numbered purchases in the queue (kept, not refused) until the migration runs.
- **The clash notice follows the number** (question 5). A purchase refused with
  no number asks for the receipt's number first, or other seconds. A purchase
  refused with a number says one with that store, time and number is already
  recorded, so this receipt may be recorded already. The board holds the time
  and number together invalid, and changing either (or the store) releases it.
- **Same store, same number, another time is recorded** (question 4): stores
  reuse numbers across registers and days, so the natural key stays as it is.
- **Offline and replay.** A queued purchase keeps its number until sent; a
  replay under the same `op_id` returns the first call's 購入 and writes
  nothing, as today. A purchase queued by an earlier version of the app carries
  no number and is recorded with none; the C8 translation needs no change.
- **`receipts:record` passes the transcription's number** to `record_purchase`
  (question 6), so two transcribed receipts from one store and minute with
  different numbers both record, and `_holder` names the clashing 購入 by its
  number too. A replaced loaded purchase's order id is still carried over when
  the receipt has none.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/purchases`: added "A purchase may carry the receipt's transaction
  number".
- `client/shopping-pwa`: added "The 会計 board takes the receipt's number".
- `ingestion/receipt-reconciliation`: added "A receipt's transaction number is
  recorded with it" (question 6).

The deltas only add requirements, so they don't rewrite receipt-details'
modified text of "Recording a purchase in one step" or "Checkout records the
purchase".

**Order with receipt-details.** `ingestion/receipt-reconciliation` is a new
capability in receipt-details (#253), merged but not yet archived, so it is not
in `openspec/specs/` yet: **receipt-details archives first**. The other two
deltas archive in either order.

## Open questions for the owner (Gate 1)

1. **The field's label.** The glossary has no row for a receipt's transaction
   number. Recommend **「レシート番号（任意）」 / "Receipt no. (optional)"**: it
   names the thing on paper, whatever the store prints beside it (「No.」,
   「取引No」, 「レシートNo」). Alternatives: 「取引番号」 (the POS term;
   formal, less what a shopper reads), or 「取引No.」 (as many receipts print
   it). The column stays `store_transaction_id`, so no glossary row is required;
   say if you want one added with a source.
2. **How the number is cleaned.** Recommend **trim white space (full-width
   spaces too), normalise to NFKC, and treat a blank as none, in
   `record_purchase`**, so every caller follows one rule and 「０１２３」 and
   `0123` are one number. The board's code field already uses NFKC. Leading
   zeros are kept. Alternatives: trim only (full-width digits stay distinct from
   half-width ones), or clean on the board only (receipts:record and any later
   caller would need their own).
3. **Format check.** Recommend **free text, no format check**: receipts print
   register and transaction parts with hyphens, letters or spaces, and loaded
   Airtable order ids (`store order ID`) have hyphens. Alternatives: letters,
   digits and hyphens only (refuses some printed forms), or digits only. A CHECK
   on the column would also have to pass the loaded rows on euterpe, which this
   proposal hasn't read.
4. **The same number at the same store at another time.** Recommend **record
   it**: registers and days reuse numbers, and the device holds no past
   purchases to check against. The natural key stays (store, time, number).
   Alternative: refuse or warn when the number was seen at that store on the
   same day, which needs a server read and a new error. (The Airtable loader's
   rule, "one order id, one store, one day is one purchase", is about web order
   ids and is unchanged.)
5. **The clash notice once a number can be given.** Recommend: **with no
   number**, the notice asks for the receipt's number, or else other seconds;
   **with a number**, it says a purchase with that store, time and number is
   already recorded, so this receipt may be recorded already. Either way the
   board holds that time and number together invalid until one of them, or the
   store, changes. Alternative: keep #308's notice unchanged and only release
   the hold when a number is entered.
6. **receipts:record too?** Transcriptions are to the minute, so two receipts
   from one store and minute are likelier there than on the board, and today
   they clash even with different numbers. Recommend **yes**: pass the
   transcription's `store_transaction_id` to `record_purchase` (one key in
   `call_for`), and let `_holder` find the clashing 購入 by its number. Receipts
   already recorded are untouched: they replay by their fixed op id.
   Alternative: leave the script as it is (a follow-up issue).
7. **Should a purchase's label show its number?** The label is
   `YYYY-MM-DD HH:MM store` (receipt-details "A purchase has a label"), so two
   purchases in one minute read alike in Studio and in receipts:record's
   reports. Recommend **no, not in this change**: the label is read by views and
   reports beyond this change. Alternative: append the number when there is one.

## Gate 1 (owner, 2026-12-19): approved with these answers

1. **Label:** 「レシート番号（任意）」 / "Receipt no. (optional)". JPRO has no
   term: the JPRO manual (the local copy
   `data/sources/JPROマニュアル-20240311.pdf`,
   its 入力項目ガイドライン（用語集）) covers bibliographic, promotional and
   periodical data and has no term for a receipt or till transaction (searched
   for
   レシート, 取引番号, 伝票番号, 売上番号, POS, レジ). PayPay's merchant help
   uses
   「レシート番号」 for the POS register's number and 「取引番号」 for its own
   payment id, so 「レシート番号」 names the number on the receipt.
2. **Cleaning:** approved as recommended.
3. **Format check:** approved (free text).
4. **Same number, same store, another time:** record it, with a confirmation,
   because the owner sometimes confuses the receipt number with the member
   number on Kinokuniya receipts. The confirmation is option (a): a discount
   program may record the owner's member number, and the board asks
   「会員番号ではありませんか？」 when the receipt number equals the member
   number of a program covering the store (offline too). Options not chosen: (b)
   a check against numbers already recorded at the store (false alarms when
   registers reuse numbers), (c) both. New requirements: catalog/purchases "A
   discount program may record the owner's member number" and
   client/shopping-pwa "The board asks when the receipt number is a member
   number". How the member number is entered (Studio for now, like the program
   itself, or in the app) is for the design.
5. **Clash notice:** approved as recommended.
6. **receipts:record passes the number:** approved.
7. **Number in the label:** no: "it's just noise at the label level".

## Open findings on the files this change touches (workflow rule 6)

Searched open issues for `cart.js`, `receipt.js`, `sync.js`, `record_purchase`,
`restoreBoard`, `store_transaction_id`, `natural_key` and `record.py`
(2026-12-19).

- **#295** (flaky `test_cart_undo_restores_status`): left open; it concerns the
  cart toggle, which this change doesn't touch.
- **#291** (a `/receipts/` page): left open; it would call `record_purchase`
  with the number this change adds.

## Impact

- **Schema:** one migration: `record_purchase` gains
  `store_transaction_id text DEFAULT NULL` (a new signature, so the old one is
  dropped, and its comment, `REVOKE` and `GRANT` written again), cleans it, and
  writes it in the 購入 insert. Its comment's 23505 line names the number. No
  table, column or constraint changes. pgTAP tests in
  `supabase/tests/300_purchases.test.sql` and a regenerated `manga.sql`.
- **Shop app:** `index.html` (the field), `cart.js` (read, reset, restore, the
  hold on time and number), `app.js` (the notice, the pending and attention
  receipts), `receipt.js` (telling a numbered clash from an unnumbered one),
  `i18n.js` (labels and notices in Japanese and English), `sw.js` (its
  `VERSION`, regenerated by `mise run shop:version`), with WebKit tests in
  `tests/deploy/test_shop_stack.py`. `sync.js` and the C8 translation are
  unchanged.
- **Scripts:** `scripts/receipts/record.py` (`call_for`, `_holder`), with tests
  in `tests/receipts/test_record.py` (question 6).
- **Deploy:** `deploy:migrate` before the app files (`deploy/README.md` steps 5
  and 15): the owner's root steps on euterpe. No worker rebuild.

## Relies on / affects

- **ADR-006:** the column is an optional attribute tolerated until the post-trip
  rework (§4), inside a `NULLS NOT DISTINCT` natural key (§2). It is not an
  exemption in `000_harness.test.sql`, and this change leaves it as it is; when
  the rework decomposes it, the natural key has to move with it.
- **ADR-007:** `record_purchase` stays SERIALIZABLE; nothing new to retry.
- **ADR-008:** no new Japanese identifier. The UI label is question 1.
- **`docs/domain/`:** none. The glossary has no row for the term (question 1).

## Non-goals

- A table, column or constraint change: the key already allows this.
- Refusing a number seen before at the store (question 4).
- Showing the number in the purchase's label (question 7).
- Editing a recorded purchase's number from the app.
- Changing the Airtable purchases loader, or its one-minute offsets.
- Reading a number from a scanned receipt (OCR).
