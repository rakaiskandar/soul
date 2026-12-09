"""Snapshot reporting and an offline interactive D3 graph."""

from collections import Counter
from importlib.resources import files
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .db import graph_snapshot, governing_rules
from .retrieval import anchors, matching_skills, raw_markdown, task_context, tokens

REPORT_INTENT = "implement feature and verify test"

def write_atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = path.stat().st_mode if path.exists() else None
    with NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8", newline="\n") as handle:
        temporary = Path(handle.name)
        try:
            handle.write(text)
            handle.close()
            if mode is not None:
                temporary.chmod(mode)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

def metrics(db, snapshot=None):
    nodes, edges = graph_snapshot(db) if snapshot is None else snapshot
    raw = tokens(raw_markdown(db))
    context = tokens(task_context(db, REPORT_INTENT, token_budget=2**31 - 1))
    pinned = tokens(anchors(db))
    return {
        "nodes": dict(sorted(Counter(n["label"] for n in nodes).items())),
        "edges": dict(sorted(Counter(e["type"] for e in edges).items())),
        "raw": raw, "context": context, "anchors": pinned,
        "reduction": 100 * (raw - context) / raw if raw else None,
    }

def render_reports(db):
    snapshot = graph_snapshot(db)
    stats = metrics(db, snapshot)
    rules = governing_rules(db, sorted({n["data"]["scope"] for n in snapshot[0]
                                        if n["label"] == "SoulRule"}))
    skills = matching_skills(db, REPORT_INTENT)
    markdown = [
        "# Soul graph report", "",
        f"- Nodes: {sum(stats['nodes'].values())}",
        f"- Relationships: {sum(stats['edges'].values())}",
        f"- Compiled Markdown: {stats['raw']:,} tokens",
        f"- Pinned anchors: {stats['anchors']:,} tokens",
        f"- Routed context for `{REPORT_INTENT}`: {stats['context']:,} tokens",
    ]
    if stats["reduction"] is not None:
        difference = stats["raw"] - stats["context"]
        markdown.append(f"- Routed context difference: {difference:+,} tokens saved ({stats['reduction']:+.2f}%)")
    markdown.extend(["", "Counts use cl100k_base over each complete payload.",
                     "", "## Active rules", ""])
    markdown.extend(f"- **{r['scope']}** · `{r['id']}` · {r['text']}" for r in rules)
    markdown.extend(["", "## Matched skills", ""])
    markdown.extend(f"- **{s['name']}** · {s['origin']}" for s in skills)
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
    assets = files("soul").joinpath("assets")
    template = assets.joinpath("viewer.html").read_text(encoding="utf-8")
    library = assets.joinpath("d3.LICENSE").read_text(encoding="utf-8")
    library = "/*\n" + library + "\n*/\n" + assets.joinpath("d3.min.js").read_text(encoding="utf-8")
    return template.replace("/* D3_LIBRARY */", library, 1).replace("/* GRAPH_DATA */", payload, 1)

def write_reports(root, reports):
    markdown, html = reports
    write_atomic(root / ".soul" / "SOUL_REPORT.md", markdown)
    write_atomic(root / ".soul" / "soul.html", html)
