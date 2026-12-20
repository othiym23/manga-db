# Design: private-app-icons

## Context

See proposal.md, Why. Today `mise run icons` (`scripts/app/icons.py`) makes four
icons per app from `app/icon-sources/<app>.png` into `app/<app>/` with `sips`,
records the sources' sha256 in `sources.json`, and rewrites the shop's `sw.js`
`VERSION`, the first 12 hex digits of a sha256 over the precached committed
files (`scripts/app/shop_files.py`, `content_version`). `deploy:sync` rsyncs
`app/triage` and `app/shop` (no `--delete`, never `config.js`) to
`/volume1/docker/manga-megami/` on euterpe. The triage page has no service
worker. `sips` gives the same bytes for the same input (checked 2026-12-19 on
the placeholder: two runs and the committed `icon-192.png` share one sha256), so
regenerating at each sync gives a stable `VERSION`.

## Decisions

### D1. The owner's sources stay where they are, outside the repository

`icons.private_sources()` returns `$MANGA_ICON_SOURCES` if set, else
`~/projects/manga-db-private/icon-sources`, the folder the owner already keeps.
It holds `shop.png` and `triage.png`; either may be missing.

- **Why outside:** jj snapshots every non-ignored file in the working copy on
  each command. A gitignored folder inside a public repository is one
  `.gitignore` edit away from a commit and a push; a folder outside it cannot be
  snapshotted at all. It is also the same folder from every jj workspace, so a
  sync run from `manga-db-workspaces/<id>` finds the art too.
- **Rejected:** `app/icon-sources/private/` (gitignored, in-repo): the snapshot
  risk above, and each workspace would need its own copy, so a sync from a fresh
  workspace would quietly put the placeholders back on euterpe. An env var with
  no default: the owner would have to set it (in fish, globally) and remember
  why.

### D2. No private output folder: `deploy:sync` generates into a stage

Refinement of the brief's "generate into `app/.private-icons/`". A new task
`deploy:stage-apps` (`scripts/deploy/stage_apps.py`), a `depends` of
`deploy:sync`, for each of `shop` and `triage`:

0. Checks both sources with `source_problem` (square, at least 1024 px; a
   problem stops the sync with the message) before touching the stage, and warns
   when a source has an alpha channel, as `mise run icons` does.
1. Deletes and recreates `<stage>/<app>/`, then copies `app/<app>/`'s files into
   it with their mtimes (`copy2`, so rsync skips unchanged files), skipping
   dotfiles and `config.js`. `<stage>` is `$MANGA_APP_STAGE`, else
   `~/projects/manga-db-private/app-stage/` (D5).
2. If `private_sources()/<app>.png` exists, writes the four icons into
   `<stage>/<app>/` over the placeholders with the generator from `icons.py`,
   refactored into `make_icons(src, out_dir)`; `mise run icons` calls the same
   function.
3. For `shop`, always: `shop_files.write_version(<stage>/shop)`, so the staged
   `VERSION` is the content hash of the staged files, private icons included (a
   no-op on a clean checkout with no art, since the committed one is kept
   current).
4. Prints one line per app: `shop: owner's icons from <folder>` or
   `shop: placeholder icons (no <folder>/shop.png)`.

`deploy:sync`'s rsync then names `<stage>/triage <stage>/shop` where it named
`app/triage app/shop`; the remote paths are unchanged. macOS is required only
when an owner's source exists (it resizes with `sips`); with none, the stage is
a plain copy and `deploy:sync` works anywhere, as before.

- **Why at sync time:** the owner changes art by dropping a PNG in their folder
  and running `deploy:sync`, which they run anyway. Nothing to regenerate first,
  and no output that can go stale against its source or differ between
  workspaces. Generation is eight `sips` calls, under two seconds.
- **Rejected:** a gitignored `app/.private-icons/` made by `mise run icons`: one
  more step to remember, a stale output when the art changes, and one per
  workspace. rsyncing the private icons over the placeholders on euterpe in a
  second pass: `sw.js` would still carry the committed `VERSION`, so installed
  shop apps would keep the old icons until some unrelated change.

### D3. How installed apps notice new icons

The staged `VERSION` covers the staged icon bytes (D2 step 3). New art, or the
first deploy with art, gives a new `VERSION`, hence a new cache name, and the
installed shop picks it up on its next load, as for any code change. The
committed `VERSION` stays the placeholders' hash, so
`test_version_is_content_hash` and CI are unaffected. The triage page has no
service worker and needs nothing. An iOS Home Screen tile keeps its install-time
icon: the owner re-adds both shortcuts once after the first deploy with their
art (proposal, Non-goals).

