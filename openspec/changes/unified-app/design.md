# Design: unified-app (stub)

This is the Gate 1 stub. Step 2 (brainstorming) replaces it, or, on the light
path, a short design is approved with `tasks.md`.

## Decisions already made (pending Gate 1)

- **D1. One install: the shop's.** The app stays at `/shop/` with its scope,
  manifest, name (漫画女神), icon, `storageKey` (`manga-megami-shop`) and
  service worker. Keeping the scope keeps each existing install's session,
  snapshot and outbox (proposal Q1, Q3).
- **D2. 新刊候補 is a section, not a second page.** Its markup moves into
  `app/shop/index.html`, and `triage.js` becomes a module of the shop app that
  uses the app's `db` client, `withRetry`, `i18n.js` labels and `cover.js`. Its
  files are precached, and `VERSION` covers them.
- **D3. Online only.** No candidates in the snapshot, no decisions in the
  outbox; the conditional update (`status = 'pending'`) and the "handled
  elsewhere" notice are kept as they are (proposal Q2).
- **D4. Section switch in the header; the ☰ menu keeps the shopping views.**
  Behaviour only; the look is #335's (proposal Q4).
- **D5. `/triage/` becomes a moved page.** Browser tab: `location.replace` to
  `/shop/#triage`. Installed (`navigator.standalone` or
  `display-mode: standalone`): a message and a link. No `config.js`,
  `supabase.js` or manifest is loaded (proposal Q3).
- **D6. No route change.** `serve.json` and the compose mounts stay; only what
  is staged into `triage/` changes (proposal Q6).

## Questions left open for the design

- How the remembered section is stored (`localStorage` beside the language, or
  IndexedDB), and whether `#triage` is cleared from the address once read.
- What runs on leaving 新刊候補 after a decision: the full sync, or only a
  refresh of the copy sources (`COPY_SOURCES`).
- Whether pull-down on 新刊候補 runs the shop's sync as well as the reload, or
  the reload only; and whether the ⟳ button survives (spec: pull-down reloads).
- How `triage.css` folds into `shop.css`: scoped under the section, or merged
  into the shared controls. The design audit may restyle both, so the smallest
  move wins.
- Whether `tests/app/test_triage_vendor.py` still has a job once
  `app/triage/vendor/` is gone.
- Open review findings on `app/shop/app.js`, `index.html` and `app/triage/`
  (workflow rule 6): list them here at design.
- The iOS storage separation between Home Screen apps is read from Apple's
  documentation, not observed: verify on the iPad at Gate 4.

_Placeholder: the full design, with rejected alternatives, follows Gate 1._
