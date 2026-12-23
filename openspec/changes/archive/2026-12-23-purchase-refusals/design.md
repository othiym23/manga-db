# Design: purchase-refusals

Gate approved by the owner on 2026-12-23 (light path). All four recommendations:
deploy config, not a migration; Japanese labels for the refusals in #493; no
live refusal on euterpe beyond `printenv LANG`.

Light path (proposed). D1 is the finding. D2–D5 are proposals for the gate.
Evidence: `.superpowers/488-evidence.md` (local stack, 2026-12-23).

## Decisions

### D1. Root cause: PostgREST's ASCII stderr, on 5xx replies only

PostgREST (`postgrest/postgrest:v14.18`) logs the JSON body of every 5xx reply
to stderr at its default log level, `error`. The image's environment holds only
`PATH`, so the GHC runtime encodes stderr as ASCII. A non-ASCII character in the
SQLSTATE's MESSAGE, DETAIL or HINT throws while that line is written. The log
line stops at that character, and Warp answers with its default reply, a bare
`500 Something went wrong`. A 4xx reply is not logged, so P0001, 22xxx and 23xxx
refusals with Japanese text come back whole.

Envoy plays no part: requests sent straight to `rest:3000` got the same replies.
Of the RAISE statements in the schema, only 55000 maps to a 5xx (PostgREST maps
class 55 to 500). The shop reaches it, with Japanese text, from
`record_purchase` (both refusals), `link_publisher_variant` and
`create_publisher_for_variant`. PostgreSQL's own 5xx-class errors can also name
a Japanese relation, for example 55P03
`could not obtain lock on row in relation "個別資料"`.

### D2. The fix is deploy config: `LANG: C.UTF-8` on `rest`

`deploy/compose.yaml`'s `rest.environment` gains `LANG: C.UTF-8`, with a comment
citing #488. Verified on the local stack: with `rest` recreated this way, all
four failing shapes (a 55000 with Japanese DETAIL, MESSAGE or HINT, and an
XX000) and the real `record_purchase` refusal came back as JSON with their
`code`. The log lines were also written whole. Ubuntu's glibc has `C.UTF-8`
built in, so no locale package is needed.

Rejected:

- **ASCII DETAILs in a migration** (the issue's guess). This covers the
  functions we rewrite and nothing else: not the MESSAGE of `_link_variant`, not
  PostgreSQL's own errors, and not any function written later. Every future
  55000 would need someone to remember the rule.
- **`PGRST_LOG_LEVEL: crit`.** This stops the crash by no longer logging 5xx
  replies, which loses the log we would debug a 500 from.
- **Envoy settings.** Envoy is not involved (D1).

Not done: `LANG` on other services. GoTrue, Storage, imgproxy and envoy are not
Haskell, and none of them showed the fault. No other service writes a PostgreSQL
error to stderr in this way.

### D3. No client change

With a `code`, `classifyError` reads 55000 as `attention` (`DATA_ERROR`), so
`pass()` moves the purchase to 要確認 and goes on to the next write.
`attentionText` has no 55000 label for a purchase, so the item reads
`購入: copy 15 is already on a purchase line (55000)`: the server's English, as
for the other refusals that have no label. A purchase already stuck in a
device's outbox moves to 要確認 at its first sync after the deploy, with no
action from the owner. A Japanese label for the two `record_purchase` refusals
is #493, not part of this change.

### D4. Tests

- **Compose (cheap):** extend `tests/deploy/test_compose.py` with an assertion
  that `env(config, "rest")["LANG"] == "C.UTF-8"`, next to
  `test_rest_mem_limit_survives_load`.
- **Stack (the regression test):** a new test in
  `tests/deploy/test_shop_stack.py`. It records a purchase of `world["a1"]`
  server-side (`_record`), then queues a `purchase` naming `a1` in the app's
  IndexedDB outbox, followed by one later write (a cart write on `world["a2"]`),
  and syncs. It expects 「要確認 1」 in the header pill, no 「オフライン」, the
  attention item listing `(55000)`, an empty outbox, and `a2` `in cart` on the
  server. The stack copies `deploy/compose.yaml`, so the test runs with the fix
  as deployed. **Red check:** remove only the `LANG` line, marked
  `# DISABLED FOR RED CHECK`, run the test (expect オフライン, the purchase
  still queued), then restore the line and grep for the marker.
- **Stack, reply shape (the api-access scenarios):** two requests through envoy
  at aal2. One is `record_purchase` on a copy already on a purchase line
  (Japanese DETAIL); the other is `create_publisher_for_variant` on a variant
  linked to another 出版社 (Japanese MESSAGE). Each should come back as JSON
  with `code` `55000`. No browser, so it costs little.
- No new pgTAP test: the schema doesn't change.

### D5. Deploying to euterpe

A new `deploy/README.md` step, 34. On the Mac, `deploy:tunnel` plus
`deploy:sync`, because sync runs `deploy:migrated` first. Then the OWNER, on
euterpe: `/usr/local/bin/docker compose up -d rest`, which recreates `rest`
because its environment changed, then
`/usr/local/bin/docker compose exec rest printenv LANG`, which should print
`C.UTF-8`. Then the smoke test (step 7). euterpe was not probed, but it runs the
same image tag and `rest` environment (amd64), so we expect the same fault and
the same fix.

**Correction at the archive (2026-12-23):** the image on euterpe has no
`printenv`, so the deploy check is `docker inspect manga-megami-rest-1` filtered
to the LANG line (deploy/README § 34 step 3). The deploy showed `LANG=C.UTF-8`.
