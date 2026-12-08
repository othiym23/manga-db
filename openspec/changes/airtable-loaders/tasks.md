# Tasks: airtable-loaders

One item per task in `plan.md`. Check an item only when its behavior is
implemented and tested.

- [x] 1.1 `superseded` status; owned set defined once in `is_owned` (plan
      Task 1)
- [x] 1.2 `ingest` load ledger; harness and dump cover `ingest` (plan Task 2)
- [x] 2.1 Loader package skeleton: config, report, retry, CLI, mise tasks (plan
      Task 3)
- [x] 2.2 Ledger writer that keeps Postgres edits (plan Task 4)
- [x] 2.3 出版社 and store loaders on the ledger (plan Task 5)
- [x] 2.4 レーベル, 著者 and access points (plan Task 6)
- [x] 2.5 作品: works, expressions, runs, discovery seeds (plan Task 7)
- [x] 2.6 ISBN recovery from URLs (plan Task 8)
- [x] 2.7 Volume planning: editions, copies, merges, novelizations, credits
      (plan Task 9)
- [x] 2.8 Volume writing and the full `load` command (plan Task 10)
- [x] 2.9 Covers and label marks in Storage (plan Task 11)
- [x] 2.10 NDL ISBN lookup with review list (plan Task 12)
- [x] 3.1 Docs, owner procedure, follow-up issues, full verification, scenario
      map (plan Task 13)

## Scenario to test map

Test files are in `tests/load/` unless a path is given. The collection-model
scenarios carry `-- Scenario:` comments in the pgTAP file; the cover scenarios
need Storage and run in the stack test (`pytest -m stack`).

- A copy can be marked superseded: `supabase/tests/150_superseded.test.sql`
- Owned count derived from copies: `supabase/tests/150_superseded.test.sql`
- Duplicate copies count once: `supabase/tests/150_superseded.test.sql`
- Runs counted separately: `supabase/tests/150_superseded.test.sql`
- Superseded copies count as owned: `supabase/tests/150_superseded.test.sql`
- A Japanese volume loads into all five levels:
  `test_load_volumes.py::test_japanese_volume_all_five_levels`,
  `test_volume_plan.py::test_japanese_volume_resolves`
- An English volume loads under the English 表現形:
  `test_load_volumes.py::test_english_volume_under_english_expression`,
  `test_volume_plan.py::test_english_volume_language`
- A `duplicate` with a twin is a second copy: `duplicate`,
  `test_volume_plan.py::test_duplicate_with_twin_is_copy_two`,
  `test_load_volumes.py::test_twin_copies_numbered`
- A `duplicate` without a twin is a superseded edition: `duplicate`,
  `test_volume_plan.py::test_duplicate_without_twin_is_superseded`,
  `test_load_volumes.py::test_superseded_is_own_edition`
- A light novel's creators load with their roles:
  `test_volume_plan.py::test_ln_creators_have_roles`,
  `test_load_volumes.py::test_light_novel_credits_have_roles`
- A novelization is its own 著作:
  `test_volume_plan.py::test_novelization_is_own_work`,
  `test_works.py::test_novelization_is_own_work`
- Two records for the same 体現形 are two copies:
  `test_volume_plan.py::test_same_isbn_two_copies`,
  `test_load_volumes.py::test_same_isbn_is_two_copies`
- A volume with no レーベル is skipped and reported:
  `test_volume_plan.py::test_no_label_is_skipped`
- An edition in the volume title sets the edition type:
  `test_volume_plan.py::test_edition_marker_in_volume_title`,
  `test_load_volumes.py::test_edition_in_volume_title_adds_its_run`
- A special edition is a separate 体現形:
  `test_volume_plan.py::test_tokusoban_is_separate_edition`,
  `test_load_volumes.py::test_special_edition_shares_the_volume`
- A listed English edition name sets the edition type:
  `test_volume_plan.py::test_listed_english_edition`,
  `test_volume_plan.py::test_collectors_title_is_not_an_edition`
- Colliding access points get qualifiers:
  `test_access_points.py::test_access_point_collision_gets_qualifier`,
  `test_works.py::test_colliding_work_access_points`,
  `test_people.py::test_colliding_people_in_batch`
- Access points are stable across re-runs:
  `test_works.py::test_access_points_stable_across_reruns`,
  `test_people.py::test_access_points_stable_across_reruns`
- A volume without an edition statement is 通常版:
  `test_volume_plan.py::test_no_edition_statement_is_tsujoban`
