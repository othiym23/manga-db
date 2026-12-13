# Spec Delta: platform/api-access

## ADDED Requirements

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
