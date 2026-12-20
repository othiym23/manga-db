---
name: tracking-changes-on-github
description:
  Use when a PR for an OpenSpec change has just merged, when the owner asks
  what's next or where the project stands, when a change's Stage is about to
  move, when starting a design that touches a file with open review findings, or
  when the roadmap board (project 8) and the repo seem to disagree, such as a
  closed change issue whose change is still in openspec/changes.
---

# Tracking changes on GitHub

The rules are in `docs/workflow.md` § Tracking on GitHub. This skill adds the
check that catches the board drifting from the repo, and when to run it.

**Core rule:** the repo decides. A change is archived when its folder is in
`openspec/changes/archive/`; until then its change issue is open and its Stage
is short of `archived`, whatever a merge did to the issue.

## The drift check

```bash
mise exec -- python3 .claude/skills/tracking-changes-on-github/drift.py
```

Read-only. It compares `openspec list`, the archive folder, and each board item
that has a **Change** value. One line per mismatch; exit 1 if any.

Run it:

- after every `gh pr merge` of a change's PR, once the merge reads `MERGED`;
- before answering "what's next?" or reporting where the project stands;
- before and after moving a Stage.

Run it from a checkout at current `main`: `jj git fetch`, then check that `@-`
is `main` (`jj log -r @-`), or start from it with `jj new main`. A fetch doesn't
move the working copy, so a fetched checkout can still sit on an old main. A
change that exists only in its workspace is reported as missing from this
checkout: expected before its first PR merges, a problem after.

## Fixing what it reports

| Line says                                                        | Do                                                                                                          |
| ---------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| issue is CLOSED but the change is not archived                   | A squash message closed it. `gh issue reopen N --comment …` naming the PR, then set Stage and Status again. |
| Stage is archived but the change is not in the archive           | Set Stage to the real step (`deploying` once merged and deployed, awaiting archive).                        |
| Stage is X but Status is Y; set Z                                | Set Status to Z (Status follows Stage, so the owner can read the board without asking).                     |
| change is archived but the issue is OPEN / Stage is not archived | Close the issue citing the archive commit; set Stage `archived`.                                            |
| active change with no change issue on the board                  | Find or file the change issue, add it to the board, set Change, Stage and Phase.                            |
| the issue body has no "## Before this closes" checklist          | Write it from `tasks.md`, the gate comments and the sub-issues, as below.                                   |
| Stage is proposed/designed/planned but tasks.md has ticks        | Move Stage, and add the gate comment rule 1 asks for.                                                       |

`tasks.md` on `main` can lag too: if the change is deployed but tasks are
unticked, tick them in the archive PR, and say so in the report.

A deploy step the check can't see (the owner's root steps on euterpe) stays
unknown until the change issue has a "Deployed to euterpe" comment. Say
"unknown", and ask.

## The "Before this closes" checklist

Every open change issue's body starts with `## Before this closes`: one task box
per thing still between the issue and its closing, in order.

- the gates not yet approved (1 to 4), each with where the approval is recorded;
- the plan's task groups, by `tasks.md` number, not task by task;
- each OWNER step on euterpe, with the check that proves it;
- each open sub-issue: fixed, or moved out from under the change issue;
- the archive PR, always last.

Write it when the change issue gets its Change value. Update it in the same turn
as every gate comment, Stage move, merge and deploy report: tick what is proved,
and write "not recorded" or "unknown" beside a box you can't prove. Tick a box
only from evidence (a merged PR, a ticked task, a comment by the owner), never
from inference. The gate comments stay; the checklist is the summary of them.

## The board's views

| View     | Filter                   | Use                             |
| -------- | ------------------------ | ------------------------------- |
| Changes  | `has:change`             | Where each change is (Stage).   |
| Trip     | `milestone:"Japan trip"` | The deadline's critical path.   |
| Findings | `phase:backlog is:open`  | Review findings, by area label. |

Board order is the work order only within `pre-trip` and `next`. Backlog
findings are not ranked.

## Review findings are swept by module

Before designing a change, list the open findings on the files it will touch:

```bash
gh issue list -R othiym23/manga-db --state open --search "volumes.py in:title,body" --json number,title
```

Search each file name and its main function names. In the design, name each hit
as **fixed here** (the PR gets `Fixes #N`) or **left open** with a reason. Don't
start a separate change to fix one finding in a file an open change is already
editing.

## Plan tasks stay in tasks.md

A change's own tasks are never issues or sub-issues. Sub-issues of a change
issue are only what the change found and did not fix.