- Role-less creators load as unknown credits:
  `test_volume_plan.py::test_manga_creators_are_unknown_once`,
  `test_load_volumes.py::test_credit_unknown_once`
- A 完全版 作品 without an original becomes its own 著作:
  `test_works.py::test_kanzenban_without_original_becomes_own_work`
- A 新装版 作品 joins its original:
  `test_works.py::test_shinsoban_joins_its_original`
- A re-run with no changes is a no-op:
  `test_ledger.py::test_rerun_without_changes_is_noop`,
  `test_load_end_to_end.py::test_end_to_end_rerun_is_noop`
- An Airtable fix reaches an untouched row:
  `test_ledger.py::test_airtable_fix_reaches_untouched_row`,
  `test_load_volumes.py::test_airtable_title_fix_reaches_work`
- An edit in the app survives a re-run:
  `test_ledger.py::test_edit_in_postgres_survives`,
  `test_load_volumes.py::test_status_edit_survives`
- A new Airtable record is added on re-run:
  `test_ledger.py::test_new_record_is_inserted_on_rerun`,
  `test_load_volumes.py::test_new_volume_on_rerun`
- A row deleted in the app stays deleted:
  `test_ledger.py::test_row_deleted_in_postgres_stays_deleted`,
  `test_load_volumes.py::test_deleted_copy_stays_deleted`
- Load state lives with the database:
  `test_ledger.py::test_state_lives_in_database`
- A record deleted from Airtable is reported, not deleted:
  `test_ledger.py::test_gone_record_is_reported`,
  `test_load_volumes.py::test_airtable_deletion_reported`
- The publisher and store loaders follow the same rule:
  `test_publishers.py::test_publisher_edit_survives_rerun`,
  `test_stores.py::test_store_edit_survives_rerun`
- An Amazon ISBN-10 becomes the ISBN-13:
  `test_isbn.py::test_amazon_isbn10_becomes_13`,
  `test_isbn.py::test_normalize_matches_database`
- A non-ISBN ASIN yields nothing:
  `test_isbn.py::test_non_isbn_asin_yields_nothing`
- Conflicting URL ISBNs go to review: `test_isbn.py::test_conflicting_urls`,
  `test_load_volumes.py::test_url_isbn_conflict_reported_once`
- A single match sets the ISBN: `test_ndl.py::test_single_match_sets_isbn`,
  `test_ndl.py::test_single_match_sets_isbn_in_db`
- Several candidates go to review:
  `test_ndl.py::test_several_candidates_go_to_review`,
  `test_ndl.py::test_several_candidates_go_to_review_in_db`
- An ISBN already in use is not reused:
  `test_ndl.py::test_isbn_in_use_is_not_reused`,
  `test_ndl.py::test_isbn_in_use_is_not_reused_in_db`
- Light novels are looked up too:
  `test_ndl.py::test_light_novels_are_looked_up`,
  `test_ndl.py::test_decide_on_light_novel_fixture`
- NDL down does not fail the load: `test_ndl.py::test_ndl_down_does_not_fail`,
  `test_ndl.py::test_ndl_down_exit_status_is_zero`
- A cover is stored and linked:
  `tests/deploy/test_stack.py::test_cover_stored_and_linked`
- A re-run does not duplicate images:
  `tests/deploy/test_stack.py::test_rerun_does_not_duplicate_images`,
  `test_storage.py::test_store_same_bytes_is_one_object`
- A series page becomes a source:
  `test_works.py::test_series_page_becomes_source`
- A geoblocked host is flagged: `test_works.py::test_geoblocked_host_is_flagged`
- Same 巻次, different titles is a merge:
  `test_volume_plan.py::test_same_kanji_different_titles_is_merge`,
  `test_load_end_to_end.py::test_merge_fails_run`
- A bundle with the same ISBN is a second copy:
  `test_volume_plan.py::test_bundle_same_isbn_is_copy`
- An unresolved parent company fails the run:
  `test_publishers.py::test_unresolved_parent_fails_run`
- --allow-skips lets a run with skips pass:
  `test_report.py::test_skips_fail_unless_allowed`,
  `test_publishers.py::test_merge_or_skip_fails_the_run_unless_allowed`
- A serialization failure is retried:
  `test_db.py::test_retry_serializable_retries_40001`,
  `test_db.py::test_retry_recovers_from_a_real_serialization_failure`
- Credentials stay out of the output:
  `test_cli.py::test_credentials_stay_out_of_output`
