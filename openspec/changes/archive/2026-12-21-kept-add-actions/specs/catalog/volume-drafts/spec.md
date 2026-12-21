# Spec Delta: catalog/volume-drafts

## MODIFIED Requirements

### Requirement: Processing adds a found volume to the want list

A processor SHALL take each `queued` add with an ISBN, and look the ISBN up at
NDL, taking its turn through the NDL lock like the other NDL clients. When the
lookup gives exactly one record, and its 出版者 matches exactly one 出版社
through the name view (spec catalog/collection-model, "A printed 出版社 name is
a variant of a 出版社"), or the owner chose a 出版社 for this add (requirement
"The owner settles a kept add"), or its 出版者 matches none and its title
matches exactly one existing 著作, a match its label confirms (below), the
processor SHALL, in one transaction:

- use the 著作 the owner chose for this add, if any, or else the 著作 whose
  title matches the record's, if exactly one does and the match is confirmed
  (requirement "A title match is confirmed by the label or the 出版社"), or else
  create the 著作 and its 表現形;
- create the 巻 and 体現形, with the record's ISBN, 巻次 and the matched or
  chosen 出版社, in the edition run the owner chose for this add or else the
  単行本 run, and the シリーズ the record names if exactly one シリーズ of that
  出版社 matches it;
- create a 個別資料 with the add's status;
- record the ISBN as seen, and set the add's outcome to `added`.

When the record's 出版者 matches no 出版社, its title matches exactly one
existing 著作, and the record's label confirms that match, the processor SHALL
use the 出版社 of that 著作's latest ja
体現形, SHALL record the 出版者 as printed as an unlinked variant unless the
variant exists, and SHALL suggest that 出版社 on the variant unless it already
suggests one. It SHALL NOT create a 出版社.

Processing any add, bought or not, SHALL record the add as the origin of each
体現形 and 個別資料 it creates, in the same transaction, and SHALL leave the
origin of one it only matches as it is (spec catalog/provenance).

When a 体現形 already has the ISBN, the processor SHALL create a copy with the
add's status only if that 体現形 has no copy in a want-list or owned status.
Otherwise it SHALL set the outcome to `kept`, with reason "already tracked", and
create nothing. A bought add is the exception (next requirement): its copy is
`purchased` or `duplicate`, and its purchase line is never dropped.

#### Scenario: Unknown work added

- **WHEN** the NDL stub answers a queued add's ISBN, with status `want`, with
  one record whose 出版社 is a known 出版社 and whose title matches no 著作
- **THEN** a new 著作, 表現形, 巻 and 体現形 exist with that ISBN, a `want` copy
  is on `purchase_list`, the add is `added`, and the 体現形 and the copy record
  the add as their origin

#### Scenario: The add's status is the copy's

- **WHEN** a queued add with status `research` is processed and its volume is
  created
- **THEN** the new copy's status is `research`

#### Scenario: Another volume of a known work

- **WHEN** the stub's record has the title of exactly one 著作, and its 出版者
  matches the 出版社 of that 著作's volume
- **THEN** the new 巻 belongs to that 著作's 表現形, and the add is `added`

#### Scenario: Already tracked

- **WHEN** an add's ISBN belongs to a 体現形 with a `shelved` copy
- **THEN** no copy is created, and the add is `kept` with reason "already
  tracked"

#### Scenario: A linked variant matches

- **WHEN** 出版社 105 「角川書店」 has the linked variant 「ＫＡＤＯＫＡＷＡ」,
  and the stub's one record for a queued add prints
  the 出版者 「ＫＡＤＯＫＡＷＡ」
- **THEN** the add is `added`, and its new 体現形's 出版社 is 105, with 出版者
  「ＫＡＤＯＫＡＷＡ」

#### Scenario: An unknown 出版者 on a known work

