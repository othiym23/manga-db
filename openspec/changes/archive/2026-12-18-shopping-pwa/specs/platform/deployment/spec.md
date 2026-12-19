# Spec Delta: platform/deployment

## ADDED Requirements

### Requirement: The shopping app is served on the tailnet

The shopping app SHALL be served over HTTPS on the API's tailnet host, under its
own path, with no new published port and nothing new running on euterpe. Its
WebAssembly decoder SHALL be served with the `application/wasm` type. The smoke
test SHALL fetch the app, and SHALL fail, naming the check, if it is missing.

#### Scenario: App served

- **WHEN** the smoke test fetches the shopping app's path on the tailnet host
- **THEN** it gets the app over HTTPS

#### Scenario: Decoder type

- **WHEN** the smoke test fetches the app's `.wasm` file
- **THEN** the response's content type is `application/wasm`

#### Scenario: App missing fails the smoke test

- **WHEN** the shopping app's path returns an error
- **THEN** the smoke test fails, naming the check

### Requirement: The app's files are the pinned ones

Every vendored file in the shopping app SHALL match the sha256 recorded for it,
and the service worker's precache list SHALL name exactly the app's files. A
check SHALL fail, naming the file, when either is not so.

#### Scenario: Unlisted file

- **WHEN** a file is added to the app's folder and not to the precache list
- **THEN** the check fails, naming the file

#### Scenario: Vendored file changed

- **WHEN** a vendored file's contents differ from its recorded sha256
- **THEN** the check fails, naming the file
