# Spec Delta: ingestion/airtable-loaders

## MODIFIED Requirements

### Requirement: NDL authority lookup links 典拠ID only on a sure match

`load:authority` SHALL look up NDL's 典拠ID for each 個人 that has none, as
follows:

- It takes the ISBNs of the 体現形 the 個人 is credited on, directly, through
  their 表現形 and 著作, or through a 著作 in their contents, and SHALL look up
  every one of them, so that a disagreement in any of the 個人's books is found.
- It reads only records catalogued by NDL itself.
- In each record it matches a creator whose name equals the 個人's 優先名称
  after NFKC normalization, ignoring spaces, the comma, and a trailing date
  qualifier on NDL's side (「, 1982-」).
- It SHALL set the 典拠ID only when every matching creator found carries the
  same authority identifier, and that identifier is on no other 個人.
- Every other outcome SHALL go to the review list with what was found.
- It SHALL NOT change a 個人's names or readings. Where NDL's name, reading or
  comma form differs from the 個人's, the difference SHALL be listed for review.
- It SHALL NOT replace an existing 典拠ID.
- When NDL cannot be reached, the run SHALL stop early with a message, and its
  exit status SHALL be unaffected.
- It SHALL remember each 個人's last lookup: when it ran, its outcome (set,
  review, no ISBN to look up, or failed) and the ISBNs it covered.
- It SHALL skip a 個人 whose last lookup ran under 30 days ago and did not fail,
  unless the 個人 is now credited on a 体現形 with an ISBN that lookup did not
  cover. A failed lookup SHALL be retried on the next run. An option SHALL make
  a run look up every 個人 without a 典拠ID, whatever their history.
- A limit on the run SHALL count the 個人 looked up, not those skipped.
- When the 典拠ID it would set is found on another 個人 at the moment of
  writing, it SHALL set nothing for that 個人, list it for review, and go on
  with the run.
- Its summary SHALL count the 個人 skipped as recently looked up.

#### Scenario: A disagreement in a later book prevents the match

- **WHEN** 個人 「山田, J太」 is credited on three 体現形, the NDL records of
  the two oldest name 「山田, J太」 with authority `00960195`, and the third
  names
  「山田, J太」 with authority `00000003`
- **THEN** all three ISBNs are looked up, no 典拠ID is set, and the review list
  shows both identifiers

#### Scenario: A sure match sets the 典拠ID

- **WHEN** 個人 「山田, J太」 is credited on a 体現形 whose ISBN's NDL record
  names creator 「山田, J太」 with authority `00960195`
- **THEN** that 個人's 典拠ID becomes `00960195`

#### Scenario: Conflicting identifiers go to review

- **WHEN** two of a 個人's books give different authority identifiers for the
  matching creator
- **THEN** no 典拠ID is set, and the review list shows both

#### Scenario: A reading difference is reported, not applied

- **WHEN** NDL gives reading 「ヤマダ, Jタ」 for a 個人 whose reading is
  「ヤマダ, ジェイタ」
- **THEN** the 典拠ID is set, the reading is unchanged, and the review list
  shows both readings

#### Scenario: Records from other providers are ignored

- **WHEN** the only record for an ISBN comes from a provider other than NDL's
  own catalogue
- **THEN** no 典拠ID is set from it

#### Scenario: NDL down does not fail the lookup

- **WHEN** NDL does not answer
- **THEN** `load:authority` exits 0 with a message, and no 典拠ID changes

#### Scenario: A date qualifier does not block a match

- **WHEN** NDL names the creator 「吉田, 桃子, 1982-」 with authority
  `00000001`, and the 個人's 優先名称 is 「吉田, 桃子」
- **THEN** the 典拠ID becomes `00000001`, and no name difference is listed

#### Scenario: A person looked up recently is skipped

- **WHEN** a 個人's lookup 10 days ago went to review, and no ISBN has been
  added to their books since
- **THEN** the run makes no request for that 個人, and the summary counts one
  skipped

#### Scenario: A failed lookup is retried

- **WHEN** a 個人's lookup yesterday failed because NDL did not answer
- **THEN** the run looks that 個人 up again

#### Scenario: A new book brings a person back

- **WHEN** a 個人's lookup 10 days ago covered one ISBN, and they have since
  been credited on a second 体現形 with an ISBN
- **THEN** the run looks that 個人 up again, asking about both ISBNs

#### Scenario: A person looked up long ago is looked up again

- **WHEN** a 個人's lookup 31 days ago went to review
- **THEN** the run looks that 個人 up again

#### Scenario: The option ignores the history

- **WHEN** the run is given the option to ignore the history, and a 個人's
  lookup 10 days ago went to review
- **THEN** the run looks that 個人 up again

#### Scenario: The limit counts lookups

- **WHEN** the run's limit is 2, and of the first three 個人 without a 典拠ID
  the first was looked up 10 days ago
- **THEN** the second and third are looked up, and the first is skipped

#### Scenario: A 典拠ID taken meanwhile goes to review

- **WHEN** another writer gives `00960195` to a different 個人 after the run has
  checked that no 個人 holds it, and before the run writes it
- **THEN** no 典拠ID is set for this 個人, the review list says `00960195` is
  already on another 個人, the run goes on, and its exit status is unaffected
