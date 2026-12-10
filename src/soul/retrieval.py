"""Graph traversal and exact cl100k_base context budgets."""

from functools import lru_cache
import re

import tiktoken
from tiktoken.load import load_tiktoken_bpe

from .db import SoulError, findings, governing_rules, normalize_path, rows, scopes
from .resources import asset_root

@lru_cache(maxsize=1)
def encoding():
    with_vocab = asset_root().joinpath("cl100k_base.tiktoken")
    # The wheel includes the official vocabulary for offline use.
    from importlib.resources import as_file

    with as_file(with_vocab) as path:
        ranks = load_tiktoken_bpe(
            str(path), expected_hash="223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7"
        )
    return tiktoken.Encoding(
        name="cl100k_base",
        pat_str=r"'(?i:[sdmt]|ll|ve|re)|[^\r\n\p{L}\p{N}]?+\p{L}++|\p{N}{1,3}+| ?[^\s\p{L}\p{N}]++[\r\n]*+|\s++$|\s*[\r\n]|\s+(?!\S)|\s",
        mergeable_ranks=ranks,
        special_tokens={"<|endoftext|>": 100257, "<|fim_prefix|>": 100258,
                        "<|fim_middle|>": 100259, "<|fim_suffix|>": 100260,
                        "<|endofprompt|>": 100276},
    )

def tokens(text):
    return len(encoding().encode_ordinary(text))

def rule_line(rule):
    return f"- [{rule['id']}] {rule['text']}"

def anchors(db):
    return "\n".join(rule_line(rule) for rule in governing_rules(db, ["global"]) if rule["pinned"])

def terms(text):
    return set(re.findall(r"[a-z0-9]+", text.lower()))

def matching_skills(db, intent):
    skills = rows(db, """
        MATCH (p:Project {id:'project'})
        OPTIONAL MATCH (p)-[:USES_TECH]->(t:TechStack)
        WITH collect(t.name) AS stack
        MATCH (s:Skill)
        OPTIONAL MATCH (s)-[:APPLIES_TO]->(allowed:TechStack)
        WITH s, stack, collect(allowed.name) AS applicability
        WHERE size(applicability)=0 OR any(tech IN applicability WHERE tech IN stack)
        RETURN s.id AS id, s.name AS name, s.intent AS intent, s.origin AS origin,
               size(applicability) AS specificity
        ORDER BY name, id
    """)
    words = terms(intent)
    ranked = []
    for skill in skills:
        name = terms(skill["name"])
        score = 4 * len(words & name) + len(words & terms(skill["intent"]))
        if score:
            ranked.append((score, skill))
    ranked.sort(key=lambda item: (-item[0], -item[1]["specificity"], item[1]["id"]))
    if ranked:
        return [skill for _, skill in ranked[:3]]
    return [skill for skill in skills if skill["id"] == "builtin:verify-proof"]

DOCUMENT_STOP_WORDS = frozenset("a an the and or to of in on for with from is it this that use using implement add feature docs md project".split())


def excerpt(text, limit=100):
    """Return a bounded excerpt, preserving complete Unicode characters."""
    encoded = encoding().encode_ordinary(text.strip())
    if len(encoded) <= limit:
        return text.strip()
    suffix = " [excerpt]"
    prefix = encoding().decode_bytes(encoded[:max(0, limit - tokens(suffix))])
    return prefix.decode("utf-8", errors="ignore").rstrip() + suffix


def matching_documents(db, intent, target_path=""):
    """Rank indexed project document sections against the task and optional path."""
    target = normalize_path(target_path)
    query_terms = terms(intent) - DOCUMENT_STOP_WORDS
    if not query_terms and not target:
        return []
    sections = rows(db, """
        MATCH (d:Document)-[:HAS_SECTION]->(section:DocSection)
        RETURN d.path AS path, d.title AS title, d.kind AS kind,
               section.heading AS heading, section.text AS text
    """)
    ranked = []
    for section in sections:
        path = section["path"]
        path_match = bool(target and (path == target or path.startswith(target + "/")
                                      or target.startswith(path + "/")))
        heading_terms = terms(f"{path} {section['title']} {section['heading']}")
        body_terms = terms(section["text"])
        overlap = len(query_terms & heading_terms)
        body_overlap = len(query_terms & body_terms)
        score = (20 if path_match else 0) + 4 * overlap + body_overlap
        if path_match or overlap >= 1 or body_overlap >= 2:
            ranked.append((score, section))
    ranked.sort(key=lambda item: (-item[0], item[1]["path"], item[1]["heading"]))
    selected = []
    per_document = {}
    for _, section in ranked:
        count = per_document.get(section["path"], 0)
        if count >= 2:
            continue
        selected.append(section)
        per_document[section["path"]] = count + 1
        if len(selected) == 2:
            break
    return selected

