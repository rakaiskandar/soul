"""Compile repository policy and Agent Skills into the Relate graph."""

import ast
from collections import deque
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import tomllib
from urllib.parse import unquote, urlsplit

import yaml

from .db import SoulError, add_rule, rows, save_directory, save_skill, seed

PLATFORMS = (".agents", ".claude", ".gemini", ".cursor", ".codex")
MANIFESTS = ("pyproject.toml", "package.json", "Cargo.toml")
STACK_MARKERS = {
    "go.mod": ("go",),
    "Gemfile": ("ruby", "bundler"),
    "composer.json": ("php", "composer"),
    "pom.xml": ("maven",),
    "build.gradle": ("gradle",),
    "build.gradle.kts": ("gradle",),
    "Package.swift": ("swift",),
    "mix.exs": ("elixir", "mix"),
    "pubspec.yaml": ("dart",),
}
STACK_INPUTS = {*MANIFESTS, *STACK_MARKERS, "uv.lock"}
IGNORED = {".git", ".soul", ".venv", ".uv-cache", "node_modules", "__pycache__",
           "build", "dist", "target", ".pytest_cache", ".ruff_cache"}
CODE_SUFFIXES = {".py", ".js", ".jsx", ".ts", ".tsx", ".rs", ".go", ".java", ".cs",
                 ".sh", ".ps1", ".rb", ".kt", ".swift", ".sql", ".vue", ".svelte", ".php"}
BOOTSTRAP = re.compile(r"<!-- soul:begin -->.*?<!-- soul:end -->", re.S)
FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.S)
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
NUMBERED = re.compile(r"^\s{0,3}\d+[.)]\s+")
BULLET = re.compile(r"^\s{0,3}[-*+]\s+")
STEP_HEADING = re.compile(r"^(?:step\s+\d+\b|\d+[.): -])", re.I)
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
MARKDOWN_LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(<?([^\s)>]+)>?(?:\s+[\"'][^\n]*?[\"'])?\)")
INLINE_REFERENCE = re.compile(r"`([A-Za-z0-9_./@-]+\.md(?:#[^\s`]+)?)`", re.I)
TECH_ALIASES = {"next": "next.js"}

@dataclass(frozen=True)
class Document:
    path: str
    kind: str
    text: str
    metadata: dict
    body: str

def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, check=False,
    )

def head(root):
    try:
        result = git(root, "rev-parse", "--verify", "HEAD")
    except FileNotFoundError:
        return ""
    return result.stdout.decode().strip() if result.returncode == 0 else ""

def walk(root):
    boundary = Path(root).resolve()
    visited = set()
    for directory, dirs, files in os.walk(root):
        current = Path(directory)
        resolved = current.resolve()
        if resolved in visited or not resolved.is_relative_to(boundary):
            dirs[:] = []
            continue
        visited.add(resolved)
        candidates = []
        for name in dirs:
            child = current / name
            if name in IGNORED or child.is_symlink() or getattr(child, "is_junction", lambda: False)():
                continue
            target = child.resolve()
            if target.is_relative_to(boundary) and target not in visited:
                candidates.append(name)
        dirs[:] = sorted(candidates)
        for name in sorted(files):
            file = current / name
            if not file.is_symlink():
                yield file

def read_text(path):
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise SoulError(f"Cannot read {path}: {exc}") from exc

def normalize_tech(name):
    name = name.strip().lower()
    return TECH_ALIASES.get(name, name)

def _manifest_mapping(value, file, field):
    if not isinstance(value, dict):
        raise SoulError(f"Manifest {file}: {field} must be a mapping.")
    return value


def _manifest_list(value, file, field):
    if not isinstance(value, list):
        raise SoulError(f"Manifest {file}: {field} must be a list.")
    return value


