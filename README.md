# agentsync

Keep one `agents/` folder as the source of truth in each project, and copy those agents into the folders Claude Code, Grok Build, Gemini CLI and Codex each read.

agentsync is installed once per machine, like `ruff` or `pre-commit`. Projects don't contain a copy of it. They contain their `agents/` folder, the generated copies, and small hook files that call `agentsync`.

## Install

Once per machine, with [uv](https://docs.astral.sh/uv/). This installs the newest release:

```bash
uv tool install git+ssh://git@github.com/stevethetechguy/agentsync.git@v0.3.0
```

For another version, put its tag after the `@`. Every version is on the [Releases](https://github.com/stevethetechguy/agentsync/releases) page, and [CHANGELOG.md](CHANGELOG.md) says what changed in each.

## Updates

agentsync follows releases. When a coding tool starts a session in a project, its hook runs `agentsync start`. At most once a day, that also checks the repo for a newer release tag and, if there is one, installs it in the background. The next `agentsync start` restarts the watcher on the new version.

It never installs unreleased code from `main`, and never moves to an older version.

- Update now: `agentsync update`
- Stay on the version you have: set `AGENTSYNC_AUTO_UPDATE=0`
- Update log: `~/.cache/agentsync/update.log`

Only copies installed from git with `uv tool install` update themselves. A development checkout doesn't.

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
agentsync start      # start the watcher in the background, and check for a new release once a day
agentsync stop       # stop the watcher
agentsync watch      # watch in the foreground
agentsync update     # install the newest release now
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

Work on a branch and merge to `main` through a pull request once the tests pass. Merging doesn't release anything; machines only get a version when it's tagged.

## Releasing

1. On the branch, set the new `version` in `pyproject.toml`, add a section for it at the top of `CHANGELOG.md`, and update the install line in this README. The tests fail if any of the three disagree.
2. Merge the pull request.
3. Tag `main` and push the tag:

   ```bash
   git checkout main && git pull
   git tag v0.3.0
   git push origin v0.3.0
   ```

The release workflow checks that the tag matches the version and is on `main`, runs the tests, builds the package, and publishes the GitHub Release with that version's changelog section. Every machine running agentsync picks it up within a day.

Pick the number with [Semantic Versioning](https://semver.org): patch (0.3.0 → 0.3.1) for a bug fix, minor (0.3 → 0.4) for a new feature, major (0.x → 1.0) for a change that breaks something.