### D5. The stage lives outside the repository (review finding I1)

The stage is kept between syncs (answer 3) at `$MANGA_APP_STAGE`, else
`app-stage/` beside the default art folder:
`~/projects/manga-db-private/app-stage/`. Derived from the default art folder's
parent (`icons.PRIVATE_DEFAULT.parent`), not from `MANGA_ICON_SOURCES`, so a
sources override pointing at some scratch folder cannot move the stage into a
place nobody expects. `mise.toml`'s rsync uses
`${MANGA_APP_STAGE:-$HOME/projects/manga-db-private/app-stage}`; a test pins
that this default equals `stage_apps.app_stage()`'s. `main` refuses a stage
inside the repository.

- **Why:** a stage inside the checkout, even gitignored, is protected only by
  the `.gitignore` of the revision `@` sits on. jj here snapshots every
  non-ignored file (`snapshot.auto-track = all()`), so `jj new <old-bookmark>`
  or `jj edit` on a revision cut before this change would snapshot the derived
  icons into `@`, and a later push would publish them. A path outside the
  checkout cannot be snapshotted at any revision. `.gitignore` needs no entry.
- **Rejected:** `~/Library/Caches/...` (the owner's private material is already
  kept together under `manga-db-private/`); deleting the stage after each rsync
  (contradicts answer 3); `info/exclude` (unverified for jj's workspace layout).

### D4. Tests (`tests/app/test_app_theme.py`, no `sips` needed)

`stage_apps.stage(app_root, stage_root, sources, make=icons.make_icons)` takes
the generator as an argument, so CI on Linux passes a fake `make` that writes
`_png` files of the right sizes (the helper the file already has).

1. **Placeholders** (one test, both apps): stage with an empty `sources` folder;
   the staged file list equals the committed list (`git ls-files app/<app>`) and
   every file is byte-identical. Scenario: Deployed with the placeholders.
2. **Owner's icons** (one test, both apps): a fake 1024 px source per app in
   `tmp_path`; the fake `make` records its `(src, out_dir)` calls and the test
   asserts one per app with `src/<app>.png`, and derives its output from the
   source's bytes; staged icons are the fake outputs at their sizes, the other
   staged files are byte-identical, no staged file has the source's sha256; for
   the shop, `precache_problems(stage) == []`, staged
   `VERSION == content_version(stage)` and differs from the committed one.
   Scenario: Deployed with the owner's icons (both specs).
3. **Never tracked:** with `MANGA_APP_STAGE` unset, `stage_apps.app_stage()` is
   outside the repository root, and nothing under it is tracked (`git ls-files`
   on it is empty). Scenario: The owner's icons are never tracked.
4. **A bad private source stops the stage** (an assertion in test 2, not a new
   test): a 512 px fake source raises with the file's name.

Existing tests keep covering the manifest, head, precache and placeholder
scenarios unchanged. The real `sips` path is the existing generator, exercised
by `mise run icons`; the owner's first `deploy:sync` with art is the end-to-end
check (tasks 4.2).

## Risks / Trade-offs

- [A sync from a Mac without the owner's folder puts the placeholders back on
  euterpe] → the per-app line says which icons were shipped; there is one Mac.
- [The derived icons sit in the stage between syncs] → outside the repository
  (D5), test-pinned (D4.3); the sources themselves never enter it.
- [The default path names the owner's folder layout in a public repository] → it
  reveals a folder name only, nothing about the art; `MANGA_ICON_SOURCES`
  overrides it.

## Owner's answers (2026-12-19)

One approval for proposal, design and tasks (the light path).

1. **The default path is committed.** `~/projects/manga-db-private/icon-sources`
   is in `scripts/app/icons.py`, and `MANGA_ICON_SOURCES` overrides it. The
   committed placeholder images stay as the fallbacks.
2. **A sync without the owner's art ships the placeholders**, with a warning
   line for each app.
3. **The stage is left in place** between syncs. _Changed 2026-12-19 (review
   finding I1):_ it is kept outside the repository, at
   `~/projects/manga-db-private/app-stage/` (`MANGA_APP_STAGE` overrides), not
   in `.app-stage/` in the checkout (D5).
