"""Snapshot reporting and an offline interactive D3 graph."""

from collections import Counter
from base64 import b64encode
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .db import SoulError, graph_snapshot, stamp
from .retrieval import anchors, excerpt, matching_skills, raw_markdown, task_context, tokens
from .resources import asset_root



def write_atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode if path.exists() else None
    options = {"mode": "wb"} if isinstance(text, bytes) else {"mode": "w", "encoding": "utf-8", "newline": "\n"}
    with NamedTemporaryFile(dir=path.parent, delete=False, **options) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(text)
            handle.close()
            if mode is not None:
                temporary.chmod(mode)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

def metrics(db, snapshot=None, *, intent=None, target_path="", role=None, token_budget=1000):
    nodes, edges = graph_snapshot(db) if snapshot is None else snapshot
    raw = tokens(raw_markdown(db))
    if intent is None and (target_path or role is not None):
        raise SoulError("A report target or role requires an explicit intent.")
    if intent is not None and not intent.strip():
        raise SoulError("Report intent cannot be empty.")
    context = (tokens(task_context(db, intent, target_path, token_budget, role))
               if intent is not None else None)
    return {
        "nodes": dict(sorted(Counter(n["label"] for n in nodes).items())),
        "edges": dict(sorted(Counter(e["type"] for e in edges).items())),
        "raw": raw, "context": context, "anchors": tokens(anchors(db)),
        "query": {"intent": intent, "target_path": target_path, "role": role, "token_budget": token_budget}
                 if intent is not None else None,
        "reduction": 100 * (raw - context) / raw if raw and context is not None else None,
    }


