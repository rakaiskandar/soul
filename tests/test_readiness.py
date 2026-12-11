"""Regression coverage for installer isolation, CLI usability and document relevance."""

import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import tomllib
import unittest
from unittest.mock import patch

from typer.testing import CliRunner

from soul.cli import app
from soul.db import DB_PATH, SoulError, open_db, rows
from soul.installer import Platform, configure, installed_server
from soul.parser import manifest_stack, walk
from soul.resources import asset_root
from soul.retrieval import task_context
from soul.server import create_server, main
from soul.synchronization import sync_root


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.store = self.root / DB_PATH

    def put(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_version_and_module_entry_point_are_available(self):
        result = CliRunner().invoke(app, ["--version"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Soul ", result.stdout)
        self.assertTrue(Path(__file__).parents[1].joinpath("src/soul/__main__.py").is_file())

    def test_spaced_persona_names_work_for_add_edit_and_output(self):
        with patch("soul.cli.use_project", return_value=(self.root, self.store)), \
             patch("soul.cli.db.project_root", return_value=self.root):
            added = CliRunner().invoke(app, ["persona", "add", "  Docs   Reviewer  ", "Inspect docs."])
            self.assertEqual(added.exit_code, 0, added.output)
            self.assertEqual(json.loads(added.stdout)["role"], "Docs Reviewer")
            edited = CliRunner().invoke(app, ["persona", "edit", " docs   reviewer ", "--lens", "Inspect links."])
            self.assertEqual(edited.exit_code, 0, edited.output)
            self.assertEqual(json.loads(edited.stdout)["lens"], "Inspect links.")

    def test_read_commands_sync_without_creating_snapshots(self):
        self.put("src/app.py", "def latest_symbol():\n    return True\n")
        with patch("soul.cli.use_project", return_value=(self.root, self.store)):
            runner = CliRunner()
            for args in (["persona", "list"], ["rule", "list"],
                         ["rule", "history", "minimal-diffs"],
                         ["path", "minimal-diffs", "src/app.py"]):
                result = runner.invoke(app, args)
                self.assertEqual(result.exit_code, 0, result.output)
            result = runner.invoke(app, ["explain", "src/app.py"])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("latest_symbol", result.stdout)
        self.assertFalse((self.root / ".soul/soul.html").exists())
        self.assertFalse((self.root / ".soul/SOUL_REPORT.md").exists())

    def test_project_codex_graph_is_absolute_and_legacy_entry_upgrades(self):
        self.put(".codex/config.toml", '# keep\n[mcp_servers.soul]\ncommand="soul-mcp"\nargs=["--db", ".soul/graph.rl"]\nstartup_timeout_sec=20\n')
        with (self.root / ".codex/config.toml").open("a", encoding="utf-8") as config_file:
            config_file.write("cwd=" + json.dumps(self.root.resolve().as_posix()) + "\n")
        configure(self.root, Platform.codex)
        config = tomllib.loads((self.root / ".codex/config.toml").read_text(encoding="utf-8"))
        entry = config["mcp_servers"]["soul"]
        self.assertEqual(entry["args"][-1], (self.root / DB_PATH).as_posix())
        self.assertEqual(entry["startup_timeout_sec"], 20)
        self.assertEqual(Path(entry["cwd"]), self.root.resolve())

    def test_conflicting_cwd_and_custom_skill_are_preserved(self):
        config = self.put(".codex/config.toml", '[mcp_servers.soul]\ncommand="soul-mcp"\nargs=["--db", ".soul/graph.rl"]\ncwd="another-project"\n')
        original = config.read_bytes()
        with self.assertRaisesRegex(SoulError, "another project"):
            configure(self.root, Platform.codex)
        self.assertEqual(config.read_bytes(), original)
        config.unlink()
        skill = self.put(".agents/skills/soul/SKILL.md", "My existing custom skill.\n")
        with self.assertRaisesRegex(SoulError, "not a generated Soul entry"):
            configure(self.root, Platform.codex)
        self.assertEqual(skill.read_text(encoding="utf-8"), "My existing custom skill.\n")
        self.assertFalse(config.exists())
        self.assertFalse((self.root / "AGENTS.md").exists())

    def test_launcher_fallback_uses_current_interpreter(self):
        fake_python = self.root / "isolated/python.exe"
        with patch("soul.installer.sys.executable", str(fake_python)):
            server = installed_server()
        self.assertEqual(server["command"], str(fake_python.absolute()))
        self.assertEqual(server["args"][:2], ["-m", "soul.server"])

    def test_packaged_assets_take_precedence_over_adjacent_assets(self):
        package = self.root / "soul"
        self.put("soul/assets/viewer.html", "packaged")
        self.put("assets/viewer.html", "unrelated adjacent assets")
        with patch("soul.resources.files", return_value=package), \
             patch("soul.resources.__file__", str(package / "resources.py")):
            self.assertEqual(asset_root(), package / "assets")

    def test_invalid_store_path_fails_before_opening_another_graph(self):
        wrong = self.root / "custom.rl"
        with self.assertRaisesRegex(SoulError, ".soul/graph.rl"):
            create_server(wrong)
        with patch("sys.argv", ["soul-mcp", "--db", str(wrong)]), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as exited:
                main()
        self.assertEqual(exited.exception.code, 2)
        self.assertFalse(wrong.exists())

    def test_deferred_docs_require_explicit_target_and_show_their_status(self):
        self.put("docs/old-design.md", "# Token design\nStatus: Deferred\n\n## Decision\nDEFERRED_MARKER token reduction benchmark design.\n")
        sync_root(self.root, refresh_reports=False)
        with open_db(self.store) as connection:
            normal = task_context(connection, "token reduction benchmark", "src/app.py", 1000)
            explicit = task_context(connection, "token reduction benchmark", "docs/old-design.md", 1000)
        self.assertNotIn("DEFERRED_MARKER", normal)
        self.assertIn("DEFERRED_MARKER", explicit)
        self.assertIn("(deferred)", explicit)

    def test_repeated_document_headings_have_unique_ids(self):
        self.put("docs/guide.md", "# Guide\n## Repeat\nFirst section.\n## Repeat\nSecond section.\n## Repeat-1\nThird section.\n")
        sync_root(self.root, refresh_reports=False)
        with open_db(self.store) as connection:
            ids = [item["id"] for item in rows(connection, "MATCH (s:DocSection) RETURN s.id AS id")]
        self.assertEqual(len(ids), 3)
        self.assertEqual(len(set(ids)), 3)

    def test_invalid_manifest_shapes_report_actionable_errors(self):
        for filename, body in (("package.json", "[]"), ("package.json", '{"dependencies":["react"]}'),
                               ("pyproject.toml", '[project]\ndependencies="invalid"\n')):
            with self.subTest(filename=filename, body=body):
                manifest = self.put(filename, body)
                with self.assertRaises(SoulError):
                    manifest_stack(self.root)
                manifest.unlink()

    def test_unchanged_config_is_not_rewritten_and_invalid_history_is_rejected(self):
        sync_root(self.root, refresh_reports=False)
        config_path = self.root / ".soul/config.json"
        before = config_path.stat().st_mtime_ns
        sync_root(self.root, refresh_reports=False)
        self.assertEqual(before, config_path.stat().st_mtime_ns)
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["personas"][0]["history"] = "invalid"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        with self.assertRaisesRegex(SoulError, "history must be a list"):
            sync_root(self.root, refresh_reports=False)

    def test_walk_excludes_outside_directories_and_repeated_real_paths(self):
        outside = self.root.parent / "outside-source"
        entries = [(str(self.root), [], ["app.py"]),
                   (str(outside), [], ["private.py"]),
                   (str(self.root), [], ["duplicate.py"])]
        with patch("soul.parser.os.walk", return_value=entries):
            self.assertEqual(list(walk(self.root)), [self.root / "app.py"])

    def test_incompatible_storage_has_an_actionable_error(self):
        from soul.db import relate
        with patch("soul.db.relate.connect", side_effect=relate.Error("unsupported snapshot version 9")):
            with self.assertRaisesRegex(SoulError, "same supported storage-engine version"):
                with open_db(self.store, create=True):
                    self.fail("Incompatible storage must not be opened.")
