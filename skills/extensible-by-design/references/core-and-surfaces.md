# Core Boundaries, Surfaces, Edges, and State

Decision tests and mechanics for Principles 1, 2, 3, and 7.

## 1. Core vs. Replaceable Built-In vs. Negative Space

### Core Admission Gate
Place a capability in core only when **all** hold:
- Every run requires it with zero plugins installed.
- Delegating it to third parties would break safety, determinism, or data integrity.
- Its contract is stable across teams and deployments.

### Replaceable Built-Ins
Ship an optional first-party capability as a dogfooded replaceable built-in plugin when users benefit from it out of the box, competing implementations exist (e.g., alternative search indexes, protocol bridges, local model runtimes, external tool registries), and the public extension API can express it cleanly:
- **Shadowing semantics:** When a non-replaceable user or third-party plugin registers an identifier owned by a replaceable built-in (e.g., tool, command, or flag), omit the built-in cleanly with a diagnostic warning instead of raising a hard collision.
- **Startup and embedder hygiene:** Lazy-load heavy plugin runtimes on first invocation, default optional capabilities inactive until a trigger activates them, and keep built-in plugins opt-in for embedded SDK callers.
- **Over-extension guard:** If dogfooding a built-in forces core to expose fragile internal hooks that no external author needs, tighten the seam or pull the invariant back into core.

### Negative Space
Record explicitly excluded capabilities (e.g., opinionated workflow modes, multi-process orchestrators, in-process sandboxes) alongside the extension primitive that lets users build them externally. Explicit negative space stops core creep and directs contributors to the right seam.

### Acyclic Substrate Layering
Keep leaf primitives (e.g., schema validators, telemetry interfaces, protocol clients, UI renderers) free of host-app dependencies and ambient global singletons. Inject explicit runtime instances with no-op defaults so lower layers stay independently embeddable and testable.

## 2. Surface Stratification and Mixed Capabilities

Select the lowest rung that expresses the variation:

| Rung | Surface | Execution / Risk | Best Fit | Move Up / Down When |
|---|---|---|---|---|
| 1 | Declarative config & wiring (e.g., typed JSON/YAML/TOML schemas) | Zero code execution; schema-validated; deterministic merge | Static preferences, endpoint tables, feature flags, key remaps | Move up when behavior requires branching logic or runtime state |
| 2 | Presentation & static templates (e.g., semantic theme tokens, parameterized text macros) | Zero arbitrary host execution; strict token/substitution grammar | Visual palettes, export styles, reusable parameterized snippets | Move up when output requires external I/O or conditional computation |
| 3 | Declarative policy & instructions (e.g., rule files, progressive-disclosure skill/playbook bundles) | Steers runtime or agent judgment without altering host invariants | Heuristics, conventions, domain workflows changing faster than releases | Move up when logic requires custom I/O, stateful runtime hooks, or hard enforcement beyond the policy engine's guarantees |
| 4 | Executable plugins (e.g., in-process modules, out-of-process workers, WASM) | Full runtime power; highest API and security cost | Lifecycle hooks, custom backends/protocols, stateful tools, custom UI | Move down when a lower rung covers the variation; move to core only if every run requires it |

### Splitting Mixed Capabilities
When a capability mixes deterministic enforcement with evolving judgment (e.g., linters, validators, policy runners, workflow engines):
- Put parsing, schema checks, bounds enforcement, and side-effecting primitives in a thin executable shell.
- Externalize heuristics, rule sets, and guidance into declarative policy or instruction artifacts.
- Where memory or context is bounded, advertise only compact metadata at startup (e.g., name, trigger description, location) and load full artifact bodies on demand.

### Cohesive Multi-Surface Packages
When users adopt related customizations together (e.g., plugins, templates, themes, and instructions), distribute them as one manifest-driven package with per-surface selective filtering (e.g., include/exclude globs) rather than separate install channels per surface.

## 3. Headless Core and Pluggable Edges

### Execution-Backend Decoupling
Separate domain contracts (e.g., input validation, output formatting, truncation/budgeting, diffing, deterministic result ordering) from side-effecting execution via injectable operations interfaces (e.g., filesystem, process spawn, network, remote daemon). Swapping local execution for remote SSH, container, or micro-VM backends then preserves every domain contract unchanged.

### Single Headless Runtime and Thin Adapters
Drive interactive UI, batch CLI, structured event streams, bidirectional RPC, and in-process SDK consumers from one headless runtime factory:
- **Diagnostics as data:** Return structured diagnostic objects from core service creation instead of printing to console streams or exiting the process.
- **Two-phase rebinding:** When workspace- or session-bound services are replaced, run a synchronous pre-invalidation hook to detach UI listeners before tearing down old services and rebinding the new instance.
- **Open internal model, minimal wire projection:** Keep internal records extensible (supporting plugin-defined custom record types and separate display vs. structured payloads) and project down to minimal wire types only at external boundaries.

### Capability-Degrading UI Port
Expose a single UI port defaulting to a safe no-op implementation for headless and SDK modes:
- Interactive adapters bind full components and overlays.
- RPC adapters bridge blocking prompts (with caller timeout and cancellation signal) and fire-and-forget updates while degrading rich custom widgets to safe no-ops.
- Expose explicit capability flags (e.g., `hasUI`, `mode`) so plugins adapt deterministically.

### Protocol-Channel Isolation
When a CLI or RPC host runs third-party code in-process over `stdio`:
- Reserve raw `stdout` exclusively for protocol frames by redirecting stray library/plugin writes to `stderr` and serializing writes with backpressure handling.
- Use strict unambiguous framing (e.g., LF-only JSONL rather than line readers that split on Unicode line separators inside strings).
- Project streaming wire updates as linear deltas (`O(N)`) instead of repeating cumulative snapshots (`O(N^2)`), keeping full snapshots in-process only.

## 4. Append-Only State vs. Flat Mutable State

Adopt an immutable append-only log with pure projections **only** when the system needs non-linear branching/forking, lossless undo, audit/replay, non-destructive edits, or branch-scoped plugin state. Keep flat mutable state for single-path workflows.

When append-only state is justified:
- **Tree/log entries:** Store immutable records carrying stable identity, parent pointer, timestamp, and entry type (e.g., `id`, `parentId`, `timestamp`, `type`) so branching happens in-place without copying history. Materialize log files lazily on the first durable event, and roll back in-memory pointers if disk append fails.
- **Pure read projections:** Derive working state deterministically from the log (walk active branch -> apply latest checkpoint/compaction entry while preserving the retained tail -> overlay non-destructive omission/replacement entries). Moving the active pointer earlier automatically restores prior state.
- **Namespaced plugin channels:** Offer read-only log inspection and namespaced plugin entry types—separating internal state records (excluded from external/model projections) from payload records (included in projections)—so plugin state inherits branching and replay automatically.
- **Durability trade-off:** Plain append-only logs (with schema auto-migration and corrupt-line skipping) favor simplicity and inspectability at the cost of `O(N)` replay and non-atomic multi-record writes. Escalate to commit-first transactional storage (e.g., embedded transactional DB or WAL) when crash-safe multi-record transactions or concurrent writers are required.
