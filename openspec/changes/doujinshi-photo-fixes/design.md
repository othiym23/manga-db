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
- the form's status line, which is a polite live region, says
  `entry.photoLost`: 「写真が端末に見つからないため、表紙なしで「{title}」を登録しました」 /
  "The photo wasn't found on this device, so 「{title}」 was entered without a
  cover".

The message stays until the next entry starts. _Implemented as:_ the form closes
on a send, so "the form's status line" is the app's `#message` (a
`role="status"` line above the panels), set through a new form hook, `notice`,
and cleared when the form next opens, only if it still shows this message.
_Rejected:_ blocking the send, because the entry matters more than its cover,
and the owner can add the cover later from the library.

### D3. #516: a Storage 403 is a refusal, not a lapsed sign-in

In `uploadOutcome` (sync.js ~619), a 403 (the HTTP status or the body's
`statusCode`) whose message says the row-level security policy refused it
returns `attention` with `reason.code` "403". Any other 403, and any 401, stays
`auth`.

- **Why:** Storage answers 403 for a policy refusal (RLS), which signing in
  again doesn't change. Holding the pass would leave every later write waiting
  behind the cover.
- **Keyed on the message (task 2.1):** the live capture
  (`tests/deploy/fixtures/storage_refused.json`, local stack, 2026-12-24) shows
  a lapsed token is not a 401. An expired token, a token with a bad signature
  and a real aal1 token the bucket's aal2 policy refuses all answer HTTP 400
  with `statusCode` "403", `error` "Unauthorized" and `code` "AccessDenied".
  Only `message` differs: `"exp" claim timestamp check failed`,
  `signature verification failed`, and
  `new row violates row-level security policy`. So the status alone can't
  separate them, and D3 matches `/row-level security/i` on the message.
- **The 要確認 text:**
  `attention.coverRefused`, 「表紙のアップロードが拒否されました」
  / "The cover's upload was refused".
- PostgREST's own 403s keep `classifyError`'s `auth`: they aren't this path.

### D4. #513: don't resurrect a dismissed cover

`toAttention` (sync.js ~859) reads the entry's `outbox` row inside its
transaction. If it's gone, the owner has dismissed it, so the cover is not put
in `attention`, and any photo still under its `photo_key` is deleted. That
covers a cover whose entry was dismissed while the cover was being replayed.

### D5. Tests and the naming check

- **#518:** pgTAP 110's two lookbehinds become alternations of the exact names,
  `(?<!record_)(?<!attach_)` → a check that exempts only `record_doujinshi` and
  `attach_doujinshi_cover`.
- **#519:** `test_idb_upgrade_keeps_queue` drops the `world` fixture.
- **#517:** `test_attach_cover_first_is_main_race` runs the race at READ
  COMMITTED, where the `FOR UPDATE` decides it: both sessions succeed and only
  session 1's cover is main; without the lock, session 2 fails 23505 on
  `同人誌_書影_one_main_idx`. At the roles' default, SERIALIZABLE, session 2's
  snapshot predates session 1's commit, so it fails 40001 with or without the
  lock (never 23505, never two mains), and sync.js's 40001 retry attaches it as
  not main; the test pins that too.

## Risks / Trade-offs

- **A 403 that really is a lapsed session** would go to 要確認 instead of
  re-signing in if D3 keyed on the status. The capture (task 2.1) found that an
  expired token does answer `statusCode` "403", so D3 keys on the message
  instead, and a lapsed token stays `auth`.
- **The message is Postgres's RLS text**, passed through by storage-api. If a
  later storage-api rewords it, a policy refusal falls back to `auth` (today's
  behaviour, holding the pass), never the reverse.
  `tests/app/test_shop_entry.py` reads the captured replies, so a re-capture
  after a stack upgrade shows it.

## Migration Plan

None: client only, plus tests. `deploy:sync` ships it.
