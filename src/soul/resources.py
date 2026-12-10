"""Resolve bundled assets in a source checkout or installed distribution."""

from importlib.resources import files
from pathlib import Path


def asset_root():
    source_assets = Path(__file__).resolve().parent.parent / "assets"
    if source_assets.is_dir():
        return source_assets
    return files("soul").joinpath("assets")
