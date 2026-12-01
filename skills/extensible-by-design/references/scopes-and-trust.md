# Ownership Scopes, Provenance, and Trust Boundaries

Decision tests and mechanics for Principles 5 and 6.

## 1. Deriving Scopes from Real Ownership

Start with the minimum scopes that map to active owners; add a configuration or resource tier (e.g., enterprise, org, team, repo, user, local) only when a distinct owner and lifecycle actually govern it.

### Scope Justification Checklist
For every scope in the design, specify:
1. **Owner:** Who writes and reviews it (e.g., machine operator, repository maintainers, current invocation caller).
2. **Lifecycle:** Persistence boundary and cleanup trigger (e.g., user profile, checked-in workspace, ephemeral CLI run).
3. **Trust tier:** Whether this scope sits inside or outside the operator's trust boundary.
4. **Merge rule:** Exact precedence and composition behavior against adjacent scopes.

### Merge, Delta, and Hierarchy Mechanics
- **Precedence merge:** Deep-merge structured settings objects across scopes (e.g., global < workspace/project < explicit CLI/env overrides), with workspace resources collected before global ones when local definitions should win named collisions.
- **Replacement vs. delta semantics:** Support additive/subtractive deltas (e.g., `+item` / `-item`) alongside full-list replacement for inherited lists, and allow a lower-scope package entry (e.g., workspace/project) to act as a selective enable/disable filter delta over an already-installed higher-scope copy rather than loading a duplicate.
- **Ancestor walk hygiene:** When traversing ancestor directories for hierarchical policy or context files, detect linked worktrees or nested repository boundaries explicitly so parent-repo files are not double-loaded.

### Trusted-Scope Pinning
Enforce security-, trust-, network-, update-, and cost-sensitive settings exclusively from trusted operator/global scope in code (ignoring untrusted lower-scope overrides, e.g., workspace or tenant settings), covering settings such as:
- Default trust policy
- Proxy or egress routing URLs
- Self-update or package-installer commands
- Background spend, pre-warming, or telemetry exfiltration toggles

### Concurrent-Safe Persistence
When multiple processes or manual human edits can touch shared configuration, serialize writes (e.g., file locking or optimistic concurrency) and track dirty fields/nested keys so persistence re-reads committed state and merges only modified fields instead of overwriting concurrent edits.

## 2. Canonical Provenance and Normalized Package Identity

### First-Class Provenance
Attach one canonical provenance object (e.g., `path`, `source`, `scope`, `origin` such as package vs. top-level, `baseDir`, plus synthetic identifiers for built-ins and inline definitions) to every loaded plugin, command, tool, template, theme, and policy artifact. Use this single structure across diagnostics, collision reports, and UI attribution instead of ad-hoc path inspection.

### Normalized Package Identity
Canonicalize package coordinates across registries, VCS URLs (normalizing protocol differences like SSH vs. HTTPS and ignoring branch/ref suffixes), and resolved local paths (e.g., symlink `realpath`). Normalized identity prevents duplicate loading across scopes and makes workspace overrides or filter deltas deterministic.
- **Pinned vs. ephemeral specs:** Treat exact versions, commits, and tags as pinned; cache ephemeral/floating specs locally and fall back to the cache when offline.
- **Dynamic resource discovery:** Expose an explicit post-startup discovery seam when plugins need to register additional declarative resources, attaching full provenance to every contributed path.

## 3. Honest Trust Gates vs. Execution Isolation

Keep resource-loading trust and runtime execution isolation explicitly separate in both implementation and documentation:

| Mechanism | Controls | Cannot Guarantee |
|---|---|---|
| **Resource-loading trust gate** | Whether untrusted external or workspace artifacts (e.g., local plugins, project packages, tenant apps/webhooks, fork-PR scripts, config) auto-load or activate | Cannot restrain an already-loaded in-process plugin or shell tool from reading host memory, environment secrets, or files |
| **Execution isolation boundary** | What running code can read, write, spawn, or contact over the network | Cannot prevent prompt/policy injection or supply-chain compromise inside the trusted host process |

### Two-Pass Trust-Gated Bootstrap
When operator-installed plugins themselves evaluate workspace trust (e.g., organization allowlists or signature verifiers):
1. **Pass 1 (pre-trust):** Force untrusted state, load only trusted operator/CLI plugins while deferring optional built-ins that workspace config might disable, and run the trust gate.
2. **Pass 2 (post-trust):** Reuse preloaded plugin instances without re-executing their factories, then load trusted workspace plugins and enabled built-ins in canonical order and apply replaceable-built-in omission.

### Document Pre-Trust and Always-Loaded Surfaces
Audit and document any workspace file read *before* trust resolves (e.g., storage path pointers) or loaded *regardless* of trust (e.g., repository instruction/context files that create an injection surface). Treat un-gated workspace text as untrusted input rather than trusted control logic.

### Real Isolation Boundaries
In-process plugins share full host process memory and OS privileges; enforce real execution isolation at one of two boundaries rather than relying on in-process path checks or allowlists:
- **Local OS/runtime boundary:** OS user/namespace isolation, container, WASM runtime with explicit capabilities, or micro-VM.
- **Split control plane and execution plane:** Keep credentials, orchestration, and policy on the trusted host while delegating side-effecting tool operations over an operations interface to an isolated local or remote worker.
