# Proposal: settle-kept-adds

Change issue: #281 (kept adds are invisible to the owner and may never be
retried). Related: #280 (an add's status; question 1), #254 (in-person NDL
priority), #83 (`shopping-pwa`, archived in #300, whose specs this modifies).

**Supersedes part of `add-status-and-pending-release`.** That Gate 1 proposal
(2026-12-18, workspace `manga-db-workspaces/propose-shop-status`, unpushed, its
questions unanswered) covered #280, #281 and #282 in one change. This change
takes #281 alone, rewritten against `main` after receipt-details (#306); #282 is
the separate change `release-pending-copies`. Question 1 asks whether #280 joins
this one.

The owner found it at Kinokuniya San Francisco on 2026-12-18 and wants it
settled before leaving for Japan around 2026-12-25.

## Why

Two of the owner's adds from that trip are kept on euterpe (#281, read
2026-12-18): add 2 (9784065462263, 講談社, a new release) with reason
`not_found`, and add 1 (9784825101210) with reason `ambiguous`, detail "2
publishers". Neither has a copy. The issue asks whether a `not_found` add is
retried, and where the owner sees a kept add and what can be done with it.

### What the code does today

- **Only `not_found` is retried, weekly, for ever.** The add tick takes queued
  adds and `not_found` adds whose kept row is older than `RETRY_NOT_FOUND`, 7
  days (`scripts/discover/adds.py:50`, `:75-82`). Each miss rewrites the kept
  row, and its `modified_at` dates the next retry
  (`supabase/migrations/20261215000200_shop_add_processing.sql:38-41`, `:47-51`;
  trigger at `20261215000100_shop_purchases.sql:146`). An unreadable NDL reply
  is kept as `not_found` too (`adds.py:444-445`). The spec allows "at most once
  a week" (`openspec/specs/catalog/volume-drafts/spec.md:92`). So add 2 is due
  again about 2026-12-25, and every week after, with no end.
- **No other kept reason is ever looked at again.** `_DUE` names only
  `not_found` (`adds.py:81`), and `apply_add` returns without writing for any
  other kept add
  (`supabase/migrations/20261219000200_receipt_details.sql:1613-1619`). An
  `ambiguous`, `unknown_publisher` or `title_only` add stays kept until someone
  edits the table by hand.
- **"2 publishers" doesn't say which.** `_one_publisher` keeps the add with only
  the count (`adds.py:218-229`). Two 出版社 rows match the record's
  出版社 name; it may be one publisher entered twice, or a name that matches two
  publishers.
- **The reasons** are `not_found`, `ambiguous`, `unknown_publisher`,
  `title_only` and `already_tracked`
  (`20261215000100_shop_purchases.sql:27-33`); `ambiguous` covers eight
  situations, each with its own detail (`adds.py:228`, `:250`, `:278`, `:309`,
  `:312`, `:325`, `:332`, `:408-413`, `:476`). `already_tracked` means the
  volume is already in the catalogue with a copy
  (`20261219000200_receipt_details.sql:1658-1672`), so it needs nothing from the
  owner.
