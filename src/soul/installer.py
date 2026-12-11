"""Native agent configuration and bootstrap installation."""

from enum import Enum
import json
import os
from pathlib import Path
import sys

import tomlkit

from .db import DB_PATH, SoulError
from .parser import BOOTSTRAP, read_text
from .report import write_atomic

class Platform(str, Enum):
    auto = "auto"
    agents = "agents"
    claude = "claude"
    gemini = "gemini"
    cursor = "cursor"
    codex = "codex"
    all = "all"

VENDORS = tuple(platform.value for platform in Platform
                if platform not in {Platform.auto, Platform.all})
DESCRIPTION = "Load project rules, procedures, and shared findings from Soul."
INVOCATIONS = {
    "agents": "Use the soul skill in a compatible agent; .agents/mcp.json is a generic template.",
    "claude": "Claude Code: /soul",
    "gemini": "Gemini CLI: /soul",
    "cursor": "Cursor: /soul",
    "codex": "Codex: $soul (check /skills if it is missing)",
}
DEFAULT_SERVER = {"command": "soul-mcp", "args": ["--db", DB_PATH.as_posix()]}
SLASH_PROMPT = """Use the Soul MCP server for this request.
For status, inspect the soul://anchors resource or run soul stats.
For a task, call get_task_context with the request, its project-relative target path
if known, and a token budget of 1000. Follow the returned rules and ordered steps.
Include role when the user requests a persona or the task has a clear role, such as Reviewer.
Role-aware context works without launching a worker. Use dispatch_subtask to obtain
a subtask ID before recording evidence or delegating, and reuse its findings. Record verified
findings, failed attempts, and significant decisions in the shared graph.
If Soul reports a circuit breaker, change strategy before attempting the action again.
The first MCP request initializes and synchronizes the graph, including supported skills.
Later context requests check local source changes and synchronize when needed.
After verification and final evidence, call complete_task with the tracked subtask ID
to mark it complete and refresh the report and viewer once.
Without MCP, run `soul query "<intent>"` to synchronize and retrieve context.
"""
BOOTSTRAP_TEXT = """<!-- soul:begin -->
# Soul agent bootstrap

Soul stores this repository's rules, procedures, and shared agent findings in
`.soul/graph.rl`.

## Turn 1

- Call Soul's `get_task_context` with the user's intent.
- Include the project-relative target path when known and start with a 1,000-token budget.
- Include `role` when a persona is requested or clearly appropriate; this also works for solo tasks.
- Follow the applicable rules and selected procedure.
- Use the returned findings to avoid repeating repository scans.
- Read source files as needed for the task. Load skill documents through Soul on demand.
- The first MCP task-context request initializes and synchronizes the graph, including skills.
- Later context requests check local source changes and synchronize when needed.
- Without MCP, run `soul query "<intent>"` to sync and retrieve; use `soul init .` to refresh reports.

## Delegation and verification

- Use `dispatch_subtask` to obtain a subtask ID before recording evidence or delegating.
- Save evidence with `record_finding` and choices with `record_decision`.
- Log failed actions with `log_failed_attempt`. Change strategy when it trips the circuit breaker.
- Run focused verification before completing the task.
- After final evidence and verification, call `complete_task` with the tracked subtask ID to refresh the report and viewer.

Use `$soul` in Codex or `/soul` in Claude Code, Gemini CLI, and Cursor.
Run `soul stats` for a quick graph summary.
<!-- soul:end -->
"""

def read_mapping(path, decoder):
    if not path.exists():
        return decoder("{}") if decoder is json.loads else decoder("")
    try:
        result = decoder(read_text(path))
    except ValueError as exc:
        raise SoulError(f"Invalid config {path}: {exc}") from exc
    if not hasattr(result, "setdefault"):
        raise SoulError(f"Expected a configuration mapping in {path}.")
    return result

def merge_server(path, config, key, server, *, legacy=None):
    servers = config.setdefault(key, {})
    if not hasattr(servers, "setdefault"):
        raise SoulError(f"{key} must be a mapping in {path}.")
    existing = servers.setdefault("soul", server)
    if not hasattr(existing, "setdefault"):
        raise SoulError(f"Soul's entry must be a mapping in {path}.")
    variants = legacy if isinstance(legacy, tuple) else (legacy,) if legacy else ()
    if any(all(existing.get(field) == value for field, value in variant.items()) for variant in variants):
        existing.update(server)
    for field, value in server.items():
        if existing.setdefault(field, value) != value:
            raise SoulError(f"Existing Soul {field} in {path} differs. Reconcile that entry before installing.")
    return existing

