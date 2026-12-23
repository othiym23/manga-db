# Spec Delta: platform/api-access

## ADDED Requirements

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