def manifest_stack(root):
    stack = {tech for marker, techs in STACK_MARKERS.items() if (root / marker).is_file()
             for tech in techs}
    for name, language in zip(MANIFESTS, ("python", "javascript", "rust")):
        file = root / name
        if not file.is_file():
            continue
        stack.add(language)
        try:
            data = json.loads(read_text(file)) if name == "package.json" else tomllib.loads(read_text(file))
        except ValueError as exc:
            raise SoulError(f"Invalid manifest {file}: {exc}") from exc
        if not isinstance(data, dict):
            raise SoulError(f"Manifest {file} must contain a mapping.")
        if language == "python":
            project = _manifest_mapping(data.get("project", {}), file, "project")
            requirements = list(_manifest_list(project.get("dependencies", []), file, "project.dependencies"))
            optional = _manifest_mapping(project.get("optional-dependencies", {}), file, "project.optional-dependencies")
            for group in optional.values():
                requirements.extend(_manifest_list(group, file, "optional dependency group"))
            groups = _manifest_mapping(data.get("dependency-groups", {}), file, "dependency-groups")
            for group in groups.values():
                requirements.extend(item for item in _manifest_list(group, file, "dependency group") if isinstance(item, str))
            if not all(isinstance(item, str) for item in requirements):
                raise SoulError(f"Manifest {file}: dependencies must contain requirement strings.")
            names = [re.split(r"[\s>=<!~;\[]", requirement.strip(), maxsplit=1)[0]
                     for requirement in requirements]
            tools = _manifest_mapping(data.get("tool", {}), file, "tool")
            poetry = _manifest_mapping(tools.get("poetry", {}), file, "tool.poetry")
            names.extend(_manifest_mapping(poetry.get("dependencies", {}), file, "tool.poetry.dependencies"))
            if (root / "uv.lock").is_file() or "uv" in data.get("tool", {}):
                stack.add("uv")
        else:
            names = [key for section in ("dependencies", "devDependencies", "dev-dependencies",
                                         "peerDependencies", "build-dependencies")
                     for key in _manifest_mapping(data.get(section, {}), file, section)]
            if language == "javascript":
                manager = str(data.get("packageManager", "")).split("@", 1)[0]
                if manager:
                    stack.add(manager.lower())
            else:
                stack.add("cargo")
        stack.update(normalize_tech(name) for name in names if name)
    return sorted(stack)

def parse_document(path, relative, kind):
    text = read_text(path)
    body = BOOTSTRAP.sub("", text) if kind == "policy" else text
    metadata = {}
    if kind == "skill" and (front := FRONTMATTER.match(body)):
        try:
            metadata = yaml.safe_load(front[1]) or {}
        except yaml.YAMLError as exc:
            raise SoulError(f"Invalid skill frontmatter in {path}: {exc}") from exc
        if not isinstance(metadata, dict):
            raise SoulError(f"Skill frontmatter in {path} must be a mapping.")
        body = body[front.end():]
    return Document(relative, kind, text, metadata, body)

def slug(heading):
    return re.sub(r"[^\w-]", "", heading.strip().lower().replace(" ", "-"))

def sections(body):
    heading = ""
    lines = []
    fence = ""
    for line in body.splitlines():
        match = FENCE.match(line)
        if not fence and (title := HEADING.match(line)):
            yield heading, lines
            heading, lines = title[1], []
            continue
        lines.append(line)
        if match:
            marker = match[1]
            if not fence:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = ""
    yield heading, lines

def blocks(lines, list_pattern=BULLET):
    current = []
    fence = ""
    for line in lines:
        match = FENCE.match(line)
        boundary = not fence and (list_pattern.match(line) or not line.strip())
        if boundary and current:
            yield "\n".join(current).strip()
            current = []
        if line.strip() or fence:
            current.append(list_pattern.sub("", line, count=1) if not fence else line)
        if match:
            marker = match[1]
            if not fence:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = ""
    if current:
        yield "\n".join(current).strip()

def reference_paths(doc, text):
    references = []
    for link in [*MARKDOWN_LINK.findall(text), *INLINE_REFERENCE.findall(text)]:
        try:
            url = urlsplit(link)
        except ValueError:
            continue
        if url.scheme or url.netloc or url.path.startswith("/"):
            continue
        path = unquote(url.path)
        if path and not path.lower().endswith(".md"):
            continue
        path = posixpath.normpath(posixpath.join(posixpath.dirname(doc.path), path)) if path else doc.path
        if path.startswith("../") or path == "..":
            continue
        references.append(f"{path}#{slug(unquote(url.fragment))}" if url.fragment else path)
    return sorted(set(references))

