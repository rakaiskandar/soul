"""Single-file Relate transactions and graph operations."""

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
from uuid import uuid4

import relate
from filelock import FileLock

from .defaults import PERSONAS, PREVIOUS_REPOSITORY_BOUNDARIES, RULES, SKILLS

DB_PATH = Path(".soul/graph.rl")
INDEXES = {
    "Project": "id", "TechStack": "name", "SoulRule": "id",
    "Directory": "path", "Persona": "role", "Skill": "id", "Step": "id",
    "SubTask": "id", "Finding": "target_path", "FailedAttempt": "action_sig",
    "Decision": "id", "Source": "id", "Document": "path", "DocSection": "id",
    "File": "path", "Symbol": "name", "RuleRevision": "rule_id",
}

class SoulError(ValueError):
    """An actionable graph or input error."""


@contextmanager
def open_db(db_path: Path, *, create: bool = False):
    """Serialize Soul clients across processes for the entire Relate lease."""
    path = Path(db_path).resolve()
    if not create and not path.is_file():
        raise SoulError(f"No Soul graph at {path}. Run soul init first.")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Keep this lock file in place. Unlinking it can split waiting processes
    # across two inodes on Unix.
    with FileLock(str(path) + ".soul.lock", timeout=60):
        try:
            connection = relate.connect(str(path))
        except relate.Error as exc:
            if "unsupported snapshot version" in str(exc).lower():
                raise SoulError(
                    "This graph was written by an incompatible Relate version. "
                    "Open it with the Soul installation that created it; all clients sharing "
                    "a graph must use the same supported storage-engine version."
                ) from exc
            raise
        try:
            if create:
                for label, key in INDEXES.items():
                    connection.execute(
                        f"CREATE INDEX soul_{label.lower()} IF NOT EXISTS FOR (n:{label}) ON (n.{key})"
                    )
            connection.autocommit = False
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

def rows(db, query, **params):
    return db.execute(query, params).data()

def seed(db, root: Path, stack: list[str]):
    rows(db, """
        MERGE (p:Project {id:'project'})
        SET p.name=$name, p.root_path='.'
        MERGE (d:Directory {path:'.'})
        MERGE (p)-[:CONTAINS]->(d)
    """, name=root.name)
    rows(db, "MATCH (:Project {id:'project'})-[r:USES_TECH]->() DELETE r")
    rows(db, """
        MATCH (p:Project {id:'project'})
        UNWIND $stack AS name MERGE (t:TechStack {name:name})
        MERGE (p)-[:USES_TECH]->(t)
    """, stack=stack)
    # Refresh the known prior package default while keeping its graph identity.
    rows(db, """
        MATCH (r:SoulRule {id:'repository-boundaries', pinned:true, source:''})
        WHERE r.text=$previous SET r.text=$current
    """, previous=PREVIOUS_REPOSITORY_BOUNDARIES, current=RULES["repository-boundaries"][1])
    for rule_id, (category, text) in RULES.items():
        add_rule(db, text, "global", category=category, rule_id=rule_id, pinned=True)
    for role, (lens, tools) in PERSONAS.items():
        rows(db, """
            MERGE (p:Persona {role:$role})
            ON CREATE SET p.lens=$lens, p.allowed_tools=$tools, p.revision=1, p.active=true
            WITH p MATCH (r:SoulRule {pinned:true})
            MERGE (p)-[:INHERITS]->(r)
        """, role=role, lens=lens, tools=tools)
    for name, (intent, steps) in SKILLS.items():
        save_skill(db, f"builtin:{name}", name, intent, "builtin", "", [], [
            {"instruction": instruction, "tool_hint": hint, "refs": [], "rules": [rule]}
            for instruction, hint, rule in steps
        ])

def normalize_path(path: str) -> str:
    path = path.strip().replace("\\", "/")
    if path.startswith("/") or ":" in path.split("/")[0]:
        raise SoulError("Use a project-relative path.")
    parts = [part for part in path.split("/") if part and part != "."]
    if ".." in parts:
        raise SoulError("Project-relative paths cannot contain '..'.")
    return "/".join(parts)

def scopes(target: str) -> list[str]:
    parts = normalize_path(target).split("/")
    return ["global", ".", *("/".join(parts[:i]) for i in range(1, len(parts) + 1) if parts[0])]

