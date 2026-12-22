# Proposal: doujinshi-entry

Change issue: #312. **Full path** (docs/workflow.md): it adds a database
function, the app's first upload to Storage, a new kind of queued write and a
new form, so the design and the plan each get their own gate. The owner answered
Gate 1's questions on 2026-12-22 (below). `design.md` lists the decisions
already made and the questions left open; `tasks.md` is a placeholder until the
plan.

## Why

The owner will be at Comiket 109, which runs three days (owner, 2026-12-22).
Today a 同人誌 bought there can go into the app only as an uncatalogued line of
kind 同人誌 on the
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

**Event purchases have no 購入** (owner, Gate 1 answer 1): "Most of these are
very quick cash transactions with no receipt." When the event is the "store",
there is no individual purchase: the form sets the copy's status directly, and a
copy bought at the event is recorded `purchased` with its purchase date. The
会計 board and the purchase function are not involved.

#312's body puts this after #305 (ガレット as 同人誌), which reshapes the
同人誌 entity. The owner has put #312 first and accepted the rework that
follows; "What #305 may reshape" below says what that rework is likely to be.

## What Changes

- **A 同人誌 is entered in one step.** A new database function records, in one
  transaction and idempotently by the client's operation id:
  - the 同人誌, with its title, its 成人指定 (chosen, never defaulted) and the
    date as its `publication_date`;
  - its サークル in order: each either an existing circle or a new one, given
    by 優先名称, 優先名称の読み and an optional romanized name, whose access
    point the function assigns (the name, plus `(2)`, `(3)`, … on collision, as
    for every circle);
  - its event: an existing iteration, or a held 即売会 and a 回次, the iteration
    being created when it does not exist yet (a new 即売会 is not created here);
  - its access point, built by the existing function, with the next free numeric
    qualifier when another 同人誌 already holds the base;
  - one 個別資料 in the status the owner chose: `pending` (a book a circle
    announced for a coming event), `want`, `purchased` or `shelved`. A
    `purchased` copy takes the date as its `purchase_date`.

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
  - the date is a day of the event: where the iteration has a schedule
    (`即売会_回次_開催`, its first and last days), the form offers those days,
    today first when it is one of them; otherwise it takes any date, today by
    default;
  - the status defaults to `purchased` when the date is today (so at the event
    whether or not its schedule is held), and to `want` otherwise;
  - the 成人指定 is one of the four held values, with no value chosen until the
    owner chooses one;
  - before sending, a 同人誌 with the same title and first circle in the synced
    data is shown, so the owner can take that one instead of making a second;
  - the cover photo is blurred once an adult 成人指定 (成人向け（性） or
    成人向け（暴力）) is chosen, with a tap to show it (owner, answer 5).

  The new 同人誌 shows at once on the device (circle browsing, and the market
  preset when its copy is wanted), and is replaced by the server's row after the
  next sync.

- **A held 同人誌 is marked bought.** A wanted or `pending` 同人誌 copy (on its
  market card, in circle browsing, or offered by the form as already held) gets
  「購入済みにする」, which sets it `purchased` with the event's date, with no
  購入, through the write queue and under the same "status changed elsewhere"
  check as the cart button. Without it, a wanted book bought at the event could
  reach `purchased` only through the 会計 board, which answer 1 rules out.

- **Through the write queue.** The entry is a queued write like a cart change,
  under its own operation id, so an offline day at the event needs no network. A
  refusal is listed as needing attention, as for every queued write, and the
  cover waits with it.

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
- **A 購入 for event purchases**, and any use of the 会計 board or the purchase
  function by this form (owner, answer 1).
- **Showing 同人誌 covers** on the market cards or in circle browsing (the form
  shows only its own photo, blurred when adult).
- **Creating a 即売会** (owner, answer 6: "deal with event entry later").
  Creating a missing 回次 of a held 即売会 is in scope. Event schedules
  (`即売会_回次_開催`) are not entered here either.
- **Bulk 成人指定 updates** (#212).
- **Circle placements** (配置場所, 参加日) and circle members. A circle created
  here has no members; adding them stays in Studio.
- **Attaching an uncatalogued 同人誌 line to a 同人誌 entered later** (owner,
  answer 4: "not in this issue").
- **#305's model changes**: series links, editions, the 458 JAN.
- **Airtable.** A 同人誌 entered here is not in Airtable, and the loader never
  touches it (it has no ledger row). Entering the same book in both makes two
  同人誌, the second with a `(2)` qualifier.

## Owner answers (Gate 1, 2026-12-22)

1. **Store:** at an event there is no individual purchase: "very quick cash
   transactions with no receipt". No 購入; the copy's status is set directly.
2. **Statuses:** `pending`, `want`, `purchased` and `shelved`; `pending` because
   "some circles announce doujinshi for upcoming markets".
3. **Date:** the date of the event, today by default, or a day of the event
   where one can be associated.
4. **Taking over uncatalogued lines:** "not in this issue".
5. **Adult photos:** blurred once an adult 成人指定 is chosen, with a tap to
   show (recommendation accepted).
6. **New 即売会:** "deal with event entry later".
7. **Cut line:** the entry and its copy first, the cover photo second
   (recommendation accepted). The plan orders its tasks to match, so the core
   can be deployed alone if the photo isn't ready before the trip.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/doujinshi`: a 同人誌, its circles, event and copy entered in one
  idempotent call; covers attached to it.
- `client/shopping-pwa`: the entry form, its dates and statuses, its cover photo
  (blurred when adult), and its place in the write queue.
- `platform/api-access`: who may call the entry function.
- `catalog/provenance`: the entered copy's origin, `doujinshi_entry` (added by
  the design, D9).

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
- **Specs:** `catalog/doujinshi`, `catalog/creator-authority` ("Circles have
  members"), `catalog/provenance` (the copy's origin), `client/shopping-pwa`
  ("Browse circles", "Offline write queue"), `platform/api-access`.
- **Related issues:** #305 (reshapes the entity), #311 (the loader's covers;
  both write `同人誌_書影`, so they share the object path rule), #212, #223.

## Impact

- **Migrations:** the entry function, its operation record and the cover
  function, with their grants. pgTAP for each, and `manga.sql`. The purchase
  function is not touched.
- **Client:** a new form module, `sync.js`/`idb.js` (the queued entry and its
  photo), `cache.js` (iteration schedules, for the event's days), `lists.js`
  (the entry shown before sync), `i18n.js`, `index.html`, `shop.css`.
- **Storage:** the app's first upload. Object paths must not depend on a row id
  the device doesn't have yet (design question).
- **Device storage:** photos wait in IndexedDB until sent; a day at Comiket may
  hold dozens. Reducing them on the device keeps that small.
- **Deploy:** a migration and `deploy:sync` (owner root steps on euterpe). To be
  used at Comiket 109 it must be deployed before the owner leaves (~2026-12-25);
  the cut line (answer 7) lets the entry and copy go first.
- **Stack tests** in WebKit, offline and online, at 320 and 390 px.