def skill_steps(doc):
    def step(instruction):
        # Split only bare commands or Markdown fences from the instruction metadata.
        hint = re.search(r"(?im)^\s*(?:tool(?:_hint| hint)?\s*:\s*|\x60{3}(?:sh|shell|bash|powershell)\s*\n\s*)([^\n]+)", instruction)
        return {"instruction": instruction, "tool_hint": hint[1].strip() if hint else "",
                "refs": reference_paths(doc, instruction), "rules": []}

    explicit, fallback, common = [], [], set()
    for heading, lines in sections(doc.body):
        prose = "\n".join(lines).strip()
        if STEP_HEADING.match(heading):
            explicit.append(step(f"{heading}\n{prose}".strip()))
            continue
        if any(NUMBERED.match(line) for line in lines):
            # Retain command blocks and paragraph breaks inside each numbered step.
            item = []
            fence = ""
            for line in lines:
                if not fence and NUMBERED.match(line):
                    if item:
                        explicit.append(step("\n".join(item).strip()))
                    item = [NUMBERED.sub("", line, count=1)]
                elif item:
                    item.append(line)
                else:
                    common.update(reference_paths(doc, line))
                if match := FENCE.match(line):
                    marker = match[1]
                    if not fence:
                        fence = marker
                    elif marker[0] == fence[0] and len(marker) >= len(fence):
                        fence = ""
            if item:
                explicit.append(step("\n".join(item).strip()))
        elif prose:
            fallback.append(step(f"{heading}\n{prose}".strip()))
            common.update(reference_paths(doc, prose))
    steps = explicit or fallback
    for item in steps:
        item["refs"] = sorted((set(item["refs"]) | common) - {doc.path})
    return steps

def kind_for(relative):
    path = PurePosixPath(relative)
    if path.name == "AGENTS.md":
        return "policy"
    if path.name == "SKILL.md":
        return "skill"
    if path.parts[0].lower() == "docs":
        return "document"
    return "reference"

def collect_documents(root):
    pending = deque()
    for path in walk(root):
        relative = path.relative_to(root).as_posix()
        parts = PurePosixPath(relative).parts
        if (path.name == "AGENTS.md" and not any(p.startswith(".") for p in parts[:-1])) or (
            parts[0] in PLATFORMS and path.name == "SKILL.md"
        ) or (parts[0].lower() == "docs" and path.suffix.lower() == ".md"):
            pending.append(relative)
    seen = {}
    while pending:
        relative = pending.popleft()
        if relative in seen:
            continue
        path = root / relative
        if (not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root)
                or any(part in IGNORED for part in PurePosixPath(relative).parts)):
            continue
        kind = kind_for(relative)
        doc = seen[relative] = parse_document(path, relative, kind)
        pending.extend(link.split("#", 1)[0] for link in reference_paths(doc, doc.body))
    return sorted(seen.values(), key=lambda doc: doc.path)

