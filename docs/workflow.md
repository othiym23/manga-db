# Development workflow

Last verified: 2026-12-25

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
| What is left for later, or for the owner?       | GitHub issues on the roadmap board             | Filed when the work is found     | Closed when done                  |
| What is next, and where does each change stand? | The roadmap board (see below)                  | Updated as work moves            | Permanent                         |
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

## Tracking on GitHub

The owner should be able to tell where the project stands from GitHub alone. The
GitHub Project **漫画女神 roadmap**
(<https://github.com/users/othiym23/projects/8>) is the source of truth for
priority. Its order is the work order.

**Every open issue** carries:

- **Labels:** exactly one type (`bug`, `enhancement`, `decision`, `chore`), one
  or more areas (`schema`, `loaders`, `deploy`, `discovery`, `app`, `process`),
  `tests` if it concerns tests, and `owner` while it waits on the owner.
- **Board fields:** **Phase** (`pre-trip`, `next`, `post-trip`, `backlog`) and
  **Status** (Todo, In Progress, Done). Status is how the owner reads where the
  project stands without asking, so it is set in the same turn as the change
  that moves it: In Progress once work on the issue starts (a change issue past
  `proposed`, or an issue a change in `implementing` or later names as fixed
  here), Done when it closes.
- A **milestone** when it has a real deadline (for example "Japan trip", due
  2026-12-24). Phase `pre-trip` and the Japan trip milestone go together: an
  issue gets both or neither, in the same turn (the drift check reports one
  without the other).

Severity is not a label: it follows from Phase, board order and milestone. An
issue holds one problem or decision, never a list of them.

**Every OpenSpec change** has one **change issue**: the issue that motivated it,
or a new one filed before `/opsx:propose`. Two more board fields apply only to
change issues:

- **Change:** the change id, which is also the workspace and bookmark name.
- **Stage:** `proposed` → `designed` → `planned` → `implementing` → `verifying`
  → `deploying` → `archived`. `verifying` waits on the owner's Gate 4 review;
  `deploying` waits on the owner's root steps on euterpe. Label the issue
  `owner` while it waits on either. Status follows Stage: `proposed` is Todo,
  `designed` through `deploying` is In Progress, `archived` is Done; the drift
  check reports a mismatch.

The rules:

1. When the owner approves a gate, move Stage and comment on the change issue
   with the date and a link to the approved artifact, in the same turn.
2. Anything a change finds and does not fix in the same task becomes its own
   issue at once, labelled, with a Phase, and a **sub-issue** of the change
   issue. Nothing deferred lives only in an SDD ledger or a review report.
3. The implementation PR closes the sub-issues it fixes (`Fixes #N` for each)
   and says "Part of #N" for the change issue. The archive PR closes the change
   issue. An open change issue means the change is not finished.
4. What to do next is the highest board item in the current Phase that is not
   Done; for a change issue, its Stage says which step. This order holds within
   `pre-trip` and `next`; backlog items are not ranked.
5. The repo decides a change's state: it is archived when its folder is in
   `openspec/changes/archive/`. After merging a change's PR, and before saying
   what's next, run the drift check in the `tracking-changes-on-github` skill
   and fix what it reports. A squash merge can close a change issue early.
6. Backlog review findings are fixed by module. A change's design lists the open
   findings on the files it will touch, and says which it fixes and which it
   leaves open.
7. An open change issue's body starts with a `## Before this closes` checklist:
   the gates still to pass, the remaining task groups, each owner step on
   euterpe, each open sub-issue, and the archive PR last. Update it with every
   gate comment, Stage move, merge and deploy report.

The board has three saved views besides the full table: **Changes** (items with
a Change value), **Trip** (the "Japan trip" milestone) and **Findings** (open
backlog items).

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

- Work the change leaves for later or for the owner is filed as GitHub issues,
  sub-issues of the change issue (see
  [Tracking on GitHub](#tracking-on-github)), not kept in files in the change
  folder. `tasks.md` tracks only the change's own plan tasks.

**Gate 4:** owner reviews the result.

- **Glossary rows the change adds or edits.** Before Gate 4, Claude appends a
  "Glossary verification (Gate 4)" section to the change issue's body: one task
  checkbox per `unverified` row the branch adds or changes (compared with
  `main`), each followed by a small table of the row's definition, source and
  kind, and the schema identifiers that use it. A checkbox can't go inside a
  table, because GitHub won't tick it there. The owner ticks each term once
  verified, and comments on any to change. Claude then flips exactly the ticked
  rows to `verified` on the branch. If a row's wording changes after its tick,
  Claude keeps the tick and tells the owner. The change merges only once every
  listed row is ticked or left `unverified` with a note in the PR.

### 6. Archive — `/opsx:archive`

- Merge the deltas into `openspec/specs/`.
- Move any ADRs this change proposed from `Proposed` to `Accepted`.
- Add `-- (ADR-NNN §N)` pointers in code where an ADR explains a non-obvious
  construct.
- If the change taught us something about the domain, update `docs/domain/`.
- If commands, structure, or conventions changed, update CLAUDE.md and its
  `Last verified` date.

Then finish the work as described in [Version control](#version-control-jj).

**The light path.** For a small change, typically operational or UI polish,
whose design is a few decisions rather than an architecture, the owner may
approve the proposal, spec deltas, a short design.md and tasks.md together, with
no plan.md. Gates 1–3 become one approval, recorded on the change issue (Stage
goes straight to `planned` or `implementing`). Gate 4, the scenario → test table
and the archive are unchanged. The owner chooses the light path; Claude may
suggest it.

**Two changes modifying one requirement.** A MODIFIED requirement is copied
whole into the delta and replaces the main spec's text when it is archived. If
two active changes modify the same requirement, whichever archives second
silently drops the first's text and scenarios. Before archiving the second,
rebase its MODIFIED block onto the archived text: keep both changes' sentences
and scenarios, and reword any scenario the other change contradicts.
(2026-12-22: till-safety and triage-robustness both modify "The app reopens on
新刊 when it was shown last".)

**Duplicate scenario headings after an archive.** An ADDED requirement's
scenario may repeat a heading already in the main spec, which markdownlint
refuses (MD024). After `openspec archive`, run `mise run check`; rename the new
scenario in the main spec and the archived delta, and update the test docstrings
that cite it (#542).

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
  2. Rebase onto `main`. A conflict in `app/shop/sw.js` is almost always
     VERSION: don't resolve it by taking one side whole, since main's side drops
     the branch's PRECACHE entries. Take the branch's file, then run
     `mise run shop:version` (#541).
  3. Set a bookmark named `rei/<change-id>`.
  4. Push the bookmark and open its PR without asking. **Ask before** moving
     `main` by hand. The hook `.claude/hooks/check-before-push.sh` runs
     `mise run check` before any push from Claude and refuses the push while it
     fails.
  5. Squash-merge the PR (`gh pr merge --squash`) as soon as CI passes, without
     asking. The OpenSpec gates still stop for the owner.

## Working habits

These hold in every session, on the laptop or in the cloud.

### With the owner

- Number every gate question and recommend an answer to each. A bare "approved"
  takes all the recommendations. A reply applies only to the change it names.
- Put what the owner needs in the reply itself; tool output isn't visible to
  them.
- Give commands to paste one per line, with no `\` continuations.
- Size estimates by the real work, without padding.
- Don't propose a fix that needs Supabase Studio, or a chore the owner must
  remember. Propose an in-app action or a worker job.
- Name things as the app's screen shows them (title, ISBN, state label, button),
  never by database id.

### Fix now or file

- Fix a small review finding before merge when it is in code the branch already
  touches. File an issue only for what needs the owner's call, needs a design,
  or is outside the branch.
- Search open and closed issues first, and comment on an existing one rather
  than file a duplicate.
- An issue stands alone: what, where it was seen, the evidence, and the owner's
  own words.

### Pushing and merging

- `mise run check` must have exited 0 on the exact tree being pushed. After the
  push, read the branch's CI before calling it green.
- A PR branch may be force-pushed.
- Before merging, bring the PR up to date with `main` and wait for CI again.
  Write the squash message yourself.
- Never put close, fix or resolve next to the number of an issue that must stay
  open: GitHub closes it even from "doesn't fix #N".

### Code and tests

- To show that a regression test fails first, disable only the fix, not whole
  files.
- Prefer an assertion in an existing test to a new test that builds the same
  world.
- An API shape read from source or docs is a hypothesis until a live reply
  confirms it.
- Sort any directory walk whose order matters.

### Outside services and a public repo

- Make no request to Amazon or a publisher's site without the owner's OK, and
  never disguise the client. Log a new refusal in
  `docs/domain/source-access.md`.
- Commit nothing secret, no tailnet name, no owner art and no real cover images.
  The same goes for issues and PRs.

## Cloud sessions

A cloud session works from a fresh clone, away from the owner's laptop. The
lifecycle, gates and tracking rules above apply unchanged. This section covers
only what differs. (Checked from a cloud session on 2026-12-25.)

**It can** write proposals, designs and plans; implement; run most checks and
tests; push a branch; open and merge PRs; and edit issues. GitHub work goes
through `gh api` (REST), because `gh pr` and `gh issue` are refused.

**It can't**, so it leaves these for a laptop session:

- **Deploy or smoke-test.** `deploy:*` needs the private network, the owner's
  credentials and the owner's root steps. Merged is not live: leave the change
  issue open, and list the deploy and smoke-test steps in its
  `## Before this closes` checklist.
- **Read or move the board.** Its GitHub access has no Projects API, so
  `drift.py` fails too. Cloud work is tracked in plain issues and PRs: keep the
  issue half of each tracking rule (gate comments, labels, sub-issues, the
  checklist) and leave the board alone. Don't claim to know the board order; ask
  the owner what is next.
- **Run the loaders or NDL lookups.** The Airtable credentials and the database
  aren't reachable from there.
- **See private files.** The owner's icon art, the Airtable dumps in `data/` and
  `.env` are not in the clone.

**What works differently:**

- **superpowers is installed per machine.** `.claude/settings.json` enables it
  but doesn't install it. If its skills aren't listed, follow the same steps by
  hand: brainstorm into `design.md`, write `plan.md`, test first, review each
  task, verify. No gate is skipped.
- **git replaces jj** where jj isn't installed, on the branch the session was
  given instead of a `rei/<change-id>` bookmark or a workspace. Everything else
  in [Version control](#version-control-jj) still holds.
- **Tools.** The push hook needs `mise run check` to pass, so set the tools up
  first. mise may be missing (`npm install -g mise`, then `mise trust`), and may
  not be able to fetch every pinned tool. Then run
  `mise settings set auto_install false` and
  `mise settings set task.run_auto_install false`, and install the OpenSpec CLI
  with npm and actionlint with `go install`, at the versions in `mise.toml`.
  Docker tests need `dockerd` started first.
- **CI is the authority.** Say which checks ran only there, and don't call a
  change verified until they pass.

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
