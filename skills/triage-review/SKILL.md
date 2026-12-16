---
name: triage-review
description: Verify and triage AI review suggestions from pasted feedback or a GitHub PR. Not for general code review or explaining a single comment.
allowed-tools: [Bash, Read, Edit, Write, Grep, Glob, WebSearch]
---

# Triage AI Review

- **Input:** Use pasted suggestions directly; for a PR URL/number (or current branch PR with no argument), collect AI reviewer comments via [pr-feedback.md](references/pr-feedback.md), excluding human comments. Read [pr-replies.md](references/pr-replies.md) only when explicitly asked to post replies. Triage never authorizes commits, pushes, or replies on its own.

## Classify Without Fabricating Theory

Verify each claim against current code, call sites, contracts, tests, and version-matched primary docs:
- Never invent unverified "by-design" rationales to dismiss a valid question when code, tests, and settled decisions do not establish that intent.
- Never invent unapproved behavioral contracts or stack ad-hoc patches onto muddled code just to silence a warning.

Classify deduplicated findings into four buckets:
1. **Verified & in-scope:** Confirmed defect against current contracts/intent → apply fix when edits are requested and run relevant checks without weakening assertions.
2. **Out of scope / over-defensive:** Technically true in isolation, but outside current scope or guarding impossible states → decline honestly on scope grounds.
3. **Missing or muddled Theory (escalate):** Exposes an undecided contract or structural mismatch where a local patch would compound confusion → do not patch or invent an excuse; escalate to the human (proposing clarification or clean rebuild).
4. **Incorrect / already handled:** Contradicted by verified code, tests, or primary docs.

Report applied fixes with paths/evidence, declined or incorrect items with reasons, escalated items, and check outcomes.
