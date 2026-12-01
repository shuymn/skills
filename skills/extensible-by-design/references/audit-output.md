# Extensibility Audit Output Format

Use this structure for full extensibility audits. Ground every cell and finding in verified code paths, symbols, or design-doc sections inspected in the current session.

## System Frame

- **Core runtime:** What runs with zero extensions enabled
- **Primary loop:** Main execution, request, or interaction lifecycle
- **Existing surfaces:** Current config, template/presentation, policy/instruction, and executable plugin mechanisms
- **Trust & isolation model:** Current resource-loading gates and execution boundaries
- **Hardcoded variation points:** Behavior currently fixed in core that faces real variation pressure

## Principle Scorecard

Rate each principle **Strong**, **Partial**, **Missing**, or **N/A** (when the principle's boundary condition excludes this system).

| # | Principle | Rating | Verified Evidence |
|---|---|---|---|
| 1 | Minimal substrate, replaceable built-ins | | |
| 2 | Smallest sufficient surface | | |
| 3 | Headless core, pluggable edges | | |
| 4 | Explicit seams and safe lifecycle | | |
| 5 | Ownership-driven scopes with provenance | | |
| 6 | Honest trust and isolation boundaries | | |
| 7 | Append-only state with pure projections | | |

## Findings and Recommendations

Order by highest architectural leverage. Include only changes justified by a demonstrated variation driver or concrete risk.

For each item:
- **Gap / risk:** Concrete coupling, missing seam, or unsafe lifecycle/trust behavior (with verified evidence)
- **Variation driver:** Who varies this, how often, and under what trust level
- **Recommended mechanism:** Concrete change expressed in this system's own architecture and terminology
- **API & maintenance cost:** Compatibility surface added and the condition where the mechanism stops applying

## Explicit Negative Space

List capabilities intentionally excluded from core (and any proposed abstractions deliberately cut for lacking a variation driver), paired with the lower surface or extension seam that covers them instead.
