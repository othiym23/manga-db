# Proposal: cover-attach

Change issue: #443. **Full path** (docs/workflow.md): it adds a desktop page, a
table, and a new service on euterpe, so the design and the plan get their own
gates. This file and the spec deltas are for Gate 1.

## Why

The owner wants the database "as complete as possible", and this page is "the
start of bringing over the desktop editing and viewing experience" (owner,
2026-12-22). Many volumes have no stored cover (書影). The shop shows Amazon's
stand-in for them online, and nothing offline, so the cover fill from
triage-layout can't save them either.

In Airtable, the owner attaches a cover by pasting an image's URL. Most covers
come from Amazon. Some come from the publisher's site, when its image is larger
or better: for example, without an obi hiding the design. The owner doesn't use
drag-and-drop uploads, because "most of these images are already lossy". An
image that goes through the clipboard may be re-encoded, say from JPEG to PNG
and back.

A throwaway test in the owner's browser (2026-12-22) showed the limit any page
meets:

- Amazon's image host lets a page read an image's bytes (`m.media-amazon.com`:
  JPEG, 764×1200, with or without the size code).
- Kodansha (`dvs-cover.kodansha.co.jp`) and Ichijinsha
  (`static-data.ichijinsha.co.jp`) don't. The browser shows their images, but a
  page can't read them.

So a publisher's original bytes can only come from a fetch outside the browser.
The owner chose a queue in the database for it (2026-12-22).

## What Changes

- **A desktop page, 表紙 (`/desk/covers`),** behind the same sign-in and second
  factor as the shop. It lists every 体現形 with no main 書影 whose copies are
  owned, wanted, queued or digital-only (that last added at Gate 2). Each row
  shows:
  - the title and 巻次, 出版社 › シリーズ, the ISBN and the copy's status;
  - whether it shows nothing or Amazon's stand-in today;
  - links to the volume's Amazon page and publisher page: the stored
    `amazon_url` and `publisher_url` when it has them, otherwise Amazon's search
    by ISBN and the 出版社's site. The list can be narrowed to owned, wanted,
    queued or digital-only.
- **Attach by URL.** The owner pastes an image's URL on a row, or drops an image
  dragged from another tab, and the page takes its URL from the drag, never the
  picture.
  1. The browser fetches the URL itself when the host allows it.
  2. Otherwise, the page queues the URL in the database. A fetcher on euterpe
     takes it within seconds and returns the bytes through the same row.
- **The original bytes, always.** The stored file is byte for byte what the site
  served. It is never drawn, resized or re-encoded on the way. A pasted
  clipboard image is not accepted, since it may already be re-encoded.
- **A check before saving.** The page shows the image with its format, file size
  and pixel size, and warns when the long edge is under 1,000 px. For an Amazon
  URL with a size code (`._SL500_` and the like), it also fetches the URL
  without the code, and offers whichever is larger by real pixel size, never by
  the URL alone.
- **Saving.** The page uploads the bytes to the `cover_image` bucket under the
  owner's own session, and records a 書影 marked main. The cover then shows
  everywhere a stored cover shows: the shop's cards, the scan results, 新刊, and
  the next cover fill. A row leaves the list once its volume has a main cover.
- **A replaced stand-in.** A volume that shows Amazon's stand-in can be given
  its own cover the same way.
- **Data:**
  - a fetch-request table: the owner inserts a URL for a 体現形, and the fetcher
    fills in the bytes, MIME type and size, or a reason it refused;
  - a view listing the volumes with no main cover, with their status, stand-in
    state and links.
- **A fetcher service** in the compose stack. It holds only a database role with
  access to the request table: no Storage key, no published port, no new secret.
  It fetches only http(s) URLs to public addresses, only image types (JPEG, PNG,
  WebP), and only under a size cap.

## Non-goals

- Saved sort-and-filter views over all volumes, like Airtable's. That is the
  owner's next desktop request, after the trip and after Claude Design.
- Editing any other field on the desktop page.
- Covers for 同人誌 (#311) and magazines.
- Cropping, rotating or otherwise editing an image.
- Fetching covers on a schedule or in bulk without the owner. Every fetch is one
  URL the owner pasted.
- Uploading a file from disk. It is cheap to add later, but no one has asked for
  it.
- Changing the shop's phone views: they already show a stored cover.

## Capabilities

### New Capabilities

- `client/desk-covers`: the desktop 表紙 page, the list of volumes with no
  cover, attaching by URL, the check before saving, and the fetch queue's
  observable behaviour.

### Modified Capabilities

- `platform/deployment`: the desktop page is served on the tailnet like the
  shop, and the fetcher runs in the compose stack with only its database role.

## Impact

- **Schema:** one migration, with the request table, its RLS (owner with aal2
  inserts and reads; the fetcher's role claims and fills), the view and their
  comments. pgTAP and `manga.sql`.
- **App:**
  - a new `app/desk/`, reusing the shop's sign-in and Supabase client modules;
  - `deploy:stage-apps` and `deploy:sync` stage it;
  - `deploy/tailscale/serve.json` gains a `/desk/` handler.
- **Service:** a small Python service (`scripts/fetch/`, its own compose
  service, like the worker), listening for new requests. It makes requests only
  to URLs the owner pasted.
- **Tests:** pytest for the fetcher's guards, against a local test server and
  never a real site; the stack suite drives the page end to end with a local
  image host.
- **Deploy:** the owner runs migrate and sync, then builds and starts the new
  service (deploy/README.md gains the step).
- **Risk: geoblocking.** Some Japanese publisher sites refuse non-Japanese
  addresses (docs/domain/source-access.md). euterpe is in the US, so a fetch the
  owner's browser can see from Japan may be refused from euterpe. The page then
  shows the refusal; the owner can still use another source.

## Relies on

- **ADR-003 §2:** only the owner with a second factor reaches the data and
  Storage.
- **ADR-005:** migrations are the schema's source of truth, and `manga.sql` is
  generated.
- **docs/domain/source-access.md:** which sites geoblock.
- **docs/domain/glossary.md:** 書影, 体現形, 個別資料, 出版社. The change
  introduces no new Japanese identifiers.
