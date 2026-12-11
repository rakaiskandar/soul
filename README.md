<div align="center">

<img src="src/assets/soul-ghost.png" alt="Soul, a smiling blue ghost" width="128">

# Soul

Project rules, personas, skills, and less repeated instruction context for your coding agents.

[![Built for Relate by Neo4j Hackathon](https://img.shields.io/badge/Built_for-Relate_by_Neo4j_Hackathon-018BFF?style=flat-square)](https://relate.devpost.com/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)

</div>

Soul compiles repository instructions, skills, and documentation into a local [Relate](https://neo4j.com/developer/relatedb/) graph. Coding agents retrieve relevant guidance and prior findings through MCP or the CLI. No database server is needed.

## Use case

Coding agents often reread the same instructions and source files across tasks and workers. Soul gives them:

- Repository rules and ordered skill procedures for the current task.
- Persona guidance, such as a review lens and suggested tools.
- Relevant sections from project documents and findings from earlier work.

Each response has a configurable token budget that retains all applicable rules. Soul asks for a larger budget if those rules do not fit. Your coding agent still plans the work, runs tools, and verifies changes; total session-token savings depend on that workflow.

## How it uses Relate

- **Mode:** A persistent single-file database at [`.soul/graph.rl`](.soul/graph.rl).
- **Why single file:** CLI and MCP clients share one local graph per project. The store can be copied or committed alongside the code. Soul locks it and opens a transaction for each operation.
- **Graph model:** Directories connect to scoped rules, personas inherit rules, skills contain ordered steps, and documents contain sections. Subtasks connect to findings, decisions, and failed attempts.

For example, a task targeting `src/soul/report.py` retrieves its directory rules through `GOVERNED_BY` relationships and prior findings associated with that path. `soul explain src/soul/report.py` shows the file's neighbors, rules, and recorded findings. Fresh graphs have no work history.

See the [graph model](docs/reference.md#storage-and-graph-model) and [architecture decisions](docs/adr/README.md) for details.

### Tools and AI use

Soul uses Python, Relate/Cypher, FastMCP, Typer, tiktoken, and D3. [Implementation stack](docs/reference.md#implementation-stack)

OpenAI Codex assisted with implementation, debugging, tests, and documentation under the author's direction and review. Soul runs locally without an LLM API key; your coding agent manages its own model access.

## Setup and run

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

### Try Soul and inspect the graph

Run these commands to explore Soul's own repository without configuring a coding agent:

```sh
git clone https://github.com/rakaiskandar/soul.git
cd soul
uv sync --locked
uv run soul init .
uv run soul stats
uv run soul query "review graph reporting" --target src/soul/report.py --role Reviewer --budget 1000
```

Open [`.soul/soul.html`](.soul/soul.html) in your browser to search the graph and inspect nodes and relationships. Initialization creates or refreshes the persistent store, report, and viewer.

### Use Soul in your coding agent

From the Soul checkout, install the CLI:

```sh
uv tool install .
```

Then switch to your project and register an integration:

```sh
cd /path/to/your-project
soul install --project --platform codex
soul init .
```

Replace `codex` with `claude`, `gemini`, or `cursor` as needed. Restart your coding agent, then use `$soul` in Codex (or select it through `/skills`) and `/soul` in the other supported agents.

For all your projects, use `soul install --global --platform codex` instead of the project install. Start your agent from the project directory; each project keeps its own graph. [Platform setup and troubleshooting](docs/reference.md#platform-installation)

### CLI guide

Run `soul` commands from your project directory, or use `uv run soul` from this checkout. Replace example paths with your own.

| Task | Command |
| --- | --- |
| Refresh the graph, report, and viewer | `soul init .` |
| Retrieve task context | `soul query "fix checkout" --target src/checkout.py --budget 1000` |
| Brainstorm and plan a feature | Ask your agent: “Use Soul to brainstorm options and plan [feature] for this project.” Or run `soul query "brainstorm and plan [feature]" --target src/checkout.py` |
| Inspect graph counts | `soul stats` |
| Inspect a file's rules and findings | `soul explain src/checkout.py` |
| List personas or rules | `soul persona list` / `soul rule list` |
| Discover commands and options | `soul --help` / `soul query --help` |

See the [CLI reference](docs/reference.md#cli-commands) for graph paths, scoped rules, Git hooks, and tracked-task completion.

### Agent workflow and customization

The agent retrieves task context, follows the returned rules, verifies its work, and records findings. For tracked work, `dispatch_subtask` provides an ID and persona guidance; the host agent launches any workers. `complete_task` refreshes the report and viewer after verification. [MCP workflow](docs/reference.md#mcp-interface)

Source changes synchronize before retrieval. Reports and the viewer refresh on task completion or `soul init .`. Restart MCP after changing Soul's own implementation.

Edit personas and custom rules in `.soul/config.json`. Add `SKILL.md` files under supported agent folders and keep PRDs or design notes under `docs/`. [Configuration and retrieval](docs/reference.md#manage-personas-and-rules)

## Where the data lives

| File | Purpose |
| --- | --- |
| [`.soul/graph.rl`](.soul/graph.rl) | Persistent Relate graph and recorded agent memory. |
| `.soul/config.json` | Editable personas and custom rules. |
| [`.soul/SOUL_REPORT.md`](.soul/SOUL_REPORT.md) | Graph inventory and recent work. |
| [`.soul/soul.html`](.soul/soul.html) | Offline graph viewer; keep `soul-ghost.png` beside it. |

Edit source instructions, skills, and documents rather than their compiled graph records. Review recorded findings, errors, and decisions before sharing the store.

For development commands and packaging checks, see [installation verification](docs/verification.md). The [documentation index](docs/README.md) links the full reference and architecture decisions.
