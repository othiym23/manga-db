# Architecture decision records

An ADR records a decision that outlives a single OpenSpec change: a modeling
pattern, a technology choice, a naming policy, a workflow rule. Behavior belongs
in `openspec/specs/`, and industry facts belong in `docs/domain/`. ADRs cite
both rather than restating them.

## Index

| ADR                                                        | Title                                                          | Status                 |
| ---------------------------------------------------------- | -------------------------------------------------------------- | ---------------------- |
| [001](adr-001-manga-database-schema.md)                    | Manga database schema design (§1–§20)                          | Accepted (in progress) |
| [002](adr-002-development-workflow.md)                     | Development workflow: OpenSpec, superpowers, ADRs, domain docs | Accepted               |
| [003](adr-003-manga-megami-architecture.md)                | 漫画女神 architecture and trip-first roadmap                   | Accepted (in progress) |
| [004](adr-004-ncr2018-naming-authority.md)                 | NCR2018 as the naming authority for material taxonomy          | Superseded by 008      |
| [005](adr-005-migrations-and-schema-snapshot.md)           | Migrations as the schema's source, with a generated snapshot   | Accepted               |
| [006](adr-006-normalization-and-nulls.md)                  | Normalization target and the use of nulls                      | Accepted               |
| [007](adr-007-transaction-isolation.md)                    | Serializable transactions by default                           | Accepted               |
| [008](adr-008-naming-authority-and-language.md)            | Naming authority and one language per name                     | Accepted               |
| [009](adr-009-creator-authority-records.md)                | Creator authority records                                      | Accepted               |
| [010](adr-010-doujinshi-authorities-and-stand-ins.md)      | Doujinshi term authorities, stand-in records and loanwords     | Accepted               |
| [011](adr-011-related-works-anthologies-volume-credits.md) | Related works, anthologies and volume-level credits            | Accepted               |
| [012](adr-012-ndl-shared-resource.md)                      | NDL is a shared resource: turns, queue order, shared wait      | Proposed               |

## Conventions

- Filename: `adr-NNN-kebab-title.md`, numbered sequentially and never reused.
- Statuses: `Proposed` → `Accepted` → (`Superseded by ADR-NNN` | `Deprecated`).
  Never delete an ADR. Supersede it.
- ADRs drafted during a change's design step start as `Proposed`, are linked
  from that change's `design.md`, and become `Accepted` at archive.
- ADR-001 is a multi-section record from the original schema design. Amend its
  sections in place while the schema is pre-release. Put new cross-cutting
  decisions in new ADRs.
- Reference ADRs from code as `-- (ADR-NNN §N)`.

## Template

```markdown
# ADR-NNN: Title

**Status:** Proposed **Date:** YYYY-MM-DD **Change:** <openspec change id, if
any>

## Context

What forces are at play? Cite docs/domain files for industry background.

## Decision

What we will do.

## Alternatives considered

- Option — why rejected.

## Consequences

What becomes easier or harder; follow-up work.
```