- **WHEN** a 著作 has volume 1, of 出版社 105 in its シリーズ 「カドコミ」, and
  the stub's one record for a queued add is its volume 2 with the label
  「カドコミ」 and the 出版者 「ＫＡＤＯＫＡＷＡ」, which no name in the view
  matches
- **THEN** the add is `added` with a 巻 2 whose 体現形's 出版社 is 105, no
  出版社 is created, and an unlinked variant 「ＫＡＤＯＫＡＷＡ」 suggests 105

### Requirement: Adds that cannot be settled are kept

The processor SHALL set an add's outcome to `kept`, and create nothing, when:

- the lookup finds no record ("not found");
- it finds records that still differ after records agreeing on title, volume
  and 出版社 are merged into one (the NDL and JPRO records of one book), or the
  record's 出版社 or title matches more than one row ("ambiguous");
- the record's title matches one existing 著作 but gives no readable volume
  number ("ambiguous");
- the record's title matches one existing 著作, but neither its label nor its
  出版社 confirms the match, or one of them contradicts it ("ambiguous";
  requirement "A title match is confirmed by the label or the 出版社");
- the record's 出版者 matches no 出版社 through the name view, and its title
  matches no existing 著作, or several ("unknown publisher");
- the add has no ISBN ("title only").

A kept add SHALL stay readable, with its reason, until the owner deals with it.
An add kept because its record's 出版社 matched more than one 出版社 SHALL name
each of those 出版社. An add kept as "unknown publisher" SHALL name the unlinked
variant of its record's 出版者 as printed, which the processor SHALL record
unless it exists; the processor SHALL NOT create a 出版社.