def save_document(db, namespace, doc, references):
    from .retrieval import tokens

    source = f"{namespace}:{doc.path}"
    declares_rules = doc.kind not in {"skill", "document"} or doc.path in references
    content = f"{doc.kind}\0{declares_rules}\0{doc.text}"
    if doc.kind == "document":
        # Recompile older graph documents to add lifecycle and unique section IDs.
        content += "\0document-v2"
    digest = sha256(content.encode()).hexdigest()
    known = rows(db, "MATCH (s:Source {id:$id}) RETURN s.digest AS digest", id=source)
    if known and known[0]["digest"] == digest:
        return
    rows(db, """
        MATCH (s:Source {id:$id})-[:DECLARES]->(n)
        WHERE n:Step OR n:Skill OR n:SoulRule OR n:Document OR n:DocSection
        DETACH DELETE n
    """, id=source)
    rows(db, """
        MERGE (s:Source {id:$id})
        SET s.namespace=$ns, s.path=$path, s.kind=$kind, s.digest=$digest,
            s.tokens=$tokens, s.raw=$raw
    """, id=source, ns=namespace, path=doc.path, kind=doc.kind, digest=digest,
        tokens=tokens(doc.text), raw=doc.text)
    if namespace == "project":
        save_file(db, doc.path)
        rows(db, """
            MATCH (f:File {path:$path}), (s:Source {id:$source})
            MERGE (f)-[:COMPILED_AS]->(s)
        """, path=doc.path, source=source)
    if doc.kind == "skill":
        metadata = doc.metadata
        name = str(metadata.get("name") or PurePosixPath(doc.path).parent.name or "skill")
        intent = str(metadata.get("description") or name)
        tags = metadata.get("tech", metadata.get("stack", []))
        if not tags and isinstance(metadata.get("metadata"), dict):
            tags = metadata["metadata"].get("tech", metadata["metadata"].get("stack", []))
        if isinstance(tags, str):
            tags = re.split(r"[,\s]+", tags.strip())
        stack = sorted({normalize_tech(tag)
                        for tag in tags if isinstance(tag, str) and tag.strip()}) if isinstance(tags, list) else []
        save_skill(db, source, name, intent, source, source, stack, skill_steps(doc))
    elif doc.kind == "document":
        title = next((heading for heading, _ in sections(doc.body) if heading),
                     PurePosixPath(doc.path).stem.replace("-", " ").replace("_", " ").title())
        parts = PurePosixPath(doc.path).parts
        doc_type = "prd" if any(part.lower() in {"prd", "prds", "requirements"} for part in parts) \
            or re.search(r"\bPRD\b|product requirements", doc.body[:4000], re.I) else "document"
        status = re.search(r"(?im)^Status:\s*(\w+)", doc.body[:2000])
        rows(db, """
            MERGE (d:Document {path:$path})
            SET d.title=$title, d.kind=$kind, d.source=$source, d.status=$status
        """, path=doc.path, title=title, kind=doc_type, source=source,
            status=status[1].lower() if status else "active")
        rows(db, """
            MATCH (d:Document {path:$path})-[:HAS_SECTION]->(section:DocSection)
            DETACH DELETE section
        """, path=doc.path)
        document_sections = list(sections(doc.body))
        if not any(heading for heading, _ in document_sections):
            document_sections = [(title, doc.body.splitlines())]
        section_records = []
        used_ids = set()
        for order, (heading, lines) in enumerate(document_sections):
            content = "\n".join(lines).strip()
            if not content:
                continue
            base_id = f"{doc.path}#{slug(heading) or 'overview'}"
            section_id, suffix = base_id, 1
            while section_id in used_ids:
                section_id = f"{base_id}-{suffix}"
                suffix += 1
            used_ids.add(section_id)
            section_records.append({"id": section_id, "heading": heading or title,
                                    "text": content, "order": order})
        rows(db, """
            MATCH (d:Document {path:$path})
            UNWIND $sections AS item
            CREATE (d)-[:HAS_SECTION]->(:DocSection {id:item.id, path:$path,
                heading:item.heading, text:item.text, position:item.order})
        """, path=doc.path, sections=section_records)
        rows(db, """
            MATCH (s:Source {id:$source}), (d:Document {path:$path})
            MERGE (s)-[:COMPILED_AS]->(d)
            MERGE (s)-[:DECLARES]->(d)
            WITH s, d MATCH (d)-[:HAS_SECTION]->(section:DocSection)
            MERGE (s)-[:DECLARES]->(section)
        """, source=source, path=doc.path)
    if declares_rules:
        directory = PurePosixPath(doc.path).parent.as_posix()
        for heading, lines in sections(doc.body):
            if doc.kind == "policy":
                entries = (entry for entry in blocks(lines) if not entry.startswith("<!--"))
                scope = "global" if directory == "." else directory
            else:
                content = "\n".join(lines).strip()
                entries = [f"{heading}\n{content}".strip()] if content else []
                scope = "@reference"
            for entry in entries:
                rule_id = add_rule(db, entry, scope, category=doc.kind,
                                   source=f"{source}#{slug(heading)}")
                rows(db, """
                    MATCH (r:SoulRule {id:$id}), (s:Source {id:$source})
                    SET r.anchor=$anchor
                    MERGE (s)-[:DECLARES]->(r)
                """, id=rule_id, source=source, anchor=slug(heading))
    rows(db, """
        MATCH (s:Source {id:$id}), (n)
        WHERE (n:Skill OR n:Step) AND n.source=$id
        MERGE (s)-[:DECLARES]->(n)
    """, id=source)

