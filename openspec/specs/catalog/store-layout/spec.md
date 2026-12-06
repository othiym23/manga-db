# catalog/store-layout Specification

## Purpose

Records how a physical 小売店 organizes its stock by floor or section. The app
can then show which wanted volumes are likely found where the owner is standing.

## Requirements

### Requirement: Store sections

A 小売店 SHALL have zero or more sections. Each section SHALL have a floor label
(for example `8F`), a name, and a display order. A section's floor label and
name SHALL be unique within its 小売店.

#### Scenario: Duplicate section rejected

- **WHEN** a second section with the same floor label and name is added to the
  same 小売店
- **THEN** the insert is rejected

### Requirement: Where series and terms are found

A section SHALL be able to list the classification terms and the シリーズ
found in it. A wanted copy SHALL match a section when one of its effective
classification terms is listed for that section, or when any 体現形 of the
wanted copy's 巻 with the same 版表示 is in a シリーズ listed for that section.

#### Scenario: Wanted volumes on a floor

- **WHEN** a section on `8F` lists genre 百合, and the purchase list has wanted
  copies of a 百合 著作 and of a 少年 著作 with no 百合 tag
- **THEN** the section's query returns only the 百合 著作's wanted copies

### Requirement: Layout is editable data

Sections and their lists of what is found in them SHALL be ordinary rows.
Changing a store's layout SHALL need no schema change.

#### Scenario: Move a genre between floors

- **WHEN** 百合 is removed from the `8F` section and added to a `7F` section
- **THEN** the `7F` section's query returns the 百合 wanted copies, and the `8F`
  query no longer does
