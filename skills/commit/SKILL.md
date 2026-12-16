---
name: commit
description: Create local Git commits in logical units when the user requests committing changes.
allowed-tools: [Bash, Read, Grep, Glob]
---

# Commit

Commit only on an explicit request (`/commit` or equivalent). Do not push, create PRs, merge, rebase, or rewrite history. An existing request to commit is authorization; do not require a second approval.

## Interface

- `--english` / `--japanese`: subject language; type and scope remain English. Without either, match recent commit subjects, falling back to English for public repositories and the user's language otherwise.
- `--branch`: create a descriptive `<type>/<descriptive-name>` branch from the current `HEAD` (e.g., `git switch -c`) before staging. Do not switch base branches in place; base-branch isolation belongs to worktrees (`git wt`).

## Theory Gate (Never Fabricate Theory)

Inspect live `git status --short`, `git diff`, `git diff --cached`, recent commit subjects, and untracked files.

Before staging or drafting messages, verify that the intended changes carry a clear, coherent **Theory**—why this structure and boundary solve the problem—grounded in verified code, tests, and conversation:

- Never invent post-hoc rationalizations or dress up muddled diffs with fluent commit subjects.
- If the working tree contains exploratory patch-soup, remnants of abandoned approaches, stacked ad-hoc workarounds, or changes whose rationale cannot be stated honestly from primary evidence, **stop without creating any commits** and escalate to the human: explain what is muddled or unestablished, and propose discarding the changes and clean-building from settled Theory (or clarifying the missing intent) rather than packaging noise into Git history.

## Commit Contract

Preserve unrelated work and pre-existing staging; report excluded files and why. Group coherent changes by purpose and independent revertibility: keep a fix with its regression test, and split unrelated fixes or independently useful refactors. A cross-cutting but inseparable change can be one unscoped commit.

Stage explicit paths, then inspect the full cached diff before each commit. For files containing multiple distinct, well-understood logical changes, read [partial staging](references/examples.md#partial-staging), relative to this skill directory. Do not commit unrelated staged changes just because they are already in the index.

Follow `public-text` principles when the repository is visible to others (write in the author's voice without agent persona or session logs). Use `type(scope): subject` or `type: subject`:
- Types: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `chore`, `build`, `ci`.
- Aim for ~50 characters for the full subject line, with no trailing period. English uses lowercase imperative wording; Japanese uses である調 and katakana for technical terms.
- Scope, if present, names one area.

Run relevant repository checks for the intended changes, reusing valid results when nothing affecting them has changed. Review the staged diff again after any hook modification. Commit each intended unit and verify the resulting commit and remaining status.

## Recovery and Output

- Never silently wipe working-tree files while staging. If index recovery would alter pre-existing staging, ask for direction.
- For hook failures, inspect the error, repair in-scope local issues, validate, and retry. Never bypass hooks; report failures requiring outside scope or user action.
- For signing failures, report the exact error and stop committing without altering signing settings.
- Report commit hashes and subjects, checks performed, and remaining/excluded changes or blockers. Wrap paths/code containing `@` in backticks in reports.
