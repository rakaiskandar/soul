"""Installer discovery, scope, and configuration compatibility."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import tomllib
import unittest
from unittest.mock import patch

from typer.testing import CliRunner

from soul.cli import app
from soul.db import DB_PATH
from soul.installer import Platform, configure
from soul.server import main


class InstallerTests(unittest.TestCase):
    def test_codex_installs_discoverable_skill_and_preserves_config(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            config_path = root / ".codex/config.toml"
            config_path.parent.mkdir()
            config_path.write_text('# keep this comment\nmodel = "keep"\n', encoding="utf-8")
            configure(root, Platform.codex)
            first = config_path.read_text(encoding="utf-8")
            configure(root, Platform.codex)
            self.assertEqual(first, config_path.read_text(encoding="utf-8"))
            self.assertIn("# keep this comment", first)
            self.assertEqual(tomllib.loads(first)["model"], "keep")
            skill = (root / ".agents/skills/soul/SKILL.md").read_text(encoding="utf-8")
            self.assertIn("name: soul", skill)
            self.assertIn("get_task_context", skill)
            self.assertFalse((root / ".codex/prompts/soul.md").exists())
            self.assertIn("$soul", (root / "AGENTS.md").read_text(encoding="utf-8"))

    def test_global_flags_write_to_home_without_project_bootstrap(self):
        for flag in ("--global", "--user"):
            with self.subTest(flag=flag), TemporaryDirectory() as directory:
                home = Path(directory)
                with patch.dict(os.environ, {"CODEX_HOME": ""}), patch("soul.cli.Path.home", return_value=home):
                    result = CliRunner().invoke(app, ["install", flag, "--platform", "codex"])
                    self.assertEqual(result.exit_code, 0, result.output)
                    self.assertIn("$soul", result.output)
                    self.assertIn("Restart", result.output)
                    config_path = home / ".codex/config.toml"
                    first = config_path.read_text(encoding="utf-8")
                    repeat = CliRunner().invoke(app, ["install", flag, "--platform", "codex"])
                    self.assertEqual(repeat.exit_code, 0, repeat.output)
                    self.assertEqual(first, config_path.read_text(encoding="utf-8"))
                server = tomllib.loads(first)["mcp_servers"]["soul"]
                self.assertEqual(server["args"][-2:], ["--db", DB_PATH.as_posix()])
                self.assertNotIn("cwd", server)
                self.assertTrue((home / ".agents/skills/soul/SKILL.md").is_file())
                self.assertFalse((home / "AGENTS.md").exists())
                self.assertFalse((home / DB_PATH).exists())

    def test_global_respects_codex_home_and_auto_detection(self):
        with TemporaryDirectory() as directory:
            home = Path(directory) / "home"
            codex_home = Path(directory) / "custom-codex"
            with patch.dict(os.environ, {"CODEX_HOME": str(codex_home)}):
                self.assertEqual(configure(home, Platform.auto, user=True), ["codex"])
            self.assertTrue((codex_home / "config.toml").is_file())
            self.assertTrue((home / ".agents/skills/soul/SKILL.md").is_file())
            self.assertFalse((home / ".codex/config.toml").exists())

    def test_conflicting_scopes_fail_before_writing(self):
        with patch("soul.cli.configure") as configure_mock:
            result = CliRunner().invoke(app, ["install", "--project", "--global"])
            self.assertNotEqual(result.exit_code, 0)
            self.assertIn("Choose either", result.output)
            configure_mock.assert_not_called()

    def test_global_server_resolves_each_project_at_startup(self):
        with TemporaryDirectory() as directory:
            paths = []
            for name in ("one", "two"):
                root = Path(directory) / name
                (root / ".git").mkdir(parents=True)
                nested = root / "src"
                nested.mkdir()
                with patch("soul.server.Path.cwd", return_value=nested), \
                     patch("sys.argv", ["soul-mcp", "--db", DB_PATH.as_posix()]), \
                     patch("soul.server.create_server") as create:
                    main()
                    paths.append(create.call_args.args[0])
                    self.assertEqual(paths[-1], root.resolve() / DB_PATH)
            self.assertNotEqual(*paths)

    def test_global_native_entries_for_other_agents(self):
        with TemporaryDirectory() as directory:
            home = Path(directory)
            with patch.dict(os.environ, {"CODEX_HOME": ""}):
                configure(home, Platform.all, user=True)
            for path in (".claude/skills/soul/SKILL.md", ".cursor/skills/soul/SKILL.md",
                         ".cursor/commands/soul.md", ".gemini/commands/soul.toml"):
                self.assertTrue((home / path).is_file(), path)
            command = tomllib.loads((home / ".gemini/commands/soul.toml").read_text(encoding="utf-8"))
            self.assertIn("{{args}}", command["prompt"])
            server = json.loads((home / ".claude.json").read_text(encoding="utf-8"))["mcpServers"]["soul"]
            self.assertEqual(server["args"][-2:], ["--db", DB_PATH.as_posix()])
            self.assertFalse((home / "AGENTS.md").exists())
