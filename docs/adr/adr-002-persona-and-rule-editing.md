# ADR 002: Edit personas and retain rule revision history

Status: Accepted

## Context

The original Soul graph seeded five personas and let users add rules. Teams needed to tailor a persona's review focus and revise rules as a project changed. An edit also had to preserve the guidance an agent received before the change, so an earlier subtask could still be understood during review.

## Decision

Store editable project personas and custom rules in `.soul/config.json`, the versioned project source of truth. CLI and MCP management operations update this JSON and compile it into Relate under Soul's existing transaction and file lock. Users can also edit the JSON directly; the next synchronization reconciles the graph.

| Record | Editing behavior | History |
| --- | --- | --- |
| Project persona | Users can add or edit the role, lens, tool guidance, extra rule references, and active state in JSON or through CLI/MCP. | Prior persona values are kept in JSON history; each dispatched subtask snapshots the persona revision and effective context it received. |
| Project custom rule | Users can revise text/scope or retire it in JSON or through CLI/MCP. A scope change updates governing relationships. | Prior text, scope, revision and timestamps are retained in JSON history and graph revision nodes. |
| Pinned or Markdown-derived rule | Soul protects the four pinned starter rules. Edit Markdown-derived rules in their source; the next synchronization compiles the change. | The package or source document owns the rule text. |

Persona requirements supplement the repository and directory rules that already apply. A persona tool list guides the host agent. The host controls actual tool permissions.

## Alternatives

- Editing records in place without history would use less storage, while making earlier subtasks hard to audit after a rule or persona changed.
- Creating a new graph identity on every rule edit would preserve each version directly, while requiring persona references and governing relationships to move to the new identity.
- Allowing graph edits to Markdown-derived rules would make them editable from chat, while creating competing versions in the graph and source files. Keeping one source of truth makes recompilation predictable.

## Consequences

- Existing project graphs are exported to `.soul/config.json` on first synchronization. Existing records without a revision number are treated as revision 1.
- The first persona edit fills in the previous persona configuration on older linked subtasks when it is missing. Soul only has complete rule snapshots for tasks dispatched after this feature was added.
- Rule IDs can be used from both the CLI and MCP to inspect the current rule and its history. Persona edits and retirements affect future context as soon as synchronization commits.

## Related

- [ADR 000: Use an embedded graph for Soul's agent memory](adr-000-project-foundation.md)
- [Managing personas and rules](../reference.md#manage-personas-and-rules)
- [Shared management operations](../../src/soul/management.py)
- [Subtask dispatch and snapshots](../../src/soul/db.py)
