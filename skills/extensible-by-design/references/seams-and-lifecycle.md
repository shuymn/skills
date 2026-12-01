# Seams, Composition, and Lifecycle Safety

Decision rules and failure-mode mechanics for Principle 4.

## 1. Hook Composition Semantics

Assign every pipeline seam exactly **one** composition semantic and document deterministic execution order (e.g., plugin load order, then registration order within each plugin).

| Semantic | Return Contract | Typical Use | Required Guardrails |
|---|---|---|---|
| **Observe (notify)** | Return value ignored | Telemetry, notifications, audit trails, cache invalidation | Fail-open; coalesce bursty UI/state notifications asynchronously if handlers can re-enter |
| **In-place mutate** | Handlers modify a shared payload; later handlers see prior edits | Request headers, execution options, argument rewriting | Re-validate mutated payloads against contracts before execution; document load-order sensitivity |
| **Chained transform** | Each handler receives the previous output or wraps via `next()` | Context rewriting, request/response filters, renderers | Enforce host invariants after the chain (e.g., preserve required envelope records; drop stale sibling fields when primary content changes so views stay coherent) |
| **Gate / veto** | First decisive return short-circuits remaining handlers (e.g., `block`, `cancel`, `handled`, `allow`/`deny`) | Policy checks, trust evaluation, input/command interception | Fail-closed on safety gates; provide a separate audit seam if observers must still see vetoed actions |
| **Transactional boundary** | Dedicated boundary emitter exposes draft state/entries; failed post-validation rejects the full draft | Step/turn commit hooks, continuation checks | Exclude boundary events from generic `emit()`; bound continuation flags to prevent infinite loops; state clearly whether storage commit itself is atomic |
| **Last-override wins** | Final non-null decision replaces prior results | Tunable heuristics, scheduling or warming hints | Restrict to non-safety preferences where overriding earlier plugins is expected |

### Dispatch and Completion Discipline
- **Snapshot-on-dispatch:** Copy the registered handler list before iterating so dynamic subscribe or unsubscribe calls inside a handler leave active traversal intact.
- **Separate step completion from settled completion:** Distinguish one low-level execution pass finishing (e.g., `step_end`) from full quiescence after retries, recovery passes, and queued follow-ups drain (e.g., `settled`) so plugins attach to the right boundary.

## 2. Fail-Closed vs. Fail-Open Rules

### Fail-Closed (Propagate Error or Deny Action)
Apply fail-closed handling whenever swallowing a failure would bypass policy or corrupt registrations:
- **Pre-execution safety/policy gates:** Propagate thrown errors and block the gated operation.
- **Backend/execution overrides:** Validate the returned override shape and rethrow on error so a broken override cannot silently fall through to local host execution.
- **Ambiguous trust decisions:** Return untrusted in non-interactive modes when the configured default policy requires confirmation.
- **Plugin initialization:** Treat factory throws as total load failure for that plugin (see transactional registration below).

### Fail-Open (Catch, Emit Diagnostic, Continue)
Apply fail-open handling where availability outweighs a single extension's failure:
- Observation hooks, telemetry emitters, and presentation/rendering transformers (fall back to prior output or built-in renderer).
- Startup discovery of optional declarative artifacts (e.g., templates, themes, rules) and automatic background package sync (warn and skip broken entries while keeping explicit install/update commands exiting non-zero).

## 3. Capability-Segregated Contexts

Split context types by execution phase so illegal operations are unrepresentable rather than passing one omnipotent host handle to every callback:
- **Observer / event context:** Read-only state queries, UI port, cancellation signal, trust query.
- **Execution / tool context:** Adds nested execution primitives that re-enter the full validation and hook pipeline (recording parent-child correlation IDs) rather than calling raw internals.
- **Top-level control / command context:** Exclusively holds lifecycle-mutating actions (e.g., `reload`, `waitForIdle`, workspace/session switch, fork). Withhold these from mid-execution event and tool contexts where invoking them would deadlock an active turn or transaction.

## 4. Surface-Matched Collision Policies

Match conflict resolution to how humans and code address each surface:
- **Critical safety/UX bindings** (e.g., interrupt, exit, submit keys): Hard-reserve in the host; reject plugin claims with a warning.
- **User-invoked commands:** Keep every registered command reachable via deterministic disambiguation suffixes (e.g., `:1`, `:2`) rather than silently dropping collisions.
- **Programmatic identifiers & named resources** (e.g., tools, CLI flags, skills, templates, themes): Canonicalize paths (e.g., symlink `realpath`) to deduplicate identical files; resolve distinct collisions with first-wins plus structured collision diagnostics (e.g., `winnerPath`, `loserPath`). Allow plugins to override built-in defaults explicitly (inheriting unspecified optional built-in slots, e.g., default UI renderers, independently) and let replaceable built-ins step aside when a third-party plugin claims one of their identifiers.
- **Remappable shortcuts & composable pipelines:** Last-wins with warning for non-reserved bindings; middleware chaining (`next()`) for renderers and transformers.

## 5. Transactional Loading, Host Identity, and Reload Loops

### Transactional Registration
Stage registrations, default flags, runtime edits, and event-bus subscriptions in a `loading` state while a plugin's async initializer runs. Commit to `active` only after initialization returns cleanly; on throw, roll back every staged registration and unsubscribe tracked listeners, transitioning the handle permanently to `failed`.

### Host Peer-Module Identity
In in-process plugin ecosystems, unify host SDK imports through virtual modules or loader aliases so plugins share host classes, registries, and `instanceof` checks. Require host SDKs as peer dependencies and emit a diagnostic warning when a plugin bundles duplicate copies.

### Safe Hot-Reload and Stale-Handle Invalidation
For long-lived runtimes supporting live reload:
1. Reject reload while mutually exclusive critical sections (e.g., active streaming, compaction, or commit) are in progress.
2. Emit shutdown hooks with a `reload` reason.
3. Invalidate the outgoing runtime: auto-unsubscribe all tracked event-bus listeners and flip lazy property getters/methods on captured API and context handles so stale closures fail fast with an actionable lifecycle error instead of corrupting the new runtime.
4. Clear module caches, reload config and resources cleanly, rebind dynamic runtime pointers, and emit startup/discovery hooks with a `reload` reason.
5. Treat reload as terminal in the pre-reload call frame; deliver a fresh context object after replacement rather than reusing pre-reload closures.

### Zero-Redeploy Edit-Reload-Verify Loop
- **Interactive / autonomous systems:** Pair explicit hot-reload with a safe two-step handoff when an automated workflow or tool edits its own extensions mid-run—record a reload request and terminate the current step, then dispatch reload once the runtime reaches its settled-idle hook.
- **Batch / CLI / CI systems:** Skip in-process hot-reload; ensure local/workspace edits take effect on the next invocation with no build or release step.