def add_rule(db, text, scope, *, category="custom", rule_id=None, pinned=False, source=""):
    text = required(text, "Rule text")
    scope = normalize_path(scope) or "."
    if scope == "@reference" and not source:
        raise SoulError("Choose global or a project-relative directory for the rule scope.")
    if rule_id is None:
        rule_id = "rule-" + sha256(f"{source}\0{scope}\0{text}".encode()).hexdigest()[:24]
        if category == "custom":
            existing = rows(db, """
                MATCH (r:SoulRule {text:$text, scope:$scope, category:'custom'})
                WHERE coalesce(r.active,true) RETURN r.id AS id ORDER BY r.id LIMIT 1
            """, text=text, scope=scope)
            if existing:
                return existing[0]["id"]
            if rows(db, "MATCH (r:SoulRule {id:$id}) RETURN r.id AS id", id=rule_id):
                rule_id = "rule-" + uuid4().hex
    rows(db, """
        MERGE (r:SoulRule {id:$id})
        ON CREATE SET r.text=$text, r.scope=$scope, r.category=$category,
                      r.immutable=true, r.pinned=$pinned, r.source=$source,
                      r.updated_at=$updated_at
    """, id=rule_id, text=text, scope=scope, category=category, pinned=pinned, source=source,
        updated_at=stamp() if category == "custom" else None)
    attach_rule(db, rule_id, scope)
    return rule_id


def attach_rule(db, rule_id, scope):
    if scope == "global":
        rows(db, """
            MATCH (p:Project {id:'project'}), (r:SoulRule {id:$id})
            MERGE (p)-[:GOVERNED_BY]->(r)
            WITH r MATCH (persona:Persona) MERGE (persona)-[:INHERITS]->(r)
        """, id=rule_id)
    elif scope != "@reference":
        save_directory(db, scope)
        rows(db, """
            MATCH (d:Directory {path:$scope}), (r:SoulRule {id:$id})
            MERGE (d)-[:GOVERNED_BY]->(r)
        """, id=rule_id, scope=scope)


def save_directory(db, directory):
    path = PurePosixPath(directory)
    chain = [parent.as_posix() for parent in reversed(path.parents)] + [path.as_posix()]
    rows(db, "MERGE (:Directory {path:$path})", path=directory)
    rows(db, """
        UNWIND $links AS link
        MERGE (p:Directory {path:link[0]}) MERGE (d:Directory {path:link[1]})
        MERGE (p)-[:CONTAINS]->(d)
    """, links=[list(link) for link in zip(chain, chain[1:])])

def save_skill(db, skill_id, name, intent, origin, source, stack, steps):
    rows(db, """
        MERGE (s:Skill {id:$id})
        SET s.name=$name, s.intent=$intent, s.origin=$origin, s.source=$source,
            s.tech=$stack
    """, id=skill_id, name=name, intent=intent, origin=origin, source=source, stack=stack)
    rows(db, """
        MATCH (:Skill {id:$id})-[r:APPLIES_TO]->() DELETE r
    """, id=skill_id)
    rows(db, """
        MATCH (s:Skill {id:$id})
        UNWIND $stack AS name MERGE (t:TechStack {name:name})
        MERGE (s)-[:APPLIES_TO]->(t)
    """, id=skill_id, stack=stack)
    rows(db, """
        MATCH (:Skill {id:$id})-[:HAS_STEP]->(s:Step) DETACH DELETE s
    """, id=skill_id)
    rows(db, """
        MATCH (s:Skill {id:$id})
        UNWIND $steps AS step
        CREATE (n:Step {id:step.id, instruction:step.instruction, tool_hint:step.tool_hint,
                        refs:step.refs, source:$source})
        CREATE (s)-[:HAS_STEP {order:step.order}]->(n)
        WITH n, step UNWIND step.rules AS rule
        MATCH (r:SoulRule {id:rule}) MERGE (n)-[:ENFORCES]->(r)
    """, id=skill_id, source=source, steps=[
        dict(step, id=f"{skill_id}:{order}", order=order)
        for order, step in enumerate(steps, 1)
    ])

def project_root(start: Path | None = None) -> Path:
    start = (start or Path.cwd()).resolve()
    for path in (start, *start.parents):
        if (path / DB_PATH).is_file() or (path / ".git").exists():
            return path
    return start

