# Creator Authority Records Implementation Plan

> **Amended after execution (2026-12-12).** Three owner rulings changed what
> this plan says; the spec deltas, design.md and tasks.md hold the current
> rules: every サークル loads, with or without members (circles.plan lost its
> person_ids parameter); load:authority looks up every ISBN of a person (no
> 3-request cap, no stop at the first match); and a レーベル is named and keyed
> by spine text. The task text below is kept as executed.

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Creator names follow NDL's authority model: readings in NDL's
character sets with comma form, pen names as linked 個人, circles as records
with members, the name as printed kept per 体現形, and NDL's 典拠ID filled by a
new `load:authority` command.

**Architecture:** Four migrations, one capability each (readings and 個人; pen
names; circles; printed names and credit views), each with pgTAP tests. The
著者 loader gains a pure name module (NFKC, historical kana, comma-form
derivation with pykakasi) and loads 別名 links; a new サークル step loads
circles and memberships. `load:authority` looks up NDL Search SRU by ISBN and
writes only 典拠ID, on a sure match.

**Tech Stack:** PostgreSQL 17 (`supabase/postgres:17.12.0.006`), pgTAP, Python
3.14 (uv), psycopg 3, pyairtable, requests, pykakasi 2.3.0, pytest.

**Spec:** `openspec/changes/adopt-creator-authority/proposal.md`, the four spec
deltas under `specs/` (38 scenarios), and `design.md` (Gate 2 approved
2026-12-11). The deltas are the authority; where this plan disagrees with them,
fix the plan or reopen the proposal.

## Global Constraints

- Work in the jj workspace
  `/Users/ogd/projects/manga-db-workspaces/adopt-creator-authority`. Each task
  ends with `jj commit -m "<message>"`; the message ends with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never run
  `git commit`, `checkout`, `rebase`, `stash` or `worktree`. Never push. On a
  1Password signing failure, stop and report.
- Schema changes are new files in `supabase/migrations/`, named
  `20261211000N00_<name>.sql`. After any schema change run `mise run db:dump`,
  then `mise run db:test`. Never edit `manga.sql` by hand.
- `.claude/rules/schema.md` applies: RESTRICT FKs, audit columns with the
  `update_modified_at` trigger on entity tables, `text` only, `FD:` lines in
  `COMMENT ON TABLE` where a non-key dependency exists, `COMMENT ON` citing the
  spec requirement and ADR-009 where it explains a construct.
- **Naming (ADR-008), checked by `db:test`:** an identifier is all English or
  all Japanese (apart from `_id`, `_fk`, ISBN, JAN, ID), and every Japanese word
  (identifiers split on `_`) needs a sourced row in `docs/domain/glossary.md`.
  Task 1 adds the rows before any migration uses them. Never invent a source; a
  term with none stays English.
- Regexes holding `\u` escapes are written with Python using `chr(92)`, then
  checked with `grep -c u30A1 <file>` (`~/.claude/rules/unicode-escapes.md`).
- Every writing transaction is SERIALIZABLE and retried on `40001`
  (`db.retry_serializable`).
- Secrets: never read or print `.env`; Airtable credentials load only inside
  `main()`; the DSN comes from `LOAD_DSN`. Tests use sentinel credentials.
  Importing a module never reads the environment.
- Sort by Airtable record ID (or row id) wherever order decides an outcome.
- Live API shapes are hypotheses: the SRU reply used as a fixture is captured
  live, read-only, with its date in the module docstring.
- Before each commit: `uv run --locked pytest` passes (Docker tests carry
  `@pytest.mark.docker`), `mise run check` passes, and every Markdown file
  changed is formatted with `mise run format`.
- Airtable field names are those in `airtable_schema.json` as re-exported on
  2026-12-11 (Task 1 re-checks): 著者 `名前`, `ヨミ`, `romaji name`, `別名`,
  `サークル` (link), `notes` (rich text); サークル `Name`, `ヨミ`,
  `romaji name`, `X`, `pixiv`, `BOOTH`, `メロンブックス`, `notes`.

## Rulings made while planning

These depart from or settle details of `design.md`. They are Claude's calls, for
the owner to check at Gate 3.

1. **サークル columns reuse 個人's sourced names:** `優先名称`,
   `優先名称の読み`, `優先名称_ローマ字読み形`, `典拠形アクセス・ポイント`, not
   the design's `名称`, `名称の読み`, `名称_ローマ字読み形`. NCR2018 uses
   優先名称 for 団体 as well, the glossary already sources all four, and the
   design's names have no glossary source, so `db:test` would fail on them.
2. **体現形_著者名's reading column is `読み`**, as on 著作, 表現形 and
   シリーズ, not `著者名の読み`. 著者名の読み has no source, and the glossary
   records that the schema writes JPRO's ヨミ as 読み. The spec's 「著者名の読み
   (its reading)」 describes the column; the delta's wording is unchanged.
