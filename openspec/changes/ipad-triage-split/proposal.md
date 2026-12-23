# Proposal: ipad-triage-split

Change issue: #444. **Full path.** The owner approved this proposal and the spec
delta at Gate 1 on 2026-12-23, taking every recommendation; the answers are in
`design.md` § "Gate 1 answers (owner, 2026-12-23)". `design.md` is still
pre-design: it is brainstormed for Gate 2, and the plan follows for Gate 3.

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
- **Portrait:** the portrait board draws the same split at 820 px. Portrait
  stays one column (Gate 1 answer 1).

The boards predate triage-layout. They show no 要確認 or 追加した資料 section,
and they show two pickers (grouping and order) in place of today's 「並べ替え」
menu. This change keeps today's sections, headings and sort menu. Only the
candidates' form and the new pane change.

## What Changes

- **新刊 splits on a wide window.** When the window is at least 1100 CSS px wide
  (Gate 1 answer 1), 新刊 SHALL show a list pane and a detail pane side by side.
  Narrower, 新刊 SHALL stay as it is today: one column of cards, each with its
  buttons. Other views keep their one column for now.
- **The list pane keeps today's structure:** the three sections, their sticky
  headings, the 出版社 › シリーズ groups, the folds that open in place, and the
  「並べ替え」 menu. Each candidate becomes a compact row with no buttons
  (answer 2). A tap on a row chooses it. A closed fold is one item: choosing it
  opens it and chooses its first candidate (answer 4).
- **The detail pane shows the chosen item and its actions** (answer 3). When
  新刊 opens, the first item is chosen; with nothing listed the pane says
  「候補はもうありません」. A 要確認 item can be chosen too, and the pane then
  shows the card `adds.js` draws today (answer 5).
- **A decision chooses the next item in list order,** or the one before when it
  was the last. So does linking a name or withdrawing a kept add from the pane
  (answer 6).
- **The choice survives a sync's redraw, a reload and a relaunch,** remembered
  by the item's id in `localStorage`, with the next item chosen when it has gone
  (answer 7). The list keeps its scroll position across a redraw.
- **Turned to one column,** the chosen card is scrolled into view; turned back,
  the split shows the same choice (answer 8).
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

## Gate 1 answers

The owner took every recommendation (2026-12-23). The full list, merged from
Claude Code's and Claude Design's questions, is in `design.md` § "Gate 1 answers
(owner, 2026-12-23)". In short: split at 1100 px by window width; compact rows;
a pane with the first item chosen; closed folds open when chosen; 要確認 items
selectable; the next item after any action that removes one; the choice kept by
id in `localStorage`; the chosen card scrolled into view in one column; no rule
against other views going wide later; owned volumes left out; the full path.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/triage-page`: five requirements added (the split, the detail pane, the
  next choice after a decision, the choice kept, and the keyboard). No existing
  requirement is modified, so none collides with another active change's
  MODIFIED block.

## Non-goals

- **The portrait split** (Gate 1 answer 1).
- **会計's two columns,** and any other view's wide layout. The spec does not
  forbid them later (answer 9).
- **A general wide-screen rule** in `client/app-design`.
- **What the owner already owns of the work** (「1–5巻 所蔵」) in the pane: it
  needs new data; see #477 (answer 10).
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
  adds no `prefs` write: the choice goes in `localStorage` (answer 7).
- **#450, #270, #188:** left open (non-goals).
- **#454** (a 新刊 stack test can't run twice in one session): left open. It is
  a test-data clash this change doesn't touch.

## Impact

- **Specs:** `client/triage-page`, five requirements added.
- **Client:**
  - `app/shop/triage.js`: the compact row, the pane, the choice, and the keys;
  - `app/shop/adds.js`: 要確認 items chosen and shown in the pane (answer 5);
  - `app/shop/index.html`: the pane's markup;
  - `app/shop/shop.css`: the split at the split width;
  - `app/shop/app.js`: only if the header or the scan button needs to know about
    the split (design);
  - `app/shop/press.js`: the guard covers the pane's actions;
  - `app/shop/i18n.js`: any new label pair;
  - `app/shop/sw.js`: VERSION.
- **Tests:** `tests/deploy/test_shop_stack.py`, WebKit stack tests at 1180 × 820
  and 820 × 1180, in both languages and themes. Playwright's default viewport is
  1280 × 720, past the split width, so the existing 新刊 tests pin a phone
  width, or the default becomes one (design).
- **Browser floor:** the owner's device is a 12.9″ iPad Pro, 1st gen, on iPadOS
  16, so the CSS and JS must work in Safari 16.
- **ADRs:** relies on ADR-003 (the app's architecture), unchanged. None
  proposed.
- **Domain docs:** none. No new Japanese identifiers. New UI labels come as
  Japanese and English pairs (`client/app-design`, "Every string has both
  languages").
- **Deploy:** the usual `deploy:sync`. No schema change and no NDL request.
