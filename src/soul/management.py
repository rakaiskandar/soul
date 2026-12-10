"""Manage graph-owned rules and persona configuration."""

from .db import SoulError, attach_rule, normalize_path, personas, required, rows, stamp

def list_rules(db, include_retired=False, rule_id=None):
    return rows(db, """
        MATCH (r:SoulRule)
        WHERE ($id IS NULL OR r.id=$id) AND ($all OR coalesce(r.active,true))
        RETURN r.id AS id, r.text AS text, r.scope AS scope, r.category AS category,
               r.pinned AS pinned, r.source AS source, coalesce(r.active,true) AS active,
               coalesce(r.revision,1) AS revision, r.updated_at AS updated_at, r.retired_at AS retired_at
        ORDER BY active DESC, pinned DESC, scope, id
    """, id=rule_id, all=include_retired)

def get_rule(db, rule_id):
    result = list_rules(db, include_retired=True, rule_id=rule_id)
    if not result:
        raise SoulError(f"Unknown rule {rule_id!r}. List rules to see available IDs.")
    return dict(result[0])

def rule_history(db, rule_id):
    return {"current": get_rule(db, rule_id), "previous": rows(db, """
        MATCH (:SoulRule {id:$id})-[:HAD_REVISION]->(v:RuleRevision)
        RETURN v.revision AS revision, v.text AS text, v.scope AS scope,
               v.updated_at AS updated_at, v.superseded_at AS superseded_at
        ORDER BY revision DESC
    """, id=rule_id)}

def editable_rule(db, rule_id):
    current = get_rule(db, rule_id)
    if current["pinned"]:
        raise SoulError(f"Rule {rule_id!r} is a pinned starter rule.")
    if current["source"] or current["category"] != "custom":
        raise SoulError(f"Rule {rule_id!r} comes from {current['source']}. Edit its source and recompile it.")
    return current

def edit_rule(db, rule_id, *, text=None, scope=None):
    if text is None and scope is None:
        raise SoulError("Supply rule text or a new scope.")
    current = editable_rule(db, rule_id)
    if not current["active"]:
        raise SoulError(f"Rule {rule_id!r} is retired. Add a new rule for future tasks.")
    text = current["text"] if text is None else required(text, "Rule text")
    scope = current["scope"] if scope is None else normalize_path(scope) or "."
    if scope == "@reference":
        raise SoulError("Choose global or a project-relative directory for the rule scope.")
    if (text, scope) == (current["text"], current["scope"]):
        return current
    rows(db, """
        MATCH (r:SoulRule {id:$id})
        CREATE (r)-[:HAD_REVISION]->(:RuleRevision {
            id:$archive, rule_id:$id, revision:$revision, text:r.text,
            scope:r.scope, updated_at:r.updated_at, superseded_at:$now
        })
        SET r.text=$text, r.scope=$scope, r.revision=$revision+1, r.updated_at=$now
    """, id=rule_id, archive=f"{rule_id}@{current['revision']}", revision=current["revision"],
        text=text, scope=scope, now=stamp())
    if scope != current["scope"]:
        rows(db, "MATCH ()-[link:GOVERNED_BY|INHERITS]->(:SoulRule {id:$id}) DELETE link", id=rule_id)
        attach_rule(db, rule_id, scope)
    return get_rule(db, rule_id)

def retire_rule(db, rule_id):
    current = editable_rule(db, rule_id)
    if current["active"]:
        rows(db, """
            MATCH (r:SoulRule {id:$id}) SET r.active=false, r.retired_at=$now
        """, id=rule_id, now=stamp())
    return get_rule(db, rule_id)

def activate_rule(db, rule_id):
    current = editable_rule(db, rule_id)
    if not current["active"]:
        rows(db, """
            MATCH (r:SoulRule {id:$id}) SET r.active=true, r.retired_at=null
        """, id=rule_id)
        attach_rule(db, rule_id, current["scope"])
    return get_rule(db, rule_id)

def persona_rule_ids(db, rule_ids):
    ids = sorted({required(rule_id, "Rule ID") for rule_id in rule_ids})
    found = {row["id"] for row in rows(db, """
        MATCH (r:SoulRule) WHERE r.id IN $ids AND coalesce(r.active,true)
        RETURN r.id AS id
    """, ids=ids)}
    missing = set(ids) - found
    if missing:
        raise SoulError(f"Unknown or retired rule IDs: {', '.join(sorted(missing))}.")
    return ids

def persona_tools(tools):
    return list(dict.fromkeys(required(tool, "Tool name") for tool in tools))

def replace_persona_rules(db, role, rule_ids):
    rows(db, "MATCH (:Persona {role:$role})-[link:REQUIRES_RULE]->() DELETE link", role=role)
    rows(db, """
        MATCH (p:Persona {role:$role})
        UNWIND $ids AS id MATCH (r:SoulRule {id:id})
        MERGE (p)-[:REQUIRES_RULE]->(r)
    """, role=role, ids=rule_ids)

def add_persona(db, role, lens, allowed_tools=(), rule_ids=()):
    role = required(" ".join(role.split()), "Persona role")
    if personas(db, role):
        raise SoulError(f"Persona {role!r} already exists. Edit it instead.")
    ids = persona_rule_ids(db, rule_ids)
    rows(db, """
        CREATE (p:Persona {role:$role, lens:$lens, allowed_tools:$tools, revision:1, active:true})
        WITH p MATCH (:Project)-[:GOVERNED_BY]->(r:SoulRule)
        WHERE coalesce(r.active,true)
        MERGE (p)-[:INHERITS]->(r)
    """, role=role, lens=required(lens, "Persona lens"), tools=persona_tools(allowed_tools))
    replace_persona_rules(db, role, ids)
    return dict(personas(db, role)[0])

def edit_persona(db, role, *, lens=None, allowed_tools=None, rule_ids=None):
    matches = personas(db, required(role, "Persona role"))
    if not matches:
        raise SoulError(f"Unknown persona {role!r}. List personas to see available roles.")
    current = dict(matches[0])
    if lens is None and allowed_tools is None and rule_ids is None:
        raise SoulError("Supply a lens, tool list, or rule list.")
    role = current["role"]
    lens = current["lens"] if lens is None else required(lens, "Persona lens")
    tools = current["allowed_tools"] if allowed_tools is None else persona_tools(allowed_tools)
    ids = current["rule_ids"] if rule_ids is None else persona_rule_ids(db, rule_ids)
    if (lens, tools, ids) == (current["lens"], current["allowed_tools"], current["rule_ids"]):
        return current
    rows(db, """
        MATCH (s:SubTask)-[:USES_PERSONA]->(p:Persona {role:$role})
        WHERE s.persona_revision IS NULL
        SET s.persona_revision=$revision, s.persona_lens=p.lens, s.persona_tools=p.allowed_tools
    """, role=role, revision=current["revision"])
    rows(db, """
        MATCH (p:Persona {role:$role})
        SET p.lens=$lens, p.allowed_tools=$tools, p.revision=$revision
    """, role=role, lens=lens, tools=tools, revision=current["revision"] + 1)
    if ids != current["rule_ids"]:
        replace_persona_rules(db, role, ids)
    return dict(personas(db, role)[0])
