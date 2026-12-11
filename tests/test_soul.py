"""Regression tests for graph compilation, installation, and stdio coordination."""

import asyncio
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import tomllib
import unittest
from unittest.mock import patch

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from soul.db import DB_PATH, SoulError, dispatch, open_db, rows
from soul.defaults import PREVIOUS_REPOSITORY_BOUNDARIES
from soul.installer import Platform, configure
from soul.parser import collect_documents, compile_documents, sync_project
from soul.retrieval import task_context, tokens

class SoulTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.cleanup_directory)
        self.root = Path(self.directory.name)
        self.store = self.root / DB_PATH

    def cleanup_directory(self):
        # A detached Windows worker can still be releasing its inherited log
        # handle immediately after the graph transaction becomes visible.
        deadline = time.monotonic() + 5
        while True:
            try:
                self.directory.cleanup()
                return
            except PermissionError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(.1)

    def put(self, path, text):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        return file

    def init(self):
        with open_db(self.store, create=True) as connection:
            sync_project(connection, self.root)

    def test_auto_discover_cross_references_and_scoped_rules(self):
        self.put("pyproject.toml", "[project]\ndependencies=['fastapi']\n")
        self.put("service/AGENTS.md", "# Service\n- Service-only rule.\n")
        self.put("service/app.py", "def endpoint():\n    return 1\n")
        reference = self.put(".agents/skills/route-audit/references/SAFETY.md", "# Change gate\nPreserve the API shape.\n")
        self.put(".agents/skills/route-audit/SKILL.md", """---
name: route-audit
description: Audit a route
tech: [fastapi]
---
## Procedure
1. Run verification using [the gate](references/SAFETY.md#change-gate).
   ```sh
   python -m unittest
   ```
2. Record the result.
""")
        self.put(".codex/skills/route-audit-rust/SKILL.md", """---
name: route-audit-rust
description: Audit a route
tech: [rust]
---
1. Inspect the Rust router.
""")
        self.init()
        with open_db(self.store) as connection:
            refs = rows(connection, """
                MATCH (s:Step)-[:ENFORCES]->(r:SoulRule {scope:'@reference'})
                RETURN s.instruction AS step, r.text AS rule
            """)
            self.assertEqual(len(refs), 1)
            self.assertIn("python -m unittest", refs[0]["step"])
            context = task_context(connection, "route audit", "service/app.py", 450)
            self.assertLessEqual(tokens(context), 450)
            self.assertIn("Service-only rule.", context)
            self.assertIn("Preserve the API shape.", context)
            self.assertNotIn("route-audit-rust", context)
            self.assertNotIn("Service-only rule.", task_context(connection, "audit", "common.py"))
            with self.assertRaises(SoulError):
                task_context(connection, "audit", token_budget=10)

        reference.write_text("# Change gate\nConfirm the generated schema.\n", encoding="utf-8")
        self.init()
        with open_db(self.store) as connection:
            context = task_context(connection, "route audit", "service/app.py")
            self.assertIn("Confirm the generated schema.", context)
            self.assertNotIn("Preserve the API shape.", context)
        self.assertTrue((self.root / ".soul/config.json").is_file())

    def test_stack_neutral_defaults_and_optional_stack_matching(self):
        self.put(".agents/skills/go-build/SKILL.md", """---
name: go-build
description: implement feature
tech: [Go]
---
1. Run the repository's Go checks.
""")
        self.init()
        with open_db(self.store) as connection:
            context = task_context(connection, "implement feature")
            self.assertIn("## feature-build", context)
            self.assertNotIn("## go-build", context)
            rows(connection, """
                MATCH (r:SoulRule {id:'repository-boundaries'})
                SET r.text=$previous
            """, previous=PREVIOUS_REPOSITORY_BOUNDARIES)

        self.put("go.mod", "module example.invalid/project\n")
        self.init()
        with open_db(self.store) as connection:
            labels = rows(connection, """
                MATCH (:Project)-[:USES_TECH]->(t:TechStack)
                RETURN t.name AS name
            """)
            self.assertEqual(labels, [{"name": "go"}])
            context = task_context(connection, "implement feature")
            self.assertIn("## go-build", context)
            self.assertIn("## feature-build", context)
            self.assertIn("established tools, build and verification workflows", context)
            self.assertNotIn(PREVIOUS_REPOSITORY_BOUNDARIES, context)

    def test_document_context_is_compact_and_ignores_generic_words(self):
        self.put("docs/prd/payments.md", "# Payments PRD\n## Refunds\n" +
                 "Refund invoices through the billing provider. " * 300)
        self.init()
        with open_db(self.store) as connection:
            generic = task_context(connection, "implement a feature in the project", token_budget=1000)
            self.assertNotIn("Relevant project documents", generic)
            context = task_context(connection, "fix refund invoices", token_budget=1000)
            self.assertIn("## bug-fix", context)
            self.assertIn("docs/prd/payments.md", context)
            self.assertIn("[excerpt]", context)
            self.assertLess(tokens(context), 600)

    def test_docs_prd_sections_are_retrieved_with_findings(self):
        self.put("docs/prd/checkout.md", """# Checkout PRD

## Goal
Let a signed-in customer save an address and reuse it on later purchases.

## Acceptance criteria
- Validate postal codes before saving.
- Show a clear error when the address service is unavailable.
""")
        self.put("docs/architecture.md", "# Architecture\nUse the existing application service layer.\n")
        self.init()
        intent = "implement saved customer address checkout acceptance criteria"
        with open_db(self.store) as connection:
            document = rows(connection, """
                MATCH (d:Document {path:'docs/prd/checkout.md'})
                RETURN d.kind AS kind
            """)
            self.assertEqual(document, [{"kind": "prd"}])
            context = task_context(connection, intent, token_budget=700)
            self.assertIn("Relevant project documents", context)
            self.assertIn("docs/prd/checkout.md#Acceptance criteria", context)
            self.assertIn("Validate postal codes", context)
            task = dispatch(connection, "Coder", "Implement checkout address requirements.",
                            "docs/prd/checkout.md")
            from soul.db import record_finding
            record_finding(connection, task["subtask_id"], "docs/prd/checkout.md",
                           "Postal code validation belongs before address persistence.")
            next_context = task_context(connection, intent, token_budget=700)
            self.assertIn("Postal code validation belongs before address persistence.", next_context)

    def test_installer_merges_all_platforms_idempotently(self):
        self.put("AGENTS.md", "# Team policy\n- Keep the original policy.\n")
        self.put(".agents/mcp.json", json.dumps({"other": True, "mcpServers": {
            "other": {"command": "keep"},
            "soul": {"command": "soul-mcp", "args": ["--db", ".soul/graph.rl"]},
        }}))
        self.put(".codex/config.toml", """# existing setting
model = "keep"
[mcp_servers.other]
command = "keep"
[mcp_servers.soul]
command = "soul-mcp"
args = ["--db", ".soul/graph.rl"]
startup_timeout_sec = 20
""")
        self.assertEqual(configure(self.root, Platform.all), ("agents", "claude", "gemini", "cursor", "codex"))
        configure(self.root, Platform.all)
        agents = (self.root / "AGENTS.md").read_text()
        self.assertEqual(agents.count("<!-- soul:begin -->"), 1)
        self.assertIn("Keep the original policy", agents)
        for path in (".agents/mcp.json", ".mcp.json", ".gemini/settings.json", ".cursor/mcp.json"):
            config = json.loads((self.root / path).read_text())
            server = config["mcpServers"]["soul"]
            self.assertTrue(Path(server["command"]).is_absolute())
            self.assertTrue(Path(server["command"]).is_file())
            self.assertEqual(server["args"][-2:], ["--db", (self.root.resolve() / DB_PATH).as_posix()])
        config_text = (self.root / ".codex/config.toml").read_text()
        self.assertIn("# existing setting", config_text)
        codex_entries = tomllib.loads(config_text)["mcp_servers"]
        self.assertEqual(codex_entries["other"]["command"], "keep")
        codex_soul = codex_entries["soul"]
        self.assertTrue(Path(codex_soul["command"]).is_absolute())
        self.assertTrue(Path(codex_soul["command"]).is_file())
        self.assertEqual(codex_soul["args"][-2:], ["--db", (self.root.resolve() / DB_PATH).as_posix()])
        self.assertEqual(Path(codex_soul["cwd"]), self.root.resolve())
        self.assertEqual(codex_soul["startup_timeout_sec"], 20)
        expected_launcher = Path(sys.executable).with_name("soul-mcp.exe" if sys.platform == "win32" else "soul-mcp")
        if expected_launcher.is_file():
            self.assertEqual(Path(codex_soul["command"]), expected_launcher.absolute())
        self.assertEqual(json.loads((self.root / ".agents/mcp.json").read_text())["mcpServers"]["other"],
                         {"command": "keep"})
        home = self.root / "simulated-home"
        for platform in ("agents", "claude", "gemini", "cursor", "codex"):
            (home / f".{platform}").mkdir(parents=True)
        with patch.dict("os.environ", {"CODEX_HOME": ""}):
            self.assertEqual(configure(home, Platform.auto, user=True),
                             ["agents", "claude", "gemini", "cursor", "codex"])
        user_config = json.loads((home / ".claude.json").read_text())["mcpServers"]["soul"]
        self.assertEqual(user_config["args"][-2:], ["--db", ".soul/graph.rl"])
        user_codex = tomllib.loads((home / ".codex/config.toml").read_text())["mcp_servers"]["soul"]
        self.assertNotIn("cwd", user_codex)

    def test_fastmcp_stdio_concurrent_failure_counts(self):
        self.put(".agents/skills/first-task/SKILL.md", """---
name: first-task
description: first retrieval smoke test
---
1. Use automatically discovered skill context.
""")

        async def scenario():
            def client():
                transport = StdioTransport(
                    command=sys.executable, args=["-m", "soul.server", "--db", str(self.store)]
                )
                return Client(transport, timeout=30)

            async with client() as one, client() as two:
                names = {tool.name for tool in await one.list_tools()}
                self.assertEqual(names, {"get_task_context", "dispatch_subtask", "record_finding",
                                         "log_failed_attempt", "record_decision", "list_personas",
                                         "add_persona", "edit_persona", "list_rules", "add_rule",
                                         "edit_rule", "retire_rule", "rule_history", "complete_task"})
                self.assertIn("minimal-diffs", (await one.read_resource("soul://anchors"))[0].text)
                first_context = await one.call_tool("get_task_context", {
                    "intent": "first retrieval smoke test", "token_budget": 800,
                })
                self.assertIn("automatically discovered skill context", first_context.content[0].text)
                self.assertIn("Soul graph status", (await one.get_prompt("soul")).messages[0].content.text)
                prompt = await one.get_prompt("soul", {"task": "Fix the example"})
                self.assertIn("get_task_context", prompt.messages[0].content.text)
                dispatch = await one.call_tool("dispatch_subtask", {
                    "role": "Explorer", "goal": "Find a route", "target_path": "app.py",
                })
                subtask = json.loads(dispatch.content[0].text)["subtask_id"]
                await one.call_tool("record_finding", {
                    "subtask_id": subtask, "target_path": "app.py", "summary": "Found the handler.",
                })
                await two.call_tool("record_decision", {
                    "subtask_id": subtask, "rationale": "Use the existing router", "alternatives": "New router",
                })
                args = {"subtask_id": subtask, "action_sig": "example:test", "error_msg": "Test failed"}
                results = await asyncio.gather(one.call_tool("log_failed_attempt", args),
                                               two.call_tool("log_failed_attempt", args))
                decoded = sorted((json.loads(result.content[0].text) for result in results),
                                 key=lambda result: result["hit_count"])
                self.assertEqual([result["hit_count"] for result in decoded], [1, 2])
                self.assertIn("CIRCUIT BREAKER", decoded[1]["warning"])
                context = await two.call_tool("get_task_context", {"intent": "test", "target_path": "app.py"})
                self.assertIn("Found the handler.", context.content[0].text)

                async def tool(client, name, arguments=None):
                    result = await client.call_tool(name, arguments or {})
                    return json.loads(result.content[0].text)

                rule = await tool(one, "add_rule", {"text": "Check keyboard navigation.", "scope": "ui"})
                created = await tool(one, "add_persona", {
                    "role": "Accessibility Reviewer", "lens": "Check focus.",
                    "allowed_tools": ["read"], "rule_ids": [rule["id"]],
                })
                self.assertEqual(created["revision"], 1)
                original = await tool(two, "dispatch_subtask", {
                    "role": "accessibility reviewer", "goal": "Review UI", "target_path": "ui/app.py",
                })
                revised = await tool(two, "edit_rule", {
                    "rule_id": rule["id"], "text": "Verify focus order.", "scope": "frontend",
                })
                self.assertEqual(revised["revision"], 2)
                edited = await tool(one, "edit_persona", {
                    "role": "Accessibility Reviewer", "lens": "Check keyboard focus order.",
                    "allowed_tools": [],
                })
                self.assertEqual(edited["revision"], 2)
                edited_dispatch = await tool(two, "dispatch_subtask", {
                    "role": "Accessibility Reviewer", "goal": "Review UI", "target_path": "frontend/app.py",
                })
                self.assertEqual(edited_dispatch["lens"], edited["lens"])
                self.assertEqual(edited_dispatch["allowed_tools"], [])
                self.assertIn(revised["text"], [r["text"] for r in edited_dispatch["rules"]])
                history = await tool(two, "rule_history", {"rule_id": rule["id"]})
                self.assertEqual(history["previous"][0]["text"], rule["text"])
                self.assertEqual(history["previous"][0]["scope"], "ui")
                with open_db(self.store) as connection:
                    snapshot = rows(connection, """
                        MATCH (s:SubTask {id:$id})
                        RETURN s.persona_lens AS lens, s.persona_revision AS revision,
                               s.rules_snapshot AS rules
                    """, id=original["subtask_id"])[0]
                    self.assertEqual(snapshot["lens"], created["lens"])
                    self.assertEqual(snapshot["revision"], 1)
                    self.assertIn(rule["text"], [r["text"] for r in json.loads(snapshot["rules"])])
                await tool(one, "retire_rule", {"rule_id": rule["id"]})
                self.assertNotIn(rule["id"], [r["id"] for r in await tool(two, "list_rules")])
                after_retirement = await tool(two, "dispatch_subtask", {
                    "role": "Accessibility Reviewer", "goal": "Review UI", "target_path": "frontend/app.py",
                })
                self.assertNotIn(rule["id"], [r["id"] for r in after_retirement["rules"]])


        asyncio.run(scenario())
        with open_db(self.store) as connection:
            self.assertEqual(rows(connection, "MATCH (:Decision) RETURN count(*) AS count")[0]["count"], 1)

    def test_management_commands_persist_across_init(self):
        self.put("ui/AGENTS.md", "- Preserve the component interface.\n")
        self.init()

        def command(*args, check=True):
            return subprocess.run([sys.executable, "-m", "soul.cli", *args], cwd=self.root,
                                  capture_output=True, text=True, check=check)

        command("persona", "edit", "Reviewer", "--lens", "Review accessibility.",
                "--tool", "read", "--tool", "test")
        command("persona", "add", "Docs Reviewer", "Check examples.", "--tool", "read")
        rule_output = command("rule", "add", "Check contrast.", "--scope", "ui").stdout
        rule_id = rule_output.split()[-1]
        rule = json.loads(command("rule", "edit", rule_id, "Verify contrast.", "--scope", "frontend").stdout)
        self.assertEqual(rule["revision"], 2)
        self.assertEqual(rule["scope"], "frontend")
        self.assertEqual(command("rule", "edit", "minimal-diffs", "Change anchor", check=False).returncode, 1)
        compiled = next(r for r in json.loads(command("rule", "list").stdout) if r["source"])
        self.assertIn("Edit its source", command("rule", "edit", compiled["id"], "Change policy",
                                               check=False).stderr)
        self.init()
        with open_db(self.store) as connection:
            reviewer = dispatch(connection, "reviewer", "Review", "frontend/app.py")
            self.assertEqual(reviewer["lens"], "Review accessibility.")
            self.assertEqual(reviewer["allowed_tools"], ["read", "test"])
            self.assertEqual(dispatch(connection, "docs reviewer", "Review", "")["lens"], "Check examples.")
            self.assertIn("Verify contrast.", task_context(connection, "review", "frontend/app.py"))
            self.assertNotIn("Verify contrast.", task_context(connection, "review", "ui/app.py"))
        history = json.loads(command("rule", "history", rule_id).stdout)
        self.assertEqual(history["previous"][0]["text"], "Check contrast.")
        command("persona", "edit", "docs reviewer", "--clear-tools")
        personas = json.loads(command("persona", "list").stdout)
        self.assertEqual(next(p["allowed_tools"] for p in personas if p["role"] == "Docs Reviewer"), [])
        config_path = self.root / ".soul/config.json"
        project_config = json.loads(config_path.read_text(encoding="utf-8"))
        next(p for p in project_config["personas"] if p["role"] == "Docs Reviewer")["lens"] = "Review examples and links."
        config_path.write_text(json.dumps(project_config, indent=2) + "\n", encoding="utf-8")
        personas = json.loads(command("persona", "list").stdout)
        self.assertEqual(next(p["lens"] for p in personas if p["role"] == "Docs Reviewer"),
                         "Review examples and links.")

    @unittest.skipUnless(shutil.which("git"), "Git is required for the hook test")
    def test_post_commit_hook_updates_changed_file_and_preserves_existing_hook(self):
        def run(*args):
            return subprocess.run(args, cwd=self.root, capture_output=True, text=True, check=True)
        run("git", "init", "-q")
        self.put(".gitignore", ".soul/\nexisting-hook-ran\n")
        self.put("app.py", "def before():\n    pass\n")
        run("git", "add", ".")
        who = ("git", "-c", "user.name=Soul Test", "-c", "user.email=soul@example.invalid")
        run(*who, "commit", "-qm", "Initial")
        self.init()
        self.put(".git/hooks/post-commit", "#!/bin/sh\nprintf yes > existing-hook-ran\n")
        run(sys.executable, "-m", "soul.cli", "hook", "install")
        run(sys.executable, "-m", "soul.cli", "hook", "install")
        hook = (self.root / ".git/hooks/post-commit").read_text()
        self.assertEqual(hook.count("# soul:begin"), 1)
        self.put("app.py", "def after():\n    pass\n")
        run("git", "add", "app.py")
        run(*who, "commit", "-qm", "Rename the symbol")
        self.assertTrue((self.root / "existing-hook-ran").exists())
        deadline = time.monotonic() + 20
        seen = []
        while time.monotonic() < deadline:
            with open_db(self.store) as connection:
                seen = rows(connection, "MATCH (s:Symbol) RETURN s.name AS name")
            if seen == [{"name": "after"}]:
                break
            time.sleep(.1)
        log = self.root / ".soul/hook.log"
        self.assertEqual(seen, [{"name": "after"}], log.read_text() if log.exists() else "")


if __name__ == "__main__":
    unittest.main()
