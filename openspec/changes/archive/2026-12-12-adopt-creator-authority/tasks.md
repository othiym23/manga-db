# Tasks

One item per task in `plan.md`. Gate 1 approved 2026-12-08; Gate 2 approved
2026-12-11.

- [x] 1. ADR-009, glossary rows, schema re-check
- [x] 2. Migration 1: name readings, 典拠ID, romaji display
- [x] 3. Migration 2: 個人と個人との関連
- [x] 4. Migration 3: サークル and 個人_サークル
- [x] 5. Migration 4: 体現形_著者名, credit triggers, views
- [x] 6. Pure name rules (`names.py`)
- [x] 7. Trimmed fields; 著者 loader uses the name rules
- [x] 8. Pen names load as 個人と個人との関連
- [x] 9. サークル step
- [x] 10. SRU transport and parser
- [x] 11. `load:authority`
- [x] 12. Documentation and full verification

## Scenario → test mapping

Every `#### Scenario:` in the four spec deltas, with the test that covers it as
built (2026-12-11). pgTAP files are in `supabase/tests/`; pytest files are in
`tests/load/`. pgTAP tests are named by their description string.

| Delta             | Scenario                                           | Test                                                                                                                                          |
| ----------------- | -------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| collection-model  | Reading may keep Latin letters and digits          | 010: `Reading may keep Latin letters and digits: ヤマダ, Jタ is accepted` and `…: マポロ 3ゴウ is accepted`                                   |
| collection-model  | Reading needs a katakana character                 | 010: `Reading needs a katakana character: FLOWERCHILD is rejected` and `…: フラワーチャイルド is accepted`                                    |
| collection-model  | Reading must be katakana                           | 010: `Reading must be katakana: hiragana is rejected` and `…: kanji is rejected`                                                              |
| collection-model  | Name and reading are required                      | 010: `Name and reading are required: 優先名称` and `…: 優先名称の読み`                                                                        |
| collection-model  | Comma form must be consistent                      | 010: `Comma form must be consistent: a reading without 「, 」 beside two with one is rejected`                                                |
| collection-model  | Malformed separators are rejected                  | 010: `Malformed separators: a comma without a following space is rejected`, `…: a full-width comma is rejected`, `…: two 「, 」 are rejected` |
| collection-model  | Title readings stay katakana only                  | 010: `Title readings stay katakana only: a Latin letter is rejected` and `…: a comma is rejected`                                             |
| collection-model  | Surname in capitals                                | 010: `Surname in capitals: Katsuragi, Hajime displays as KATSURAGI Hajime`                                                                    |
| collection-model  | One-word name unchanged                            | 010: `One-word name unchanged: Kuzushiro displays as Kuzushiro`                                                                               |
| creator-authority | Two pen names linked                               | 170: `listing A's linked names returns B`, `listing B's linked names returns A`, `the view carries the 関連指示子`                            |
| creator-authority | A pair is linked once                              | 170: `the reversed pair is rejected by the least/greatest unique index`                                                                       |
| creator-authority | No self-link                                       | 170: `a self-link is rejected by the distinct CHECK`                                                                                          |
| creator-authority | A creator in two circles                           | 170: `the first circle lists the 個人 as a member` and `the second circle lists the same 個人 as a member`                                    |
| creator-authority | A circle stands alone                              | 170: `a サークル with no members and no 同人誌 is accepted`                                                                                   |
| creator-authority | Circle reading follows the name rules              | 170: `an empty circle reading is rejected` and `a circle reading without katakana is rejected`                                                |
| creator-authority | A circle in use cannot be deleted                  | 170: `a circle with members cannot be deleted (RESTRICT)`                                                                                     |
| creator-authority | A 典拠ID is unique                                 | 010: `典拠ID is unique: a duplicate is rejected`                                                                                              |
| creator-authority | A malformed 典拠ID is rejected                     | 010: `典拠ID malformed: a prefixed value is rejected`                                                                                         |
| credits           | Pen name in an anthology                           | 040: the three `Pen name in an anthology: …` tests                                                                                            |
| credits           | One printed name for several roles                 | 040: the three `One printed name for several roles: …` tests                                                                                  |
| credits           | Printed name needs a credit                        | 040: the three `Printed name needs a credit: …` tests                                                                                         |
| credits           | Printed reading is katakana only                   | 040: `Printed reading is katakana only: ユー 35 is rejected` and `…: ウミコ is accepted (credited on the 表現形)`                             |
| credits           | A special edition's credit stays on its own 体現形 | 040: the four `A special edition's credit stays on its own 体現形: …` tests                                                                   |
| airtable-loaders  | An NDL-form reading loads                          | `test_people.py::test_ndl_form_reading_loads`                                                                                                 |
| airtable-loaders  | Historical kana are read as pronounced             | `test_people.py::test_historical_kana_converted`                                                                                              |
| airtable-loaders  | Comma form is derived from the romaji              | `test_people.py::test_comma_form_derived`                                                                                                     |
| airtable-loaders  | A one-word romaji stays one unit                   | `test_people.py::test_one_word_romaji_one_unit`                                                                                               |
| airtable-loaders  | An undecidable split is skipped                    | `test_people.py::test_undecidable_split_skipped`                                                                                              |
| airtable-loaders  | A combined pen-name record is skipped              | `test_people.py::test_combined_record_skipped`                                                                                                |
| airtable-loaders  | Inconsistent comma form is skipped                 | `test_people.py::test_inconsistent_comma_skipped`                                                                                             |
| airtable-loaders  | A one-sided 別名 link loads once                   | `test_people.py::test_one_sided_link_loads_once_and_rerun_adds_nothing`                                                                       |
| airtable-loaders  | A circle without members loads                     | `test_circles.py::test_circle_without_members_loads`, `test_circle_without_members_loads_alone`                                               |
| airtable-loaders  | A member circle without a reading is skipped       | `test_circles.py::test_member_circle_without_reading_is_skipped`, `test_skipped_circle_loads_no_membership`                                   |
| airtable-loaders  | A disagreement in a later book prevents the match  | `test_authority.py::test_conflict_in_a_later_book_goes_to_review`, `test_every_isbn_is_looked_up`                                             |
| airtable-loaders  | Labels sharing an imprint name load separately     | `test_labels.py::test_labels_sharing_an_imprint_name_load_separately`, `test_twin_split_by_a_spine_text_edit_on_rerun`                        |
| airtable-loaders  | A label without spine text is skipped              | `test_labels.py::test_label_with_imprint_name_but_no_spine_text_is_skipped`                                                                   |
| airtable-loaders  | A sure match sets the 典拠ID                       | `test_authority.py::test_sure_match_sets_id`                                                                                                  |
| airtable-loaders  | Conflicting identifiers go to review               | `test_authority.py::test_conflicting_ids_review`                                                                                              |
| airtable-loaders  | A reading difference is reported, not applied      | `test_authority.py::test_reading_difference_reported`                                                                                         |
| airtable-loaders  | Records from other providers are ignored           | `test_authority.py::test_other_providers_ignored`                                                                                             |
| airtable-loaders  | NDL down does not fail the lookup                  | `test_authority.py::test_ndl_down_exits_zero`                                                                                                 |
| airtable-loaders  | A date qualifier does not block a match            | `test_authority.py::test_date_qualifier_matches`                                                                                              |
