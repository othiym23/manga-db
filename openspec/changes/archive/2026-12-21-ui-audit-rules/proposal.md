# Proposal: ui-audit-rules

Change issue: #335. Light path (docs/workflow.md): the owner may approve this
proposal, its spec deltas, `design.md` and `tasks.md` together. The audit's
screen-by-screen findings and the mockups are on the design canvas (link on
#335); they use sample data only.

Drafted on 2026-12-21 before unified-app (#356) merged, and revised after it:
新刊 is now a view of 漫画女神, styled in `app/shop/shop.css` and worded from
the same `LABELS`.

## Why

The app breaks labels and values in the middle of words, and no spec says it
must not. The owner's screenshots of main on 2026-12-21 show it in every part:

- **新刊 (then 新刊候補, its own page) on the iPhone:** when a card has a cover,
  「買いたい」 wraps as 「買いた / い」 (its buttons had no
  `white-space: nowrap`). #356 moved them into the shop's CSS; the 1.1 survey
  says whether they still wrap.
- **The shop:** `overflow-wrap: anywhere` is set on 15 rules in `shop.css`. It
  lets a flex or grid box shrink below its longest word (its min-content width),
  so a title, a シリーズ heading or a 出版社 can be squeezed until a word
  splits, and nothing keeps a 巻次 off a line of its own.
- **The 会計 board (before #352):** an ISBN broke mid-number in a narrow column.

The requirement that is meant to prevent this, "Cards show every value in full",
covers only list cards, and says nothing about where a line may break.

#335 asks for one set of rules for every screen, approved before the fixes, so
each later change (the header and menu, the list's controls, the scan result,
新刊's layout, iPad layouts) is judged against the same rules. This change adds
the rules that can be checked by a test today, and fixes what breaks them. The
rest are recorded in `design.md` as the audit's yardstick, to be added by the
change that applies each one.

## What Changes

### 1. A new capability, `client/app-design`

Rules for every view of 漫画女神 in one place. Since #356 the shop and 新刊 are
one app, but their requirements are still two capabilities
(`client/shopping-pwa`, `client/triage-page`), and these rules belong to
neither:

- **A label stays on one line.** A button's, menu item's or tab's label never
  wraps, at 320 px and 390 px wide, in Japanese and English. A row of controls
  may wrap between controls, never inside one.
- **A name breaks only between its parts.** A title's 巻次 never sits on a line
  by itself; a 出版社, a シリーズ and a store name each stay whole; an
  identifier (ISBN, 雑誌コード, member and receipt numbers) never breaks.
  `overflow-wrap: anywhere` is no longer used for running text.
- **Every control can be tapped.** Each control has a tap area at least 44 × 44
  CSS px. A filter chip may look 36 px tall, but its tap area is 44 px.
- **Every string has both languages.** Each key in `LABELS` (`app/shop/i18n.js`,
  shared by 新刊 since #356) has a Japanese and an English form.

### 2. "Cards show every value in full", reworded (`client/shopping-pwa`)

The owner's amendment (2026-12-20): every value that is displayed is displayed
in full. A card may show fewer fields; it never cuts one. The list of fields a
card shows is unchanged by this change.

### 3. Fixes

Whatever the new tests find, in every view: at least 新刊's action buttons
(nowrap; the row wraps whole buttons), the 巻次 kept with its title's last
character, and `overflow-wrap: anywhere` replaced, so a squeezed box keeps whole
words. No change to layout, colours or wording beyond that.

## Not in this change

- Wording of labels and their length budgets (the label pass: its own change,
  with a labels table).
- One primary action per screen, quiet status, the header and ☰ menu, list
  controls, the scan result, 新刊's layout and grouping, iPad layouts. Each is
  its own change, judged by the rules in `design.md`.
- Accent colours: the owner keeps the light theme's accent text as it is
  (2026-12-21).

## Impact

- Specs: new `client/app-design`; `client/shopping-pwa` (one requirement
  modified).
- Code: `app/shop/shop.css` (新刊's styles included), and wherever a 巻次 is
  joined to its title (`lists.js`, `cart.js`, `search.js`, `scan.js`,
  `purchases.js`).
- Tests: new stack tests in `tests/deploy/test_shop_stack.py` (新刊 included),
  at 320 and 390 px, in both languages; a unit test over `LABELS`.
- No schema change, no NDL request.
