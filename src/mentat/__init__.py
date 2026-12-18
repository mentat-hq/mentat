"""mentat: one-command setup for local AI coding."""

from importlib.metadata import PackageNotFoundError, version as _version

try:  # set at build time from the commit count (src/mentat/vsix.py); nothing to bump in a PR
    __version__ = _version("mentat")
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = "0.0.0"
