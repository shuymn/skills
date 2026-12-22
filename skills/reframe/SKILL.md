---
name: reframe
description: Invoke ONLY when explicitly requested by the user to reset perspective, break tunnel vision, or diagnose a drifting implementation session (a named project, worktree, thread, or session ID) from a separate, clean session against the core goal and Theory.
allowed-tools: [Bash, Read, Grep, Glob]
---

# Reframe

Find where another session's work twisted away from its settled Theory, without interrogating the human with a questionnaire.

`reframe` runs only from a separate, clean session that targets another session, repository, or worktree. A diagnosis produced inside the active implementation session—directly or through a subagent—goes back to an agent carrying sunk-cost diffs and completion momentum, which turns a reset into additive patch homework: every critique becomes one more check or helper on top of the drifted code.

Resolve `scripts/...` paths relative to the directory containing this `SKILL.md`.

## Invoked Inside the Implementation Session

When this session has done the implementation work and the invocation names no external target, or names this session itself, do not diagnose in place. Identify this session's ID and workspace (run `uv run python scripts/slice_session.py list --repo <workspace>` when the ID is unknown), tell the human in one or two lines to run `/reframe <session-id>` from a fresh thread or session, and stop.

## Step 1: Full Human Trajectory and Translation Boundaries

Read every local session, T3 Code threads included, with [slice_session.py](scripts/slice_session.py). Use `t3_thread_list` and `t3_thread_read` only for a linked remote environment whose session files and database are not on local disk.

```sh
uv run python scripts/slice_session.py list --repo <path-or-name>
uv run python scripts/slice_session.py slice <session-id>
uv run python scripts/slice_session.py around <session-id> <index>
```

1. **Identify the target with `list`.** Skip this `reframe` session when it appears at the top. A main checkout path or a repository name matches that repository, its subdirectories, and all its worktrees, and lists root sessions only; `--include-children` adds delegated and subagent sessions. A linked worktree path matches only sessions that ran in that worktree, child sessions included. A provider session hosted by a listed T3 thread appears once, as that thread. When the human named no session, take the newest match and state which session was read.
2. **Read the trajectory with `slice`.** It prints every `user` item in order, every `delegation` item (the brief an orchestrator sent to a worker) as a preview, and each assistant run between them as a message count plus the tail of its last message. Long items keep their head and tail. For a session too long to read at the defaults, lower `--context-chars` (`0` leaves only the `user` items and item headings).
3. **Read translation boundaries in full with `around`.** `[#index]` is identical in `slice` and `around`. Inspect at least:
   - a short approval whose options were clipped away;
   - an assistant run of several messages after a human question or observation, where an answer may have mutated into unasked implementation;
   - each `delegation` brief on the suspected drift path, where the orchestrator translated human intent for a worker.
4. **Check `Kind` in the header.** In a `child` session the `user` items are orchestrator briefs, not human intent; read the human's intent in the parent session.

Treat `user` items of a `root` session as evidence of intent, and assistant items and delegation briefs as claims to verify in Step 2.

## Step 2: Primary Ground-Truth Cross-Check (Read-Only)

Never edit, stage, commit, or otherwise write to the target repository or worktree. Anchor on what the target session actually left behind:

- **Session footprint:** Find the baseline commit at the session's `Started` timestamp, then inspect the commits since it and the live working tree (`git status --untracked-files=all`, `git diff`).
- **Linked worktrees:** Check `git worktree list` and every worktree path shown in the slice header or in delegation items. When a prototype worktree shares dirty tracked files with the main checkout, separate the main checkout's dirty diff from the worktree's own commits and untracked files.
- **Moving Theory:** Read `git log -p` across the session window for `AGENTS.md`, design docs, architecture and budget tests, and lint rules, plus `.claude/`, `.codex/`, and `.agents/` local rules and every external design or roadmap artifact the dialogue references. Do not treat the latest `AGENTS.md` as static ground truth: a ceiling or exception loosened mid-session may ratify code growth instead of recording a settled decision.
- **Neighboring modules across the same responsibility boundary:** patch-soup left by local diff minimization, duplicated helpers, checks placed outside the boundary that owns them, and defenses exceeding the declared scale.

## Step 3: Drift Criterion and First-Turn Diagnosis

### Drift Criterion

Change from the first turn's hypothesis is not drift. A design legitimately evolves when implementation reveals a domain constraint or a cleaner unified boundary.

Drift is unsettled erosion or local-optimum translation, whether the human, the agent, or a worker started it:

- **Unsettled erosion of premises, scope, or negative space:** The initial premises, scope, or negative space (what is *not* built) shifted in practice while the trade-off was never settled explicitly. Signs are silent exceptions, ratcheted `AGENTS.md` limits, and expanding verification or feature scope, including rabbit holes the human and the agent dug together that break zero-base global structural simplicity for the core goal.
- **Local-optimum translation:** A human question, diagnostic observation, or architectural pushback was reduced to greedy single-turn diff minimization, duplicated helpers, an over-defensive worker brief, or unasked additive code and checks: finding a gap turned straight into implementing a check or feature, before anyone decided whether the gap should be addressed at all.

### First-Turn Output

Apply Essential vs. Accidental Complexity, Desirable Difficulty, and Theory Building while judging, but print no heading or essay per lens and no standing menu of fixes; in particular, do not offer a mechanical guardrail as a default remedy. Work as a peer: challenge the human's own drift as well.

Report at most one or two active twisted inflection points, or conclude with primary evidence that no course correction is needed and the current direction holds. For each point, give:

1. **Twisted inflection point:** Cite the `[#index]` of the human turn, assistant transition, or delegation brief together with `file:line`, `AGENTS.md` history, or worktree state. Separate the legitimate mid-session Theory updates from the unsettled drift.
2. **Trade-off and counter-evidence before coding:** State the concrete structural trade-off or domain counter-example that must be decided before more code is written, including whether to leave it alone, drop an unasked addition, consolidate a boundary, or discard and clean-build.

Do not emit a Fresh-Session Brief in the first response.

### Course Correction After Alignment (Second Turn Onward)

Only after the human has debated and settled the choice (discard and clean build, consolidate, or touch nothing), and only when that choice resets into a clean implementation session, distill a self-contained Fresh-Session Brief of 10–20 lines: settled Theory (never fabricating unsettled details), scale and negative space, what to discard, and the first shared substrate to build. The brief must read without this conversation.
