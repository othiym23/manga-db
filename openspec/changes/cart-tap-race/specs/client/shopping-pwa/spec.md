# Spec Delta: client/shopping-pwa

## MODIFIED Requirements

### Requirement: Putting a copy in the cart

Each card SHALL have a 「カゴに入れる」 button. It SHALL set the copy to
`in cart` only if the copy still has the status the card showed, and the card
SHALL then show 「カゴの中 ✓」 as pressed. Tapping it again SHALL return the
copy to that earlier status, under the same condition. Both SHALL work offline,
through the write queue. A copy whose status changed elsewhere SHALL be reported
as needing attention, and SHALL NOT be changed. A `pending` copy SHALL be able
to go in the cart like any other uncommitted copy (#278): its scan result SHALL
show its card with 「カゴに入れる」, online and offline, while the copy stays on
no list until it is put in the cart. A tap SHALL count when a sync pass redraws
the list between its press and its release.

#### Scenario: Into the cart

- **WHEN** the owner taps 「カゴに入れる」 on a `want` copy
- **THEN** the copy's status is `in cart`, and the card shows 「カゴの中 ✓」

#### Scenario: Out of the cart again

- **WHEN** the owner taps 「カゴの中 ✓」 on a copy that was `queued` before
- **THEN** the copy's status is `queued` again

#### Scenario: Pending copy into the cart

- **WHEN** the owner scans or types the ISBN of a 体現形 whose copy is
  `pending`, online, and taps 「カゴに入れる」 on the result
- **THEN** the copy's status is `in cart`, and the result and the list both
  show 「カゴの中 ✓」

#### Scenario: Pending copy into the cart offline

- **WHEN** the owner, offline, scans or types the ISBN of a 体現形 whose copy is
  `pending` and taps 「カゴに入れる」 on the result
- **THEN** the result and the list both show 「カゴの中 ✓」, the write waits in
  the queue, and the copy's status is `in cart` once the queue is sent

#### Scenario: Changed elsewhere

- **WHEN** the owner taps 「カゴに入れる」 on a card showing `want`, but the
  copy is already `purchased` in the database
- **THEN** the copy stays `purchased`, and the write is listed as needing
  attention

#### Scenario: A tap that spans a redraw

- **WHEN** the owner presses 「カゴに入れる」 on a `want` copy, a sync pass's
  redraw of the list comes due while the owner holds the press, and the owner
  then lets go
- **THEN** the card shows 「カゴの中 ✓」, and the copy's status is `in cart`
