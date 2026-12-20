# Changelog

Every release of agentsync, newest first. Versions follow [Semantic Versioning](https://semver.org): a patch release fixes bugs, a minor release adds features without breaking anything, and a major release breaks something.

## [0.3.0] - 2026-12-19

### Changed

- Self-update follows releases. Once a day, when a session starts, agentsync checks the repo's version tags and installs the newest release if it's newer than the installed version. It no longer picks up unreleased code from `main`, and never moves to an older version.
- The version number is set in one place, `pyproject.toml`.

### Added

- `agentsync update` installs the newest release now.
- Pushing a version tag publishes a GitHub Release: the tests run, the tag is checked against the version and `main`, and the notes come from this file.

## [0.2.0] - 2026-12-19

First release as a tool installed once per machine.

### Fixed

- Only files agentsync generated, listed in `.agentsync.json`, are ever deleted. Agents made directly in a tool's folder are left alone.
- The watcher keeps running when an agent file has an error.
- Names and descriptions are quoted properly in Markdown frontmatter and Codex TOML, and Codex instructions keep their backticks.
- The project root is the git repository, even when run from a subfolder.
- Git hooks are made executable and turned on, and the pre-commit hook blocks only commits that change an agent without its copies.

### Added

- `check`, `stop` and `--version`.
- A daily update check when a session starts.

## [0.1.0] - 2026-12-19

- First version, copied into each project as `agentsync/agentsync.py`.
