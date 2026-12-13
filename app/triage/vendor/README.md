# Vendored files

`supabase.js` is the unmodified UMD build of `@supabase/supabase-js`, loaded as
a classic script so that it defines `window.supabase` (design D2). There is no
build step: replace the file only by downloading a new release, and update this
table in the same commit. `tests/app/test_triage_vendor.py` checks the sha256.

| Field   | Value                                                                        |
| ------- | ---------------------------------------------------------------------------- |
| Package | `@supabase/supabase-js`                                                      |
| Version | 2.120.0                                                                      |
| Source  | <https://registry.npmjs.org/@supabase/supabase-js/-/supabase-js-2.120.0.tgz> |
| File    | `package/dist/umd/supabase.js` in that tarball                               |
| License | MIT (Copyright (c) 2020 Supabase)                                            |
| sha256  | `41d8bb734a812c41b876a55beb410fe817b5f3910effa2c0cae5199efdd1e474`           |

The tarball matched the registry's integrity value
(`sha512-OYTEJXaNElU3rx1lyIIsaA2kiGGN0yKDCWRhoYfL528hHyHAjiHaQw8Hulte+xRTaUkYLOCs2USyaGiL9xgRlA==`)
when it was downloaded on 2026-12-13.
