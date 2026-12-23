# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: A 同人誌 is entered from the market

The market preset and circle browsing SHALL offer 「同人誌を登録」 (English "Add
doujinshi"), which opens a view of its own taking a title (required), one or
more サークル in order, an event and its 回次 (optional), whether the book is a
既刊, a 成人指定 (required), a date, a cover photo (optional) and the copy's
status. The form SHALL work with no network, from the synced data:

- a サークル SHALL be found by name, reading or romanized name, as circle
  browsing finds one, and 「新しいサークル…」 (English "New circle…") SHALL take
  a name and a reading (both required) and a romanized name (optional). Hiragana
  typed in the reading SHALL be converted to katakana, and a reading the reading
  rules still refuse SHALL be refused on the device. A circle created this way
  SHALL be offered by later entries on the device, and every entry naming it
  SHALL send the same new circle, so the server creates it once. With no circle
  chosen, the 同人誌 SHALL be recorded under the unknown stand-in;
- the event SHALL be chosen from the held 即売会, with the 回次 typed as a
  number above zero. The 即売会 and 回次 last used on the device SHALL be
  prefilled. The form SHALL NOT create a 即売会;
- the date SHALL be a day of the event: when the chosen iteration has a
  schedule, the form SHALL offer its days from first to last, today chosen when
  it is one of them and the first day otherwise; with no schedule, or no event,
  it SHALL take any date, today by default;
- the 成人指定 SHALL offer the four held values by their informal names and
  SHALL have none chosen until the owner chooses one;
- the status SHALL be `pending`, `want`, `purchased` or `shelved`: `purchased`
  by default when the date is today, `want` otherwise. A `purchased` copy SHALL
  take the date as its purchase date, with no 購入;
- the date SHALL also be the 同人誌's publication date, unless 「既刊」 (English
  "Back issue") is on: then the 同人誌 SHALL have no publication date. Switching
  「既刊」 on SHALL clear the event; the owner MAY then choose the event the
  同人誌 was first sold at, if known. 「既刊」 SHALL stay on whether or not an
  event is chosen, and the date SHALL stay the purchase date.

