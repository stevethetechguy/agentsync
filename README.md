# agentsync

Keep one `agents/` folder as the source of truth in each project, and copy those agents into the folders Claude Code, Grok Build, Gemini CLI and Codex each read.

agentsync is installed once per machine, like `ruff` or `pre-commit`. Projects don't contain a copy of it. They contain their `agents/` folder, the generated copies, and small hook files that call `agentsync`.

## Install

Once per machine, with [uv](https://docs.astral.sh/uv/):

```bash
uv tool install git+ssh://git@github.com/stevethetechguy/agentsync.git
```

## Updates

agentsync updates itself. When a coding tool starts a session in a project, its hook runs `agentsync start`. At most once a day, that also runs `uv tool upgrade agentsync` in the background. When a new version is installed, the next `agentsync start` restarts the watcher on the new code.

- Update right now: `uv tool upgrade agentsync`
- Turn off automatic updates: set `AGENTSYNC_AUTO_UPDATE=0`
- Update log: `~/.cache/agentsync/update.log`

When you change agentsync's code, bump `version` in `pyproject.toml` and `src/agentsync/__init__.py`. The watcher restarts only when the version changes.

## Set up a project

From anywhere inside the project:

```bash
agentsync install
```

That:

- creates `agents/` if needed,
- adds hooks so Claude Code, Grok Build, Gemini CLI and Codex run `agentsync start` when a session starts and `agentsync sync` after they edit files,
- adds git hooks in `.githooks/` and points `core.hooksPath` at them (unless the repo already uses another hooks path),
- adds the watcher's pid and log files to `.gitignore`,
- syncs every agent, and starts the watcher.

Run it again any time; it doesn't duplicate anything. It also replaces hook commands left by the older copy-into-the-project version (`python3 agentsync/agentsync.py ...`).

The generated copies are committed, so a fresh clone works in every tool without agentsync installed. You only need agentsync to edit `agents/`.

## Agent files

One Markdown file per agent in `agents/`. The filename must match `name`, using lowercase letters, digits and hyphens. A `README.md` in `agents/` is ignored.

```markdown
---
name: example-qa
description: Answers questions about this project. Use when you want answers, not edits.
readonly: true
---

You answer questions about this project. You do not edit files.
```

`readonly: true` becomes each tool's restriction: Claude Code gets `tools: Read, Grep, Glob`, Grok Build gets `readonly: true`, and Gemini CLI gets only `read_file` and `grep_search`. agentsync doesn't map `readonly` for Codex.

## Commands

```bash
agentsync install    # set up a project
agentsync sync       # copy once
agentsync check      # exit 1 if any copy is out of date; changes nothing (good for CI)
agentsync start      # start the watcher in the background, and check for an update once a day
agentsync stop       # stop the watcher
agentsync watch      # watch in the foreground
agentsync --version
```

## What it writes

| Tool | Folder |
|---|---|
| Claude Code | `.claude/agents/` |
| Grok Build | `.cursor/agents/` and `.grok/agents/` |
| Gemini CLI | `.gemini/agents/` |
| Codex | `.codex/agents/` (TOML) |

It also writes `.agentsync.json`, the list of files it generated. **agentsync only ever deletes files on that list.** An agent you make directly in a tool's folder, for example with Claude Code's `/agents` command, is left alone.

## Git hooks

- **pre-commit** blocks a commit only when it changes a file in `agents/` without the matching copies, and lists what to stage. Other commits go through.
- **post-checkout** and **post-merge** sync after you switch branches or pull.

Each hook does nothing if agentsync isn't installed.

## Development

```bash
uv sync
uv run pytest
```
