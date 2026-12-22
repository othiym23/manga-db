# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: A sync that ends offline is retried

While the app's signed-in view is shown and the page is visible, a sync that
ended offline, and a launch that found no network, SHALL be retried by the app
itself after 2, 5, 15 and 30 seconds, each retry waiting for the one before to
end offline. While the browser reports itself offline, the retries SHALL wait
and send nothing, without using up a delay; the network's return (the `online`
event) syncs. After the last retry the app SHALL send nothing more until the
next sync from another trigger (opening the app, a return to the foreground, the
network back, a pull, 同期, a write, or the repeat of requirement "Sync repeats
while an add waits for the worker"), which starts the retries again from the
first if it ends offline. Retries SHALL stop when the page is hidden or the app
leaves its signed-in view. A retry that reaches the server SHALL end as any sync
does: the status pill no longer reads オフライン, and the list and 新刊 are
refreshed.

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
  browser later reports itself online with no `online` event
- **THEN** it shows the cached list and says it is offline, then within seconds
  no longer does

#### Scenario: Hidden, no retry

- **WHEN** a sync has ended offline and the app is hidden
- **THEN** the app sends no request while it stays hidden

#### Scenario: Retries stop after the last delay

- **WHEN** every request keeps failing
- **THEN** the app retries after 2, 5, 15 and 30 seconds, and then sends no
  request until the next trigger

## MODIFIED Requirements

### Requirement: Sync repeats while an add waits for the worker

While the app is shown and visible, and at least one add the server has is
waiting for the processor (処理待ち), the app SHALL sync again by itself every
30 seconds, in the same way as 同期. It SHALL stop when no add waits, when the
app is hidden, or when the app leaves its signed-in view. It SHALL start again
on the next sync that finds an add waiting. While a retry of requirement "A sync
that ends offline is retried" is pending, that retry SHALL stand in for the
repeat, so that while an add waits, syncs stay at most 30 seconds apart; the
repeat resumes when a sync reaches the server or the retries end.

#### Scenario: Answer shown without 同期

- **WHEN** an add has been sent and reads 処理待ち, the server then keeps it as
  "not found", and 30 seconds pass with the app visible
- **THEN** the add reads 要確認 with reason 該当なし, and the owner tapped
  nothing

#### Scenario: Nothing waits, nothing repeats

- **WHEN** no add reads 処理待ち, the last sync reached the server, and 60
  seconds pass with the app visible
- **THEN** the app sends no request in that time

#### Scenario: Hidden, no repeat

- **WHEN** an add reads 処理待ち and the app is hidden for 60 seconds
- **THEN** the app sends no request in that time
