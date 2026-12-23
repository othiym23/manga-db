# Spec Delta: platform/api-access

## ADDED Requirements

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
