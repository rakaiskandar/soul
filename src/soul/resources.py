"""Resolve bundled assets in a source checkout or installed distribution."""

from importlib.resources import files
from pathlib import Path

def asset_root():
    bundled = files("soul").joinpath("assets")
    if bundled.joinpath("viewer.html").is_file():
        return bundled
    source_assets = Path(__file__).resolve().parent.parent / "assets"
    if source_assets.joinpath("viewer.html").is_file():
        return source_assets
    raise FileNotFoundError("Soul's bundled assets are missing. Reinstall the Soul package.")
