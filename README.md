<div align="center">

<img src="src/assets/soul-ghost.png" alt="Soul, a smiling blue ghost" width="128">

# Soul

Project rules, personas, skills, and shared findings for your coding agents.

[![Built for Relate by Neo4j Hackathon](https://img.shields.io/badge/Built_for-Relate_by_Neo4j_Hackathon-018BFF?style=flat-square)](https://relate.devpost.com/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)

</div>

Soul compiles repository instructions, skills, and documentation into a local [Relate](https://neo4j.com/developer/relatedb/) graph. Coding agents retrieve the rules, procedures, and prior findings they need through MCP or the CLI. Soul runs locally without a database server.

## Use case

Coding agents often reread the same instructions and source files across tasks and workers. Soul lets them retrieve relevant guidance and reuse findings from earlier work.

- Retrieve ordered skill procedures for the current task.
- Reuse recorded findings to avoid repeating repository exploration.
- Keep returned task context within a configurable token budget while retaining all applicable rules.

| Capability | What your agent receives |
| --- | --- |
| Personas | A role, review lens, applicable rules, and tool guidance. Each dispatch records the persona revision used. |
| Repository rules | Compact starter rules and directory-specific guidance compiled from `AGENTS.md`. |
| Skills | Ordered procedures from `SKILL.md` files, selected by task intent and detected project stack. |
| Project documents | Short excerpts from PRDs and architecture notes under `docs/`. |
| Shared memory | Prior findings, decisions, and repeated-failure warnings for later work. |

Soul stores this context in `.soul/graph.rl`. Your coding agent plans the work, launches workers, runs tools, verifies changes, and handles releases. Personas supply the same role guidance to connected agents; how agents follow it depends on the host and model.

A token budget limits each context response. If the applicable rules exceed it, Soul asks for a larger budget. Measuring total session-token savings requires paired agent runs because usage also depends on the task, agent host, and subsequent work.

## How it uses Relate

- **Mode:** Single file, persisted at `.soul/graph.rl`.
- **Why this mode:** CLI and MCP clients share one local graph per project. Soul locks the store, opens a transaction, and closes the connection after each operation.
- **What the graph models:** Directories link to scoped rules. Personas reference rules, and subtasks snapshot their guidance. Skills link to ordered steps and supporting rules. Documents link to requirement sections. Subtasks link to findings, decisions, and failed attempts so later work can reuse evidence.

[Graph design and architecture decisions](docs/adr/README.md)

### Relationship walkthrough

For a task targeting `src/soul/report.py` in this checkout:

1. `Directory` nodes connect through `CONTAINS` to the file. Soul resolves its directory scopes and retrieves active rules through `GOVERNED_BY`, including the project's global `minimal-diffs` rule.
2. Earlier subtasks connect to findings through `PRODUCED`. Each finding stores a `target_path`; Soul uses that path to retrieve evidence for the file or its containing directories.
3. The task context combines the applicable rules with relevant prior findings and selected procedures within the token budget. An agent changing the report can reuse earlier report checks and decisions about its behavior.

After initializing this checkout, inspect the file's graph connections and retrieve context:

```sh
soul explain src/soul/report.py
soul query "shorten report references" --target src/soul/report.py --budget 1000
```

`explain` shows the file's neighbors, governing rules, and recorded findings. Prior findings appear when they have been recorded in that project's graph; a fresh graph has no work history.

## Tools and AI use

Soul uses Python and embedded Relate with Cypher for graph storage and queries. FastMCP exposes the MCP tools; Typer and Rich provide the CLI; tiktoken counts context tokens. PyYAML and tomlkit handle configuration, filelock coordinates access to the store, and D3 renders the offline graph viewer. Development and packaging use uv and Hatchling, with Python's standard-library unittest runner for tests.

OpenAI Codex assisted with implementation, debugging, tests, and documentation. The project author directs the work and reviews the changes. Soul's graph compilation and context retrieval run locally without an LLM API key. When used through a coding agent, that agent manages its own model access and credentials.

## Setup and run

### Install in your project

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/). Check an installed package with `soul --version` or `python -m soul --version`.

Install Soul from a checkout you can access:

```sh
git clone https://github.com/rakaiskandar/soul.git
uv tool install ./soul
```

Then switch to the project where you want to use Soul:

```sh
cd /path/to/your-project
soul install --project --platform codex
soul init .
```

`install` registers the MCP server, installs a Soul skill or command, and adds startup instructions to `AGENTS.md`. Use `--platform` to select your agent. The `auto` option detects `.agents`, `.claude`, `.gemini`, `.cursor`, or `.codex`; if none exists, it uses `.agents`. The generic `.agents/mcp.json` is a template; support for loading it varies by agent.

Restart your coding agent to load the MCP configuration and skill. In Codex, type `$soul` or select Soul through `/skills`. In Claude Code, Gemini CLI, and Cursor, use `/soul`. The installer creates these entries through each agent's skill or command files. MCP prompt registration alone is insufficient. See [platform paths and troubleshooting](docs/reference.md#platform-installation).

### Install for all your projects

`uv tool install` adds Soul to your user's PATH. To register its agent integration globally, run:

```sh
soul install --global --platform <your_coding_agents>
```

Start your coding agent from the project directory. Soul selects that project's `.soul/graph.rl` and initializes it on the first context request. Global installation shares the integration across projects; each project keeps its own rules and findings. If your agent starts MCP outside the project, use a project installation to bind the graph explicitly.

To upgrade an existing installation from this checkout, run `uv tool install --force .`, then rerun `soul install --global --platform <your_coding_agents>` and restart.

### Reach a first result

After initialization, query the graph from the terminal:

```sh
soul query "fix checkout address validation" --target src/checkout.py --budget 800
```

Replace the example task and target path with your own. The command prints applicable rules, selected procedure steps, and relevant documents or findings within the 800-token budget.

Select a persona for solo work with `soul query "review checkout" --target src/checkout.py --role Reviewer --budget 1000`. Soul includes its full lens, tool guidance, revision, and additional rules; no worker or subtask is created by this query.

### Daily workflow

```mermaid
flowchart TD
    Task["Give your coding agent a task"] --> Context["Retrieve context with an optional persona"]
    Context --> Work["Follow the rules and implement the task"]
    Work --> Verify["Run focused verification"]
    Verify --> Record["Record findings, decisions, and failures"]
    Record --> Complete["Complete the tracked task and refresh snapshots"]
    Complete --> Result["Report the result to the user"]
```

In your coding agent:

1. Call `get_task_context` with the task, a project-relative target path when known, and a token budget such as 1,000. Include `role` when a persona is requested or clearly appropriate; this works for solo tasks too.
2. Follow the returned rules and procedure. Read source files as needed and reuse prior findings.
3. Before recording evidence or delegating, call `dispatch_subtask` for the chosen persona to obtain a subtask ID. The host agent launches any worker; dispatch itself only records the subtask and returns context.
4. Save verified observations with `record_finding`, choices with `record_decision`, and failures with `log_failed_attempt`.
5. Run the project's verification commands and record the outcomes.
6. Call `complete_task(subtask_id)` after final evidence is recorded. It marks the tracked task complete and refreshes the report and viewer once. In the terminal, use `soul complete SUBTASK_ID`.

The first MCP request synchronizes the project. Later context requests and dispatches check code, instructions, skills and references, project docs, manifests, and `.soul/config.json` for changes. Soul synchronizes changed inputs before retrieval and skips recompilation when inputs are unchanged. CLI queries also synchronize before retrieval.

Soul saves findings, decisions, and failures immediately. Task completion refreshes the report and viewer. Run `soul init .` to force a full synchronization and snapshot refresh. After changing Soul's own implementation, restart its MCP process to load the new code.

### Customize your project

Edit personas and custom rules in `.soul/config.json`, or ask the agent to use Soul's management tools. Five starter personas are available: Orchestrator, Coder, Explorer, Tester, and Reviewer. Edit Markdown-derived rules in their source files. [Management reference](docs/reference.md#manage-personas-and-rules)

Add skill packs to `.agents/skills/`, `.codex/skills/`, `.claude/skills/`, `.gemini/`, or `.cursor/`. Soul discovers their `SKILL.md` files and linked Markdown during synchronization. Built-in procedures cover implementation, bug fixing, impact review, verification, brainstorming, architecture decisions, and release readiness. Soul ranks whole skills by task intent and stack, then includes their steps in order until the budget is reached. [Skill retrieval](docs/reference.md#automatic-skill-retrieval)

Keep PRDs and design notes under `docs/`, such as `docs/prd/checkout.md`. Soul retrieves matching sections within the context budget. Record a finding against that document path so later related tasks can reuse it. [Document retrieval](docs/reference.md#retrieve-project-prds-and-docs)

## Where the data lives

Each project keeps its graph at [`.soul/graph.rl`](.soul/graph.rl), relative to the project root.

Run `soul init .` in a project to create or refresh these local files:

| File | Purpose |
| --- | --- |
| `.soul/config.json` | Editable personas and custom rules. |
| `.soul/graph.rl` | Compiled graph and recorded agent memory. |
| `.soul/SOUL_REPORT.md` | Current graph inventory, personas, skills, recent tasks, and evidence. Query token metrics are optional. |
| `.soul/soul.html` | Offline interactive graph viewer. |

The graph contains compiled instructions and recorded agent memory. Edit personas and custom rules in JSON, and edit skills and project documents in their source files. Review recorded findings, errors, and decisions before sharing the graph.

Inspect the compiled graph from the terminal with `soul stats`, or open `.soul/soul.html` in a browser to explore it.

The default report describes the current graph. To include context metrics for your own task, run `soul init . --intent "review checkout" --target src/checkout.py --role Reviewer --budget 1000`. Use the same options with `soul stats` for a terminal comparison.

## Contribute to Soul

To work on Soul itself, run these commands inside the Soul checkout:

```sh
uv sync --locked
uv run python -m unittest discover -s tests -v
uv build
```

| Path | Contents |
| --- | --- |
| `src/soul/` | CLI, MCP server, graph compiler, context retrieval, and management tools. |
| `src/assets/` | Graph viewer, logo, tokenizer data, and license notices. |
| `tests/` | Unit and integration checks for Soul. |
| `docs/` | CLI/MCP reference and architecture decisions. |

See the [documentation index](docs/README.md) for configuration, graph design, and architecture decisions. Bundled D3 and tiktoken assets include their license notices. See [installation verification](docs/verification.md) for local checks.
