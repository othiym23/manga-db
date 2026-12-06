# Development workflow

Last verified: 2026-09-30

How work moves from idea to merged change in this project. The rationale for
this setup is in ADR-002. This document is the operating manual; CLAUDE.md
summarizes it.

## Artifact map

Each kind of knowledge has exactly one home. Before writing anything, decide
which question it answers.

| Question                                        | Home                                           | Produced by                      | Lifetime                          |
| ----------------------------------------------- | ---------------------------------------------- | -------------------------------- | --------------------------------- |
| What must the system do?                        | `openspec/specs/<capability>/spec.md`          | `/opsx:archive` (merging deltas) | Permanent, current truth          |
| What are we changing, and why now?              | `openspec/changes/<id>/proposal.md`            | `/opsx:propose`                  | Archived with the change          |
| What requirements does this change add/alter?   | `openspec/changes/<id>/specs/**/spec.md`       | `/opsx:propose`                  | Merged into specs on archive      |
| How will we build it?                           | `openspec/changes/<id>/design.md`              | superpowers `brainstorming`      | Archived with the change          |
| Exactly which steps, files, and tests?          | `openspec/changes/<id>/plan.md`                | superpowers `writing-plans`      | Archived with the change          |
| How far along are we?                           | `openspec/changes/<id>/tasks.md`               | `/opsx:propose`, then rewritten  | Archived with the change          |
| What did we decide that outlives one change?    | `docs/adrs/adr-NNN-*.md`                       | Hand-written, Claude drafts      | Permanent, superseded not deleted |
| What is left for later, or for the owner?       | GitHub issues, labelled                        | Filed when the work is found     | Closed when done                  |
| How does the Japanese publishing industry work? | `docs/domain/`                                 | Researched, human-curated        | Permanent, revised in place       |
| How do we work here?                            | `CLAUDE.md`, this file, `openspec/config.yaml` | Hand-written                     | Permanent                         |

**Overrides of superpowers defaults.** superpowers saves designs to
`docs/superpowers/specs/` and plans to `docs/superpowers/plans/`. In this
project, both go inside the active OpenSpec change folder instead (`design.md`,
`plan.md`), so every artifact for a change lives and archives together. Never
create `docs/superpowers/`.

**Specs vs. ADRs vs. domain docs.**

