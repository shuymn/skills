---
name: simplify
description: Simplify changed code or specified files without changing behavior when requested for cleanup, deduplication, or remnant removal.
allowed-tools: [Bash, Read, Edit, Write, Grep, Glob, Agent]
---

# Simplify

Simplify internal structure while preserving behavior and public contracts. Prefer clarity over fewer lines; avoid speculative abstractions and stylistic churn.

## Scope

- `--report-only` (or review-only requests): report findings without editing. Otherwise apply in-scope edits directly; commits and PRs remain separate actions.
- Explicit paths target whole files; otherwise resolve targets via [scope.md](references/scope.md), preserving unrelated local edits.

## Rules

- **Never fabricate Theory:** Do not extract shared helpers or types across coincidentally similar code unless verified domain contracts confirm they represent the same concept. If target code is muddled patch-soup whose invariants or intent cannot be established from code, tests, or settled decisions, do not disguise it with cosmetic cleanup—leave it untouched and escalate (proposing intent clarification or discard and clean-build).
- **What to remove:** Dead state, redundant branching, remnants of withdrawn prototypes, avoidable I/O or allocation with practical impact, and redundant prose comments. Express invariants through types, visibility, assertions, and tests; keep only mechanically checked annotations (`SAFETY`, lint reasons, required public API docs) and 1–2 line warnings on external OS/hardware/library quirks. Delete guards or compatibility paths only when code, specs, and tests prove them unreachable or obsolete.
- **Verify:** Run relevant tests, typechecks, and linters without weakening assertions. Report changed paths with reasons, escalated areas, and check results (if nothing merits changing, say so).
