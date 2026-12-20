# Changelog

Every release of asink, called agsy before 0.12.0, newest first. Versions follow [Semantic Versioning](https://semver.org): a patch release fixes bugs, a minor release adds features without breaking anything, and a major release breaks something.

## [0.14.1] - 2026-12-20

### Fixed

- `asink upgrade` right after a release: uv could use its cached list of asink's versions, keep the old version and report success. asink now asks uv to check PyPI again with `--refresh-package asink-cli`.

## [0.14.0] - 2026-12-20

### Added

- Antigravity, Google's coding agent, as a tool: `antigravity` in `config.toml`. Each agent gets a copy in `.agents/agents/<name>.md`, and `asink init` adds the sync hooks to `.agents/hooks.json`, in a group named `asink`, keeping your other groups. With `--global`, they go in `~/.gemini/config/agents/` and `~/.gemini/config/hooks.json`, where Antigravity reads them. `readonly = true` limits the agent to `read_file`, since Antigravity has no search tool or read-only setting. Its hooks run `asink sync --hook antigravity`, which replies in Antigravity's own format, so when a session starts the AI hears about a problem such as a typo in `agents.toml`. Antigravity's after-edit hooks can't send a message, so a problem made mid-session shows up when the next one starts.

Gemini CLI stays: companies with Gemini Code Assist licenses and paid API keys still use it, though Google moved personal accounts to Antigravity.

## [0.13.0] - 2026-12-20

### Added

- `--global`, for agents you want in every project. `asink init --global` sets asink up in your home folder: the agents go in `~/.asink/agents.toml`, and each tool gets its copies in its folder there, such as `~/.claude/agents/`, which it reads in every project. Its hooks run `asink sync --global`, so they keep those copies up to date from any project. `sync`, `check` and `watch` take `--global` too.
- `asink upgrade` upgrades asink to the newest version, and `asink upgrade 0.13.0` to the version you name, with the tool that installed it, uv or pipx. A version that doesn't exist is an error, and nothing changes. Plain `asink upgrade` never moves to an older version. To get 0.13.0 from 0.12.0, run `uv tool install asink-cli@latest` once, which also drops a pin like `==0.12.0` from uv's records.

### Changed

- `asink install` is now `asink init`. It sets asink up in a project, or with `--global` in your home folder, and "install" is left for installing asink itself. Projects set up before need nothing: their hooks run `asink sync`, which hasn't changed.

## [0.12.0] - 2026-12-20

agsy is now called asink. On PyPI it's `asink-cli`, since PyPI doesn't allow the name `asink`. The `agsy` package stays at 0.11.0.

### Upgrading from agsy

1. `uv tool uninstall agsy`, then `uv tool install asink-cli`.
2. Run `asink install` in each project. It moves `.agsy/` to `.asink/`, with its line in `.gitignore`, and replaces agsy's hooks and copies with asink's.
3. If you use the pre-commit hook, change the repo to `https://github.com/stevethetechguy/asink-cli`, `rev` to `v0.12.0`, and the id to `asink-check`.

Once a project's hooks run `asink sync`, everyone working on it needs asink installed.

### Added

- `asink -V` shows the version, like `asink --version`, as in uv and ruff.
- `asink help` shows the help, like `asink --help`. `asink` with no command shows it too, instead of an error.

### Changed

- The command and the project folder are named asink: `asink sync`, `.asink/agents.toml`. The PyPI package and the GitHub repo are `asink-cli`. Grok Build's hooks move to `.grok/hooks/asink.json`, and the pre-commit hook is `asink-check`.
- The fields are listed in the order an agent usually has them: `description`, `readonly`, `tools`, `instructions`.

## [0.11.0] - 2026-12-20

### Added

- An agent's `tools` field, such as `tools = ["gemini-cli"]`, gives it to only those tools. Without it, an agent goes to every tool in `.agsy/config.toml`, as before. Taking a tool off an agent's list, or dropping it from `config.toml`, removes that agent's copy from the tool's folder on the next sync.

### Changed

- `.agsy/config.toml` and its `tools` setting are required. Without them, `sync` and `check` stop with an error, instead of writing for every tool. `agsy install` creates the file, so run it once in a project that has none.
- `.agsy/agents.toml` is required even when `.agsy/agents.local.toml` exists. Before, deleting it removed the copies of every project agent.
- `agsy check` prints a report: a line for each of agsy's files, then the copies. It shows every broken file at once, instead of stopping at the first.
- The `agsy-check` pre-commit hook runs on every commit, so a commit that deletes one of agsy's files is caught too.

### Fixed

- `agsy install` says "wrote" for a settings file it creates, instead of "updated".
- A TOML error that quotes a newline, as for a quote left open, stays on one line.
- agsy no longer overwrites a file without its header, such as your own agent with the same name as one in `.agsy/agents.toml`, or a copy whose header was lost. `sync` and `check` stop with an error that names it.

## [0.10.0] - 2026-12-20

### Added

- When agsy can't sync, as with a typo in `.agsy/agents.toml` or a copy edited by hand, its hooks tell the AI, which can fix the problem, and show you the message. They never fail, so nothing is blocked. Before, the error went only to the tool's hook log.
- Gemini CLI runs a sync when a session starts, as the other tools do.

### Changed

- The hooks run `agsy sync --hook <event>`, which prints nothing or a JSON reply for the tool, instead of `agsy sync`.
- Grok Build's hooks are in `.grok/hooks/agsy.json`, in Grok Build's own format, instead of `.cursor/hooks.json`. Its Cursor-format hooks couldn't pass anything to the AI.
- `agsy install` removes a settings file that held only agsy's hooks when you drop that tool, instead of leaving it empty.

### Upgrading

Upgrade agsy, then run `agsy install` in each project. It replaces the old hooks and takes agsy's entries out of `.cursor/hooks.json`. Codex asks you to trust the changed hooks once, in `/hooks`, and Gemini CLI warns about them once. Everyone who works in the project needs agsy 0.10.0 or later, since an older agsy doesn't know `--hook`.

## [0.9.0] - 2026-12-20

### Added

- `agsy install` asks which tools you use, with checkboxes, and saves the answer in `.agsy/config.toml`. agsy writes copies and hooks only for those tools, and removes the copies it made for a tool you drop. `agsy install --tools claude-code,codex` skips the checkboxes. Without a `config.toml`, agsy writes for every tool, as before.
- A copy edited by hand is an error for `sync` and `check`, which name it, instead of being overwritten. Each copy's first line ends with a fingerprint to spot this. A copy with merge conflict markers is still rewritten.

### Changed

- agsy has one dependency, [questionary](https://github.com/tmbo/questionary), for the checkboxes. It's loaded only by `agsy install`, so `sync` and the hooks are as fast as before.

## [0.8.0] - 2026-12-20

### Changed

- **Breaking:** `agents.toml` and `agents.local.toml` move into a `.agsy/` folder, next to each tool's own folder, the way `.claude/` holds `settings.json` and `settings.local.json`. A project with the files at its root gets an error that points here.

### Upgrading from 0.7

Move both files into a new `.agsy/` folder, then run `agsy sync`:

```sh
mkdir .agsy
git mv agents.toml .agsy/agents.toml
mv agents.local.toml .agsy/agents.local.toml   # if you have local agents
agsy sync
```

The sync adds `/.agsy/agents.local.toml` to `.gitignore`. The old `/agents.local.toml` line can be deleted. The copies keep their names, so only their first comment line changes.

## [0.7.0] - 2026-12-20

### Changed

- **Breaking:** agents live in one file, `agents.toml`, with an `[agents.<name>]` section for each, instead of one Markdown file per agent in `agents/`. Local agents move from `agents/<name>.local.md` to `agents.local.toml`.
- An unknown field or section in `agents.toml` is an error, so a typo such as `readOnly` doesn't go unnoticed.
- `agsy install` creates `agents.toml` with a commented example, instead of an empty `agents/` folder.

### Upgrading from 0.6

For each `agents/<name>.md`, add a section to `agents.toml`. The frontmatter's `description` and `readonly` stay fields, and the text after the frontmatter becomes `instructions`:

```markdown
---
name: reviewer
description: Reviews code for bugs.
readonly: true
---

Review the changes. Don't edit files.
```

becomes

```toml
[agents.reviewer]
description = "Reviews code for bugs."
readonly = true
instructions = '''
Review the changes. Don't edit files.
'''
```

Then delete `agents/` and run `agsy sync`. The copies keep their names, so only their first comment line changes. Move local agents to `agents.local.toml` the same way. The next sync adds `/agents.local.toml` to `.gitignore`.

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
