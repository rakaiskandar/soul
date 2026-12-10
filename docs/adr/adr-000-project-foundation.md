# ADR 000: Use an embedded graph for Soul's agent memory

Status: Accepted. Recorded retrospectively from the initial Relate by Neo4j Hackathon design and implementation.

## Context

Coding agents repeatedly load the same `AGENTS.md` and `SKILL.md` instructions. In multi-file skill packs, relative Markdown links can lead agents through several files to assemble one procedure. Subagents working on the same repository also repeat file reads and failed actions when their observations live in separate conversations.

Soul needed to carry repository instructions and agent evidence across sessions. The initial design called for a local package that an agent could use from a terminal or through MCP, with a graph reviewers could copy and inspect directly.

## Decision

Use one embedded Relate file per project at `.soul/graph.rl`. A Python CLI compiles repository instructions and manifests into that file. The FastMCP subprocess and CLI use the same Python graph operations. Soul uses Cypher to traverse graph relationships and `tiktoken` to measure the exact text returned to an agent. Both entry points work without a database service.

| Part of the graph | What it stores | How Soul uses it |
| --- | --- | --- |
| Rules | Immutable starter rules and project or directory rules linked by `GOVERNED_BY` | Resolve the target's applicable rules before choosing a procedure. The `soul://anchors` resource exposes the compact starter set. |
| Procedures | Skills, ordered steps, and links to supporting rules via `ENFORCES` | Use manifest-derived technology tags and task intent to choose candidate skills. Follow the ordered step and rule relationships to build context. |
| Project documents | Markdown files under `docs/`, split into heading-level `DocSection` nodes | Rank requirement and design sections against the task and target path, then include matching prior findings within the token budget. |
| Shared agent memory | Persona lenses, subtasks, findings, failed attempts, and decisions | Give a delegated task its persona and prior evidence. Count failed attempts by stable action signature and warn the caller to change strategy on the second failure. |

```mermaid
flowchart LR
    Inputs["AGENTS.md, supported SKILL.md folders, manifests, config.json"] --> Init["first MCP retrieval / soul query / soul init"]
    CLI["soul CLI"] --> Operations["Shared Python graph operations"]
    Agent["Coding agent"] --> MCP["soul-mcp over stdio"]
    MCP --> Operations
    Init --> Operations
    Operations --> Store[(".soul/graph.rl")]
```

The two entry points use `open_db` to acquire an advisory file lock, open Relate, run a transaction, and close the connection before releasing the lock. Soul serializes access across its processes because Relate allows one writable connection to the file at a time. Agents can keep their MCP subprocesses running between tool calls without holding the database open.

## Alternatives

| Approach | Trade-off |
| --- | --- |
| Load Markdown directly on every task | Easy to start with, but every caller has to rediscover cross-references and carry the full instructions in context. It also leaves evidence and retry state in separate conversations. |
| Use a hosted graph database | Could support agents across machines, but reviewers and users would need a service and connection setup. |
| Use a local flat or relational store | Could persist the same data. Directory policy, ordered steps, rule references, and persona inheritance would need their own join or traversal layer. Relate represents them directly and makes them inspectable through Cypher. |

## Consequences

- Repositories can copy or version the graph alongside their source. The graph also contains agent-submitted content, so its records need review before sharing.
- Rebuilding the index captures changes to source instructions. The optional Git hook handles post-commit refreshes, and the generated Markdown report and HTML viewer are snapshots.
- The token budget applies to the returned task context. If the applicable rules alone exceed that budget, Soul reports the required minimum.
- `.soul/config.json` is the editable project source for personas and custom rules; Soul compiles it into the graph during synchronization. Skills in supported agent folders are discovered automatically on first MCP retrieval and CLI query.
- The host agent launches subagents and acts on circuit-breaker warnings. Soul supplies their context and persists their actions.
- Every participating CLI or MCP process needs access to the same local store and advisory lock to share current state.

## Implementation and follow-up

- [Graph schema and transaction lifecycle](../../src/soul/db.py)
- [Repository and skill compiler](../../src/soul/parser.py)
- [Task context and token accounting](../../src/soul/retrieval.py)
- [MCP resource, prompt, and tools](../../src/soul/server.py)
- [Controlled Markdown versus graph benchmark](../../eval/run_benchmark.py)
- [ADR 001: Stack-neutral starter rules and skills](adr-001-stack-neutral-defaults.md)
