# Spec Delta

## MODIFIED Requirements

### Requirement: A person's preferred name and its reading

Each 個人 SHALL have a 優先名称, the name chosen to identify them (NCR2018
#6.1), and a 優先名称の読み, its reading (NCR2018 #6.1.5). Both are required.
The reading follows NDL's rules (`docs/domain/bibliographic-data.md`):

- it SHALL consist only of katakana (with ー and ・), Latin letters, Arabic
  numerals, spaces and symbols;
- it SHALL contain at least one katakana character;
- hiragana and kanji SHALL be rejected.

A name with a family/given structure SHALL be written as family name, 「, 」
(comma and one half-width space), given name. This applies to the 優先名称, its
reading and its ローマ字読み形 alike. A name without that structure is written
as one unit. Each of the three SHALL contain at most one 「, 」, and all three
SHALL contain the same number.

Title readings (著作, 表現形, シリーズ) SHALL remain katakana only.

#### Scenario: Reading may keep Latin letters and digits

- **WHEN** a 個人 is stored with 優先名称 「山田, J太」 and reading
  「ヤマダ, Jタ」, or with 優先名称 「マポロ3号」 and reading 「マポロ 3ゴウ」
- **THEN** the write succeeds

#### Scenario: Reading needs a katakana character

- **WHEN** a 個人 is stored with 優先名称 「FLOWERCHILD」 and reading
  「FLOWERCHILD」
- **THEN** the write is rejected, and the reading 「フラワーチャイルド」 is
  accepted

#### Scenario: Reading must be katakana

- **WHEN** a 個人 is stored with a 優先名称の読み written in hiragana, or
  containing kanji
- **THEN** the write is rejected

#### Scenario: Name and reading are required

- **WHEN** a 個人 is stored without a 優先名称 or without a 優先名称の読み
- **THEN** the write is rejected

#### Scenario: Comma form must be consistent

- **WHEN** a 個人 is stored with 優先名称 「龍, 幸伸」, reading 「タツユキノブ」
  and romaji 「Tatsu, Yukinobu」
- **THEN** the write is rejected, because the reading has no 「, 」 while the
  other two have one

#### Scenario: Malformed separators are rejected

- **WHEN** a 優先名称の読み contains `,` without a following space, a full-width
  `，`, or two 「, 」 separators
- **THEN** the write is rejected

#### Scenario: Title readings stay katakana only

- **WHEN** a 著作 is stored with a reading containing a Latin letter or a comma
- **THEN** the write is rejected

## ADDED Requirements

### Requirement: Romaji display form

The schema SHALL give each 個人's ローマ字読み形 in display form: a name in
comma form 「Surname, Givenname」 is shown as 「SURNAME Givenname」, and a name
without a comma is shown unchanged. The display form SHALL be computed from the
stored value, not stored.

#### Scenario: Surname in capitals

- **WHEN** a 個人 has ローマ字読み形 「Katsuragi, Hajime」
- **THEN** its display form is 「KATSURAGI Hajime」

#### Scenario: One-word name unchanged

- **WHEN** a 個人 has ローマ字読み形 「Kuzushiro」
- **THEN** its display form is 「Kuzushiro」
