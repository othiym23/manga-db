# platform/api-access Specification

## Purpose

Defines who may use the API and what each database role may do through it. The
owner signs in and works as `authenticated`; `anon`, whose key ships in the PWA,
can do nothing; `discovery_worker` does only discovery's work.

## Requirements

### Requirement: Anonymous access refused

The `anon` role SHALL have no privilege on any table, view, sequence or function
in the `public` schema. A schema check SHALL fail, naming the object, when
`anon` holds any such privilege.

#### Scenario: Catalogue read refused

- **WHEN** a session running as `anon` selects from 体現形
- **THEN** it is refused with insufficient privilege

#### Scenario: ISBN lookup refused

- **WHEN** a session running as `anon` calls `isbn_lookup`
- **THEN** it is refused with insufficient privilege

#### Scenario: New table left open to anon fails the check

- **WHEN** a migration adds a table and `anon` keeps the default grants on it
- **THEN** the schema checks fail, naming the table

### Requirement: The signed-in owner works with the collection

A session running as `authenticated` whose token shows a verified second factor
(`aal2`) SHALL be able to read every catalogue table and read view, run
`isbn_lookup`, and insert, update and delete rows in the collection, including
個別資料.

#### Scenario: Purchase list visible when signed in

- **WHEN** a 個別資料 with status `want` exists and a session runs as
  `authenticated` at `aal2`
- **THEN** `purchase_list` returns that copy's row

#### Scenario: Triage a discovered copy

- **WHEN** a session running as `authenticated` at `aal2` updates a `pending`
  個別資料 to `want`
- **THEN** the update succeeds

#### Scenario: ISBN lookup shows ownership

- **WHEN** a session running as `authenticated` at `aal2` calls `isbn_lookup`
  with the ISBN of an owned 体現形
- **THEN** the result includes that 体現形's 個別資料 ids and statuses

### Requirement: Only the owner can sign in

The deployed Auth service SHALL refuse new sign-ups. Signing in with the owner's
account SHALL return a session whose role is `authenticated`.

#### Scenario: Sign-up refused

- **WHEN** a client asks the deployed Auth service to sign up a new email
- **THEN** the request is refused

#### Scenario: Owner signs in

- **WHEN** the owner signs in with their email and password and then verifies a
  TOTP code
- **THEN** the returned access token's role is `authenticated` and its assurance
  level is `aal2`

### Requirement: Second factor required

A session running as `authenticated` whose token shows only a password sign-in
(`aal1`) SHALL be refused every read and write in the `public` schema and in
Storage. The owner's account SHALL be able to enroll a TOTP factor, and MAY
enroll a WebAuthn factor; SMS factors SHALL NOT be enabled.

#### Scenario: Password-only session refused

- **WHEN** a session running as `authenticated` at `aal1` selects from 体現形
- **THEN** it returns no rows or is refused, and cannot write

#### Scenario: Password-only session cannot read Storage

- **WHEN** a session at `aal1` downloads an object from a project bucket
- **THEN** the download is refused

#### Scenario: SMS factor refused

- **WHEN** the owner tries to enroll a phone factor
- **THEN** the Auth service refuses the enrollment

### Requirement: Discovery worker login

The `discovery_worker` role SHALL be able to log in. Its password SHALL NOT
appear in the repository or in any migration.

#### Scenario: Role can log in

- **WHEN** the migrations have been applied
- **THEN** `discovery_worker` has the LOGIN attribute

#### Scenario: No password in migrations

- **WHEN** the repository's migrations are searched for a password on
  `discovery_worker`
- **THEN** none is found

### Requirement: API requests run serializable

A request PostgREST runs on behalf of `authenticated`, and a session
`discovery_worker` opens directly, SHALL run at SERIALIZABLE isolation
(ADR-007).

#### Scenario: Isolation seen through the API

- **WHEN** the smoke test, signed in as the owner, calls an RPC that returns
  `current_setting('transaction_isolation')`
- **THEN** it returns `serializable`

#### Scenario: Worker sessions default to serializable

- **WHEN** a session logs in as `discovery_worker`
- **THEN** its `transaction_isolation` is `serializable`

### Requirement: The owner can dismiss a discovered copy

A function SHALL dismiss a discovered copy by its 個別資料 id, in one
transaction:

- It SHALL delete the copy.
- It SHALL then delete that copy's 体現形, and the 体現形's 巻, when nothing
  else refers to them and the loader's ledger has no source for them.
- It SHALL leave the ISBN recorded as seen.
- It SHALL refuse a copy that is not `pending`, and a copy the loader's ledger
  has a source for.

Only `authenticated` at `aal2` SHALL be able to run it.

#### Scenario: Dismissal removes the discovered volume

- **WHEN** a session at `aal2` dismisses a `pending` copy whose 体現形 and 巻
  were made by discovery and have nothing else attached
- **THEN** the copy, the 体現形 and the 巻 are gone, and the ISBN is still in
  `seen_identifier`

#### Scenario: A shared 体現形 is kept

- **WHEN** a session at `aal2` dismisses a `pending` copy whose 体現形 has
  another copy
- **THEN** only the dismissed copy is gone

#### Scenario: A loaded copy cannot be dismissed

- **WHEN** a session at `aal2` dismisses a copy the loader's ledger has a source
  for, or a copy that is not `pending`
- **THEN** the call is refused, and nothing is deleted

#### Scenario: Other roles cannot dismiss

- **WHEN** `anon`, `discovery_worker` or an `aal1` session calls the function
- **THEN** the call is refused

### Requirement: Only the owner reads and keeps doujinshi