def graph_snapshot(db):
    nodes = rows(db, """
        MATCH (n) RETURN elementId(n) AS id, labels(n)[0] AS label, properties(n) AS data
        ORDER BY label, id
    """)
    edges = rows(db, """
        MATCH (a)-[r]->(b)
        RETURN elementId(a) AS source, elementId(b) AS target, type(r) AS type,
            properties(r) AS data
        ORDER BY source, target, type
    """)
    return nodes, edges

def resolve_nodes(db, target):
    return rows(db, """
        MATCH (n)
        WHERE n.id=$target OR n.name=$target OR n.role=$target OR n.path=$target
        RETURN elementId(n) AS id, labels(n)[0] AS label, properties(n) AS data
        ORDER BY label, id
    """, target=target.replace("\\", "/"))

def shortest_path(db, start, end):
    from_nodes, to_nodes = resolve_nodes(db, start), resolve_nodes(db, end)
    if not from_nodes or not to_nodes:
        raise SoulError(f"Unknown graph target: {start if not from_nodes else end}")
    start_ids, end_ids = {n["id"] for n in from_nodes}, {n["id"] for n in to_nodes}
    for node in from_nodes:
        if node["id"] in end_ids:
            return {"nodes": [node["data"]], "labels": [node["label"]], "edges": []}
    result = rows(db, """
        MATCH (a), (b)
        WHERE elementId(a) IN $start AND elementId(b) IN $end
        MATCH p=shortestPath((a)-[*]-(b))
        RETURN [n IN nodes(p) | properties(n)] AS nodes,
            [n IN nodes(p) | labels(n)[0]] AS labels,
            [r IN relationships(p) | type(r)] AS edges
        ORDER BY length(p), elementId(a), elementId(b) LIMIT 1
    """, start=sorted(start_ids), end=sorted(end_ids))
    return result[0] if result else None

def explain_target(db, target):
    target = normalize_path(target)
    matches = resolve_nodes(db, target)
    links = rows(db, """
        MATCH (n)-[r]-(m) WHERE elementId(n) IN $ids
        RETURN DISTINCT type(r) AS relation, labels(m)[0] AS label, properties(m) AS data
        ORDER BY relation, label
    """, ids=[node["id"] for node in matches])
    symbol_paths = [n["data"]["path"] for n in matches if n["label"] == "Symbol"]
    paths = symbol_paths or [target]
    governing_scopes = sorted({scope for path in paths for scope in scopes(path)})
    return {"matches": [dict(label=n["label"], **n["data"]) for n in matches],
            "neighbors": links, "rules": governing_rules(db, governing_scopes),
            "findings": findings(db, paths)}

def governing_rules(db, scope_names, *, role=None):
    rules = rows(db, """
        MATCH ()-[:GOVERNED_BY]->(r:SoulRule)
        WHERE r.scope IN $scopes AND coalesce(r.active,true)
        RETURN DISTINCT r.id AS id, r.text AS text, r.scope AS scope, r.pinned AS pinned
        ORDER BY pinned DESC, scope, id
    """, scopes=scope_names)
    if role is not None:
        additional = rows(db, """
            MATCH (:Persona {role:$role})-[:REQUIRES_RULE]->(r:SoulRule)
            WHERE coalesce(r.active,true)
            RETURN DISTINCT r.id AS id, r.text AS text, r.scope AS scope, r.pinned AS pinned
            ORDER BY scope, id
        """, role=role)
        known = {rule["id"] for rule in rules}
        rules.extend(rule for rule in additional if rule["id"] not in known)
    return rules


def findings(db, paths):
    if not any(paths):
        return []
    return rows(db, """
        MATCH (:SubTask)-[:PRODUCED]->(f:Finding)
        WHERE any(path IN $paths WHERE path <> '' AND
                (f.target_path = path OR f.target_path STARTS WITH path + '/'
                 OR (f.target_path <> '' AND path STARTS WITH f.target_path + '/')))
        WITH f.target_path AS target, f.summary AS summary, max(f.created_at) AS created
        RETURN target, summary, created
        ORDER BY CASE WHEN target IN $paths THEN 0 ELSE 1 END,
                 created DESC, target, summary LIMIT 30
    """, paths=paths)


