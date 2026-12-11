# ADR 006: Refresh changed sources before retrieval and snapshots at completion

Status: Accepted

## Context

The MCP server originally synchronized once per process. Manual changes to instructions, skills, docs, or JSON could leave later retrievals stale until an explicit sync or restart. Evidence writes updated the graph immediately, but the report and HTML viewer remained older snapshots.

## Decision

Check local inputs before MCP context retrieval, dispatch, and rule/persona reads. Track file additions, changes, renames, and deletions across supported code, Markdown, manifests, agent folders, and `.soul/config.json`. Use cached content hashes keyed by file metadata. Skip compilation when input content is unchanged; keep this bookkeeping local instead of adding notifications to each model response. Retain conservative pre-sync source fingerprints so edits during synchronization are checked again on the next read.

Continue writing findings, decisions, and failures immediately. They do not trigger report generation or repeated source checks after initialization.

Expose `complete_task(subtask_id)` through MCP and `soul complete SUBTASK_ID` through the CLI. After the host records final evidence and performs verification, completion synchronizes project inputs, marks the tracked subtask complete, and writes the report and viewer under the shared graph lock. Repeated completion does not rewrite existing snapshots. If a snapshot write fails, roll back the completion status so it can be retried. Missing snapshots can be repaired by repeating completion. `soul init .` remains the explicit full refresh operation, including for changes made after completion.

## Consequences

- Manual input edits can appear in later requests in the same MCP session without a restart.
- Unchanged retrievals still scan local file metadata, but avoid compilation and model-facing sync messages.
- Completion represents the host's reported task state; Soul does not execute or verify tests itself.
- Existing persona/rule snapshots remain unchanged. Running workers are not notified automatically; future context requests read synchronized state.
- Generated files are snapshots. Users must refresh an open HTML viewer after completion.
- Changes to Soul implementation code or MCP tool schemas still require restarting the MCP process.

## Related

- [ADR 004: Soul positioning](adr-004-soul-positioning.md)
- [ADR 005: Project document retrieval](adr-005-project-document-retrieval.md)
- [Reference: Task completion](../reference.md#task-completion)
