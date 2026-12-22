# Vendored files

The shopping app has no build step and no npm (design D8): each file here is an
unmodified release file, replaced only by downloading a new release, with its
row below updated in the same commit. `tests/app/test_shop_files.py` checks
every file's sha256 against this table, and that every file has a row.

| File                       | Package                 | Version | Source                                                                                                         | sha256                                                             |
| -------------------------- | ----------------------- | ------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| `supabase.js`              | `@supabase/supabase-js` | 2.120.0 | `package/dist/umd/supabase.js` in <https://registry.npmjs.org/@supabase/supabase-js/-/supabase-js-2.120.0.tgz> | `41d8bb734a812c41b876a55beb410fe817b5f3910effa2c0cae5199efdd1e474` |
| `barcode-detector.iife.js` | `barcode-detector`      | 3.2.6   | `package/dist/iife/ponyfill.js` in <https://registry.npmjs.org/barcode-detector/-/barcode-detector-3.2.6.tgz>  | `3e3327b858c1c3b457bb30c9c8b6c927647d34dc9f15ebbf36a749f3995b296c` |
| `zxing_reader.wasm`        | `zxing-wasm`            | 3.1.9   | `package/dist/reader/zxing_reader.wasm` in <https://registry.npmjs.org/zxing-wasm/-/zxing-wasm-3.1.9.tgz>      | `98354cd653ca45dd875673c34ab4b0e995672f3eda758d6ab79a1ed8b77811f1` |

`supabase.js` is the package's UMD build, loaded as a classic script so that it
defines `window.supabase`. It was first vendored for the triage page on
2026-12-13 and is the same pinned file. That tarball matched the registry's
integrity value when it was downloaded on 2026-12-13:

- supabase-js 2.120.0:
  `sha512-OYTEJXaNElU3rx1lyIIsaA2kiGGN0yKDCWRhoYfL528hHyHAjiHaQw8Hulte+xRTaUkYLOCs2USyaGiL9xgRlA==`

Licence: MIT (Copyright (c) 2020 Supabase).

`barcode-detector.iife.js` is the package's IIFE ponyfill, renamed: loaded as a
classic script, it defines `window.BarcodeDetectionAPI` and leaves any native
`BarcodeDetector` alone (design D11). Its loader would fetch the wasm from
jsDelivr; `scan.js` points it at `zxing_reader.wasm` here instead, through
`prepareZXingModule({overrides: {locateFile}})`. barcode-detector 3.2.6 depends
on zxing-wasm 3.1.9 exactly, and the wasm must be the one its loader was built
against: zxing-wasm 3.1.9 publishes the reader wasm's sha256 as
`ZXING_WASM_SHA256`, which the IIFE carries, and
`tests/app/test_shop_files.py::test_wasm_matches_zxing_sha256` checks both.

| Constant            | Value                                                              |
| ------------------- | ------------------------------------------------------------------ |
| `ZXING_WASM_SHA256` | `98354cd653ca45dd875673c34ab4b0e995672f3eda758d6ab79a1ed8b77811f1` |

Both tarballs matched the registry's integrity values when they were downloaded
on 2026-12-14:

- barcode-detector 3.2.6:
  `sha512-9/lH3DS7WqoNWZS7QTHMr5k2bzOPL2obDfP8aB1nBtrBTJ8O60iRkt1HUdJq3EuGR2HRf7W0wqwma3qPj4eDPQ==`
- zxing-wasm 3.1.9:
  `sha512-JcAPYEebzxAg739eg3d3x9CQEFFDL/kjeFExjAT976w2ULqdOz5spxSZhi+QC/Ge8vF6Q8jGHhNsjGtoNSeu/Q==`

Licence of both: MIT (Copyright (c) 2023 Ze-Zheng Wu).

`zxing_reader.wasm` is compiled from zxing-cpp
(<https://github.com/zxing-cpp/zxing-cpp>), which zxing-wasm 3.1.9 pins at
commit `16f1d281f280700abb73ea14b16f6af197a98a09`. Licence: Apache-2.0;
zxing-cpp ships no NOTICE file. zint, which zxing-cpp can build in for writing
barcodes, is not in the reader build. Both licence texts are in `licenses/` at
the repository root, and `NOTICE` credits each package.
