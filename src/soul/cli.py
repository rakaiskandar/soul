"""Soul CLI and Git post-commit integration."""

from functools import wraps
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

from . import db, management
from .installer import Platform, configure
from .parser import collect_documents, compile_documents, git, read_text, sync_project
from .report import REPORT_INTENT, metrics, render_reports, write_atomic, write_reports
from .retrieval import task_context, tokens

app = typer.Typer(
    no_args_is_help=True,
    help="Repository rules, skills, and subagent memory. Start with soul init . in your project root.",
)
rule_app = typer.Typer(no_args_is_help=True, help="Manage scoped Soul rules and their revisions.")
persona_app = typer.Typer(no_args_is_help=True, help="Create and edit subagent personas.")
hook_app = typer.Typer(no_args_is_help=True, help="Manage Git sync hooks.")
app.add_typer(rule_app, name="rule")
app.add_typer(persona_app, name="persona")
app.add_typer(hook_app, name="hook")
console = Console()
errors = Console(stderr=True)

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

def sync(root, *, incremental=False):
    with db.open_db(root / db.DB_PATH, create=True) as connection:
        sync_project(connection, root, incremental=incremental)
        reports = render_reports(connection)
        connection.commit()
        write_reports(root, reports)

def use_project():
    root = db.project_root()
    return root, root / db.DB_PATH

def print_json(data):
    console.print_json(json.dumps(data, ensure_ascii=False))

@app.command()
@cli_errors
def install(
    project: bool = typer.Option(False, "--project", help="Install in the project (default)."),
    user: bool = typer.Option(False, "--user", help="Install in your home directory."),
    platform: Platform = typer.Option(Platform.auto, "--platform", case_sensitive=False),
):
    """Install native /soul commands and MCP configuration."""
    if project and user:
        raise typer.BadParameter("Choose either --project or --user.")
    root = Path.home() if user else db.project_root()
    platforms = configure(root, platform, user=user)
    console.print(f"Installed Soul for {', '.join(platforms)} in {root}", markup=False)

@app.command()
@cli_errors
def init(path: Path = typer.Argument(Path("."), exists=True, file_okay=False, resolve_path=True)):
    """Compile a repository and generate the Markdown report and graph viewer."""
    sync(path)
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
    console.print(f'[cyan]Query[/cyan]    {command} query "implement feature and verify test" --budget 800')

@app.command("import-skills")
@cli_errors
def import_skills(folder_path: Path = typer.Argument(..., exists=True, file_okay=False, resolve_path=True)):
    """Compile an external Agent Skills pack, including local Markdown references."""
    root, store = use_project()
    docs = collect_documents(folder_path, external=True)
    count = sum(doc.kind == "skill" for doc in docs)
    if not count:
        raise db.SoulError(f"No SKILL.md files found in {folder_path}.")
    with db.open_db(store) as connection:
        compile_documents(connection, f"import:{folder_path.name}", docs)
        reports = render_reports(connection)
        connection.commit()
        write_reports(root, reports)
    console.print(f"Compiled {count} skills from {folder_path.name}", markup=False)

@app.command()
@cli_errors
def query(
    intent: str,
    budget: int = typer.Option(800, "--budget", min=1),
    target: str = typer.Option("", "--target", help="Project-relative target file or directory."),
):
    """Print a token-budgeted task context."""
    _, store = use_project()
    with db.open_db(store) as connection:
        context = task_context(connection, intent, target, budget)
    typer.echo(context)
    errors.print(f"{tokens(context)}/{budget} tokens (cl100k_base)", markup=False)

def node_name(data):
    return data.get("name") or data.get("role") or data.get("path") or data.get("id") or "?"

@app.command("path")
@cli_errors
def show_path(node_a: str, node_b: str):
    """Show the shortest undirected path between two indexed targets."""
    _, store = use_project()
    with db.open_db(store) as connection:
        result = db.shortest_path(connection, node_a, node_b)
    if not result:
        console.print(f"No path between {node_a} and {node_b}.", markup=False)
        return
    names = [f"{label}({node_name(node)})" for label, node in zip(result["labels"], result["nodes"])]
    console.print(names[0] + "".join(f" -[{edge}]- {node}"
                                    for edge, node in zip(result["edges"], names[1:])), markup=False)

@app.command()
@cli_errors
def explain(target: str):
    """Inspect a file or symbol, its neighbors, scoped rules, and prior findings."""
    _, store = use_project()
    with db.open_db(store) as connection:
        result = db.explain_target(connection, target)
    print_json(result)

def update_graph(operation, *args, **kwargs):
    root, store = use_project()
    with db.open_db(store) as connection:
        result = operation(connection, *args, **kwargs)
        reports = render_reports(connection)
        connection.commit()
        write_reports(root, reports)
    return result


@rule_app.command("add")
@cli_errors
def rule_add(text: str, scope: str = typer.Option("global", "--scope")):
    """Add a global or directory-scoped rule."""
    rule_id = update_graph(db.add_rule, text, scope)
    console.print(f"Added {rule_id}", markup=False)


@rule_app.command("list")
@cli_errors
def rule_list(include_retired: bool = typer.Option(False, "--all", help="Include retired rules.")):
    """Show rule IDs, scopes, and current revisions."""
    _, store = use_project()
    with db.open_db(store) as connection:
        print_json(management.list_rules(connection, include_retired=include_retired))


@rule_app.command("edit")
@cli_errors
def rule_edit(
    rule_id: str,
    text: str | None = typer.Argument(None, help="Replacement text. Omit to change only the scope."),
    scope: str | None = typer.Option(None, "--scope", help="New global or project-relative directory scope."),
):
    """Revise a rule added to the graph and retain the prior revision."""
    print_json(update_graph(management.edit_rule, rule_id, text=text, scope=scope))


@rule_app.command("history")
@cli_errors
def rule_history(rule_id: str):
    """Show the current rule and its previous revisions."""
    _, store = use_project()
    with db.open_db(store) as connection:
        print_json(management.rule_history(connection, rule_id))


@rule_app.command("retire")
@cli_errors
def rule_retire(rule_id: str):
    """Remove a graph-owned rule from future task context."""
    print_json(update_graph(management.retire_rule, rule_id))


@persona_app.command("list")
@cli_errors
def persona_list():
    """Show the available personas and their configuration."""
    _, store = use_project()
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
    print_json(update_graph(management.add_persona, role, lens, allowed_tools=tools, rule_ids=rule_ids))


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
    print_json(update_graph(management.edit_persona, role, lens=lens,
                            allowed_tools=[] if clear_tools else tools or None,
                            rule_ids=[] if clear_rules else rule_ids or None))


@app.command()
@cli_errors
def stats():
    """Show the graph inventory and exact Markdown versus context token counts."""
    _, store = use_project()
    with db.open_db(store) as connection:
        data = metrics(connection)
    summary = Table(title="Soul graph", title_justify="left", header_style="bold cyan")
    summary.add_column("Metric")
    summary.add_column("Count", justify="right")
    for key, label in (("nodes", "Nodes"), ("edges", "Relationships")):
        summary.add_row(label, f"{sum(data[key].values()):,}")
    summary.add_row("Raw Markdown tokens", f"{data['raw']:,}")
    summary.add_row("Pinned anchor tokens", f"{data['anchors']:,}")
    summary.add_row("Example query tokens", f"{data['context']:,}")
    if data["reduction"] is not None:
        summary.add_row("Token reduction", f"{data['raw'] - data['context']:+,} ({data['reduction']:+.2f}%)")
    console.print(summary)
    console.print(f'Example intent: "{REPORT_INTENT}" (cl100k_base)', style="dim")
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
