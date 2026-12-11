"""Persona guidance is available to solo tasks through the CLI and MCP."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from typer.testing import CliRunner

from soul.cli import app
from soul.db import DB_PATH, SoulError, add_rule, open_db, rows
from soul.installer import installed_server
from soul.parser import sync_project
from soul.retrieval import task_context, tokens


class PersonaContextTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.store = self.root / DB_PATH
        with open_db(self.store, create=True) as connection:
            sync_project(connection, self.root)

    def test_solo_context_contains_full_persona_and_required_rules(self):
        with open_db(self.store) as connection:
            rule = add_rule(connection, "PERSONA_RULE verify keyboard navigation.", "review-only")
            rows(connection, """
                MATCH (p:Persona {role:'Reviewer'}), (r:SoulRule {id:$id})
                SET p.lens='FULL_LENS check accessibility.', p.allowed_tools=$tools, p.revision=7
                CREATE (p)-[:REQUIRES_RULE]->(r)
            """, id=rule, tools=["read", "test"])
            plain = task_context(connection, "review checkout", "src/checkout.py", 1000)
            selected = task_context(connection, "review checkout", "src/checkout.py", 1000, " reviewer ")
            self.assertNotIn("PERSONA_RULE", plain)
            self.assertNotIn("## Soul persona", plain)
            self.assertIn("Role: Reviewer (revision 7)", selected)
            self.assertIn("Lens: FULL_LENS check accessibility.", selected)
            self.assertIn("Tool guidance: read, test", selected)
            self.assertIn("PERSONA_RULE verify keyboard navigation.", selected)
            self.assertLessEqual(tokens(selected), 1000)
            self.assertEqual(rows(connection, "MATCH (s:SubTask) RETURN count(s) AS count")[0]["count"], 0)
            self.assertEqual(plain, task_context(connection, "review checkout", "src/checkout.py", 1000, None))

    def test_mandatory_persona_guidance_is_never_truncated(self):
        with open_db(self.store) as connection:
            lens = "Keep complete persona guidance. " * 150
            rows(connection, "MATCH (p:Persona {role:'Reviewer'}) SET p.lens=$lens", lens=lens)
            with self.assertRaisesRegex(SoulError, "Persona guidance and applicable rules require"):
                task_context(connection, "review", "src/app.py", 500, "Reviewer")
            context = task_context(connection, "review", "src/app.py", 2000, "Reviewer")
            self.assertIn(lens, context)
            self.assertLessEqual(tokens(context), 2000)

    def test_unknown_and_inactive_roles_fail_explicitly(self):
        with open_db(self.store) as connection:
            rows(connection, "MATCH (p:Persona {role:'Reviewer'}) SET p.active=false")
            for role in ("Missing", "Reviewer", ""):
                with self.subTest(role=role), self.assertRaisesRegex(SoulError, "Unknown persona"):
                    task_context(connection, "review", role=role)

    def test_cli_role_option_returns_persona_context(self):
        with patch("soul.cli.use_project", return_value=(self.root, self.store)):
            result = CliRunner().invoke(app, ["query", "review checkout", "--role", "Reviewer",
                                             "--target", "src/checkout.py", "--budget", "1000"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Role: Reviewer", result.stdout)
        self.assertIn("Evaluate correctness", result.stdout)
        self.assertLessEqual(tokens(result.stdout.rstrip("\n")), 1000)

    def test_fresh_installed_mcp_exposes_role_and_handoff_budget(self):
        async def scenario():
            server = installed_server(self.store)
            transport = StdioTransport(command=server["command"], args=server["args"])
            async with Client(transport, timeout=30) as client:
                tools = {tool.name: tool for tool in await client.list_tools()}
                self.assertIn("role", tools["get_task_context"].input_schema["properties"])
                self.assertIn("token_budget", tools["dispatch_subtask"].input_schema["properties"])
                result = await client.call_tool("get_task_context", {
                    "intent": "review checkout", "target_path": "src/checkout.py",
                    "token_budget": 1000, "role": "Reviewer",
                })
                self.assertFalse(result.is_error)
                self.assertIn("Role: Reviewer", result.content[0].text)
                self.assertLessEqual(tokens(result.content[0].text), 1000)
        asyncio.run(scenario())
