# Proposal: doujinshi-photo-fixes

**Light path** (docs/workflow.md § The light path): the proposal, the spec
delta, a short `design.md` and `tasks.md` are approved together at one gate. No
`plan.md`. No migration. No NDL request.

## Why

doujinshi-entry's reviews left eight findings on the 同人誌 cover photo (#512 to
#519). Five are small, and the owner asked on 2026-12-24 for them to be swept up
together. The owner also decided #514: a second tap on a revealed adult photo
blurs it again. That is a change to the spec's text.

## What Changes

- **#514, the blur toggles:** a tap on a blurred adult photo shows it clear, and
  a second tap blurs it again. It is still blurred again when the 成人指定 or
  the photo changes. This is today's behaviour, and the spec now says so.
- **#515, a lost photo is reported:** if the photo is gone from the device when
  the entry is sent, the entry is sent without a cover, and the form says so,
  naming the 同人誌, instead of dropping the cover silently.
- **#516, a refused upload needs attention:** Storage refusing the upload as not
  allowed (HTTP 400 with `statusCode` 403) puts the cover in 要確認, instead of
  holding the sync pass as if the sign-in had lapsed.
- **#513, no empty 要確認 row:** dismissing a refused entry while its cover is
  being replayed no longer brings the cover back as an empty attention row.
- **#518:** pgTAP 110's two lookbehinds exempt only `record_doujinshi` and
  `attach_doujinshi_cover`, not every `attach_doujinshi*` name.
- **#519:** `test_idb_upgrade_keeps_queue` stops taking the `world` fixture it
  doesn't use.
- **#517:** a two-session test of `attach_doujinshi_cover`'s first-is-main rule:
  two covers attached at once to a 同人誌 with none give exactly one main cover,
  the first committed, and no error.

Out of scope:

- #512 (an object left in Storage when its attach is refused) needs a cleanup
  design of its own.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: MODIFIED "An adult cover photo is blurred in the form"
  (#514) and "An entered 同人誌's cover photo is uploaded after it" (#515,
  #516).

#513, #518 and #519 change no requirement: #513 makes the app do what
"dismissing either removes both" already says (doujinshi-entry D20), and the
other two are tests.

## Impact

- `app/shop/entry-form.js` (#514's toggle is already there; #515's message).
- `app/shop/sync.js` (#513, #516).
- `app/shop/i18n.js` (two labels, for #423).
- `supabase/tests/110_apply_naming_rule.test.sql` (#518).
- `tests/deploy/test_shop_doujinshi_entry.py` (#513, #515, #516, #519, and
  #514's scenario).

## Owner question

Answered 2026-12-24: "include 517". The first-is-main race test is in scope
(tasks 2.5), built on `tests/tooling/test_concurrency.py`'s two-session harness,
which already pins `record_doujinshi`'s race. #517 is fixed by the PR.
