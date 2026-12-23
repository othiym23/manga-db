# Spec Delta: client/shopping-pwa

## MODIFIED Requirements

### Requirement: The app reopens on 新刊 when it was shown last

The app SHALL remember, on the device, whether 新刊 was the view last shown, and
if so SHALL open on 新刊 at the next launch. Otherwise it SHALL open on
買い物リスト, as before this change. Opening `/shop/#triage` SHALL show
新刊, whatever was last shown. The choice SHALL be remembered as a view is
shown, not after the device's other writes, so an app closed straight after a
view is chosen still follows that choice at the next launch: 新刊 if it was
新刊, and 買い物リスト for any other view, such as the 会計 board (owner,
2026-12-22).

#### Scenario: The iPad reopens on 新刊

- **WHEN** the owner shows 新刊, closes the app and launches it again
- **THEN** 新刊 is shown

#### Scenario: The address names 新刊

- **WHEN** 買い物リスト was last shown and the app is opened at `/shop/#triage`
- **THEN** 新刊 is shown

#### Scenario: Otherwise the app opens on the shopping list

- **WHEN** the 会計 board was last shown and the app is opened at `/shop/`
- **THEN** 買い物リスト is shown

#### Scenario: Closed straight after choosing a view

- **WHEN** 新刊 is shown, the owner chooses the 会計 board while the app is
  still writing other data on the device, and closes the app at once
- **THEN** at the next launch 買い物リスト is shown
