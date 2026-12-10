<div align="center">

<img src="src/assets/soul-ghost.png" alt="Soul, a smiling blue ghost" width="128">

# Soul

**Consistent coding-agent personas, relevant skills, and less wasted context.**

[![Built for Relate by Neo4j Hackathon](https://img.shields.io/badge/Built_for-Relate_by_Neo4j_Hackathon-018BFF?style=flat-square)](https://relate.devpost.com/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)

</div>

Soul gives coding agents reusable project personas, task-specific procedures, and shared memory. It compiles repository instructions, skills, and documentation into a local [Relate](https://neo4j.com/developer/relatedb/) graph, then returns the relevant context through MCP or the CLI. Runs locally with no database server to manage.

## Use case

Coding agents carry large instruction manuals between tasks and repeat file reads across workers. Soul retrieves the relevant rules, skill steps, requirements, and prior findings so agents can reuse a consistent project profile with less upfront context.

| Capability | What your agent receives |
| --- | --- |
| Personas | A role, review lens, applicable rules, and tool guidance. Each dispatch records the persona revision used. |
| Repository rules | Compact starter rules and directory-specific guidance compiled from `AGENTS.md`. |
| Skills | Relevant steps from `SKILL.md` files, selected by task intent and detected project stack. |
| Project documents | Short excerpts from PRDs and architecture notes under `docs/`. |
| Shared memory | Prior findings, decisions, and repeated-failure warnings for later work. |

Soul stores this context in `.soul/graph.rl`. Your coding agent plans the work, launches workers, runs tools, verifies changes, and handles releases. Persona profiles keep the supplied guidance consistent across connected agents; following that guidance depends on the host and model.

A token budget limits each returned task context. It does not limit the whole agent session or guarantee total token savings.

## How it uses Relate

- **Mode:** Single file, persisted at `.soul/graph.rl`.
- **Why this mode:** Each project has a portable local graph that CLI and MCP clients can share without a database server. Soul locks the store, opens a transaction, and closes the connection after each operation.
- **What the graph models:** Directory-to-rule relationships resolve scoped instructions. Personas reference rules and subtasks snapshot their guidance. Skills link to ordered steps and supporting rules. Documents link to requirement sections. Subtasks link to findings, decisions, and failed attempts so later work can reuse evidence.

[Graph design and architecture decisions](docs/adr/README.md)

## Setup and run

### Install in your project

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

First, install the Soul package from a checkout you can access:

```sh
git clone https://github.com/rakaiskandar/soul.git
uv tool install ./soul
```

Then switch to the project where you want to use Soul:

```sh
cd /path/to/your-project
soul install --project --platform auto
soul init .
```

`install` registers the MCP server and native Soul command, and adds a thin `AGENTS.md` bootstrap. `auto` detects `.agents`, `.claude`, `.gemini`, `.cursor`, or `.codex`; if none exists, it uses `.agents`. Select one explicitly with `--platform codex`, for example.

Reopen your coding agent to load the MCP configuration. Use `/soul` (or `$soul` for the installed Codex prompt) to start. See [platform paths and troubleshooting](docs/reference.md#platform-installation) for manual configuration and user-level installs.

### Reach a first result

After initialization, retrieve a first result from the terminal:

```sh
soul query "fix checkout address validation" --target src/checkout.py --budget 800
```

This prints applicable rules, selected procedure steps, and relevant documents or findings within the 800-token budget. Replace the intent and target with your own task.

In your coding agent, follow this workflow:

1. Call `get_task_context` with the task, a project-relative target path when known, and a token budget such as 1,000.
2. Follow the returned rules and procedure. Read source files as needed and reuse prior findings.
3. Before delegating, call `dispatch_subtask` for the chosen persona. The host agent launches the worker.
4. Save verified observations with `record_finding`, choices with `record_decision`, and failures with `log_failed_attempt`.
5. Run the project's verification commands and record the outcomes.

The first MCP request synchronizes the project automatically; CLI queries synchronize before retrieval. After editing source instructions, skills, or JSON during a running MCP session, run `soul init .` or restart the MCP process. Use `soul init .` whenever you want to refresh the report and viewer.

### Customize your project

Edit personas and custom rules in `.soul/config.json`, or ask the agent to use Soul's management tools. Five starter personas are available: Orchestrator, Coder, Explorer, Tester, and Reviewer. Edit Markdown-derived rules in their source files. [Management reference](docs/reference.md#manage-personas-and-rules)

Add skill packs to `.agents/skills/`, `.codex/skills/`, `.claude/skills/`, `.gemini/`, or `.cursor/`. Soul discovers their `SKILL.md` files and linked Markdown during synchronization. Built-in procedures cover implementation, bug fixing, impact review, verification, brainstorming, architecture decisions, and release readiness; their steps are retrieved only when relevant. [Skill retrieval](docs/reference.md#automatic-skill-retrieval)

Keep PRDs and design notes under `docs/`, such as `docs/prd/checkout.md`. Soul retrieves matching sections within the context budget. Record a finding against that document path so later related tasks can reuse it. [Document retrieval](docs/reference.md#retrieve-project-prds-and-docs)

## Where the data lives

The persistent store in this repository is [`.soul/graph.rl`](.soul/graph.rl). In other projects, Soul uses the same path relative to that project root.

Run `soul init .` in a project to create or refresh these local files:

| File | Purpose |
| --- | --- |
| `.soul/config.json` | Editable personas and custom rules. |
| `.soul/graph.rl` | Compiled graph and recorded agent memory. |
| `.soul/SOUL_REPORT.md` | Human-readable inventory and retrieval token counts. |
| `.soul/soul.html` | Offline interactive graph viewer. |

The graph contains compiled instructions and agent-recorded memory. Personas and custom rules are edited in JSON; skills and project documents stay in their source files. Review recorded findings, errors, and decisions before sharing the graph.

### Benchmark

The [paired Codex benchmark](benchmark/README.md) asks the same model to build a Three.js lunar rover in two matching workspaces, with and without Soul. It compares correctness, screenshots, elapsed time, and model token usage.

A separate scripted retrieval demo returns **471 context tokens from 20,444 Markdown tokens (97.7% fewer)**. This measures a controlled retrieval payload; it is not a live agent-session savings result. [Method and full results](docs/reference.md#scripted-retrieval-results)

### Contribute to Soul

To work on Soul itself, run these commands inside the Soul checkout:

```sh
uv sync --locked
uv run python -m unittest discover -s tests -v
uv build
```

Core code lives in `src/soul/`, bundled assets in `src/assets/`, and tests in `tests/`. See the [documentation index](docs/README.md) for the CLI/MCP reference, graph design, and architecture decisions. Bundled D3 and tiktoken assets include their license notices.