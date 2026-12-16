---
name: commit
description: Create local Git commits in logical units when the user requests committing changes.
allowed-tools: [Bash, Read, Grep, Glob]
---

# Commit

Commit only on an explicit request (`/commit` or equivalent). Do not push, create PRs, merge, rebase, or rewrite history. An existing request to commit is authorization; do not ask again.

## Options

- `--english` / `--japanese`: subject language (type and scope stay English). Without either, match recent commit history, falling back to English for public repositories.
- `--branch`: create `<type>/<descriptive-name>` from current `HEAD` (`git switch -c`) before staging. Do not switch base branches in place; base isolation belongs to worktrees (`git wt`).

## Theory Gate

Inspect `git status --short`, `git diff`, `git diff --cached`, recent commit subjects, and untracked files.

Self-evident mechanical changes (typos, version bumps, formatting, straightforward config tweaks) need no elaborate rationale. However, when non-trivial changes cannot be explained honestly from verified code, tests, or conversation without **fabricating Theory** (post-hoc rationalizing exploratory patch-soup, abandoned remnants, or contradictory workarounds), **stop without committing** and escalate—stating what is muddled and proposing to clarify intent or discard and clean-build instead.

## Grouping and Staging

- Preserve unrelated work and pre-existing staging; report excluded files and why.
- Group by purpose and independent revertibility (keep a fix with its test; split unrelated fixes or standalone refactors). Stage explicit paths and verify `git diff --cached` before each commit. For multi-change files, use [partial staging](references/examples.md).
- Follow `public-text` rules in shared repositories (author's voice, no agent/session narration). Format subjects as `type(scope): subject` or `type: subject` (~50 chars target, no trailing period; lowercase imperative in English; である調 with katakana technical terms in Japanese).
- Run relevant checks for staged changes without bypassing hooks; repair in-scope hook failures and re-check the staged diff. Stop and report exact errors on out-of-scope hook or signing failures without altering signing config.
