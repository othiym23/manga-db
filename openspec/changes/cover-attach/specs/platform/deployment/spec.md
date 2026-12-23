# Spec Delta: platform/deployment

## ADDED Requirements

### Requirement: The desktop pages are served on the tailnet

The desktop pages SHALL be served over HTTPS on the API's tailnet host, under
their own path, with no new published port. The smoke test SHALL fetch the
表紙 page, and SHALL fail, naming the check, if it is missing.

#### Scenario: Desktop page served

- **WHEN** the smoke test fetches the 表紙 page's path on the tailnet host
- **THEN** it gets the page over HTTPS

#### Scenario: Desktop page missing fails the smoke test

- **WHEN** the 表紙 page's path returns an error
- **THEN** the smoke test fails, naming the check

### Requirement: The cover fetcher runs with only its database role

The compose stack SHALL run the cover fetcher as its own service. The service
SHALL publish no port, SHALL hold no Storage key and no key for any other role,
and SHALL connect to the database as a role that can read and fill fetch
requests and do nothing else. It SHALL restart after a failure.

#### Scenario: No published port

- **WHEN** the compose file is checked
- **THEN** the fetcher service publishes no port and is given no key but its own
  database password

#### Scenario: Role limited to the queue

- **WHEN** the fetcher's role selects from a catalogue table such as 体現形
- **THEN** the database refuses it
