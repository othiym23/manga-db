# Design: purchase-transaction-number

**Gate 1 approved 2026-12-19** (comment on #316; answers recorded in
`proposal.md`, "Gate 1 (owner, 2026-12-19)"). This is the Gate 2 design
(docs/workflow.md step 2), written 2026-12-19 on `main` at `cb48ce0` (after #306
receipt-details, #308 and #313). Inputs: `proposal.md`, the spec deltas in this
folder, issue #316, PR #308's diff,
`supabase/migrations/20261219000200_receipt_details.sql`, `app/shop/`,
`scripts/receipts/record.py`, `scripts/load/purchases.py`,
`supabase/tests/300_purchases.test.sql`, `tests/app/test_shop_receipt.py`,
`tests/deploy/test_shop_stack.py`, `tests/receipts/test_record.py`,
`deploy/README.md`, ADR-006, ADR-007, ADR-008 and `docs/domain/glossary.md`.

Each decision says who made it:

- **owner, 2026-12-19:** answered at Gate 1;
- **design call:** made while writing this design, not yet seen by the owner.
  The real choices among them are numbered under "Design calls" at the end.

## Owner decisions carried in (owner, 2026-12-19)

- The field is 「レシート番号（任意）」 / "Receipt no. (optional)". JPRO has no
  term; PayPay's merchant help uses 「レシート番号」 for the register's number.
- `record_purchase` cleans the number: NFKC, trimmed (full-width spaces too),
  blank is none. Free text, no format check, leading zeros kept.
- The same number at the same store at another time is recorded. The board asks
  「会員番号ではありませんか？」 when the receipt number equals the member
  number of a discount program covering the store, offline too, because the
  owner confuses the two on Kinokuniya receipts. How the member number is
  entered was left to this design.
- The clash notice: with no number, ask for the receipt's number, or else other
  seconds; with a number, say this receipt may be recorded already. The board
  holds time and number together.
- `receipts:record` passes the transcription's number.
- No number in the purchase's label.

## Schema at a glance

One migration, `<timestamp>_purchase_transaction_number.sql`, after
`20261219000300_purchase_views.sql`. Names in **bold** are new.

| Object                                 | Kind     | Key / notes                                                            |
| -------------------------------------- | -------- | ---------------------------------------------------------------------- |
| **`clean_printed_number(text)`**       | function | NFKC, then trim; blank is NULL. IMMUTABLE STRICT (D2)                  |
| `record_purchase`                      | function | dropped and created with `store_transaction_id text DEFAULT NULL` (D1) |
| **`discount_program_member_number`**   | table    | PK `discount_program_id` → `discount_program`; `member_number` (D4)    |
| **`clean_member_number`**              | trigger  | BEFORE INSERT OR UPDATE: cleans `member_number` (D4)                   |
| **`set_member_number(integer, text)`** | function | sets or clears a program's member number; the app's one write (D6)     |

No table, column or constraint of 購入 changes: `購入_natural_key` is already
`UNIQUE NULLS NOT DISTINCT (小売店_id, purchased_at, store_transaction_id)`
(`20261206000700_deferred_domains.sql:339-371`).

## Decisions

### D1. `record_purchase`: DROP and CREATE, the number last (design call)

- **Choice:** the migration drops the 14-argument signature
  (`20261219000200_receipt_details.sql:1060-1075`) and creates the function
  again with a fifteenth argument, `store_transaction_id text DEFAULT NULL`,
  last. The body is receipt-details' with three changes: a declared
  `v_number text := clean_printed_number(record_purchase.store_transaction_id)`,
  `store_transaction_id` in the 購入 insert's column list, and `v_number` in its
  values (`:1197-1208`). The replay check (`:1121-1129`) stays first, so a
  replay with a number still returns the first call's 購入 before reading
  anything. The COMMENT, REVOKE and GRANT (`:1524-1571`) are written again for
  the new signature. The COMMENT gains one sentence: "store_transaction_id, the
  receipt's transaction number, is cleaned by clean_printed_number (NFKC,
  trimmed, blank is none) and stored on the 購入; 23505 on 購入_natural_key is
  the same store, time and number, no number matching no number (ADR-006 §2,
  §4)". Grants: EXECUTE to `authenticated` only, revoked from PUBLIC, `anon`,
  `service_role` and `discovery_worker`, as today.
- **Why DROP, not CREATE OR REPLACE:** an added argument changes the function's
  identity, so CREATE OR REPLACE would make a second overload beside the first.
  Both overloads accept a call that names only the 14 old arguments, because the
  new one's last argument has a default. Postgres refuses such a named call as
  ambiguous (42725), and PostgREST, which resolves an RPC by its argument names,
  refuses it as PGRST203. Every caller that sends no number would break.
  `deploy:migrate` runs each file in one transaction
  (`scripts/deploy/migrate.py:10`, `:85`), so no request sees the function
  missing between the DROP and the CREATE.
