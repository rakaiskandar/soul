# Soul reference

[Back to the README](../README.md) | [Documentation index](README.md)

## Platform installation

`soul install --project --platform auto` detects existing assistant folders in your repository (defaulting to `.agents/`) and registers a Soul skill or command plus the `soul-mcp` stdio server. Pass `--platform <name>` for one assistant, `--platform all` for all five, or `--global` (alias `--user`) for home-directory setup:

| Platform | Project install | Skill or command entry | MCP configuration |
| --- | --- | --- | --- |
| **Agents (default)** | `soul install --project --platform agents` | `.agents/skills/soul/SKILL.md` (invocation depends on host) | `.agents/mcp.json` (generic template) |
| **Claude Code** | `soul install --project --platform claude` | `.claude/skills/soul/SKILL.md` | `.mcp.json` or `~/.claude.json` |
| **Gemini CLI** | `soul install --project --platform gemini` | `.gemini/commands/soul.toml` | `.gemini/settings.json` |
| **Cursor** | `soul install --project --platform cursor` | `.cursor/skills/soul/SKILL.md` and `.cursor/commands/soul.md` (`/soul`) | `.cursor/mcp.json` |
| **Codex** | `soul install --project --platform codex` | `.agents/skills/soul/SKILL.md` (`$soul`, listed in `/skills`) | `.codex/config.toml` |

The installer records the absolute Soul MCP launcher. On Windows this normally points to `soul-mcp.exe` in the installation environment. Project installs bind the server to that project's graph. Every project integration uses an absolute graph path; Codex also sets the server working directory. The launcher is selected from Soul's own Python environment, with a same-interpreter module fallback. Rerun `soul install` to update an older entry that uses the bare `soul-mcp` command, then reopen the project. Existing custom Soul skills and conflicting project bindings are preserved with an actionable error instead of being overwritten.

### Global installation

```sh
soul install --global --platform codex
# Or register all supported integrations:
soul install --global --platform all
```

Global installs use the paths above relative to your home directory. Claude's MCP entry goes in `~/.claude.json`. Codex uses `$CODEX_HOME/config.toml` when `CODEX_HOME` is set, otherwise `~/.codex/config.toml`; its shared skill always goes in `~/.agents/skills/soul/SKILL.md`. Global `auto` checks assistant folders in your home directory and recognizes `CODEX_HOME`.

Global setup does not add a home-directory `AGENTS.md` or create a shared graph. The MCP server selects the project from its startup working directory, walking upward for an existing graph or Git root. Launch your agent from the repository; use `--project` if the host starts MCP from another directory. A server stays bound to its selected project for its lifetime, so restart it when switching projects.

### Missing command or skill

1. Update the installed package from the Soul checkout with `uv tool install --force .`, then rerun the installer for the intended platform and scope.
2. Restart the coding agent. In Codex, use `/skills` or type `$soul`; `/soul` is not a Codex skill command.
3. Check that the skill or command file exists at the path listed above. Project Codex configuration also requires a trusted project.
4. Check the agent's MCP status separately (`/mcp` in Codex). A visible skill and a connected MCP server are separate requirements. The skill can use `soul query` as a terminal fallback.