3. **個人と個人との関連's second column is `関連先_個人_id`** (関連先 is
   sourced: NCR2018 §43.0.4, with the same wording in ch. 46 for persons). The
   view `個人_別名` returns `個人_id`, `別名_個人_id`.
4. **The credit function is
   `is_credited_on_manifestation(個人_id integer, 体現形_id integer) → boolean`.**
   The design's `個人_credited_on_体現形` mixes English and Japanese, which the
   naming check rejects.
5. **Romaji display is in migration 1**, with the 個人 changes it reads.
6. **The pen-name code stays in `people.py`** (same step, after 個人 rows are
   written); circles get a new `scripts/load/circles.py`.
7. **Every text field is trimmed at fetch** (owner, 2026-12-11: leading and
   trailing white space is significant in no Airtable data). `source.fetch`
   strips every string field value of every record and drops a field that strips
   to empty, so it reads as missing. Lists (links, attachments) are left alone.
   The existing per-field `.strip()` calls stay; they are now harmless.
8. **Owner instructions:** the owner finished the Airtable restructuring on
   2026-12-11, so `deploy/README.md` documents the structure the loader expects
   instead of step-by-step instructions, and no comment goes on #54.

## Review Focus

1. **A 名前 or ヨミ with stray white space** (Airtable held 「双龍 」 and
   「 トウフ」 on 2026-12-11): expect it trimmed and loaded, not skipped. Pinned
   in Task 7 (`test_fetch_trims_text_fields`,
   `test_names_are_trimmed_before_the_rules`) and Task 9
   (`test_circle_reading_is_trimmed`).
2. **A 別名 link from a record to itself, or to a record that was skipped**:
   expect a report line and no crash or insert. Pinned in Task 8
   (`test_self_link_is_reported`, `test_link_to_skipped_record_is_unresolved`).
3. **Long-vowel romaji against a kana reading** (OTOMO / オオトモ, OHSAWA /
   オオサワ, ARAWI / アラヰ): expect the folded match to split, and exactly one
   candidate split or a skip. Pinned in Task 6 (`test_folded_surname_splits`).
4. **One NDL record naming two matching creators with different IDs** (namesakes
   on one book): expect review, no 典拠ID. Pinned in Task 11
   (`test_namesakes_on_one_record_go_to_review`).
5. **A person whose only books lack an ISBN, or whose credits reach a book only
   through contents**: expect "no ISBN to look up" for the first, and the
   contents book used for the second. Pinned in Task 11
   (`test_contents_credit_supplies_isbn`, `test_no_isbn_is_listed`).

---

### Task 1: ADR-009, glossary rows, schema re-check

**Files:**

- Create: `docs/adrs/adr-009-creator-authority-records.md`
- Modify: `docs/adrs/adr-001-manga-database-schema.md` (pointer lines at §7 and
  §10), `docs/adrs/README.md` (index), `docs/domain/glossary.md`
- Check: `airtable_schema.json`

**Interfaces:**

- Produces: sourced glossary rows
  for 個人と個人との関連, 別名, 典拠ID, サークル,
  体現形 (exists), 著者名 (exists), 関連先 (exists; add ch. 46 to its source if
  the wording is there). Revised definition of 優先名称の読み.

- [ ] **Step 1: Re-export and diff the Airtable schema.** Run the export from
      the workspace with credentials from the main checkout's `.env`, without
      printing them:
      `bash -c 'set -a; . /Users/ogd/projects/manga-db-migration/.env; set +a; uv run --locked python scripts/airtable-schema-export.py'`.
      Diff field names against the Global Constraints list. Any new field on
      著者 or サークル: stop and report it (it may need a column).
- [ ] **Step 2: Write ADR-009** (Status: Proposed), covering the points listed
      in design.md "Documentation and the ADR", with sections numbered so
      comments can cite `ADR-009 §N`. It supersedes ADR-001 §7 and amends
      ADR-001 §10; add one pointer line at each of those sections.
- [ ] **Step 3: Add the glossary rows** with sources from NCR2018 (ch. 46 for
      個人と個人との関連 and 別名), Web NDL Authorities (典拠ID) and the cited
      trade source for サークル. If a term has no source, do not add it: report
      it and stop, because Tasks 3–5 use these names.
- [ ] **Step 4: Verify.** `mise run format`, `mise run check`.
- [ ] **Step 5: Commit**
      `docs: ADR-009 creator authority records; glossary rows`.

### Task 2: Migration 1: name readings, 典拠ID, romaji display

**Files:**

- Create: `supabase/migrations/20261211000100_creator_names.sql`
- Modify: `supabase/tests/010_collection_model.test.sql`,
  `supabase/tests/000_harness.test.sql` (domain smoke tests beside
  katakana_text), `scripts/load/people.py`, `tests/load/test_people.py`,
  `manga.sql` (generated)

