# catalog/provenance Specification

## Purpose

Records where each 体現形 and 個別資料 came from, so a volume in the collection
can be traced back to its origin. Origin for 著作 is a later change (issue
#293).

## Requirements

### Requirement: Every new 体現形 and 個別資料 records its origin

Each 体現形 and each 個別資料 created SHALL record exactly one origin, in the
same transaction that creates it: the source that created it, and when. The
source SHALL be one of:

- **loaded from Airtable**, with the Airtable table and record it was loaded
  from;
- **discovery**, with, for the 体現形, the discovery run and the identifier of
  the NDL record it came from, and whether that record came from the JPRO
  harvest or from the monthly search of a named discovery source; a copy
  discovery creates SHALL share its 体現形's run and record;
- **a shop add**, with the add;
- **checkout**, a copy created when a purchase was recorded, with the purchase
  line that created it;
- **reconciliation**, a copy created when a past receipt was recorded, with its
  purchase line;
- **shop issue**, a 体現形 created from a magazine issue's 491 code, or a copy
  created for a want of it;
- **manual**, a row created by any other means, such as by hand in Studio.

A 体現形 SHALL NOT have checkout or reconciliation as its source. A row SHALL
NOT have two origins, and an origin's source record SHALL match its source. A
row created with no origin written SHALL be given the source manual. Every
origin SHALL also record the database role that wrote it and the connection's
application name, so that a manual origin written by a platform writer's role
can be told from one a person made. The origin SHALL be recorded when the row is
created and SHALL NOT be changed by any platform writer afterwards, including
when a loader adopts a discovered row or the add processor matches an existing
copy.

#### Scenario: A harvested volume

- **WHEN** discovery creates a 体現形 and its `pending` copy from the JPRO
  record `oai:ndlsearch.ndl.go.jp:R100000137-I9784049525755` during a run
- **THEN** both have the source discovery at the time they were created, and
  the 体現形 names that run, that record and the harvest

#### Scenario: A volume from the monthly search

- **WHEN** discovery creates a 体現形 from a record returned by the monthly
  search of a series' NDL search source
- **THEN** the 体現形 names the run, the record and that discovery source

#### Scenario: A loaded volume

- **WHEN** the loaders insert a 体現形 and a copy for a 紙単行本 record
- **THEN** both have the source "loaded from Airtable", naming 紙単行本 and the
  record

#### Scenario: A discovered volume adopted by the loaders

- **WHEN** the loaders adopt a 体現形 and copy that discovery created
- **THEN** both keep discovery as their origin

#### Scenario: An add creates a volume

- **WHEN** the add processor creates a 体現形 and a copy for a shop add
- **THEN** both have the source "shop add", naming that add

#### Scenario: A second copy at checkout

- **WHEN** a purchase line gives the ISBN of a 体現形 whose only copy is
  `shelved`, so a new copy is created
- **THEN** the new copy has the source checkout, its purchase line is that line,
  and the 体現形's origin is unchanged

#### Scenario: A copy made by reconciliation

- **WHEN** a past receipt is recorded and one of its ISBN lines creates a new
  copy
- **THEN** the copy has the source reconciliation

#### Scenario: A row made by hand

- **WHEN** a 個別資料 is inserted in Studio with no origin
- **THEN** it has the source manual at the time it was created, and records the
  role that created it

#### Scenario: A forgotten writer can be found

- **WHEN** a 個別資料 is inserted under the discovery worker's role with no
  origin written
- **THEN** it has the source manual, recording that role, so a check can list it
  apart from rows made under the owner's own role

#### Scenario: Two origins rejected

- **WHEN** a second origin is written for a 体現形 that has one
- **THEN** the write is rejected

#### Scenario: A shop-add origin without its add rejected

- **WHEN** a 個別資料 is given the source "shop add" with no add named
- **THEN** the transaction is rejected

### Requirement: Existing rows are given the origin the database can show

When origins are introduced, each existing 体現形 and 個別資料 SHALL be given
the origin that the database's own records show, and SHALL be given none when
they show none. A row created together with an add's settlement SHALL be a shop
add's; a copy created together with its purchase line, a checkout's; a 体現形
created together with discovery's record of its ISBN as seen, and its copy
created with it, discovery's, with no run, record or lane, which were never
kept; and a row in the loaders' ledger, loaded from Airtable, naming every
record that the ledger says it was loaded from. Earlier rules SHALL take
precedence, so a discovered row the loaders adopted keeps discovery. A row that
matches none SHALL have no origin, rather than manual, and SHALL be listed for
the owner.

#### Scenario: A discovered volume before origins

- **WHEN** discovery created a 体現形 and its copy before origins existed
- **THEN** both are given discovery as their source at the time they were
  created, with no run, record or lane

#### Scenario: Twin records

- **WHEN** two Airtable records were loaded into one 体現形 before origins
  existed
- **THEN** the 体現形's origin is "loaded from Airtable", naming both records

#### Scenario: A row nothing accounts for

- **WHEN** a 体現形 was inserted by hand before origins existed
- **THEN** it has no origin, and is listed for the owner

### Requirement: A restored backup adds no origins

Restoring a backup SHALL leave every origin as it was backed up, SHALL NOT give
a restored 体現形 or 個別資料 a manual origin or a second origin, and SHALL
complete.

#### Scenario: A nightly backup restored

- **WHEN** a nightly backup is restored into a fresh database
- **THEN** each 体現形 and 個別資料 has the origin it had, and no origin of
  source manual exists that the backup lacked

### Requirement: An origin can be corrected

A wrong origin, such as a manual one written by mistake, SHALL be correctable in
one transaction that changes its source and writes the side rows the new source
needs, subject to the same checks as a new origin. The origin's modified time
SHALL show that it was corrected, and its recorded role SHALL stay that of the
first writer.

#### Scenario: A manual origin corrected

- **WHEN** a 体現形 with the source manual is corrected to "loaded from
  Airtable" naming a 紙単行本 record, in one transaction
- **THEN** the origin names that record, and its modified time is later than its
  created time

#### Scenario: A correction missing its side row

- **WHEN** a manual origin is changed to "loaded from Airtable" with no Airtable
  record named
- **THEN** the transaction is rejected

### Requirement: A volume can be traced to its origin

For any 個別資料, its own origin and its 体現形's SHALL be readable together
with the source records they name: the Airtable record, the discovery run and
NDL record, the shop add, or the purchase line and its 購入. Deleting a
discovered copy or 体現形 that the owner dismisses SHALL delete its origin with
it.

#### Scenario: A copy bought at checkout of a discovered volume

- **WHEN** a copy was created at checkout for a 体現形 that discovery created
  from a harvested record
- **THEN** the copy's origin gives its purchase line and 購入, and its
  体現形's gives the discovery run and the NDL record

#### Scenario: A dismissed candidate

- **WHEN** the owner dismisses a discovered `pending` copy that is its
  体現形's only copy
- **THEN** the copy, the 体現形 and both origins are deleted

### Requirement: An issue created in the shop records its origin

A 体現形 created from a magazine issue's 491 code, when the owner wants the
issue or records a purchase line for it (spec catalog/magazines, "Acting on an
uncatalogued issue creates it"; spec catalog/purchases, "Lines that give a
magazine code"), SHALL record the source "shop issue", in the transaction that
creates it. A 個別資料 created for a want SHALL record the same source; a
個別資料 created for a purchase line SHALL record checkout (or reconciliation),
as any copy created for a purchase line does. When it is recorded, a row with
the source "shop issue" SHALL be, or be a copy of, a 体現形 that holds a 491
code.

#### Scenario: Wanting an uncatalogued issue

- **WHEN** the owner wants the uncatalogued まんがタイムきららキャラット
  2027年1月号
- **THEN** its new 体現形 and its `want` copy both have the source "shop issue"

#### Scenario: Buying an uncatalogued issue

- **WHEN** a purchase line gives the code of an uncatalogued issue of a known
  magazine
- **THEN** the new 体現形 has the source "shop issue", and its copy has the
  source checkout, its purchase line that line

#### Scenario: Shop issue without a code refused

- **WHEN** a 体現形 with no 書籍JANコード is given the source "shop issue"
- **THEN** the commit is refused

### Requirement: A 同人誌 copy entered in the app records its origin

A 個別資料 created by the 同人誌 entry function (spec catalog/doujinshi, "A
同人誌 is entered in one call") SHALL record the source "doujinshi entry", in
the transaction that creates it, with the entry's operation id as its source
record, readable with the copy's other provenance. When it is recorded, a copy
with the source "doujinshi entry" SHALL be a copy of a 同人誌 that an entry's
operation id names.

#### Scenario: An entered copy records its origin

- **WHEN** the owner enters a 同人誌 with a `purchased` copy
- **THEN** the copy has the source "doujinshi entry", and its provenance names
  the entry's operation id

#### Scenario: An entry origin without its entry is refused

- **WHEN** a 同人誌 copy that no entry created is given the source "doujinshi
  entry"
- **THEN** the commit is refused
