<div align="center">

<img src="src/soul/assets/soul-ghost.png" alt="Soul logo, a smiling blue ghost waving" width="128">

# Soul

**Zero-server graph memory and subagent routing for coding agents, powered by embedded Relate.**

Compiles `AGENTS.md`, `SKILL.md` packs, and project structure into a single portable `.soul/graph.rl` file delivering scoped rules, procedural workflows, and shared subagent state over MCP without external databases or prompt bloat.

</div>

## Overview

A coding agent starting a new task needs to know which rules apply, what procedure to follow, and what other agents already found. **Soul** gives it one deterministic graph to query. The Python CLI compiles repository instructions into `.soul/graph.rl`, and the `soul-mcp` server exposes that graph to your coding agent over `stdio`.

- **Repository rules:** Compiles `AGENTS.md` into immutable `:SoulRule` nodes and resolves directory-scoped instructions (`Directory -> GOVERNED_BY -> SoulRule`) from the target file path.
- **Procedural skills:** Decomposes `SKILL.md` packs into ordered `:Skill -> :Step` procedures, resolves cross-links via `[:ENFORCES]` edges, filters by project `:TechStack`, and packs output to a strict token budget.
- **Shared subagent memory:** `Orchestrator`, `Coder`, `Explorer`, `Tester`, and `Reviewer` personas share recorded `:Finding` and `:Decision` nodes. When two attempts with the same action signature fail, Soul triggers a circuit breaker forcing a new strategy.

## Tech Stack

Soul itself is a Python tool. The repositories it indexes can use any language. Its four starter skills work without stack detection and use the project's own build and verification workflow. A skill with a `tech` or `stack` tag is eligible when at least one tag matches the project's detected stack. [Architecture decision](docs/adr/adr-001-stack-neutral-defaults.md)

