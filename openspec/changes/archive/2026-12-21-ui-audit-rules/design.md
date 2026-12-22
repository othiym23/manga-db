# Design: ui-audit-rules

Light path. Each decision says why, so the owner can approve or change it. The
findings these come from are on the design canvas (boards "Audit findings" and
"Audit rules"), from the owner's screenshots of 2026-12-20 and 2026-12-21.

## Decisions

### D1. One capability for every view: `client/app-design`

Since #356 the shop and 新刊 are one app, but their requirements stay in two
capabilities, and the rules belong to neither. A shared capability keeps one
copy; `client/shopping-pwa` and `client/triage-page` keep what is specific to
each. A later change that moves a rule into practice for one screen cites the
rule here rather than restating it.

### D2. Labels never wrap; rows wrap between controls

A wrapped label is the fault the owner sees most
(「買いた / い」, 「サインアウ / ト」 in the old triage page's header, which
#356 retired). The cure is `white-space: nowrap` on every control label (the
shop's buttons have it; 1.1 checks 新刊's, now styled in `shop.css`), with the
row allowed to wrap (`flex-wrap: wrap`) so a control that doesn't fit moves
whole to the next line. Truncating a label with an ellipsis is never the answer:
it hides the word.

**Checked by:** at 320 and 390 px, in each language, each visible `button`, menu
entry and `summary`: its text has one line box (`Range.getClientRects()` gives
one rectangle per text node) and `scrollWidth ≤ clientWidth`.

### D3. Names break only between their parts

Japanese has no spaces, so a browser may break between any two characters. The
apps had `overflow-wrap: anywhere` on 15 rules in `shop.css`. In a box of
definite width it splits a word only when the word alone is wider than the line,
as `break-word` does; the difference is min-content sizing. With `anywhere`
every character counts as a break there, so a flex, grid or shrink-to-fit box
can be squeezed below its longest word, and a Latin name then splits anywhere
(「WOR / KS」, where 「ASCII MEDIA / WORKS」 is fine). Rules:

- **Running text** uses `line-break: strict` (no 。、ー or small kana at a
  line's start) and `overflow-wrap: break-word` (a word breaks only when it
  alone is wider than its box, and a word's width counts in the box's
  min-content width). `anywhere` goes, except on identifiers in a box narrower
  than the identifier, which D4 rules out.
- **A title and its 巻次:** the title's last character and the 巻次 share one
  no-wrap span. A no-break space alone doesn't hold: WebKit and Blink still
  break before it after Japanese text (seen on the canvas mockups, 2026-12-20).
- **An imprint line** (出版社 · シリーズ) puts each part in its own span,
  `inline-block` with `max-width: 100%`, and the separator ends the first part,
  so a line never starts with 「·」. A part that fits stays whole, as a no-wrap
  span would keep it; a part wider than the card wraps at its own words, which
  the spec allows, where a no-wrap span would overflow the card.
- **Identifiers** (ISBN, 雑誌コード, 会員番号, レシート番号) are `nowrap` with
  `tabular-nums`.

**Checked by:** at 320 px, 27 titles of 20 to 46 characters with 巻次 `12`
(katakana with a small kana and a 長音符 in every three, so at any line length
from 10 to 23 characters one fills its last line exactly), each shown as a card,
a 会計 board line, an ISBN-only board line, a 検索 result and a scan result:
the 巻次 shares a line with the title's last character, and no line starts
with 「ー」 or a small kana. For the imprint, no word of a part is split across
lines and no line starts with 「·」. Each board ISBN has one line box.

### D4. Values in full: the owner's wording

"Every value that is displayed is displayed in full." A card shows fewer fields
rather than cut ones. This change only rewords the requirement; which fields a
card shows (for example leaving out 通常版 when every card says it) is the list
change's decision.

### D5. Tap areas of 44 × 44, chips included

44 × 44 is Apple's minimum. Buttons already have `min-height` and `min-width` of
`--control-height` (44 px) in the shop; 新刊 is checked too. Filter chips stay
36 px tall to look like chips, as the owner chose, and get a 44 px tap area from
padding on their label or an `::after` that extends the hit box, so they look
the same.

**Checked by:** each visible control's hit box (its bounding box, plus any
`::after` extension measured by `elementFromPoint` at the edges) is at least 44
× 44.

### D6. Both languages for every string

A key with one language falls back to the key or the other language, which is
how English shows in the Japanese UI (#399). A unit test reads `LABELS` and
fails on any key missing a Japanese or an English form. #399's own fixes stay in
#399.

## The audit's yardstick (not added by this change)

The findings board scores every screen against these. Each becomes requirements
in the change that applies it:

| Rule                    | In short                                                                       | Change that adds it            |
| ----------------------- | ------------------------------------------------------------------------------ | ------------------------------ |
| One primary action      | One pastel-filled action per card or screen; others tinted, plain or red text  | list controls; 新刊 layout     |
| Only what's relevant    | A control shows only when its action is possible; a field only when it informs | each screen's change           |
| System controls         | Large title, segmented controls, menus and sheets, the system's own dialogs    | header and menu; list controls |
| Quiet status            | Sync and counts stay small until something needs the owner                     | header and menu (outbox)       |
| Scan button stays clear | It hides while a form field has focus (owner, 2026-12-21)                      | header and menu                |
| Size classes            | Phone: one column. iPad: split view, never a 40 rem column in empty space      | 新刊 layout; iPad layouts      |
| One menu                | Language, storage, reload and sign-out in the ☰ menu, not the bar             | header and menu                |
| Labels in pairs         | Each label's Japanese and English, with a length budget for its slot           | label pass                     |

## Owner decisions (2026-12-21)

- **Accent text in the light theme stays as it is.** "Accent text is legible in
  both themes" keeps its 2.5:1 against white and 2.3:1 against the page: the
  owner likes `#4CADD2` and `#D3919E`. The audit doesn't count accent text as a
  contrast fault.
- **The floating scan button hides while a form field has focus.** Added by the
  header and menu change, which modifies "Scanning starts from a floating
  button".

## Risks

- **Fonts differ between the test browser and iOS.** The stack tests run WebKit,
  the engine Safari on iOS uses, so line breaking follows the same rules as on
  the iPhone. That makes this risk smaller than it would be with Chromium; what
  remains is the fonts: the test machine's fonts are not iOS's, so a line box
  can still differ by a character or two. The checks test structure (one line
  box, a shared line), not widths in pixels, so they hold across fonts. The
  owner's device check at Gate 4 remains.
