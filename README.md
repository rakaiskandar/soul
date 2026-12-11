<div align="center">

<img src="src/assets/soul-ghost.png" alt="Soul, a smiling blue ghost" width="128">

# Soul

**Consistent project personas, relevant skills, and less repeated instruction context for your coding agents.**

[![Built for Relate by Neo4j Hackathon](https://img.shields.io/badge/Built_for-Relate_by_Neo4j_Hackathon-018BFF?style=flat-square)](https://relate.devpost.com/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)

</div>

Soul gives coding agents consistent project personas and relevant skills while reducing repeated instruction context. It compiles repository instructions, skills, and documentation into a local [Relate](https://neo4j.com/developer/relatedb/) graph, then returns the relevant context and shared findings through MCP or the CLI. Runs locally with no database server to manage.

## Use case

Coding agents carry large instruction manuals between tasks and repeat file reads across workers. Soul retrieves the relevant rules, skill steps, requirements, and prior findings so agents can reuse a consistent project profile with less upfront context.

- Retrieve ordered procedures from task-relevant skills instead of loading whole manuals upfront.
- Reuse recorded findings to help avoid repeating repository exploration.
- Keep returned task context within a configurable token budget while retaining all applicable rules.

| Capability | What your agent receives |
| --- | --- |
| Personas | A role, review lens, applicable rules, and tool guidance. Each dispatch records the persona revision used. |
| Repository rules | Compact starter rules and directory-specific guidance compiled from `AGENTS.md`. |
| Skills | Ordered procedures from `SKILL.md` files, selected by task intent and detected project stack. |
| Project documents | Short excerpts from PRDs and architecture notes under `docs/`. |
| Shared memory | Prior findings, decisions, and repeated-failure warnings for later work. |

Soul stores this context in `.soul/graph.rl`. Your coding agent plans the work, launches workers, runs tools, verifies changes, and handles releases. Persona profiles keep the supplied guidance consistent across connected agents; following that guidance depends on the host and model.

A token budget limits each returned task context. If the applicable rules exceed that budget, Soul asks for a larger budget rather than dropping rules. Total session-token savings depend on the task, agent host, and subsequent work; they require paired agent runs to measure.

## How it uses Relate

- **Mode:** Single file, persisted at `.soul/graph.rl`.
- **Why this mode:** Each project has a portable local graph that CLI and MCP clients can share without a database server. Soul locks the store, opens a transaction, and closes the connection after each operation.
- **What the graph models:** Directory-to-rule relationships resolve scoped instructions. Personas reference rules and subtasks snapshot their guidance. Skills link to ordered steps and supporting rules. Documents link to requirement sections. Subtasks link to findings, decisions, and failed attempts so later work can reuse evidence.

[Graph design and architecture decisions](docs/adr/README.md)

## Setup and run

### Install in your project

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/). Check an installed package with `soul --version` or `python -m soul --version`.

First, install the Soul package from a checkout you can access:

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

`install` registers the MCP server and a Soul skill or command, and adds a thin `AGENTS.md` bootstrap. `auto` detects `.agents`, `.claude`, `.gemini`, `.cursor`, or `.codex`; if none exists, it uses `.agents`. Select your agent explicitly with `--platform codex`, for example. The generic `.agents/mcp.json` is a template; agents do not all load it automatically.

Restart your coding agent to load the MCP configuration and skill. In Codex, type `$soul` or select Soul through `/skills`. In Claude Code, Gemini CLI, and Cursor, use `/soul`. These entries come from installed skill or command files; registering an MCP prompt alone does not create the same command in every agent. See [platform paths and troubleshooting](docs/reference.md#platform-installation).

### Install for all your projects

The package installed by `uv tool install` is available on your user's PATH. Register its agent integration globally as a separate step:

```sh
soul install --global --platform codex
```

Replace `codex` with `claude`, `gemini`, or `cursor`, or use `--platform all`. `--user` remains an alias for `--global`. This installs into your home directory; Codex's MCP config honors `CODEX_HOME` when set, and its skill goes in `~/.agents/skills/soul/SKILL.md`.

Start your coding agent from the project directory. Soul selects that project's `.soul/graph.rl` and initializes it on the first context request. Global installation shares the integration across projects; each project keeps its own rules and findings. If your agent starts MCP outside the project, use a project installation to bind the graph explicitly.

To upgrade an existing installation from this checkout, run `uv tool install --force .`, then rerun `soul install --global --platform codex` and restart Codex. Older `.codex/prompts/soul.md` files are retained; new installs use a discoverable skill.

### Reach a first result

After initialization, retrieve a first result from the terminal:

```sh
soul query "fix checkout address validation" --target src/checkout.py --budget 800
```

This prints applicable rules, selected procedure steps, and relevant documents or findings within the 800-token budget. Replace the intent and target with your own task.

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

In your coding agent, follow this workflow:

1. Call `get_task_context` with the task, a project-relative target path when known, and a token budget such as 1,000. Include `role` when a persona is requested or clearly appropriate; this works for solo tasks too.
2. Follow the returned rules and procedure. Read source files as needed and reuse prior findings.
3. Before recording evidence or delegating, call `dispatch_subtask` for the chosen persona to obtain a subtask ID. The host agent launches any worker; dispatch itself only records the subtask and returns context.
4. Save verified observations with `record_finding`, choices with `record_decision`, and failures with `log_failed_attempt`.
5. Run the project's verification commands and record the outcomes.
6. Call `complete_task(subtask_id)` after final evidence is recorded. It marks the tracked task complete and refreshes the report and viewer once. In the terminal, use `soul complete SUBTASK_ID`.

The first MCP request synchronizes the project automatically. Later context requests and dispatches check local inputs for changes, including code, instructions, skills and references, project docs, manifests, and `.soul/config.json`; changed inputs are synchronized before retrieval. Unchanged inputs skip recompilation, and CLI queries also synchronize before retrieval. Findings, decisions, and failures are saved immediately without regenerating snapshots. Task completion refreshes the report and viewer; `soul init .` remains available to force a full synchronization and snapshot refresh. Reloading changed Soul implementation code still requires restarting its MCP process.

### Customize your project

Edit personas and custom rules in `.soul/config.json`, or ask the agent to use Soul's management tools. Five starter personas are available: Orchestrator, Coder, Explorer, Tester, and Reviewer. Edit Markdown-derived rules in their source files. [Management reference](docs/reference.md#manage-personas-and-rules)

Add skill packs to `.agents/skills/`, `.codex/skills/`, `.claude/skills/`, `.gemini/`, or `.cursor/`. Soul discovers their `SKILL.md` files and linked Markdown during synchronization. Built-in procedures cover implementation, bug fixing, impact review, verification, brainstorming, architecture decisions, and release readiness. Soul ranks skills by task intent and stack, then includes their steps in order until the budget is reached; it does not independently rank each step. [Skill retrieval](docs/reference.md#automatic-skill-retrieval)

Keep PRDs and design notes under `docs/`, such as `docs/prd/checkout.md`. Soul retrieves matching sections within the context budget. Record a finding against that document path so later related tasks can reuse it. [Document retrieval](docs/reference.md#retrieve-project-prds-and-docs)

## Where the data lives

The persistent store in this repository is [`.soul/graph.rl`](.soul/graph.rl). In other projects, Soul uses the same path relative to that project root.

Run `soul init .` in a project to create or refresh these local files:

| File | Purpose |
| --- | --- |
| `.soul/config.json` | Editable personas and custom rules. |
| `.soul/graph.rl` | Compiled graph and recorded agent memory. |
| `.soul/SOUL_REPORT.md` | Current graph inventory, personas, skills, recent tasks, and evidence. Query token metrics are optional. |
| `.soul/soul.html` | Offline interactive graph viewer. |

The graph contains compiled instructions and agent-recorded memory. Personas and custom rules are edited in JSON; skills and project documents stay in their source files. Review recorded findings, errors, and decisions before sharing the graph.

Inspect the compiled graph from the terminal with `soul stats`, or open `.soul/soul.html` in a browser to explore it.

The default report describes the current graph without selecting a sample task. To include context metrics for your own task, run `soul init . --intent "review checkout" --target src/checkout.py --role Reviewer --budget 1000`. Use the same options with `soul stats` for a terminal comparison.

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