- **Why last, with a default:** a call without the argument behaves as today.
  That covers the board's old queued payloads, `receipts:record` before its
  change, the pgTAP calls by name, and the positional call in
  `tests/load/test_receipt_details_migration.py:174`.
- **Name:** `store_transaction_id`, the column's own name, English as the column
  is (ADR-008 rule 4; the glossary has no row for the term, and Gate 1 kept the
  column as it is).
- **Inside the body** the argument is always written
  `record_purchase.store_transaction_id`. Unqualified, it would clash with the
  column name in any query (plpgsql's `variable_conflict = error`); the body
  already qualifies `小売店_id` this way.
- **Rejected:** CREATE OR REPLACE (the overload ambiguity above); a separate
  `record_purchase_numbered` function (two functions with one body to keep in
  step, and the client choosing between them); an UPDATE after the insert, as
  `receipts:record` does today (the insert itself is what clashes).

### D2. One cleaning rule: `clean_printed_number(text)` (design call)

```sql
CREATE FUNCTION clean_printed_number(raw text)
RETURNS text
LANGUAGE sql
IMMUTABLE STRICT
AS $$ SELECT nullif(btrim(normalize(raw, NFKC), E' \t\r\n'), '') $$;
```

- **NFKC first, then trim.** NFKC turns U+3000 (the full-width space), U+00A0
  and the spaces U+2000 to U+200A into U+0020, so after it the trim needs only
  space, tab, CR and LF. Full-width digits and letters become ASCII
  (「０１２３」
  → `0123`). Spaces inside the number are kept.
- **Used by** `record_purchase` (D1), the member-number trigger (D4) and
  `receipts:record`'s `_holder` (D10), so every path cleans one way.
  `isbn_normalize` (`20261206000000_foundation.sql:45-82`) is the precedent for
  NFKC in an IMMUTABLE function.
- **The app's copy** is `cleanReceiptNumber` in `app/shop/receipt.js`: NFKC,
  then a regular expression that strips only space, tab, CR and LF from both
  ends; an empty result is `null`. Not `String.prototype.trim()`: it also
  removes U+FEFF and U+0085, which the server keeps, and the two must agree
  exactly, because the board's hold (D8) compares the cleaned number with the
  refused one. A shared case file pins them together (D12).
- **Granted** EXECUTE to `authenticated` (record_purchase runs as its caller),
  revoked from PUBLIC and `anon`.
- **Rejected:** cleaning on the board only (receipts:record and #291's page
  would each need their own); the existing store-name trim,
  `btrim(…, E' \t\r\n' || chr(12288))`, without NFKC (Gate 1 answer 2 asks for
  NFKC).

### D3. What the 会計 board sends (owner, 2026-12-19; field details: design call)

- **The field** goes in `.board-head` (`app/shop/index.html:251-266`), after
  日時: an input named `store_transaction_id`, `maxlength="40"`,
  `autocomplete="off"`, its keyboard per design call 4, under a label span
  `data-i18n="receiptNumber"`. The head is a three-column grid (store, 日時,
  通貨; `shop.css:420-424`), and a fourth column does not fit a 320 px phone, so
  the field takes a second row spanning the 日時 and 通貨 columns
  (`grid-column: 2 / -1`). The first column of that row holds the member-number
  line (D6).
- **`readAll`** (`cart.js:637-686`) reads it through `cleanReceiptNumber` and
  adds `store_transaction_id` to the board **only when it is not null**. A
  purchase without a number is exactly today's payload. The board sends the
  cleaned number, so the pending list shows what the server will store; the
  server cleans it again, which changes nothing.
- **Blank after a purchase:** `resetBoard` (`cart.js:361-376`) empties it. It
  has no `data-touch` and is not in `prefillBoard` or `rememberBoard`
  (`cart.js:183-195`), so it is never prefilled or remembered per store.
- **「ボードに戻す」** puts it back: `restoreBoard` (`cart.js:412`) sets the
  field from `payload.store_transaction_id`, blank when absent. `backToBoard`'s
  "is the owner typing?" test (`app.js:972-979`) also counts a non-blank number,
  so a number being typed is not replaced without the existing confirm.
- **The receipts lists show it:** `receiptNodes` (`app.js:868-899`) writes the
  first line as store, time and 「No. 0123」 when the payload has a number, in
  both the pending list and the attention list. 「No.」 is what receipts print,
  and reads the same in both languages.

### D4. The member-number side table (owner, 2026-12-19; name: design call)

```sql
CREATE TABLE discount_program_member_number (
    discount_program_id integer PRIMARY KEY REFERENCES discount_program (id) ON DELETE RESTRICT,
    member_number text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    modified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT discount_program_member_number_member_number_check CHECK (member_number <> '')
);
```

- **A side table keyed by the program** (ADR-006 §3): a program without a member
  number has no row, never a NULL. The key is the natural key (no surrogate).
  `member_number` is not unique: one card may serve two programs.
- **COMMENT ON TABLE:** "The owner's member number for a discount program, as
  printed on the member card; a program without one has no row. The 会計 board
  asks when a receipt number matches it (ADR-006 §3; spec catalog/purchases)",
  then `FD: discount_program_id -> member_number`, as
  `purchase_line_discount_program` declares its one column
  (`20261219000200_receipt_details.sql:409-412`).
- **Cleaning by trigger:** BEFORE INSERT OR UPDATE OF `member_number`,
  `clean_member_number` sets the column to `clean_printed_number` of itself; a
  blank number becomes NULL and is refused by NOT NULL (23502). The precedent is
  `normalize_体現形_isbn` (`20261206000100_collection_model.sql:423-429`). A
  trigger rather than a CHECK that the value is already clean, so a number typed
  in Studio in full-width digits is cleaned, not refused. The CHECK on `''`
  stays as a guard should the trigger ever be dropped. Plus the usual
  `set_discount_program_member_number_modified_at` trigger.
- **Name:** English (ADR-008 rule 4). The glossary has no row for 会員番号 or
  for a member program, and the parent table is `discount_program`.
  `<owner table>_<fact>` follows `体現形_結合商標` and shop-magazines'
  `著作_雑誌コード`. A Japanese name would need a sourced glossary row first,
  for a column no reader of catalogue data sees.
- **Grants:** SELECT, INSERT, UPDATE and DELETE to `authenticated` (the default
  privileges give these already; the migration states them), none to `anon` or
  `discovery_worker`. Like `discount_program`, no RLS: `authenticated` is the
  owner at aal2 (`20261206001400_api_access.sql:87-113`). The layout follows
  `discount_program`'s (`20261219000200_receipt_details.sql:351-365`,
  `:520-521`, `:1941`).
