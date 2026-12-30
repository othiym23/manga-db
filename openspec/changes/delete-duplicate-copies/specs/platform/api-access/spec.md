# platform/api-access: changes from delete-duplicate-copies

## ADDED Requirements

### Requirement: Only the owner deletes a duplicate

Only a session running as `authenticated` at `aal2` SHALL be able to check a
copy for duplicates, delete one, and read the record of deletions. `anon`, an
`aal1` session and `discovery_worker` SHALL be refused all three, and nothing
SHALL be written.

#### Scenario: The owner deletes a duplicate

- **WHEN** a session at `aal2` deletes a `want` copy as a duplicate of another
  copy of its 体現形
- **THEN** the call succeeds, and the copy is gone

#### Scenario: Other roles cannot delete a duplicate

- **WHEN** `anon`, `discovery_worker` or an `aal1` session calls the deletion
  function
- **THEN** the call is refused, and both copies are unchanged
