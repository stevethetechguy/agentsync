"""Sync one agents/ folder into each coding tool's agent folder."""

from importlib.metadata import PackageNotFoundError, version

# The version is set in one place, pyproject.toml, and read from the installed package.
try:
    __version__ = version("asink-cli")
except PackageNotFoundError:  # running from source without installing
    __version__ = "0+unknown"
