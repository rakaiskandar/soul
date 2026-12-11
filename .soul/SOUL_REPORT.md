# Soul graph report

- Generated: 2026-12-11T17:56:53.380294+00:00
- Project: soul
- Store: `.soul/graph.rl`
- Nodes: 453
- Relationships: 548
- Compiled Markdown: 11,191 tokens
- Pinned anchors: 137 tokens

This overview reflects the current graph. No task query is selected by default.
Counts use cl100k_base for compiled Markdown and pinned anchors.

## Active rules

- **global** · `minimal-diffs` · Make surgical edits. Preserve unrelated files, formatting, and lockfiles unless the task explicitly requires changing them. Follow existing interfaces and conventions.
- **global** · `never-guess-twice` · Record the action signature and error when an attempt fails. Check prior failures before retrying. When the circuit breaker trips, gather new evidence and change strategy.
- **global** · `repository-boundaries` · Follow repository and directory rules. Use the project's established tools, build and verification workflows, and interfaces. Confirm unfamiliar commands against repository evidence.
- **global** · `verify-before-done` · Run a relevant real verification command before declaring completion. Record the command and its outcome, and describe any verification that remains blocked.

## Reference sources

- `project:README.md` (11 sections)

## Available skills

- **architecture-decision** · builtin
- **blast-radius** · builtin
- **bug-fix** · builtin
- **feature-build** · builtin
- **feature-discovery** · builtin
- **release-readiness** · builtin
- **verify-proof** · builtin

## Active personas

| Role | Revision | Tool guidance |
| --- | --- | --- |
| Coder | 1 | read, edit, test, record |
| Explorer | 1 | read, search, record |
| Orchestrator | 1 | dispatch, read, record |
| Reviewer | 1 | read, search, test, record |
| Tester | 1 | read, test, record |

## Recorded work

- Tracked tasks: 7
- Findings: 7
- Decisions: 0
- Failure signatures: 4

### Recent tasks

| ID | Goal | Role | Target | Status |
| --- | --- | --- | --- | --- |
| `6a3ab80e00404f15a45059573324b926` | Simplify overloaded README while retaining Relate judging requirements, clear clone/run graph inspection, concise CLI guide, AI disclosure and detailed reference links. Documentation-only verification. | Coder | README.md | completed |
| `2118c481a5ed49ecba9bb16603a19bb8` | Add concise README CLI guide after checking existing examples and detailed reference; validate all documented commands against CLI help. | Coder | README.md | completed |
| `d22861741c244d7c850cf410ea26863a` | Use separate logo image instead of base64 in viewer; copy asset during report writing and verify generated references. | Coder | src/soul/report.py | completed |
| `108ccd0d33f84d98838495502fd45f3c` | Implement Soul branded HTML graph viewer with existing ghost logo, coordinated components and locally embedded Plus Jakarta Sans; verify rendering and regenerate snapshot. | Coder | src/assets/viewer.html | completed |
| `9ad832dc020f40c5b24f52d615032280` | Review generated .soul/soul.html against viewer template and snapshot schema for stale or unnecessary code. Read-only source review with focused verification. | Reviewer | src/assets/viewer.html | completed |
| `ff247b335d2e42d3b01eaaf82f351d41` | Add verified tools/AI disclosure and concrete graph relationship walkthrough to README without changing mandatory sections | Coder | README.md | completed |
| `4cabfcb67a72493093f0cd44a6e029c7` | Edit README with no-ai-slop guidelines, preserving mandatory hackathon headings/order, setup commands, Relate details, data location, badges and technical qualifications | Coder | README.md | completed |

### Recent findings

- Simplified README from 2001 to 825 words (~59% reduction). Preserved required H2 section order: Use case, How it uses Relate, Setup and run, Where the data lives. Retained logo/badges, explicit persistent single-file mode/rationale, relationship example, AI disclosure, global/per-project setup, compact CLI guide and storage paths. Added direct clone/cd/uv sync/init/stats/query quickstart using actual src/soul/report.py. Removed repeated capability table, detailed relationship walkthrough, workflow diagram plus duplicated MCP step list, exhaustive CLI rows [excerpt]
- README already contained installation/query examples but no consolidated CLI guide; detailed CLI examples exist in docs/reference.md. Added ### CLI guide under Setup and run (line 116), with init/query/stats/explain/path/persona list/rule list/rule add/hook install/complete commands, target-path guidance, MCP subtask ID requirement, verification/evidence reminder, help discovery and python -m soul / uv run soul alternatives. Linked existing CLI and management reference. Verification via Typer CliRunner: --help succeeded for 11 command paths; README fences balanced and all linked docs anchors resolved [excerpt]
- Removed logo base64 embedding per user preference. Viewer references soul-ghost.png relative to HTML. write_reports atomically copies bundled PNG beside viewer; write_atomic supports bytes. Completion repairs missing logo as well as missing report/viewer. Font remains embedded. Updated docs with companion image requirement. Verification: 9 report tests and 10 workflow sync tests pass, including exact copied image bytes and missing-logo repair. Rebuild generated viewer with local CLI because MCP may have earlier report implementation loaded.
- Refined viewer with existing Soul ghost PNG, sky/royal blue and navy theme, Plus Jakarta Sans variable font (Google Fonts SIL OFL bundled), labeled search/filter controls, node and relationship metrics, map header, inspector cards, mobile stacking and compact force layout. report.render_html embeds logo/font/licenses for standalone offline HTML. Regression verification: report suite 9 passed, readiness 14 passed, workflow sync 10 passed. Headless Edge/CDP: font loaded, logo naturalWidth 1254, two metrics, 58 memory nodes and 446 full graph nodes [excerpt]
- Reviewed .soul/soul.html on 2026-12-12. Re-rendering its embedded snapshot with current soul.report.render_html produced exactly identical HTML: template and bundled D3 are synchronized. Initial artifact 473871 bytes, bundled D3 279706 bytes, JSON 178461 chars. No duplicate node IDs, dangling links, inactive records or missing File/Document/Directory paths. Embedded README install example was older (--platform codex versus current <your_coding_agents>), showing data snapshot lag. All eight tests passed via .venv/Scripts/python.exe [excerpt]

### Recent decisions

None recorded.

## Graph inventory

| Label | Nodes |
|---|---:|
| Directory | 7 |
| DocSection | 58 |
| Document | 11 |
| FailedAttempt | 4 |
| File | 37 |
| Finding | 7 |
| Persona | 5 |
| Project | 1 |
| Skill | 7 |
| SoulRule | 15 |
| Source | 13 |
| Step | 19 |
| SubTask | 7 |
| Symbol | 252 |
| TechStack | 10 |

| Type | Relationships |
|---|---:|
| COMPILED_AS | 24 |
| CONTAINS | 44 |
| DECLARES | 80 |
| DEFINES | 252 |
| ENFORCES | 19 |
| FAILED_WITH | 4 |
| GOVERNED_BY | 4 |
| HAS_SECTION | 58 |
| HAS_STEP | 19 |
| INHERITS | 20 |
| PRODUCED | 7 |
| USES_PERSONA | 7 |
| USES_TECH | 10 |