**Interfaces:**

- Produces: domain `name_reading`; `個人.優先名称の読み name_reading`;
  `個人.典拠ID text UNIQUE`; function `romaji_display(個人) → text`;
  `個人.pseudonyms` and `個人.circle_names` gone.

- [ ] **Step 1: Write the failing pgTAP tests** in 010 (one assertion per
      collection-model scenario, descriptions as in the mapping table):
      `ヤマダ, Jタ` and `マポロ 3ゴウ` accepted; `FLOWERCHILD` rejected and
      `フラワーチャイルド` accepted; hiragana and kanji rejected (23514);
      missing name or reading rejected (23502); `龍, 幸伸` / `タツユキノブ` /
      `Tatsu, Yukinobu` rejected (23514); `ヤマダ,Jタ`, `ヤマダ，Jタ` and
      `ヤマダ, J, タ` rejected; a 著作 reading `ABC` and `ア, イ` rejected;
      `romaji_display` of `Katsuragi, Hajime` is `KATSURAGI Hajime` and of
      `Kuzushiro` is `Kuzushiro`; `典拠ID` `auth/00960195` rejected, `00960195`
      accepted, a duplicate rejected (23505).
- [ ] **Step 2: Run** `mise run db:test`. Expected: the new assertions fail.
- [ ] **Step 3: Write the migration.** Domain `name_reading` with the four rules
      of design.md "1. Name readings and 個人" (written with `chr(92)`); alter
      `優先名称の読み` to it; add `典拠ID` with
      `CHECK (典拠ID ~ '^[0-9]{8,9}$')` and UNIQUE; the comma-count CHECK across
      the three name columns (equal counts of `', '`, at most 1), with a comment
      saying it is structural and a deliberate exception to "no CHECK on
      romaji"; `romaji_display`
      (`upper(split_part(r, ', ', 1)) || ' ' ||     split_part(r, ', ', 2)` when
      `r` contains `', '`, else `r`), IMMUTABLE; drop `pseudonyms` and
      `circle_names`; remove the keys `pseudonyms` and `circle_names` from
      `written` and `from_source` in every `ingest.load_target` row whose
      `target_table` is `個人`. COMMENT ON the domain, the CHECK and the
      function, citing the spec requirements and ADR-009.
- [ ] **Step 4: Update the loader to match** (the drop would break it): remove
      `circle_names` and `pseudonyms` from `people._values` and the `サークル` /
      `doujinshi pseudonym` reads; update `test_people.py` accordingly.
- [ ] **Step 5: Verify.** `mise run db:dump`, `mise run db:test` (all pass,
      including the naming check), `grep -c u30A1 manga.sql` (non-zero),
      `uv run --locked pytest`, `mise run check`.
- [ ] **Step 6: Commit**
      `feat(schema): NDL name readings, 典拠ID, romaji display`.

### Task 3: Migration 2: 個人と個人との関連

**Files:**

- Create: `supabase/migrations/20261211000200_pen_names.sql`,
  `supabase/tests/170_creator_authority.test.sql`
- Modify: `manga.sql` (generated)

**Interfaces:**

- Produces: table
  `個人と個人との関連 (個人_id, 関連先_個人_id, 関連指示子, notes, created_at, modified_at)`,
  PK (`個人_id`, `関連先_個人_id`); view
  `個人_別名 (個人_id, 別名_個人_id, 関連指示子)`.

- [ ] **Step 1: Write the failing tests** in 170: A↔B linked as 別名, then
      `個人_別名` returns B for A and A for B; inserting (B, A) after (A, B)
      fails with 23505; (A, A) fails with 23514; 関連指示子 `本名` fails
      with 23514.
- [ ] **Step 2: Run** `mise run db:test`. Expected: fail (no table).
- [ ] **Step 3: Write the migration** per design.md "2. 個人と個人との関連",
      with the unique index on `(least(個人_id, 関連先_個人_id), greatest(…))`,
      an index on `関連先_個人_id`, the audit trigger, and `個人_別名` as
      `security_invoker` (both directions via UNION ALL).
- [ ] **Step 4: Verify.** `mise run db:dump`, `mise run db:test`.
- [ ] **Step 5: Commit** `feat(schema): 個人と個人との関連 for pen names`.

### Task 4: Migration 3: サークル and 個人_サークル

**Files:**

- Create: `supabase/migrations/20261211000300_circles.sql`
- Modify: `supabase/tests/170_creator_authority.test.sql`, `manga.sql`

**Interfaces:**

- Produces:
  `サークル (id serial, 優先名称, 優先名称の読み name_reading, 典拠形アクセス・ポイント UNIQUE, 優先名称_ローマ字読み形, x_url, pixiv_url, booth_url, melonbooks_url, notes, audit)`;
  `個人_サークル (個人_id, サークル_id, audit)` PK on both.

