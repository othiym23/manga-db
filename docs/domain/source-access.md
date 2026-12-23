# Access to Japanese publishing and retail sites from outside Japan

Status: draft

Last verified: 2026-12-22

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

| Site                                                                                                                                                                                          | Path probed                                               | Date       | Result                                                                                                                                                                                | Type                                    |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------- | ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------- |
| s-manga.net (集英社)                                                                                                                                                                          | `/`, `/newcomics/`                                        | 2026-12-04 | 403, CloudFront: "The Amazon CloudFront distribution is configured to block access from your country."                                                                                | Country block                           |
| `www.melonbooks.co.jp`                                                                                                                                                                        | `/`                                                       | 2026-12-05 | 403, page titled 「海外からのアクセス制限につきまして」, citing 「セキュリティ強化のため」                                                                                            | Country block                           |
| `www.animate-onlineshop.jp`                                                                                                                                                                   | `/`                                                       | 2026-12-05 | 403, 「アクセス制限のお知らせ / Access Restricted」, citing 「セキュリティ強化のため」                                                                                                | Country block                           |
| `www.kodansha.co.jp`                                                                                                                                                                          | `/book/products/…`, `/titles/…`                           | 2026-12-05 | 403 to the agents' fetch, then 200 to `curl` the same day                                                                                                                             | Automated-client filter or intermittent |
| jpro2.jpo.or.jp                                                                                                                                                                               | `/documents/jpro_manual_20240311.pdf`                     | 2026-12-05 | 403; the body is an unrelated page (雑誌混雑カレンダー). The owner downloaded it in a browser the same day                                                                            | Automated-client filter                 |
| `www.shueisha.co.jp`                                                                                                                                                                          | `/books/`                                                 | 2026-12-04 | 503 「メンテナンスのお知らせ」                                                                                                                                                        | Outage                                  |
| `www.shueisha.co.jp`                                                                                                                                                                          | `/`                                                       | 2026-12-04 | 200                                                                                                                                                                                   | Reachable                               |
| `www.kadokawa.co.jp`, houbunsha.co.jp, `www.ichijinsha.co.jp`, `www.shogakukan.co.jp`, `www.hanmoto.com`, `www.cdjapan.co.jp`                                                                 | `/`                                                       | 2026-12-04 | 200                                                                                                                                                                                   | Reachable (home pages only)             |
| `www.kadokawa.co.jp`                                                                                                                                                                          | `/`, `/product/comic/`                                    | 2026-12-22 | 403, CloudFront 「Request blocked.」 with no country named; `/` was 200 on 2026-12-04                                                                                                 | Unclear                                 |
| `www.j-magazine.or.jp` (日本雑誌協会)                                                                                                                                                         | `/`, `/user/printed2/index`                               | 2026-12-22 | No answer within 30-40 s over HTTP and HTTPS; the Wayback Machine copy was also unavailable                                                                                           | Unclear                                 |
| `www.ohzora.co.jp` (宙出版)                                                                                                                                                                   | `/`                                                       | 2026-12-22 | No answer within 25 s                                                                                                                                                                 | Unclear                                 |
| adnavi.shueisha.co.jp, adpocket.shogakukan.co.jp, `www.kodansha.co.jp/media`, `www.hakusensha.co.jp/ad_media/`, `www.akitashoten.co.jp`, houbunsha.co.jp, `www.shinshokan.com`, `www.cmoa.jp` | pages cited in `classification.md`                        | 2026-12-22 | 200                                                                                                                                                                                   | Reachable                               |
| api.mangaupdates.com (`/v1/publishers/publication`, `/v1/series/search`, `/v1/series/<id>`)                                                                                                   | API endpoints                                             | 2026-12-22 | 200 to about 125 requests, one at a time, 3 s apart; never throttled. An unknown publication name answers 200 with an empty list, not 404                                             | Reachable                               |
| `www.mangaupdates.com`                                                                                                                                                                        | `/publisher/<id>/<slug>`, `/publishers/publication?name=` | 2026-12-22 | 200; a large publisher's page is about 9.5 MB                                                                                                                                         | Reachable                               |
| ja.wikipedia.org (MediaWiki API, `action=query&prop=revisions`)                                                                                                                               | `/w/api.php`                                              | 2026-12-22 | 429 Too Many Requests after about 6 requests in a minute fetching up to 20 full articles each, with `Retry-After: 11`; went through after waiting, at 3 articles a request, 5 s apart | Rate limit                              |
| ndlsearch.ndl.go.jp (API), api.openbd.jp                                                                                                                                                      | API endpoints                                             | 2026-12-04 | 200                                                                                                                                                                                   | Reachable                               |

### NDL Search (as of 2026-12-13)

`ndlsearch.ndl.go.jp` answers plain GETs from outside Japan, but it limits
concurrency. NDL publishes no figure for the limit (see "NDL's own terms"
below), so the figures here are observations and the pacing the client was built
around.

