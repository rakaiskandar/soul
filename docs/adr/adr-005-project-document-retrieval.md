# ADR 005: Index project documentation for task retrieval

Status: Accepted

## Context

Projects commonly keep product requirements, technical plans, and architecture notes under `docs/`. Agents otherwise have to remember to find and reread those files for each task. Treating every document paragraph as a governing rule would pollute the compact policy layer and return irrelevant requirements.

## Decision

During synchronization, index Markdown files under `docs/` as `Document` nodes with heading-level `DocSection` children. Detect PRDs from directory names (`prd`, `prds`, `requirements`) or document headings, while retaining ordinary documents in the same searchable model. Do not compile these sections as global `SoulRule` nodes.

Task retrieval ranks document sections against meaningful request terms and the optional target path. It returns at most two sections as excerpts capped at 100 tokens each, after procedures, within the total token budget. It also includes up to three deduplicated findings attached to the target and selected document paths, capped at 80 tokens each. Evidence is deduplicated before response limits; ancestor-directory evidence also applies to child targets, with exact-path evidence ranked first. Explicit source paths allow agents to read the complete document when needed. Agents record evidence using `record_finding` with a project-relative PRD path such as `docs/prd/checkout.md`. The next related retrieval can return those findings with the matching requirement sections.

Recorded decisions inherit their subtask's target path. Task context and subtask handoffs include up to two relevant decisions, with rationale capped at 80 tokens and alternatives at 40 tokens, when the response budget permits. Handoffs use a configurable JSON token budget and preserve complete persona guidance and applicable rules; insufficient budgets produce an actionable error before creating the subtask.

The CLI query and first MCP request synchronize the document index. Subsequent MCP retrieval checks local source changes and synchronizes when needed. Completing a tracked task refreshes reports and the graph viewer once; explicit `soul init .` remains available for a forced rebuild and snapshot refresh. See [ADR 006](adr-006-source-refresh-and-completion.md).

## Consequences

- Projects can keep PRDs and design notes in their existing `docs/` hierarchy.
- Agents can request the relevant requirements by task wording or by supplying a target path such as `docs/prd/checkout.md`.
- Retrieval is section-based and budgeted; Soul does not automatically load an entire long PRD.
- Findings remain agent-reported evidence attached to a path; Soul does not independently validate requirement completion.

## Related

- [ADR 000: Embedded graph foundation](adr-000-project-foundation.md)
- [ADR 002: Editable personas and rules](adr-002-persona-and-rule-editing.md)
- [README: Project document retrieval](../reference.md#retrieve-project-prds-and-docs)
