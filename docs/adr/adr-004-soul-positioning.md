# ADR 004: Position Soul around portable coding-agent personas

Status: Accepted

## Context

Soul began as a zero-server Relate graph for compiling repository guidance and Agent Skills into task-scoped context. It also stores findings, failed attempts, decisions, and editable persona guidance that connected agents can share. The product should offer a memorable identity beyond a generic graph context tool while remaining clear about the current execution boundary.

The Relate ideas repository describes related patterns, including skills represented as graphs and portable agent handoffs. Soul's distinctive product focus is portable, project-specific personas and repeatable task routing: connected coding-agent hosts should be able to retrieve the same role lens, applicable rules, ordered procedures from task-matched skills, and prior task findings from one graph. Selecting a relevant slice can reduce upfront instruction tokens compared with loading whole manuals. This is an operational persona profile supplied to a model, not a claim about or control over its internal identity.

## Decision

Position Soul as **consistent project personas and relevant skills for coding agents, with less repeated instruction context**. Graph-backed persona consistency and task routing remain the core capabilities; context efficiency is an explicit supporting benefit.

Soul compiles supported repository guidance, skills, manifests, and project structure into a portable `.soul/graph.rl` store. Persona profiles combine a role lens, additional rule references, and allowed-tool guidance. Task dispatch snapshots the selected persona revision; task context can also include a chosen persona for solo work through its optional `role` parameter or the CLI's `--role` option. Task retrieval resolves applicable rules, ranks skills by task intent and stack, and includes their ordered steps and prior evidence under a token budget. It does not independently rank or remove individual steps for relevance. CLI and MCP hosts can use the same project graph to retrieve that context.

Soul reduces upfront instruction context by retrieving ordered procedures from relevant skills instead of whole manuals and helps agents reuse recorded findings instead of repeating repository exploration. The budget bounds Soul's returned task context, not the whole agent session. A smaller retrieval can reduce upfront instruction tokens, but overall model-token savings depend on the task, agent host, and subsequent work. Claims about total savings require paired agent runs with comparable task quality and model-reported usage.

The host harness remains responsible for execution and controls: brainstorming and planning, worker launch, tool access, edits, command execution, test enforcement, review, commits, and release. Soul provides consistent persona context and a shared place to record reported evidence, but cannot guarantee that different models follow it identically, enforce actual tool permissions, or verify a recorded claim by itself.

Soul's compiled graph is not the same architecture as a Markdown vault whose Markdown files are themselves the live Relate database. Supported source documents remain editable in their repository locations and are recompiled into the graph. Project personas and custom rules are edited in `.soul/config.json` and compiled into the graph; package defaults, subtasks, and findings remain graph records.

## Consequences

- Product descriptions should pair portable persona consistency and task-routed skills with reduced repeated instruction context, explaining bounded retrieval and findings reuse as the mechanisms.
- Optimize useful, consistent context per token. Preserve applicable rules and persona guidance when reducing payloads; a smaller response is useful only if the agent retains enough context to complete the task correctly.
- Product and benchmark descriptions must distinguish context retrieval and state recording from agent execution and enforcement.
- Use capability language such as “helps avoid repeated reads” and “returns a warning” rather than guarantees such as “eliminates duplicate reads” or “forces a new strategy.”
- Brainstorming, release, and other lifecycle procedures may be provided as optional skills. They are not mandatory stages of Soul's default workflow.
- Do not describe Soul as a full handoff object, transcript recorder, multi-agent runtime, permission system, test gate, or release manager unless those capabilities are implemented.
- Existing harnesses can use Soul as one component while retaining their current runtime, sandbox, CI, and release controls.

## Related

- [ADR 000: Embedded graph foundation](adr-000-project-foundation.md)
- [ADR 003: Paired Codex benchmark](adr-003-paired-codex-benchmark.md)
- [README: Soul's positioning](../../README.md#use-case)
- [Relate ideas repository](https://github.com/jexp/relate-ideas)