| Interface                           | Date       | Observation                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| ----------------------------------- | ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/api/opensearch`                   | 2026-12-06 | First request HTTP 429 (同時アクセス数の上限), second timed out, third succeeded (`openspec/changes/archive/2026-12-08-airtable-loaders/design.md`).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `/api/opensearch`                   | 2026-12-08 | An HTTP 429 answer's body captured as a test fixture (`tests/load/fixtures/ndl/README.md`, `too-many-requests-429.xml`).                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `/api/sru` (by ISBN)                | 2026-12-11 | One GET with User-Agent `manga-db-loader/0.1`: HTTP 200, one record.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `/api/opensearch`                   | 2026-12-13 | HTTP 429 (同時アクセス数の上限) came at random with 3, 10 and 30 s between requests. Some replies took 43-53 s. After 60 s a retry always succeeded. The limit looks server-wide. No response headers have been recorded, so whether NDL sends `Retry-After` is unknown (design D6, `openspec/changes/discovery-workers/design.md`). `load:authority` averaged 20 s per ISBN under the old 2 s client.                                                                                                                                                                                                                                    |
| `/api/oaipmh`                       | 2026-12-13 | `ListSets` lists `jpro-book` (出版情報（紙書籍）) and `iss-ndl-opac-inprocess`. `ListRecords&metadataPrefix=dcndl&set=jpro-book&from=2026-12-11&until=2026-12-11` returned 200 records a page, `completeListSize="1140"`, 1.9 MB a page, in 4 s.                                                                                                                                                                                                                                                                                                                                                                                          |
| `/api/oaipmh`                       | 2026-12-13 | Live check (captures in `data/captures/2026-12-13/`). `Identify`: HTTP 200 in 0.4 s; granularity `YYYY-MM-DDThh:mm:ssZ` (seconds), `deletedRecord` `persistent`, `earliestDatestamp` 2022-10-01. Its `responseDate` read `17:04:43Z` when the HTTP `Date` header read `08:04:43 GMT`: NDL writes Japan time and labels it UTC (the harvest's one-day overlap covers the 9 h). A `ListRecords` sent 17 s after `Identify` got HTTP 429 in 0.2 s with **no `Retry-After` header** and an XML body (`<error><code>429</code>…同時アクセス数の上限…`), not an OAI-PMH envelope. The window 2026-12-12 (a Saturday) returned `noRecordsMatch`. |
| `/api/opensearch`                   | 2026-12-13 | Live check: `cnt=200` searches answered in 1.9 s (52 results) and 2.4 s (158 results), each in one page. NDL puts other-title information in the title (`天幕のジャードゥーガル : A Witch's Life in Mongol`), with the volume in its own field.                                                                                                                                                                                                                                                                                                                                                                                           |
| `/api/oaipmh`                       | 2026-12-13 | First worker run on euterpe, `--budget 20`, requests ≥ 30 s apart: 7 of 20 requests refused (six HTTP 429, one with no reply), none with `Retry-After`; each retry after the 60 s backoff went through. Three days of `jpro-book` harvested (0, 1,358 and 401 records). The worker's memory peaked at 99 MiB.                                                                                                                                                                                                                                                                                                                             |
| JPRO via OAI-PMH (`dcterms:issued`) | 2026-12-13 | For 3 of 3 forthcoming volumes checked by the owner (9784065460795, 9784088433493, 9784065455470), `issued` matched Amazon's on-sale date: it is the 発売日.                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| `/api/oaipmh` + `/api/opensearch`   | 2026-12-14 | First scheduled worker run (03:30 JST): 77 min, budget 90 used up, 12 refusals (429 or no reply, none with `Retry-After`), one search abandoned after its retries; 24 volumes created, 57 series checked. Nothing is logged until the run ends (#82).                                                                                                                                                                                                                                                                                                                                                                                     |
| `/thumbnail/<ISBN>.jpg`             | 2026-12-13 | HTTP 403, twice. No cover source from NDL.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |

Both loaders (`load:isbn`, `load:authority`) and the discovery worker share one
client (`scripts/load/ndl.py`). Since the discovery-workers change (design D6)
it makes requests one at a time, at least 30 s after the previous one ended. On
429, a timeout or a 5xx it waits 60, 120, then 240 s, and a longer `Retry-After`
wins. It gives up on a request after 3 retries and stops after 5 failed requests
in a row. The timeout is 60 s. The User-Agent is
`manga-db/0.2 (+https://github.com/othiym23/manga-db)`. NDL trouble never
changes a loader's exit status. `load:authority` looks up every ISBN of each
person and caches replies for the run, so each ISBN costs one request, and
`--limit N` caps the number of people looked up (people skipped for a lookup in
the last 30 days that didn't fail, with no new ISBN, don't count); `--all`
ignores that history.

### Amazon's cover image host (as of 2026-12-20)

`images-na.ssl-images-amazon.com` serves a cover by ISBN-10 with no sign-in, no
redirect and no country block. The shop and the triage page ask it from the
browser (`app/shop/cover.js`, change `pwa-amazon-covers`). The owner checked it
with `curl` on 2026-12-20, sending `Origin: https://shop.invalid`.

