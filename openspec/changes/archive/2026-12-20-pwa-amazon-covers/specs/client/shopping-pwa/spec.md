# Spec Delta: client/shopping-pwa

Each MODIFIED block carries the text of
`openspec/specs/client/shopping-pwa/spec.md` as of 2026-12-20 (after
`shop-adds-polish` archived), with this change's edits.

## MODIFIED Requirements

### Requirement: Cards show every value in full

Each card for a 体現形 copy SHALL show the 著作 title, 巻次, 版表示, 出版社,
シリーズ (as レーベル) and the ISBN when it has one; each card for a 同人誌 copy
SHALL show its title, サークル and event. No value SHALL be truncated or elided
at any screen width; the ISBN MAY be hyphenated. When the 体現形 has a main
書影, the card SHALL show it small on the left; when it has none, the card SHALL
show Amazon's image in its place where there is one (requirement "A stand-in
cover from Amazon"). When it has an effective mark (結合商標), the card SHALL
show it small on the right. Tapping either image SHALL show it full size. A
missing image SHALL leave its place empty, with no placeholder.

#### Scenario: ISBN whole on a narrow screen

- **WHEN** a card with a long title is shown 320 CSS pixels wide
- **THEN** the card's text contains all 13 digits of the ISBN, and no element on
  it is clipped or ends in an ellipsis

#### Scenario: Cover and mark

- **WHEN** a copy's 体現形 has a main 書影 and its シリーズ has a mark
- **THEN** the card shows the cover on its left and the mark on its right, and
  tapping the cover shows it full size

#### Scenario: No cover

- **WHEN** a copy's 体現形 has no 書影, and Amazon has no image for its ISBN
- **THEN** the card shows no image or placeholder on its left

### Requirement: An add's cover, when shown, is never stored

The app MAY show a cover image on an add's card. If it does, the image SHALL be
loaded only while the app is online, straight from its source by the add's ISBN,
and SHALL NOT be stored by the app on the add's account: neither precached nor
saved on the device because the add has that ISBN. An image the app has saved
for a listed copy with the same ISBN (requirement "Amazon images are kept for
offline use") MAY answer the add's request. No cover image from this source
SHALL be written to the catalogue (a 書影 row or the `cover_image` bucket). The
card SHALL keep the same layout whether or not the image loads, and SHALL show
no image when it fails or is a placeholder.

#### Scenario: No cover offline

- **WHEN** an add with an ISBN is listed while the app is offline
- **THEN** no image request is made, and the card has no image

#### Scenario: A placeholder is no cover

- **WHEN** the cover source answers an add's ISBN with a 1 × 1 placeholder
- **THEN** the card shows no image, and its height is the same as with a cover

#### Scenario: An add's cover is not saved

- **WHEN** an add whose ISBN no listed copy has shows its cover online, and the
  app then saves its images
- **THEN** the device holds no image for that ISBN

## ADDED Requirements

### Requirement: A stand-in cover from Amazon

For a 体現形 copy with no stored main 書影 whose ISBN begins `978`, the app
SHALL load Amazon's cover image addressed by the ISBN's ISBN-10, sending no
Referer, and SHALL NOT request any other Amazon resource. An image whose natural
width and height are both at or below the placeholder's size SHALL count as no
image. The card SHALL mark a shown Amazon image as Amazon's. The app SHALL make
no Amazon request for a 体現形 with a stored main 書影, nor for an ISBN that
begins `979`, nor for a copy with no ISBN.

#### Scenario: Amazon image shown

- **WHEN** a listed copy's 体現形 has no 書影, its ISBN is 9784065460795, and
  Amazon's address for ISBN-10 4065460794 answers with a cover image
- **THEN** the card shows that image on its left, marked as Amazon's

#### Scenario: Placeholder counts as none

- **WHEN** Amazon's address for a copy's ISBN-10 answers with a 1×1 image
- **THEN** the card shows no image or placeholder on its left

#### Scenario: A stored cover wins

- **WHEN** a copy's 体現形 has a main 書影
- **THEN** the card shows the stored cover, and the app makes no request to
  Amazon for it

#### Scenario: No ISBN-10, no request

- **WHEN** a copy's ISBN begins `979`
- **THEN** the app makes no request to Amazon for it, and the card shows no
  cover

### Requirement: Amazon images are kept for offline use

After each refresh of the cached data, the app SHALL save, for every listed copy
that gets an Amazon request, the image Amazon returns, after the stored covers
and marks, and SHALL show the saved image with no network. A reply that counts
as no image SHALL NOT be kept, and the app SHALL ask Amazon about that ISBN
again no more than once a day. Saved Amazon images SHALL survive an update of
the app, and SHALL be pruned when no listed copy needs them. Saving Amazon
images SHALL NOT remove a saved stored cover or mark; when storage runs out,
saving SHALL stop and the image status line SHALL say so, as it does for stored
covers. The image status line's count SHALL include the Amazon images, with an
ISBN that has no image counted as done. Saved Amazon images SHALL be kept on the
device only: the app SHALL NOT write them to the catalogue (a 書影 row or the
`cover_image` bucket).

#### Scenario: Amazon image offline

- **WHEN** a refresh saved the Amazon image of a copy with no 書影, and the app
  is then opened with every request failing
- **THEN** the card shows that image

#### Scenario: Survives an app update

- **WHEN** an Amazon image has been saved, and a new version of the app is
  installed
- **THEN** the card shows the image with no network

#### Scenario: Stored covers first

- **WHEN** storage runs out while images are being saved
- **THEN** every stored cover saved before is still shown, and the header says
  storage ran out

#### Scenario: Pruned when no longer listed

- **WHEN** a copy whose Amazon image was saved is no longer listed after a
  refresh
- **THEN** its Amazon image is no longer kept on the device

#### Scenario: No image, asked again later

- **WHEN** Amazon answered with the placeholder for an ISBN, and the owner
  refreshes again within the same day
- **THEN** the app makes no new request to Amazon for that ISBN