def installed_server(db_path=DB_PATH):
    python = Path(sys.executable).absolute()
    launcher = python.with_name("soul-mcp.exe" if os.name == "nt" else "soul-mcp")
    executable = str(launcher) if launcher.is_file() else None
    args = ["--db", db_path.as_posix()]
    if executable:
        return {"command": str(Path(executable).absolute()), "args": args}
    return {"command": str(python), "args": ["-m", "soul.server", *args]}


def codex_config(path, *, cwd=None):
    config = read_mapping(path, tomlkit.parse)
    server = installed_server(cwd.resolve() / DB_PATH if cwd is not None else DB_PATH)
    entry = merge_server(path, config, "mcp_servers", server,
                         legacy=(DEFAULT_SERVER, installed_server()))
    if cwd is not None:
        expected = str(cwd.resolve())
        existing_cwd = entry.setdefault("cwd", expected)
        if not isinstance(existing_cwd, str) or Path(existing_cwd).resolve() != cwd.resolve():
            raise SoulError(f"Existing Soul cwd in {path} points to another project. Reconcile that entry before installing.")
    elif entry.get("cwd"):
        raise SoulError(f"Global Soul entry in {path} has a fixed cwd. Remove it or use a project installation.")
    return tomlkit.dumps(config)

def add_bootstrap(root):
    path = root / "AGENTS.md"
    text = read_text(path) if path.exists() else ""
    if BOOTSTRAP.search(text):
        updated = BOOTSTRAP.sub(lambda _: BOOTSTRAP_TEXT.rstrip(), text, count=1)
    else:
        updated = BOOTSTRAP_TEXT + ("\n" + text if text else "")
    write_atomic(path, updated)

def configure(root: Path, platform: Platform, *, user=False):
    root = root.resolve()
    detected = [name for name in VENDORS if (root / f".{name}").is_dir()]
    if user and os.environ.get("CODEX_HOME") and "codex" not in detected:
        detected.append("codex")
    if platform == Platform.all:
        selected = VENDORS
    elif platform == Platform.auto:
        selected = detected or ["agents"]
    else:
        selected = [platform.value]

    server = installed_server(DB_PATH if user else root.resolve() / DB_PATH)
    skill = f"---\nname: soul\ndescription: {DESCRIPTION}\n---\n\n{SLASH_PROMPT}"
    changes = []
    for name in selected:
        directory = root / f".{name}"
        if name == "codex":
            if user and os.environ.get("CODEX_HOME"):
                directory = Path(os.environ["CODEX_HOME"]).expanduser().resolve()
            config_path = directory / "config.toml"
            changes.append((config_path, codex_config(config_path, cwd=None if user else root)))
            changes.append((root / ".agents/skills/soul/SKILL.md", skill))
            continue
        if name == "claude":
            config_path = root / (".claude.json" if user else ".mcp.json")
        elif name == "gemini":
            config_path = directory / "settings.json"
        else:
            config_path = directory / "mcp.json"
        config = read_mapping(config_path, json.loads)
        merge_server(config_path, config, "mcpServers", server, legacy=DEFAULT_SERVER)
        changes.append((config_path, json.dumps(config, indent=2, ensure_ascii=False) + "\n"))
        if name in {"agents", "claude"}:
            changes.append((directory / "skills/soul/SKILL.md", skill))
        elif name == "gemini":
            command = tomlkit.document()
            command["description"] = DESCRIPTION
            command["prompt"] = SLASH_PROMPT + "\nTask: {{args}}"
            changes.append((directory / "commands/soul.toml", tomlkit.dumps(command)))
        else:
            changes.append((directory / "commands/soul.md", SLASH_PROMPT))
            changes.append((directory / "skills/soul/SKILL.md", skill))
    for path, _ in changes:
        if (path.name in {"SKILL.md", "soul.md", "soul.toml"} and path.exists()
                and "Use the Soul MCP server for this request." not in read_text(path)):
            raise SoulError(f"Existing {path} is not a generated Soul entry. Reconcile it before installing.")
    for path, text in changes:
        write_atomic(path, text)
    if not user:
        add_bootstrap(root)
    return selected