def compile_documents(db, namespace, docs):
    referenced = {link.split("#", 1)[0] for doc in docs if doc.kind == "skill"
                  for link in reference_paths(doc, doc.body)}
    for doc in docs:
        save_document(db, namespace, doc, referenced)
    stale = rows(db, """
        MATCH (s:Source {namespace:$ns}) WHERE NOT s.path IN $paths RETURN s.id AS id
    """, ns=namespace, paths=[doc.path for doc in docs])
    for item in stale:
        rows(db, """
            MATCH (s:Source {id:$id})-[:DECLARES]->(n) DETACH DELETE n
        """, id=item["id"])
        rows(db, "MATCH (s:Source {id:$id}) DETACH DELETE s", id=item["id"])
    rows(db, """
        MATCH (source:Source {namespace:$ns})-[:DECLARES]->(step:Step)
        UNWIND step.refs AS ref
        WITH step, split(ref,'#') AS parts
        MATCH (target:Source {namespace:$ns, path:parts[0]})-[:DECLARES]->(rule:SoulRule)
        WHERE size(parts)=1 OR rule.anchor=parts[1]
        MERGE (step)-[:ENFORCES]->(rule)
    """, ns=namespace)

def save_file(db, path, symbols=()):
    directory = PurePosixPath(path).parent.as_posix()
    save_directory(db, directory)
    rows(db, """
        MATCH (d:Directory {path:$directory})
        MERGE (f:File {path:$path}) MERGE (d)-[:CONTAINS]->(f)
    """, directory=directory, path=path)
    rows(db, "MATCH (:File {path:$path})-[:DEFINES]->(s:Symbol) DETACH DELETE s", path=path)
    rows(db, """
        MATCH (f:File {path:$path}) UNWIND $symbols AS symbol
        CREATE (f)-[:DEFINES]->(:Symbol {name:symbol.name, path:$path, line:symbol.line})
    """, path=path, symbols=list(symbols))

def source_symbols(file):
    if file.suffix != ".py":
        return []
    try:
        tree = ast.parse(file.read_bytes(), filename=str(file))
    except (SyntaxError, ValueError, OSError, UnicodeError):
        return []
    return [{"name": node.name, "line": node.lineno} for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]

def index_files(db, root, changed=None):
    if changed is None:
        candidates = {p.relative_to(root).as_posix() for p in walk(root)}
        candidates.update(row["path"] for row in rows(db, "MATCH (f:File) RETURN f.path AS path"))
    else:
        candidates = set(changed)
    for relative in sorted(candidates):
        file = root / relative
        present = (file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(root)
                   and not any(p in IGNORED for p in PurePosixPath(relative).parts))
        if present and (file.suffix.lower() in CODE_SUFFIXES or file.name in STACK_INPUTS
                        or PurePosixPath(relative).parts[0] in PLATFORMS):
            save_file(db, relative, source_symbols(file))
        elif not present:
            rows(db, "MATCH (:File {path:$path})-[:DEFINES]->(s:Symbol) DETACH DELETE s", path=relative)
            rows(db, "MATCH (f:File {path:$path}) DETACH DELETE f", path=relative)

def sync_project(db, root, *, incremental=False):
    revision = head(root)
    changed = None
    if incremental and revision:
        project = rows(db, "MATCH (p:Project {id:'project'}) RETURN p.revision AS revision")
        previous = project[0]["revision"] if project else None
        if previous:
            diff = git(root, "diff", "--name-only", "--no-renames", "-z", previous, revision, "--")
            if diff.returncode == 0:
                changed = [path for path in diff.stdout.decode("utf-8").split("\0") if path]
    if changed is None or STACK_INPUTS.intersection(changed):
        seed(db, root, manifest_stack(root))
    if changed is None or any(path.lower().endswith(".md") for path in changed):
        compile_documents(db, "project", collect_documents(root))
    index_files(db, root, changed)
    rows(db, "MATCH (p:Project {id:'project'}) SET p.revision=$revision", revision=revision)
    from .project_config import sync_project_config

    sync_project_config(db, root)
