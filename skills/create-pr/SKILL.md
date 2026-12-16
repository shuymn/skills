---
name: create-pr
description: Create or update a GitHub pull request from committed changes when the user requests PR publication.
allowed-tools: [Bash, Read, Grep, Glob]
---

# Create or Update a PR

A request to create or update a PR authorizes the normal branch push and PR write once the Theory Gate passes (draft/review requests do not). Never commit uncommitted work, force-push, rewrite history, or merge.

## Options

- Language: match existing PR/commit history (defaulting to English for new public repositories) unless `--english` or `--japanese` is passed (`--japanese`: ですます調 in prose, noun/plain endings without `。` in bullets).
- `--base=<branch>`: target branch (default: repository default branch, or existing PR base on `--update`).
- `--update`: update the current branch's open PR; stop and report if none exists.

## Theory Gate

Inspect `<base>..HEAD` commits and `<base>...HEAD` against live remote refs (leave uncommitted files untouched; stop if no commits exist).

Self-evident mechanical changes pass directly. For non-trivial changes, never fabricate a `Why` by paraphrasing the diff or inventing post-hoc rationalizations: if the branch carries muddled prototype remnants, contradictory patches, or unestablished behavioral contracts, **stop without pushing or opening/updating the PR** and escalate—naming where the Theory is unclear and proposing to discard and clean-build from settled Theory.

## Publication

Follow `public-text` rules (author's voice, no session/prototype/AI-review logs). Use the repository's PR template when present, otherwise [pr-templates.md](references/pr-templates.md), keeping `Why` focused on chosen boundaries, invariants, and deliberate exclusions rather than diff restatements, and disclosing unrun checks honestly.

On `--update`, inspect the existing PR body first to preserve still-relevant manual context, and summarize the full `<base>...HEAD` range. Push normally (`git push -u <remote> <branch>`), write raw Markdown via `--body-file` (quoted heredoc), re-check remote state before retrying on network timeouts to avoid duplicates, and confirm the resulting PR URL and fields.
