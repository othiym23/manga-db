# triage-layout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新刊 shows its three kinds apart (要確認, 追加した資料, 候補). Its
candidates are drawn as the shop's cards, grouped by 出版社 › シリーズ, folded
per 著作 at 3 or more, and ordered by release date with 百合を先に. An owned
scan result shows its cover and mark, and those are saved on the device once the
owner chooses 「表紙を保存」.

**Architecture:** One migration appends columns to `discovery_candidates`,
`isbn_holding` and `shop_add_state` (`CREATE OR REPLACE VIEW`), and recreates
`isbn_lookup` with three more OUT columns. The client's ordering, folding, add
listing and image-keeping rules are pure functions (`app/shop/candidates.js`,
`adds.js`, `cache.js`), tested in bun. `triage.js`, `app.js` and `scan.js` draw
from them.

**Tech Stack:** PostgreSQL 17 (supabase/postgres 17.12.0.006), pgTAP, vanilla JS
PWA, bun for `tests/app`, Python 3.14 with psycopg 3 and pytest, WebKit through
Playwright for the stack tests.

**Spec:** `openspec/changes/triage-layout/proposal.md`, the spec deltas
`specs/client/triage-page/spec.md` and `specs/client/shopping-pwa/spec.md`, and
`design.md` (D1 to D9, approved at Gate 2 on 2026-12-22, on d807448d). The
deltas are the authority.

**Gate 3 decisions (owner, 2026-12-22), folded in below:**

1. **Owned covers are saved at 600 px,** the size and key list copies already
   use. There is no `OWNED_WIDTH`: `ownedImagesOf` gives images with no `width`,
   so `download` asks for `WIDTH` and the key is the list copies' key (Task 7).
2. **An add kept as `already_tracked` (登録済み) counts as settled,** from its
   `shop_add_kept.created_at`. `shop_add_state.settled_at` takes it (Task 2),
   and `addSection`'s 7 days apply to it (Task 3).

## Global Constraints

- **Version control.** jj only: `jj commit -m …` per task, in this workspace
  (`docs/workflow.md` § Version control). Never a git write command.
- **No NDL request,** from tests or by hand; nothing here needs one. The hook
  `.claude/hooks/ndl-ask.sh` gates any real request. No euterpe access: Task 1's
  live count is the owner's command.
- **The migration** is `supabase/migrations/20261223000200_triage_layout.sql`,
  after main's latest (`20261223000100`). If main has moved past it, renumber it
  after main's latest. No deployed migration is edited.
- **Appended, never reordered** (D8): every replaced view keeps its existing
  columns in their places, new ones after them. `isbn_lookup`'s new OUT columns
  come last too.
- **`manga.sql`** only from `mise run db:dump`. **`sw.js`'s `VERSION`** only
  from `mise run shop:version`, run at the end of every task that changes
  `app/shop/` (`tests/app/test_shop_files.py` checks it).
- **The client copes with the columns being absent** (D8): every new field is
  read with `?? null` (or `?? []`), and a row without it draws as today's look
  for that field.
- **SQL** (`.claude/rules/schema.md`): sqlfluff (`mise run check:sql`); views
  `security_invoker`; `COMMENT ON VIEW`/`COLUMN` naming `(triage-layout D8)`;
  `isbn_lookup` stays `LANGUAGE plpgsql STABLE`, INVOKER, with
  `#variable_conflict use_column`, as today.
- **Controls** keep the shop's `button` rule: `white-space: nowrap`, at least 44
  × 44 CSS px.
- **Labels:** every new string is a pair in `i18n.js`, as the design's label
  table drafts it; final wording is #423's.
- **Commands for the owner** are one line each, with no `\` continuation and no
  `sudo`; secrets come from `op` into environment variables, never arguments.
- **Tests carry their weight.** Pure rules are pinned in `tests/app` (one bun
  process per file); a stack test covers several scenarios in one world. Extend
  the existing helpers (`add_candidate`, `_world`, `SHORT_STORAGE`,
  `IMAGE_KEYS`) rather than building new worlds.
- **Markdown** passes `mise run format`; Python passes ruff (`mise run check`).

## Review Focus

1. **Pruning deletes the owned covers.** `saveImages()` today prunes every image
   `shop_copy` does not name, so the sync after a fill would delete every owned
   cover. Expected: the prune keeps `keepKeys(holdings, copies)`, the union
   (Task 7, `test_keep_keys_union`, and `test_owned_result_images`' second sync
   fetching nothing).
2. **A snapshot from before the deploy.** `shop_add_state` rows with no
   `settled_at` and `isbn_holding` rows with no `cover_path`. Expected: an
   `added` add with no `settled_at` stays listed until the next sync brings the
   column; no image is asked for; nothing throws (Task 3,
   `test_rows_without_new_columns`).
3. **A kept add the owner has just acted on.** Its action is queued, so
   `needsOwner` turns false. Expected: it leaves 要確認 for 追加した資料
   reading 送信待ち, and 要確認's count drops by one (Task 4,
   `test_triage_sections`).
4. **Ties in the release order.** Same date, same 出版社: the order must not
   shuffle between loads. Expected: ties fall back to `created_at` descending,
   then `個別資料_id` descending (Task 3, `test_order_ties_are_stable`).
5. **Counts after a decision inside a fold.** The fold's summary, 候補's heading
   count and the bar's `#title-count` must agree. Expected: all three drop by
   one, and a fold left with 2 stays folded (Task 5,
   `test_triage_groups_and_folds`).

---

### Task 1: Measure the cover total (D9)

**Files:**

- Modify: `openspec/changes/triage-layout/design.md` (D9: the measured numbers)

**Interfaces:**

- Produces: `OWNED_IMAGE_BYTES` (the mean resized cover, in bytes), which Task 7
  writes into `cache.js`. (Done: D9 records 1,830 covers, about 70 KB each at
  600 px, about 130 MB, and 130 marks.)

- [x] **Step 1: The owner's live count.** With `mise run deploy:tunnel` running
      in another terminal, the owner runs this read-only query (one line):

  ```fish
  env PGPASSWORD="$(op item get manga-megami --fields label=POSTGRES_PASSWORD --reveal)" PGOPTIONS='-c default_transaction_read_only=on' psql "postgresql://postgres@127.0.0.1:15432/postgres" -c "SELECT count(*) AS covers, round(avg((o.metadata->>'size')::bigint) / 1024) AS avg_original_kb, round(sum((o.metadata->>'size')::bigint) / 1048576.0) AS originals_mb FROM 書影 AS b JOIN storage.objects AS o ON o.bucket_id = 'cover_image' AND o.name = b.image_path WHERE b.is_main AND EXISTS (SELECT 1 FROM 個別資料 AS c WHERE c.体現形_id = b.体現形_id AND c.status IN ('purchased', 'shelved', 'boxed', 'stored', 'superseded'));" -c "SELECT count(*) AS marks FROM 結合商標;"
  ```

  It prints the number of owned 体現形 with a main 書影, their originals' mean
  and total size, and the number of marks.

