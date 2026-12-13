# Access to Japanese publishing and retail sites from outside Japan

Status: draft

Last verified: 2026-12-11

Several Japanese publisher and retailer sites restrict access from IP addresses
outside Japan. Some state that the restriction is for security
(セキュリティ強化). Others refuse automated clients without saying where the
client is. This file records what was observed and when, so that the type of
each refusal is known before work on it starts.

Facts here go stale quickly. Re-probe before relying on a row, and put an "as
of" date on every update.

## How to classify a refusal

- **Country block:** the response says so, for example a CloudFront "configured
  to block access from your country" page, or 海外からのアクセス制限. Requests
  from a Japanese IP get through.
- **Automated-client filter:** the site serves a browser but refuses some
  scripted fetchers, or does so intermittently. Cloudflare's "Just a moment"
  challenge is one form. A Japanese IP may not help.
- **Outage:** for example a 503 with メンテナンスのお知らせ. Retry later.
- **Unclear:** a 403 with no explanation, or a page that doesn't match the
  request.

## Observations

Probed from a US residential IP with plain `curl` (no browser User-Agent). The
"agents' fetch" observations came from an AI research tool's web fetcher.

| Site                                                                                                                          | Path probed                           | Date       | Result                                                                                                     | Type                                    |
| ----------------------------------------------------------------------------------------------------------------------------- | ------------------------------------- | ---------- | ---------------------------------------------------------------------------------------------------------- | --------------------------------------- |
| s-manga.net (集英社)                                                                                                          | `/`, `/newcomics/`                    | 2026-12-04 | 403, CloudFront: "The Amazon CloudFront distribution is configured to block access from your country."     | Country block                           |
| `www.melonbooks.co.jp`                                                                                                        | `/`                                   | 2026-12-05 | 403, page titled 「海外からのアクセス制限につきまして」, citing 「セキュリティ強化のため」                 | Country block                           |
| `www.animate-onlineshop.jp`                                                                                                   | `/`                                   | 2026-12-05 | 403, 「アクセス制限のお知らせ / Access Restricted」, citing 「セキュリティ強化のため」                     | Country block                           |
| `www.kodansha.co.jp`                                                                                                          | `/book/products/…`, `/titles/…`       | 2026-12-05 | 403 to the agents' fetch, then 200 to `curl` the same day                                                  | Automated-client filter or intermittent |
| jpro2.jpo.or.jp                                                                                                               | `/documents/jpro_manual_20240311.pdf` | 2026-12-05 | 403; the body is an unrelated page (雑誌混雑カレンダー). The owner downloaded it in a browser the same day | Automated-client filter                 |
| `www.shueisha.co.jp`                                                                                                          | `/books/`                             | 2026-12-04 | 503 「メンテナンスのお知らせ」                                                                             | Outage                                  |
| `www.shueisha.co.jp`                                                                                                          | `/`                                   | 2026-12-04 | 200                                                                                                        | Reachable                               |
| `www.kadokawa.co.jp`, houbunsha.co.jp, `www.ichijinsha.co.jp`, `www.shogakukan.co.jp`, `www.hanmoto.com`, `www.cdjapan.co.jp` | `/`                                   | 2026-12-04 | 200                                                                                                        | Reachable (home pages only)             |
| ndlsearch.ndl.go.jp (API), api.openbd.jp                                                                                      | API endpoints                         | 2026-12-04 | 200                                                                                                        | Reachable                               |

### NDL Search (as of 2026-12-11)

`ndlsearch.ndl.go.jp` answers plain GETs from outside Japan, but it limits
concurrency. No NDL terms-of-use page was read for this entry, so no published
rate limit is recorded: the figures below are what the loaders were built
around.

| Interface            | Date       | Observation                                                                                                                                          |
| -------------------- | ---------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/api/opensearch`    | 2026-12-06 | First request HTTP 429 (同時アクセス数の上限), second timed out, third succeeded (`openspec/changes/archive/2026-12-08-airtable-loaders/design.md`). |
| `/api/opensearch`    | 2026-12-08 | An HTTP 429 answer's body captured as a test fixture (`tests/load/fixtures/ndl/README.md`, `too-many-requests-429.xml`).                             |
| `/api/sru` (by ISBN) | 2026-12-11 | One GET with User-Agent `manga-db-loader/0.1`: HTTP 200, one record.                                                                                 |

Both loaders (`load:isbn`, `load:authority`) share one client: one request at a
time, at least 2 s apart, that User-Agent, and on 429 or an error a backoff of
10 s, 30 s, then 90 s before giving up on that request. NDL trouble never
changes a loader's exit status. `load:authority` looks up every ISBN of each
person and caches replies for the run, so each ISBN costs one request, and
`--limit N` caps the number of people.

Back to the other sites in the table above: the owner also reports intermittent
refusals from other publishers, and browser access to Shueisha refused, as of
2026-12-04.

> **Unverified:** whether the Kodansha and JPRO refusals clear from a Japanese
> IP. Whether any of these sites also block well-known VPN ranges.
