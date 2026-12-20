# Changelog

Every release of agsy, newest first. Versions follow [Semantic Versioning](https://semver.org): a patch release fixes bugs, a minor release adds features without breaking anything, and a major release breaks something.

## [0.6.0] - 2026-12-20

### Added

- Local agents: an agent file named `<name>.local.md` is synced like any other, with `.local` in each copy's name, and kept out of git. agsy adds lines to `.gitignore` that ignore `agents/*.local.md` and those copies, once, during `agsy install` or the first sync that finds a local agent.

## [0.5.2] - 2026-12-20

### Fixed

- An agent file with merge conflict markers is now an error for `sync`, `check` and `watch`. Before, agsy copied the `<<<<<<<` and `>>>>>>>` lines into every tool, and `agsy check` passed.

## [0.5.1] - 2026-12-20

### Fixed

- `agsy watch` could miss a save on Windows. Windows updates a file's timestamp only every ~16 ms, so a second quick save could keep the same one. It now compares file contents.

### Changed

- A release runs the full test suite on macOS, Linux and Windows before anything is published.

## [0.5.0] - 2026-12-20

### Changed

- Renamed from agentsync to agsy: the package, the command and the repo. The old name was taken on PyPI and by many other projects.
- Installs from PyPI: `uv tool install agsy`, updated with `uv tool upgrade agsy`.
- Runs on Windows as well as macOS and Linux. The tests run on all three.
- The hook command is plain `agsy sync`, so it runs the same in sh, bash, cmd and PowerShell. Teammates who use the hooks need agsy installed.
- The pre-commit hook is now `agsy-check`.

### Upgrading from agentsync

Install agsy and uninstall agentsync (`uv tool install agsy`, `uv tool uninstall agentsync`). Delete the agentsync hook entries from `.claude/settings.json`, `.codex/hooks.json`, `.gemini/settings.json` and `.cursor/hooks.json`, then run `agsy install`.

## [0.4.0] - 2026-12-19

agentsync is now much smaller: about 220 lines of code, down from 530.

### Removed

- The background watcher. Hooks sync when a session starts and after the AI edits a file, and `agentsync watch` syncs in the foreground. The `start` and `stop` commands are gone.
- Self-update and the `update` command. To update, install the newer version.
- Git hooks. Setting `core.hooksPath` turned off hooks in `.git/hooks` and stopped the pre-commit framework from installing. Use `agentsync check` in CI or pre-commit instead.
- `.agentsync.json`. Each generated copy now starts with a comment, and only files with that comment are ever removed.

### Added

- A pre-commit hook, `agentsync-check`.
- The sync hook does nothing on a machine without agentsync, so teammates who don't install it see no errors.

### Upgrading from 0.3

Run `agentsync install` again; it replaces the old `agentsync start` hooks. Then delete `.githooks/`, `.agentsync.json`, `.agents-watch.pid` and `.agents-watch.log`, take the last two out of `.gitignore`, and run `git config --unset core.hooksPath`.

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
