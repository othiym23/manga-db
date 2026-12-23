# Proposal: ipad-triage-split

Change issue: #444. This file and the spec delta are for **Gate 1**. `design.md`
and `tasks.md` are pre-design and provisional: the design is brainstormed after
Gate 1, and the plan after Gate 2. Question 9 asks which path the change takes.

## Why

The owner wants 新刊 split in two on the iPad held landscape, as part of this
round of work (owner, 2026-12-22, #444): the candidates' list on one side, and
the chosen candidate's detail and actions on the other. Today 新刊 is the
phone's single column on every screen. `body` is capped at 40rem, so on a 1180
px landscape iPad the column sits in the middle with most of the screen empty,
and each candidate is a full card with four buttons. triage-layout (#440) left
the iPad layouts out of scope ("split view for 新刊, two columns for 会計").
This change is the 新刊 half.

## Starting point: the design boards

Claude Design's boards "Triage-iPad" (1180 × 820) and "Triage-iPad-Portrait"
(820 × 1180) are on the audit canvas (artifact `KR53uFPW3otku84jJYvpzt`). Claude
Design is updating its picture of the app while this is written, so this
proposal takes the boards' structure, not their sizes:

- **The list pane, on the left, about a third of the width:** the header (☰,
  the view's name and its count) over the list. The list keeps the grouping
  headings (出版社, then シリーズ), and each candidate is a compact row: a small
  cover, the title with its 巻次, the short release date and the mark. A row has
  no buttons. A folded work is one row with its 巻次 range and count, and opens
  in place to its volumes' rows. The chosen row is marked.
- **The detail pane, on the right:** the chosen candidate with a large cover,
  every field (title and 巻次, シリーズ · 出版社, release date, ISBN) and the
  mark. The four actions sit in a bar at its foot: 買いたい filled, then 後で,
  調べる and 見送り. A line says that deciding selects the next candidate.
- **Portrait:** the portrait board draws the same split at 820 px. Question 1
  asks whether portrait splits.

The boards predate triage-layout. They show no 要確認 or 追加した資料 section,
and they show two pickers (grouping and order) in place of today's 「並べ替え」
menu. This change keeps today's sections, headings and sort menu. Only the
candidates' form and the new pane change.

## What Changes

- **新刊 splits on a wide window.** When the window is at least the split width
  (question 1), 新刊 SHALL show a list pane and a detail pane side by side.
  Narrower, 新刊 SHALL stay as it is today: one column of cards, each with its
  buttons. Other views are unchanged (question 8).
- **The list pane keeps today's structure:** the three sections, their sticky
  headings, the 出版社 › シリーズ groups, the folds that open in place, and the
  「並べ替え」 menu. Each candidate becomes a compact row with no buttons
  (question 2). A tap on a row chooses it.
- **The detail pane shows the chosen item and its actions** (question 3). With
  nothing listed it says 「候補はもうありません」, as the single column does
  today. A 要確認 item can be chosen too, and the pane then shows its band and
  actions (question 4).
- **A decision chooses the next item in list order** (question 5).
- **The choice survives a sync's redraw, a reload and a relaunch,** remembered
  by the copy, with the next item chosen when that copy has gone (question 6).
  The list keeps its scroll position across a redraw.
- **A hardware keyboard works, and is never needed** (owner, 2026-12-23). ↑ and
  ↓ move the choice, and a key per decision decides the chosen candidate. Touch
  alone still does everything. A key press SHALL NOT lose the choice, and SHALL
  NOT decide a candidate twice or decide one the owner did not mean (a held
  key's repeats among them). The keys themselves are a design question for Gate
  2, where they may meet the iPad's own shortcuts.
- **The decision rules hold in the pane.** A tap on the pane's actions SHALL
  count when a reload redraws between its press and its release, as on a card
  today (requirement "A candidate can be kept or dismissed"). A decision still
  goes through the outbox, and 見送り still asks first.

## The owner's answer (2026-12-23)

**A hardware keyboard.** "There is a keyboard case on the iPad, but it's a
little flaky. The design should work with a hardware keyboard." So keyboard
navigation and a key per decision are in scope, and the delta has keyboard
scenarios. Because the keyboard is flaky, touch must do everything on its own,
and no key press may lose the choice or act twice. The key choices are left to
the design (Gate 2).

## Questions for the owner (Gate 1)

Claude Design's questions (relayed by the owner, 2026-12-23) and Claude Code's
are merged here. Each has a recommendation. Where Claude Code's departs from
Claude Design's, it says why.

1. **When does it split, and does portrait split?** Recommended (Claude Design):
   by **window width, not orientation**, so a Split View or Stage Manager window
   follows its own width. Split at **1000 CSS px or wider**: a landscape iPad is
   1180–1366 px and a portrait one 820–834 px, so portrait stays **one column**.
   #444 asks only for landscape, though the portrait board draws a split. Cost
   found in the code: Playwright's default viewport is 1280 × 720, and the 新刊
   stack tests run at that width unless they set one, so every one of them would
   meet the split. The plan sets them to a phone width, or makes the default a
   phone width, and the split tests set 1180.
2. **The list's rows.** Recommended (Claude Design): the same sections, groups,
   folds and sticky headings, with each candidate as a **compact row** (small
   cover, title and 巻次, date, mark) and **no action buttons**. Folds open in
   place.
3. **The detail pane, and what it shows with nothing chosen.** Recommended
   (Claude Design): a large cover, the mark and every field (title, 巻次,
   edition when not 単行本, date, 出版社 · シリーズ, ISBN), with the four
   actions in a bar at its foot: 買いたい filled, and 見送り asking first, as
   now. Added by Claude Code: the pane is never blank while anything is listed.
   When 新刊 is first shown, and nothing remembered is still listed, the **first
   item in list order is chosen**. With nothing listed, the pane says
   「候補はもうありません」.
4. **要確認 items** (unlinked 出版社 names, kept adds). Recommended (Claude
   Design): **selectable like candidates**, with their band and actions in the
   detail pane. The alternative is leaving them as cards in the list. The code
   supports this if the pane shows the **same card** `adds.js` draws today, with
   its 出版社 rows and its work search and new-著作 forms, rather than a new
   layout for each kind. 追加した資料's rows have no actions and stay rows in
   the list.
5. **After a decision.** Recommended (Claude Design): **choose the next item in
   list order** automatically, or the one before when it was the last. The board
   says so in the pane. The alternative is clearing the choice.
6. **Across a sync, a redraw, a reload and a relaunch.** Recommended (Claude
   Design): the choice is **remembered by the copy**, and when that copy is
   gone, the item now at its place in list order is chosen. Added by Claude
   Code: a sync's redraw also keeps the list's scroll position, and a new
   candidate listed above does not move the choice. The choice is kept in
   `localStorage`, not an IndexedDB `prefs` write, for the reason
   triage-robustness D4 moved the remembered view there (#456 describes the same
   loss for the other `prefs` writes). A relaunch onto 新刊 follows the existing
   rule, "The app reopens on
   新刊 when it was shown last", unchanged.
7. **What the owner already owns of the work** (「1–5巻 所蔵」) in the pane.
   Recommended (Claude Design): **not in this change.** It needs new data from
   the server, so it would make this a full-path change with a migration. A
   separate issue is proposed. It is not filed: the coordinator files issues.
8. **Other views, and 会計's two columns.** Recommended (Claude Design): **only
   新刊 uses the width.** The other views keep the 40rem column, and 会計's two
   columns stay unasked-for (#444). Claude Design asks whether
   `client/app-design` should get a general wide-screen rule. Recommended: **not
   yet.** One view is too few to generalize from, and the rule would bind views
   nobody has designed wide. The split's rules go in `client/triage-page`.
9. **The path.** Claude Design recommends the light path: with 7 left out, it is
   all client-side and easy to undo. Claude Code recommends **the full path**,
   with a short plan. The reason is in the code and in the owner's answer. The
   owner left the key choices to Gate 2. `triage.js` draws every candidate as a
   card with buttons wired by delegation, so the split needs a second form of
   each candidate, a choice that lives through redraws, folds and the press
   guard, and `adds.js`'s cards shown in the pane. Those are several decisions,
   not a few, and the Gate 2 review is where they get checked.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/triage-page`: five requirements added (the split, the detail pane, the
  next choice after a decision, the choice kept, and the keyboard). No existing
  requirement is modified, so none collides with another active change's
  MODIFIED block.

## Non-goals

- **The portrait split,** unless the owner answers question 1 otherwise.
- **会計's two columns,** and any other view's wide layout (question 8).
- **A general wide-screen rule** in `client/app-design` (question 8).
- **What the owner owns of the work in the pane** (question 7). A separate issue
  is proposed.
- **Bulk actions** on a folded work (#450) or by a title filter (#270).
- **A display title** on the candidate (#188).
- **New data:** no migration, no change to `discovery_candidates`, and no NDL
  request.
- **Rebuilding the phone layout.** Below the split width, 新刊 stays as it is.

## Open findings on the files it touches

Searched on 2026-12-22 (`gh issue list --state open`, for `triage.js`,
`shop.css`, "triage" and "新刊"). No open issue names `triage.js` or `shop.css`.
These touch the same view, and all stay open:

- **#457** (on iOS a redraw can shift the list under a tap): left open. In the
  split the buttons are in the pane, so a list redraw can't move them, but below
  the split width the cards are unchanged. The design must keep the pane from
  being redrawn under a press.
- **#456** (`prefs` writes lost when iOS kills the app): left open. This change
  adds no `prefs` write: the choice goes in `localStorage` (question 6).
- **#450, #270, #188:** left open (non-goals).
- **#454** (a 新刊 stack test can't run twice in one session): left open. It is
  a test-data clash this change doesn't touch.

## Impact

- **Specs:** `client/triage-page`, five requirements added.
- **Client:**
  - `app/shop/triage.js`: the compact row, the pane, the choice, and the keys;
  - `app/shop/adds.js`: 要確認 items chosen and shown in the pane (question 4);
  - `app/shop/index.html`: the pane's markup;
  - `app/shop/shop.css`: the split at the split width;
  - `app/shop/app.js`: only if the header or the scan button needs to know about
    the split (design);
  - `app/shop/press.js`: the guard covers the pane's actions;
  - `app/shop/i18n.js`: any new label pair;
  - `app/shop/sw.js`: VERSION.
- **Tests:** `tests/deploy/test_shop_stack.py`, WebKit stack tests at 1180 × 820
  and 820 × 1180, in both languages and themes. The existing 新刊 tests pin a
  phone width (question 1).
- **ADRs:** relies on ADR-003 (the app's architecture), unchanged. None
  proposed.
- **Domain docs:** none. No new Japanese identifiers. New UI labels come as
  Japanese and English pairs (`client/app-design`, "Every string has both
  languages").
- **Deploy:** the usual `deploy:sync`. No schema change and no NDL request.
