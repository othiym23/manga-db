# Proposal: purchase-refusals

**Light path** (docs/workflow.md § The light path), proposed: the proposal, the
spec deltas, a short `design.md` and `tasks.md` go to one gate, with no
`plan.md`. The owner confirms the light path at the gate. No schema change, no
NDL request. Fixes #488.

## Why

A refused purchase can stall the shop's outbox for good. When `record_purchase`
refuses a line (SQLSTATE 55000: the copy is already on a purchase line, or its
status can't be bought), the reply reaches the app as a bare HTTP 500 with the
body `Something went wrong` and no `code`. `classifyError` (`app/shop/sync.js`)
reads a reply without a code as the network failing, so the purchase stays
queued, every later write waits behind it, and the app shows オフライン instead
of 要確認. At the till on the trip, one refused purchase would hold up every
write after it, with nothing on screen to explain why.

Reproduced on the local stack on 2026-12-23 (evidence:
`.superpowers/488-evidence.md`, outside the repository):

- **The layer is PostgREST, not envoy.** Sent straight to `rest:3000`, the
  replies match the ones through envoy, case for case.
- **The cause is PostgREST's locale.** PostgREST writes the body of every 5xx
  reply to its log on stderr. The image sets no locale, so stderr is ASCII-only:
  the first non-ASCII character throws, and Warp replaces the reply with its
  default bare 500. 4xx replies aren't logged, so they come back whole.
- **Any non-ASCII text breaks it, in MESSAGE, DETAIL or HINT,** but only when
  the SQLSTATE maps to a 5xx: 55000 did, P0001, 22023, 23503 and 23514 did not.
- **Setting `LANG=C.UTF-8` on the `rest` service fixes it.** With it, the same
  real `record_purchase` refusal returned
  `500 {"code":"55000","details":"個別資料_id=15 has a purchase line",…}`.

## What Changes

- **`deploy/compose.yaml`: the `rest` service gets `LANG: C.UTF-8`.** This is a
  deployment fix, not a migration. It covers every function, including ones
  written later, and errors that PostgreSQL raises itself (such as a 55P03 lock
  timeout naming `個別資料`). ASCII DETAILs in `record_purchase` would cover
  only that one function.
- **No client change.** With a `code`, a 55000 already goes to 要確認
  (`DATA_ERROR` in `sync.js`). It is listed with the generic text
  `購入: <server message> (55000)`. A purchase already stuck in a device's
  outbox moves to 要確認 at its first sync after the deploy.
- **No migration.** The Japanese DETAILs stay as they are. undo-bought's ASCII
  DETAILs stay too, since its client reads its HINTs.
- **Tests:** a compose test pins the setting, and a stack test drives a real
  refusal through the app and expects 要確認, not オフライン.
- **deploy/README.md:** a new step that recreates `rest` on euterpe and checks
  its `LANG`.

Shop functions whose refusals were affected (55000 with Japanese text):
`record_purchase` (both refusals), `link_publisher_variant` and
`create_publisher_for_variant` (through `_link_variant`, plus one refusal of its
own).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `platform/api-access`: ADDED "A refusal reaches the client whole". Every
  refusal arrives with its SQLSTATE and text, whatever its HTTP status and
  whatever the script of its text.
- `client/shopping-pwa`: "Offline write queue" (MODIFIED) adds a sentence saying
  a refusal is never taken for the network failing, and the scenario "A refused
  purchase reaches 要確認, not offline". The rest of the text and every other
  scenario are unchanged. No active change modifies this requirement.

## Impact

- `deploy/compose.yaml` (`rest.environment`), `tests/deploy/test_compose.py`,
  `tests/deploy/test_shop_stack.py`, `deploy/README.md`.
- euterpe: `rest` is recreated once. Not checked live (no euterpe requests). It
  runs the same image tag and the same `rest` environment, so it very likely has
  the bug, and the README step checks the fix there.
