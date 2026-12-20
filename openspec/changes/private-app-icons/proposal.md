# Proposal: private-app-icons

Issue: see #272 (owner-supplied app icons). Builds on `pwa-theme-and-icons`
(#317), whose icon requirements this change modifies.

**Merges after #321.** The two requirements modified here were added by
`pwa-theme-and-icons`; its archive PR #321 (branch
`archive-pwa-theme-and-icons`) moves them into `openspec/specs/client/`. Until
#321 merges, `main`'s specs don't have them, so this change's MODIFIED deltas
are written against the text in #321, and this change's PRs merge after it.

Light path (owner, 2026-12-19): one approval covers this proposal, the design
(`design.md`) and the tasks (`tasks.md`). There is no `plan.md`.

## Why

The owner's icon art is cover art they use privately, and it is copyrighted. The
repository is public, so neither the art nor any icon made from it may ever be
committed. Today `pwa-theme-and-icons` D8 expects the owner's PNGs to replace
the committed placeholders in `app/icon-sources/` and be committed. That can't
happen, so the apps still ship the placeholder rings.

## What Changes

- **The committed icons stay placeholders.**
  `app/icon-sources/{shop,triage}.png`, the generated
  `app/{shop,triage}/icon-*.png`, `sources.json` and its check, and
  `mise run icons` are unchanged. They remain the public defaults that CI, the
  local stack and any fork see.
- **The owner's sources stay outside the repository,** in the folder the owner
  already uses (`~/projects/manga-db-private/icon-sources/`, overridable with
  `MANGA_ICON_SOURCES`). Nothing in the repository reads them except the deploy
  step.
- **`deploy:sync` ships a staged copy of each app.** It copies `app/shop/` and
  `app/triage/` into a stage folder outside the repository
  (`~/projects/manga-db-private/app-stage/`, `MANGA_APP_STAGE`) and, when the
  owner's source for an app exists, generates that app's four icons from it over
  the placeholders, under the same names. It always writes the staged shop's
  `sw.js` `VERSION` from the staged files, so installed shop apps take the new
  icons on their next load. With no private source, the staged files are the
  committed files, byte for byte. rsync sends the staged copies instead of
  `app/shop` and `app/triage`.
- **The spec's "committed" icons become placeholders;** the deployed icons are
  the owner's when their sources are on the Mac, and are never committed.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `client/shopping-pwa`: "Installed with the owner's icon": committed icons are
  placeholders; deployed icons are generated from the owner's uncommitted
  sources when present, and the deployed `VERSION` follows them.
- `client/triage-page`: "The page is installable with the owner's icon": the
  same split, without a service worker.

## Non-goals

- Changing the icon sizes, names, maskable padding or manifests (D6, D7 of
  `pwa-theme-and-icons` stand).
- Keeping the owner's art, or the icons made from it, anywhere in the
  repository, even gitignored: the derived icons pass through the stage folder
  outside it.
- Refreshing an icon already on an iPhone or iPad Home Screen. iOS keeps the
  icon from install time; the owner re-adds the shortcut once after the first
  deploy with their art (#272's note).
- Image tools on euterpe or in CI: generation stays on the Mac with `sips`.

## ADRs and docs

- ADR-003 (deployment on euterpe, files copied from the Mac): relied on; the
  copy now comes from a staged folder.
- `openspec/changes/pwa-theme-and-icons/design.md` D6–D8: D8's "the owner's PNGs
  replace the placeholders and are committed" is superseded.
- `deploy/README.md` steps 13 and 15 (`deploy:sync` copies the apps): updated.
- No `docs/domain/` file and no Japanese identifiers.

## Impact

- `scripts/app/icons.py`: the generator becomes a function that writes one app's
  icons from a source into a given folder; `mise run icons` calls it as before.
- New `scripts/deploy/stage_apps.py` and task `deploy:stage-apps`, run by
  `deploy:sync`; `deploy:sync`'s rsync sends the stage's `triage` and `shop`
  folders.
- Tests: `tests/app/test_app_theme.py`.
- Docs: `deploy/README.md`, `CLAUDE.md` (file structure), the docstring of
  `icons.py`.
