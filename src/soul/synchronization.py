"""Synchronize repository inputs and the editable project configuration."""

from pathlib import Path

from . import db
from .parser import sync_project
from .report import render_reports, write_reports

def sync_root(root: Path, *, incremental=False, refresh_reports=True):
    root = Path(root).resolve()
    with db.open_db(root / db.DB_PATH, create=True) as connection:
        sync_project(connection, root, incremental=incremental)
        reports = render_reports(connection) if refresh_reports else None
    if reports is not None:
        write_reports(root, reports)