def task_context(db, intent, target_path="", token_budget=1000):
    if token_budget <= 0:
        raise SoulError("Token budget must be positive.")
    target = normalize_path(target_path)
    rules = governing_rules(db, scopes(target))
    parts = ["## Soul rules", *(rule_line(rule) for rule in rules)]
    known_rules = {rule["id"] for rule in rules}
    used = tokens("\n".join(parts))
    if used > token_budget:
        raise SoulError(f"Applicable Soul rules require {used} tokens. Increase the budget from {token_budget}.")

    def append(*lines):
        if tokens("\n".join([*parts, *lines])) > token_budget:
            return False
        parts.extend(lines)
        return True

    documents = matching_documents(db, intent, target)
    document_paths = sorted({document["path"] for document in documents})
    header = "\n## Prior findings"
    seen_findings = set()
    for finding in findings(db, [target, *document_paths])[:3]:
        if finding["summary"] in seen_findings:
            continue
        seen_findings.add(finding["summary"])
        if append(*([header] if header else []), f"- {finding['target']}: {excerpt(finding['summary'], 80)}"):
            header = ""

    for skill in matching_skills(db, intent):
        steps = rows(db, """
            MATCH (:Skill {id:$id})-[h:HAS_STEP]->(s:Step)
            OPTIONAL MATCH (s)-[:ENFORCES]->(r:SoulRule)
            WITH h, s, r ORDER BY r.id
            RETURN h.order AS position, s.instruction AS instruction,
                   s.tool_hint AS hint, collect(r{.id,.text,.scope}) AS rules
            ORDER BY position
        """, id=skill["id"])
        heading = f"\n## {skill['name']}"
        for step in steps:
            related_rules = [r for r in step["rules"] if r and r["id"] not in known_rules]
            body = f"{step['position']}. {step['instruction']}"
            if step["hint"] and step["hint"] not in body:
                body += f"\n   Tool hint: {step['hint']}"
            if not append(*([heading] if heading else []), body,
                          *(f"   Enforces {rule_line(rule)}" for rule in related_rules)):
                append(f"\n[{skill['name']}: remaining steps omitted for token budget]")
                break
            heading = ""
            known_rules.update(rule["id"] for rule in related_rules)

    failures = rows(db, """
        MATCH (s:SubTask)-[:FAILED_WITH]->(a:FailedAttempt)
        WHERE $target <> '' AND (s.target_path=$target OR s.target_path STARTS WITH $target + '/')
        RETURN DISTINCT a.action_sig AS action, a.error_msg AS error, a.hit_count AS hits
        ORDER BY hits DESC, action LIMIT 10
    """, target=target)
    header = "\n## Prior failed attempts"
    for failure in failures:
        line = f"- {failure['action']} ({failure['hits']}): {failure['error']}"
        if failure["hits"] >= 2:
            line += " [Circuit breaker: change strategy.]"
        if append(*([header] if header else []), line):
            header = ""
    # Document excerpts supplement procedures instead of consuming their budget.
    header = "\n## Relevant project documents"
    for document in documents:
        line = f"- [{document['path']}#{document['heading']}] {excerpt(document['text'])}"
        if append(*([header] if header else []), line):
            header = ""
    return "\n".join(parts)

def raw_markdown(db):
    docs = rows(db, """
        MATCH (s:Source) RETURN s.raw AS text ORDER BY s.namespace, s.path
    """)
    return "\n\n".join(doc["text"] for doc in docs)
