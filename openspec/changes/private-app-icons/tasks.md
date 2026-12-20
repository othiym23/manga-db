# Tasks: private-app-icons

Light path: no `plan.md`; each task names its design decision. About 2 hours in
all. TDD: each group's tests are written first and seen to fail.

## 1. Generator and source folder (design D1, D2; ~0.4 h)

- [x] 1.1 Refactor `scripts/app/icons.py`: move the per-app `sips` steps into
      `make_icons(src, out_dir)` and add `private_sources()`
      (`$MANGA_ICON_SOURCES`, else `~/projects/manga-db-private/icon-sources`).
      `main` keeps its behaviour. Verify: existing `tests/app/test_app_theme.py`
      passes; `mise run icons` on the placeholders leaves `jj diff` empty
      (`sips` is deterministic); a test with `MANGA_ICON_SOURCES` set to
      `tmp_path` checks `private_sources()` reads it.

## 2. Staging (design D2, D3, D4; ~0.8 h)

- [x] 2.1 Write the D4 tests 1, 2 and 4 in `tests/app/test_app_theme.py` (fake
      `make`, fake sources from `_png`); run them and see them fail on the
      missing `stage_apps`.
- [x] 2.2 Write `scripts/deploy/stage_apps.py` (`stage(...)` and a `main` that
      stages both apps from `app/` into `.app-stage/` with `private_sources()`
      and prints one line per app). Verify: the 2.1 tests pass.

## 3. Wire into `deploy:sync` (design D2; ~0.3 h)

- [x] 3.1 Write D4 test 3 (`git check-ignore`, `git ls-files .app-stage`); see
      it fail; add `.app-stage/` to `.gitignore`; see it pass.
- [x] 3.2 `mise.toml`: task `deploy:stage-apps`
      (`uv run --locked python scripts/deploy/stage_apps.py`), added to
      `deploy:sync`'s `depends`; its rsync names `.app-stage/triage` and
      `.app-stage/shop` instead of `app/triage` and `app/shop`; update its
      description. Verify: `mise run deploy:stage-apps` with
      `MANGA_ICON_SOURCES` pointed at an empty folder makes `.app-stage/` equal
      to the committed apps (`diff -r`, minus `config.js`), and `jj status`
      shows nothing under `.app-stage/`. No sync to euterpe in this task.

## 4. Docs and the first real deploy (~0.5 h)

- [x] 4.1 Update `deploy/README.md` steps 13 and 15 (`deploy:sync` copies the
      staged apps; where the owner's art lives; the per-app line; re-add the
      Home Screen shortcuts once after the first deploy with art), the
      `icons.py` docstring (committed icons are placeholders), and `CLAUDE.md`'s
      file structure (`.app-stage/`, never committed). Verify:
      `mise run format`, `mise run check`.
- [ ] 4.2 After merge, the owner runs `mise run deploy:sync` with their art in
      place. Verify: the output says "owner's icons" for both apps, and the
      shop's `sw.js` on euterpe has a `VERSION` different from `main`'s (read
      with
      `ssh ogd@euterpe grep VERSION /volume1/docker/manga-megami/shop/sw.js`, no
      root needed).
