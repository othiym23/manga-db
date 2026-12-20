# Proposal: settle-kept-adds

Change issues: #281 (kept adds are invisible to the owner and may never be
retried) and #280 (an add can't say which status its copy gets), folded in at
Gate 1. Related: #254 (in-person NDL priority), #83 (`shopping-pwa`, archived in
#300, whose specs this modifies).

**Supersedes part of `add-status-and-pending-release`.** That Gate 1 proposal
(2026-12-18, workspace `manga-db-workspaces/propose-shop-status`, unpushed, its
questions unanswered) covered #280, #281 and #282 in one change. At Gate 1 the
owner chose to split it into two changes: this one takes #280 and #281,
rewritten against `main` after receipt-details (#306); #282 is the separate
change `release-pending-copies`.

The owner found both at Kinokuniya San Francisco on 2026-12-18 and wants them
settled before leaving for Japan around 2026-12-25.

## Why

Two of the owner's adds from that trip are kept on euterpe (#281, read
2026-12-18): add 2 (9784065462263, 講談社, a new release) with reason
`not_found`, and add 1 (9784825101210) with reason `ambiguous`, detail "2
publishers". Neither has a copy. The issue asks whether a `not_found` add is
retried, and where the owner sees a kept add and what can be done with it.

The owner also wants add 2 in `research`, and nothing lets them say so (#280):
"there is no way to set the (eventual) state of a new volume 'to add' volume to
'research', 'queued', or 'want' after it goes through the discovery queue".

### What the code does today

- **An add carries no status.** `shop_add` holds an ISBN, a title and a note
  (`supabase/migrations/20261215000100_shop_purchases.sql:38-50`), and
  `apply_add` creates every new copy as `want`
  (`supabase/migrations/20261219000200_receipt_details.sql:1758`).
- **Only `not_found` is retried, weekly, for ever.** The add tick takes queued
  adds and `not_found` adds whose kept row is older than `RETRY_NOT_FOUND`, 7
  days (`scripts/discover/adds.py:50`, `:75-82`). Each miss rewrites the kept
  row, and its `modified_at` dates the next retry
  (`supabase/migrations/20261215000200_shop_add_processing.sql:38-41`, `:47-51`;
  trigger at `20261215000100_shop_purchases.sql:146`). An unreadable NDL reply
  is kept as `not_found` too (`adds.py:444-445`). The spec allows "at most once
  a week" (`openspec/specs/catalog/volume-drafts/spec.md:92`). So add 2 is due
  again about 2026-12-25, and every week after, with no end. Gate 1 keeps this
  schedule (question 2).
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

- **An add carries its copy's status (#280).** The add form, from a search or a
  scan, offers `want`, `queued` and `research` (#280 names them 欲しい / 後で /
  調べる), `want` by default; the status is stored on the add, and the processor
  gives the new copy that status. Existing adds read `want`. A volume added at
  checkout is bought, so it offers no choice, and its copy is still `purchased`
  (or `duplicate`). The owner can change the status of an add until it is
  `added` or `withdrawn`.
- **Kept adds ask for the owner in the shop app.** The app shows how many kept
  adds need the owner, beside the unsent count, and lists them first. Each shows
  its reason, detail and status, and for a `not_found` add the date of its next
  retry. `already_tracked` adds are shown but not counted (question 3).
- **Retry, withdraw, and choose the 出版社.** For each kept add the owner can:
  - **retry** it: it goes back to `queued` and the next add pass looks it up
    again, whatever its reason;
  - **choose the 出版社**, when several matched: the kept add names the matching
    出版社, and the chosen one is used when the add is looked up again;
  - **withdraw** it: a new outcome, `withdrawn`, kept for the record, never
    looked up again.

  These writes, and a change of status, go through the app's offline write
  queue, as the cart's do.

- **`not_found` stays retried weekly, without end** (question 2), as today. The
  kept list shows when it is next retried, so the owner never has to remember to
  look.
- **The add queue's outcomes** become `queued`, `added`, `kept` or `withdrawn`.
- **Other kept cases are a known gap.** The other `ambiguous` situations
  (several 著作, no volume number, an edition marker, a spin-off subtitle, a 巻
  without an ISBN), `unknown_publisher` and `title_only` get only retry and
  withdraw in the app. Fixing their cause outside the app is not the design: the
  owner calls requiring fixes in Studio an antipattern. Which further actions
  the app needs is found while testing it over the next week, and tracked in a
  follow-up issue (to be filed).

**What happens to the two adds.** Once this is deployed, the owner sets add 2's
status to `research` in the kept list, and its weekly retry creates the copy as
`research` once NDL has the record. If today's weekly retry finds the record
first (about 2026-12-25), it becomes a `want` copy before this ships, and its
status is changed by hand. Add 1 is retried from the app, so that its kept row
names its two 出版社, and the owner chooses one (or, if they are one publisher
entered twice, the rows are merged and the add retried: question 8).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `catalog/volume-drafts`:
  - modified "An add records an untracked volume": the add's status, changing it
    until the add is settled, and the `withdrawn` outcome;
  - modified "Processing adds a found volume to the want list": the new copy
    gets the add's status, and a chosen 出版社 is used;
  - modified "Adds that cannot be settled are kept": naming the matching
    出版社, the weekly `not_found` retry readable with its next date, and no
    other reason retried unless the owner asks;
  - added "The owner settles a kept add": retry, choose the 出版社, withdraw.
- `client/shopping-pwa`: added "An add says which status its copy gets" and
  "Kept adds ask for the owner".

**Order with receipt-details.** receipt-details (#253) is merged but not yet
archived, and its deltas modify `catalog/volume-drafts` "Processing adds a found
volume to the want list" and "A bought add keeps its purchase". This change now
modifies "Processing adds a found volume to the want list" too, and its delta is
written against receipt-details' text of it, so **receipt-details archives
first**. "A bought add keeps its purchase" is unchanged here: a bought add is
made at checkout, which offers no status, so its copy is still `purchased`
rather than `want`.

## Gate 1 (owner, 2026-12-19)

**Approach:** two separate changes, this one and `release-pending-copies`,
replace `add-status-and-pending-release` (Approach A).

1. **Fold #280 into this change?** **Yes.** The change covers #280 and #281; the
   deltas carry #280's requirements: an add stores the owner's chosen status
   (`want`, `queued` or `research`, default `want`), and the processor applies
   it when it creates the copy.
2. **The `not_found` retry schedule?** **Weekly, without end** (today's
   behaviour), not the recommended daily for 30 days. The owner: "I prefer
   weekly for not-found adds without end. I want to avoid periodic tasks that I
   need to remember to do, so if we did want to switch to manual retry, we'd
   need some kind of affordance to bring to my attention that there are IDs
   without information." The kept list shows a `not_found` add's next retry
   date.
3. **Which kept adds are counted as needing you?** Accepted as recommended:
   every kept add except `already_tracked`, which is shown as 登録済み and not
   counted. A `not_found` add is counted, with its next retry date.
4. **What can you do with a kept add in the app?** Retry, withdraw, and choose
   the 出版社 when several matched, as a starting point. The owner: "I feel very
   strongly that requiring fixes in Studio is an antipattern, but I think those
   three actions are a good place to start, and when we test the app over the
   next week, we should figure out what other actions need to be available." The
   other kept cases are a known gap, tracked in a follow-up issue (to be filed).
5. **Where are kept adds shown?** Accepted: the shop app only.
6. **Withdrawn: keep the add, or delete it?** Accepted: keep it, as a
   `withdrawn` outcome in its own side table, like `shop_add_kept` (ADR-006).
7. **Offline:** accepted: retry, withdraw, choose and a change of status go
   through the offline write queue.
8. **Add 1's two 出版社: one publisher entered twice?** Not answered; an owner
   check, not a blocker. If they are one publisher, merging the rows and
   retrying settles add 1 without the choose action.

**Open note for Gate 2.** #280 names the statuses 欲しい / 後で / 調べる; since
#299 the app labels them 買いたい / 購入保留中 / 調査中
(`app/shop/i18n.js:142-144`). The spec says the add form uses the app's status
labels; the design confirms the words with the owner.

## Open findings on the files this change touches (workflow rule 6)

Searched open issues for `adds.py`, `apply_add`, `keep_add`, `shop_add`,
`adds.js` and `kept` (2026-12-19).

- **#280:** folded in (Gate 1 question 1).
- **#254:** left open. If its priorities land, the weekly `not_found` retries
  are scheduled work, not in-person lookups.

## Impact

- **Schema:** one migration.
  - `shop_add` gains its copy's status (CHECK: `want`, `queued`, `research`; NOT
    NULL, default `want`), and an owner function changes it until the add is
    `added` or `withdrawn`.
  - `apply_add` gives a new, unbought copy the add's status, and uses a chosen
    出版社.
  - A `withdrawn` outcome table, with `shop_add_outcome_exclusive`
    (`20261215000100_shop_purchases.sql:154-185`) extended to it, and
    `shop_add_state` reading the status, `withdrawn`, a `not_found` add's next
    retry date, and the 出版社 a kept add names.
  - The 出版社 that matched a kept add, and the one the owner chose, each in its
    own table (ADR-006: a missing relationship is a row elsewhere).
  - `keep_add` records the matching 出版社; owner functions to retry, choose,
    withdraw and set the status, granted to `authenticated` (aal2, as the other
    owner writes).
  - pgTAP tests and a regenerated `manga.sql`.
- **Worker:** `scripts/discover/adds.py`: the matching 出版社 passed to
  `keep_add`, and the chosen 出版社 used by `describe`. The retry interval is
  unchanged. No new NDL client; requests go through the existing add tick.
- **Shop app:** `adds.js`, `app.js`, `index.html`, `i18n.js` (the status choice,
  count, order, next retry date, actions) and `sync.js` (new outbox kinds, and
  the status on an add), with WebKit tests.
- **Deploy:** `deploy:migrate`, `deploy:sync`, the worker rebuild
  (`deploy/README.md` step 12) and the app files: the owner's root steps on
  euterpe.

## Relies on / affects

- **ADR-006:** each outcome and each matched or chosen 出版社 is a side table,
  never a nullable column; the add's status is NOT NULL with a default.
- **ADR-007:** the owner functions are SERIALIZABLE; the app retries on 40001.
- **ADR-008:** no new Japanese identifier; new columns and tables are English,
  like `shop_add`'s. UI labels reuse the app's existing words where they exist.
- **ADR-012:** retries take ordinary NDL turns.
- **`docs/domain/`:** none.

## Non-goals

- Entering a whole volume by hand in the app.
- Actions for kept cases beyond retry, withdraw and choose the 出版社: the
  follow-up issue (to be filed), after a week of testing.
- Showing kept adds on the triage page.
- Changing the `not_found` retry schedule (Gate 1 question 2).
- Settling a discovered `pending` copy through an add (the earlier proposal's
  question 8): an add whose ISBN is already tracked stays kept as "already
  tracked".
- Changing how the processor matches a record, or the add tick's pace.
- Retrying `already_tracked` adds, which need nothing.
- Discovered `pending` copies (#282, change `release-pending-copies`).
