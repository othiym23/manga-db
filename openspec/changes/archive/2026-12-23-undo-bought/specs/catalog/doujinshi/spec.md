# Spec Delta: catalog/doujinshi

## ADDED Requirements

### Requirement: A 同人誌 copy's purchase status is undone in one call

A function SHALL take a 個別資料 id and set that copy from `purchased` to `want`
with no purchase date, in one call. It SHALL refuse, writing nothing:

- a copy that is not a 同人誌's, or does not exist;
- a copy that is a line of a 購入;
- a copy in any status but `purchased` or `want`, naming its status.

A copy already `want` with no purchase date SHALL be answered as a repeat,
writing nothing, so a resent call does no harm.

#### Scenario: A purchased 同人誌 copy is put back

- **WHEN** the function is called for a `purchased` 同人誌 copy with a purchase
  date and on no 購入
- **THEN** the copy is `want` with no purchase date, and the answer says it was
  not a repeat

#### Scenario: A repeat changes nothing

- **WHEN** the function is called twice for the same copy
- **THEN** the second call succeeds, says it was a repeat, and leaves the copy's
  modified time as the first call set it

#### Scenario: Refused for a copy on a 購入

- **WHEN** the function is called for a `purchased` 同人誌 copy that is a line
  of a 購入
- **THEN** the call is refused, and the copy and the 購入 are unchanged

#### Scenario: Refused for a copy changed elsewhere

- **WHEN** the function is called for a 同人誌 copy that is `shelved`
- **THEN** the call is refused naming `shelved`, and the copy is unchanged

#### Scenario: Refused for a book copy

- **WHEN** the function is called for a `purchased` copy of a 体現形
- **THEN** the call is refused, and the copy is unchanged
