# Spec Delta

## ADDED Requirements

### Requirement: A person's preferred name and its reading

Each 個人 SHALL have a 優先名称, the name chosen to identify them (NCR2018
#6.1), and a 優先名称の読み, its reading in katakana (NCR2018 #6.1.5). Both are
required.

#### Scenario: Reading must be katakana

- **WHEN** a 個人 is stored with a 優先名称の読み written in hiragana or rōmaji
- **THEN** the write is rejected

#### Scenario: Name and reading are required

- **WHEN** a 個人 is stored without a 優先名称 or without a 優先名称の読み
- **THEN** the write is rejected
