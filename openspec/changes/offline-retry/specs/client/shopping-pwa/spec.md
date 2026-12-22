# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: A sync that ends offline is retried

While the app's signed-in view is shown, the page is visible and the browser
reports itself online, a sync that ended offline, and a launch that found no
network, SHALL be retried by the app itself after 2, 5, 15 and 30 seconds, each
retry waiting for the one before to end offline. After the last retry the app
SHALL send nothing more until the next sync from another trigger (opening the
app, a return to the foreground, the network back, a pull, 同期 or a write),
which starts the retries again from the first if it ends offline. Retries SHALL
stop when the page is hidden or the app leaves its signed-in view. A retry that
reaches the server SHALL end as any sync does: オフライン is cleared, and the
list and 新刊 are refreshed. While retries are pending, the repeat of
requirement "Sync repeats while an add waits for the worker" SHALL NOT run
beside them; it resumes when a sync reaches the server or the retries end.

#### Scenario: Launch while the first requests fail

- **WHEN** the app, used online at `aal2`, is opened while the browser reports
  itself online, its first requests fail, and later requests succeed, with no
  `online` event and no tap
- **THEN** it says it is offline, then within seconds no longer does, and the
  list shows a change made on the server meanwhile

#### Scenario: Return to the foreground while the first requests fail

- **WHEN** the app returns to the foreground, the sync that starts fails for
  want of an answer, and later requests succeed
- **THEN** it no longer says it is offline within seconds, with no tap

#### Scenario: A launch that found no network

- **WHEN** the app is opened while the browser reports itself offline, and the
  browser then reports itself online with no `online` event
- **THEN** it shows the cached list and says it is offline, then within seconds
  no longer does

#### Scenario: Hidden, no retry

- **WHEN** a sync has ended offline and the app is hidden
- **THEN** the app sends no request while it stays hidden

#### Scenario: Retries stop after the last delay

- **WHEN** every request keeps failing
- **THEN** the app retries after 2, 5, 15 and 30 seconds, and then sends no
  request until the next trigger
