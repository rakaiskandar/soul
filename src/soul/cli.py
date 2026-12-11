"""Soul CLI and Git post-commit integration."""

from functools import wraps
from importlib.metadata import PackageNotFoundError, version as package_version
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

from filelock import Timeout
import relate
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
import typer

from . import db, management, project_config
from .installer import INVOCATIONS, Platform, configure
from .parser import git, read_text
from .report import metrics, write_atomic
from .retrieval import task_context, tokens
from .synchronization import complete_task as complete_project_task, sync_root

app = typer.Typer(
    no_args_is_help=True,
    help="Portable coding-agent personas, task-routed skills, and shared project memory.",
)
rule_app = typer.Typer(no_args_is_help=True, help="Manage scoped Soul rules and their revisions.")
persona_app = typer.Typer(no_args_is_help=True, help="Create and edit subagent personas.")
hook_app = typer.Typer(no_args_is_help=True, help="Manage Git sync hooks.")
app.add_typer(rule_app, name="rule")
app.add_typer(persona_app, name="persona")
app.add_typer(hook_app, name="hook")
console = Console()
errors = Console(stderr=True)

@app.callback(invoke_without_command=True)
def main(version: bool = typer.Option(False, "--version", is_eager=True, help="Show the installed Soul version.")):
    """Portable project personas, task-routed skills, and shared graph memory."""
    if version:
        try:
            installed = package_version("soul")
        except PackageNotFoundError:
            installed = "development checkout"
        console.print(f"Soul {installed}", markup=False)
        raise typer.Exit()

HOOK_START = "# soul:begin"
HOOK_END = "# soul:end"
HOOK_BLOCK = re.compile(r"(?m)^# soul:begin\n.*?^# soul:end\n?", re.S)