| Layer | Technology | Role |
| :--- | :--- | :--- |
| **Graph Engine** | [Relate (`relate-db`)](https://neo4j.com/developer/relatedb/) | Embedded, single-file Cypher graph database (`.soul/graph.rl`) |
| **MCP Server** | [FastMCP](https://github.com/jlowin/fastmcp) | `stdio` Model Context Protocol server exposing resources, prompts, and tools |
| **CLI & UX** | [Typer](https://typer.tiangolo.com/) & [Rich](https://rich.readthedocs.io/) | Multi-platform installer, graph queries, path tracing, and terminal output |
| **Token Accounting** | [tiktoken](https://github.com/openai/tiktoken) | `cl100k_base` payload measurement and strict token-budget enforcement |
| **Parsing & AST** | Python `ast` & [PyYAML](https://pyyaml.org/) | Manifest detection, `SKILL.md` frontmatter parsing, and symbol extraction |
| **Visualization** | [D3.js](https://d3js.org/) | Self-contained, offline interactive graph explorer (`.soul/soul.html`) |
| **Runtime & Packaging** | Python 3.11+ & [uv](https://docs.astral.sh/uv/) | Fast dependency resolution, `uv tool install`, and lockfile reproducibility |

## Get Started

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```sh
git clone [https://github.com/rakaiskandar/soul.git](https://github.com/rakaiskandar/soul.git) && cd soul
uv tool install .                                # installs `soul` and `soul-mcp` globally
soul install --project --platform auto           # wires MCP + `/soul` into your coding agent
soul init .                                      # compiles rules, skills & symbols into .soul/
```

Then, in your coding agent, type **`/soul`** (or **`$soul`** in Codex). Soul generates three local artifacts:

```text
.soul/
├── graph.rl          # embedded Relate database: query anytime via Cypher or MCP
├── SOUL_REPORT.md    # highlights: pinned Soul rules, matched skills, inventory & token savings
└── soul.html         # open in any browser: click nodes, search, inspect relationships
```

## One Install, Any Assistant

`soul install --project --platform auto` detects existing assistant folders in your repository (defaulting to `.agents/`) and registers both the `/soul` command and the `soul-mcp` stdio server. Pass `--platform <name>` for one assistant, `--platform all` for all five, or `--user` for global home-directory setup:

| Platform | Command | Native `/soul` entry | MCP configuration |
| --- | --- | --- | --- |
| **Agents (default)** | `soul install --project --platform agents` | `.agents/skills/soul/SKILL.md` | `.agents/mcp.json` |
| **Claude Code** | `soul install --project --platform claude` | `.claude/skills/soul/SKILL.md` | `.mcp.json` or `~/.claude.json` |
| **Gemini CLI** | `soul install --project --platform gemini` | `.gemini/commands/soul.toml` | `.gemini/settings.json` |
| **Cursor** | `soul install --project --platform cursor` | `.cursor/commands/soul.md` | `.cursor/mcp.json` |
| **Codex CLI** | `soul install --project --platform codex` | `.codex/prompts/soul.md` (`$soul`) | `.codex/config.toml` |

The installer records the absolute Soul MCP launcher. On Windows this normally points to `soul-mcp.exe` in the installation environment. Project installs bind the server to that project's graph. Codex sets the server working directory, and JSON configurations use the absolute graph path. Rerun `soul install` to update an older entry that uses the bare `soul-mcp` command, then reopen the project.

## When to Use Soul

Use the graph when your agent needs consistent rules and shared state instead of re-reading manuals:

| Situation | What to run or ask |
| --- | --- |
| **Starting a task without prompt bloat** | `soul query "fix the inventory response" --target app.py --budget 800` |
| **Adopting multi-file skill packs (e.g. `pstack`)** | `soul import-skills /path/to/skill-pack` (compiles cross-links into `ENFORCES` edges) |
| **Tracing why a rule governs a file** | `soul path minimal-diffs src/soul/server.py` |
| **Checking rules & prior findings on a symbol** | `soul explain app.py` |
| **Adding a scoped rule** | `soul rule add "Retain backwards-compatible API fields." --scope service` |
| **Keeping the graph synced on every commit** | `soul hook install` (runs a detached `post-commit` worker; logs to `.soul/hook.log`) |

## Manage Personas and Rules

[Read the architecture decision](docs/adr/adr-002-persona-and-rule-editing.md).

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

Replace `RULE_ID` with an ID from `soul rule list`. `soul rule retire RULE_ID` removes a rule from future context and keeps its history. Rules added directly to the graph keep their IDs when edited. Edit Markdown-derived rules in their original files, then run `soul init .` or reimport the skill pack. The four pinned starter rules remain protected.

Persona edits affect new dispatches. Each dispatch records the persona revision, lens, tool guidance, and effective rules it received. Use `--rule RULE_ID` on creation to select extra requirements alongside the project's governing rules. On an edit, repeat `--rule` for each rule you want in the replacement list. Persona tool lists are guidance for the host agent. With MCP, an empty list clears the corresponding field. With the CLI, use `--clear-tools` or `--clear-rules`.

## Use Case

Coding agents routinely reload the exact same policy and `SKILL.md` manuals on every prompt, while spawned subagents repeat earlier file reads and retry failing commands without seeing each other's outcomes.

**Soul** solves this by compiling repository instructions into an embedded graph:

1. **Directory-Scoped Rules:** A target path resolves governing `Directory -> GOVERNED_BY -> SoulRule` edges automatically.
2. **Stack-Matched Procedures:** Task intent and manifest-derived `TechStack` nodes select candidate `Skill -> Step` workflows, following `ENFORCES` relationships to linked rules (including section anchors in multi-file skill packs).
3. **Subagent Coordination:** Five built-in personas (`Orchestrator`, `Coder`, `Explorer`, `Tester`, `Reviewer`) share a persistent blackboard of `Finding`, `FailedAttempt`, and `Decision` nodes—eliminating duplicate file reads and blocking repeated failure loops.

## How It Uses Relate

* **Mode:** Embedded, single-file `.soul/graph.rl` database.
* **Why Single File:** Teams and reviewers can commit or copy `.soul/graph.rl` directly alongside the project. Both the `soul` CLI and `soul-mcp` subprocess open it directly and close it immediately after each operation, serializing readers and writers with an OS-backed advisory lock next to the store.
* **What the Graph Models:** Projects and manifests (`Project`, `TechStack`), directory-scoped rules (`Directory`, `SoulRule`), decomposed skills (`Skill`, `Step`), persona inheritance (`Persona`), Python AST symbols (`File`, `Symbol`), and subagent evidence (`SubTask`, `Finding`, `FailedAttempt`, `Decision`). Cypher executes graph traversal, shortest paths, rule resolution, and blackboard writes, while Python ranks candidate skills and enforces `tiktoken` (`cl100k_base`) token budgets.

[Relate Documentation](https://neo4j.com/developer/relatedb/) · [Relate by Neo4j Hackathon](https://relate.devpost.com/)

Read the [architecture decision records](docs/adr/README.md), including the original project design.

## MCP Interface (`soul-mcp`)

If your coding agent launches MCP outside your project directory, pass `--db /absolute/path/to/.soul/graph.rl` in its MCP configuration.

| Entry | Behavior |
| --- | --- |
| **Resource `soul://anchors`** | Loads the four immutable starter `:SoulRule` invariants (137 tokens) |
| **Prompt `soul(task="status")`** | Shows graph status or guides the client through routed execution (`/soul`) |
| **`get_task_context(intent, target_path="", token_budget=1000)`** | Returns scoped rules, ordered procedures, and blackboard entries within `token_budget` |
| **`dispatch_subtask(role, goal, target_path="")`** | Creates a `:SubTask` record and returns its ID, persona lens, allowed tools, rules, and findings |
| **`record_finding(subtask_id, target_path, summary)`** | Saves evidence for future queries on the target path |
| **`log_failed_attempt(subtask_id, action_sig, error_msg)`** | Atomically increments a shared failure signature count and emits a stop warning on repeat attempts |
| **`record_decision(subtask_id, rationale, alternatives)`** | Persists architectural decisions and rejected alternatives for audit |

## Where the Data Lives

| Path | Description |
| --- | --- |
| [`.soul/graph.rl`](.soul/graph.rl) | Embedded single-file Relate graph database |
| [`.soul/SOUL_REPORT.md`](.soul/SOUL_REPORT.md) | Generated Markdown report of rules, matched skills, inventory counts & token stats |
| [`.soul/soul.html`](.soul/soul.html) | Standalone D3 graph viewer (search, click nodes, inspect edges) |

*Note: `.soul/graph.rl` stores compiled policy/skill text alongside agent-submitted findings, error signatures, and decisions. Review recorded blackboard entries before sharing a `.rl` file publicly.*

## Contribute to Soul

```sh
git clone [https://github.com/rakaiskandar/soul.git](https://github.com/rakaiskandar/soul.git) && cd soul
uv sync --locked
uv run python -m unittest discover -s tests -v
```

* `src/soul/` — Core package (`db.py`, `parser.py`, `report.py`, `cli.py`, `server.py`)
* `tests/` — Unit & integration test suite
* `uv build` — Builds wheel and sdist distributions

*Self-contained visualization and tokenization assets bundle [D3](https://github.com/d3/d3) and OpenAI's [tiktoken](https://github.com/openai/tiktoken) vocabulary (license notices included with the package).*