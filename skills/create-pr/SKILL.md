---
name: create-pr
description: Create or update a GitHub pull request from committed changes when the user requests PR publication.
allowed-tools: [Bash, Read, Grep, Glob]
---

# Create or Update a PR

## Interface and Routing

- Language: match existing PR and commit history in the repository (defaulting to English for new public repositories), unless overridden by `--english` or `--japanese`. With `--japanese`, keep code identifiers and proper nouns unchanged; use ですます調 in paragraphs and plain or noun-ending bullets without final `。`.
- `--base=<branch>`: select the target branch (default: repository default branch, or existing PR base on `--update`).
- `--update`: update the open PR for the current branch. If none exists, report that; do not create one.

For publication mechanics, read [publish.md](references/publish.md). If no repository PR template applies, read [pr-templates.md](references/pr-templates.md). Resolve references relative to this skill directory.

## Theory Gate (Never Fabricate Theory)

Resolve the repository, head branch, and remote base ref before writing. Inspect all commits in `<base>..HEAD` and the full PR diff `<base>...HEAD` (committed changes only; leave uncommitted work untouched). If there are no commits to propose, report that without publishing.

Before pushing or writing a PR, verify that `<base>...HEAD` reflects a clear, coherent **Theory**:
- Never fabricate a `Why` through post-hoc rationalization or by paraphrasing what the diff does.
- If the branch is muddled—carrying exploratory prototype remnants, contradictory patches, unverified guesswork contracts, or changes whose underlying design rationale and boundaries cannot be stated honestly from verified evidence—**stop without pushing or creating/updating the PR** and escalate to the human: identify where the Theory is unclear or broken, and propose discarding the branch/worktree to clean-build from settled Theory rather than shipping rationalized noise.

## Shared Contract

A request to create/update a PR authorizes the normal branch push and PR write once the Theory Gate passes; do not ask again. A request only to draft or review does not authorize publication. Do not commit uncommitted work, force-push, rewrite history, merge, or change unrelated PRs.

Follow `public-text` rules: write in the author's own voice for an external reader without session history, prototype trial logs, or internal AI review rounds. Use a short, specific title (imperative in English). Cover what changed, **why** (the chosen design boundary, invariants, and any notable rejected alternatives or deliberate scope exclusions—never a line-by-line diff restatement), and verification actually performed (disclosing unrun checks or limits honestly).

Follow the repository's PR template when present, removing empty optional sections only when permitted by that template. Pass raw Markdown without backslash-escaping backticks; for `gh`, use `--body-file` written via a quoted heredoc, and wrap `@`-prefixed tokens in backticks.

After publication, confirm the PR URL, base, title, and body, and report the URL, whether created or updated, and any verification limits.
