"""Graph reports describe live state; task metrics require an explicit query."""

from pathlib import Path
from base64 import b64decode
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from typer.testing import CliRunner

from soul.cli import app
from soul.db import DB_PATH, SoulError, add_rule, dispatch, open_db, record_decision, record_finding, rows, save_skill
from soul.report import metrics, render_html, render_reports, write_reports
from soul.resources import asset_root
from soul.retrieval import task_context, tokens
from soul.synchronization import sync_root


class ReportTests(unittest.TestCase):
    def test_viewer_uses_local_logo_and_embedded_font(self):
        html = render_html(([], []))
        font = re.search(r'data:font/ttf;base64,([A-Za-z0-9+/=]+)', html)
        self.assertIsNotNone(font)
        self.assertEqual(b64decode(font[1])[:4], b'\x00\x01\x00\x00')
        self.assertIn('src="soul-ghost.png"', html)
        self.assertNotIn('data:image/', html)
        write_reports(self.root, ("Report", html))
        self.assertEqual((self.root / '.soul/soul-ghost.png').read_bytes(),
                         asset_root().joinpath('soul-ghost.png').read_bytes())
        self.assertIn('Plus Jakarta Sans', html)
        self.assertIn('SIL OPEN FONT LICENSE', html)
        for placeholder in ('/* FONT_DATA */', '/* FONT_LICENSE */', '/* SOUL_LOGO */'):
            self.assertNotIn(placeholder, html)

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.store = self.root / DB_PATH
        sync_root(self.root, refresh_reports=False)

    def test_default_report_uses_graph_records_without_a_sample_query(self):
        with open_db(self.store) as connection:
            save_skill(connection, "fixture:refunds", "refund-audit", "refund", "fixture", "", [], [])
            task = dispatch(connection, "Reviewer", "Fix refunds | API\nvalidation", "src/refunds.py")
            record_finding(connection, task["subtask_id"], "src/refunds.py", "FINDING_MARKER refunds are validated.")
            record_decision(connection, task["subtask_id"], "DECISION_MARKER reuse refund validation.", "Duplicate validation.")
            rows(connection, "MATCH (s:SubTask {id:$id}) SET s.status='completed'", id=task["subtask_id"])
            with patch("soul.report.task_context") as retrieve, patch("soul.report.matching_skills") as match:
                data = metrics(connection)
                markdown, html = render_reports(connection)
                retrieve.assert_not_called()
                match.assert_not_called()
            self.assertIsNone(data["query"])
            self.assertIsNone(data["context"])
            self.assertIsNone(data["reduction"])
            self.assertIn("## Available skills", markdown)
            self.assertIn("**refund-audit**", markdown)
            self.assertIn("## Active personas", markdown)
            self.assertIn("| Reviewer |", markdown)
            self.assertIn(task["subtask_id"], markdown)
            self.assertIn("Fix refunds \\| API validation", markdown)
            self.assertIn("completed", markdown)
            self.assertIn("FINDING_MARKER", markdown)
            self.assertIn("DECISION_MARKER", markdown)
            self.assertIn("- Tracked tasks: 1", markdown)
            self.assertIn("- Findings: 1", markdown)
            self.assertIn("- Decisions: 1", markdown)
            self.assertNotIn("implement feature and verify test", markdown)
            self.assertNotIn("## Query context", markdown)
            self.assertIn(task["subtask_id"], html)
            self.assertIn("refund-audit", html)

    def test_empty_work_history_is_reported_honestly(self):
        with open_db(self.store) as connection:
            markdown, _ = render_reports(connection)
            self.assertIn("No tracked tasks have been recorded", markdown)
            self.assertIn("- Findings: 0", markdown)
            self.assertIn("- Decisions: 0", markdown)
            self.assertNotIn("Corpus minus", markdown)
            self.assertNotIn("## Matched skills", markdown)

    def test_reference_sources_are_summarized_without_full_content(self):
        with open_db(self.store) as connection:
            for index in range(2):
                add_rule(connection, f"REFERENCE_BODY_{index}\n" + "Long reference text. " * 200,
                         "@reference", source=f"project:README.md#section-{index}")
            add_rule(connection, "INACTIVE_REFERENCE", "@reference", source="project:retired.md")
            rows(connection, "MATCH (r:SoulRule {source:'project:retired.md'}) SET r.active=false")
            markdown, _ = render_reports(connection)
            self.assertIn("## Reference sources", markdown)
            self.assertIn("- `project:README.md` (2 sections)", markdown)
            self.assertNotIn("REFERENCE_BODY", markdown)
            self.assertNotIn("Long reference text.", markdown)
            self.assertNotIn("project:retired.md", markdown)
            self.assertIn("minimal-diffs", markdown)

    def test_inactive_rules_and_personas_are_not_listed_as_active(self):
        with open_db(self.store) as connection:
            rule = add_rule(connection, "RETIRED_RULE do not list.", "global")
            rows(connection, "MATCH (r:SoulRule {id:$id}) SET r.active=false", id=rule)
            rows(connection, "MATCH (p:Persona {role:'Reviewer'}) SET p.active=false")
            markdown, _ = render_reports(connection)
            self.assertNotIn("RETIRED_RULE", markdown)
            active = markdown.split("## Active personas", 1)[1].split("## Recorded work", 1)[0]
            self.assertNotIn("Reviewer", active)

    def test_explicit_query_metrics_match_the_requested_role_target_and_budget(self):
        with open_db(self.store) as connection:
            options = {"intent": "review refunds", "target_path": "src/refunds.py",
                       "role": "Reviewer", "token_budget": 700}
            expected = tokens(task_context(connection, "review refunds", "src/refunds.py", 700, "Reviewer"))
            data = metrics(connection, **options)
            markdown, _ = render_reports(connection, **options)
            self.assertEqual(data["context"], expected)
            self.assertLessEqual(data["context"], 700)
            self.assertEqual(data["query"], options)
            self.assertIn("- Intent: review refunds", markdown)
            self.assertIn("- Target: src/refunds.py", markdown)
            self.assertIn("- Role: Reviewer", markdown)
            self.assertIn("- Budget: 700 tokens", markdown)
            self.assertIn(f"- Returned context: {expected} tokens", markdown)
            self.assertIn("### Matched skills for this query", markdown)
            self.assertIn("not measured session-token savings", markdown)

    def test_default_report_works_when_persona_guidance_exceeds_query_budget(self):
        with open_db(self.store) as connection:
            rows(connection, "MATCH (p:Persona {role:'Reviewer'}) SET p.lens=$lens", lens="Long persona guidance. " * 500)
            markdown, _ = render_reports(connection)
            self.assertIn("## Active personas", markdown)
            with self.assertRaises(SoulError):
                render_reports(connection, intent="review", role="Reviewer", token_budget=100)

    def test_missing_or_empty_intent_is_rejected_for_query_options(self):
        with open_db(self.store) as connection:
            for options in ({"role": "Reviewer"}, {"target_path": "src/app.py"}, {"intent": " "}):
                with self.subTest(options=options), self.assertRaises(SoulError):
                    metrics(connection, **options)

    def test_init_and_stats_default_to_graph_overview_and_allow_explicit_query(self):
        runner = CliRunner()
        result = runner.invoke(app, ["init", str(self.root)])
        self.assertEqual(result.exit_code, 0, result.output)
        report = self.root / ".soul/SOUL_REPORT.md"
        self.assertNotIn("## Query context", report.read_text(encoding="utf-8"))
        query = ["--intent", "review refunds", "--target", "src/refunds.py", "--role", "Reviewer", "--budget", "700"]
        result = runner.invoke(app, ["init", str(self.root), *query])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("- Intent: review refunds", report.read_text(encoding="utf-8"))
        with patch("soul.cli.use_project", return_value=(self.root, self.store)):
            default_stats = runner.invoke(app, ["stats"])
            query_stats = runner.invoke(app, ["stats", *query])
        self.assertEqual(default_stats.exit_code, 0, default_stats.output)
        self.assertEqual(query_stats.exit_code, 0, query_stats.output)
        self.assertNotIn("Query context tokens", default_stats.stdout)
        self.assertIn("Query context tokens", query_stats.stdout)
        self.assertIn("review refunds", query_stats.stdout)
        # An explicit query does not become a hidden default on later init calls.
        result = runner.invoke(app, ["init", str(self.root)])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertNotIn("## Query context", report.read_text(encoding="utf-8"))