- **Rejected:** a nullable `member_number` column on `discount_program` (ADR-006
  §3: a missing fact is a missing row); a member number per store (the card
  belongs to the program, and the program already lists its stores).

### D5. The snapshot carries member numbers (design call)

- `app/shop/cache.js` adds a source `discount_program_member_number`
  (`select: "*"`, ordered by `discount_program_id`) to `SNAPSHOT_SOURCES`,
  beside `discount_program` and `discount_program_store` (`cache.js:27-35`),
  which the snapshot already holds. The check (D9) joins them on the device: the
  store's covering programs from `discount_program_store`, their numbers from
  the new source.
- **As many rows as programs with a number** (one or two). The numbers are the
  owner's own and sit in the device's IndexedDB with the rest of the snapshot.
- **Rejected:** embedding the numbers in the `discount_program` source (changes
  a row shape `renderList` and the board already read); a view joining stores to
  numbers (a new object for a join of a few rows the device does in a line).

### D6. How the owner enters a member number: on the board (design call 1)

The owner records a program and its stores in Studio once (`deploy/README.md`
step 16, item 7). The member number is the one fact the owner may need to fix at
a till, offline, so the app sets it; Studio stays a fallback.

- **On the board:** when programs cover the chosen store, the head's second row
  shows one line per program: 「{program}　会員番号 1234 5678」 with a 「変更」
  button, or 「{program}　会員番号を登録」 when it has none. A store no program
  covers shows nothing, and so does a store added on the device.
- **The sheet:** a `<dialog id="member-number">` with the program's name, one
  input (`member_number`, the keyboard of design call 4), 「保存」
  (`button.primary`) and 「キャンセル」. A blank input saved clears the number;
  the input's hint says so (「空欄で保存すると削除」).
- **The write goes through the outbox** as a new kind, `member`, with payload
  `{discount_program_id, member_number}` (the number cleaned, or null to clear).
  `enqueue`'s local step (`sync.js:155-170`) updates the snapshot's
  `discount_program_member_number` rows in the same transaction, so the board
  shows the number and the check (D9) uses it before any network.
  `REPLAY.member` calls the RPC below; `REAPPLY.member` re-applies a queued one
  to a fresh snapshot, as `REAPPLY.status` does (`sync.js:245-252`). The
  outbox's order makes two edits of one program end on the later one.
