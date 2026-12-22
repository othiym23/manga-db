# Proposal: doujinshi-entry

Change issue: #312. **Full path** (docs/workflow.md): it adds a database
function, the app's first upload to Storage, a new kind of queued write and a
new form, so the design and the plan each get their own gate. This file and the
spec deltas are for Gate 1. `design.md` lists the decisions already made and the
questions left open; `tasks.md` is a placeholder until the plan.

## Why

The owner will be at Comiket 109 (2026-12-28 to 31). Today a 同人誌 bought there
can go into the app only as an uncatalogued line of kind 同人誌 on the
会計 board: a label and a price, with no 同人誌, no サークル, no copy and no
cover. A new 同人誌 can be catalogued only in Airtable and then loaded
(`mise run load -- --only サークル 同人誌`), which the owner treats as a bridge
until the app can do it (owner, 2026-12-19, #312).

What the owner wants to record, at the event or after it, on a phone and
offline:

- the title;
- the サークル, picked from those held or created on the spot with its reading;
- the event and its 回次;
- the 成人指定;
- the date;
- a cover photo;
- the owned copy.

#312's body puts this after #305 (ガレット as 同人誌), which reshapes the
同人誌 entity. The owner has put #312 first and accepted the rework that
follows; "What #305 may reshape" below says what that rework is likely to be.

## What Changes

- **A 同人誌 is entered in one step.** A new database function records, in one
  transaction and idempotently by the client's operation id:
  - the 同人誌, with its title, 成人指定 (chosen, never defaulted) and date;
  - its サークル in order: each either an existing circle or a new one, given
    by 優先名称, 優先名称の読み and an optional romanized name, whose access
    point the function assigns (the name, plus `(2)`, `(3)`, … on collision, as
    for every circle);
  - its event: an existing iteration, or a 即売会 and a 回次, the iteration
    being created when it does not exist yet;
  - its access point, built by the existing function, with the next free numeric
    qualifier when another 同人誌 already holds the base;
  - one 個別資料 in the status the owner chose (see owner question 2).

  A call that names no circle links the **unknown** stand-in, as the loader
  does. Every rule the schema already enforces (at least one circle, a stand-in
  alone, 回次 above zero, the reading's character set) still applies, and a
  refused call names the field.

- **A cover photo is attached to a 同人誌.** The app takes a photo with the
  phone's camera (or picks one), reduces it on the device, and keeps it there
  until the 同人誌 is recorded. Then it uploads the image to the existing
  private bucket `doujinshi_cover_image` and records a `同人誌_書影` row, the
  first one as the main cover. A photo taken offline is sent when the app is
  next online, after its 同人誌.

- **A form for it in the shop app**, reached from the market preset and from
  circle browsing (「同人誌を登録」). It works offline from the synced data:
  - circles are found as circle browsing finds them, and 「新しいサークル…」
    asks for a name and a reading (checked on the device under the reading
    rules) and an optional romanized name;
  - the event is chosen from the held 即売会, with the 回次 typed; the last
    event used is offered first, so a day at Comiket needs it once;
  - the 成人指定 is one of the four held values, with no value chosen until the
    owner chooses one;
  - before sending, a 同人誌 with the same title and first circle in the synced
    data is shown, so the owner can take that one instead of making a second.

  The new 同人誌 shows at once on the device (circle browsing, the market preset
  when its copy is wanted, the 会計 board when it is in the cart), and is
  replaced by the server's row after the next sync.

- **Through the write queue.** The entry is a queued write like a cart change,
  under its own operation id. A purchase recorded on the 会計 board before the
  entry has reached the server may name the new copy by that operation id, and
  the purchase function resolves it, so an offline day at the event needs no
  network until the end. A refusal is listed as needing attention, as for every
  queued write, and the cover waits with it.

- **Access.** Only `authenticated` at `aal2` may call the new function;
  `discovery_worker` and `anon` may not. The owner already has insert grants on
  the 同人誌 tables and write access to the bucket (spec platform/api-access,
  `supabase/storage/setup.sql`).

## What #305 may reshape

#305 (ガレット as 同人誌) will change the entity this form writes. Likely
rework, none of which this change pre-empts:

- **Series links:** a 同人誌 as volume N of a 著作, with its own 巻次. The form
  would gain a 著作 and a 巻次; the function would gain optional arguments.
- **Editions:** an English special edition related to its Japanese issue as a
  translation. The form may gain an "edition of" link.
- **The 458 JAN:** a column or side table for the GS1 product code, which the
  form would take (typed or scanned), and which scanning would then find.
- **COMITIA links** need nothing new here: the event picker already offers
  コミティア.

The function will keep accepting calls queued by this version, as
`record_purchase` does for its earlier callers, so a change to its arguments
does not strand queued entries.

## Non-goals

- **Editing or deleting a 同人誌** after it is recorded, other than adding a
  cover. Corrections stay in Studio until an edit form exists (a follow-up
  issue, filed at Gate 1's approval).
- **Showing 同人誌 covers** on the market cards or in circle browsing (the form
  shows only its own photo). Covers hidden by 成人指定 need their own rule
  first. See owner question 5.
- **Bulk 成人指定 updates** (#212).
- **Circle placements** (配置場所, 参加日) and circle members. A circle created
  here has no members; adding them stays in Studio.
- **Attaching an uncatalogued 同人誌 line to a 同人誌 entered later** (owner
  question 4).
- **#305's model changes**: series links, editions, the 458 JAN.
- **Airtable.** A 同人誌 entered here is not in Airtable, and the loader never
  touches it (it has no ledger row). Entering the same book in both makes two
  同人誌, the second with a `(2)` qualifier.

## Owner questions (Gate 1)

1. **Which 小売店 is a Comiket purchase at?** The 会計 board needs a store.
   Choices: (a) one store per event, such as 「コミックマーケット109」, created
   with 「新しい店…」 on the first purchase, one 購入 per circle table; (b) the
   same store, one 購入 per day; (c) no 購入 at all, the copy recorded straight
   as `purchased`. Claude suggests (a): a circle table is one sale, and the
   board already handles it. This change adds nothing for (a) or (b) beyond the
   operation-id line; (c) would need the form to take the status `purchased`.
2. **Which statuses can the form give the copy?** Claude
   suggests 「カゴに入れる」
   (`in cart`, the default at an event, so it goes on the 会計 board) and `want`
   (from a circle's catalogue before the event), plus `shelved` for a book
   entered at home after the trip without a purchase.
3. **What is "the date"?** The 同人誌 has a `publication_date`; its copy has a
   purchase date, which the purchase sets. Claude suggests the form's date is
   the publication date, prefilled with today when an event is chosen (a
   新刊 at the event) and editable or blank otherwise.
4. **Uncatalogued 同人誌 lines already recorded** (before this change, or on a
   day the form failed): should a later entry be able to take over such a line,
   turning it into a line for the new copy? Claude suggests not in this change:
   it is a change to recorded purchases, and receipts:review's "use copy" is the
   nearer home for it. It would become its own issue.
5. **Covers of adult 同人誌.** The form shows the photo just taken. Should it
   blur or hide a photo once 成人向け（性） or 成人向け（暴力） is chosen (the
   phone is used in public)? Claude suggests yes, with a tap to show it.
6. **A new 即売会.** The form offers the held 即売会 (コミックマーケット,
   コミティア and any the loader created). Should it also create a 即売会, which
   needs a name and a reading? Claude suggests no for Comiket 109: a new event
   is rare, and Studio can add one.
7. **Cut line before the trip.** If the whole change can't be deployed before
   the owner leaves, which part goes first? Claude suggests the entry and its
   copy (the core), with the cover photo second: a photo taken with the Camera
   app can be attached later, while a 同人誌 not entered stays an uncatalogued
   line.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/doujinshi`: a 同人誌, its circles, event and copy entered in one
  idempotent call; covers attached to it.
- `catalog/purchases`: a purchase line may name a copy by the operation that
  created it.
- `client/shopping-pwa`: the entry form, its cover photo, and its place in the
  write queue.
- `platform/api-access`: who may call the entry function.

## Japanese identifiers

No new Japanese identifier is planned. The function and any operation table are
English (`record_doujinshi`, `doujinshi_entry`; `doujinshi` is allowed by
ADR-010 §3). The tables written already have verified glossary rows: 同人誌,
サークル, 即売会, 回次, 成人指定, 書影 (`同人誌_書影`), 優先名称,
優先名称の読み, 典拠形アクセス・ポイント. 書影's row is `unverified`, and the
owner's Gate 4 check covers it if the change touches its row. UI labels use
those terms; if the design needs a Japanese label without a glossary row (a word
for "register" in 「同人誌を登録」, say), adding the row with a source is a
task, not a guess.

## Relies on

- **ADRs:** ADR-001 §4 (同人誌 as their own entity, the exclusive FK on
  個別資料), ADR-003 (the PWA, offline, the tailnet), ADR-006 §3 (a missing link
  is a missing row), ADR-007 (SERIALIZABLE, retry on 40001), ADR-008 and ADR-009
  §2, §5 (circle names and readings), ADR-010 (term authorities, stand-in
  circles, `doujinshi` in English identifiers).
- **Domain:** `docs/domain/doujinshi.md` (events, 回次, 成人指定),
  `docs/domain/glossary.md`.
- **Specs:** `catalog/doujinshi`, `catalog/purchases`,
  `catalog/creator-authority` ("Circles have members"), `client/shopping-pwa`
  ("Browse circles", "Putting a copy in the cart", "Checkout records the
  purchase", "Offline write queue"), `platform/api-access`.
- **Related issues:** #305 (reshapes the entity), #311 (the loader's covers;
  both write `同人誌_書影`, so they share the object path rule), #212, #223.

## Impact

- **Migrations:** the entry function and its operation record; the purchase
  function's line kinds (a copy by operation id), with its grants re-stated.
  pgTAP for each, and `manga.sql`.
- **Client:** a new form module, `cart.js` (lines by operation id),
  `sync.js`/`idb.js` (the queued entry and its photo), `lists.js` (the entry
  shown before sync), `i18n.js`, `index.html`, `shop.css`.
- **Storage:** the app's first upload. Object paths must not depend on a row id
  the device doesn't have yet (design question).
- **Device storage:** photos wait in IndexedDB until sent; a day at Comiket may
  hold dozens. Reducing them on the device keeps that small.
- **Deploy:** a migration and `deploy:sync` (owner root steps on euterpe). To be
  used at Comiket 109 it must be deployed before the owner leaves (~2026-12-25).
- **Stack tests** in WebKit, offline and online, at 320 and 390 px.