def render_reports(db, **query_options):
    snapshot = graph_snapshot(db)
    stats = metrics(db, snapshot, **query_options)

    def records(label):
        return [node["data"] for node in snapshot[0] if node["label"] == label]

    def cell(value):
        return str(value if value is not None else "").replace("|", "\\|").replace("\n", " ")

    rules = sorted((rule for rule in records("SoulRule") if rule.get("active") is not False),
                   key=lambda rule: (not rule.get("pinned", False), rule["scope"], rule["id"]))
    skills = sorted(records("Skill"), key=lambda skill: (skill["name"], skill["id"]))
    personas = sorted((persona for persona in records("Persona") if persona.get("active") is not False),
                      key=lambda persona: persona["role"])
    tasks = sorted(records("SubTask"),
                   key=lambda task: (task.get("completed_at") or task.get("created_at", ""), task["id"]),
                   reverse=True)
    projects = records("Project")
    markdown = [
        "# Soul graph report", "",
        f"- Generated: {stamp()}",
        f"- Project: {projects[0]['name'] if projects else '(not initialized)'}",
        "- Store: `.soul/graph.rl`",
        f"- Nodes: {sum(stats['nodes'].values())}",
        f"- Relationships: {sum(stats['edges'].values())}",
        f"- Compiled Markdown: {stats['raw']:,} tokens",
        f"- Pinned anchors: {stats['anchors']:,} tokens",
        "", "This overview reflects the current graph. No task query is selected by default.",
        "Counts use cl100k_base for compiled Markdown and pinned anchors.",
    ]
    if stats["query"] is not None:
        query = stats["query"]
        markdown.extend(["", "## Query context", "", f"- Intent: {query['intent']}",
                         f"- Target: {query['target_path'] or '(project-wide)'}",
                         f"- Role: {query['role'] or '(none)'}",
                         f"- Budget: {query['token_budget']:,} tokens",
                         f"- Returned context: {stats['context']:,} tokens"])
        if stats["reduction"] is not None:
            difference = stats["raw"] - stats["context"]
            markdown.append(f"- Corpus minus query context: {difference:+,} tokens ({stats['reduction']:+.2f}% of corpus)")
        markdown.extend(["", "This is a payload comparison, not measured session-token savings. "
                         "It excludes tool schemas, calls, bootstrap instructions, repeated retrievals, and agent work.",
                         "", "### Matched skills for this query", ""])
        markdown.extend(f"- **{skill['name']}** \u00b7 {skill['origin']}"
                        for skill in matching_skills(db, query["intent"]))
    markdown.extend(["", "## Active rules", ""])
    markdown.extend(f"- **{r['scope']}** \u00b7 `{r['id']}` \u00b7 {r['text']}"
                    for r in rules if r['scope'] != '@reference')
    references = Counter(rule['source'].split('#', 1)[0] for rule in rules if rule['scope'] == '@reference')
    if references:
        markdown.extend(["", "## Reference sources", ""])
        markdown.extend(f"- `{cell(source)}` ({count} sections)"
                        for source, count in sorted(references.items()))
    markdown.extend(["", "## Available skills", ""])
    markdown.extend(f"- **{s['name']}** \u00b7 {s['origin']}" for s in skills)
    markdown.extend(["", "## Active personas", "", "| Role | Revision | Tool guidance |", "| --- | --- | --- |"])
    markdown.extend(f"| {cell(p['role'])} | {p.get('revision', 1)} | {cell(', '.join(p['allowed_tools']))} |"
                    for p in personas)
    markdown.extend(["", "## Recorded work", "",
                     f"- Tracked tasks: {len(tasks)}",
                     f"- Findings: {stats['nodes'].get('Finding', 0)}",
                     f"- Decisions: {stats['nodes'].get('Decision', 0)}",
                     f"- Failure signatures: {stats['nodes'].get('FailedAttempt', 0)}",
                     "", "### Recent tasks", ""])
    if tasks:
        markdown.extend(["| ID | Goal | Role | Target | Status |", "| --- | --- | --- | --- | --- |"])
        markdown.extend(f"| `{task['id']}` | {cell(task['goal'])} | {cell(task['role'])} | "
                        f"{cell(task['target_path'])} | {cell(task['status'])} |" for task in tasks[:10])
    else:
        markdown.append("No tracked tasks have been recorded in this graph.")
    for label, heading, field in (("Finding", "Recent findings", "summary"),
                                  ("Decision", "Recent decisions", "rationale")):
        evidence = sorted(records(label), key=lambda item: (item.get("created_at", ""), item["id"]), reverse=True)
        markdown.extend(["", f"### {heading}", ""])
        markdown.extend(f"- {cell(excerpt(item[field], 120))}" for item in evidence[:5])
        if not evidence:
            markdown.append("None recorded.")
    markdown.extend(["", "## Graph inventory", "", "| Label | Nodes |", "|---|---:|"])
    markdown.extend(f"| {label} | {count} |" for label, count in stats["nodes"].items())
    markdown.extend(["", "| Type | Relationships |", "|---|---:|"])
    markdown.extend(f"| {label} | {count} |" for label, count in stats["edges"].items())
    return "\n".join(markdown) + "\n", render_html(snapshot)


def render_html(snapshot):
    nodes, edges = snapshot
    # Raw source text is already represented by the compiled nodes.
    nodes = [dict(node, data={key: value for key, value in node["data"].items() if key != "raw"})
             for node in nodes]
    payload = json.dumps({"nodes": nodes, "links": edges}, ensure_ascii=True).replace("<", "\\u003c")
    assets = asset_root()
    template = assets.joinpath("viewer.html").read_text(encoding="utf-8")
    font_license = assets.joinpath("PlusJakartaSans.LICENSE").read_text(encoding="utf-8")
    template = template.replace("/* FONT_LICENSE */", "/*\n" + font_license + "\n*/", 1)
    template = template.replace("/* FONT_DATA */", b64encode(assets.joinpath("PlusJakartaSans.ttf").read_bytes()).decode("ascii"), 1)
    library = assets.joinpath("d3.LICENSE").read_text(encoding="utf-8")
    library = "/*\n" + library + "\n*/\n" + assets.joinpath("d3.min.js").read_text(encoding="utf-8")
    return template.replace("/* D3_LIBRARY */", library, 1).replace("/* GRAPH_DATA */", payload, 1)

def write_reports(root, reports):
    markdown, html = reports
    write_atomic(root / ".soul" / "soul-ghost.png", asset_root().joinpath("soul-ghost.png").read_bytes())
    write_atomic(root / ".soul" / "SOUL_REPORT.md", markdown)
    write_atomic(root / ".soul" / "soul.html", html)