- **`set_member_number(discount_program_id integer, member_number text) RETURNS void`:**
  SECURITY INVOKER. The number goes through `clean_printed_number`; NULL deletes
  the program's row (none there, nothing happens); otherwise
  `INSERT … ON CONFLICT (discount_program_id) DO UPDATE`. An unknown program is
  the FK's 23503, which `classifyError` sends to attention (`sync.js:43`);
  `attentionText` names the write 「会員番号」 with the program's name. A replay
  writes the same value, so it is idempotent without an op id. EXECUTE to
  `authenticated` only. Its COMMENT cites the spec and ADR-006 §3.
- **Why an RPC, not table writes:** one call shape for set and clear; a clear
  through PostgREST would be a second request shape (a DELETE).
- **Rejected (design call 1):** a 「会員カード」 sheet in the header listing
  every program (one more place to look; the board is where the number matters);
  Studio only (an SQL-editor chore the owner treats as a bridge, with no way to
  fix a number at the till).

### D7. Old payloads and the C8 path (design call)

- `translateQueuedPurchase` (`receipt.js:161-181`) returns a payload that names
  its `currency` as it is, and turns an older one into the new shape. Neither
  kind has a number, neither is sent with one, and the server's default is NULL.
  **No change** to it or to `inNewShape` (`sync.js:67-80`). `restoreBoard`
  leaves the field blank for a payload without a number.
- The `member` kind is new. An older app never queues one, and an app meeting a
  kind it has no `REPLAY` for skips it (`sync.js:242`, `:392`).

### D8. The clash: notice and hold on time and number (owner, 2026-12-19; code: design call)

- **Telling the two clashes apart:** `isTimeClash` (`receipt.js:186-187`)
  becomes `clashKind(reason, payload)`: `null` unless `reason` is 23505 naming
  `購入_natural_key`; then `"numberClash"` when the payload has
  `store_transaction_id`, else `"timeClash"`. The 23505 message names only the
  constraint, so the refused payload decides. `attentionText` (`app.js:826`) and
  `backToBoard` (`app.js:1033`, `:1042`) use it.
- **Texts** (`i18n.js:57-58`, `:212-213`), keeping #308's opening so both read
  as one family:
  - `timeClash`:
    「同じ店・同じ日時（秒まで）の購入がすでに記録されています。別のレシートなら、レシート番号を入力してください。番号がなければ、日時の秒を変えて記録してください。」
    / "A purchase at the same store and time (to the second) is already
    recorded. If this is another receipt, enter its receipt number; if it has
    none, change the time's seconds."
  - `numberClash` (new):
    「同じ店・同じ日時・同じレシート番号の購入がすでに記録されています。このレシートは記録済みかもしれません。」
    / "A purchase at the same store and time with the same receipt number is
    already recorded. This receipt may be recorded already."
- **The hold** (`cart.js:388-401`, checked at `:656-658`): `clashedTime` becomes
  `clashed`, holding the refused second and the cleaned number or null.
  `readAll` marks both `purchased_at` and the number field invalid when the
  board's second and cleaned number both equal it. Changing either releases it
  with no new event wiring, because the comparison runs on every redraw.
  Changing the store still clears it (`app.js:350-352`), as do `resetBoard` and
  `chooseBoardStore`; `clearTimeClash` is renamed `clearClash`. `refreshBoard`
  sets `aria-invalid` on the number field as it does on the time
  (`cart.js:700`).
- **Rejected:** reading the number from the 23505 DETAIL: the payload already
  holds it, offline included.

### D9. The confirmation: 「会員番号ではありませんか？」 (owner, 2026-12-19; form: design calls 2 and 3)

- **When:** in the board's submit handler (`app.js:529-548`), after `readBoard`
  and before `recordPurchase`, when the board has a number and its store is a
  小売店 row. `memberProgramFor(number, storeId, covering, members)` (pure, in
  `receipt.js`) returns the first covering program whose member number matches,
  or null. It reads `discount_program_store` and
  `discount_program_member_number` from the snapshot in IndexedDB, so it works
  offline, and D6's local write is already there.
- **What matches** (design call 3): both numbers as `memberKey`: NFKC, upper
  case, white space and hyphens removed, with the separator set `isbn.js`
  already has (`isbn.js:8-14`: the ASCII hyphen, U+2010 to U+2015, U+2212,
  U+30FC and white space), exported from there. So 「12345678」, 「1234 5678」
  and 「1234-5678」 all match a member number stored as 「1234 5678」, as the
  spec's scenario requires. This corrects the delta's wording (D14).
