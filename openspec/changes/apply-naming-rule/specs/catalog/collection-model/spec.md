# Spec Delta

## MODIFIED Requirements

### Requirement: Format views

The schema SHALL provide views:

- 紙単行本: 体現形 whose キャリア種別 is `冊子` and whose 巻 has edition type
  単行本.
- 電子単行本: 体現形 whose キャリア種別 is `オンライン資料` and whose 巻 has
  edition type 単行本.
- 体現形_冊子: every 体現形 whose キャリア種別 is `冊子`.
- 体現形_オンライン資料: every 体現形 whose キャリア種別 is `オンライン資料`.

Each row SHALL carry its 巻次, 表現形 language, 著作 title, シリーズ, and ISBN.

#### Scenario: Paper and digital releases of one volume

- **WHEN** a 単行本 巻 has one `冊子` 体現形 and one `オンライン資料` 体現形
- **THEN** 紙単行本 and 体現形_冊子 return the first, 電子単行本 and
  体現形_オンライン資料 return the second, and no view returns both

#### Scenario: Other edition types only in the carrier views

- **WHEN** a magazine issue and a 文庫版 巻 each have an `オンライン資料` 体現形
- **THEN** 体現形_オンライン資料 returns both, and 電子単行本 returns neither

### Requirement: Published and owned counts

A run is the 巻 of one 表現形 with one edition type, for example the regular
単行本 or the 文庫版 of the Japanese 表現形. Each run SHALL record 既刊, the
number of volumes published, as an optional value maintained by hand or by
discovery. The schema SHALL expose, per run, 所蔵: the number of distinct 巻
with at least one 個別資料 in an owned status (`purchased`, `shelved`, `boxed`,
or `stored`). 所蔵 SHALL be derived from 個別資料, never stored.

#### Scenario: Owned count derived from copies

- **WHEN** a run has 巻 1–3, where 巻 1 and 2 each have a `shelved`
  個別資料 and 巻 3 has only a `want` 個別資料
- **THEN** that run's 所蔵 is 2

#### Scenario: Duplicate copies count once

- **WHEN** 巻 1 has two `shelved` 個別資料
- **THEN** 巻 1 contributes 1 to 所蔵

#### Scenario: Runs counted separately

- **WHEN** the owner owns all 10 regular 巻 of a 表現形 and 2 of its 文庫版 巻
- **THEN** the regular run's 所蔵 is 10, the 文庫版 run's 所蔵 is 2, and neither
  count includes the other
