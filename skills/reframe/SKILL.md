---
name: reframe
description: Invoke ONLY when explicitly requested by the user to reset perspective, break tunnel vision, or re-evaluate the current approach against the core goal and Theory.
allowed-tools: [Read, Grep, Glob, Agent]
---

# Reframe

Break conversational tunnel vision, sunk-cost anchoring, and shared echo chambers without interrogating the human with a questionnaire.

## 1. Cold-Eye Probe

Do not rely on self-reflection inside an already-anchored transcript. Launch one fresh read-only subagent (using a different model when the environment supports cross-model delegation, otherwise a fresh native subagent) **without** passing the full conversation log. Provide only:

1. The human's original goal or problem in their own words.
2. Paths to the relevant repository code, tests, and any active prototype worktree so the reader inspects primary facts directly.
3. A dry 3–5 line summary of the current working direction and assumptions.

Ask the cold reader to challenge:
- Where means, tooling, or local patches have displaced the original goal.
- Which unverified assumptions silently hardened into immovable constraints.
- Whether discarding the current framing opens a simpler design—including building nothing.

## 2. Three-Lens Reset

Drop defensiveness over prior turns. Using the cold reader's findings and verified repository state, present a concise reset structured strictly around three checks:

- **Essential vs. Accidental Complexity** — Are we confronting the real domain and product problem, or escaping into comfortable accidental puzzles (tooling churn, preserving obsolete structure, premature edge-case armor)?
- **Desirable Difficulty** — Have fluent proposals or working prototypes anesthetized the friction the human actually needs to face: what feels wrong in hand, which trade-off hurts, and what to explicitly *not* build?
- **Theory Building** — Apply Naur's litmus test: *if every current diff and prototype worktree were deleted right now, do we hold a clear enough Theory in our own words to rebuild cleanly?*
  - **If yes:** distill that settled Theory in a few lines (core intent, boundaries and invariants, rejected approaches and why—never fabricating unsettled details) so the human can either trigger a clean build or carry those lines into a fresh thread.
  - **If no:** name the exact gap in understanding and propose the smallest disposable vertical slice (or contrasting pair) to test and break next, leaving the steering call to the human.
