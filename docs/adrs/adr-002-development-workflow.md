# ADR-002: Development workflow — OpenSpec, superpowers, ADRs, domain docs

**Status:** Accepted **Date:** 2026-09-30

## Context

The project is resuming after about six months of inactivity, with a wider
scope: Japanese identifiers, a finished Airtable migration, industry standards,
and a portfolio app. One human maintains it, and agents do most of the
implementation. It is also an experiment in finding a sustainable workflow for
that setup.

Four kinds of knowledge need homes: required system behavior, durable design
decisions, Japanese publishing-industry knowledge, and the step-by-step work of
each change. Without clear boundaries, agents duplicate material across
documents, and those documents drift apart.

## Decision

1. **OpenSpec** (CLI pinned in `mise.toml`, `spec-driven` schema) owns
   requirements. Living specs are in `openspec/specs/`, and changes in
   `openspec/changes/`.
2. **superpowers** (`superpowers@claude-plugins-official`, enabled at project
   scope) owns design and execution: brainstorming, planning, TDD,
   subagent-driven development, code review, and verification. Its design and
   plan outputs are redirected into the active OpenSpec change folder
   (`design.md`, `plan.md`).
3. **ADRs** in `docs/adrs/` record decisions that outlive a single change.
4. **`docs/domain/`** holds human-curated industry knowledge with cited sources.
   Its `glossary.md` is the authority for Japanese terminology and schema
   identifiers.
5. **jj workspaces** replace git worktrees. superpowers' git-specific skills are
   overridden in `docs/workflow.md`.

The procedure is in `docs/workflow.md`.

## Alternatives considered

- **ed3d-plan-and-execute instead of superpowers.** The owner has used it
  extensively. Its strengths: research-grounded design plans, phased
  implementation plans loaded just in time, a strict code-review gate, a
  test-analyst agent, and `.ed3d/` guidance files. It was rejected for this
  project for two reasons. It is not actively maintained and has drifted from
  the current Claude Code harness. And its design-plan phase duplicates
  OpenSpec's proposal and design artifacts, which would mean two design
  documents per change. `ed3d-research-agents`, `ed3d-session-reflection`, and
  `ed3d-extending-claude` remain enabled because nothing replaces them.
  `ed3d-plan-and-execute` and `ed3d-hook-skill-reinforcement` are disabled at
  project scope.
- **Both plugins at once.** Rejected. It duplicates the brainstorming, TDD, and
  worktree skills, and the two sets of bootstrap instructions compete.
- **superpowers alone, with no OpenSpec.** Rejected. superpowers' design docs
  are per-feature snapshots with no living, merged statement of system behavior,
  and a portfolio project benefits from a readable, current spec.
- **Plans in `docs/superpowers/plans/`** (superpowers' default). Rejected in
  favor of co-locating plans with their change, so that archiving a change
  archives its whole history.

## Consequences

- Each change produces proposal, spec deltas, design, plan, and tasks. That is
  heavy for small fixes, so `docs/workflow.md` lists exemptions.
- `tasks.md` duplicates `plan.md` at coarse grain. This is accepted, because
  OpenSpec's status and apply tooling read `tasks.md`.
- ed3d's test-analyst is replaced by a required scenario → test mapping at
  verification. That is weaker, but cheap. OpenSpec's optional `verify` workflow
  (enable with `openspec config profile`) is the upgrade path.
- If superpowers merges jj support (upstream PR #1138), revisit the
  version-control overrides in `docs/workflow.md`.
- The plugin scoping is per project. If the workflow proves itself here, promote
  it to user scope.
