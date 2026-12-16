---
name: simplify
description: Simplify changed code or specified files without changing behavior when requested for cleanup, deduplication, or remnant removal.
allowed-tools: [Bash, Read, Edit, Write, Grep, Glob, Agent]
---

# Simplify

Apply verified internal simplifications while preserving behavior and public contracts. Prefer clarity over fewer lines. Do not add features, speculative abstractions, or stylistic-only churn.

## Mode and Scope

- `--report-only`, or a request to review/propose rather than edit: report findings without edits.
- Otherwise, a cleanup request authorizes in-scope local edits (including tiny adjacent adjustments needed to preserve behavior, reported afterward); material scope expansion requires approval. Commits and PRs are separate actions.
- Explicit file paths are whole-file targets; do not infer scope from unrelated Git changes.
- Without explicit paths, read [scope selection](references/scope.md) relative to this skill directory. Preserve unrelated local edits.

## Never Fabricate Theory

- **No invented abstractions:** Never extract a shared helper or type across coincidentally similar code unless verified domain contracts establish that they represent the same concept and evolve together.
- **No cosmetic polish over muddled code:** If a target area is exploratory patch-soup whose invariants or intent cannot be established from code, tests, or settled decisions, do not guess its intent or disguise the confusion with tidy formatting. Leave that area unedited and escalate to the human—stating what lacks a clear Theory and proposing to clarify intent or discard and clean-build instead.

## Review and Apply

Inspect target code across three lenses:

| Lens | Look for |
| --- | --- |
| Reuse | Existing utilities, types, or constants that replace duplicated logic when their domain contracts genuinely match. |
| Quality & Remnants | Dead state, needless branching, remnants of withdrawn approaches or exploratory scaffolding, and redundant prose comments. Express invariants through types, visibility, assertions, and tests; keep only mechanically checked annotations (`SAFETY`, lint reasons, contract tags, required public API docs) and 1–2 line warnings on external OS, hardware, or library traps. Remove guards or compatibility paths only when specifications, code, and tests prove them unreachable or obsolete. |
| Efficiency | Avoidable computation, I/O, parsing, or allocation with practical impact. Parallelize only when ordering and side effects remain safe. |

Review directly for small scopes; use read-only subagents only when independent areas warrant parallel inspection. Retrieve omitted diff sections rather than assuming truncated context is complete.

Verify each finding against primary code before editing, skip changes whose behavioral equivalence is uncertain, and run relevant tests, typechecks, and linters afterward—repairing regressions caused by this pass without weakening assertions.

## Result

In the user's language, report changed paths and reasons, findings skipped or escalated due to unclear Theory, and validation commands/results. If nothing merits changing, say so; no quota of edits is required.