An add kept as "not found" SHALL be looked up again at most once a week, for as
long as it stays kept, and SHALL read with the date of its next lookup. No add
kept for any other reason SHALL be looked up again unless the owner retries it,
or, for "unknown publisher", until its variant is linked (requirement "The owner
settles a kept add").

#### Scenario: Nothing found

- **WHEN** the NDL stub has no record for a queued add's ISBN
- **THEN** the add is `kept` with reason "not found", and nothing else is
  written

#### Scenario: A not-found add is retried after a week

- **WHEN** an add recorded 60 days ago was last kept as "not found" 8 days ago
- **THEN** the processor looks its ISBN up again

#### Scenario: A not-found add waits for its next retry

- **WHEN** an add was kept as "not found" 2 days ago
- **THEN** the processor sends no request for it, and the add reads with a next
  lookup 5 days from now

#### Scenario: Other kept adds are not retried

- **WHEN** an add was kept as "ambiguous" 8 days ago
- **THEN** the processor sends no request for it

#### Scenario: Ambiguous match

- **WHEN** the stub's record has a title that two 著作 share
- **THEN** the add is `kept` with reason "ambiguous", and nothing else is
  written

#### Scenario: Several matching 出版社 are named

- **WHEN** the stub's record names a 出版社 that two 出版社 rows match
- **THEN** the add is `kept` with reason "ambiguous", and the kept add names
  both 出版社

#### Scenario: Duplicate records of one book are merged

- **WHEN** the stub returns an NDL record and a JPRO record with the same title,
  volume and 出版社 for a queued add's ISBN
- **THEN** the add is processed as one match, not kept as "ambiguous"

#### Scenario: Existing 著作 without a volume number

- **WHEN** the stub's record matches one existing 著作 by title and has no
  readable volume number
- **THEN** the add is `kept` with reason "ambiguous", and nothing else is
  written

#### Scenario: Existing 巻 without an ISBN

- **WHEN** the stub's record matches a 巻 of an existing 著作 whose one 体現形
  of the record's 版表示 has no ISBN
- **THEN** the add is not kept: that 体現形 takes the add's ISBN (requirement "A
  volume known without its ISBN takes the scanned ISBN")

#### Scenario: An unknown 出版者 on a new work

- **WHEN** the stub's one record for a queued add is 「管狐のモナカ ２」, a
  title no 著作 has, with the 出版者 「ＫＡＤＯＫＡＷＡ」, which no name in the
  view matches
- **THEN** the add is `kept` with reason "unknown publisher", naming the
  unlinked variant 「ＫＡＤＯＫＡＷＡ」, which suggests no 出版社; no 出版社,
  著作 or 体現形 is created

#### Scenario: Title-only add

- **WHEN** a queued add has a title and no ISBN
- **THEN** no lookup is sent, and the add is `kept` with reason "title only"

### Requirement: The owner settles a kept add

The owner SHALL be able, for a kept add, to:

- **retry** it: the add SHALL become `queued`, and the processor SHALL take it
  on its next pass as it takes any queued add, whatever its earlier reason; a
  retried add kept again as "not found" SHALL be retried weekly as any such add
  is;
- **choose a 出版社**, for an add kept because several 出版社 matched: the
  choice SHALL be one of the 出版社 the add names, the add SHALL become
  `queued`, and when its record is next read the processor SHALL use the chosen
  出版社 instead of matching the record's 出版社 name;
- **link the printed name**, for an add kept as "unknown publisher": the variant
  the add names SHALL be linked to a 出版社 the owner chooses, or to one the
  owner creates in the same write (spec catalog/collection-model, "A
  printed 出版社 name is a variant of a 出版社"). In the same transaction, every
  add kept as "unknown publisher" naming that variant SHALL become `queued`, and
  when its record is next read the processor SHALL match the 出版者 through the
  name view as for any add;
- **choose a separate work**, for an add kept as "ambiguous" because several
  著作 matched, because the one 著作 matched gave no volume number or was not
  confirmed, or because the record has a spin-off subtitle: the add SHALL become
  `queued`, and when its record is next read the processor SHALL create a
  new 著作 and 表現形 for it, as when no 著作 matches, instead of matching an
  existing 著作. For a spin-off subtitle, the new 著作's title SHALL be the
  record's title with its subtitle, and when the record's title also carries an
  edition marker, the new 著作's volume SHALL be filed in the edition run of the
  marker's type;
- **file it under an edition run**, for an add kept as "ambiguous" because its
  record's title carries an edition marker (新装版, 文庫版, 完全版 or 愛蔵版),
  given an existing 著作 with a ja 表現形 and, optionally, a 巻次: the add SHALL
  become `queued`, and when its record is next read the processor SHALL use
  that 著作, in the edition run of the marker's type under its ja 表現形 (made
  when the 表現形 has none), with the given 巻次, or else the record's. With
  neither, the add SHALL be kept as "ambiguous" again. The 出版社 SHALL be
  matched as for any add;
- **make the volume from the book**, for an add with an ISBN beginning 9784 kept
  as "not found", or as "ambiguous" because several 著作 matched, the one 著作
  matched gave no volume number or was not confirmed, the volume was unclear, or
  several records remained, given an existing 著作 with a ja 表現形, a 巻次 and
  a 出版社: in one transaction, and with no NDL request,
  - when the 表現形 has that 単行本 巻次 and its 巻 has exactly one 体現形 of
    版表示 通常版 with no ISBN, the add's ISBN SHALL be written onto that
    体現形, which keeps its other fields, and no 体現形 SHALL be created; the
    add SHALL be settled on it as requirement "A volume known without its ISBN
    takes the scanned ISBN" says;
  - otherwise, the 巻 (unless the 表現形 has that 単行本 巻次) and a 体現形 with
    the add's ISBN, that 出版社, 版表示 通常版 and the シリーズ of the latest
    単行本 体現形 of that 出版社 under the 著作's ja 表現形, if it has one (else
    unconfirmed), SHALL be created, and the add SHALL be settled as the
    processor settles a found volume (a bought add's line gets its copy, any
    other add's copy gets the add's status);

  either way the add SHALL become `added`, and the 体現形 SHALL await NDL
  (requirement "A volume made from the book awaits NDL"). An ISBN not beginning
  9784, an ISBN some 体現形 already has, or a 巻 with several 通常版 体現形
  without an ISBN SHALL be refused;