- **The dialog** (design call 2): a `<dialog id="member-check">` opened with
  `showModal`, reading 「会員番号ではありませんか？」 and below it
  「{program} の会員番号と同じです。」. Two buttons in a `method="dialog"` form:
  「番号を直す」 (`button.primary`, autofocus, value `fix`) and 「このまま記録」
  (value `record`). Escape counts as `fix`. On `fix` the dialog closes, the
  number field is focused and selected, and nothing is queued; on `record` the
  handler goes on as today. The handler sets `recording` before it awaits the
  dialog, so a second tap meanwhile records nothing twice.
- **Why not `window.confirm`,** which the app uses elsewhere (`app.js:429`,
  `:450`, `:980`): its buttons are OK and Cancel, and "OK" to "isn't this your
  member number?" reads as "yes, it is", the opposite of "record it".
- **No ask** for a store added on the device (no program covers it), a blank
  number, or a store whose programs have no member number.

### D10. `receipts:record` (owner, 2026-12-19)

- **`call_for`** (`scripts/receipts/record.py:383-438`) adds the transcription's
  `store_transaction_id` to the call (None when it has none, the same as the
  default).
- **`_copy_over`** (`record.py:505-532`) today sets the 購入's number to the
  receipt's, or else the replaced purchase's order id. Once the number goes in
  with the insert, that would overwrite the cleaned number with the
  transcription's raw text. It becomes `coalesce(store_transaction_id, …)` with
  the replaced purchases' first order id: the receipt's own number wins, and a
  loaded purchase's order id is still kept when the receipt has none (the
  reconciliation delta's last sentence).
- **`_holder`** (`record.py:535-552`) matches the number: the condition
  `b.store_transaction_id IS NULL` becomes
  `b.store_transaction_id IS NOT DISTINCT FROM clean_printed_number(%s)`, so the
  clashing 購入 is named whether it has a number or not, cleaned by the server's
  own rule. The refusal reads `same store, minute and number as {label}` when
  the receipt has a number, and stays `same store and minute as {label}` when it
  has none.

### D11. The Airtable purchases loader (note; unchanged)

`plan`'s minute offsets (`scripts/load/purchases.py:272-292`) count a minute as
taken when any 購入 at the store holds it (`:506-513`), whatever its number. A
numbered board purchase at noon therefore moves an unnumbered loaded purchase to
12:01, though the key would allow both. That is harmless (a minute of a noon
placeholder), and changing it would move loaded purchases' sticky minutes for no
gain. Left as it is; the proposal's non-goals already exclude the loader.

### D12. Tests (each carries its weight)

**pgTAP, `supabase/tests/300_purchases.test.sql`** (its world exists; the plan
count rises), in a section "Transaction numbers":

1. `has_function` for the 15-argument signature and `hasnt_function` for the
   14-argument one; `anon` has no EXECUTE on `record_purchase`,
   `set_member_number` or `clean_printed_number`.
2. Two calls at one store and second, numbered `0123` and `0124`: two 購入.
3. One without a number, then `0124` at the same second: both, the first NULL.
4. `0123` twice under different op ids: 23505 on `購入_natural_key`, and a count
   shows nothing of the second written. (The existing no-number clash,
   `:713-722`, stays and covers "No number, same second".)
5. Two full-width spaces: NULL. 「 ０１２３ 」, with U+3000 around: `0123`.
6. `0123` on 2026-12-27 and on 2026-12-28 at one store: both.
7. `0123` twice under one op id: one 購入, and both calls return its id.
8. `set_member_number` with 「１２３４ ５６７８」 (U+3000 inside) reads
   `1234 5678`; a direct INSERT in full-width digits is cleaned by the trigger;
   a blank deletes the row; an unknown program is 23503; a program never given
   one has no row.

**Shared cleaning cases, `tests/printed_number_cases.json`:** about ten
`[input, expected]` pairs (U+3000 around and inside, U+00A0, a tab, full-width
digits and letters, a hyphen, leading zeros, all blank, empty). They run through
`cleanReceiptNumber` in `tests/app/test_shop_receipt.py`'s one bun process, and
through `clean_printed_number` in one query by one test in
`tests/receipts/test_record.py`, which already has `migrated_db`. This is the
cheapest proof that board and server clean alike, which D8's hold relies on.

**bun, `tests/app/test_shop_receipt.py` `CASES`** (no new process): `memberKey`
(the three spellings equal; letters upper-cased); `memberProgramFor` (a match
returns the program; another store, no number, or a program without a member
number, null); `clashKind` (the natural key with and without a number,
`purchase_op_pkey`, another code).

**pytest, `tests/receipts/test_record.py`:**
`test_same_store_and_minute_refused` (`:369-399`) is extended in its own world,
with three record runs:

