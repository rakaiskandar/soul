"""Editable project personas and custom rules stored in .soul/config.json."""

import json
from pathlib import Path

from . import db, management
from .report import write_atomic

CONFIG_PATH = Path(".soul/config.json")
CONFIG_VERSION = 1

def _snapshot_persona(persona):
    return {key: persona[key] for key in ("role", "lens", "allowed_tools", "rule_ids", "revision", "active")}

def _graph_config(connection):
    personas = db.personas(connection, include_inactive=True)
    rules = db.rows(connection, """
        MATCH (r:SoulRule)
        WHERE r.category='custom' AND coalesce(r.source,'')=''
        RETURN r.id AS id, r.text AS text, r.scope AS scope,
               coalesce(r.active,true) AS active, coalesce(r.revision,1) AS revision
        ORDER BY r.id
    """)
    for rule in rules:
        rule["history"] = management.rule_history(connection, rule["id"])["previous"]
    return {
        "version": CONFIG_VERSION,
        "personas": [{**_snapshot_persona(persona), "history": []} for persona in personas],
        "rules": rules,
    }

def load_config(root: Path):
    path = root / CONFIG_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise db.SoulError(f"Cannot read {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("version") != CONFIG_VERSION:
        raise db.SoulError(f"{path} must be a Soul project config with version {CONFIG_VERSION}.")
    for key in ("personas", "rules"):
        if not isinstance(data.get(key), list):
            raise db.SoulError(f"{path}: '{key}' must be a list.")
    return data

def _write_config(root: Path, data):
    path = root / CONFIG_PATH
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if not path.exists() or path.read_text(encoding="utf-8-sig") != text:
        write_atomic(path, text)

def _history(entry, snapshot):
    history = entry.setdefault("history", [])
    if not history or history[-1] != snapshot:
        history.append(snapshot)

def _validate_list(data, key, identity):
    values = data[key]
    seen = set()
    for item in values:
        if not isinstance(item, dict):
            raise db.SoulError(f".soul/config.json: each {key[:-1]} must be an object.")
        history = item.get("history", [])
        if not isinstance(history, list) or not all(isinstance(entry, dict) for entry in history):
            raise db.SoulError(f".soul/config.json: {key} history must be a list of objects.")
        name = item.get(identity)
        if not isinstance(name, str) or not name.strip():
            if key == "rules" and identity == "id" and name is None:
                continue
            raise db.SoulError(f".soul/config.json: each {key[:-1]} requires '{identity}'.")
        normalized = " ".join(name.split()).casefold()
        if normalized in seen:
            raise db.SoulError(f".soul/config.json: duplicate {key[:-1]} {name!r}.")
        seen.add(normalized)

def _rule_snapshot(rule):
    return {key: rule[key] for key in ("id", "text", "scope", "active", "revision")}

def sync_project_config(connection, root: Path, data=None):
    """Seed config from an existing graph, then reconcile graph-owned records from JSON."""
    root = Path(root).resolve()
    path = root / CONFIG_PATH
    if data is None:
        data = load_config(root) if path.exists() else _graph_config(connection)

    _validate_list(data, "rules", "id")
    _validate_list(data, "personas", "role")
    configured_rules = data["rules"]
    existing_rules = {
        rule["id"]: rule for rule in db.rows(connection, """
            MATCH (r:SoulRule)
            WHERE r.category='custom' AND coalesce(r.source,'')=''
            RETURN r.id AS id, r.text AS text, r.scope AS scope,
                   coalesce(r.active,true) AS active, coalesce(r.revision,1) AS revision
        """)
    }
    present_rule_ids = set()
    for rule in configured_rules:
        text = rule.get("text")
        scope = rule.get("scope", "global")
        if not isinstance(text, str) or not text.strip():
            raise db.SoulError(".soul/config.json: each rule requires non-empty 'text'.")
        if not isinstance(scope, str) or not scope.strip():
            raise db.SoulError(".soul/config.json: rule 'scope' must be a non-empty string.")
        active = rule.get("active", True)
        if not isinstance(active, bool):
            raise db.SoulError(".soul/config.json: rule 'active' must be true or false.")
        rule_id = rule.get("id")
        if rule_id is None:
            rule_id = db.add_rule(connection, text, scope)
            rule["id"] = rule_id
            existing_rules[rule_id] = management.get_rule(connection, rule_id)
        if not isinstance(rule_id, str) or not rule_id.strip():
            raise db.SoulError(".soul/config.json: rule 'id' must be a non-empty string.")
        if rule_id in present_rule_ids:
            raise db.SoulError(f".soul/config.json: duplicate rule ID {rule_id!r}.")
        present_rule_ids.add(rule_id)
        current = existing_rules.get(rule_id)
        if current is None:
            db.add_rule(connection, text, scope, rule_id=rule_id)
            current = management.get_rule(connection, rule_id)
        if not active:
            if current["active"]:
                _history(rule, _rule_snapshot(current))
                current = management.retire_rule(connection, rule_id)
        else:
            if not current["active"]:
                _history(rule, _rule_snapshot(current))
                current = management.activate_rule(connection, rule_id)
            if (current["text"], current["scope"]) != (text, scope):
                _history(rule, _rule_snapshot(current))
                current = management.edit_rule(connection, rule_id, text=text, scope=scope)
        rule["revision"] = current["revision"]

    for rule_id, current in existing_rules.items():
        if rule_id not in present_rule_ids and current["active"]:
            management.retire_rule(connection, rule_id)
            configured_rules.append({**_rule_snapshot(current), "active": False,
                                     "history": [_rule_snapshot(current)]})

    configured_personas = data["personas"]
    present_roles = set()
    for persona in configured_personas:
        role = persona.get("role")
        lens = persona.get("lens")
        if not isinstance(role, str) or not role.strip():
            raise db.SoulError(".soul/config.json: each persona requires a non-empty 'role'.")
        if not isinstance(lens, str) or not lens.strip():
            raise db.SoulError(f".soul/config.json: persona {role!r} requires a non-empty 'lens'.")
        role_key = " ".join(role.split()).casefold()
        present_roles.add(role_key)
        active = persona.get("active", True)
        if not isinstance(active, bool):
            raise db.SoulError(f".soul/config.json: persona {role!r} 'active' must be true or false.")
        allowed_tools = persona.get("allowed_tools", [])
        rule_ids = persona.get("rule_ids", [])
        if not isinstance(allowed_tools, list) or not all(isinstance(item, str) for item in allowed_tools):
            raise db.SoulError(f".soul/config.json: persona {role!r} 'allowed_tools' must be a string list.")
        if not isinstance(rule_ids, list) or not all(isinstance(item, str) for item in rule_ids):
            raise db.SoulError(f".soul/config.json: persona {role!r} 'rule_ids' must be a string list.")
        current_rows = db.personas(connection, role, include_inactive=True)
        if current_rows:
            current = dict(current_rows[0])
            if not active:
                if current["active"]:
                    _history(persona, _snapshot_persona(current))
                    db.rows(connection, "MATCH (p:Persona {role:$role}) SET p.active=false", role=current["role"])
                persona["revision"] = current["revision"]
                continue
            if not current["active"]:
                db.rows(connection, "MATCH (p:Persona {role:$role}) SET p.active=true", role=current["role"])
            if (current["lens"], current["allowed_tools"], current["rule_ids"]) != (
                lens, allowed_tools, sorted(set(rule_ids))
            ):
                _history(persona, _snapshot_persona(current))
                current = management.edit_persona(connection, current["role"], lens=lens,
                                                  allowed_tools=allowed_tools, rule_ids=rule_ids)
            persona["revision"] = current["revision"]
        elif active:
            current = management.add_persona(connection, role, lens, allowed_tools, rule_ids)
            persona["revision"] = current["revision"]
        else:
            current = management.add_persona(connection, role, lens, allowed_tools, rule_ids)
            db.rows(connection, "MATCH (p:Persona {role:$role}) SET p.active=false", role=current["role"])
            persona["revision"] = current["revision"]

    graph_personas = db.personas(connection, include_inactive=True)
    for persona in graph_personas:
        role_key = " ".join(persona["role"].split()).casefold()
        if role_key not in present_roles and persona["active"]:
            db.rows(connection, "MATCH (p:Persona {role:$role}) SET p.active=false", role=persona["role"])
            configured_personas.append({**_snapshot_persona(persona), "active": False, "history": [
                _snapshot_persona(persona)
            ]})

    _write_config(root, data)
    return data

def mutate(root: Path, operation):
    """Apply a JSON edit and immediately compile it into the project graph."""
    from .parser import sync_project

    root = Path(root).resolve()
    with db.open_db(root / db.DB_PATH, create=True) as connection:
        sync_project(connection, root)
        data = load_config(root)
        result = operation(data)
        # Reconcile the same objects so generated IDs/revisions reach the caller.
        # The DB lease protects read/modify/write from concurrent Soul clients.
        sync_project_config(connection, root, data)
    return result


def add_persona(root, role, lens, allowed_tools=(), rule_ids=()):
    def edit(data):
        normalized = " ".join(role.split())
        existing = next((item for item in data["personas"]
                         if item["role"].casefold() == normalized.casefold()), None)
        if existing and existing.get("active", True):
            raise db.SoulError(f"Persona {normalized!r} already exists. Edit it instead.")
        if existing:
            existing.update(lens=lens, allowed_tools=list(allowed_tools), rule_ids=list(rule_ids), active=True)
            return existing
        persona = {"role": normalized, "lens": lens, "allowed_tools": list(allowed_tools),
                   "rule_ids": list(rule_ids), "active": True, "revision": 1, "history": []}
        data["personas"].append(persona)
        return persona
    return mutate(root, edit)

def edit_persona(root, role, *, lens=None, allowed_tools=None, rule_ids=None):
    role = db.required(" ".join(role.split()), "Persona role")
    def edit(data):
        persona = next((item for item in data["personas"]
                        if item["role"].casefold() == role.casefold()), None)
        if persona is None:
            raise db.SoulError(f"Unknown persona {role!r}. Edit .soul/config.json to add one.")
        if lens is None and allowed_tools is None and rule_ids is None:
            raise db.SoulError("Supply a lens, tool list, or rule list.")
        if lens is not None:
            persona["lens"] = lens
        if allowed_tools is not None:
            persona["allowed_tools"] = list(allowed_tools)
        if rule_ids is not None:
            persona["rule_ids"] = list(rule_ids)
        persona["active"] = True
        return persona
    return mutate(root, edit)


def add_rule(root, text, scope="global"):
    def edit(data):
        rule = {"text": text, "scope": scope, "active": True, "revision": 1, "history": []}
        data["rules"].append(rule)
        return rule
    return mutate(root, edit)

def edit_rule(root, rule_id, *, text=None, scope=None):
    root = Path(root).resolve()
    from .synchronization import sync_root

    sync_root(root, refresh_reports=False)
    with db.open_db(root / db.DB_PATH) as connection:
        try:
            existing = management.get_rule(connection, rule_id)
        except db.SoulError:
            existing = None
        if existing and existing.get("source"):
            raise db.SoulError(
                f"Rule {rule_id!r} is declared by {existing['source']}. Edit its source file; "
                "Soul will compile the change on the next retrieval."
            )

    def edit(data):
        rule = next((item for item in data["rules"] if item.get("id") == rule_id), None)
        if rule is None:
            raise db.SoulError(f"Unknown project rule {rule_id!r}. Edit .soul/config.json to add one.")
        if text is None and scope is None:
            raise db.SoulError("Supply rule text or a new scope.")
        if text is not None:
            rule["text"] = text
        if scope is not None:
            rule["scope"] = scope
        rule["active"] = True
        return rule
    return mutate(root, edit)

def retire_rule(root, rule_id):
    def edit(data):
        rule = next((item for item in data["rules"] if item.get("id") == rule_id), None)
        if rule is None:
            raise db.SoulError(f"Unknown project rule {rule_id!r}.")
        rule["active"] = False
        return rule
    return mutate(root, edit)