- **withdraw** it: the add SHALL become `withdrawn`, stay readable, and the
  processor SHALL never take it again. A bought add (one recorded at checkout)
  SHALL NOT be withdrawn: its receipt line waits for the copy it becomes.

Only the owner's session SHALL be able to do these, and none SHALL apply to an
add that is `queued`, `added` or `withdrawn`. Each SHALL be safe to repeat: the
same request sent twice SHALL leave the add as one request would.

#### Scenario: A kept ambiguous add is retried

- **WHEN** the owner retries an add kept as "ambiguous"
- **THEN** the add is `queued`, and the processor's next pass looks its ISBN up

#### Scenario: A 出版社 is chosen

- **WHEN** an add is kept naming two 出版社, the owner chooses the first, and
  the stub answers the add's ISBN with the same record as before
- **THEN** the add is `added`, and its new 体現形's 出版社 is the chosen one

#### Scenario: A 出版社 the add does not name is refused

- **WHEN** the owner chooses, for a kept add, a 出版社 it does not name
- **THEN** the write is rejected, and the add is still kept

#### Scenario: Linking the printed name queues the waiting adds

- **WHEN** two adds are kept as "unknown publisher" naming the variant
  「ＫＡＤＯＫＡＷＡ」, and the owner links it, from the first add, to 出版社
  105
- **THEN** both adds are `queued` at once, and when the stub answers the first
  add's ISBN with the same record, it is `added` with a 体現形 of 出版社 105

#### Scenario: A 出版社 created for the printed name

- **WHEN** an add is kept as "unknown publisher" naming the variant 「新星社」,
  and the owner creates the 出版社 「新星社」 (English name "Shinseisha") for it
- **THEN** one 出版社 「新星社」 exists, the variant is linked to it, and the
  add is `queued`

#### Scenario: Linking twice

- **WHEN** the owner's link of a kept add's variant to 出版社 105 is sent twice
- **THEN** the variant is linked to 105, the add is `queued`, and the second
  request writes nothing

#### Scenario: A separate work

- **WHEN** an add is kept as "ambiguous" because its record's title matches two
  著作, the owner chooses a separate work, and the stub answers the add's ISBN
  with the same record
- **THEN** a new 著作 and 表現形 exist for the record, the new 体現形 belongs to
  them, and the add is `added`

#### Scenario: A separate work for a spin-off

- **WHEN** an add is kept as "ambiguous" for the spin-off subtitle of a record
  titled 「試験 : 外伝」, and the owner chooses a separate work
- **THEN** once the processor reads the record again, the new 著作's title is
  「試験 : 外伝」

#### Scenario: Filed under an existing edition run

- **WHEN** an add is kept as "ambiguous" for the record 「試験 新装版 3」, the
  chosen 著作's ja 表現形 has a 新装版 run with 巻 1 and 2, the owner files it
  under that 著作, and the stub answers with the same record
- **THEN** the add is `added`, with a new 新装版 巻 3 in that run, and the
  著作's 単行本 run is unchanged

#### Scenario: A new edition run

- **WHEN** an add is kept as "ambiguous" for the record 「試験 文庫版 1」, the
  chosen 著作's ja 表現形 has only a 単行本 run, the owner files it under that
  著作, and the stub answers with the same record
- **THEN** the 表現形 has a 文庫版 run with 巻 1, holding the add's 体現形, and
  the add is `added`

#### Scenario: An edition run with a typed 巻次

- **WHEN** an add is kept as "ambiguous" for the record 「試験 愛蔵版」, which
  gives no volume, and the owner files it under a 著作 with the 巻次 2
- **THEN** once the processor reads the record again, the add is `added` with a
  愛蔵版 巻 2

#### Scenario: A bought volume made from the book