- [ ] **Step 1: Write the failing tests:** one 個人 in two サークル, and each
      circle's members list it; a サークル with reading `''` and with `ABC`
      rejected (23514); deleting a サークル with members fails (23503); a
      duplicate membership fails (23505).
- [ ] **Step 2: Run** `mise run db:test`. Expected: fail.
- [ ] **Step 3: Write the migration** per design.md "3. サークル and
      個人_サークル", with ruling 1's column names, not-blank CHECKs on
      `優先名称` and the access point, and an index on
      `個人_サークル.サークル_id`.
- [ ] **Step 4: Verify.** `mise run db:dump`, `mise run db:test` (the harness's
      natural-key check passes with no new exemption).
- [ ] **Step 5: Commit** `feat(schema): サークル and 個人_サークル`.

### Task 5: Migration 4: 体現形_著者名, credit triggers, views

**Files:**

- Create: `supabase/migrations/20261211000400_printed_names.sql`
- Modify: `supabase/tests/040_credits.test.sql`, `manga.sql`

**Interfaces:**

- Produces:
  `体現形_著者名 (体現形_id, 個人_id, 著者名, 読み katakana_text, notes, audit)`
  PK on the pair;
  `is_credited_on_manifestation(個人_id integer, 体現形_id integer) → boolean`;
  view
  `体現形_関連 (体現形_id, 巻_id, 個人_id, 関連指示子, came_from, 著作_id, 著者名, 読み)`
  (`読み`, not the design's `著者名の読み`, by ruling 2); `巻_関連` and
  `関連_不明` without `credited_name`; `関連.credited_name` gone.

- [ ] **Step 1: Rewrite the failing tests in 040**, replacing every
      `credited_name` use: an anthology 体現形 with a printed name for a
      contributor credited on the contribution 著作 returns it in `体現形_関連`,
      while another 体現形 shows the 優先名称; one 個人 as 著者
      and 美術制作者 on the 著作 with one printed name: both rows report it; a
      printed name for an uncredited 個人 fails at COMMIT (23514; use
      `SET CONSTRAINTS ALL IMMEDIATE` to test inside the transaction); `ユー 35`
      rejected and `ウミコ` accepted; a 巻 with 通常版 and 特装版 where only
      the 特装版 credits a 装丁者: `体現形_関連` lists it for the 特装版
      only; deleting and re-inserting a credit in one transaction with a printed
      name present succeeds; deleting the last credit leaves the printed name
      orphaned and fails.
- [ ] **Step 2: Run** `mise run db:test`. Expected: fail.
- [ ] **Step 3: Write the migration** per design.md "4. 体現形_著者名, credits
      and views": the function (SQL, STABLE), the deferred constraint triggers
      on 体現形_著者名 and on DELETE/UPDATE of 関連, 内容細目,
      体現形.巻_id, 巻.表現形_id and 表現形.著作_id; drop `credited_name` (first
      `DROP VIEW` and recreate `巻_関連` and `関連_不明` without it);
      `体現形_関連` built with its own four branches, coalescing the printed
      name and reading with the 個人's 優先名称 and 優先名称の読み; column
      comment that the reading may hold Latin letters when it falls back. Remove
      `credited_name` from `ingest.load_target` JSON for `関連` rows.
- [ ] **Step 4: Verify.** `mise run db:dump`, `mise run db:test`,
      `grep -n credited_name manga.sql` (no output).
- [ ] **Step 5: Commit** `feat(schema): printed names per 体現形; 体現形_関連`.

### Task 6: Pure name rules (`names.py`)

**Files:**

- Create: `scripts/load/names.py`, `tests/load/test_names.py`
- Modify: `pyproject.toml`, `uv.lock` (`uv add pykakasi==2.3.0`)

**Interfaces:**

- Produces:
  - `normalize_reading(text: str) -> tuple[str, list[str]]`: NFKC, hiragana →
    katakana, historical kana as pronounced; returns the reading and one
    `"ヰ→イ"`-style note per conversion.
  - `reading_problem(text: str) -> str | None`: the `name_reading` rules in
    Python; the reason, or None.
  - `@dataclass(frozen=True) class Names: name: str; reading: str; romaji: str`
  - `@dataclass(frozen=True) class Outcome: names: Names | None; derived: bool; skip: str | None; notes: tuple[str, ...]`
  - `settle(name: str, reading: str, romaji: str) -> Outcome`: the whole rule
    set of design.md "Loaders / people.py" in order: ／ or / → skip; typed comma
    form; SURNAME Givenname derivation; else one unit; then the comma
    consistency and reading checks.

- [ ] **Step 1: Write the failing tests**, from the 2026-12-08 prototype's real
      cases (input → expected `Outcome.names` as name / reading / romaji):

  ```python
  CASES = [
      (("山本直樹", "ヤマモトナオキ", "YAMAMOTO Naoki"),
       ("山本, 直樹", "ヤマモト, ナオキ", "Yamamoto, Naoki")),
      (("伊藤ハチ", "イトウハチ", "ITOU Hachi"), ("伊藤, ハチ", "イトウ, ハチ", "Itou, Hachi")),
      (("大友克洋", "オオトモカツヒロ", "OTOMO Katsuhiro"),
       ("大友, 克洋", "オオトモ, カツヒロ", "Otomo, Katsuhiro")),
      (("大沢やよい", "オオサワヤヨイ", "OHSAWA Yayoi"),
       ("大沢, やよい", "オオサワ, ヤヨイ", "Ohsawa, Yayoi")),
      (("あらゐけいいち", "アラヰケイイチ", "ARAWI Keiichi"),
       ("あらゐ, けいいち", "アライ, ケイイチ", "Arawi, Keiichi")),
      (("さいとー栄", "サイトサカエ", "SAITO Sakae"), ("さいとー, 栄", "サイト, サカエ", "Saito, Sakae")),
      (("オリタ・リオ", "オリタ・リオ", "ORITA Rio"), ("オリタ, リオ", "オリタ, リオ", "Orita, Rio")),
      (("水瀬はづき", "ミズセハズキ", "MIZUSE Hazuki"),
       ("水瀬, はづき", "ミズセ, ハズキ", "Mizuse, Hazuki")),
      (("森永みるく", "モリナガミルク", "MORINAGA Milk"),
       ("森永, みるく", "モリナガ, ミルク", "Morinaga, Milk")),
      (("山田, J太", "ヤマダ, Jタ", "Yamada, J-ta"), ("山田, J太", "ヤマダ, Jタ", "Yamada, J-ta")),
      (("くずしろ", "クズシロ", "Kuzushiro"), ("くずしろ", "クズシロ", "Kuzushiro")),
      (("マポロ3号", "マポロ３ゴウ", "Maporo 3gou"), ("マポロ3号", "マポロ3ゴウ", "Maporo 3gou")),
  ]
  ```

  Plus: `test_folded_surname_splits` (OTOMO, OHSAWA, ARAWI marked
  `derived=True`); `イノウエ` / `イノウエ` / `INOUE Koharu` → skip containing
  `"no single split"`; `くずしろ` / `クズシロ／カツラギハジメ` → skip containing
  `"several names"`; `龍, 幸伸` / `タツユキノブ` / `Tatsu, Yukinobu` → skip
  containing `"comma"`; `FLOWERCHILD` reading → skip from `reading_problem`;
  `アラヰケイイチ` gives the note `"ヰ→イ"`; a reading `ヤマダ，Jタ` (full-width
  comma) is skipped as a malformed comma, because NFKC turns `，` into `,` with
  no space after it.

- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_names.py -v`.
      Expected: fail (no module).
- [ ] **Step 3: Implement `names.py`.** Port the matcher described in design.md
      (exact Hepburn match first, then the folds; joint resolution of reading
      and name splits; name-side kana normalized like the reading; no split
      leaving ー or ・ at the start of the second part; ・ dropped at the
      comma). pykakasi is created once at module level lazily (no work at import
      beyond the import itself). Module docstring cites NDL
      「読みの基準」 §4(6), §7(1)–(3) and 個人典拠 §3-2-1/2, §3-3-1.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** `feat(load): NDL name rules and comma-form derivation`.

### Task 7: Trimmed fields; 著者 loader uses the name rules

**Files:**

- Modify: `scripts/load/source.py`, `tests/load/test_source.py` (create if
  absent), `scripts/load/people.py`, `scripts/load/report.py`,
  `tests/load/test_people.py`

**Interfaces:**

- Consumes: `names.settle`, `names.Outcome` (Task 6).
- Produces: report kinds `Kind.NAME_DERIVED = "name-derived"` and
  `Kind.KANA_CONVERTED = "kana-converted"` (informational, not in `FAILING`);
  `個人.notes` loaded from 著者 `notes`.

- [ ] **Step 0: Trim at fetch (ruling 7).** Test first, with a fake
      `pyairtable.Api`: a record with 名前 「双龍 」, ヨミ 「 ソウリュウ」,
      notes 「メモ\n」, a field of only spaces and a link list `["recA"]` comes
      back as 「双龍」, 「ソウリュウ」, 「メモ」, the blank field absent, and
      the list unchanged (`test_fetch_trims_text_fields`). Run it (fail),
      implement in `source.fetch`, run it (pass).
- [ ] **Step 1: Write the failing tests** (plan-level, no database), named as in
      the mapping table: the spec's 山田, J太 record loads its three
      values; アラヰケイイチ loads `アライ, ケイイチ` and adds one
      `kana-converted` item; 山本直樹 loads the split and adds one
      `name-derived` item; Kuzushiro loads unchanged; the INOUE, combined-record
      and 龍, 幸伸 cases are `skipped` with their reasons;
      `test_names_are_trimmed_before_the_rules` (名前 「双龍 」,
      ヨミ 「 ソウリュウ」, romaji `Souryuu` loads trimmed); a `notes` value
      loads into `notes`.
- [ ] **Step 2: Run** `uv run --locked pytest tests/load/test_people.py -v`.
      Expected: fail.
- [ ] **Step 3: Implement.** `_values` calls `names.settle` on the trimmed
      fields; a skip becomes `Kind.SKIPPED` with the outcome's reason; notes
      become report items; the `KATAKANA` regex and its hiragana table go.
      Update the module docstring.
- [ ] **Step 4: Run** the tests and the Docker load tests
      (`uv run --locked pytest -m docker tests/load`). Expected: PASS.
- [ ] **Step 5: Commit** `feat(load): 著者 names load in NDL form`.

### Task 8: Pen names load as 個人と個人との関連

**Files:**

- Modify: `scripts/load/people.py`, `tests/load/test_people.py`

**Interfaces:**

- Consumes: record id → 個人.id from `people.load` (existing return value).
- Produces:
  `plan_aliases(records, person_ids: dict[str, int], existing: set[tuple[int, int]], report: Report) -> list[Desired]`,
  called from `people.step` after `load`.

- [ ] **Step 1: Write the failing tests:** A links B, B doesn't link A → one
      `Desired`, source record the smaller record ID, `part` the other, values
      `個人_id`/`関連先_個人_id` = the pair, 関連指示子 `別名`; the same pair
      linked from both records → one `Desired`; `test_self_link_is_reported` (A
      links A → report, no row); `test_link_to_skipped_record_is_unresolved`; a
      pair stored reversed in `existing` → the `Desired` uses the stored
      orientation; Docker: a one-sided link loads one row, and a second run
      reports nothing new and adds nothing (spec scenario).
- [ ] **Step 2: Run** the tests. Expected: fail.
- [ ] **Step 3: Implement** per design.md "Pen names" and "A pair entered the
      other way round": read only `別名`; read existing pairs with one query
      before planning; apply through `ledger.apply`, then `ledger.report_gone`
      for 著者 → 個人と個人との関連.
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: Commit** `feat(load): 別名 links load as 個人と個人との関連`.

### Task 9: サークル step

**Files:**

- Create: `scripts/load/circles.py`, `tests/load/test_circles.py`
- Modify: `scripts/load/config.py`
  (`AIRTABLE_TABLES["サークル"] = "tblNZ6o2JYzDKhSiN"` after 著者,
  `PRIMARY_FIELD["サークル"] = "Name"`), `scripts/load/__main__.py`
  (`STEPS["サークル"] = circles.step`)

**Interfaces:**

- Consumes: `names.normalize_reading`, `names.reading_problem`,
  `access_points.assign`, `ledger.target_keys(conn, "著者", "個人")`.
- Produces:
  `circles.plan(circles, authors, person_ids, taken, report, existing) -> list[Desired]`;
  `circles.step(conn, all_records, report)`.

- [ ] **Step 1: Write the failing tests** (spec scenarios named as in the
      mapping table): a circle linked by no loaded 著者 → no row and no report
      item; a member circle without ヨミ → skipped, named in the report, and no
      membership; a circle with reading `ABC` → skipped;
      `test_circle_reading_is_trimmed` (「 トウフ」 loads as `トウフ`);
      two 著者 in one circle → one サークル, two memberships; a link to a 著者
      that did not load → unresolved; 著者.サークル still a string → one report
      problem, no circles; X, pixiv, BOOTH, メロンブックス, notes and romaji
      loaded as typed; `test_primary_fields_match_the_airtable_schema` still
      passes.
- [ ] **Step 2: Run** the tests. Expected: fail.
- [ ] **Step 3: Implement** per design.md "New step サークル", natural key and
      sticky access point as in `people.plan`, memberships as `Desired`
      (source 著者 record, `part` the サークル record ID).
- [ ] **Step 4: Run** all load tests, including Docker. Expected: PASS.
- [ ] **Step 5: Commit** `feat(load): サークル step and memberships`.

### Task 10: SRU transport and parser

**Files:**

- Modify: `scripts/load/ndl.py`, `tests/load/test_ndl.py`
- Create: `scripts/load/authority.py` (parser only in this task),
  `tests/load/fixtures/sru_isbn_<isbn>.xml`, `tests/load/test_authority.py`

**Interfaces:**

- Produces:
  - `ndl.Client.get(endpoint: str, params: dict) -> bytes | None` (the existing
    `_get`, with the endpoint as a parameter; `search` passes `ENDPOINT`).
  - `authority.SRU = "https://ndlsearch.ndl.go.jp/api/sru"`
  - `@dataclass(frozen=True) class Agent: id: str; name: str; reading: str | None`
  - `authority.parse(xml: bytes) -> list[list[Agent]]`: one list per record,
    agents with an authority `rdf:about` only.
  - `authority.strip_date(text: str) -> tuple[str, str | None]`

- [ ] **Step 1: Capture a live reply** (read-only, one request): an ISBN of a
      山田J太 book from the loaded data or NDL, with `operation=searchRetrieve`,
      `version=1.2`, `recordSchema=dcndl`, `recordPacking=xml`,
      `query=isbn=<13 digits> AND dpid=iss-ndl-opac`, User-Agent
      `manga-db-loader/0.1`. If NDL rejects the combined query, stop and report
      (design: unverified). Save it as the fixture; note the date in
      `authority.py`'s docstring.
- [ ] **Step 2: Write the failing tests:** parsing the fixture yields an Agent
      with id `00960195`, name `山田, J太`; an agent without `rdf:about` is
      dropped (synthetic copy of the fixture);
      `strip_date("吉田, 桃子, 1982-")     == ("吉田, 桃子", "1982-")`;
      `strip_date("山田, J太") == ("山田, J太",     None)`; `ndl.Client.get`
      honours `min_interval` and back-off with the existing fake session tests.
- [ ] **Step 3: Run** the tests. Expected: fail.
- [ ] **Step 4: Implement** the refactor and the parser (ElementTree with the
      DC-NDL namespaces; id from
      `^http://id\.ndl\.go\.jp/auth/entity/([0-9]+)$`).
- [ ] **Step 5: Run** the tests, including the existing `test_ndl.py`. Expected:
      PASS.
- [ ] **Step 6: Commit** `feat(load): NDL SRU client and DC-NDL agent parser`.

### Task 11: `load:authority`

**Files:**

- Modify: `scripts/load/authority.py`, `scripts/load/__main__.py` (subcommand
  `authority [--limit N]`), `scripts/load/report.py`
  (`Kind.AUTHORITY_REVIEW = "authority-review"`, informational), `mise.toml`
  (task `load:authority`, description "Link NDL 典拠ID for loaded people
  (LOAD_DSN)"), `tests/load/test_authority.py`

**Interfaces:**

- Consumes: `Client.get`, `parse`, `strip_date` (Task 10); view `体現形_関連`
  (Task 5).
- Produces:
  `authority.decide(person_name: str, books: list[list[list[Agent]]], ids_in_use: set[str]) -> tuple[str | None, list[str]]`
  (pure: the ID to set, and review lines);
  `authority.run(conn, client, report, limit) -> None`.

- [ ] **Step 1: Write the failing tests** (pure `decide` and Docker `run`), the
      spec scenarios named as in the mapping table: a sure match sets
      `00960195`; every request's query contains `dpid=iss-ndl-opac`, and a
      reply whose only record lacks an NDL authority agent sets nothing
      (`test_other_providers_ignored`); two books with different IDs → none,
      both in review; a reading difference sets the ID and reports both
      readings; no matching creator in NDL-catalogued records → none; NDL down
      (client returns None until it gives up) → exit 0, message, nothing set;
      `吉田, 桃子, 1982-` with id `00000001` matches `吉田, 桃子` and lists no
      name difference; an ID held by another 個人 → review;
      `test_namesakes_on_one_record_go_to_review`;
      `test_contents_credit_supplies_isbn`; `test_no_isbn_is_listed`; an
      existing 典拠ID is never replaced; a missing transcription is no reading
      difference; at most 3 requests per person and one per ISBN per run; after
      `run` sets a 典拠ID, a 著者 re-load reports no `kept-edited` for
      that 個人.
- [ ] **Step 2: Run** the tests. Expected: fail.
- [ ] **Step 3: Implement** per design.md "`load:authority`": candidates in id
      order, ISBNs via `体現形_関連` oldest `publication_date` first (nulls
      last, then 体現形.id); match on NFKC, spaces and commas removed,
      casefolded, after `strip_date`; one transaction per person with
      `UPDATE "個人" SET "典拠ID" = %s WHERE id = %s AND "典拠ID" IS NULL`;
      review CSV written as `run_isbn` does.
- [ ] **Step 4: Run** all tests. Expected: PASS.
- [ ] **Step 5: Commit** `feat(load): load:authority links NDL 典拠ID`.

### Task 12: Documentation and full verification

**Files:**

- Modify: `docs/domain/bibliographic-data.md`, `docs/domain/source-access.md`,
  `deploy/README.md` (step 11), `CLAUDE.md` (Commands; Last verified),
  `.claude/rules/schema.md` (Kana readings line mentions `name_reading`),
  `openspec/changes/adopt-creator-authority/tasks.md`

- [ ] **Step 1: Write the docs** listed in design.md "Documentation and the
      ADR", with ruling 8 for `deploy/README.md`.
- [ ] **Step 2: Scenario mapping.** Check every row of the table below names a
      test that exists and passes; fix any gap.
- [ ] **Step 3: Full verification:** `mise run db:test`,
      `uv run --locked pytest`, `mise run check`,
      `mise exec -- openspec validate adopt-creator-authority --strict`.
- [ ] **Step 4: Dry run against live Airtable** (read-only) into a throwaway
      local stack, as in the airtable-loaders verification: expect 0 skipped
      著者 and 168 circles (2026-12-11 counts; differences are reported, not
      failures). Do not run `load:authority` against NDL beyond `--limit 5`.
- [ ] **Step 5: Commit** `docs: creator authority records`.

## Scenario → test mapping

| Delta             | Scenario                                           | Test                                                  |
| ----------------- | -------------------------------------------------- | ----------------------------------------------------- |
| collection-model  | Reading may keep Latin letters and digits          | 010 `name_reading accepts Latin letters and digits`   |
| collection-model  | Reading needs a katakana character                 | 010 `reading needs a katakana character`              |
| collection-model  | Reading must be katakana                           | 010 `reading rejects hiragana and kanji`              |
| collection-model  | Name and reading are required                      | 010 (existing NOT NULL tests)                         |
| collection-model  | Comma form must be consistent                      | 010 `comma form must be consistent`                   |
| collection-model  | Malformed separators are rejected                  | 010 `malformed separators are rejected`               |
| collection-model  | Title readings stay katakana only                  | 010 `title readings stay katakana only`               |
| collection-model  | Surname in capitals                                | 010 `romaji_display capitalises the surname`          |
| collection-model  | One-word name unchanged                            | 010 `romaji_display leaves one word unchanged`        |
| creator-authority | Two pen names linked                               | 170 `個人_別名 lists both directions`                 |
| creator-authority | A pair is linked once                              | 170 `reversed pair is rejected`                       |
| creator-authority | No self-link                                       | 170 `self-link is rejected`                           |
| creator-authority | A creator in two circles                           | 170 `one 個人 in two サークル`                        |
| creator-authority | Circle reading follows the name rules              | 170 `サークル reading follows the name rules`         |
| creator-authority | A circle in use cannot be deleted                  | 170 `サークル with members cannot be deleted`         |
| creator-authority | A 典拠ID is unique                                 | 010 `典拠ID is unique`                                |
| creator-authority | A malformed 典拠ID is rejected                     | 010 `malformed 典拠ID is rejected`                    |
| credits           | Pen name in an anthology                           | 040 `anthology printed name`                          |
| credits           | One printed name for several roles                 | 040 `one printed name for several roles`              |
| credits           | Printed name needs a credit                        | 040 `printed name needs a credit`                     |
| credits           | Printed reading is katakana only                   | 040 `printed reading is katakana only`                |
| credits           | A special edition's credit stays on its own 体現形 | 040 `special edition credit stays on its 体現形`      |
| airtable-loaders  | An NDL-form reading loads                          | `test_people.py::test_ndl_form_reading_loads`         |
| airtable-loaders  | Historical kana are read as pronounced             | `test_people.py::test_historical_kana_converted`      |
| airtable-loaders  | Comma form is derived from the romaji              | `test_people.py::test_comma_form_derived`             |
| airtable-loaders  | A one-word romaji stays one unit                   | `test_people.py::test_one_word_romaji_one_unit`       |
| airtable-loaders  | An undecidable split is skipped                    | `test_people.py::test_undecidable_split_skipped`      |
| airtable-loaders  | A combined pen-name record is skipped              | `test_people.py::test_combined_record_skipped`        |
| airtable-loaders  | Inconsistent comma form is skipped                 | `test_people.py::test_inconsistent_comma_skipped`     |
| airtable-loaders  | A one-sided 別名 link loads once                   | `test_people.py::test_one_sided_link_loads_once`      |
| airtable-loaders  | A circle without members is not loaded             | `test_circles.py::test_circle_without_members`        |
| airtable-loaders  | A member circle without a reading is skipped       | `test_circles.py::test_member_circle_without_reading` |
| airtable-loaders  | A sure match sets the 典拠ID                       | `test_authority.py::test_sure_match_sets_id`          |
| airtable-loaders  | Conflicting identifiers go to review               | `test_authority.py::test_conflicting_ids_review`      |
| airtable-loaders  | A reading difference is reported, not applied      | `test_authority.py::test_reading_difference_reported` |
| airtable-loaders  | Records from other providers are ignored           | `test_authority.py::test_other_providers_ignored`     |
| airtable-loaders  | NDL down does not fail the lookup                  | `test_authority.py::test_ndl_down_exits_zero`         |
| airtable-loaders  | A date qualifier does not block a match            | `test_authority.py::test_date_qualifier_matches`      |