When the synced data holds a 同人誌 with the same title (after NFKC
normalization and case folding) and the same first circle, the form SHALL show
it before sending, and SHALL let the owner use it instead (requirement "A held
同人誌 is marked bought at the event") or send the entry anyway. Sending SHALL
put the entry in the offline write queue under a new operation id. Until the
server's data replaces it, the new 同人誌 SHALL show at once in circle browsing,
and in the market preset when its copy is wanted, marked as waiting to be sent
and with no 「購入済みにする」. A refused entry SHALL be listed as needing
attention with its reason, like every queued write.

#### Scenario: Entered offline at the event

- **WHEN** on 2026-12-30, with no network, the owner enters 「冬の本」 by the
  cached サークル 「ぱんだ亭」 at コミックマーケット 109, 成人指定 All ages,
  leaving the date and status as prefilled, and the network returns later
- **THEN** the status was `purchased` and the date 2026-12-30; circle browsing
  lists 「冬の本」 as owned at once; after the network returns, one 同人誌
  「冬の本」 exists with a `purchased` copy dated 2026-12-30, no 購入 was
  written, and no write is waiting

#### Scenario: The event's days are offered

- **WHEN** an iteration's schedule runs three days, 2030-08-10 to 2030-08-12,
  today is 2030-08-11, and the owner chooses that iteration
- **THEN** the date offers 2030-08-10, 2030-08-11 and 2030-08-12, with
  2030-08-11 chosen

#### Scenario: Today outside the schedule

- **WHEN** the same three-day iteration is chosen on 2030-08-20
- **THEN** the date offers its three days, with 2030-08-10 chosen, and the
  status defaults to `want`

#### Scenario: No schedule, today by default

- **WHEN** the chosen iteration has no schedule
- **THEN** the date reads today, and any date can be chosen

#### Scenario: An announced book entered before the event

- **WHEN** the owner enters a 同人誌 for コミックマーケット 110, chooses a date
  in the future and the status `pending`
- **THEN** the status was `want` by default before the owner chose `pending`,
  and once sent its copy is `pending`, with no purchase date

#### Scenario: A new circle offline

- **WHEN** the owner, with no network, chooses 「新しいサークル…」, types
  「ねこ工房」 and the reading 「ネココウボウ」, and sends an entry under it
- **THEN** circle browsing finds 「ねこ工房」 at once, and after the network
  returns one サークル 「ねこ工房」 exists, linked to the new 同人誌

#### Scenario: Two entries share a new circle

- **WHEN** the owner, with no network, sends one entry under a new circle
  「ねこ工房」, then a second entry choosing the 「ねこ工房」 the form now
  offers, and the network returns
- **THEN** one サークル 「ねこ工房」 exists, linked to both new 同人誌

#### Scenario: A hiragana reading is converted

- **WHEN** the owner types the reading 「ねここうぼう」 for a new circle
- **THEN** the reading reads 「ネココウボウ」, and the entry can be sent

#### Scenario: A 既刊's date is its purchase date

- **WHEN** on 2026-12-30 the owner enters a 同人誌 with 「既刊」 on, the date
  left as today and the status `purchased`
- **THEN** the event is empty (the owner may choose the event it was first sold
  at, which changes neither 「既刊」 nor the date), and once sent the 同人誌 has
  no publication date and its copy is `purchased` with a purchase date on
  2026-12-30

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

#### Scenario: A refused entry is kept for attention

- **WHEN** a queued entry is refused because its new circle's reading is refused
  by the server
- **THEN** the entry leaves the queue and is listed as needing attention with
  the reason, and its photo is still on the device

### Requirement: A held 同人誌 is marked bought at the event

A wanted or `pending` 同人誌 copy, on its market card, in circle browsing, or
offered by the entry form as already held, SHALL offer 「購入済みにする」
(English "Mark bought"), which takes a date (prefilled as the entry form's date
is) and sets the copy to `purchased` with that date as its purchase date, with
no 購入. It SHALL change the copy only if the copy still has the status the app
showed; a copy whose status changed elsewhere SHALL be listed as needing
attention and SHALL NOT be changed. It SHALL work offline, through the write
queue.

#### Scenario: A wanted book bought offline

- **WHEN** on 2026-12-30, with no network, the owner taps 「購入済みにする」 on
  the market card of a `want` 同人誌 copy, keeps the date, and the network
  returns later
- **THEN** the card leaves the market preset at once, and after the network
  returns the copy is `purchased` with a purchase date on 2026-12-30, and no
  購入 exists for it

#### Scenario: Offered from the entry form

- **WHEN** the owner enters 「冬の本」 by 「ぱんだ亭」, the synced data holds it
  with a `want` copy, and the owner chooses to use the held one
- **THEN** no entry is queued, and that copy becomes `purchased` with the form's
  date

#### Scenario: An entry waiting to be sent can't be marked bought

- **WHEN** the owner has entered a `want` 同人誌 with no network, and it shows
  in the market preset
- **THEN** its card says it is waiting to be sent, and offers no
  「購入済みにする」

#### Scenario: Changed elsewhere

- **WHEN** the owner marks bought a copy the app showed as `want`, but it is
  already `shelved` in the database
- **THEN** the copy stays `shelved`, and the write is listed as needing
  attention

### Requirement: An adult cover photo is blurred in the form

When the form's 成人指定 is 成人向け（性） or 成人向け（暴力）, its cover photo
SHALL be shown blurred, and a tap on it SHALL show it clear until the 成人指定
or the photo changes. With any other 成人指定, or none chosen, the photo SHALL
be shown clear.

#### Scenario: Blurred once R-18 is chosen

- **WHEN** the owner has taken a cover photo and chooses R-18
- **THEN** the photo is blurred, and a tap shows it clear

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

## MODIFIED Requirements

### Requirement: Presets per kind of shopping

The app SHALL offer three presets, each listing the copies with the statuses
below, plus copies `in cart`:

- **want list:** `want`, grouped by 出版社, then シリーズ (shown as レーベル),
  then 著作, in 巻次 order;
- **used bookstore:** `want`, `queued` and `research`, grouped by 出版社, then
  著作, in 巻次 order;
- **market:** `want` and `out of print`, and the wanted and `pending` 同人誌
  copies grouped by サークル, the `pending` ones after the wanted ones in each
  サークル and showing their status.

No preset SHALL list a copy that is `proxy request` or `ordered`.

#### Scenario: Committed copies never listed

- **WHEN** one copy is `want`, one is `proxy request` and one is `ordered`
- **THEN** every preset lists the `want` copy, and none lists the other two

#### Scenario: Want list in shelf order

- **WHEN** wanted copies belong to two 出版社, and one 出版社's copies are in
  two シリーズ
- **THEN** the want list groups them by 出版社, then by シリーズ, with each
  著作's copies in 巻次 order

#### Scenario: Out of print only at the market

- **WHEN** a copy is `out of print`
- **THEN** the market preset lists it, and the want list and used bookstore
  presets do not

#### Scenario: Queued at the used bookstore

- **WHEN** a copy is `queued`
- **THEN** the used bookstore preset lists it, and the want list does not

#### Scenario: Wanted doujinshi at the market

- **WHEN** a 同人誌 has a `want` copy
- **THEN** the market preset lists it under its サークル, and the want list does
  not

#### Scenario: An announced 同人誌 at the market

- **WHEN** a サークル has one 同人誌 with a `pending` copy and one with a `want`
  copy
- **THEN** the market preset lists both under that サークル, the `pending` one
  after the `want` one and marked with its status, and the want list lists
  neither

### Requirement: The header names the view

The header SHALL show the name of the view shown: 買い物リスト, 検索, 会計,
購入履歴, 新刊 (with its count), スキャン or 同人誌を登録, and 「漫画女神」
only on the sign-in views. A view's own heading SHALL stay in the page for
assistive technology and SHALL NOT be drawn.

#### Scenario: The bar follows the view

- **WHEN** the owner chooses 会計 in the menu
- **THEN** the header reads 「会計」, and no other heading reading 「会計」 is
  visible on the page

#### Scenario: The entry form's name

- **WHEN** the owner taps 「同人誌を登録」 in the market preset
- **THEN** the header reads 「同人誌を登録」 (English "Add doujinshi")

#### Scenario: The sign-in view

- **WHEN** the sign-in form is shown
- **THEN** the header reads 「漫画女神」
