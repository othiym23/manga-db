# Design: unified-app (stub)

This is the Gate 1 stub. Step 2 (superpowers brainstorming) replaces it with the
full design, which the owner approves at Gate 2; `plan.md` follows at Gate 3.

## Decided at Gate 1 (owner, 2026-12-21)

- **D1. One install: the shop's.** The app stays at `/shop/` with its scope,
  manifest, name (漫画女神), icon, `storageKey` (`manga-megami-shop`) and
  service worker. Keeping the scope keeps each existing install's session,
  snapshot and outbox. (Q1, Q3; as proposed.)
- **D2. 新刊候補 is a view of the shop app, not a second page.** Its markup
  moves into `app/shop/index.html`, and `triage.js` becomes a module of the shop
  app that uses the app's `db` client, `withRetry`, `i18n.js` labels and
  `cover.js`. Its files are precached, and `VERSION` covers them.
- **D3. Online only.** No candidates in the snapshot and no decisions in the
  outbox. The conditional update (`status = 'pending'`) and the "handled
  elsewhere" notice stay as they are. (Q2; as proposed.)
- **D4. Navigation: one more entry in the ☰ menu.** No header switch or other
  navigation between shopping and 新刊候補. Kept with it:
  - the scan button hides on 新刊候補;
  - the app reopens on 新刊候補 when that was the last view shown (otherwise on
    買い物リスト, as now);
  - `/shop/#triage` opens 新刊候補.

  (Q4; changed from the proposed header switch.)

- **D5. One sign-in: the shop's session.** Triage's own forms, EN toggle and
  sign-out go, and sign-out in the menu signs out of the whole app. (Q5; as
  proposed.)
- **D6. `/triage/` becomes a moved page.** In a browser tab it calls
  `location.replace` to `/shop/#triage`. When installed (`navigator.standalone`
  or `display-mode: standalone`) it shows a message and a link. It loads no
  `config.js`, `supabase.js` or manifest. (Q3; as proposed.)
- **D7. No route change; the 漫画女神 icon.** `serve.json` and the compose
  mounts stay; only what is staged into `triage/` changes. The owner's
  `triage.png` art is left unused. (Q6; as proposed.)
- **D8. Tests move, not duplicate.** The triage WebKit tests in
  `tests/deploy/test_stack.py` are retargeted at the view, with one new test
  each for the menu entry, the reopen rule, the moved page and the
  kept-candidate sync. (Q7; as proposed.)
- **D9. Full process.** Gate 2 approves this design, and Gate 3 approves
  `plan.md`. (Q8; changed from the proposed light path.)

## Questions left open for the design

- How "新刊候補 was last shown" is stored (`localStorage` beside the language,
  or IndexedDB), and whether `#triage` is cleared from the address once read.
- What runs on leaving 新刊候補 after a decision: the full sync, or only a
  refresh of the copy sources (`COPY_SOURCES`).
- Whether pull-down on 新刊候補 runs the shop's sync as well as the reload, or
  only the reload; and whether the ⟳ button survives (the spec says pull-down
  reloads).
- Where 新刊候補 sits in the menu's order, and whether the attention strip shows
  on it.
- How `triage.css` folds into `shop.css`: scoped under the view, or merged into
  the shared controls. The design audit may restyle both, so the smallest move
  wins.
- Whether `tests/app/test_triage_vendor.py` still has a job once
  `app/triage/vendor/` is gone.
- Open review findings on `app/shop/app.js`, `index.html` and `app/triage/`
  (workflow rule 6): list them here.
- That each iOS Home Screen app has storage of its own is read from Apple's
  documentation, not observed. Verify it on the iPad at Gate 4.

_Placeholder: the full design, with the alternatives rejected, follows at
step 2._
