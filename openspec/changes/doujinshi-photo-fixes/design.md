# Design: doujinshi-photo-fixes

Light path: this is the design, with no `plan.md`. The spec delta is the
authority.

## Context

doujinshi-entry part two (#520) shipped the cover photo. Its final review left
eight findings (#512 to #519). The owner asked on 2026-12-24 for the five small
ones to be fixed together, and decided #514 (the toggle stays).

## Decisions

### D1. #514: keep the toggle, test it

`entry-form.js` (~803) already blurs a revealed photo on a second tap. Only the
spec's text and a test change: `test_photo_blur` gains "A second tap blurs it
again".

### D2. #515: send without the cover, and say so

In `submit` (entry-form.js ~560), when `state.photo` is set but
`get("photos", photo.key)` finds nothing:

- the entry is queued without a cover item, as today;
- the app's status line, which is a polite live region, says
  `entry.photoLost`: 「写真が端末に見つからないため、表紙なしで「{title}」を登録しました」 /
  "The photo wasn't found on this device, so 「{title}」 was entered without a
  cover".

The message stays until the next entry starts. _Implemented as:_ the form closes
on a send, so "the form's status line" is the app's `#message` (a
`role="status"` line above the panels), set through a new form hook, `notice`,
and cleared when the form next opens. It is kept apart from the app's other
messages and shown after them, so a failure or a refused pass shown meanwhile
doesn't replace it (review M3). _Rejected:_ blocking the send, because the entry
matters more than its cover, and the owner can add the cover later from the
library.

### D3. #516 withdrawn: every Storage 403 on a cover is curable by signing in

#516 asked for a Storage 403 to go to 要確認, on the premise that a policy
refusal is permanent. It isn't, for this bucket. The cover bucket's one policy
(`manga_megami_owner_aal2`, `supabase/storage/setup.sql`) is `TO authenticated`,
and its only condition beyond the bucket name is `aal = 'aal2'`. So Storage's
`new row violates row-level security policy` means a token below aal2, or the
anon key (no session), and signing in again cures both. The owner withdrew #516
on 2026-12-24 on the review's finding.

- **The evidence (task 2.1):** the live capture,
  `tests/deploy/fixtures/storage_refused.json` (local stack, 2026-12-24). An
  expired token, a token with a bad signature, and the owner's real aal1 token
  all answer HTTP 400 with `statusCode` "403", `error` "Unauthorized" and `code`
  "AccessDenied". Only `message` differs: `"exp" claim timestamp check failed`,
  `signature verification failed`, and
  `new row violates row-level security policy`. Every one is a session problem.
- **Kept:** `uploadOutcome` treats 401 and 403 as `auth`, as before: the pass
  holds, `leftAfterAuthError` re-reads the session, and the cover stays queued
  with its photo. Size and MIME refusals still fall through to `attention`.
- **Pinned:** `tests/app/test_shop_entry.py` (`cover.refused`: each captured
  reply → `auth`), and `test_photo_upload_retried`, whose first upload gets the
  RLS reply and whose cover stays queued, never in 要確認.

### D4. #513: don't resurrect a dismissed cover

`toAttention` (sync.js ~859) reads the entry's `outbox` row inside its
transaction. If it's gone, the owner has dismissed it, so the cover is not put
in `attention`, and any photo still under its `photo_key` is deleted. That
covers a cover whose entry was dismissed while the cover was being replayed.

The pass's requeue (after a `stop`, `auth` or `retry` outcome) does the same for
every kind: in one transaction it writes the entry back only if its outbox row
is still there (review I1), so a cover dismissed while its lookup failed isn't
put back either.

### D5. Tests and the naming check

- **#518:** pgTAP 110's two lookbehinds become alternations of the exact names,
  `(?<!record_)(?<!attach_)` → a check that exempts only `record_doujinshi` and
  `attach_doujinshi_cover`, on both sides (`\w(record|attach)_doujinshi`,
  `record_doujinshi\w`, `attach_doujinshi(?!_cover\M)`; review M1).
- **#519:** `test_idb_upgrade_keeps_queue` drops the `world` fixture.
- **#517:** `test_attach_cover_first_is_main_race` runs the race at READ
  COMMITTED, where the `FOR UPDATE` decides it: both sessions succeed and only
  session 1's cover is main; without the lock, session 2 fails 23505 on
  `同人誌_書影_one_main_idx`. At the roles' default, SERIALIZABLE, session 2's
  snapshot predates session 1's commit, so it fails 40001 with or without the
  lock (never 23505, never two mains), and sync.js's 40001 retry attaches it as
  not main; the test pins that too.

## Risks / Trade-offs

- **A cover held behind a session problem holds the pass,** as before: the later
  writes wait until the owner signs in again. That is the cure, and the app
  already sends the owner to sign-in when the session has left aal2.

## Migration Plan

None: client only, plus tests. `deploy:sync` ships it.
