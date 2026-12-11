"""Regression checks for bounded handoffs and reusable scoped evidence."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastmcp import Client

from soul.db import (DB_PATH, SoulError, add_rule, dispatch, findings, open_db, record_decision, record_finding, rows)
from soul.parser import sync_project
from soul.report import render_reports
from soul.retrieval import excerpt, task_context, tokens
from soul.server import create_server

class TokenEfficiencyTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.store = self.root / DB_PATH
        with open_db(self.store, create=True) as connection:
            sync_project(connection, self.root)

    def test_handoff_bounds_large_history_and_keeps_full_guidance(self):
        with open_db(self.store) as connection:
            original = dispatch(connection, "Coder", "Review checkout", "src/checkout.py")
            for index in range(30):
                record_finding(connection, original["subtask_id"], "src/checkout.py",
                               f"Observation {index}: " + "verified checkout detail 雪 " * 100)
            record_decision(connection, original["subtask_id"],
                            "Use the checkout adapter.", "A separate implementation.")
            handoff = dispatch(connection, "Coder", "Implement checkout", "src/checkout.py", 1000)
            serialized = json.dumps(handoff, ensure_ascii=False)
            self.assertLessEqual(tokens(serialized), 1000)
            self.assertEqual(handoff["rules"], original["rules"])
            self.assertEqual(handoff["lens"], original["lens"])
            self.assertEqual(handoff["allowed_tools"], original["allowed_tools"])
            self.assertGreater(len(handoff["findings"]), 0)
            self.assertLessEqual(len(handoff["findings"]), 3)
            self.assertLessEqual(len(handoff["decisions"]), 2)
            self.assertTrue(all(tokens(item["summary"]) <= 80 for item in handoff["findings"]))
            self.assertIn("[excerpt]", serialized)

    def test_insufficient_budget_does_not_create_subtask_or_drop_guidance(self):
        with open_db(self.store) as connection:
            rule_text = "Keep this mandatory project rule. " * 100
            add_rule(connection, rule_text, "src")
            lens = "Preserve this complete persona guidance. " * 100
            rows(connection, "MATCH (p:Persona {role:'Coder'}) SET p.lens=$lens", lens=lens)
            before = rows(connection, "MATCH (s:SubTask) RETURN count(s) AS count")[0]["count"]
            for budget in (-1, 0, 1, 500):
                with self.subTest(budget=budget), self.assertRaises(SoulError):
                    dispatch(connection, "Coder", "Review", "src/app.py", budget)
            after = rows(connection, "MATCH (s:SubTask) RETURN count(s) AS count")[0]["count"]
            self.assertEqual(before, after)
            handoff = dispatch(connection, "Coder", "Review", "src/app.py", 3000)
            self.assertEqual(handoff["lens"], lens)
            self.assertIn(rule_text.strip(), [item["text"] for item in handoff["rules"]])
            self.assertLessEqual(tokens(json.dumps(handoff, ensure_ascii=False)), 3000)

    def test_duplicate_history_does_not_hide_older_unique_findings(self):
        with open_db(self.store) as connection:
            task = dispatch(connection, "Coder", "Review checkout", "src/checkout.py")
            record_finding(connection, task["subtask_id"], "src/checkout.py", "Older unique contract evidence.")
            for _ in range(35):
                record_finding(connection, task["subtask_id"], "src/checkout.py", "Repeated latest evidence.")
            context = task_context(connection, "review checkout", "src/checkout.py", 1000)
            self.assertIn("Older unique contract evidence.", context)
            self.assertEqual(context.count("Repeated latest evidence."), 1)
            handoff = dispatch(connection, "Reviewer", "Review checkout", "src/checkout.py")
            self.assertEqual(len(handoff["findings"]), 2)

    def test_ancestor_findings_apply_without_sibling_or_prefix_leakage(self):
        with open_db(self.store) as connection:
            task = dispatch(connection, "Coder", "Review", "src/payments/checkout.py")
            for target, summary in (("src/payments", "Parent payment convention."),
                                    ("src/payments/checkout.py", "Exact checkout evidence."),
                                    ("src/payments/refunds.py", "Sibling-only evidence."),
                                    ("src/payment", "Partial-prefix evidence.")):
                record_finding(connection, task["subtask_id"], target, summary)
            context = task_context(connection, "review checkout", "src/payments/checkout.py", 1000)
            self.assertIn("Parent payment convention.", context)
            self.assertIn("Exact checkout evidence.", context)
            self.assertNotIn("Sibling-only evidence.", context)
            self.assertNotIn("Partial-prefix evidence.", context)
            self.assertLess(context.index("Exact checkout evidence."), context.index("Parent payment convention."))
            directory = findings(connection, ["src/payments"])
            self.assertTrue(any(item["summary"] == "Sibling-only evidence." for item in directory))

    def test_decisions_are_scoped_deduplicated_and_budgeted(self):
        with open_db(self.store) as connection:
            parent = dispatch(connection, "Coder", "Choose adapter", "src/payments")
            for _ in range(4):
                record_decision(connection, parent["subtask_id"], "DECISION_MARKER keep the adapter.",
                                "A new adapter with duplicated behavior.")
            sibling = dispatch(connection, "Coder", "Choose refund strategy", "src/payments/refunds.py")
            record_decision(connection, sibling["subtask_id"], "SIBLING_DECISION", "Other refund strategy")
            context = task_context(connection, "review checkout", "src/payments/checkout.py", 1000)
            self.assertEqual(context.count("DECISION_MARKER"), 1)
            self.assertIn("Alternatives: A new adapter", context)
            self.assertNotIn("SIBLING_DECISION", context)
            handoff = dispatch(connection, "Reviewer", "Review checkout", "src/payments/checkout.py")
            self.assertEqual(len(handoff["decisions"]), 1)
            self.assertIn("DECISION_MARKER", handoff["decisions"][0]["rationale"])
            self.assertLessEqual(tokens(context), 1000)
            self.assertLessEqual(tokens(json.dumps(handoff, ensure_ascii=False)), 1000)

    def test_report_distinguishes_payload_difference_from_session_savings(self):
        with open_db(self.store) as connection:
            rows(connection, "CREATE (:Source {id:'fixture', namespace:'docs', path:'guide.md', raw:$text})",
                 text="A long project guide. " * 200)
            markdown, _ = render_reports(connection, intent="review checkout")
            self.assertIn("Corpus minus query context:", markdown)
            self.assertIn("not measured session-token savings", markdown)
            self.assertNotIn("tokens saved", markdown)

    def test_mcp_dispatch_exposes_and_enforces_the_json_budget(self):
        async def scenario():
            async with Client(create_server(self.store)) as client:
                result = await client.call_tool("dispatch_subtask", {
                    "role": "Coder", "goal": "Review", "target_path": "src/app.py", "token_budget": 600,
                })
                self.assertFalse(result.is_error)
                self.assertLessEqual(tokens(result.content[0].text), 600)
                self.assertIn("subtask_id", json.loads(result.content[0].text))
        asyncio.run(scenario())

    def test_unicode_excerpts_stay_within_their_payload_limit(self):
        for text in ("雪と海 🌊 " * 200, "checkout details " * 200):
            result = excerpt(text, 80)
            self.assertLessEqual(tokens(result), 80)
            self.assertNotIn("\ufffd", result)