- **WHEN** a purchase recorded an unknown ISBN 9784… at ¥700, its add is kept as
  "not found", and the owner makes it from the book as 巻次 2 of a followed 著作
- **THEN** the 著作's ja 表現形 has a 巻 2 with a 体現形 holding that ISBN, its
  copy is `purchased` on that purchase's line at ¥700, the add is `added`, the
  体現形 awaits NDL, and no NDL request was sent

#### Scenario: A volume made from the book for the want list

- **WHEN** an add with status `research` is kept as "ambiguous" with detail
  "several works", and the owner makes it from the book as 巻次 3 of one of them
- **THEN** a 体現形 with the add's ISBN exists under that 著作's 巻 3, with a
  `research` copy, and the add is `added`

#### Scenario: A volume known without its ISBN made from the book

- **WHEN** a purchase recorded an unknown ISBN 9784…, its add is kept as "not
  found", the 著作's 巻 2 has a 体現形 with no ISBN and a `want` copy, and the
  owner makes the add from the book as 巻次 2 of that 著作
- **THEN** that 体現形 has the add's ISBN, no 体現形 is created, the `want` copy
  is `purchased` on the purchase's line, the add is `added`, and the 体現形
  awaits NDL

#### Scenario: A non-Japanese ISBN is not made from the book

- **WHEN** the owner makes, from the book, an add kept as "not found" whose ISBN
  begins 9798
- **THEN** the write is rejected, and the add is still kept

#### Scenario: Making from the book twice

- **WHEN** the owner's request to make an add from the book is sent twice
- **THEN** one 体現形 and one copy exist for the add, and the second request
  writes nothing

#### Scenario: A withdrawn add is not looked up

- **WHEN** the owner withdraws an add kept as "not found", and the processor
  runs 8 days later
- **THEN** the add is `withdrawn`, and no request is sent for it

#### Scenario: An added add cannot be withdrawn

- **WHEN** the owner withdraws an add that is `added`
- **THEN** the write is rejected, and the add is still `added`

#### Scenario: A bought add cannot be withdrawn

- **WHEN** the owner withdraws a bought add kept as "not found"
- **THEN** the write is rejected, and the add is still kept

#### Scenario: Withdrawing twice

- **WHEN** the owner's withdrawal of a kept add is sent twice
- **THEN** the add is `withdrawn`, and the second request writes nothing

#### Scenario: The worker cannot withdraw

- **WHEN** the worker's database role withdraws a kept add
- **THEN** the write is rejected

#### Scenario: The worker cannot make a volume from the book

- **WHEN** the worker's database role makes a kept add's volume from the book
- **THEN** the write is rejected

## ADDED Requirements

### Requirement: A title match is confirmed by the label or the 出版社

When a record's title matches exactly one existing 著作, and the owner chose no
著作 for the add, the processor SHALL file the record under that 著作 only when
the match is confirmed: at least one of these agrees with the 著作's ja 体現形,
and none disagrees.

- **The label.** The record's series title (its レーベル) agrees when it is the
  name of a シリーズ of one of those 体現形. It disagrees when it is the name of
  a シリーズ of some 出版社 and of none of those 体現形.
- **The 出版社.** The 出版社 matched by the record's 出版者 through the name
  view, or the one the owner chose for the add, agrees when one of those 体現形
  has it. It disagrees when the 出版者 matches some 出版社 and none of those
  体現形 has any of them.

A signal that the record or the catalogue lacks neither agrees nor disagrees, so
a 著作 with no ja 体現形 is never confirmed. An unconfirmed match SHALL keep the
add as "ambiguous". Nothing else SHALL be written, except that a 出版者 matching
no name in the view SHALL be recorded as an unlinked variant, with no
suggestion.

#### Scenario: The light novel of a manga is not filed under it

