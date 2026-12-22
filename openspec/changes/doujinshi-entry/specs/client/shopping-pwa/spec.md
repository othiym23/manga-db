# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: A 同人誌 is entered from the market

The market preset and circle browsing SHALL offer 「同人誌を登録」 (English "Add
doujinshi"), which opens a form taking a title (required), one or more
サークル in order, an event and its 回次 (optional), a 成人指定 (required), a
date (optional), a cover photo (optional) and the copy's status. The form SHALL
work with no network, from the synced data:

- a サークル SHALL be found by name, reading or romanized name, as circle
  browsing finds one, and 「新しいサークル…」 (English "New circle…") SHALL take
  a name and a reading (both required) and a romanized name (optional), refusing
  on the device a reading the reading rules refuse. With no circle chosen,
  the 同人誌 SHALL be recorded under the unknown stand-in;
- the event SHALL be chosen from the held 即売会, with the 回次 typed as a
  number above zero. The 即売会 and 回次 last used on the device SHALL be
  prefilled;
- the 成人指定 SHALL offer the four held values by their informal names and
  SHALL have none chosen until the owner chooses one;
- the status SHALL be 「カゴに入れる」 (`in cart`, the default), `want` or
  `shelved` (proposal, owner question 2).

When the synced data holds a 同人誌 with the same title (after NFKC
normalization and case folding) and the same first circle, the form SHALL show
it before sending, and SHALL let the owner use it instead, which puts its copy
in the cart as 「カゴに入れる」 does, or send the entry anyway. Sending SHALL
put the entry in the offline write queue under a new operation id. Until the
server's data replaces it, the new 同人誌 SHALL show at once in circle browsing,
in the market preset when its copy is wanted, and on the 会計 board when its
copy is in the cart. A refused entry SHALL be listed as needing attention with
its reason, like every queued write.

#### Scenario: Entered offline at the event

- **WHEN** the owner, with no network, enters 「冬の本」 by the cached サークル
  「ぱんだ亭」 at コミックマーケット 109, 成人指定 All ages, status 「カゴに
  入れる」, and the network returns later
- **THEN** the 会計 board lists it at once as a copy line; after the network
  returns, one 同人誌 「冬の本」 exists with an `in cart` copy, and no write is
  waiting

#### Scenario: A new circle offline

- **WHEN** the owner, with no network, chooses 「新しいサークル…」, types
  「ねこ工房」 and the reading 「ネココウボウ」, and sends an entry under it
- **THEN** circle browsing finds 「ねこ工房」 at once, and after the network
  returns one サークル 「ねこ工房」 exists, linked to the new 同人誌

#### Scenario: A reading the rules refuse

- **WHEN** the owner types the reading `neko` for a new circle
- **THEN** the form says the reading needs katakana, and nothing is queued

#### Scenario: No rating, no request

- **WHEN** the owner fills in the title and circle and chooses no 成人指定
- **THEN** nothing is queued, and the form says the 成人指定 is needed

#### Scenario: The event is remembered

- **WHEN** the owner has sent an entry at コミックマーケット 109 and opens the
  form again
- **THEN** the event reads コミックマーケット and the 回次 reads 109

#### Scenario: A held 同人誌 is offered first

- **WHEN** the synced data holds 「冬の本」 by 「ぱんだ亭」 with a `want` copy,
  and the owner enters 「冬の本」 by 「ぱんだ亭」 and chooses to use it
- **THEN** no entry is queued, and that copy is `in cart`

#### Scenario: A refused entry is kept for attention

- **WHEN** a queued entry is refused because its new circle's reading is refused
  by the server
- **THEN** the entry leaves the queue and is listed as needing attention with
  the reason, and its photo is still on the device

### Requirement: A purchase can take a copy entered offline

A copy line on the 会計 board for a 同人誌 entered on the device and not yet
recorded SHALL be sent, when the purchase is recorded, by its entry's operation
id. The entry SHALL be sent before the purchase, as the write queue sends writes
in the order written.

#### Scenario: Entered and bought offline

- **WHEN** the owner, with no network, enters a 同人誌 with
  status 「カゴに入れる」, records a purchase of it on the 会計 board at ¥500,
  and the network returns later
- **THEN** the 同人誌 exists, its copy is `purchased`, and the 購入 has its line
  priced ¥500

### Requirement: An entered 同人誌's cover photo is uploaded after it

The form SHALL take a cover photo from the camera or the photo library, and
SHALL show it in the form. Before keeping it, the app SHALL reduce the photo on
the device to a stored size the design sets, as PNG, JPEG or WebP. The photo
SHALL wait on the device, surviving closing the app, until its entry is
recorded; it SHALL then be uploaded to the 同人誌 cover bucket and attached to
the 同人誌 as its cover (spec catalog/doujinshi), and only then removed from the
device. An upload that fails SHALL be retried on the write queue's triggers. The
app SHALL count photos waiting with the waiting writes.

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