1. As today: the inserted 購入 and the Animate receipt have no number; refused,
   naming the 購入 ("The same minute without numbers").
2. Both numbered `0012` (the receipt in the test's copy of `receipts.csv`):
   refused, naming the 購入 with "number" ("A numbered receipt clashes").
3. The inserted 購入 renumbered `0011`: the receipt records, with `0012` ("Two
   receipts in one minute", the first being the inserted 購入 rather than a
   second transcription, which would need a second receipt's line files).

The plan checks whether editing the transcription between runs makes the record
run skip it as changed since the review; if so, the test re-runs the review
before run 2.

**WebKit, assertions added to existing stack tests** (no new world):

- `test_checkout_offline_once` (`:1473`): the first offline purchase gets the
  number 「 ０１２３」; the pending list shows 「No. 0123」; the field is blank
  after recording; once sent, its 購入 has `0123`, and the second purchase
  (blank) and the old queued one have NULL.
- `test_attention_dismiss` (`:1242`): the existing unnumbered clash item's text
  asks for the number; after 「ボードに戻す」, typing `0124` releases the hold
  (`aria-invalid` false, 購入を記録 enabled) without touching the time. One more
  injected item with `store_transaction_id` `0123` and the same reason: its text
  says the receipt may be recorded already; after 「ボードに戻す」 both fields
  are invalid, and changing the number releases them.
- `test_checkout_dollar_receipt` (`:1589`, the Kinokuniya program at a US
  store): offline, the board's program line, then the
  sheet, 「１２３４ ５６７８」,
  保存; the line shows 1234 5678. Typing `12345678` and 購入を記録 opens the
  dialog; 「番号を直す」 leaves the pending count as it was and focuses the
  field. The field is cleared and the context goes back online; the existing
  receipt then records without a number, and the database's member number reads
  `1234 5678`. At the Japan store (no program), a number records with no dialog:
  the bag purchase at 15:00:00 is numbered `0123`, and a twin bag at the same
  second numbered `0124`; both record.
- `test_language_toggle` (`:588`): the field's label in English.

**Not added:** a WebKit test per scenario or a second stack world; any loader
test (unchanged).

### D13. Deploy

1. `mise run deploy:migrate -- --dry-run`, then the real run, over
   `deploy:tunnel` (`deploy/README.md` step 5, as step 16 items 1 and 2 show).
2. Then `mise run deploy:sync`; the shop's new `sw.js` `VERSION` reaches the
   phone on its next launch. No worker rebuild: nothing in `scripts/discover/`
   changes.
3. The owner opens the board at a Kinokuniya store and enters the member number
   once (D6).

**The order matters more than the proposal says.** The proposal expected an app
updated before the migration to hold only its numbered purchases. Reading
`sync.js` shows more. A number the server does not take is PostgREST's "function
not found" (PGRST202, HTTP 404), which `classifyError` classes `stop`
(`sync.js:39-58`), and a `stop` ends the pass keeping every later write
(`sync.js:409-411`), so the queue halts at the first numbered purchase. Worse,
the new snapshot source (D5) fails the whole snapshot refresh (PGRST205;
`cache.js:96-107` writes all sources or none), so the app shows オフライン and
sends nothing at all. Nothing is lost or refused, and running the migration
releases it, but the app is stuck until then. The README already runs
`deploy:migrate` before `deploy:sync` (both are Mac steps), and the plan's
deploy section repeats it. Design call 5 offers a guard.

### D14. Spec deltas edited by this design

Validated with
`mise exec -- openspec validate purchase-transaction-number --strict`.

- **client/shopping-pwa, "The board asks when the receipt number is a member
  number":** the requirement said the cleaned numbers must be **equal**, but its
  own scenario has 「12345678」 match 「1234 5678」, which equality never gives.
  Reworded to compare them "cleaned as the server cleans them, in upper case,
  without white space or hyphens" (D9, design call 3). Scenarios unchanged.
- **client/shopping-pwa, new requirement "The owner records a member number in
  the app"** (D6), with scenarios "Entered on the board, offline" and "Cleared".
  It holds if design call 1 is answered (a); with (b) its first sentence and
  scenario move to the header's list; with (c) it is removed.
- **catalog/purchases, "A discount program may record the owner's member
  number":** a sentence and a scenario for clearing ("A blank member number
  removes it"), which the sheet does (D6).
- **Not edited:** `proposal.md` (the Gate 1 record), including its Impact line
  that `sync.js` is unchanged (D6 adds the `member` kind) and its deploy
  expectation (corrected in D13).

## Open findings on files this change touches

Searched with
`gh issue list -R othiym23/manga-db --state open --search '"<file>" in:title,body'`
for `cart.js`, `receipt.js`, `sync.js`, `app.js`, `i18n.js`, `cache.js`,
`index.html`, `shop.css`, `record_purchase`, `record.py`, `discount_program`,
`300_purchases`, `test_shop_stack`, `test_record`, `test_shop_receipt`,
`store_transaction_id`, `deploy/README` and `restoreBoard` (2026-12-19).

- **#295** (flaky `test_cart_undo_restores_status`; names `cart.js`, `app.js`,
  `test_shop_stack.py`): **left open.** It concerns the cart toggle, which this
  change does not touch, and its cause is unknown.
- **#314** (a sync pass skipped as `busy` is not retried; `app.js`): **left
  open.** A member-number write or a numbered purchase waits for the next
  trigger like any other write; the fix belongs to the sync lock.
- **#276** (`shop.css`, theme) and **#272** (`index.html`, icons): **left
  open;** see "Ordering with pwa-theme-and-icons".
- **#291** (a `/receipts/` page): **left open;** it would pass the number this
  change adds.
- **#114** (default EXECUTE on new functions): **left open.** The three new or
  recreated functions grant explicitly.
- **#281, #282** match `deploy/README` only, and are unrelated.

No open finding names `receipt.js`, `sync.js`, `i18n.js`, `cache.js`,
`record.py`, `discount_program` or the test files.

## Ordering with pwa-theme-and-icons

That change (#276, #272) is designed and approved at Gate 2, not merged. It
replaces `--accent` with tokens and adds `button.primary` (its D1, D2), and its
D11 asks this change to use `--muted`, `--error`, `--accent-text` and
`button.primary`.

- **If it merges first** (expected: it is smaller and further along), the new
  markup uses `class="primary"` on 「保存」 and 「番号を直す」, the
  member-number line's text uses `--muted`, and the invalid number field takes
  the existing `aria-invalid` rule. No new colour.
- **If this merges first,** the same markup ships with `class="primary"` and one
  temporary rule giving dialog primary buttons today's accent fill, as
  `#board button[type="submit"]` has. The theme change's undefined-token test
  then fails on that `--accent` when it rebases, which is where it is removed.
  The plan says which case applies when it is written.

## Risks

- **A stuck app if the deploy order is reversed** (D13): mitigated by the
  README's order; design call 5 offers a guard.
- **The member check can fire on a real receipt number** that equals the member
  number. The owner taps 「このまま記録」, and nothing else changes.
- **Kinokuniya may print the member number masked** (for example `****5678`).
  Then the owner never has the whole number from the receipt to type by mistake,
  and the check only matters when it is copied from the card. Not handled; if a
  real receipt shows it, a match on the last digits is a small follow-up.
- **The number pad** (design call 4 (a)) cannot type a hyphen or a letter: a
  receipt printing 「0001-0234」 is entered as 「00010234」, which still tells
  two receipts apart. Transcriptions keep the hyphen.

## Size

By the real work, after Gate 3:

| Part                                                                                         | Estimate   |
| -------------------------------------------------------------------------------------------- | ---------- |
| Migration: cleaning function, `record_purchase`, side table, triggers, RPC, comments, grants | 1.5 h      |
| pgTAP (items 1-8) and `manga.sql`                                                            | 1 h        |
| `receipt.js` helpers, case file, bun cases, the SQL case test                                | 0.75 h     |
| Board field, `readAll`, reset and restore, hold, notices, lists, i18n                        | 1.5 h      |
| Member-number line, sheet, `member` kind, snapshot source, check dialog                      | 2 h        |
| `record.py` and its test                                                                     | 0.5 h      |
| Stack assertions in four tests, one `check:stack` run                                        | 1.5 h      |
| **Total**                                                                                    | **8.75 h** |

With design call 1 (c), about 1.5 h less.

## Scenario → test plan

| Delta, scenario                                                    | Test                                                   |
| ------------------------------------------------------------------ | ------------------------------------------------------ |
| purchases: Two receipts in one second, numbered                    | pgTAP 2                                                |
| purchases: One numbered, one not                                   | pgTAP 3                                                |
| purchases: The same number twice                                   | pgTAP 4                                                |
| purchases: No number, same second                                  | pgTAP, existing (`300_purchases:713-722`)              |
| purchases: A blank number is none; Full-width digits               | pgTAP 5; case file (bun and SQL)                       |
| purchases: The same number on another day                          | pgTAP 6                                                |
| purchases: Replayed with a number                                  | pgTAP 7                                                |
| purchases: A member number is recorded; without one; blank removes | pgTAP 8                                                |
| shopping-pwa: Two receipts in one second                           | `test_checkout_dollar_receipt` (Japan store twin)      |
| shopping-pwa: No number given                                      | `test_checkout_offline_once`                           |
| shopping-pwa: Numbered offline                                     | `test_checkout_offline_once`                           |
| shopping-pwa: A clash with no number, then numbered                | `test_attention_dismiss`; bun `clashKind`              |
| shopping-pwa: A clash with the same number                         | `test_attention_dismiss`; bun `clashKind`              |
| shopping-pwa: Old queued purchase                                  | `test_checkout_offline_once` (its old payload)         |
| shopping-pwa: Label in English                                     | `test_language_toggle`                                 |
| shopping-pwa: The member number typed as the receipt number        | `test_checkout_dollar_receipt`; bun `memberKey`        |
| shopping-pwa: Corrected                                            | `test_checkout_dollar_receipt`                         |
| shopping-pwa: A store without a member number                      | `test_checkout_dollar_receipt`; bun `memberProgramFor` |
| shopping-pwa: Offline (the check)                                  | `test_checkout_dollar_receipt` (offline part)          |
| shopping-pwa: Entered on the board, offline; Cleared               | `test_checkout_dollar_receipt`; pgTAP 8                |
| reconciliation: Two receipts in one minute                         | `test_same_store_and_minute_refused`, run 3            |
| reconciliation: The same minute without numbers                    | `test_same_store_and_minute_refused`, run 1            |
| reconciliation: A numbered receipt clashes                         | `test_same_store_and_minute_refused`, run 2            |

The plan gives each row its test names. "Cleared" on the board is one more step
in `test_checkout_dollar_receipt` (clear, save, the dialog no longer opens).

## Design calls

Made while writing this design; the owner has seen none of them. Each has a
recommendation.

1. **How you enter your member number.** The confirmation needs the program's
   member number (Kinokuniya's, say). The program and its stores are entered in
   Studio once, as now.
   - (a) On the 会計 board. At a store a program covers, a line under the date
     reads 「Kinokuniya　会員番号 1234 5678　変更」 (or 「会員番号を登録」). Tap
     it, type the number, 保存. Works offline and is sent with the other writes;
     saving it blank removes it. **Recommended:** done at the till where you
     notice it, no Studio, and seeing the number on the board helps tell it from
     the receipt's.
   - (b) A 「会員カード」 button in the header, opening a list of every program
     with its number. The same saving, one more screen, away from the board.
   - (c) Studio for now, like the program itself: a table edit, and no way to
     fix it at the till. About 1.5 h less work.

2. **The confirmation's buttons.** When the receipt number matches the member
   number, the board asks 「会員番号ではありませんか？」.
   - (a) A small dialog with two labelled buttons, 「番号を直す」
     (highlighted) and 「このまま記録」. **Recommended:** each says what it
     does.
   - (b) The phone's own OK/Cancel box, like the app's other confirmations. "OK"
     to "isn't this your member number?" reads as "yes, it is", which here would
     have to mean "fix it": easy to tap the wrong one.

3. **What counts as "the same number".** Member cards print 「1234 5678」; you
   may type 「12345678」.
   - (a) Ignore spaces and hyphens (and full-width forms) when comparing.
     **Recommended:** the spec's own example needs it. This rewords the
     requirement, which said "equals".
   - (b) Exact match after the usual cleaning, and drop 「12345678」 from the
     example: typing it without the space would then never be caught.

4. **The keyboard for the receipt number** (and for the member number).
   - (a) The number pad. **Recommended:** fastest at the till, and digits alone
     tell two receipts apart. A hyphen or letter can't be typed, so
     「0001-0234」 is entered as 「00010234」.
   - (b) The full keyboard: anything printed can be typed, but you switch to
     digits every time.

5. **If the app is updated before the database.** A deploy runs the migration
   first, then copies the app. Done the other way round, the app would show
   オフライン and send nothing until the migration ran. Nothing would be lost.
   - (a) Rely on the order: both steps run from the Mac, in the README's order.
     **Recommended:** no extra code; the mistake is visible and harmless.
   - (b) Also make the app tolerate a missing member-number table (no
     confirmation until it exists), so other writes still go through. About 15
     minutes and a few lines, against a mistake the order already prevents.

## Owner's answers to the design calls (2026-12-19)

1. Member number entered on the 会計 board: (a).
2. The confirmation's buttons 「番号を直す」 / 「このまま記録」: recommendation
   accepted.
3. Ignore spaces and hyphens when comparing: recommendation accepted.
4. The number pad for both numbers: (a).
5. Rely on the deploy order (migration first): (a).

On the masked-number risk: the owner says Kinokuniya prints the member number
prominently on every receipt, "which is how I get confused", so the check is
worth having as designed.
