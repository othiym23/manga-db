# Spec Delta

## MODIFIED Requirements

### Requirement: Name as credited

The name printed for a 個人 on a 体現形 SHALL be recorded once per 体現形 and
個人, whatever roles that 個人 holds there. It is recorded as 著者名 (the name
as printed) and 著者名の読み (its reading). The reading SHALL be katakana only,
in JPRO's form (`docs/domain/bibliographic-data.md`). A printed name SHALL be
rejected unless the 個人 is credited on that 体現形, on its 表現形, on its
著作, or on a 著作 in its 巻's contents. When no printed name is recorded, the
個人's 優先名称 and its reading apply.

The schema SHALL expose each 体現形's derived credits: those of its 巻, except
credits on another 体現形 of the same 巻. Each SHALL carry the printed name
recorded for that 体現形 and 個人, or else the 個人's 優先名称 and its reading.

#### Scenario: Pen name in an anthology

- **WHEN** an anthology 体現形 prints a contributor under a pen name, and the
  contribution 著作 credits that 個人
- **THEN** the printed name is returned for that 体現形, and the 個人's other
  credits and 体現形 still show their 優先名称

#### Scenario: One printed name for several roles

- **WHEN** one 個人 is credited on a 体現形's 著作 as both 著者 and 美術制作者
  and a printed name is recorded for that 体現形
- **THEN** exactly one printed name is stored, and both credits report it

#### Scenario: Printed name needs a credit

- **WHEN** a printed name is recorded for a 個人 who is not credited on that
  体現形, its 表現形, its 著作 or its contents
- **THEN** the write is rejected

#### Scenario: Printed reading is katakana only

- **WHEN** a printed name is recorded with 著者名の読み 「ユー 35」
- **THEN** the write is rejected, and 「ウミコ」 is accepted

#### Scenario: A special edition's credit stays on its own 体現形

- **WHEN** a 巻 has a 通常版 and a 特装版 体現形, and only the 特装版 credits a
  装丁者
- **THEN** the 特装版's derived credits include the 装丁者, and the 通常版's do
  not
