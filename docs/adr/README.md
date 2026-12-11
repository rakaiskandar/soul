# Architecture decisions

Soul's architecture and product choices are recorded in these decision records:

- [ADR 000: Embedded graph foundation](adr-000-project-foundation.md) — the initial Relate-backed product design.
- [ADR 001: Stack-neutral defaults and lifecycle skills](adr-001-stack-neutral-defaults.md) — routing across repositories and optional procedures.
- [ADR 002: Editable personas and rules](adr-002-persona-and-rule-editing.md) — project JSON configuration and revision history.
- [ADR 003: Paired Codex benchmark](adr-003-paired-codex-benchmark.md) — controlled comparison design.
- [ADR 004: Soul positioning](adr-004-soul-positioning.md) — fixed identity as a consistent persona model for coding agents.
- [ADR 005: Project document retrieval](adr-005-project-document-retrieval.md) — index PRDs and other `docs/` Markdown for task context and shared findings.
- [ADR 006: Source refresh and task completion](adr-006-source-refresh-and-completion.md) - synchronize changed inputs before retrieval and refresh snapshots at task completion.

Projects using Soul can keep product requirements in `docs/` (for example, `docs/prd/checkout.md`). Soul indexes Markdown documents there and retrieves relevant sections with matching findings; see the [document retrieval design](adr-005-project-document-retrieval.md).
