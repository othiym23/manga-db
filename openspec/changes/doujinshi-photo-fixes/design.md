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

The message stays until the next entry starts. _Rejected:_ blocking the send,
because the entry matters more than its cover, and the owner can add the cover
later from the library.

### D3. #516: a Storage 403 is a refusal, not a lapsed sign-in

In `uploadOutcome` (sync.js ~619), a 403, whether it's the HTTP status or the
body's `statusCode`, returns `attention` with `reason.code` "403". A 401 stays
`auth`.

- **Why:** Storage answers 403 for a policy refusal (RLS), which signing in
  again doesn't change. Holding the pass would leave every later write waiting
  behind the cover. A lapsed token is a 401, or a 400 with `statusCode` "401",
  as the live fixture shows.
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

## Risks / Trade-offs

- **A 403 that really is a lapsed session** would now go to 要確認 instead of
  re-signing in. Supabase Storage sends 400 with `statusCode` "401" or "403" for
  an expired JWT in some versions. The live fixture
  (`tests/deploy/fixtures/storage_duplicate.json`) covers only the duplicate.
  Before relying on it, capture a reply to an expired token from the local
  stack, read-only, as the rule on live API shapes says. If an expired token
  answers "403", D3 keys on the message instead.

## Migration Plan

None: client only, plus tests. `deploy:sync` ships it.
