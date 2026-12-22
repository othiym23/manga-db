# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: An owned result shows its cover and mark

A lookup result for an owned or known volume (no card) SHALL show the
体現形's main 書影 small on the left, else Amazon's image for a 978 ISBN
(requirement "A stand-in cover from Amazon"), and its effective 結合商標 small
on the right, as a card does. Each SHALL be read from the device when saved
there (requirement "Owned covers are kept on the device"), else from the
network; with neither, its place SHALL be empty, with no placeholder. Tapping
either SHALL show it full size.

#### Scenario: Owned, online

- **WHEN** the owner scans, online, the ISBN of an owned 体現形 that has a main
  書影 and whose シリーズ has a mark
- **THEN** the result shows the cover on its left and the mark on its right,
  under its band

#### Scenario: Owned, offline, not saved

- **WHEN** the same ISBN is typed with no network, and the device has neither
  image saved
- **THEN** the result shows no image and no placeholder, and its band, title and
  ISBN as online

#### Scenario: Owned, offline, saved

- **WHEN** an owned 体現形's cover and mark have been saved on the device, and
  its ISBN is typed with no network
- **THEN** the result shows both, as online

### Requirement: Owned covers are kept on the device

The ☰ menu's storage line SHALL offer 「表紙を保存」, which starts saving on
the device, at the size list copies use, the main 書影 of every owned 体現形 and
every mark the ownership snapshot names, one at a time. The app SHALL NOT start
this first fill by itself. Once the owner has started it, each later sync SHALL
save those not yet saved, so a fill stopped by a reload or by going offline
resumes. Before the first fill the app SHALL ask the browser for persistent
storage, and it SHALL stop saving, and say so in the storage line, when the
browser's storage estimate leaves too little room. A saved image SHALL be
dropped only when neither the ownership snapshot nor any list copy names it.

#### Scenario: Not started by itself

- **WHEN** the app syncs online and the owner has never chosen 「表紙を保存」
- **THEN** no owned cover is fetched for saving

#### Scenario: Saved after a sync

- **WHEN** the owner has chosen 「表紙を保存」 before, the app syncs online, and
  an owned 体現形 with a main 書影 has no saved cover
- **THEN** its cover is saved on the device afterwards

#### Scenario: Resumed after a reload

- **WHEN** the fill has saved some covers, the app is reloaded, and it syncs
  online
- **THEN** it saves the remaining covers and fetches none of the saved ones
  again

#### Scenario: A list copy keeps its cover

- **WHEN** a cover is no longer named by the ownership snapshot but a copy on a
  list still uses it
- **THEN** the saved cover is kept

#### Scenario: Not enough room

- **WHEN** the browser's estimate leaves less room than the images to save need
- **THEN** no more are saved, the storage line says so, and owned results fall
  back to the network
