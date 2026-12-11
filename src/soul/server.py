"""Soul's local FastMCP stdio server."""

import argparse
import json
from pathlib import Path

from fastmcp import FastMCP

from . import db, management
from .retrieval import anchors, task_context, tokens
from .synchronization import ProjectSynchronizer, complete_task as complete_project_task

def management_response(record):
    """Keep management replies compact; history has its own retrieval tool."""
    return json.dumps({key: value for key, value in record.items() if key != "history"},
                      ensure_ascii=False)


def create_server(db_path):
    db_path = Path(db_path).resolve()
    if db_path.name != "graph.rl" or db_path.parent.name != ".soul":
        raise db.SoulError("Use the project's .soul/graph.rl path for --db.")
    root = db_path.parent.parent
    synchronizer = ProjectSynchronizer(root)
    ensure_synced = synchronizer.ensure_synced
    server = FastMCP(
        "Soul",
        instructions="Call get_task_context before working in the repository. "
                     "Use the shared graph to record subagent evidence and avoid repeating failed actions. "
                     "Call complete_task after final evidence and verification to refresh the report and viewer. "
                     "Change personas or rules only when the user requests that change.",
    )

    @server.resource("soul://anchors")
    def pinned_rules() -> str:
        """Load the compact, immutable starter rules."""
        ensure_synced()
        with db.open_db(db_path) as connection:
            return anchors(connection)

    @server.prompt()
    def soul(task: str = "status") -> str:
        """Inspect Soul or start a graph-routed task."""
        ensure_synced()
        if task.strip().lower() == "status":
            with db.open_db(db_path) as connection:
                status = db.rows(connection, """
                    MATCH (p:Project {id:'project'})
                    OPTIONAL MATCH (p)-[:USES_TECH]->(t:TechStack)
                    RETURN p.name AS project, collect(t.name) AS stack
                """)
                context = anchors(connection)
                counts = db.rows(connection, """
                    MATCH (n) RETURN labels(n)[0] AS label, count(n) AS count ORDER BY label
                """)
            return (f"Soul graph status\n{json.dumps(status + counts)}\n"
                    f"\nPinned rules ({tokens(context)} tokens)\n{context}")
        return (
            "Call get_task_context with the following task as intent. Supply the project-relative "
            "target path if known and a 1000-token budget. Include role when a persona is requested "
            "or clearly appropriate, including for solo tasks. Follow the returned rules and procedure. "
            "Reuse recorded findings, record evidence and decisions, and change strategy when the "
            "circuit breaker trips.\n\nTask:\n" + task
        )

    @server.tool()
    def get_task_context(intent: str, target_path: str = "", token_budget: int = 1000,
                         role: str | None = None) -> str:
        """Return rules, ordered procedures and evidence, optionally with full persona guidance, within a token budget."""
        ensure_synced()
        with db.open_db(db_path) as connection:
            return task_context(connection, intent, target_path, token_budget, role)

    @server.tool()
    def dispatch_subtask(role: str, goal: str, target_path: str = "", token_budget: int = 1000) -> str:
        """Create a subtask with full persona/rules and bounded findings/decisions within a JSON token budget."""
        ensure_synced()
        with db.open_db(db_path) as connection:
            return json.dumps(db.dispatch(connection, role, goal, target_path, token_budget), ensure_ascii=False)

    @server.tool()
    def record_finding(subtask_id: str, target_path: str, summary: str) -> str:
        """Persist verified evidence for future agents working on the same path."""
        ensure_synced(check_changes=False)
        with db.open_db(db_path) as connection:
            return json.dumps(db.record_finding(connection, subtask_id, target_path, summary))

    @server.tool()
    def log_failed_attempt(subtask_id: str, action_sig: str, error_msg: str) -> str:
        """Record a stable action signature and receive a circuit-breaker warning after two failures."""
        ensure_synced(check_changes=False)
        with db.open_db(db_path) as connection:
            return json.dumps(db.log_failed_attempt(connection, subtask_id, action_sig, error_msg))

    @server.tool()
    def record_decision(subtask_id: str, rationale: str, alternatives: str) -> str:
        """Persist a decision and its alternatives for auditability."""
        ensure_synced(check_changes=False)
        with db.open_db(db_path) as connection:
            return json.dumps(db.record_decision(connection, subtask_id, rationale, alternatives))

    @server.tool()
    def complete_task(subtask_id: str) -> str:
        """Mark a tracked task complete and refresh report/viewer once; the host remains responsible for verification."""
        return json.dumps(complete_project_task(root, subtask_id))

    @server.tool()
    def list_personas() -> str:
        """List personas, including their active lenses, tool guidance, and additional rule IDs."""
        ensure_synced()
        with db.open_db(db_path) as connection:
            return json.dumps(db.personas(connection), ensure_ascii=False)

    @server.tool()
    def add_persona(role: str, lens: str, allowed_tools: list[str] | None = None,
                    rule_ids: list[str] | None = None) -> str:
        """Create a project persona at the user's request."""
        from .project_config import add_persona as add_project_persona
        result = add_project_persona(root, role, lens, allowed_tools or [], rule_ids or [])
        return management_response(result)

    @server.tool()
    def edit_persona(role: str, lens: str | None = None, allowed_tools: list[str] | None = None,
                     rule_ids: list[str] | None = None) -> str:
        """Update a persona for new subtasks at the user's request. An empty list clears that field."""
        from .project_config import edit_persona as edit_project_persona
        result = edit_project_persona(root, role, lens=lens,
                                      allowed_tools=allowed_tools, rule_ids=rule_ids)
        return management_response(result)

    @server.tool()
    def list_rules(include_retired: bool = False) -> str:
        """List rules with their IDs, scopes, current revisions, and source ownership."""
        ensure_synced()
        with db.open_db(db_path) as connection:
            return json.dumps(management.list_rules(connection, include_retired), ensure_ascii=False)

    @server.tool()
    def add_rule(text: str, scope: str = "global") -> str:
        """Add a global or project-relative directory rule at the user's request."""
        from .project_config import add_rule as add_project_rule
        result = add_project_rule(root, text, scope)
        return management_response(result)

    @server.tool()
    def edit_rule(rule_id: str, text: str | None = None, scope: str | None = None) -> str:
        """Revise a graph-owned rule at the user's request. Keep prior text and scope in history."""
        from .project_config import edit_rule as edit_project_rule
        edit_project_rule(root, rule_id, text=text, scope=scope)
        with db.open_db(db_path) as connection:
            result = management.get_rule(connection, rule_id)
        return management_response(result)

    @server.tool()
    def rule_history(rule_id: str) -> str:
        """Show a rule's current state and its earlier revisions."""
        ensure_synced()
        with db.open_db(db_path) as connection:
            return json.dumps(management.rule_history(connection, rule_id), ensure_ascii=False)

    @server.tool()
    def retire_rule(rule_id: str) -> str:
        """Retire a graph-owned rule at the user's request while retaining its history."""
        from .project_config import retire_rule as retire_project_rule
        result = retire_project_rule(root, rule_id)
        return management_response(result)

    return server

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=db.DB_PATH, help="Path to the project's .soul/graph.rl store")
    args = parser.parse_args()
    path = args.db
    if path == db.DB_PATH:
        path = db.project_root() / path
    try:
        server = create_server(path)
    except db.SoulError as exc:
        parser.error(str(exc))
    server.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
