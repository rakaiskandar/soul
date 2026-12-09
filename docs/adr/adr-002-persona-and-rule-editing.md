# ADR 002: Edit personas and retain rule revision history

Status: Accepted

## Context

The original Soul graph seeded five personas and let users add rules. Teams needed to tailor a persona's review focus and revise rules as a project changed. An edit also had to preserve the guidance an agent received before the change, so an earlier subtask could still be understood during review.

## Decision

Expose persona and rule management through both the CLI and MCP. Both interfaces call the same management functions inside Soul's existing Relate transaction and file lock.

| Record | Editing behavior | History |
| --- | --- | --- |
| Persona | Users can add a role or edit its lens, tool guidance, and additional rule references. A change advances the persona revision for future dispatches. | Each newly dispatched subtask stores the persona revision, lens, tool guidance, and effective rule text it received. |
| Graph-owned rule | Users can revise the text or scope under the same rule ID. On a scope change, the transaction updates the governing relationships. Retirement excludes the rule from future context. | Each edit links the previous text, scope, revision number, and timestamps through `HAD_REVISION`. Retirement keeps the rule and its history. |
| Pinned or Markdown-derived rule | Soul protects the four pinned starter rules. Edit Markdown-derived rules in their source and run initialization or reimport the skill pack. | The package or source document owns the rule text. |

Persona requirements supplement the repository and directory rules that already apply. A persona tool list guides the host agent. The host controls actual tool permissions.

## Alternatives

- Editing records in place without history would use less storage, while making earlier subtasks hard to audit after a rule or persona changed.
- Creating a new graph identity on every rule edit would preserve each version directly, while requiring persona references and governing relationships to move to the new identity.
- Allowing graph edits to Markdown-derived rules would make them editable from chat, while creating competing versions in the graph and source files. Keeping one source of truth makes recompilation predictable.

## Consequences

- Existing project graphs can use the management commands without rebuilding. Records without a revision number are treated as revision 1.
- The first persona edit fills in the previous persona configuration on older linked subtasks when it is missing. Soul only has complete rule snapshots for tasks dispatched after this feature was added.
- Rule IDs can be used from both the CLI and MCP to inspect the current rule and its history. Persona edits and retirements affect future context as soon as their transactions commit.

## Related

- [ADR 000: Use an embedded graph for Soul's agent memory](adr-000-project-foundation.md)
- [Managing personas and rules](../../README.md#manage-personas-and-rules)
- [Shared management operations](../../src/soul/management.py)
- [Subtask dispatch and snapshots](../../src/soul/db.py)
