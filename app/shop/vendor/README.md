# Vendored files

The shopping app has no build step and no npm (design D8): each file here is an
unmodified release file, replaced only by downloading a new release, with its
row below updated in the same commit. `tests/app/test_shop_files.py` checks
every file's sha256 against this table, and that every file has a row.

| File          | Package                 | Version | Source                                                                                                         | sha256                                                             |
| ------------- | ----------------------- | ------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| `supabase.js` | `@supabase/supabase-js` | 2.120.0 | `package/dist/umd/supabase.js` in <https://registry.npmjs.org/@supabase/supabase-js/-/supabase-js-2.120.0.tgz> | `41d8bb734a812c41b876a55beb410fe817b5f3910effa2c0cae5199efdd1e474` |

`supabase.js` is a copy of `app/triage/vendor/supabase.js` (the same pinned
file; its provenance and the tarball's registry integrity value are in
`app/triage/vendor/README.md`). It is the UMD build, loaded as a classic script
so that it defines `window.supabase`. Licence: MIT (Copyright (c) 2020
Supabase).
