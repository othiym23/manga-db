# Spec Delta: client/shopping-pwa

## MODIFIED Requirements

### Requirement: An adult cover photo is blurred in the form

When the form's 成人指定 is 成人向け（性） or 成人向け（暴力）, its cover photo
SHALL be shown blurred. A tap on it SHALL show it clear, and a second tap SHALL
blur it again (owner, 2026-12-24, #514). It SHALL be blurred again whenever the
成人指定 or the photo changes. With any other 成人指定, or none chosen, the
photo SHALL be shown clear.

#### Scenario: Blurred once R-18 is chosen

- **WHEN** the owner has taken a cover photo and chooses R-18
- **THEN** the photo is blurred, and a tap shows it clear

#### Scenario: A second tap blurs it again

- **WHEN** the owner has tapped a blurred R-18 photo to show it clear
- **THEN** a second tap blurs it again

#### Scenario: All ages is clear

- **WHEN** the owner has taken a cover photo and chooses All ages
- **THEN** the photo is shown clear

### Requirement: An entered 同人誌's cover photo is uploaded after it

The form SHALL take a cover photo from the camera or the photo library, and
SHALL show it in the form. Before keeping it, the app SHALL reduce the photo on
the device to a stored size the design sets, as PNG, JPEG or WebP. The photo
SHALL wait on the device, surviving closing the app, until its entry is
recorded; it SHALL then be uploaded to the 同人誌 cover bucket and attached to
the 同人誌 as its cover (spec catalog/doujinshi), and only then removed from the
device. An upload that fails SHALL be retried on the write queue's triggers. An
upload Storage refuses as not allowed SHALL NOT be retried: the cover SHALL be
listed as needing attention, and the other waiting writes SHALL still be sent.
If the photo is no longer on the device when the entry is sent, the entry SHALL
be sent without a cover, and the form SHALL say that the photo was lost, naming
the 同人誌. The app SHALL count photos waiting with the waiting writes.

#### Scenario: Photo taken offline, uploaded later

- **WHEN** the owner, with no network, enters a 同人誌 with a cover photo,
  closes the app, and opens it again with a network
- **THEN** the 同人誌 has one main cover in the 同人誌 cover bucket, and the
  device holds no waiting photo

#### Scenario: No upload before the entry

- **WHEN** an entry with a photo is waiting in the queue
- **THEN** no object for it is stored in the bucket until the entry is recorded

#### Scenario: A failed upload is retried

- **WHEN** the entry is recorded and the photo's upload fails, and the owner
  then pulls down to sync
- **THEN** the photo is uploaded and attached, once

#### Scenario: A refused upload needs attention

- **WHEN** the entry is recorded, Storage refuses the photo's upload as not
  allowed, and another write is waiting behind it
- **THEN** the cover is listed as needing attention, and the other write is sent
  in the same sync

#### Scenario: A photo lost before sending

- **WHEN** the owner sends an entry whose photo is no longer on the device
- **THEN** the entry is sent with no cover, and the form says the photo was
  lost, naming the 同人誌