def decisions(db, paths):
    if not any(paths):
        return []
    return rows(db, """
        MATCH (s:SubTask)-[:DECIDED]->(d:Decision)
        WHERE any(path IN $paths WHERE path <> '' AND
                (s.target_path = path OR s.target_path STARTS WITH path + '/'
                 OR (s.target_path <> '' AND path STARTS WITH s.target_path + '/')))
        WITH s.target_path AS target, d.rationale AS rationale,
             d.alternatives AS alternatives, max(d.created_at) AS created
        RETURN target, rationale, alternatives, created
        ORDER BY CASE WHEN target IN $paths THEN 0 ELSE 1 END,
                 created DESC, target, rationale, alternatives LIMIT 30
    """, paths=paths)

def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")

def personas(db, role=None, *, include_inactive=False):
    return rows(db, """
        MATCH (p:Persona)
        WHERE ($role IS NULL OR toLower(p.role)=toLower($role))
          AND ($all OR coalesce(p.active,true))
        OPTIONAL MATCH (p)-[:REQUIRES_RULE]->(r:SoulRule)
        WITH p, r ORDER BY r.id
        RETURN p.role AS role, p.lens AS lens, p.allowed_tools AS allowed_tools,
               coalesce(p.revision,1) AS revision, collect(r.id) AS rule_ids,
               coalesce(p.active,true) AS active
        ORDER BY role
    """, role=" ".join(role.split()) if role is not None else None, all=include_inactive)


def dispatch(db, role, goal, target_path, token_budget=1000):
    matches = personas(db, role)
    if not matches:
        raise SoulError(f"Unknown persona {role!r}. List personas to see available roles.")
    persona = matches[0]
    role = persona["role"]
    goal = required(goal, "Goal")
    target_path = normalize_path(target_path)
    subtask = uuid4().hex
    rules = governing_rules(db, scopes(target_path), role=role)
    from .retrieval import handoff_context

    context = handoff_context(db, subtask, persona, rules, target_path, token_budget)
    rows(db, """
        MATCH (p:Persona {role:$role})
        CREATE (s:SubTask {id:$id, role:$role, goal:$goal, target_path:$path,
                          status:'dispatched', created_at:$stamp, persona_revision:$revision,
                          persona_lens:$lens, persona_tools:$tools,
                          rules_snapshot:$rules})-[:USES_PERSONA]->(p)
    """, role=role, id=subtask, goal=goal, path=target_path, stamp=stamp(),
        revision=persona["revision"], lens=persona["lens"], tools=persona["allowed_tools"],
        rules=json.dumps(rules, ensure_ascii=False))
    return context


def required(value, label):
    value = value.strip()
    if not value:
        raise SoulError(f"{label} cannot be empty.")
    return value

def require_subtask(result, subtask_id):
    if not result:
        raise SoulError(f"Unknown subtask {subtask_id!r}. Dispatch it first.")
    return dict(result[0])

def record_finding(db, subtask_id, target_path, summary):
    result = rows(db, """
        MATCH (s:SubTask {id:$id})
        CREATE (s)-[:PRODUCED]->(:Finding {id:$finding, target_path:$path,
            summary:$summary, created_at:$stamp})
        RETURN $finding AS finding_id
    """, id=subtask_id, finding=uuid4().hex, path=normalize_path(target_path),
        summary=required(summary, "Summary"), stamp=stamp())
    return require_subtask(result, subtask_id)

def log_failed_attempt(db, subtask_id, action_sig, error_msg):
    result = rows(db, """
        MATCH (s:SubTask {id:$id})
        MERGE (a:FailedAttempt {action_sig:$signature})
        ON CREATE SET a.hit_count=0
        SET a.hit_count=a.hit_count+1, a.error_msg=$error
        MERGE (s)-[:FAILED_WITH]->(a)
        RETURN a.hit_count AS hit_count
    """, id=subtask_id, signature=required(action_sig, "Action signature"),
        error=required(error_msg, "Error"))
    data = require_subtask(result, subtask_id)
    if data["hit_count"] >= 2:
        data["warning"] = "CIRCUIT BREAKER: Stop. Do not repeat this action. Gather new evidence and choose a different strategy."
    return data

def record_decision(db, subtask_id, rationale, alternatives):
    result = rows(db, """
        MATCH (s:SubTask {id:$id})
        CREATE (s)-[:DECIDED]->(:Decision {id:$decision, rationale:$rationale,
            alternatives:$alternatives, created_at:$stamp})
        RETURN $decision AS decision_id
    """, id=subtask_id, decision=uuid4().hex, rationale=required(rationale, "Rationale"),
        alternatives=required(alternatives, "Alternatives"), stamp=stamp())
    return require_subtask(result, subtask_id)
