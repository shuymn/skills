---
name: extensible-by-design
description: Use when auditing a system's extensibility or deciding core-vs-plugin boundaries, customization surfaces, hook and lifecycle contracts, config scopes, or plugin trust models.
allowed-tools: [Read, Grep, Glob]
---

# Extensible by Design

Resolve `references/...` paths relative to the directory containing this `SKILL.md`.

Treat extensibility as a boundary problem: keep core to universal invariants, record excluded features as explicit *negative space*, and expose each variation point through the lowest-power surface that satisfies it. Every core abstraction and public hook carries permanent compatibility cost, so earn it against a concrete variation driver.

## Seven Principles

1. **Minimal substrate, replaceable built-ins** — Keep core to low-coupling leaf primitives and universal, safety-critical invariants, and declare deliberate omissions as *negative space*. Ship optional first-party capabilities as dogfooded replaceable built-in plugins over the public extension API so a third-party registration claiming the same identifier shadows the built-in cleanly without conflict. *Boundary:* keep a capability in core when every run requires it, delegating it breaks safety invariants, or dogfooding it would force unstable internal hooks onto the public API.
2. **Smallest sufficient surface** — Stratify customization by power and execution risk, escalating only when a lower rung cannot express the variation: declarative config/schemas -> presentation/templates -> declarative policy/instructions -> executable code. Split mixed capabilities into a thin executable shell enforcing invariants and declarative policy/instructions loaded on demand. *Boundary:* move to executable code when stretching a static schema would invent an untestable mini-language.
3. **Headless core, pluggable edges** — Decouple domain contracts, validation, and orchestration from execution backends (via injectable operations interfaces) and presentation/I/O (one headless runtime driving pluggable adapters, e.g., interactive, batch, streaming/RPC, or embedded SDK). Return structured diagnostics as data, degrade optional UI ports cleanly to no-ops or protocol bridges, and isolate protocol channels exclusively for wire frames. *Boundary:* keep single-mode leaf utilities direct when they are never embedded, run remotely, or driven headless.
4. **Explicit seams and safe lifecycle** — Expose named pipeline stages with one composition semantic per hook, failing closed on safety/policy gates and failing open on observers and optional discovery. Segregate hook contexts by capability so re-entrant callbacks cannot trigger deadlocking lifecycle transitions, match collision policies to each surface, stage registrations transactionally, invalidate stale handles on teardown, and provide a zero-redeploy edit-reload-verify loop. *Boundary:* keep one-shot linear scripts stateless when there is no long-lived runtime or third-party lifecycle.
5. **Ownership-driven scopes with provenance** — Derive configuration and resource scopes strictly from independent owners and lifecycles (e.g., operator/global, workspace/project, ephemeral invocation). Pin security-, network-, and cost-sensitive settings to trusted scopes, attach canonical provenance and normalized package identity to every loaded resource, and persist shared config concurrently (serialized writes plus dirty-field merging). *Boundary:* keep one flat config source when a single owner controls deployment and runtime overrides.
6. **Honest trust and isolation boundaries** — Separate resource-loading *trust gates* (e.g., whether untrusted external or workspace artifacts auto-load or activate) from *execution isolation* (what running code can read, execute, or reach). In-process plugins share host memory and OS privileges, so enforce real sandboxing at OS, process, container, or VM boundaries rather than in-process allowlists. *Boundary:* trust gates may be omitted when all plugins are first-party, signed, and deployed within the host's own trust domain.
7. **Append-only state with pure projections** — Separate an immutable append-only event or tree log (carrying namespaced plugin records and non-destructive checkpoints/edits) from pure read projections built on demand. *Boundary:* keep flat mutable state when the system requires no branching, lossless undo, audit replay, or branch-scoped plugin state.

## Workflows

### Focused Design Decision

Use when deciding a specific boundary, surface, hook contract, scope model, or trust boundary:

1. Identify the variation driver (who varies it, change cadence, trust level) and the system's runtime shape.
2. Read only the matching reference file(s) from the Reference Map below.
3. Recommend the smallest mechanism that satisfies the driver, name what moves to negative space or a lower surface, and state both its API/maintenance cost and the condition under which the decision should be revisited.

### Full Extensibility Audit

Use when evaluating an existing codebase or architecture design document:

1. **Frame the system** — Inspect the codebase or design doc to map the core runtime, primary loop, existing customization surfaces, trust/isolation boundaries, and hardcoded variation points.
2. **Score all seven principles** — Assign **Strong**, **Partial**, **Missing**, or **N/A** (when the principle's boundary condition excludes the system). For existing systems, ground every score in verified file paths or symbols; for greenfield designs, score **Strong** only when concrete mechanisms (not placeholders) are specified.
3. **Consult targeted references** — Load only the reference file(s) covering **Partial** or **Missing** principles that carry a real variation driver or risk; skip references for **Strong** or **N/A** areas.
4. **Report and prune** — Format the audit using [audit-output.md](references/audit-output.md). Recommend changes only where backed by a demonstrated variation need or concrete risk; assign unjustified mechanisms to explicit negative space.

## Reference Map

- Core admission gates, replaceable built-ins, negative space, surface stratification, headless edges, and append-only vs. flat state: [core-and-surfaces.md](references/core-and-surfaces.md)
- Hook composition semantics, fail-closed vs. fail-open rules, capability-segregated contexts, collision policies, transactional loading, and reload loops: [seams-and-lifecycle.md](references/seams-and-lifecycle.md)
- Scope justification, merge/delta rules, trust pinning, provenance, package identity, concurrent persistence, and trust-gate vs. isolation boundaries: [scopes-and-trust.md](references/scopes-and-trust.md)
- Structured output format for full extensibility audits: [audit-output.md](references/audit-output.md)

## Completion Criteria

Before finishing either workflow, verify every item:

- For full audits, all seven principles are scored with verified evidence or an explicit boundary-condition **N/A** and formatted per [audit-output.md](references/audit-output.md).
- Every recommendation names the concrete mechanism, the variation driver that justifies it, its compatibility or maintenance cost, and the condition where it stops applying or should be revisited.
- Every finding on an existing system cites verified files, symbols, or doc sections read directly in this session.
- Speculative mechanisms without an active owner or variation driver are cut or moved to explicit negative space.
- Every proposed mechanism is expressed in the target system's own modules, types, and terminology.
