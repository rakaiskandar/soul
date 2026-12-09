"""Graph traversal and exact cl100k_base context budgets."""

from functools import lru_cache
from importlib.resources import files
import re

import tiktoken
from tiktoken.load import load_tiktoken_bpe

from .db import SoulError, findings, governing_rules, normalize_path, rows, scopes

@lru_cache(maxsize=1)
def encoding():
    with_vocab = files("soul").joinpath("assets", "cl100k_base.tiktoken")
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

    header = "\n## Prior findings"
    for finding in findings(db, [target]):
        if append(*([header] if header else []), f"- {finding['target']}: {finding['summary']}"):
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
    return "\n".join(parts)

def raw_markdown(db):
    docs = rows(db, """
        MATCH (s:Source) RETURN s.raw AS text ORDER BY s.namespace, s.path
    """)
    return "\n\n".join(doc["text"] for doc in docs)
