# Verify a Soul installation

Run the regression suite and build both distributions from the Soul checkout:

```sh
uv sync --locked
uv run python -m unittest discover -s tests -v
uv build
```

Soul uses the standard-library test runner. The removed benchmark does not require development-only FastAPI or HTTPX packages.

## Install the wheel independently

On Windows PowerShell:

```powershell
uv venv .uv-cache/wheel-smoke
$soulWheel = Get-ChildItem dist/soul-*.whl | Sort-Object LastWriteTime -Descending | Select-Object -First 1
uv pip install --python .uv-cache/wheel-smoke/Scripts/python.exe $soulWheel.FullName
.uv-cache/wheel-smoke/Scripts/python.exe -I -m soul --version
```

On Linux or macOS, after building into a clean `dist/` directory:

```sh
uv venv .uv-cache/wheel-smoke
uv pip install --python .uv-cache/wheel-smoke/bin/python dist/soul-*.whl
.uv-cache/wheel-smoke/bin/python -I -m soul --version
```

The `-I` flag keeps the version check independent of source-checkout imports. This verifies the installed module entry point. Source distributions explicitly include only product source, tests, docs, and package metadata; private `.soul` state and virtual environments are excluded.

Installer tests validate the generated Codex, Claude Code, Gemini CLI, and Cursor files and preservation of existing settings. Native command discovery in each agent UI still depends on that host's version, trust settings, and reload behavior.

## Check your active installation

```sh
soul --version
python -m soul --version
```

Run these with the Python environment containing Soul. After upgrading the package, rerun the installer for your intended platform/scope and restart the coding agent so it loads the new MCP implementation and tool schema. Ordinary project-source changes are synchronized by the running MCP server before later retrievals.

## Shared graph storage compatibility

This release pins Relate to 1.5.0. A newer engine can rewrite the graph snapshot format so older clients cannot reopen it. All CLI and MCP processes sharing a graph must use the supported engine version; upgrade them together only after validating storage compatibility. Package installation does not intentionally migrate or replace project graphs. If a graph was already written by an incompatible engine, use the installation that created it rather than deleting the graph.
