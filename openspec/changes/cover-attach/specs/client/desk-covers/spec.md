# Spec Delta: client/desk-covers

## Purpose

A desktop page where the owner attaches covers (書影) to volumes that have none,
by pasting an image's URL, and the original image bytes are stored unchanged.

## ADDED Requirements

### Requirement: The page lists volumes with no cover

The 表紙 page SHALL list every 体現形 that has no main 書影 and has a copy that
is owned, wanted, queued or digital-only. Each row SHALL show the title
and 巻次, the 出版社
and シリーズ, the ISBN, the copy's status, and whether the volume shows Amazon's
stand-in or nothing. The owner SHALL be able to narrow the list to owned,
wanted, queued or digital-only. The page SHALL show nothing until the owner has
signed in with a second factor.

#### Scenario: A volume with no cover is listed

- **WHEN** a 体現形 with a `want` copy has no main 書影
- **THEN** the page lists it, with its status 「欲しい」

#### Scenario: A volume with a cover is not listed

- **WHEN** a 体現形 with an owned copy has a main 書影
- **THEN** the page does not list it

#### Scenario: Narrowed to queued

- **WHEN** the owner narrows the list to queued
- **THEN** only volumes with a `queued` copy are listed

#### Scenario: Not signed in

- **WHEN** the page is opened without a session at the second factor
- **THEN** it shows the sign-in and lists nothing

### Requirement: Each row links to where covers are found

Each row SHALL link to the volume's Amazon page and publisher page: its stored
`amazon_url` and `publisher_url` when it has them, and otherwise Amazon's search
for its ISBN and its 出版社's site. A link SHALL open in a new tab.

#### Scenario: Stored links

- **WHEN** a listed 体現形 has an `amazon_url` and a `publisher_url`
- **THEN** its row links to both

#### Scenario: No stored Amazon link

- **WHEN** a listed 体現形 has an ISBN and no `amazon_url`
- **THEN** its Amazon link searches Amazon for the ISBN

### Requirement: A cover is attached from a URL with its bytes unchanged

When the owner pastes an image URL on a row, or drops an image dragged from
another tab, the page SHALL fetch that URL's image and SHALL store exactly the
bytes the site served, never a drawn, resized or re-encoded copy. A dropped
image SHALL be taken by its URL. A pasted clipboard image, with no URL, SHALL be
refused with a message saying to copy the image's address instead.

#### Scenario: Stored byte for byte

- **WHEN** the owner attaches a JPEG from a URL and saves it
- **THEN** the stored object's sha256 equals the sha256 of the bytes the URL
  served

#### Scenario: Dropped from another tab

- **WHEN** the owner drops an image dragged from another page onto a row
- **THEN** the page fetches the image's URL, as if it had been pasted

#### Scenario: Clipboard image refused

- **WHEN** the owner pastes an image with no URL onto a row
- **THEN** the page stores nothing and says to copy the image's address

### Requirement: A host that blocks the browser is fetched by the queue

When the browser may not read a URL's image, the page SHALL queue the URL, and
the fetcher SHALL fetch it and return the bytes through the queue. The fetcher
SHALL fetch only http and https URLs to public addresses, only JPEG, PNG and
WebP images (judged by their bytes), and only up to a size cap. It SHALL record
a reason for any URL it refuses, and the page SHALL show that reason. Only the
owner with a second factor SHALL be able to queue a URL or read a result.

#### Scenario: A blocked host is fetched by the queue

- **WHEN** the owner pastes the URL of an image whose host sends no CORS header
- **THEN** the page shows the image, fetched through the queue, within seconds

#### Scenario: A private address is refused

- **WHEN** a queued URL's host resolves to a loopback or private address
- **THEN** the fetcher fetches nothing, and the page shows the refusal

#### Scenario: Not an image

- **WHEN** a queued URL serves an HTML page
- **THEN** the fetcher refuses it as not an image, and the page shows that

#### Scenario: Too large

- **WHEN** a queued URL serves more than the size cap
- **THEN** the fetcher stops reading and refuses it as too large

#### Scenario: Another role can't queue

- **WHEN** a session without the second factor inserts a fetch request
- **THEN** the database refuses it

### Requirement: The image is checked before it is saved

Before saving, the page SHALL show the image with its format, file size and
pixel size, and SHALL warn when its long edge is under 1,000 px. For an Amazon
image URL with a size code, the page SHALL also fetch the URL without the code,
and SHALL offer whichever image is larger by its decoded pixel size. Nothing
SHALL be stored until the owner saves.

#### Scenario: Small image warned

- **WHEN** the fetched image is 300×450
- **THEN** the page shows its size with a warning, and still lets the owner save
  it

#### Scenario: Amazon size code

- **WHEN** the owner pastes an Amazon image URL ending in `._SL500_.jpg`, and
  the URL without the code serves a larger image
- **THEN** the page offers the larger image and says it dropped the size code

#### Scenario: Same size without the code

- **WHEN** the URL without the size code serves an image of the same pixel size
- **THEN** the page offers the pasted URL's image

### Requirement: A saved cover is the volume's main cover

Saving SHALL store the image in the cover bucket and record it as the 体現形's
main 書影, and SHALL leave any earlier 書影 of the volume in place but not main.
The row SHALL then leave the list. The cover SHALL show wherever a stored cover
shows, from the next sync.

#### Scenario: Saved and listed no more

- **WHEN** the owner saves a fetched image on a row
- **THEN** the 体現形 has a main 書影 with that image, and the row leaves the
  list

#### Scenario: Shown in the shop

- **WHEN** the shop syncs after a cover was saved for a wanted volume
- **THEN** that volume's card shows the stored cover, not Amazon's stand-in