Codex installs now write a skill instead of `.codex/prompts/soul.md`. Existing prompt files are left intact. The discovery paths and invocation syntax follow the [Codex skill guide](https://learn.chatgpt.com/docs/build-skills), [Claude Code skill guide](https://code.claude.com/docs/en/skills), and [Gemini custom-command guide](https://geminicli.com/docs/cli/custom-commands/).

## CLI commands

Use the graph when your agent needs consistent rules and shared state instead of re-reading manuals:

| Situation | What to run or ask |
| --- | --- |
| **Starting a task without prompt bloat** | `soul query "fix the inventory response" --target app.py --budget 800` |
| **Using a skill pack** | Place its `SKILL.md` under `.agents/skills/`, `.codex/skills/`, `.claude/skills/`, `.gemini/`, or `.cursor/`; Soul compiles it automatically on the first graph retrieval (or `soul init .`). |
| **Tracing why a rule governs a file** | `soul path minimal-diffs src/soul/server.py` |
| **Checking rules & prior findings on a symbol** | `soul explain app.py` |
| **Adding a scoped rule** | `soul rule add "Retain backwards-compatible API fields." --scope service` |
| **Keeping the graph synced on every commit** | `soul hook install` (runs a detached `post-commit` worker; logs to `.soul/hook.log`) |
| **Completing a tracked task and refreshing snapshots** | `soul complete SUBTASK_ID`, using the ID returned by `dispatch_subtask` |

## Manage personas and rules

[Read the architecture decision](adr/adr-002-persona-and-rule-editing.md).

Project personas and custom rules are editable in [`.soul/config.json`](../.soul/config.json). This JSON file is the source of truth; Soul compiles it into `graph.rl` during synchronization. CLI/MCP management changes synchronize immediately. You can edit it directly, or ask the agent to use the MCP management tools / CLI. Rule history is retained in the JSON when changes are compiled. Built-in immutable rules and rules declared by repository Markdown remain owned by their source.

From your coding agent, ask Soul to add or edit a persona or rule. For example, "Create an Accessibility Reviewer persona that checks keyboard navigation" or "List the project rules, then revise the contrast rule for `frontend/`." The MCP server provides `list_personas`, `add_persona`, `edit_persona`, `list_rules`, `add_rule`, `edit_rule`, `rule_history`, and `retire_rule`.

You can make the same changes from the CLI:

```sh
soul persona add "Accessibility Reviewer" "Check keyboard navigation." --tool read
soul persona edit "Accessibility Reviewer" --lens "Check focus order and visible focus."
soul persona list

soul rule add "Check keyboard navigation." --scope frontend
soul rule list
soul rule edit RULE_ID "Verify focus order and visible focus." --scope frontend
soul rule history RULE_ID
```

Replace `RULE_ID` with an ID from `soul rule list`. `soul rule retire RULE_ID` removes a rule from future context and keeps its history in `.soul/config.json`. Edit Markdown-derived rules in their original files; the next synchronization compiles the change. The four pinned starter rules remain protected.

Persona edits affect new dispatches. Each dispatch records the persona revision, lens, tool guidance, and effective rules it received. Use `--rule RULE_ID` on creation to select extra requirements alongside the project's governing rules. On an edit, repeat `--rule` for each rule you want in the replacement list. Persona tool lists are guidance for the host agent. With MCP, an empty list clears the corresponding field. With the CLI, use `--clear-tools` or `--clear-rules`.

### Automatic skill retrieval

Soul scans skill documents and linked Markdown references in the supported agent folders. The first MCP request initializes the graph. Later context requests, dispatches, and rule/persona reads check local inputs and synchronize changed content before retrieving it. The check includes source code, Markdown, manifests, supported agent folders, and `.soul/config.json`. File metadata is checked locally and content hashes are cached; unchanged content skips recompilation without adding a model-facing notification. New, renamed, and deleted inputs are detected too. The CLI `soul query` also synchronizes before querying.

Task retrieval and evidence writes do not regenerate the report or HTML viewer. Call `complete_task` after final verification and evidence to refresh those snapshots once, or use `soul init .` for an explicit rebuild. Input changes no longer require restarting a running MCP server; changes to Soul's own implementation still require a restart.

The built-in `feature-discovery`, `architecture-decision`, and `release-readiness` procedures are selected only when relevant to the task. Repositories can add their own brainstorming, planning, test, deployment, or maintenance procedures as ordinary `SKILL.md` files in a supported folder.

Project documents whose leading status is Deferred, Superseded, Deprecated, Rejected, or Archived are excluded from ordinary document matching. Supply their path explicitly to retrieve them; the response labels their status. Historical design notes therefore remain available without guiding unrelated current tasks.

Soul ranks whole skills by task intent and project stack, then includes each selected skill's steps in order until the context budget is reached. It does not independently score individual steps for relevance; an omitted remainder is marked in the response when there is room.

### Retrieve project PRDs and docs

Soul also indexes Markdown under a project's `docs/` directory. It stores heading-level sections separately from governing rules. Retrieval returns at most two matching section excerpts (up to 100 tokens each), after procedures, within the total token budget. Generic task words do not select documents by themselves. Up to three prior findings are deduplicated and shortened to 80 tokens each. Start a task with requirement terms and, when known, a PRD path:

```sh
soul query "implement saved address checkout acceptance criteria" --target docs/prd/checkout.md --budget 1000
```

The same retrieval happens through MCP `get_task_context`. After investigating a requirement, record the result with `record_finding` and use the PRD path as `target_path` (for example, `docs/prd/checkout.md`). Later tasks matching that document can retrieve the finding alongside the relevant requirement section. Findings are agent-reported notes; Soul does not verify that a requirement has been completed.

## Implementation stack

Soul runs on Python 3.11+ and uses Relate (`relate-db`) for embedded Cypher storage, FastMCP for stdio tools, Typer and Rich for the CLI, PyYAML and Python AST parsing for source compilation, tiktoken for token counts, and bundled D3 for the offline viewer. Projects using Soul can use any language; starter procedures follow the repository's own tools and verification workflow.

## Storage and graph model

* **Mode:** Embedded, single-file `.soul/graph.rl` database.
* **Why Single File:** Teams and reviewers can commit or copy `.soul/graph.rl` directly alongside the project. Both the `soul` CLI and `soul-mcp` subprocess open it directly and close it immediately after each operation, serializing readers and writers with an OS-backed advisory lock next to the store.
* **What the Graph Models:** Projects and manifests (`Project`, `TechStack`), directory-scoped rules (`Directory`, `SoulRule`), decomposed skills (`Skill`, `Step`), heading-level project documents (`Document`, `DocSection`), persona inheritance (`Persona`), Python AST symbols (`File`, `Symbol`), and subagent evidence (`SubTask`, `Finding`, `FailedAttempt`, `Decision`). Cypher executes graph traversal, shortest paths, rule resolution, and blackboard writes, while Python ranks relevant skills and document sections and enforces `tiktoken` (`cl100k_base`) token budgets.

[Relate Documentation](https://neo4j.com/developer/relatedb/) · [Relate by Neo4j Hackathon](https://relate.devpost.com/)

Read the [architecture decision records](adr/README.md), including the original project design.

## MCP interface

If your coding agent launches MCP outside your project directory, pass `--db /absolute/path/to/.soul/graph.rl` in its MCP configuration. The supported store layout is the project's `.soul/graph.rl`; other filenames are rejected to avoid synchronizing one store while reading another.

| Entry | Behavior |
| --- | --- |
| **Resource `soul://anchors`** | Loads the four immutable starter `:SoulRule` invariants (137 tokens) |
| **Prompt `soul(task="status")`** | Shows graph status or guides the client through routed execution (`/soul`) |
| **`get_task_context(intent, target_path="", token_budget=1000, role=None)`** | Returns scoped rules, ordered procedures, and evidence within `token_budget`. An optional role adds its complete persona guidance and required rules, including for solo tasks. |
| **`dispatch_subtask(role, goal, target_path="", token_budget=1000)`** | Creates a `:SubTask` and returns its ID, complete persona guidance and rules, plus bounded findings and decisions within the serialized JSON budget. The host agent decides whether and how to launch a worker. |
| **`record_finding(subtask_id, target_path, summary)`** | Saves evidence for future queries on the target path |
| **`log_failed_attempt(subtask_id, action_sig, error_msg)`** | Atomically increments a shared failure signature count and returns a circuit-breaker warning on repeat attempts |
| **`record_decision(subtask_id, rationale, alternatives)`** | Persists architectural decisions and rejected alternatives for audit |
| **`complete_task(subtask_id)`** | Marks a tracked task complete, synchronizes project inputs, and refreshes the report and viewer once. Reports host-declared completion; it does not run or enforce verification. |

### Task completion

Record final evidence before calling `complete_task`, or run `soul complete SUBTASK_ID`. The response includes `status`, `reports_refreshed`, and project-relative paths to the report and viewer. Repeating completion does not regenerate existing snapshots; missing snapshots are repaired. A snapshot-write failure leaves completion retryable. Changes or evidence added after completion can be included with `soul init .`.

Existing workers retain their original persona/rule snapshots. Source-change detection updates future context requests and dispatches; Soul does not push updates into running workers.

### Evidence and token budgets

Use `role="Reviewer"` in `get_task_context`, or `--role Reviewer` in `soul query`, to include the selected persona's lens, tool guidance, revision, and additional rules. Role selection is case-insensitive. Unknown or inactive roles fail explicitly. A context query does not create a subtask; call `dispatch_subtask` before using recording tools that require a subtask ID. Full persona guidance and applicable rules must fit the budget; otherwise increase it as requested.

Task retrieval and subtask handoffs deduplicate evidence before applying response limits. Findings include exact paths, descendants of a requested directory, and ancestor directories; similarly named paths and sibling files are excluded from file-targeted requests. Exact-path evidence is ranked first, followed by other related evidence in recency order.

Responses include up to three findings with summaries capped at 80 tokens and up to two decisions with rationale capped at 80 tokens and alternatives at 40 tokens, as space permits. Decisions inherit the target path of the subtask that recorded them. Full records remain in the graph. Task context also considers evidence attached to selected project documents.

`dispatch_subtask` budgets the complete JSON text using `cl100k_base`, including its metadata and mandatory guidance. If the full persona lens, tool guidance, and applicable rules exceed the budget, it reports the required minimum without creating a subtask. Increase `token_budget` and retry; mandatory guidance is never truncated to fit. MCP transport wrappers, tool schemas, and the rest of the agent session are outside these payload budgets.

`soul init .` generates an overview of the current graph: active rules and personas, all available skills, recent tracked tasks, findings and decisions, inventory counts, and corpus/anchor token counts. No task query or reduction percentage is selected by default. The HTML viewer represents the full graph snapshot rather than a matched-skill subset.

To include task-specific context metrics, supply an explicit intent, target, role, and budget:

```sh
soul init . --intent "review checkout" --target src/checkout.py --role Reviewer --budget 1000
soul stats --intent "review checkout" --target src/checkout.py --role Reviewer --budget 1000
```

Intent is required when providing a report target or role. Query choices are not saved as hidden defaults; the next plain `soul init .` returns to the graph overview. Task completion also generates a graph overview. Query metrics compare the compiled Markdown corpus with the requested bounded context payload; this is not measured session-token savings and excludes bootstrap instructions, tool overhead, repeated retrievals, and subsequent agent work.

## Local files

| Path | Description |
| --- | --- |
| [`.soul/graph.rl`](../.soul/graph.rl) | Embedded single-file Relate graph database |
| [`.soul/config.json`](../.soul/config.json) | Editable project personas and custom rules, including retained revision history |
| `docs/**/*.md` | Project requirements, architecture notes, and other Markdown indexed by heading for targeted retrieval |
| [`.soul/SOUL_REPORT.md`](../.soul/SOUL_REPORT.md) | Current graph overview with rules, personas, skills, recent work, and optional query metrics |
| [`.soul/soul.html`](../.soul/soul.html) | Offline D3 graph viewer (search, click nodes, inspect edges); keep `soul-ghost.png` beside it |

*Note: `.soul/graph.rl` stores compiled policy/skill text alongside agent-submitted findings, error signatures, and decisions. Review recorded blackboard entries before sharing a `.rl` file publicly.*