- **WHEN** the 著作 「薬屋のひとりごと」 has a manga volume of 出版社
  スクウェア・エニックス, in its シリーズ 「ビッグガンガンコミックス」; the
  出版社 主婦の友社 exists; and the stub's one record for a queued add is the
  light novel 「薬屋のひとりごと 2」, with the label 「ヒーロー文庫」 and the
  出版者 「主婦の友社」
- **THEN** the add is `kept` with reason "ambiguous", and no 巻, 体現形 or copy
  is created

#### Scenario: An unknown 出版者 on a same-titled work

- **WHEN** the same 著作 and record, and no name in the view matches
  「主婦の友社」
- **THEN** the add is `kept` with reason "ambiguous", nothing is created under
  the 著作, and an unlinked variant 「主婦の友社」 suggests no 出版社

#### Scenario: A contradicting label outweighs the 出版社

- **WHEN** the 著作 「薬屋のひとりごと」 has a volume of 出版社 主婦の友社, in
  its シリーズ 「ビッグガンガンコミックス」; 主婦の友社 also has the シリーズ
  「ヒーロー文庫」; and the stub's one record for a queued add is the light
  novel 「薬屋のひとりごと 2」, with the label 「ヒーロー文庫」 and the 出版者
  「主婦の友社」
- **THEN** the add is `kept` with reason "ambiguous", and nothing is created

#### Scenario: A match confirmed by the 出版社 alone is warned about

- **WHEN** the 著作 「スーパーカブ」 has a volume of 出版社 KADOKAWA with no
  シリーズ, and the stub's one record for a queued add is 「スーパーカブ 2」,
  with no label and the 出版者 「KADOKAWA」
- **THEN** the add is `added`, its card carries a `publisher_only_match` warning
  naming the 出版社 and the 出版者, and the run's report has a line for it

#### Scenario: A match confirmed by the label is not warned about

- **WHEN** the record's label is the name of a シリーズ of the 著作's volumes
- **THEN** the add is `added` and has no warning

### Requirement: A warning on a settled add is kept for the owner

When an add is settled and the processor or the app noted something worth a
look, it SHALL be recorded as a warning on the add, once per kind, and shown on
the add's card. A warning SHALL NOT keep the add, queue it or count as needing
the owner. Only the processor SHALL write a `publisher_only_match` warning, and
only a function run for the owner a `publisher_differs` warning; nobody else
SHALL write or delete one.

#### Scenario: A reused volume of another 出版社 is warned about

- **WHEN** the owner makes an add from the book, the 著作's 巻 has one 通常版
  体現形 with no ISBN of 出版社 A, and the form's 出版社 is B
- **THEN** that 体現形 takes the ISBN and keeps A, the add is `added`, and it
  has a `publisher_differs` warning naming A and B

#### Scenario: The same 出版社 raises no warning

- **WHEN** the same, and the form's 出版社 is A
- **THEN** the add is `added` and has no warning

#### Scenario: A repeat writes no second warning

- **WHEN** the add is made from the book again
- **THEN** it returns `added` and still has one warning

#### Scenario: Nobody else writes a warning

- **WHEN** the owner inserts into or deletes from the warnings, or the worker
  records a `publisher_differs` one
- **THEN** each is refused

### Requirement: A volume made from the book awaits NDL

A 体現形 made from the book (requirement "The owner settles a kept add") SHALL
await NDL until a lookup confirms it, and the owner's read of its add SHALL say
so. The processor SHALL look its ISBN up on its next pass and then at most once
a week while it awaits NDL, taking its turn through the NDL lock like the add
lookups. When exactly one record holds the ISBN (after merging records of one
book), the processor SHALL, in one transaction, fill the 体現形's release date
and 出版者 when they are empty and its シリーズ when it is unconfirmed and
exactly one シリーズ of its 出版社 matches the record, record the ISBN as seen,
and end the wait. It SHALL NOT change the 体現形's 著作, 巻, 巻次 or 出版社, nor
any field already set. When the record's volume or 出版社 differs from the
体現形's, the processor SHALL still end the wait, and SHALL report the
difference. When no record, or several, hold the ISBN, the 体現形 SHALL go on
awaiting NDL. Only the processor SHALL end the wait.

