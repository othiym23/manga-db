# Tasks: discovery-workers

Each item is one task in `plan.md`, which holds its files, interfaces, tests and
commands.

## 1. Plan

- [x] 1.1 Write `plan.md` and stop at Gate 3

## 2. Implementation

- [x] 2.1 Migration: worker grants and RLS policies, `discovery_harvest`,
      `isbn_lookup_attempt`, `ingest.note_isbn_set`, `ingest.source_of`, the
      `discovery_candidates` view, the corrected `既刊` comment (plan Task 1)
- [x] 2.2 Re-pace the shared NDL client: 30 s spacing, 60/120/240 s backoff,
      Retry-After, give-up, budget, refusals, User-Agent, page size 200 (Task 2)
- [x] 2.3 Report file prefix and the discovery report kinds (Task 3)
- [x] 2.4 Parse NDL OAI-PMH pages from live-captured fixtures (Task 4)
- [x] 2.5 Title matching, edition runs and record classification (Task 5)
- [x] 2.6 Create a discovered volume in one transaction (Task 6)
- [x] 2.7 Harvest `jpro-book` on NDL's clock, with overlap and oversized-window
      splitting (Task 7)
- [x] 2.8 Monthly NDL search sources per followed series (Task 8)
- [x] 2.9 Scheduled ISBN lookup that remembers attempts (Task 9)
- [x] 2.10 The daily run, its report and `mise run discover` (Task 10)
- [x] 2.11 Loader adopts discovered volumes instead of duplicating them
      (Task 11)
- [x] 2.12 Schedule, worker image and compose service on euterpe (Task 12)
- [x] 2.13 Documents, ADR-003 amendment (proposed) and issues (Task 13)

## 3. Verification

- [x] 3.1 Live NDL check, first run, scenario → test mapping, owner deploys
      (Task 14)
