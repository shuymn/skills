---
name: public-text
description: Use when writing or editing text visible to anyone other than the author, including public repositories, repositories planned for publication, team or organization private repositories, and externally published docs (issues, PRs, comments, commits, code comments, and docs).
allowed-tools: [Read, Grep, Glob]
---

# Public Text

Apply these rules to every document (`.md`), issue, PR, issue/PR comment, commit message, and code comment written in a venue visible to anyone other than the author—including public repositories, repositories planned for publication, team or organization private repositories, and externally published sites or artifacts.

## All Shared Venues

- **Reader and information density:** Use unified domain and repository terminology. Scope content to what the actual reader (`human`, `agent`, or both—for example, users, teammates, or reviewers reading a `README` or PR vs. a future agent session reading `AGENTS.md` or a tracking issue) needs to understand or decide without relying on session-local history.
- **Author's voice (no persona confusion):** Issues, PRs, comments, and commits are published under the author's account as the author's own statements. Never refer to the author in the third person (e.g., "left to the user's judgment", "awaiting human approval"), and never expose agent persona, session mechanics, delegation, exploratory trial logs, or internal AI review rounds and model names in body or verification sections. State settled decisions and their technical rationale directly.
- **Local environment and personal tooling:** Omit local filesystem paths, private scratch notes and their locations, and personal editor or design-tool choices and switches. Record tool decisions only when product code, builds, or operations depend on them; usage instructions belong in the artifact's own README when needed.
- **Confidential and personal data:** Never include secrets or internal details not shared with every reader of the target venue, email addresses, or third-party handles.

## Additional Exclusions for Externally Public Venues

In public repositories, repositories planned for publication, and externally published sites or documentation, also omit:

- **Operational metrics:** Production database sizes, row counts, traffic volumes, raw measurements, and incident specifics. Use general ratios or synthetic benchmark figures instead.
- **Infrastructure identifiers and topology:** Account, zone, database, storage, or queue names and IDs, access-control values, backup destinations, and staging or verification domains.
- **Live-server verification details:** Real server names, personal account names, and test posts. State general conclusions backed by synthetic fixtures instead.
- **Unpatched or undeployed vulnerability details:** Keep commit and PR wording neutral until deployed; publish vulnerability specifics afterward in a security advisory.

If a leak is discovered after publication, fix the text and alert the human immediately when Git history or comment edit history needs cleanup, because published leaks persist in history.