#### Scenario: Confirmed by a later lookup

- **WHEN** a 体現形 made from the book, with no release date, awaits NDL, and
  the stub's one record for its ISBN gives the release date 2027-01-09 and the
  出版者 「秋田書店」
- **THEN** after the processor's pass the 体現形's release date is 2027-01-09,
  its 出版者 is 「秋田書店」, the ISBN is seen, and it no longer awaits NDL

#### Scenario: Still not catalogued

- **WHEN** a 体現形 made from the book awaits NDL, and the stub has no record
  for its ISBN
- **THEN** nothing is written, it still awaits NDL, and the processor sends no
  request for it until a week has passed

#### Scenario: The owner's values stand

- **WHEN** a 体現形 made from the book as 巻次 2 awaits NDL, and the stub's one
  record for its ISBN reads volume 3 of another 出版社
- **THEN** its 巻次 is still 2 and its 出版社 unchanged, it no longer awaits
  NDL, and the processor's report names the difference

#### Scenario: Only the processor confirms

- **WHEN** the owner's role tries to end a 体現形's wait for NDL directly
- **THEN** the write is refused

### Requirement: A volume known without its ISBN takes the scanned ISBN

When a queued add's one record matches a 巻 of an existing 著作, in the run the
add is filed under, that has exactly one 体現形 of the record's 版表示 with no
ISBN, the processor SHALL, in one transaction, write the add's ISBN onto that
体現形, record the ISBN as seen, and settle the add on that 体現形, instead of
keeping it. It SHALL NOT change the 体現形's other fields, nor create another
体現形. Then:

- when no copy of the 体現形 is owned (`purchased`, `shelved`, `boxed`,
  `stored`, `superseded` or `duplicate`), an add that was not bought SHALL be
  `added` with the 体現形's lowest-numbered copy, unchanged, or, when it has no
  copy, with a new copy in the add's status;
- when a copy of it is owned, a new copy, `duplicate`, SHALL be created, and the
  add SHALL be `added` with it;
- a bought add's line SHALL take its copy as requirement "A bought add keeps its
  purchase" says, which makes it `duplicate` when a copy is owned.

When the 巻 has several such 体現形, the add SHALL be kept as "ambiguous". Every
copy created SHALL record the add as its origin; the 体現形 SHALL keep its own.

#### Scenario: The volume is on the want list

- **WHEN** a 著作's 巻 4 has a 体現形 with no ISBN and a `want` copy, and the
  stub's one record for a queued add (not bought) is that 著作's volume 4
- **THEN** that 体現形 has the add's ISBN, the ISBN is seen, no copy is created,
  and the add is `added` with the `want` copy

#### Scenario: The volume is owned

- **WHEN** a 著作's 巻 4 has a 体現形 with no ISBN and a `shelved` copy, and the
  stub's one record for a queued add (not bought) is that 著作's volume 4
- **THEN** that 体現形 has the add's ISBN, and a new `duplicate` copy of it
  exists, with which the add is `added`

#### Scenario: A bought add of an owned volume

- **WHEN** a purchase recorded an unknown ISBN at ¥600, and its add's record is
  volume 4 of a 著作 whose 巻 4 has a 体現形 with no ISBN and a `boxed` copy
- **THEN** that 体現形 has the ISBN, and the purchase's line is a new
  `duplicate` copy of it at ¥600

#### Scenario: A bought add of a wanted volume

- **WHEN** a purchase recorded an unknown ISBN, and its add's record is volume 4
  of a 著作 whose 巻 4 has a 体現形 with no ISBN and a `want` copy
- **THEN** that 体現形 has the ISBN, and the `want` copy is `purchased` on the
  purchase's line