def cli_errors(func):
    @wraps(func)
    def command(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except (db.SoulError, relate.Error, OSError, Timeout) as exc:
            errors.print(f"Error: {exc}", markup=False)
            raise typer.Exit(1) from exc
    return command

def sync(root, *, incremental=False, report_options=None):
    sync_root(root, incremental=incremental, report_options=report_options)

def use_project():
    root = db.project_root()
    return root, root / db.DB_PATH

def print_json(data):
    console.print_json(json.dumps(data, ensure_ascii=False))

@app.command()
@cli_errors
def install(
    project: bool = typer.Option(False, "--project", help="Install in the project (default)."),
    user: bool = typer.Option(False, "--global", "--user", help="Install for your user across projects."),
    platform: Platform = typer.Option(Platform.auto, "--platform", case_sensitive=False),
):
    """Install agent skills/commands and MCP configuration."""
    if project and user:
        raise typer.BadParameter("Choose either --project or --global/--user.")
    root = Path.home() if user else db.project_root()
    platforms = configure(root, platform, user=user)
    console.print(f"Installed Soul for {', '.join(platforms)} in {root}", markup=False)
    for name in platforms:
        console.print(INVOCATIONS[name], markup=False)
    if user:
        console.print("Global setup keeps each project's graph separate. Start your agent from the project directory.")
    console.print("Restart your coding agent to reload skills and MCP configuration.")

@app.command()
@cli_errors
def init(
    path: Path = typer.Argument(Path("."), exists=True, file_okay=False, resolve_path=True),
    intent: str | None = typer.Option(None, "--intent", help="Include context metrics for this explicit task."),
    target: str = typer.Option("", "--target", help="Project-relative target for --intent."),
    role: str | None = typer.Option(None, "--role", help="Persona for --intent."),
    budget: int = typer.Option(1000, "--budget", min=1),
):
    """Compile a repository and generate the Markdown report and graph viewer."""
    sync(path, report_options={"intent": intent, "target_path": target, "role": role, "token_budget": budget})
    outputs = Table.grid(padding=(0, 2))
    outputs.add_column(style="cyan", no_wrap=True)
    outputs.add_column(overflow="fold")
    for label, file in (
        ("Graph", db.DB_PATH),
        ("Report", Path(".soul/SOUL_REPORT.md")),
        ("Viewer", Path(".soul/soul.html")),
    ):
        outputs.add_row(label, file.as_posix())
    console.print(Text.assemble(("Project  ", "cyan"), str(path)))
    console.print(Panel(outputs, title="[bold]Soul initialized[/bold]", title_align="left",
                        border_style="cyan", expand=False))
    if path.resolve() != Path.cwd().resolve():
        console.print("Run these commands from the initialized repository.")
    command = "uv run soul" if os.environ.get("UV_RUN_RECURSION_DEPTH") else "soul"
    console.print(f"[cyan]Inspect[/cyan]  {command} stats")
    console.print(f'[cyan]Query[/cyan]    {command} query "<your task>" --budget 1000')

@app.command()
@cli_errors
def complete(subtask_id: str):
    """Mark a tracked task complete and refresh its project's report and viewer."""
    root, _ = use_project()
    print_json(complete_project_task(root, subtask_id))


@app.command()
@cli_errors
def query(
    intent: str,
    budget: int = typer.Option(800, "--budget", min=1),
    target: str = typer.Option("", "--target", help="Project-relative target file or directory."),
    role: str | None = typer.Option(None, "--role", help="Include this persona's full lens, tool guidance, and rules."),
):
    """Print a token-budgeted task context."""
    root, store = use_project()
    sync_root(root, refresh_reports=False)
    with db.open_db(store) as connection:
        context = task_context(connection, intent, target, budget, role)
    typer.echo(context)
    errors.print(f"{tokens(context)}/{budget} tokens (cl100k_base)", markup=False)

def node_name(data):
    return data.get("name") or data.get("role") or data.get("path") or data.get("id") or "?"

@app.command("path")
@cli_errors
def show_path(node_a: str, node_b: str):
    """Show the shortest undirected path between two indexed targets."""
    root, store = use_project()
    sync_root(root, refresh_reports=False)
    with db.open_db(store) as connection:
        result = db.shortest_path(connection, node_a, node_b)
    if not result:
        console.print(f"No path between {node_a} and {node_b}.", markup=False)
        return
    names = [f"{label}({node_name(node)})" for label, node in zip(result["labels"], result["nodes"])]
    console.print(names[0] + "".join(f" -[{edge}]- {node}" for edge, node in zip(result["edges"], names[1:])), markup=False)

@app.command()
@cli_errors
def explain(target: str):
    """Inspect a file or symbol, its neighbors, scoped rules, and prior findings."""
    root, store = use_project()
    sync_root(root, refresh_reports=False)
    with db.open_db(store) as connection:
        result = db.explain_target(connection, target)
    print_json(result)

def update_project_config(operation, *args, **kwargs):
    return operation(db.project_root(), *args, **kwargs)

@rule_app.command("add")
@cli_errors
def rule_add(text: str, scope: str = typer.Option("global", "--scope")):
    """Add a global or directory-scoped rule."""
    rule = update_project_config(project_config.add_rule, text, scope)
    console.print(f"Added {rule['id']}", markup=False)

@rule_app.command("list")
@cli_errors
def rule_list(include_retired: bool = typer.Option(False, "--all", help="Include retired rules.")):
    """Show rule IDs, scopes, and current revisions."""
    root, store = use_project()
    sync_root(root, refresh_reports=False)
    with db.open_db(store) as connection:
        print_json(management.list_rules(connection, include_retired=include_retired))

@rule_app.command("edit")
@cli_errors
def rule_edit(
    rule_id: str,
    text: str | None = typer.Argument(None, help="Replacement text. Omit to change only the scope."),
    scope: str | None = typer.Option(None, "--scope", help="New global or project-relative directory scope."),
):
    """Revise a project rule in .soul/config.json and retain the prior revision."""
    update_project_config(project_config.edit_rule, rule_id, text=text, scope=scope)
    _, store = use_project()
    with db.open_db(store) as connection:
        print_json(management.get_rule(connection, rule_id))

@rule_app.command("history")
@cli_errors
def rule_history(rule_id: str):
    """Show the current rule and its previous revisions."""
    root, store = use_project()
    sync_root(root, refresh_reports=False)
    with db.open_db(store) as connection:
        print_json(management.rule_history(connection, rule_id))

@rule_app.command("retire")
@cli_errors
def rule_retire(rule_id: str):
    """Retire a project rule from future task context."""
    update_project_config(project_config.retire_rule, rule_id)
    _, store = use_project()
    with db.open_db(store) as connection:
        print_json(management.get_rule(connection, rule_id))

@persona_app.command("list")
@cli_errors
def persona_list():
    """Show the available personas and their configuration."""
    root, store = use_project()
    sync_root(root, refresh_reports=False)
    with db.open_db(store) as connection:
        print_json(db.personas(connection))

@persona_app.command("add")
@cli_errors
def persona_add(
    role: str,
    lens: str,
    tools: list[str] = typer.Option([], "--tool", help="Tool name. Repeat for multiple tools."),
    rule_ids: list[str] = typer.Option([], "--rule", help="Additional rule ID. Repeat for multiple rules."),
):
    """Create a persona that can receive new subtasks."""
    update_project_config(project_config.add_persona, role, lens, tools, rule_ids)
    _, store = use_project()
    with db.open_db(store) as connection:
        print_json(next(item for item in db.personas(connection) if item["role"].casefold() == " ".join(role.split()).casefold()))

@persona_app.command("edit")
@cli_errors
def persona_edit(
    role: str,
    lens: str | None = typer.Option(None, "--lens"),
    tools: list[str] = typer.Option([], "--tool", help="Replace the tool list. Repeat for multiple tools."),
    rule_ids: list[str] = typer.Option([], "--rule", help="Replace the additional rule list. Repeat for multiple rules."),
    clear_tools: bool = typer.Option(False, "--clear-tools", help="Clear the configured tools."),
    clear_rules: bool = typer.Option(False, "--clear-rules", help="Clear the additional rules."),
):
    """Update a persona for future dispatches."""
    if (clear_tools and tools) or (clear_rules and rule_ids):
        raise typer.BadParameter("Use a replacement list or its matching clear option.")
    update_project_config(project_config.edit_persona, role, lens=lens,
                          allowed_tools=[] if clear_tools else tools or None,
                          rule_ids=[] if clear_rules else rule_ids or None)
    _, store = use_project()
    with db.open_db(store) as connection:
        print_json(next(item for item in db.personas(connection) if item["role"].casefold() == " ".join(role.split()).casefold()))


@app.command()
@cli_errors
def stats(
    intent: str | None = typer.Option(None, "--intent", help="Include context metrics for this explicit task."),
    target: str = typer.Option("", "--target"),
    role: str | None = typer.Option(None, "--role"),
    budget: int = typer.Option(1000, "--budget", min=1),
):
    """Show current graph inventory and optional task-specific context metrics."""
    _, store = use_project()
    with db.open_db(store) as connection:
        data = metrics(connection, intent=intent, target_path=target, role=role, token_budget=budget)
    summary = Table(title="Soul graph", title_justify="left", header_style="bold cyan")
    summary.add_column("Metric")
    summary.add_column("Count", justify="right")
    for key, label in (("nodes", "Nodes"), ("edges", "Relationships")):
        summary.add_row(label, f"{sum(data[key].values()):,}")
    summary.add_row("Raw Markdown tokens", f"{data['raw']:,}")
    summary.add_row("Pinned anchor tokens", f"{data['anchors']:,}")
    if data["query"] is not None:
        summary.add_row("Query context tokens", f"{data['context']:,} / {budget:,}")
    if data["reduction"] is not None:
        summary.add_row("Corpus minus query context", f"{data['raw'] - data['context']:+,} ({data['reduction']:+.2f}%)")
    console.print(summary)
    if data["query"] is not None:
        console.print(f'Intent: "{intent}"; target: {target or "(project-wide)"}; role: {role or "(none)"} (cl100k_base)', style="dim")
        console.print("Payload comparison only; excludes tool schemas, calls, bootstrap instructions, "
                      "repeated retrievals, and agent work. Not measured session-token savings.", style="dim")
    inventory = Table(title="Graph inventory", title_justify="left", header_style="bold cyan")
    inventory.add_column("Kind", style="dim")
    inventory.add_column("Label")
    inventory.add_column("Count", justify="right")
    for group, kind in (("nodes", "Node"), ("edges", "Relationship")):
        inventory.add_section()
        for name, count in data[group].items():
            inventory.add_row(kind, name, f"{count:,}")
    console.print(inventory)

@hook_app.command("install")
@cli_errors
def install_hook():
    """Install a detached sync block in the repository's post-commit hook."""
    start = Path.cwd()
    location = git(start, "rev-parse", "--show-toplevel")
    if location.returncode:
        raise db.SoulError(location.stderr.decode(errors="replace").strip() or "Run inside a Git worktree.")
    root = Path(location.stdout.decode().strip())
    result = git(root, "rev-parse", "--path-format=absolute", "--git-path", "hooks/post-commit")
    if result.returncode:
        raise db.SoulError(result.stderr.decode(errors="replace").strip())
    script = Path(result.stdout.decode().strip())
    previous = read_text(script) if script.exists() else "#!/bin/sh\n"
    executable = shlex.quote(Path(sys.executable).as_posix())
    repository = shlex.quote(root.as_posix())
    block = f"{HOOK_START}\n{executable} -m soul.cli _hook-spawn {repository} || :\n{HOOK_END}\n"
    if HOOK_BLOCK.search(previous):
        updated = HOOK_BLOCK.sub(lambda _: block, previous, count=1)
    else:
        if not previous.startswith("#!"):
            previous = "#!/bin/sh\n" + previous
        shebang, _, body = previous.partition("\n")
        if not re.search(r"(?:/|\s)(?:ba|da|z|k)?sh(?:\s|$)", shebang):
            raise db.SoulError(f"Existing hook uses a non-shell interpreter: {script}.")
        updated = shebang + "\n" + block + body
    write_atomic(script, updated)
    script.chmod(script.stat().st_mode | 0o111)
    console.print(f"Installed post-commit sync at {script}", markup=False)

@app.command("_hook-spawn", hidden=True)
@cli_errors
def hook_spawn(root: Path):
    log_path = root / ".soul" / "hook.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    options = {"start_new_session": True} if os.name != "nt" else {
        "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    }
    # Git may export repository paths relative to the parent process.
    env = {key: value for key, value in os.environ.items()
           if key not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX"}}
    with log_path.open("ab") as log:
        subprocess.Popen(
            [sys.executable, "-m", "soul.cli", "_hook-sync", str(root)],
            cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=env, **options,
        )

@app.command("_hook-sync", hidden=True)
@cli_errors
def hook_sync(root: Path):
    sync(root.resolve(), incremental=True)

if __name__ == "__main__":
    app()
