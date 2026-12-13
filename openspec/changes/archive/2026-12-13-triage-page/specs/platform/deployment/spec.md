# Spec Delta: platform/deployment

## ADDED Requirements

### Requirement: The triage page is served on the tailnet

The triage page SHALL be served over HTTPS on the API's tailnet host, under its
own path, with no new published port. The smoke test SHALL fetch it, and SHALL
fail if the page is missing.

#### Scenario: Page served

- **WHEN** the smoke test fetches the triage page's path on the tailnet host
- **THEN** it gets the page over HTTPS

#### Scenario: Page missing fails the smoke test

- **WHEN** the triage page's path returns an error
- **THEN** the smoke test fails, naming the check
