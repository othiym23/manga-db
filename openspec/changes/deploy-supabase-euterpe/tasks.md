# Tasks

One item per task in `plan.md`. The plan is the authority for steps and tests.

- [x] 1. anon gets nothing, and the harness enforces it
- [x] 2. authenticated, the second factor, isolation and the worker login
- [x] 3. CLI-compatible migration runner
- [x] 4. Storage setup (buckets and aal2 policies)
- [x] 5. Storage consistency check
- [x] 6. Nightly backup with 14-day retention
- [x] 7. Smoke test and owner MFA enrollment
- [x] 8. The compose stack, proven locally
- [x] 9. Deploy to euterpe (owner runs root steps)
- [x] 10. Documents and issues

## Scenario → test map

"Smoke" names a check in `scripts/deploy/smoke.py`. Each runs in
`tests/deploy/test_stack.py` against the local stack, and ran live on euterpe on
2026-12-06 (9/9 PASS).

| Spec       | Scenario                                    | Test                                                                          |
| ---------- | ------------------------------------------- | ----------------------------------------------------------------------------- |
| api-access | Catalogue read refused                      | `140_api_access.test.sql`; smoke `anon cannot read 体現形`                    |
| api-access | ISBN lookup refused                         | `140_api_access.test.sql`                                                     |
| api-access | New table left open to anon fails the check | `test_db_tasks.py::test_anon_check_names_open_table`                          |
| api-access | Purchase list visible when signed in        | `140`; smoke `aal2 reads purchase_list`                                       |
| api-access | Triage a discovered copy                    | `140`                                                                         |
| api-access | ISBN lookup shows ownership                 | `140`; smoke `aal2 runs isbn_lookup`                                          |
| api-access | Sign-up refused                             | smoke `sign-up refused`                                                       |
| api-access | Owner signs in                              | `test_stack.py::test_aal2_token_and_storage` (aal2 after TOTP verify)         |
| api-access | Password-only session refused               | `140`; smoke `aal1 cannot read 体現形`                                        |
| api-access | Password-only session cannot read Storage   | `test_storage_setup.py::test_aal1_cannot_read_objects`; `test_stack.py`       |
| api-access | SMS factor refused                          | smoke `sms factor refused`                                                    |
| api-access | Role can log in                             | `140`                                                                         |
| api-access | No password in migrations                   | `test_db_tasks.py::test_no_password_in_migrations`                            |
| api-access | Isolation seen through the API              | smoke `requests run serializable`                                             |
| api-access | Worker sessions default to serializable     | `140`                                                                         |
| deployment | Only new migrations run                     | `test_migrate.py::test_only_new_migrations_run`                               |
| deployment | A failing migration stops the run           | `test_migrate.py::test_failing_migration_stops_run`                           |
| deployment | Missing object reported                     | `test_storage_check.py::test_missing_object_reported`                         |
| deployment | Orphaned object reported                    | `test_storage_check.py::test_orphaned_object_reported`                        |
| deployment | Retention                                   | `test_backup.py::test_retention`                                              |
| deployment | Healthy deployment passes                   | `test_smoke.py::test_all_pass_exits_zero`; `test_stack.py`; live run (Task 9) |
| deployment | Anonymous leak fails                        | `test_smoke.py::test_anon_read_leak_fails`                                    |
