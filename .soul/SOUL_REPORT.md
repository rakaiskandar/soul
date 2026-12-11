# Soul graph report

- Generated: 2026-12-11T17:05:42.417954+00:00
- Project: soul
- Store: `.soul/graph.rl`
- Nodes: 440
- Relationships: 535
- Compiled Markdown: 12,416 tokens
- Pinned anchors: 137 tokens

This overview reflects the current graph. No task query is selected by default.
Counts use cl100k_base for compiled Markdown and pinned anchors.

## Active rules

- **global** · `minimal-diffs` · Make surgical edits. Preserve unrelated files, formatting, and lockfiles unless the task explicitly requires changing them. Follow existing interfaces and conventions.
- **global** · `never-guess-twice` · Record the action signature and error when an attempt fails. Check prior failures before retrying. When the circuit breaker trips, gather new evidence and change strategy.
- **global** · `repository-boundaries` · Follow repository and directory rules. Use the project's established tools, build and verification workflows, and interfaces. Confirm unfamiliar commands against repository evidence.
- **global** · `verify-before-done` · Run a relevant real verification command before declaring completion. Record the command and its outcome, and describe any verification that remains blocked.

## Reference sources

- `project:README.md` (13 sections)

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

- Tracked tasks: 2
- Findings: 2
- Decisions: 0
- Failure signatures: 0

### Recent tasks

| ID | Goal | Role | Target | Status |
| --- | --- | --- | --- | --- |
| `ff247b335d2e42d3b01eaaf82f351d41` | Add verified tools/AI disclosure and concrete graph relationship walkthrough to README without changing mandatory sections | Coder | README.md | completed |
| `4cabfcb67a72493093f0cd44a6e029c7` | Edit README with no-ai-slop guidelines, preserving mandatory hackathon headings/order, setup commands, Relate details, data location, badges and technical qualifications | Coder | README.md | completed |

### Recent findings

- Added Tools and AI use subsection listing verified dependencies, embedded Relate/Cypher, Codex assistance with implementation/debugging/tests/docs, and local operation without LLM API keys. Added relationship walkthrough for src/soul/report.py with actual CONTAINS, GOVERNED_BY, PRODUCED edges and finding target_path matching, plus explain/query commands and fresh-history caveat. Ran both walkthrough commands successfully; query returned 294/1000 tokens. Documentation checks passed for required section order, fences, wrapper, local links and anchors. Preserved pre-existing README edits.
- Refined README using no-ai-slop skill and eval.md: removed repeated opening claims, simplified abstract wording, split sync explanation, preserved technical qualifications. Validation compared pre-edit copy: all headings/order, fenced code blocks (including Mermaid), and link targets unchanged; every local link and anchor resolves; HTML div balanced; banned-word check passed. Word count 1590 to 1506. Mandatory title, pitch, Use case, How it uses Relate, Setup and run, Where the data lives, plus badges and contribution instructions preserved.

### Recent decisions

None recorded.

## Graph inventory

| Label | Nodes |
|---|---:|
| Directory | 7 |
| DocSection | 58 |
| Document | 11 |
| File | 37 |
| Finding | 2 |
| Persona | 5 |
| Project | 1 |
| Skill | 7 |
| SoulRule | 17 |
| Source | 13 |
| Step | 19 |
| SubTask | 2 |
| Symbol | 251 |
| TechStack | 10 |

| Type | Relationships |
|---|---:|
| COMPILED_AS | 24 |
| CONTAINS | 44 |
| DECLARES | 82 |
| DEFINES | 251 |
| ENFORCES | 19 |
| GOVERNED_BY | 4 |
| HAS_SECTION | 58 |
| HAS_STEP | 19 |
| INHERITS | 20 |
| PRODUCED | 2 |
| USES_PERSONA | 2 |
| USES_TECH | 10 |