- **The shop app shows kept adds, unranked and inert.** It syncs
  `shop_add_state` (`app/shop/cache.js:41`) and lists every add, newest first,
  under 追加した資料 at the foot of the 検索 view (`app/shop/adds.js:63-100`,
  `app/shop/app.js:695-696`, `app/shop/index.html:238-241`). A kept add reads
  要確認 with its reason and detail (`app/shop/i18n.js:134-140`, since #301).
  There is no count, kept adds aren't listed first, the list is seen only from
  the 検索 view, and there is no action: `shopping-pwa` Gate 2 decision 3 chose
  "no 取り下げる button in the MVP; clean-up is in Studio"
  (`app/shop/adds.js:110-112`). This change reopens that decision.
- **The triage page shows no adds** (`app/triage/triage.js` never reads
  `shop_add`).

## What Changes

- **Kept adds ask for the owner in the shop app.** The app shows how many kept
  adds need the owner, beside the unsent count, and lists them first. Each shows
  its reason and detail, and for a `not_found` add whether it is still retried
  and until when. `already_tracked` adds are shown but not counted (question 3).
- **Retry, withdraw, and choose the 出版社.** For each kept add the owner can:
  - **retry** it: it goes back to `queued` and the next add pass looks it up
    again, whatever its reason. This is also how the owner finishes an add after
    fixing its cause in Studio (adding an unknown 出版社, merging two rows for
    one publisher, linking a 巻 that has no ISBN);
  - **choose the 出版社**, when several matched: the kept add names the matching
    出版社, and the chosen one is used when the add is looked up again;
  - **withdraw** it: a new outcome, `withdrawn`, kept for the record, never
    looked up again.

  These writes go through the app's offline write queue, as the cart's do.

- **`not_found` is retried daily, for 30 days from the add** (question 2), then
  only when the owner retries it. Its state says whether it is still retried.
- **The add queue's outcomes** become `queued`, `added`, `kept` or `withdrawn`.
- **Hand entry of a whole volume stays in Studio.**

**What happens to the two adds.** Once this is deployed, add 1 is retried from
the app so that its kept row names its two 出版社; the owner chooses one, or
merges the two rows in Studio and retries. Add 2 is retried daily until 30 days
after 2026-12-18. If today's weekly retry finds its record first (about
2026-12-25), it becomes a `want` copy before this ships.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/volume-drafts`:
  - modified "An add records an untracked volume": the `withdrawn` outcome;
  - modified "Adds that cannot be settled are kept": the daily `not_found` retry
    for 30 days, its readable end, naming the matching 出版社, and no other
    reason retried unless the owner asks;
  - added "The owner settles a kept add": retry, choose the 出版社, withdraw.
- `client/shopping-pwa`: added "Kept adds ask for the owner".

**Order with receipt-details.** receipt-details (#253) is merged but not yet
archived, and its deltas modify `catalog/volume-drafts` "Processing adds a found
volume to the want list" and "A bought add keeps its purchase". This change
modifies neither, so the two archive in either order.

## Open questions for the owner (Gate 1)

1. **Fold #280 (an add's status: want, queued, research) into this change?**
   Recommend **yes**. Both change `shop_add`, the add form and the add list, and
   both need the same deploy; with #280 in, setting add 2 to `research` is one
   more action on the kept list. The deltas would gain #280's requirements
   before Gate 2. The alternative is to keep #280 apart, as its own change or as
   what remains of `add-status-and-pending-release`.
2. **The `not_found` retry schedule?** Recommend **daily, for 30 days from the
   add, then only when you retry it**: at most 30 NDL requests an add, in
   ordinary turns at the NDL lock (ADR-012), and a new release usually reaches
   NDL within days. Alternatives: weekly for ever (today: cheap, slow, never
   ends) or daily for ever (never ends).
3. **Which kept adds are counted as needing you?** Recommend **every kept add
   except `already_tracked`**, with a `not_found` add still being retried shown
   as such ("retried until 2027-01-17"). `already_tracked` means the volume is
   already catalogued with a copy, so it is shown as 登録済み and not counted.
   The alternative is to count a `not_found` add only once its retries end.
4. **What can you do with a kept add in the app?** Recommend **retry, withdraw,
   and choose the 出版社 when several matched**. The other `ambiguous` cases
   (several 著作, no volume number, an edition marker, a spin-off subtitle, a
   巻 without an ISBN) and `unknown_publisher` are fixed in Studio and then
   retried from the app. Alternatives: retry and withdraw only (choosing the
   出版社 is then done by merging rows in Studio), or full hand entry of a
   volume in the app (much larger; not before the trip).
5. **Where are kept adds shown?** Recommend **the shop app only**. The triage
   page, used at home, could list them later as a small follow-up.
6. **Withdrawn: keep the add, or delete it?** Recommend **keep it**, as a
   `withdrawn` outcome in its own side table, like `shop_add_kept` (ADR-006):
   the record of what you looked at in a shop stays. Deleting is simpler, but
   loses it.
7. **Offline:** recommend that retry, withdraw and choose **go through the
   offline write queue**, so they work in a shop with no signal and apply when
   the app is next online. The alternative is online only, with the buttons
   disabled offline.
8. **Add 1's two 出版社:** if you look in Studio before this ships, are they one
   publisher entered twice? If so, merging them and retrying settles add 1
   without the choose action, which would then matter less for question 4.

## Open findings on the files this change touches (workflow rule 6)

Searched open issues for `adds.py`, `apply_add`, `keep_add`, `shop_add`,
`adds.js` and `kept` (2026-12-19).

- **#280:** question 1.
- **#254:** left open. If its priorities land, the daily `not_found` retries are
  scheduled work, not in-person lookups.

## Impact

- **Schema:** one migration.
  - A `withdrawn` outcome table, with `shop_add_outcome_exclusive`
    (`20261215000100_shop_purchases.sql:154-185`) extended to it, and
    `shop_add_state` reading `withdrawn`, whether a `not_found` add is still
    retried, and the 出版社 a kept add names.
  - The 出版社 that matched a kept add, and the one the owner chose, each in its
    own table (ADR-006: a missing relationship is a row elsewhere).
  - `keep_add` records the matching 出版社; owner functions to retry, choose and
    withdraw, granted to `authenticated` (aal2, as the other owner writes).
  - pgTAP tests and a regenerated `manga.sql`.
- **Worker:** `scripts/discover/adds.py`: the retry interval and its 30-day end,
  the matching 出版社 passed to `keep_add`, and the chosen 出版社 used by
  `describe`. No new NDL client; requests go through the existing add tick.
- **Shop app:** `adds.js`, `app.js`, `index.html`, `i18n.js` (count, order,
  retry state, actions) and `sync.js` (new outbox kinds), with WebKit tests.
- **Deploy:** `deploy:migrate`, `deploy:sync`, the worker rebuild
  (`deploy/README.md` step 12) and the app files: the owner's root steps on
  euterpe.

## Relies on / affects

- **ADR-006:** each outcome and each matched or chosen 出版社 is a side table,
  never a nullable column.
- **ADR-007:** the owner functions are SERIALIZABLE; the app retries on 40001.
- **ADR-008:** no new Japanese identifier; new columns and tables are English,
  like `shop_add`'s. UI labels reuse the app's existing words where they exist.
- **ADR-012:** retries take ordinary NDL turns.
- **`docs/domain/`:** none.

## Non-goals

- Entering a whole volume by hand in the app.
- Showing kept adds on the triage page.
- An add's status (#280), unless question 1 folds it in.
- Changing how the processor matches a record, or the add tick's pace.
- Retrying `already_tracked` adds, which need nothing.
- Discovered `pending` copies (#282, change `release-pending-copies`).