A session running as `authenticated` at `aal2` SHALL be able to read the
doujinshi list, the wanted list, the event tables, the 成人指定 vocabulary and
the stand-in markings, call the doujinshi lookup, and insert, update and delete
同人誌, their circle and event links, iterations, their copies and the marks on
unchecked designations. It SHALL NOT be able to insert, update or
delete 成人指定 entries or stand-in markings. `discovery_worker` SHALL have no
privilege on any of these, and SHALL NOT be able to call the lookup.

#### Scenario: The owner looks up a doujinshi

- **WHEN** a session running as `authenticated` at `aal2` calls the doujinshi
  lookup with part of an owned 同人誌's title
- **THEN** the result includes that 同人誌, shown as owned

#### Scenario: The owner adds a wanted doujinshi

- **WHEN** a session running as `authenticated` at `aal2` inserts, in one
  transaction, a 同人誌, its circle link and a 個別資料 with status `want`
- **THEN** the transaction commits, and the wanted list returns the copy

#### Scenario: The owner clears an unchecked designation

- **WHEN** a session running as `authenticated` at `aal2` deletes the unchecked
  mark of a 同人誌
- **THEN** the delete succeeds

#### Scenario: The owner cannot change the fixed vocabularies

- **WHEN** a session running as `authenticated` at `aal2` deletes a 成人指定
  entry or a stand-in marking
- **THEN** it is refused with insufficient privilege

#### Scenario: The discovery worker cannot read doujinshi

- **WHEN** a session running as `discovery_worker` selects from 同人誌 or calls
  the doujinshi lookup
- **THEN** it is refused with insufficient privilege

#### Scenario: A password-only session cannot look up doujinshi

- **WHEN** a session running as `authenticated` at `aal1` calls the doujinshi
  lookup through the API
- **THEN** the request is refused

### Requirement: The owner records purchases and queues adds

Only a session running as `authenticated` at `aal2` SHALL be able to record a
purchase through the purchase function, and to queue adds. `anon`, an `aal1`
session and `discovery_worker` SHALL be refused both. A store new to the
database SHALL be created only as part of recording a purchase, through the
purchase function; no other function or grant SHALL be added for it.

#### Scenario: Owner records a purchase

- **WHEN** a session at `aal2` records a purchase of one `in cart` copy
- **THEN** the call succeeds

#### Scenario: Other roles cannot record a purchase

- **WHEN** `anon`, `discovery_worker` or an `aal1` session calls the purchase
  function
- **THEN** the call is refused, and nothing is written

#### Scenario: Owner queues an add

- **WHEN** a session at `aal2` queues an add with a valid ISBN
- **THEN** the add exists, `queued`

#### Scenario: Worker cannot queue an add

- **WHEN** `discovery_worker` inserts an add
- **THEN** it is refused with insufficient privilege

### Requirement: The worker processes queued adds

`discovery_worker` SHALL be able to read the add queue, set an add's outcome and
reason, and create the 著作, 表現形, 巻, 体現形, シリーズ membership, 個別資料
and purchase line that processing an add needs. It SHALL NOT be able to delete
an add, or change an add's ISBN, title or note.

#### Scenario: Worker settles an add

- **WHEN** `discovery_worker` sets a queued add's outcome to `kept` with a
  reason
- **THEN** the update succeeds

#### Scenario: Worker cannot rewrite an add

- **WHEN** `discovery_worker` changes a queued add's ISBN
- **THEN** it is refused

### Requirement: A refusal reaches the client whole

A refusal the API returns SHALL carry its SQLSTATE as `code`, with its
`message`, `details` and `hint`, as a JSON body. This SHALL hold for every HTTP
status the refusal maps to, including 5xx, and for any script in the text,
Japanese included (#488).

#### Scenario: A 55000 refusal with a Japanese DETAIL keeps its code

- **WHEN** the owner's `record_purchase` names a copy that is already on a
  purchase line, and the function refuses with SQLSTATE `55000` and the DETAIL
  `個別資料_id=<id> has a purchase line`
- **THEN** the reply is JSON with `code` `55000` and that DETAIL, not a bare
  `Something went wrong`

#### Scenario: A 55000 refusal with a Japanese message keeps its code

- **WHEN** the owner's `create_publisher_for_variant` names a variant already
  linked to another 出版社, and the function refuses with SQLSTATE `55000` and
  the MESSAGE `variant <id> is linked to another 出版社`
- **THEN** the reply is JSON with `code` `55000` and that MESSAGE unchanged

### Requirement: Only the owner enters doujinshi

Only a session running as `authenticated` at `aal2` SHALL be able to record a
同人誌 through the entry function and to attach a cover to one. `anon`, an
`aal1` session and `discovery_worker` SHALL be refused both, and nothing SHALL
be written.

#### Scenario: The owner enters a 同人誌

- **WHEN** a session at `aal2` records a 同人誌 with an existing circle
- **THEN** the call succeeds, and the doujinshi lookup returns the new 同人誌

#### Scenario: Other roles cannot enter a 同人誌

- **WHEN** `anon`, `discovery_worker` or an `aal1` session calls the entry
  function
- **THEN** the call is refused, and no 同人誌 is written

### Requirement: Only the owner undoes a 同人誌 bought

Only a session running as `authenticated` at `aal2` SHALL be able to undo a
同人誌 copy's purchase status through the undo function. `anon`, an `aal1`
session and `discovery_worker` SHALL be refused, and nothing SHALL be written.

#### Scenario: The owner undoes a 同人誌 bought

- **WHEN** a session at `aal2` undoes a `purchased` 同人誌 copy
- **THEN** the call succeeds, and the copy is `want`

#### Scenario: Other roles cannot undo a 同人誌 bought

- **WHEN** `anon`, `discovery_worker` or an `aal1` session calls the undo
  function
- **THEN** the call is refused, and the copy is unchanged
