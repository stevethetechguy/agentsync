"""Write your AI coding agents once, and copy them into the format each coding tool reads."""

from importlib.metadata import PackageNotFoundError, version

# The version is set in one place, pyproject.toml, and read from the installed package.
try:
    __version__ = version("asink-cli")
except PackageNotFoundError:  # running from source without installing
    __version__ = "0+unknown"