- A spec states observable behavior as requirements with scenarios ("the
  importer SHALL convert ISBN-10 to ISBN-13"). It never explains the industry.
- An ADR records a choice between alternatives, with consequences ("we model
  magazines as series because…"). It cites domain docs instead of restating
  them.
- A domain doc explains how the world works, independent of this system
  ("the書籍JANコード's second barcode encodes the Cコード and 本体価格"). It
  never states what the system does.

## When to open an OpenSpec change

Open a change for anything that alters schema DDL, migration behavior, data
ingestion, or the application. Do not open one for:

- Domain-doc research and edits (see [Domain knowledge](#domain-knowledge)).
- ADR edits that don't change behavior.
- Typos, formatting, and workflow-doc edits.
- Exploratory spikes whose code will be thrown away. Use `/opsx:explore`, and
  open a change if the spike turns into real work.

Change IDs are kebab-case verbs: `rename-catalog-identifiers-to-japanese`,
`load-publishers-from-airtable`.

## Lifecycle of a change

Each step ends at a **gate**: Claude stops and the owner reviews before the next
step begins. Do not run two steps in one turn.

### 1. Propose — `/opsx:propose`

Produces `proposal.md` and spec deltas
(`## ADDED|MODIFIED|REMOVED Requirements`, each requirement with at least one
`#### Scenario:`). Before writing, read the relevant `docs/domain/` files and
ADRs, and use glossary terms. Run `openspec validate <id> --strict`.

`/opsx:propose` also generates `design.md` and `tasks.md`. At this step, write
them as stubs: `design.md` lists the decisions already made and the questions
left open, and `tasks.md` is a placeholder. Step 2 replaces `design.md`, and
step 3 rewrites `tasks.md`.

**Gate 1:** owner approves scope and requirements.

### 2. Design — superpowers `brainstorming`

Brainstorm with the proposal and spec deltas as input. Write the validated
design to `openspec/changes/<id>/design.md`, replacing any stub that
`/opsx:propose` created. Record the alternatives you rejected.

If the design makes a decision that will outlive this change (a modeling
pattern, a technology choice, a naming policy), draft an ADR with
`Status: Proposed` and link it from `design.md`.

**Gate 2:** owner approves the design and any proposed ADRs.

### 3. Plan — superpowers `writing-plans`

Write `openspec/changes/<id>/plan.md`. Its `**Spec:**` line points to
`proposal.md` and the spec deltas. The spec deltas are the authority: if the
plan and a delta disagree, fix the plan or reopen Gate 1.

Then rewrite `tasks.md` as a coarse checklist, one item per plan task, each
naming the plan task it maps to (`- [ ] 1.1 Add pgTAP harness (plan Task 1)`).
`tasks.md` is what `/opsx:apply` and `openspec status` track.

**Gate 3:** owner approves the plan.

### 4. Implement — `/opsx:apply` + superpowers execution

1. Create an isolated jj workspace (see [Version control](#version-control-jj)).
2. Execute `plan.md` with superpowers `subagent-driven-development` (or
   `executing-plans` for small plans), following `test-driven-development`:
   failing test first, watch it fail, minimal implementation.
3. Request a code review (`requesting-code-review`) after each task, and act on
   it with `receiving-code-review`.
4. Check off the matching `tasks.md` item only when its behavior is fully
   implemented and tested.

If implementation shows the design or spec is wrong, stop and update the
artifact. Don't work around it in code.

### 5. Verify

Before claiming completion (superpowers `verification-before-completion`):

- Every `#### Scenario:` in the spec deltas has a test that exercises it. List
  the scenario → test mapping in your completion report. This stands in for
  ed3d's test-analyst.
- The full test suite passes, and the schema loads cleanly into a fresh Postgres
  (see CLAUDE.md).
- `openspec validate <id> --strict` passes.

- Work the change leaves for later changes or for the owner is filed as GitHub
  issues (labels such as `deploy`, `loaders`, `post-trip`, `owner`), not kept in
  files in the change folder. `tasks.md` tracks only the change's own plan
  tasks.

**Gate 4:** owner reviews the result.

### 6. Archive — `/opsx:archive`

- Merge the deltas into `openspec/specs/`.
- Move any ADRs this change proposed from `Proposed` to `Accepted`.
- Add `-- (ADR-NNN §N)` pointers in code where an ADR explains a non-obvious
  construct.
- If the change taught us something about the domain, update `docs/domain/`.
- If commands, structure, or conventions changed, update CLAUDE.md and its
  `Last verified` date.

Then finish the work as described in [Version control](#version-control-jj).

## Domain knowledge

`docs/domain/` is the project's industry knowledge base and the source of truth
for Japanese terminology. See `docs/domain/README.md` for the curation rules. In
short:

- Claude researches and drafts. The owner reviews and approves. Drafts carry
  `Status: draft` until approved.
- Every factual claim cites a source. Prefer primary sources: JPO/JPRO, NDL, the
  ISBN agency, publisher and distributor documentation, legislation.
- `docs/domain/glossary.md` is the authority for Japanese identifiers in the
  schema. Before introducing a Japanese table or column name, add the glossary
  row with a source. Never invent a Japanese term.

Research uses `ed3d-research-agents:internet-researcher` (one topic per agent).
For broad surveys, use the `deep-research` skill. Research does not need an
OpenSpec change.

## Version control (jj)

The repo is a **colocated jj repository**. Use jj for all write operations.
Read-only git commands are fine, but never run `git commit`, `git checkout`,
`git rebase`, `git worktree`, or `git stash`.

- **Workspace isolation (overrides superpowers `using-git-worktrees`):** don't
  create git worktrees. Instead, run
  `jj workspace add ../manga-db-workspaces/<change-id> -r main` and work there.
  Remove the workspace with `jj workspace forget <name>`, then delete the
  directory. The owner has consented to workspace creation for implementation
  steps.
- **Describe changes** with Conventional Commit messages (`feat:`, `fix:`,
  `chore:`, `docs:`, `refactor:`, `test:`), scoped where helpful
  (`feat(schema): …`).
- **Finishing (overrides superpowers `finishing-a-development-branch`):**
  1. Squash or arrange the change's commits sensibly.
  2. Rebase onto `main`.
  3. Set a bookmark named `rei/<change-id>`.
  4. **Ask before** running `jj git push` or moving `main` by hand.
  5. Once the owner has asked for the PR (or said to merge), squash-merge it
     (`gh pr merge --squash`) as soon as CI passes.

## Testing

- **Schema:** pgTAP tests, run against a throwaway Postgres 17 container (and
  later the Supabase stack). TDD applies to DDL: write the pgTAP assertion first
  (`has_column`, `col_type_is`, `throws_ok` for CHECK constraints), watch it
  fail, then change the DDL. _The harness doesn't exist yet. It is the first
  change to build._
- **Python:** pytest. Transform logic (Airtable record → row dict) is pure
  functions with unit tests. Loading is tested against the throwaway container.
- **App:** TBD when the app stack is chosen.

## Legacy planning documents

`docs/plans/` predates this workflow and is kept as reference. Don't add new
plans there. New work starts with `/opsx:propose`.
