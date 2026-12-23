# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: A card marked bought is put back from the undo bar

After 「購入済みにする」 on a 同人誌's card in the shopping list marks its copy
bought, the app SHALL show a bar reading 「購入済みにしました」 (English "Marked
bought") with a 「買いたいに戻す」 ("Back to Want") button, announced to
assistive technology as a polite status. The bar SHALL sit at the bottom of the
screen, clear of the device's home indicator and not covering the scan button.
It SHALL hide 8 seconds after it was shown, except that the time SHALL NOT run
out while the bar has focus or is being touched; it SHALL also hide when its
button is tapped or another view is shown.

Tapping 「買いたいに戻す」 on the bar SHALL put that copy back to 買いたい
exactly as 「買いたいに戻す」 in 検索 does, online or offline, and its card
SHALL return to the shopping list at once. Only one bar SHALL be shown: a second
mark while it is shown SHALL replace it, and the bar SHALL then put back only
the latest copy marked. A mark made in 検索 SHALL NOT show the bar.

#### Scenario: Put back from the bar online

- **WHEN** the owner taps 「購入済みにする」 on the market card of the `want`
  copy of 「冬の本」, keeps the date, and taps 「買いたいに戻す」 on the bar
- **THEN** the bar read 「購入済みにしました」 as a status before the tap, and
  after it the bar is hidden, 「冬の本」's card is back in the market preset at
  once with 「購入済みにする」, and after the next sync the copy is `want` with
  no purchase date and no write is waiting

#### Scenario: Put back from the bar offline

- **WHEN** with no network the owner marks bought the `want` copy of 「冬の本」
  from its market card, taps 「買いたいに戻す」 on the bar, and the network
  returns later
- **THEN** no write was waiting after the tap, and the copy is still `want` with
  no purchase date in the database

#### Scenario: The bar goes by itself

- **WHEN** the owner marks bought 「冬の本」 from its market card and 8 seconds
  pass with no tap on the bar
- **THEN** the bar is hidden, the card stays off the market preset, and after
  the next sync the copy is `purchased`

#### Scenario: The bar stays while it has focus

- **WHEN** the owner marks bought 「冬の本」 from its market card, moves focus
  to the bar's 「買いたいに戻す」, and 8 seconds pass
- **THEN** the bar is still shown

#### Scenario: A second mark replaces the bar

- **WHEN** the owner marks bought 「冬の本」 and then 「夏の本」 from their
  market cards within 8 seconds, and taps 「買いたいに戻す」 on the bar
- **THEN** one bar was shown, 「夏の本」's card is back in the market preset,
  and 「冬の本」 stays off it, `purchased` after the next sync

#### Scenario: Clear of the scan button and the home indicator

- **WHEN** the bar is shown on a phone with a home indicator
- **THEN** the bar does not overlap the scan button, its bottom edge is above
  the bottom safe-area inset, and its button's tap area is at least 44 × 44 CSS
  pixels

#### Scenario: Not shown for a mark in 検索

- **WHEN** the owner marks bought a 同人誌 in circle browsing
- **THEN** no undo bar is shown, and the row offers 「買いたいに戻す」
