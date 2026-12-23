# Spec Delta: client/shopping-pwa

## ADDED Requirements

### Requirement: A 同人誌 marked bought is put back to 買いたい

An owned 同人誌 with a `purchased` copy the server knows, in circle browsing and
in title search's results, SHALL offer 「買いたいに戻す」 (English "Back to
Want"). One tap SHALL set that copy to `want` with no purchase date, and SHALL
show it at once: the 同人誌 shows as wanted, with 「購入済みにする」, and its
card returns to the market preset. It SHALL work offline, through the write
queue, and SHALL change the copy only if it is still `purchased` and on no 購入.
A copy that changed elsewhere, or that is on a 購入, SHALL be listed as needing
attention, saying why in the app's language, and SHALL NOT be changed.

When the 「購入済みにする」 write for that copy is still waiting to be sent and
no send is under way, 「買いたいに戻す」 SHALL instead drop that write, so
nothing is sent and the copy shows the status it had before. A 同人誌 still
waiting to be sent, a `shelved` copy and a book copy SHALL NOT offer
「買いたいに戻す」.

#### Scenario: A mistaken tap put right online

- **WHEN** the owner marks bought the `want` copy of 「冬の本」 in circle
  browsing, and later taps 「買いたいに戻す」 on it there
- **THEN** 「冬の本」 shows as 買いたい with 「購入済みにする」 at once, and
  after the next sync the copy is `want` with no purchase date, and no write is
  waiting

#### Scenario: Offered in title search

- **WHEN** the owner searches for 「冬の本」, whose copy is `purchased`
- **THEN** its result offers 「買いたいに戻す」

#### Scenario: Undone before it was sent

- **WHEN** with no network the owner marks bought the `want` copy of 「冬の本」,
  then taps 「買いたいに戻す」 on it, and the network returns later
- **THEN** no write was waiting after the tap, and the copy is still `want` with
  no purchase date in the database

#### Scenario: Undone offline after it was sent

- **WHEN** 「冬の本」's copy is `purchased` in the database, the owner taps
  「買いたいに戻す」 with no network, and the network returns later
- **THEN** one write was waiting until then, and afterwards the copy is `want`
  with no purchase date

#### Scenario: Bought at 会計

- **WHEN** the owner taps 「買いたいに戻す」 on a 同人誌 whose `purchased` copy
  is a line of a 購入 recorded at 会計
- **THEN** after the sync the copy is still `purchased`, and the write is listed
  as needing attention, saying the copy is on a 購入

#### Scenario: Not offered on a shelved copy

- **WHEN** circle browsing shows a 同人誌 whose only copy is `shelved`
- **THEN** it offers no 「買いたいに戻す」
