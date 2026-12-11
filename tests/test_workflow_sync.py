"""Local source refresh and explicit completion keep graph and snapshots current."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastmcp import Client
from typer.testing import CliRunner

from soul.cli import app
from soul.db import DB_PATH, SoulError, dispatch, open_db, record_finding, rows
from soul.server import create_server
from soul.synchronization import ProjectSynchronizer, complete_task, sync_root
from soul import project_config


class WorkflowSyncTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.store = self.root / DB_PATH

    def put(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        return target

    def dispatch(self):
        sync_root(self.root, refresh_reports=False)
        with open_db(self.store) as connection:
            return dispatch(connection, "Coder", "Update feature", "src/app.py")["subtask_id"]

    def test_unchanged_inputs_and_graph_writes_do_not_resynchronize(self):
        policy = self.put("AGENTS.md", "# Rules\n- Keep the existing API.\n")
        synchronizer = ProjectSynchronizer(self.root)
        with patch("soul.synchronization.sync_root", wraps=sync_root) as sync:
            self.assertTrue(synchronizer.ensure_synced())
            self.assertFalse(synchronizer.ensure_synced())
            policy.touch()
            self.assertFalse(synchronizer.ensure_synced())
            with open_db(self.store) as connection:
                task = dispatch(connection, "Coder", "Review", "src/app.py")
                record_finding(connection, task["subtask_id"], "src/app.py", "Evidence only.")
            self.assertFalse(synchronizer.ensure_synced())
            self.assertEqual(sync.call_count, 1)
        self.assertFalse((self.root / ".soul/soul.html").exists())

    def test_add_edit_rename_delete_and_manifest_changes_are_detected(self):
        synchronizer = ProjectSynchronizer(self.root)
        synchronizer.ensure_synced()
        source = self.put("src/app.py", "def original():\n    return 1\n")
        self.assertTrue(synchronizer.ensure_synced())
        source.write_text("def revised():\n    return 2\n", encoding="utf-8")
        self.assertTrue(synchronizer.ensure_synced())
        renamed = source.with_name("renamed.py")
        source.rename(renamed)
        self.assertTrue(synchronizer.ensure_synced())
        with open_db(self.store) as connection:
            files = rows(connection, "MATCH (f:File) RETURN f.path AS path")
            self.assertIn({"path": "src/renamed.py"}, files)
            self.assertNotIn({"path": "src/app.py"}, files)
            self.assertEqual(rows(connection, "MATCH (s:Symbol) RETURN s.name AS name"), [{"name": "revised"}])
        renamed.unlink()
        self.assertTrue(synchronizer.ensure_synced())
        self.put("package.json", '{"dependencies":{"react":"1"}}')
        self.assertTrue(synchronizer.ensure_synced())
        with open_db(self.store) as connection:
            self.assertIn({"name": "react"}, rows(connection, "MATCH (t:TechStack)<-[:USES_TECH]-() RETURN t.name AS name"))
            self.assertEqual(rows(connection, "MATCH (s:Symbol) RETURN s.name AS name"), [])

    def test_same_mcp_session_sees_policy_skill_reference_and_config_edits(self):
        policy = self.put("AGENTS.md", "# Rules\n- ORIGINAL_POLICY keep API shape.\n")

        async def scenario():
            async with Client(create_server(self.store)) as client:
                async def context():
                    result = await client.call_tool("get_task_context", {
                        "intent": "checkout", "target_path": "src/app.py", "role": "Reviewer",
                    })
                    self.assertFalse(result.is_error)
                    return result.content[0].text
                self.assertIn("ORIGINAL_POLICY", await context())
                policy.write_text("# Rules\n- UPDATED_POLICY keep validation.\n", encoding="utf-8")
                self.put(".agents/skills/checkout/SKILL.md", "---\nname: checkout\ndescription: checkout\n---\n1. Read [reference](references/check.md).\n")
                reference = self.put(".agents/skills/checkout/references/check.md", "# Gate\nREFERENCE_ONE verify checkout.\n")
                doc = self.put("docs/checkout.md", "# Checkout\n## Contract\nDOC_ONE checkout acceptance requirements.\n")
                config_path = self.root / ".soul/config.json"
                config = json.loads(config_path.read_text(encoding="utf-8"))
                next(item for item in config["personas"] if item["role"] == "Reviewer")["lens"] = "UPDATED_LENS inspect checkout."
                config_path.write_text(json.dumps(config), encoding="utf-8")
                updated = await context()
                self.assertIn("UPDATED_POLICY", updated)
                self.assertNotIn("ORIGINAL_POLICY", updated)
                self.assertIn("UPDATED_LENS", updated)
                self.assertIn("REFERENCE_ONE", updated)
                self.assertIn("DOC_ONE", updated)
                reference.write_text("# Gate\nREFERENCE_TWO verify checkout.\n", encoding="utf-8")
                doc.write_text("# Checkout\n## Contract\nDOC_TWO checkout acceptance requirements.\n", encoding="utf-8")
                updated = await context()
                self.assertIn("REFERENCE_TWO", updated)
                self.assertIn("DOC_TWO", updated)
                policy.unlink()
                self.assertNotIn("UPDATED_POLICY", await context())
                self.assertFalse((self.root / ".soul/soul.html").exists())
        asyncio.run(scenario())

    def test_changes_during_sync_are_checked_again_on_next_read(self):
        policy = self.put("AGENTS.md", "# Rules\n- Before compilation.\n")
        synchronizer = ProjectSynchronizer(self.root)
        def compile_then_edit(*args, **kwargs):
            sync_root(*args, **kwargs)
            policy.write_text("# Rules\n- Edited during sync.\n", encoding="utf-8")
        with patch("soul.synchronization.sync_root", side_effect=compile_then_edit):
            self.assertTrue(synchronizer.ensure_synced())
        self.assertTrue(synchronizer.ensure_synced())
        self.assertFalse(synchronizer.ensure_synced())

    def test_invalid_config_does_not_acknowledge_changes_as_synchronized(self):
        synchronizer = ProjectSynchronizer(self.root)
        synchronizer.ensure_synced()
        config_path = self.root / ".soul/config.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config_path.write_text("{broken", encoding="utf-8")
        for _ in range(2):
            with self.assertRaises(SoulError):
                synchronizer.ensure_synced()
        config["personas"][0]["lens"] = "Recovered configuration."
        config_path.write_text(json.dumps(config), encoding="utf-8")
        self.assertTrue(synchronizer.ensure_synced())
        self.assertFalse(synchronizer.ensure_synced())

    def test_rule_management_defers_snapshot_refresh_until_completion(self):
        rule = project_config.add_rule(self.root, "Preserve checkout shape.")
        project_config.edit_rule(self.root, rule["id"], text="Preserve checkout validation.")
        self.assertFalse((self.root / ".soul/SOUL_REPORT.md").exists())
        self.assertFalse((self.root / ".soul/soul.html").exists())

    def test_completion_refreshes_final_graph_and_snapshots_only_once(self):
        task = self.dispatch()
        with open_db(self.store) as connection:
            record_finding(connection, task, "src/app.py", "FINAL_EVIDENCE verified the change.")
        self.put("src/app.py", "def completed_feature():\n    return True\n")
        result = complete_task(self.root, task)
        self.assertTrue(result["reports_refreshed"])
        viewer = self.root / result["viewer"]
        report = self.root / result["report"]
        self.assertIn("FINAL_EVIDENCE", viewer.read_text(encoding="utf-8"))
        self.assertTrue(report.is_file())
        with open_db(self.store) as connection:
            self.assertEqual(rows(connection, "MATCH (s:SubTask {id:$id}) RETURN s.status AS status", id=task), [{"status": "completed"}])
            self.assertIn({"name": "completed_feature"}, rows(connection, "MATCH (s:Symbol) RETURN s.name AS name"))
            completed_at = rows(connection, "MATCH (s:SubTask {id:$id}) RETURN s.completed_at AS stamp", id=task)[0]["stamp"]
        before = (report.stat().st_mtime_ns, viewer.stat().st_mtime_ns)
        with patch("soul.synchronization.write_reports") as write:
            repeated = complete_task(self.root, task)
            write.assert_not_called()
        self.assertFalse(repeated["reports_refreshed"])
        self.assertEqual(before, (report.stat().st_mtime_ns, viewer.stat().st_mtime_ns))
        viewer.unlink()
        self.assertTrue(complete_task(self.root, task)["reports_refreshed"])
        self.assertTrue(viewer.is_file())
        logo = self.root / ".soul/soul-ghost.png"
        self.assertTrue(logo.is_file())
        logo.unlink()
        self.assertTrue(complete_task(self.root, task)["reports_refreshed"])
        self.assertTrue(logo.is_file())
        with open_db(self.store) as connection:
            self.assertEqual(rows(connection, "MATCH (s:SubTask {id:$id}) RETURN s.completed_at AS stamp", id=task)[0]["stamp"], completed_at)

    def test_failed_snapshot_write_leaves_completion_retryable(self):
        task = self.dispatch()
        with patch("soul.synchronization.write_reports", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                complete_task(self.root, task)
        with open_db(self.store) as connection:
            self.assertEqual(rows(connection, "MATCH (s:SubTask {id:$id}) RETURN s.status AS status", id=task), [{"status": "dispatched"}])
        self.assertTrue(complete_task(self.root, task)["reports_refreshed"])

    def test_concurrent_completion_regenerates_once_and_unknown_id_is_rejected(self):
        task = self.dispatch()
        with self.assertRaises(SoulError):
            complete_task(self.root, "unknown")
        self.assertFalse((self.root / ".soul/soul.html").exists())
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: complete_task(self.root, task), range(2)))
        self.assertEqual(sum(result["reports_refreshed"] for result in results), 1)

    def test_completion_is_exposed_by_mcp_and_cli(self):
        async def scenario():
            async with Client(create_server(self.store)) as client:
                result = await client.call_tool("dispatch_subtask", {"role": "Coder", "goal": "Update feature"})
                task = json.loads(result.content[0].text)["subtask_id"]
                completed = await client.call_tool("complete_task", {"subtask_id": task})
                self.assertFalse(completed.is_error)
                self.assertTrue(json.loads(completed.content[0].text)["reports_refreshed"])
                return task
        task = asyncio.run(scenario())
        with patch("soul.cli.use_project", return_value=(self.root, self.store)):
            result = CliRunner().invoke(app, ["complete", task])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertFalse(json.loads(result.stdout)["reports_refreshed"])
