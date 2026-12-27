"""mentat: one-command setup for local AI coding."""

from importlib.metadata import PackageNotFoundError, version as _version
from pathlib import Path

from .version import BASE

try:  # an installed wheel: set at build time from the commit count (version.py); never bumped in a PR
    # A source checkout (editable install, CI) says .0: its commit count would change with every commit.
    __version__ = f"{BASE}.0" if (Path(__file__).resolve().parents[2] / "hatch_build.py").is_file() else _version("mentat")
except PackageNotFoundError:
    __version__ = "0.0.0"
