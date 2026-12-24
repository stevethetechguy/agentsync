# Contributing

## Development

```sh
git clone https://github.com/stevethetechguy/asink-cli.git
cd asink-cli
uv sync
uv run pytest
```

The code is in `src/asink/`. Each of these modules imports only from those above it, so no import goes in a circle:

- `paths.py`: finding the project's folder, reading and writing files without following a symlink out of it, showing names and paths in messages, and the tables of tools, their folders and their hooks.
- `source.py`: reading and checking `agents.toml`, `agents.local.toml` and `config.toml`, and the tables of what each tool can enforce.
- `skills.py`: checking the skills in `.agents/skills/`, and working out Claude Code's copies in `.claude/skills/`.
- `importer.py`: for `asink import`, reading the agents in each tool's folder, and working out what each becomes and what it would gain or lose. The tables of what each tool's fields do are at its top: check them in the real tools before a release. Its tests are in `tests/test_import.py`. Never try it against your real home folder.
- `hooks.py`: the hooks in `~/.asink/agents.toml`: reading and checking them, `asink approve`, and `asink hook`, which runs them. `asink hook` runs before every shell command, so it loads only this module and those above it but `skills.py` and `importer.py`. Its tests are in `tests/test_hooks.py`. Never try it against your real home folder.
- `entries.py`: asink's entries in each tool's settings, for its sync hooks and for your hooks, the command the global ones run, and the note when a project switches your hooks off.
- `mcp.py`: the MCP servers in `~/.asink/agents.toml`: reading and checking them, and adding them to each tool's settings. Its tests, in `tests/test_mcp.py`, use a fake `claude`. Never try it against your real home folder: set `HOME` to an empty one.
- `permissions.py`: the permissions in `~/.asink/agents.toml`: reading and checking them, and putting them in each tool's own rules. Its tests are in `tests/test_permissions.py`. Never try it against your real home folder.
- `cli.py`: the commands, and working out and checking each tool's copies.

It uses only the Python standard library and questionary, for the checkboxes in `asink init` and `asink import`. Please don't add other dependencies.

How asink is put together, and why, is in [ARCHITECTURE.md](ARCHITECTURE.md), with diagrams in `diagrams/`. Update it when you change the structure.

Work on a branch, and open a pull request against `main`. The tests run on every pull request, on macOS with only the oldest Python, and on all three Pythons once it's merged. Once a week, Dependabot opens a pull request that updates the GitHub Actions the workflows use.

A pull request also fails if a package in `uv.lock` has a known vulnerability. One can be found at any time, so it may have nothing to do with your change. The log of the Linux job on Python 3.12 names the package and the version that fixes it. Run `uv lock --upgrade-package <package>`, check it with `uv audit --locked`, and open a separate pull request with the new `uv.lock`. Once that's merged, merge `main` into your branch. If there's no fix yet, say so in your pull request, and the maintainer will decide what to do. If the log says instead that it couldn't reach the vulnerability database, run the job again.

## Releasing

1. In the pull request, set the new `version` in `pyproject.toml` and update the version in the pre-commit example in [docs/commands.md](docs/commands.md). The tests fail if these disagree.
2. Merge the pull request.
3. Tag `main` and push the tag:

   ```sh
   git checkout main && git pull
   git tag v1.2.3
   git push origin v1.2.3
   ```

The release workflow checks that the tag matches the version and is on `main`, runs the tests, builds the package, publishes it to PyPI, and publishes the GitHub Release, with notes listing the pull requests merged since the last one.

Versions follow [Semantic Versioning](https://semver.org).
