# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: A 同人誌's cover is shown with it

Wherever the app shows a 同人誌, it SHALL show the 同人誌's main cover (spec
catalog/doujinshi) small beside it. This covers the market's 同人誌 cards,
検索's 同人誌 matches, circle browsing's 同人誌, and the 会計 board's 同人誌
lines. A 同人誌 with no main cover SHALL show no image and no placeholder. A tap
on a cover shown clear SHALL show it full size, as a book's cover does. A
同人誌 SHALL NOT show a 結合商標.

#### Scenario: A market card shows its cover

- **WHEN** the market lists a `want` 同人誌 that has a main cover
- **THEN** its card shows the cover

#### Scenario: Search and circle browsing show it

- **WHEN** the owner finds the same 同人誌 by title in 検索, and then browses
  its
  サークル
- **THEN** its 検索 match and its row under the サークル both show the cover

#### Scenario: A board line shows its cover

- **WHEN** a 同人誌 with a main cover is `in cart`
- **THEN** its line on the 会計 board shows the cover

#### Scenario: No cover, no placeholder

- **WHEN** the market lists a 同人誌 with no cover
- **THEN** its card shows no image and no placeholder

#### Scenario: Full size on tap

- **WHEN** the owner taps an All ages 同人誌's cover on its card
- **THEN** the cover is shown full size

### Requirement: 同人誌 covers are kept on the device

At every sync the app SHALL save on the device the main cover of every 同人誌
the snapshot holds, with the list's images, and those images SHALL be counted in
the image line (requirement "Image saving is shown"). A saved cover SHALL be
shown with no network. A saved cover SHALL be dropped only once no 同人誌 in the
snapshot has it as its main cover and nothing else keeps it. A cover photo
entered on this device SHALL be shown from the device as the 同人誌's cover
until it is uploaded. This holds while its entry waits to be sent, and also
after the entry is recorded and before the upload succeeds.

#### Scenario: Offline at the venue

- **WHEN** the app has synced online, and the owner then opens the market list
  with no network
- **THEN** each listed 同人誌 that has a main cover shows it

#### Scenario: Counted in the image line

- **WHEN** a sync finds two 同人誌 covers and three book images not yet saved
- **THEN** the image line counts five images to save

#### Scenario: Entered offline, shown at once

- **WHEN** the owner enters a 同人誌 with a cover photo while there is no
  network
- **THEN** its card on the market list shows that photo as its cover

#### Scenario: Recorded, upload still waiting

- **WHEN** the entry is recorded but the photo's upload fails, and the snapshot
  is refreshed
- **THEN** the 同人誌's card, now the server's row, still shows the photo

#### Scenario: Uploaded, then saved

- **WHEN** the photo is uploaded and attached, and the next sync saves the
  covers
- **THEN** the card shows the stored cover, and the device holds no waiting
  photo

### Requirement: An adult 同人誌 cover is blurred until tapped

A 同人誌 cover whose 成人指定 is 成人向け（性） or 成人向け（暴力） SHALL be
shown blurred wherever the app shows it, including a photo waiting on the
device. A tap on a blurred cover SHALL show that 同人誌's cover clear wherever
it appears in the view on screen, and SHALL NOT show it full size. The cover
SHALL be blurred again when the app goes to another view, when the list's preset
changes, and when the app is next opened. Once clear, a tap SHALL show it full
size. A cover with any other 成人指定 SHALL be shown clear. The blurred cover
SHALL be a control that VoiceOver reads as 「表紙を表示」, and that reports
whether the cover is shown.

#### Scenario: Blurred on the market card

- **WHEN** the market lists an R-18 同人誌 with a main cover
- **THEN** its cover is blurred

#### Scenario: A tap clears it until the view changes

- **WHEN** the owner taps the blurred cover on its market card
- **THEN** the tap shows the cover clear, not full size

#### Scenario: Blurred again in another view

- **WHEN** the owner has shown an R-18 cover clear on the market list, then
  finds the same 同人誌 in 検索, or changes the preset and comes back to 即売会
- **THEN** the cover is blurred again

#### Scenario: Full size only once clear

- **WHEN** the owner taps the cover that the first tap showed clear
- **THEN** the cover is shown full size

#### Scenario: Blurred again after reopening

- **WHEN** the owner has shown an R-18 cover clear, and closes and reopens the
  app
- **THEN** the cover is blurred again

#### Scenario: An all-ages cover is clear

- **WHEN** the market lists an All ages 同人誌 with a main cover
- **THEN** its cover is shown clear

### Requirement: 検索's owned and add matches show a cover

A 検索 match for an owned volume with no listed copy SHALL show the 体現形's
main 書影 small on the left, else Amazon's image for a 978 ISBN, and its
effective 結合商標 small on the right, as an owned scan result does. Each SHALL
be read from the device when it is saved there, else from the network, without
saving it. With neither, its place SHALL be empty, with no placeholder. A match
for an add with an ISBN SHALL show Amazon's image for that ISBN as an add's card
does (requirement "An add's cover, when shown, is never stored"): only while
online, and never saved on the add's account.

#### Scenario: Owned match, online

- **WHEN** the owner searches, online, the title of an owned 体現形 that has a
  main 書影 and whose シリーズ has a mark, and no copy of it is listed
- **THEN** its match shows the cover on the left and the mark on the right

#### Scenario: Owned match, offline, not saved

- **WHEN** the same search is made with no network, and the device has neither
  image saved
- **THEN** the match shows no image and no placeholder, and its title and status
  as online

#### Scenario: Add match, online

- **WHEN** the owner searches, online, the title of a queued add with a 978 ISBN
- **THEN** its match shows Amazon's image for that ISBN

#### Scenario: Add match, offline

- **WHEN** the same search is made with no network
- **THEN** no image request is made, and the match has no image
