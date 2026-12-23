"""Write your AI coding agents once, and copy them into the format each coding tool reads."""


def __getattr__(name: str) -> str:
    """__version__, which is set in one place, pyproject.toml, and read from the installed package. Only when it's asked for, since
    importlib.metadata takes longer to load than all of asink hook, which runs before every shell command."""
    if name != "__version__":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from importlib.metadata import PackageNotFoundError, version
    try:
        return version("asink-cli")
    except PackageNotFoundError:  # running from source without installing
        return "0+unknown"