- [x] **Step 2: The local estimate,** so nothing waits on Step 1:
  - **Count:** the Airtable census's owned 紙単行本 (1,031 shelved + 740
    purchased + 57 boxed = 1,828) is the upper bound on owned 体現形 with a
    書影.
  - **Size:** take 5 real manga covers at hand (JPEGs saved from Safari), and
    resize each as imgproxy would at 2× the 52 px thumbnail and at today's 600
    px:
    `sips --resampleWidth 104 -s format jpeg -s formatOptions 80 in.jpg --out w104.jpg`
    (and `600`). imgproxy serves WebP at 80 (`IMGPROXY_AUTO_WEBP`), which is
    smaller, so JPEG is an upper bound. Average the outputs.
  - **Expected order of size:** ~6 KB × 1,828 ≈ 11 MB at 104 px; ~70 KB × 1,828
    ≈ 125 MB at 600 px. Marks add at most ~80 × 70 KB.
- [x] **Step 3: Record it in D9,** under "Within a PWA's limits": the count
      (live when Step 1 has run, else the estimate, marked as such), the mean
      resized size at 104 and 600 px, the total at each, and the iOS quota it is
      checked against (WebKit's Home Screen web app quota; checked on the
      owner's iPhone in Gate 4 through the ☰ storage line). If the 600 px total
      fits within a tenth of the quota, say so: the owner may then prefer one
      size for both (see the design gap on the full-size tap).
- [x] **Step 4: Format and commit.** `mise run format`, then
      `jj commit -m "docs(openspec): triage-layout D9, the owned cover total (#420)"`

### Task 2: The migration

**Files:**

- Create: `supabase/migrations/20261223000200_triage_layout.sql`
- Create: `supabase/tests/410_triage_layout.test.sql`
- Modify: `manga.sql` (by `mise run db:dump` only)

**Interfaces:**

- Produces:
  - **`discovery_candidates`**, its 9 columns unchanged, then `著作_id integer`,
    `シリーズ_id integer`, `シリーズ text`, `cover_path text`, `mark_path text`,
    `mark_mime text`, `term_ids integer[]` (never NULL: `'{}'`). `ORDER BY`
    unchanged.
  - **`isbn_holding`**, its 9 columns unchanged, then `cover_path`, `mark_path`,
    `mark_mime` (text).
  - **`shop_add_state`**, its columns unchanged, then `settled_at timestamptz`:
    `coalesce(d.created_at, w.created_at, CASE WHEN k.reason = 'already_tracked' THEN k.created_at END)`
    (the `shop_add_added`, `shop_add_withdrawn` or, for 登録済み,
    `shop_add_kept` row's; Gate 3), NULL while queued or kept for another
    reason.
  - **`isbn_lookup(isbn text)`**, its 18 OUT columns unchanged, then
    `cover_path text, mark_path text, mark_mime text`. EXECUTE for
    `authenticated, discovery_worker, service_role` (as the default privileges
    gave it), none for `public` or `anon`.
  - Every image column is computed as `shop_copy` computes it: `書影` with
    `is_main` for the cover; `体現形_実効_結合商標` → `結合商標` for the mark,
    else the 出版社's first `結合商標` by `display_order, id`.

- [x] **Step 1: Write the failing pgTAP file** `410_triage_layout.test.sql`, one
      transaction, fixtures in the 41000 block. Copy 140's
      `pg_temp.as_role_value`. Fixtures: 出版社 P with a mark (display_order 1)
      and a second one (display_order 2); シリーズ S of P with a mark and a
      default term 百合 (`シリーズ_統制語`); 著作 W; two pending, non-loaded
      体現形 in S, one with a main 書影; one pending 体現形 of P with no
      シリーズ; one shelved 体現形 in S with a main 書影 and an ISBN; five adds
      (one added 3 days ago, one withdrawn, one queued, one kept
      `already_tracked`, one kept `not_found`). Cases:
  - `discovery_candidates: old columns keep their places` —
    `information_schema.columns` ordinal positions: the 9 old names at 1–9, the
    7 new ones at 10–16 in the order above.
  - `discovery_candidates: 著作, シリーズ, cover and the シリーズ mark` — the
    covered candidate's `著作_id`, `シリーズ_id`, `シリーズ`, `cover_path`,
    `mark_path`, `mark_mime`.
  - `discovery_candidates: the 出版社's first mark without a シリーズ` — the
    no-シリーズ candidate's `mark_path` is P's display_order 1 mark; `シリーズ`
    NULL; `cover_path` NULL.
  - `discovery_candidates: term_ids carry the シリーズ default` — 百合's id is
    in `term_ids` of both S candidates; the no-シリーズ one has `'{}'`.
  - `isbn_holding: old columns keep their places; cover and mark` — positions,
    and the shelved 体現形's three values.
  - `isbn_lookup: cover and mark, at aal2` —
    `as_role_value('authenticated', '{"role":"authenticated","aal":"aal2"}', …)`
    returns the shelved ISBN's `cover_path` and `mark_path`.
  - `isbn_lookup: OUT columns appended` — `proargnames` ends with
    `cover_path, mark_path, mark_mime`, and its first 19 names (the input
    included) are today's.
  - `isbn_lookup: grants` — `has_function_privilege` false for `anon`; true for
    `authenticated`, `service_role` and `discovery_worker`.
  - `shop_add_state: settled_at from the added row, not later changes` —
    `settled_at` equals the `shop_add_added` row's `created_at` after an
    `UPDATE shop_add_added SET 個別資料_id = 個別資料_id` (the trigger moves its
    `modified_at`) and a `shop_add_warning` insert.
  - `shop_add_state: settled_at for withdrawn; NULL while queued` — the
    withdrawn row's `created_at`; NULL for the queued add.
  - `shop_add_state: settled_at for 登録済み, not for 該当なし` (Gate 3) — the
    `already_tracked` kept row's `created_at`, unmoved by an update to the kept
    row; NULL for the `not_found` one.
  - **Ruling (implementation):** the no-シリーズ candidate is in a second
    著作. A シリーズ default applies to the whole 著作 (`巻_実効_統制語` reads
    `著作_実効_統制語`), so a no-シリーズ 巻 of W carries 百合 too, as
    `shop_copy.term_ids` would. Also added:
    `shop_add_state: settled_at appended after warnings` (the Appended rule).
- [x] **Step 2: Run it and see it fail.** `mise run db:test`. Expected: 410
      fails on the missing columns; 000 to 400 pass.
- [x] **Step 3: Write the migration.** Header comment naming the change, D8 and
      the spec requirements. Each view body is copied from its latest definition
      with the new columns appended: `discovery_candidates` from
      `20261213000100_discovery_workers.sql` (add
      `LEFT JOIN 体現形_一覧 AS s ON s.体現形_id = t.id` for the シリーズ, and
      `h.著作_id`); `isbn_holding` from `20261222000300_shop_magazines.sql`;
      `shop_add_state` from `20261222000100_kept_add_new_work.sql`.
      `isbn_lookup`: `DROP FUNCTION isbn_lookup(text);` then `CREATE FUNCTION`
      with the body of `20261206001100_apply_naming_rule.sql`, the three joins
      added and their columns added to `GROUP BY`; then its `COMMENT`, and
      `REVOKE ALL ON FUNCTION isbn_lookup(text) FROM public, anon;`
      `GRANT EXECUTE ON FUNCTION isbn_lookup(text) TO authenticated, discovery_worker, service_role;`.
      `COMMENT ON COLUMN` for each new column, as `shop_copy`'s read.
      `discovery_candidates`' view comment gains "with its 著作, シリーズ, main
      書影, effective mark and effective terms (triage-layout D8)". Re-state
      `REVOKE ALL ON discovery_candidates FROM anon, discovery_worker;`.
- [x] **Step 4: Regenerate the snapshot.** `mise run db:dump`, then
      `mise run db:test`. Expected: every file passes, 110's and 140's
      `isbn_lookup` checks included, and the snapshot check passes. Then
      `mise run check:sql`. Expected: clean.
- [x] **Step 5: Check the copied bodies.** For each view,
      `diff <(sed -n '/VIEW shop_add_state/,/;$/p' supabase/migrations/20261222000100_kept_add_new_work.sql) <(sed -n '/VIEW shop_add_state/,/;$/p' supabase/migrations/20261223000200_triage_layout.sql)`
      (and likewise for the other two and `isbn_lookup`) shows only the added
      lines. Keep the four diffs for the PR body.
- [x] **Step 6: Commit.**
      `jj commit -m "feat(schema): candidates, holdings and isbn_lookup carry covers and marks (#420)"`

### Task 3: The pure rules: order, folds, release dates and the adds' sections

**Files:**

- Create: `app/shop/candidates.js`
- Modify: `app/shop/adds.js` (`addSection`, `knownAdds`'s `settled_at`),
  `app/shop/sw.js` (`PRECACHE` gains `"candidates.js"`; `VERSION` by
  `mise run shop:version`)
- Create: `tests/app/test_shop_candidates.py`
- Modify: `tests/app/test_shop_adds.py`

**Interfaces:**

- Produces (`candidates.js`, no imports but `i18n.js`'s `t`):
  - `export const FOLD_MIN = 3`.
  - `export function compareRelease(newest: boolean): (a, b) => number`: dated
    before undated; dated by `release_date` (newest or oldest first); then
    `created_at` descending, then `個別資料_id` descending.
  - `export function isYuri(row, yuriIds: Set<number>): boolean`: `term_ids`
    (absent: `[]`) meets `yuriIds`.
  - `export function orderCandidates(rows, { newest = true, yuriFirst = true, yuriIds = new Set() } = {}): Group[]`,
    `Group = { key: string, publisher: string, seriesId: number | null, series: string | null, rows: Row[] }`,
    in display order. D5's rule: groups keyed by (出版社,
    `シリーズ_id ?? null`); rows in a group by `compareRelease`; within
    a 出版社, groups by their first row, the no-シリーズ group
    last; 出版社 blocks by their first group's first row. With `yuriFirst`, that
    rule runs over the groups with an `isYuri` row, then over the rest, and the
    two results are concatenated.
  - `export function foldGroup(rows): Item[]`,
    `Item = { kind: "card", row } | { kind: "fold", workId: number, rows: Row[] }`:
    rows sharing a non-null `著作_id`, `FOLD_MIN` or more of them, become one
    fold placed where its first row was; `rows` keep their order.
  - `export function volumeRange(rows): { first: string, last: string }`: the
    lowest and highest `巻次` by `Intl.Collator("ja", { numeric: true })`.
  - `export function releaseLabel(date: string | null, today: Date, lang: "ja" | "en"): string | null`:
    ja 「1月17日」, with 「2028年」 before it when the year is neither this year
    nor next; en
    `Intl.DateTimeFormat("en-US", { month: "short", day: "numeric" })` ("Jan
    17"), with `year: "numeric"` under the same rule. NULL for none.
- Produces (`adds.js`):
  - `export const SETTLED_DAYS = 7`.
  - `export function addSection(add, now = new Date()): "check" | "adds" | null`:
    `"check"` when `needsOwner(add)`; `"adds"` when it has a warning, or is not
    settled (`added`, `withdrawn`, or `kept` as `already_tracked`; Gate 3), or
    has no `settled_at` (an old snapshot, D8), or settled less than 7 × 24 h
    before `now`; else `null`.
  - `knownAdds()` rows gain `settled_at: row.settled_at ?? null` (local adds:
    `null`).

- [x] **Step 1: Write the failing tests.** `test_shop_candidates.py` runs
      `candidates.js` in one bun process (`i18n.js` stubbed with
      `t = (k) => k`), as `test_shop_cache.py` does, over rows built with a
      helper
      `row(id, {出版社, シリーズ_id, 著作_id, 巻次, release_date, created_at, term_ids})`:
  - `test_order_blocks_and_groups` (Two シリーズ of one 出版社; Blocks by their
    first candidate): 出版社 A with シリーズ 1 (newest 01-20), シリーズ 2
    (older) and no シリーズ (01-22), B with one at 01-25. Newest first and yuri
    off: keys `B|null, A|1, A|2, A|null`. Oldest first: A's block first, its
    no-シリーズ group still last.
  - `test_no_date_last` (No date last): a group with two dated and two undated
    rows (undated created 1 h apart): both orders put the dated first, the
    undated after them newest-created first.
  - `test_yuri_first` (A yuri シリーズ comes first; One 出版社 in both passes;
    Unchecked): A's シリーズ 1 has `term_ids` [7] and `yuriIds` {7}; B is newer.
    Yuri on, both orders: `A|1` first, then the rest by the one-pass rule (A's
    other groups after B's in newest first). Yuri off: the one-pass order.
  - `test_order_ties_are_stable`: three rows, same date and 出版社: ordered by
    `created_at` descending, then id descending, and the same on a reversed
    input.
  - `test_fold_three_or_more` (A long series folds; A short run doesn't fold):
    41 rows of 著作 1 (巻次 "1"…"41", shuffled) and 2 of 著作 2 in one group:
    one fold of 41, placed first in newest order, and two cards; a group with
    `著作_id` null never folds.
  - `test_volume_range_natural`: 巻次 `["25.10", "25.2", "3", "100"]` gives
    `{first: "3", last: "100"}`; `["25.10", "25.2"]` gives
    `{first: "25.2", last: "25.10"}`.
  - `test_release_label`: today 2026-12-22: `2027-01-17` → 「1月17日」 and "Jan
    17"; `2028-03-01` → 「2028年3月1日」 and "Mar 1, 2028"; `2025-12-01` → with
    its year; `null` → `null`.
  - `test_rows_without_new_columns` (D8): rows with none of `著作_id`,
    `シリーズ_id`, `シリーズ`, `term_ids`: one group per 出版社, keyed
    `<出版社>|null`, no folds, no throw.
- [x] **Step 2: Extend `test_shop_adds.py`'s script** with `addSection` cases
      and add `test_adds_listed_seven_days` (A settled add leaves after 7 days):
      with `now` fixed, `added` settled 6 days ago → `"adds"`; 8 days ago →
      `null`; 8 days ago with a warning → `"adds"`; `withdrawn` 8 days ago →
      `null`; kept `already_tracked` 8 days ago → `null`, 6 days ago → `"adds"`
      (Gate 3); `added` with `settled_at` null → `"adds"`; `queued` 30 days old
      → `"adds"`; kept `not_found` with no action → `"check"`; the same with
      `action: "retry"` → `"adds"` (Review Focus 3).
  - **Ruling (implementation):** a 出版社 block is ordered by its first
    candidate across all its groups, as the spec's "ordered by their first
    candidate" says, not by its first group's first row (the no-シリーズ group
    is drawn last but may hold the block's newest). `candidates.js` imports
    nothing: `releaseLabel` takes `lang`, and the fold labels are filled in
    `triage.js`.
- [x] **Step 3: Run them and see them fail.**
      `uv run --locked pytest tests/app/test_shop_candidates.py tests/app/test_shop_adds.py -q`.
      Expected: FAIL, the module and `addSection` missing.
- [x] **Step 4: Implement** the Interfaces above; add `candidates.js` to
      `PRECACHE` in name order; `mise run shop:version`.
- [x] **Step 5: Run them and see them pass.**
      `uv run --locked pytest tests/app -q`. Expected: PASS.
- [x] **Step 6: Commit.**
      `jj commit -m "feat(app): candidate order, folds and the adds' 7 days (#420)"`

### Task 4: 新刊 in three sections

**Files:**

- Modify: `app/shop/index.html`, `app/shop/app.js` (`renderOwnerLists`, the adds
  and variants listeners, `#kept-adds-count`), `app/shop/adds.js` (`renderAdds`,
  `renderVariants`, `renderAddRows`), `app/shop/i18n.js`, `app/shop/shop.css`,
  `app/shop/triage.js` (`updateCount`), `app/shop/sw.js` (`VERSION`)
- Test: `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: `addSection`, `SETTLED_DAYS` (Task 3); `settled_at` (Task 2).
- Produces (markup, inside `#view-triage`, after the visually hidden `h2`):
  - `<section id="triage-check" class="triage-section" hidden>` with
    `<div class="section-head"><h3><span data-i18n="section.check">要確認</span> <span class="count"></span></h3></div>`,
    then `<ul id="variants">` and `<ul id="kept">`.
  - `<details id="adds" class="triage-section" hidden>` with
    `<summary class="section-head"><h3><span data-i18n="addsHeading">追加した資料</span> <span class="count"></span></h3></summary>`
    and `<ul>`; its `open` kept in `prefs` as `addsOpen` (default false).
  - `<section id="triage-candidates" class="triage-section" hidden>` with a
    `.section-head` holding
    `<h3><span data-i18n="section.candidates">候補</span> <span class="count"></span></h3>`,
    then `#triage-list`. `#triage-status` and `#triage-empty` stay outside it.
  - Counts read as plain numbers (「要確認 2」), with no parentheses.
    `#triage-count` (the hidden `h2`) and `#title-count` are unchanged.
- Produces (`adds.js`):
  - `export function band(key: string): HTMLParagraphElement`:
    `p.verdict[data-band="untracked"]`, outlined as shop-scan-verdict's 未登録
    band, holding the label `key` and no icon.
  - `renderVariants(variants)`: each `li` starts with `band("variantsHeading")`.
  - `renderAdds(adds, now)`: unchanged for the kept adds it now draws in 要確認,
    except the `reason` line becomes the leading `band("reason.<reason>")`.
  - `export function renderAddRows(adds, titles: Map<string, string>): HTMLLIElement[]`:
    compact rows for 追加した資料, keeping `li`'s `data-op-id`, `data-isbn`,
    `data-state`, `data-copy-status`, `data-action`: the label
    (`titles.get(isbn)`, else `title`, else the ISBN), the state (`addState.*`),
    the status choice for an open add, and each warning in the error colour. No
    cover, note or record lines.
- Produces (`app.js`): `renderOwnerLists()` splits `knownAdds()` by
  `addSection(add)`: `"check"` into `#kept` (renderAdds), `"adds"` into
  `#adds ul` (renderAddRows, `titles` built from the `isbn_holding` snapshot as
  `labelOf` joins title and 巻次); hides each empty section; writes each count.
  The `#adds` and `#variants` click listeners move to `#view-triage`, matching
  `li[data-op-id]` and `li[data-variant-id]` as before. `#kept-adds-count`
  scrolls to `#triage-check`.
- Produces (CSS): `.triage-section > .section-head` is sticky at
  `top: var(--header-height)`, opaque, `z-index: 1`. The verdict band's rules
  widen from `#scan-result > .verdict` to
  `:is(#scan-result, #view-triage li) > .verdict`.
- Produces (labels): `section.check` 要確認 / "To check"; `section.candidates`
  候補 / "Candidates".
- Produces (test helpers): `_open_adds(page)` (opens `details#adds` if closed);
  `_add_item(page, op)` becomes
  `page.locator(f'#view-triage li[data-op-id="{op}"]')`.

- [x] **Step 1: Write the failing test**
      `test_triage_sections(stack, world, no_candidates, shop_signed_in)`:
  1. With no kept add and no variant (clear them as
     `test_kept_adds_ask_for_owner` does) and one candidate: open 新刊:
     `#triage-check` hidden (Nothing to check); `#triage-candidates` visible
     reading 「候補 1」.
  2. As postgres: a variant (`_variant`), a kept `not_found` add (`_kept_add`),
     two `added` adds (one on `world["e"]`, a `want` copy; one on another world
     copy), and an `added` add whose `shop_add_added.created_at` is 8 days ago.
     Tap 同期. Then: 「要確認 2」 with the variant's and the kept add's `li`,
     each's first child `.verdict`
     reading 「未登録の出版社名」 and 「該当なし」;
     「追加した資料 2」, `details#adds` closed; then 「候補 1」 (Three kinds,
     three headings; A settled add leaves after 7 days). The section order in
     the DOM is check, adds, candidates.
  3. ☰ → 買い物リスト: `world["e"]`'s card shows 「カゴに入れる」; back on
     新刊, `_open_adds`: the `world["e"]` add's row is listed (A settled add can
     go in the cart). Reload: `details#adds` is still open.
  4. Tap 再照会 on the kept add while offline: it moves to `#adds` reading
     送信待ち, and the heading reads 「要確認 1」 (Review Focus 3).
- [x] **Step 2: Retarget the existing adds tests** to the new places:
      `_add_item`; `_open_adds` before any step on a non-kept add's row in
      `test_kept_adds_ask_for_owner`, `test_kept_add_actions_offline`,
      `test_publisher_variants_listed`, `test_add_outcome_shown` and
      `test_labels_and_tap_areas`; a non-kept add's cover, note or record lines
      are no longer asserted (D3's rows), and those assertions stay on the kept
      adds that still draw them.
  - **Rulings (implementation):** `#variants` is the `ul` itself, and the kept
    adds' cards are `ul#kept`, both inside `#triage-check`; 要確認's count is
    the cards it shows (listed names plus kept adds). In
    追加した資料, a 登録済み add's row reads 「登録済み」 (its reason), not
    `addState.kept`'s 「要確認」, and an added add awaiting NDL keeps its
    「NDL未確認」 line. `RESET_DEVICE` forgets `addsOpen`, and `_clear_world`
    now also deletes the `COVERED` add, which `test_kept_adds_ask_for_owner`
    left behind (it has no title and its ISBN is outside 97840099…), and
    which 追加した資料's count caught. `test_title_search_offers_add` and
    `test_add_answer_without_sync` were retargeted too.
- [x] **Step 3: Run them and see them fail.**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "triage_sections or kept or add_outcome or variants or labels_and_tap" -q`.
      Expected: `test_triage_sections` FAILS (no `#triage-check`); the
      retargeted ones fail on the new selectors.
- [x] **Step 4: Implement** the Interfaces above (D1, D2, D3), then
      `mise run shop:version`.
- [x] **Step 5: Run them and see them pass.** The same command, then
      `uv run --locked pytest tests/app -q`. Expected: PASS.
- [x] **Step 6: Commit.**
      `jj commit -m "feat(app): 新刊 in three sections (#420)"`

### Task 5: Candidates as cards, grouped and folded

**Files:**

- Modify: `app/shop/triage.js`, `app/shop/index.html` (`#candidate-card`),
  `app/shop/lists.js` (export `seriesHeading`), `app/shop/cache.js`
  (`imageSrc`), `app/shop/i18n.js`, `app/shop/shop.css`, `app/shop/sw.js`
  (`VERSION`)
- Test: `tests/deploy/test_shop_stack.py`, `tests/deploy/conftest.py`

**Interfaces:**

- Consumes: `orderCandidates`, `foldGroup`, `volumeRange`, `releaseLabel` (Task
  3); the new `discovery_candidates` columns (Task 2).
- Produces (`cache.js`):
  `export async function imageSrc(image: {bucket, path, mime} | null): Promise<string | null>`:
  the cached object URL (`imageUrl`), else, online, the downloaded rendition
  (`download`) as an object URL kept in `urls` but not stored in `images`; else
  `null`.
- Produces (`#candidate-card`): `article.card.candidate` with `#card`'s
  structure: `.body` holding `p.title` (`[data-field="著作の優先タイトル"]`,
  `[data-field="巻次"]`, joined by `titleWithVolume`), `p.edition`
  (`[data-field="edition_type"]`, removed for 単行本), `p.imprint`
  (`[data-field="出版社"]`, `[data-field="シリーズ"]`), `p.release`
  (`releaseLabel`), `p.isbn` (`[data-field="isbn"]`), then `.actions` with
  today's four buttons; 見送り last, drawn as error-coloured text (D4). No `dl`,
  no field labels. Cover left: the 書影 by `imageSrc`, else today's Amazon box
  (`addCover`); mark right by `imageSrc`, none when absent.
- Produces (`triage.js`): `loadCandidates()` draws `orderCandidates(rows, sort)`
  as one `section.group` per group, headed by `seriesHeading(group.rows[0])` (an
  `h2`, as the want list's), then `foldGroup(group.rows)`: a card per `card`,
  and per `fold` a `details.fold[data-work-id]` whose `summary` holds the first
  row's cover (`imageSrc` or Amazon), the title, `fold.range` filled from
  `volumeRange`, `fold.count`, and the mark. A fold's cards are drawn on its
  first `toggle` open. `sort` comes from Task 6; until then,
  `{newest: true, yuriFirst: false}`. `decide()` after removing a card: in a
  fold, recount its remaining rows into the summary, and remove the fold at
  none; remove a group left empty; update the counts. The count is the number of
  candidates still shown.
- Produces (CSS): `#triage-list h2` sticky at
  `top: calc(var(--header-height) + var(--section-head-height))`, where `app.js`
  measures `#triage-candidates .section-head` into `--section-head-height` with
  the `ResizeObserver` it uses for the header.
- Produces (labels): `fold.range` 「{first}–{last}巻」 / "Vols. {first}–{last}";
  `fold.count` 「{n}冊」 / "{n} vols."; the old `triage.title`,
  `triage.edition`, `triage.volume`, `triage.release`, `triage.publisher`,
  `triage.isbn` go.
- Produces (test helper, `conftest.py`):
  `add_candidate(stack, volume, isbn, age="0 seconds", released=False, *, work=TRIAGE_TITLE, publisher="試験社", series=None, release_date=None) -> int`,
  creating the 著作, 出版社 and シリーズ when missing and linking
  `体現形_シリーズ`; `clear_candidates` matches 著作 titles
  `LIKE TRIAGE_TITLE || '%'`. In `test_shop_stack.py`:
  `_candidate_world(stack) -> dict`, in one connection: 出版社 試験社 with
  シリーズ 試験百合レーベル (default term 百合, a PNG mark) and
  試験レーベル; 試験社二, no シリーズ. Candidates: 著作 長編 1–41
  in 試験レーベル
  (2026-11-01 onward); 短編 1–2 in 試験百合レーベル (2027-01-10, 01-17); 単発
  in 試験社 with no シリーズ (2027-01-20); 他社 1 (2027-01-25) and 2 (no date)
  in 試験社二. 46 in all; returns their ids by name.

- [x] **Step 1: Write the failing test**
      `test_triage_groups_and_folds(stack, world, no_candidates, shop_signed_in)`
      over `_candidate_world` (`world` gives the 百合 term), with 百合を先に
      off (`prefs` `triageSort` set to `{newest: true, yuriFirst: false}`
      through IndexedDB before opening):
  1. The headings in order: 試験社二 › レーベルなし, then 試験社's
     試験百合レーベル, 試験レーベル and レーベルなし together, the last one last
     (Two シリーズ of one 出版社).
  2. 短編's two candidates are cards (A short run doesn't fold); the first
     shows 試験社 and 試験百合レーベル, the mark as its last child, no
     `.edition` and no `dt` (A candidate looks like the shop's card).
  3. One `details.fold` for 長編, closed, reading its title, 「1–41巻」 and
     「41冊」, and no `article.candidate` inside (A long series folds).
  4. Open it: 41 cards. Choose 買いたい on 巻次 41: the summary reads
     「1–40巻」 and 「40冊」; 候補's count and `#title-count` read 45 (Deciding
     inside a fold; Review Focus 5).
  5. Scroll until 候補's `.section-head` would be above the viewport with a card
     in view: its top equals the header's bottom (±1 px), and the current
     group's `h2` sits directly under it (The heading says which group).
- [x] **Step 2: Update the existing triage tests** to the card:
      `test_triage_lists_candidates_at_aal2`'s colour checks read `.title`, not
      `.title dd`; `test_triage_english_from_menu` drops the field labels and
      checks the edition shows only for a non-単行本 candidate.
  - **Rulings (implementation):** an open fold stays open across the redraw that
    each decision's sync brings (keyed by its group and 著作), or a decision
    inside a 41-volume fold would close it under the owner's finger; it still
    recounts from the server's rows. 候補's group headings are
    `section.group[data-key] > h2`. `.actions` is the card's last row (flex
    `order`), so the mark stays the article's last child. Tests whose three
    candidates shared one 著作 (`test_triage_amazon_cover`,
    `test_triage_decisions_set_status`) give one of them its own 著作, so they
    don't fold; `test_triage_lists_candidates_at_aal2` reads the title line as a
    shop card's (title and 巻次 together), and 見送り's colour is the error
    colour. `_candidate_world(stack, stem)` takes an ISBN stem, as
    `clear_candidates` keeps each 体現形 and its unique ISBN.
- [x] **Step 3: Run them and see them fail.**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k triage -q`.
      Expected: `test_triage_groups_and_folds` FAILS (no groups).
- [x] **Step 4: Implement** the Interfaces above (D4, D5, D6), then
      `mise run shop:version`.
- [x] **Step 5: Run them and see them pass.** The same command, then
      `uv run --locked pytest tests/app -q`. Expected: PASS.
- [x] **Step 6: Commit.**
      `jj commit -m "feat(app): 新刊 candidates as cards, grouped and folded (#420)"`

### Task 6: The sort menu and 百合を先に

**Files:**

- Modify: `app/shop/index.html`, `app/shop/triage.js`, `app/shop/i18n.js`,
  `app/shop/shop.css`, `app/shop/sw.js` (`VERSION`)
- Test: `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: `orderCandidates` (Task 3); the `統制語` snapshot.
- Produces (markup, in `#triage-candidates .section-head`, after the `h3`):
  `<button type="button" id="sort-button" aria-expanded="false" aria-controls="sort-menu"><span data-i18n="sort.button">並べ替え</span> ⌄</button>`
  and `<div id="sort-menu" hidden>` holding `button[data-sort="newest"]`,
  `button[data-sort="oldest"]` and `button[data-sort="yuri"]`, each with
  `aria-pressed`. The chosen order and a checked 百合を先に show a ✓
  (`::before`). The heading row is one flex line that never wraps: the name and
  count shrink first.
- Produces (`triage.js`): the `prefs` key `triageSort`,
  `{newest: boolean, yuriFirst: boolean}`, default
  `{newest: true, yuriFirst: true}`. `yuriIds` is the set of `統制語` snapshot
  ids whose `label` is 百合. The menu opens and closes as ☰ does (D7: the
  disclosure pattern, focus to its first item; closed on a choice, Escape with
  focus back to the button, a tap outside). A choice saves `triageSort` and
  redraws from the rows already loaded, without a new request.
- Produces (labels): `sort.button` 並べ替え / Sort; `sort.newest` 新しい順 /
  "Newest first"; `sort.oldest` 古い順 / "Oldest first"; `sort.yuriFirst`
  百合を先に / "Yuri first".

- [x] **Step 1: Write the failing test**
      `test_triage_sort_menu(stack, world, no_candidates, shop_signed_in)` over
      `_candidate_world`, with no `triageSort` saved:
  1. Default: 新しい順 and 百合を先に pressed; the first heading is
     試験社 › 試験百合レーベル (A yuri シリーズ comes first), and 試験社's other
     groups follow 試験社二's (One 出版社 in both passes).
  2. At 320 and 390 px, in Japanese and then English: 候補's `h3` and
     `#sort-button` have the same top, and the row's height is one line (The
     heading keeps one line, 46 candidates).
  3. Open the menu, choose 古い順: the menu closes, focus is on `#sort-button`;
     within 長編's fold, opened, 巻次 1 comes first. Reload and reopen 新刊: the
     same order, and the menu shows 古い順 pressed (Oldest first).
  4. Uncheck 百合を先に: the first heading is 試験社 › 試験レーベル (its first
     candidate is the oldest); reload: still unchecked, same order (Unchecked).
  5. Open the menu and press Escape: closed, focus on the button.
  - **Rulings (implementation):** the menu sits in `#sort-wrap` (for its
    outside-tap and Escape handling); `RESET_DEVICE` forgets `triageSort`. "One
    line" is checked as one line box in the `h3`, the button's label unclipped,
    and the two vertically centred within 2 px without overlap. A decision drops
    its row from the loaded rows, so a re-sort does not bring its card back.
- [x] **Step 2: Run it and see it fail.**
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k triage_sort_menu -q`.
      Expected: FAIL, no `#sort-button`.
- [x] **Step 3: Implement** the Interfaces above (D7), then
      `mise run shop:version`.
- [x] **Step 4: Run it and see it pass,** then the triage selection:
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k triage -q`.
      Expected: PASS.
- [x] **Step 5: Commit.**
      `jj commit -m "feat(app): 新刊's sort menu and 百合を先に (#420)"`

### Task 7: An owned result's cover and mark, saved on the device

**Files:**

- Modify: `app/shop/cache.js`, `app/shop/scan.js`, `app/shop/app.js`
  (`saveImages`, `renderStorage`, the full-size viewer), `app/shop/index.html`
  (`#save-covers`), `app/shop/i18n.js`, `app/shop/shop.css`, `app/shop/sw.js`
  (`VERSION`)
- Test: `tests/app/test_shop_cache.py`, `tests/deploy/test_shop_stack.py`

**Interfaces:**

- Consumes: `isbn_holding` and `isbn_lookup`'s `cover_path`, `mark_path`,
  `mark_mime` (Task 2); `imageSrc` (Task 5); Task 1's numbers.
- Produces (`cache.js`):
  - `export const OWNED_STATUSES = ["purchased", "shelved", "boxed", "stored", "superseded"]`
    (moved from `scan.js`'s `OWNED_ORDER`, which imports it).
  - `export const OWNED_IMAGE_BYTES`, as Task 1 recorded (about 70 KB, the 600
    px copy). No `OWNED_WIDTH` (Gate 3): owned images are fetched at `WIDTH`,
    under the list copies' key.
  - `export function ownedImagesOf(holdings): Image[]`: the main 書影 of every
    row whose `item_statuses` meets `OWNED_STATUSES`, and every row's mark, in
    the same `{bucket, path, mime}` shape `imagesOf` gives (no `width`), once
    each, sorted by key.
  - `export function keepKeys(holdings, copies): string[]`: the keys of
    `imagesOf(copies)` and of `ownedImagesOf(holdings)`, together.
  - `export function hasRoom(estimate: {quota, usage} | null, count: number, bytesEach: number): boolean`:
    true when the estimate is missing, or when `count × bytesEach` is at most
    half of `quota − usage` (D9's "room to spare").
  - `cacheImages(paths, onProgress, { lanes = LANES } = {})`.
- Produces (`app.js`):
  - `#save-covers` (`covers.save`), a button under `#storage` in `#menu-sync`. A
    tap saves `prefs` `coversSaving: true`, calls `navigator.storage.persist()`,
    then `refreshImages()`.
  - `saveImages()`: today's list pass, then, when `coversSaving` is set, the
    owned pass: the `ownedImagesOf` images not yet stored; if `hasRoom` is false
    for them (`navigator.storage.estimate()`), none is fetched and the storage
    line ends 「 · {covers.noRoom}」 in the warning colour; else
    `cacheImages(owned, progress, { lanes: 1 })`. Then
    `pruneImages(keepKeys(holdings, copies))`, never the list's keys alone.
- Produces (`scan.js`): `lookupOnline` and `lookupOffline` return
  `images: {cover, mark}` from the first row: `coverOf(row)`, `markOf(row)`
  (absent columns give `null`). `renderVolume` draws a result with no cards as
  `article.card.held`: the cover (`imageSrc`, else, online, `amazonImg(isbn)`
  for a 978 ISBN) first, a `.body` with today's title, ISBN and owned-copies
  lines, the mark (`imageSrc`) last; the band stays above it, and
  `button.cart-owned` after it. No image, no element.
- Produces (viewer): the full-size handler also takes `article.card.held img`.
- Produces (labels): `covers.save` 表紙を保存 / "Save covers"; `covers.noRoom`
  「空き容量が足りません」 / "Not enough room" (new; for #423).

- [x] **Step 1: Write the failing bun tests** in `test_shop_cache.py`'s script:
  - `test_owned_images_of`: rows with `item_statuses` `["shelved"]` and a cover,
    `["want"]` and a cover, `[]` and a mark, and a row with no image columns:
    the shelved cover and the mark only, with the keys `imagesOf` gives the same
    paths (Gate 3: one size, one key).
  - `test_keep_keys_union` (A list copy keeps its cover): a cover key named by a
    `shop_copy` row and by no holding is kept; one named by an owned holding and
    no copy is kept; one named by neither is not; `pruneImages(keepKeys(…))`
    deletes only that one.
  - `test_room_check` (Not enough room):
    `hasRoom({quota: 100, usage: 60}, 4, 5)` true; `(…, 5, 5)` false;
    `hasRoom(null, 1000, 1000)` true.
  - `test_owned_lanes`: `cacheImages(…, { lanes: 1 })` never has two downloads
    in flight, and asks for `{ transform: { width: WIDTH } }` (600, Gate 3).
- [x] **Step 2: Write the failing stack tests.** A helper
      `_owned_with_images(stack) -> dict`, in one connection: 著作 `{TITLE}G` in
      a new シリーズ `{TITLE}レーベル三` (PNG mark uploaded), volumes 1 and 2,
      each with a main 書影 (PNG uploaded) and one `shelved` copy; cleaned by
      `_clear_world` as the world's are.
  - `test_owned_result_images(stack, world, shop_signed_in)`:
    1. `_fresh(page)`; scan G1 online: `article.card.held` has `img.cover` first
       and `img.mark` last, under `.verdict` (Owned, online). Tap the cover:
       `#full` shows. After the sync, `IMAGE_KEYS` holds neither G cover (Not
       started by itself).
    2. Offline, type G1: no `img` in `#scan-result`, no placeholder element;
       band, title and ISBN shown (Owned, offline, not saved).
    3. Online; route G2's cover download to 500; ☰ → 表紙を保存:
       `navigator.storage.persist` was called (recorded by an init script);
       `IMAGE_KEYS` gains G1's cover and the シリーズ三 mark, not G2's. Reload;
       unroute; record Storage requests; tap 同期: G2's cover is stored, and no
       request names G1's cover or the mark (Resumed after a reload; Saved after
       a sync; Review Focus 1).
    4. Offline, type G1: both images show, from `blob:` URLs (Owned, offline,
       saved).
  - `test_owned_covers_no_room(stack, world, shop_signed_in)`: an init script
    makes `navigator.storage.estimate` answer `{quota: 1000, usage: 1000}`;
    `_owned_with_images`; ☰ → 表紙を保存: `IMAGE_KEYS` gains no G cover,
    `#storage` ends 「空き容量が足りません」 in the error colour; online, scan
    G1: its cover shows from the network (Not enough room).
  - `_owned_copies` and `RESULT_CHILDREN` read the lines inside
    `article.card.held .body` for a no-card result.
  - **Rulings (implementation):** the card is drawn for an owned result and for
    a known one (listed, a title, no cards), as the spec says "owned or known";
    untracked and not-in-database results keep their lines. `persist()` is asked
    before the fill but not awaited: WebKit headless never answers it, which
    held the fill. An image fetched to show is kept in memory apart from the
    saved ones, and offline only saved ones show (Owned, offline, not saved). A
    tap on 表紙を保存 during a run waits for it, then runs again.
    `RESULT_CHILDREN` reads a held card's lines as the result's own;
    `RESET_DEVICE` forgets `coversSaving`. The tests patch
    `StorageManager.prototype`: WebKit ignores a method set on
    `navigator.storage` itself (so `SHORT_STORAGE`'s `persisted` override, which
    predates this change, has no effect; WebKit headless reports
    永続でない anyway).
- [x] **Step 3: Run them and see them fail.**
      `uv run --locked pytest tests/app/test_shop_cache.py -q` and
      `uv run --locked pytest -m stack tests/deploy/test_shop_stack.py -k "owned or scan_verdicts or cover" -q`.
      Expected: the new tests FAIL (missing exports; no `article.card.held`).
- [x] **Step 4: Implement** the Interfaces above (D9), then
      `mise run shop:version`.
- [x] **Step 5: Run them and see them pass.** The same commands, then
      `uv run --locked pytest tests/app -q`. Expected: PASS.
- [x] **Step 6: Commit.**
      `jj commit -m "feat(app): owned results show their cover and mark, saved on request (#420)"`

### Task 8: Verification, the scenario map and Gate 4

**Files:**

- Modify: `openspec/changes/triage-layout/tasks.md` (tick each item whose task
  is done and tested), this plan's scenario map (test names as built)

- [x] **Step 1: Run every check.**
  - `mise run db:test`: every pgTAP file passes, snapshot current.
  - `uv run --locked pytest -q`: PASS.
  - `mise run check:stack`: PASS (the CI `stack` workflow runs it on the PR).
  - `mise exec -- openspec validate triage-layout --strict`: valid.
  - `mise run check`: clean.
  - **Ran (2026-12-22):** `db:test` rc=0, snapshot current; `pytest -q` 1538
    passed, 113 skipped (9 min); the full `test_shop_stack.py` 98 passed in 306
    s; `openspec validate --strict` valid; `mise run check` clean. `check:stack`
    is left to CI's `stack` workflow. The first full stack run caught
    `test_add_offline_sent_online`'s menu list missing 「表紙を保存」; fixed in
    the test.
- [x] **Step 2: Check the scenario map below**: each test named exists and
      passed. Copy the map into the PR body.
- [ ] **Step 3: Write the PR body**: "Part of #420" (the change issue stays open
      until archive); the four body diffs from Task 2; Task 1's numbers; the
      scenario map; the Gate 4 steps below; the deploy order (`deploy:migrate`,
      then `deploy:sync`; no worker rebuild, no root step).
- [ ] **Step 4: Gate 4, on the devices** (owner; names as the screen shows
      them):
  - **iPhone, 新刊:** ☰ → 新刊. When anything needs checking, 要確認 is first,
    each card led by an outlined band. 追加した資料 is closed, with a count;
    open it, close 漫画女神 and reopen: still open. 候補's heading stays under
    the bar as you scroll, with 並べ替え at its end; each group's
    「出版社 › シリーズ」 heading sticks under it. A long series is one row
    with 「1–N巻」 and 「N冊」; tap it to see the volumes. In English at the
    narrowest width, 「Dismiss」 may wrap under the other three (expected, D4).
  - **iPhone, 並べ替え:** 百合を先に is checked; the yuri groups lead. Choose
    古い順: the earliest release first. Close and reopen 漫画女神: still
    古い順.
  - **iPhone, covers:** on Wi-Fi, ☰ → 表紙を保存. Watch the image line count
    up; note the storage line's used MB before and after (Task 1's estimate
    against the device). Turn on Airplane Mode, type the ISBN of a volume you
    own: its cover on the left, its mark on the right, under 所有.
- [x] **Step 5: Commit.**
      `jj commit -m "docs(openspec): triage-layout verified; scenario map (#420)"`

### Fix round 1 (whole-branch review, 2026-12-22)

- **Rulings (coordinator):** undated candidates come newest discovered first
  (D7; the triage-page delta now says so). A 著作 folded when 新刊 was shown
  stays folded until 新刊 is next shown, however few are left: `triage.js` keeps
  the folded 著作 for the view's life, `foldGroup(rows, kept)` folds them, and
  `loadCandidates({ shown: true })` from `showPanel` starts afresh.
- **Fixes:** a redraw draws an open fold's cards at once (`drawFoldCards`), so
  the page keeps its height and scroll; 表紙を保存 feeds the image line (saving,
  then saved or what is left) and a quota stop sets the storage
  line's 「空き容量が足りません」; `imageSrc` shares one download per key; the
  sort menu closes when focus leaves it and moves with ↑/↓; a held card sets
  `data-images="settled"` and `#images` counts finished runs (`data-runs`), the
  signals the stack tests wait on; the migration restates the comments on
  `shop_add_state`, `isbn_holding` and `magazine_code_lookup`.

## Sizes (real work, no padding)

About 8.25 h in all; review fixes are inside each task.

| Task | What                                                    | Size   |
| ---- | ------------------------------------------------------- | ------ |
| 1    | cover total: owner's query, local estimate, D9 updated  | 0.25 h |
| 2    | migration, pgTAP 410 (10 cases), `db:dump`, body diffs  | 1.25 h |
| 3    | `candidates.js`, `addSection`; 9 bun tests              | 1 h    |
| 4    | three sections, bands, rows; 1 stack test, 5 retargeted | 1.25 h |
| 5    | cards, groups, folds, sticky; 1 stack test, 2 updated   | 1.5 h  |
| 6    | sort menu, prefs, 百合を先に; 1 stack test              | 0.75 h |
| 7    | owned images, fill, room check, prune; 4 bun, 2 stack   | 1.75 h |
| 8    | checks, scenario map, PR, Gate 4 steps                  | 0.5 h  |

## Scenario → test map

All 29 `#### Scenario:` titles in both spec deltas. Stack tests are in
`tests/deploy/test_shop_stack.py`; bun tests in `tests/app/`; pgTAP cases in
`supabase/tests/410_triage_layout.test.sql`. "existing" marks a test already on
main that keeps covering an unchanged scenario.

### client/triage-page

| Scenario                               | Test                                                                                                              |
| -------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| Password alone shows nothing           | existing `test_password_alone_shows_nothing`                                                                      |
| Candidates listed at aal2              | `test_triage_lists_candidates_at_aal2` (updated)                                                                  |
| A candidate looks like the shop's card | `test_triage_groups_and_folds`; pgTAP `discovery_candidates: 著作, シリーズ, cover and the シリーズ mark`         |
| One sign-in for the whole app          | existing `test_triage_lists_candidates_at_aal2`; existing `test_triage_menu_entry`                                |
| A new candidate appears on return      | existing `test_triage_menu_entry`                                                                                 |
| Three kinds, three headings            | `test_triage_sections`                                                                                            |
| The heading says which group           | `test_triage_groups_and_folds`                                                                                    |
| A settled add can go in the cart       | `test_triage_sections`                                                                                            |
| A settled add leaves after 7 days      | `test_shop_adds.py::test_adds_listed_seven_days`; `test_triage_sections`; pgTAP `shop_add_state: settled_at …`    |
| Nothing to check                       | `test_triage_sections`                                                                                            |
| Two シリーズ of one 出版社             | `test_shop_candidates.py::test_order_blocks_and_groups`; `test_triage_groups_and_folds`                           |
| Blocks by their first candidate        | `test_shop_candidates.py::test_order_blocks_and_groups`                                                           |
| A long series folds                    | `test_shop_candidates.py::test_fold_three_or_more`, `::test_volume_range_natural`; `test_triage_groups_and_folds` |
| A short run doesn't fold               | `test_shop_candidates.py::test_fold_three_or_more`; `test_triage_groups_and_folds`                                |
| Deciding inside a fold                 | `test_triage_groups_and_folds`                                                                                    |
| Oldest first                           | `test_shop_candidates.py::test_order_blocks_and_groups`; `test_triage_sort_menu`                                  |
| No date last                           | `test_shop_candidates.py::test_no_date_last`                                                                      |
| The heading keeps one line             | `test_triage_sort_menu`                                                                                           |
| A yuri シリーズ comes first            | `test_shop_candidates.py::test_yuri_first`; `test_triage_sort_menu`; pgTAP `discovery_candidates: term_ids …`     |
| One 出版社 in both passes              | `test_shop_candidates.py::test_yuri_first`; `test_triage_sort_menu`                                               |
| Unchecked                              | `test_shop_candidates.py::test_yuri_first`; `test_triage_sort_menu`                                               |

### client/shopping-pwa

| Scenario                    | Test                                                                     |
| --------------------------- | ------------------------------------------------------------------------ |
| Owned, online               | `test_owned_result_images`; pgTAP `isbn_lookup: cover and mark, at aal2` |
| Owned, offline, not saved   | `test_owned_result_images`                                               |
| Owned, offline, saved       | `test_owned_result_images`; pgTAP `isbn_holding: … cover and mark`       |
| Not started by itself       | `test_owned_result_images`                                               |
| Saved after a sync          | `test_owned_result_images`                                               |
| Resumed after a reload      | `test_owned_result_images`                                               |
| A list copy keeps its cover | `test_shop_cache.py::test_keep_keys_union`                               |
| Not enough room             | `test_shop_cache.py::test_room_check`; `test_owned_covers_no_room`       |