| Address (`https://images-na.ssl-images-amazon.com/images/P/…`) | Date       | Result                                                                                                                                   | Type      |
| -------------------------------------------------------------- | ---------- | ---------------------------------------------------------------------------------------------------------------------------------------- | --------- |
| `4088725093.09.LZZZZZZZ.jpg` (a book it has)                   | 2026-12-20 | 200, `image/jpeg`, 61608 bytes, 299 × 475 px, `cache-control: max-age=86400,public`, `access-control-allow-origin: *`, no `vary`         | Reachable |
| `4825101210.09.LZZZZZZZ.jpg` (a book it lacks)                 | 2026-12-20 | 200, `image/gif`, 43 bytes, 1 × 1 px (the placeholder), `cache-control: max-age=300,public`, `access-control-allow-origin: *`, no `vary` | Reachable |
| `4999999994.09.LZZZZZZZ.jpg` (a made-up ISBN-10)               | 2026-12-20 | The same 43-byte GIF                                                                                                                     | Reachable |

Both replies carry `access-control-allow-origin: *`, so the page can read the
pixels (`createImageBitmap`) and keep them in IndexedDB; the change took design
3A, not the Cache API fallback 3B. A missing image is a 200 with a 1 × 1 pixel
image, never a 404, so the app tells it from a cover by its size. The host has
no published terms or rate limit that Claude has read; the app asks once per
ISBN per 24 hours for an image it lacks (the placeholder), and again after an
hour for one whose download failed. A run stops its Amazon downloads after 5
failures in a row. A real cover is never committed (the repository is public):
the test fixtures are synthetic.

### NDL's own terms (read 2026-12-13)

- **robots.txt.** `ndlsearch.ndl.go.jp/robots.txt` has `Disallow:     /api` for
  all user agents. It addresses crawlers; the API's own terms govern API
  clients. There is no `llms.txt` and no `security.txt`.
- **API terms** (ヘルプ 17, <https://ndlsearch.ndl.go.jp/help/api>). Use that
  earns no revenue needs no application. For commercial use, an application is
  needed unless the data provider allows it in advance. The data-provider table
  (<https://ndlsearch.ndl.go.jp/help/api/provider>) marks JPRO's records ○ (no
  application) for non-commercial use and △ (application needed) for commercial
  use. Concurrent requests are capped, with no published figure, and NDL may
  block a server that keeps sending heavy traffic. People who access the API
  continuously are asked to tell NDL their contact details and use through the
  API application form (NDLサーチAPI利用申請フォーム), whether or not an
  application is needed. Sites and apps that use the API must say so, and give
  providers' credits where a provider requires it. The README carries the credit
  line.
- **API application sent (2026-12-14).** The owner sent the API application
  (NDLサーチAPI利用申請フォーム) on 2026-12-14: individual, non-commercial, free
  use, for the APIs SRU, OpenSearch and OAI-PMH, and the databases
  国立国会図書館蔵書 (`iss-ndl-opac`) and JPRO 近刊情報 (`jpro-book`). NDL
  acknowledged it the same day and will reply by email. The reply is pending
  (#72).

### Publisher sites (as of 2026-12-12)

- **Akita Shoten.** The publisher has a new site that renders client-side, so
  the page HTML has no volume list. Old `/series/N` locators stored for Akita
  series are dead. Discovery does not read publisher pages (design, Approaches).
- Of the large publishers probed on 2026-12-12, only Shogakukan's series pages
  carried ISBNs in the HTML. Kadokawa, Ichijinsha and Kodansha need JSON or a
  second page.

Back to the other sites in the table above: the owner also reports intermittent
refusals from other publishers, and browser access to Shueisha refused, as of
2026-12-04.

> **Unverified:** whether the Kodansha and JPRO refusals clear from a Japanese
> IP. Whether any of these sites also block well-known VPN ranges.

## Cover images read by a browser page (CORS)

A page can always _show_ a cover from another host. To _read_ its bytes (to
store them unchanged), the host must send `Access-Control-Allow-Origin`. The
owner checked from a browser page on 2026-12-22:

| Image host                     | Readable by a page | Notes                               |
| ------------------------------ | ------------------ | ----------------------------------- |
| `m.media-amazon.com`           | Yes                | JPEG, with or without the size code |
| `dvs-cover.kodansha.co.jp`     | No                 | Shown, but not readable             |
| `static-data.ichijinsha.co.jp` | No                 | Shown, but not readable             |
| `data.ichijinsha.co.jp`        | No                 | Small images; see below             |
| `cdn.kdkw.jp` (Kadokawa)       | No                 | See below                           |

The 表紙 page (change cover-attach, design D3) fetches in the browser first and
falls back to the server's fetcher for hosts like these.

At cover-attach's Gate 4 (2026-12-23), euterpe's fetcher fetched both of the
blocked hosts the owner tried:

- `data.ichijinsha.co.jp`: a 144 KB JPEG, a Whisper Me a Love Song cover. It was
  too small to keep: Ichijinsha's covers are small, and the page warned.
- `cdn.kdkw.jp`, Kadokawa's cover CDN: a 138 KB WebP, a Comic Cune cover, which
  was saved. This CDN answered euterpe, although `www.kadokawa.co.jp` had
  refused it on 2026-12-22.
