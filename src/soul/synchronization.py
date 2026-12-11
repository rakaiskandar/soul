"""Synchronize repository inputs and the editable project configuration."""

from hashlib import sha256
from pathlib import Path
from threading import Lock

from . import db
from .parser import CODE_SUFFIXES, PLATFORMS, STACK_INPUTS, sync_project, walk
from .report import render_reports, write_reports

def sync_root(root: Path, *, incremental=False, refresh_reports=True, report_options=None):
    root = Path(root).resolve()
    with db.open_db(root / db.DB_PATH, create=True) as connection:
        sync_project(connection, root, incremental=incremental)
        reports = render_reports(connection, **(report_options or {})) if refresh_reports else None
    if reports is not None:
        write_reports(root, reports)


class ProjectSynchronizer:
    """Check local inputs before retrieval; compile only when their content changes."""

    def __init__(self, root):
        self.root = Path(root).resolve()
        self._sources = None
        self._cache = {}
        self._lock = Lock()

    def _digest(self, path):
        stat = path.stat()
        signature = (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino)
        previous = self._cache.get(path)
        if previous is None or previous[0] != signature:
            self._cache[path] = (signature, sha256(path.read_bytes()).hexdigest())
        return self._cache[path][1]

    def _scan(self):
        sources = {}
        for path in walk(self.root):
            relative = path.relative_to(self.root)
            if (path.suffix.lower() in CODE_SUFFIXES | {".md"} or path.name in STACK_INPUTS
                    or relative.parts[0] in PLATFORMS):
                try:
                    sources[relative.as_posix()] = self._digest(path)
                except FileNotFoundError:
                    # Editors can rename/delete files while the tree is scanned.
                    continue
        config = self.root / ".soul/config.json"
        if config.is_file() and not config.is_symlink():
            sources[".soul/config.json"] = self._digest(config)
        active = {self.root / path for path in sources}
        self._cache = {path: value for path, value in self._cache.items() if path in active}
        return sources

    def ensure_synced(self, *, check_changes=True):
        with self._lock:
            if not check_changes and self._sources is not None and (self.root / db.DB_PATH).is_file():
                return False
            sources = self._scan()
            if sources == self._sources and (self.root / db.DB_PATH).is_file():
                return False
            sync_root(self.root, refresh_reports=False)
            # Keep the pre-sync snapshot so edits during compilation are detected
            # on the next read. Account for Soul's own config normalization.
            config = self.root / ".soul/config.json"
            sources[".soul/config.json"] = self._digest(config)
            self._sources = sources
            return True


def complete_task(root: Path, subtask_id: str):
    """Record host-reported completion and refresh generated files once."""
    root = Path(root).resolve()
    report = Path(".soul/SOUL_REPORT.md")
    viewer = Path(".soul/soul.html")
    logo = Path(".soul/soul-ghost.png")
    with db.open_db(root / db.DB_PATH) as connection:
        task = db.require_subtask(db.rows(connection, """
            MATCH (s:SubTask {id:$id}) RETURN s.status AS status
        """, id=subtask_id), subtask_id)
        refreshed = task["status"] != "completed" or not all(
            (root / path).is_file() for path in (report, viewer, logo))
        if refreshed:
            sync_project(connection, root)
            db.rows(connection, """
                MATCH (s:SubTask {id:$id})
                SET s.status='completed', s.completed_at=coalesce(s.completed_at,$stamp)
            """, id=subtask_id, stamp=db.stamp())
            # Hold the graph lease through both writes. A failed write rolls back
            # completion, so a retry can regenerate a consistent pair.
            write_reports(root, render_reports(connection))
    return {"subtask_id": subtask_id, "status": "completed", "reports_refreshed": refreshed,
            "report": report.as_posix(), "viewer": viewer.as_posix()}
