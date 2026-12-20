# agsy

[![PyPI](https://img.shields.io/pypi/v/agsy?label=pypi)](https://pypi.org/project/agsy/)
[![tests](https://github.com/stevethetechguy/agsy/actions/workflows/test.yml/badge.svg)](https://github.com/stevethetechguy/agsy/actions/workflows/test.yml)
[![python](https://img.shields.io/pypi/pyversions/agsy?label=python)](https://pypi.org/project/agsy/)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Write your AI coding agents once. Use them in Claude Code, Codex, Gemini CLI and Grok Build.

Each coding tool reads its agents from its own folder, in its own format. agsy keeps all your agents in one file, `.agsy/agents.toml`, and writes the copy each tool expects.

```console
$ agsy sync
wrote .claude/agents/reviewer.md
wrote .cursor/agents/reviewer.md
wrote .grok/agents/reviewer.md
wrote .gemini/agents/reviewer.md
wrote .codex/agents/reviewer.toml
```

- **One file for all your agents.** Add a section to `.agsy/agents.toml` for each one. Each tool gets its own format: Markdown with frontmatter, or TOML for Codex.
- **Stays in sync on its own.** Hooks run a sync when a session starts and after the AI edits a file. If something's wrong, such as a typo in `.agsy/agents.toml`, the hook tells the AI so it can fix it, and shows you the message. It never blocks the tool.
- **Leaves your files alone.** It only removes or overwrites files it generated, never an agent you made in a tool's folder, and it won't overwrite a copy someone edited by hand.
- **Small.** About 350 lines of Python code, with no background process and no network access. Its one dependency, [questionary](https://github.com/tmbo/questionary), draws the checkboxes in `agsy install`.
- **Works on a fresh clone.** Commit the copies, and every tool has every agent.

## Installation

With [uv](https://docs.astral.sh/uv/):

```sh
uv tool install agsy
```

Or with [pipx](https://pipx.pypa.io):

```sh
pipx install agsy
```

agsy runs on macOS, Linux and Windows, with Python 3.12 or later. uv downloads a suitable Python for you if you don't have one.

## Quick start

In your project:

```sh
agsy install
```

It asks which tools you use, adds the sync hooks to their settings and creates `.agsy/agents.toml`. Add an agent to it:

```toml
[agents.reviewer]
description = "Reviews code changes for bugs. Use after making edits."
readonly = true
instructions = '''
You review the current changes for bugs, missing tests and unclear names.
Report what you find. Don't edit files.
'''
```

It reaches every tool the next time a session starts or the AI edits a file. To sync right away, run `agsy sync`. Commit `.agsy/agents.toml` and the copies.

## .agsy/agents.toml

Each agent is an `[agents.<name>]` section. The name is lowercase letters, digits and hyphens.

| Field | | |
|---|---|---|
| `description` | required | When to use the agent. The tools show it, and use it to decide when to delegate. |
| `readonly` | optional | `true` limits the agent to reading files, in each tool's own way. |
| `tools` | optional | The tools that get the agent, such as `["gemini-cli"]`. Without it, the agent goes to every tool in `.agsy/config.toml`. |
| `instructions` | required | What the agent does, usually Markdown. Text between `'''` and `'''` is used exactly as written, with nothing to escape. |

An unknown field or section is an error, so a typo such as `readOnly` doesn't go unnoticed.

### Local agents

Put agents you want to keep on your machine in `.agsy/agents.local.toml`, in the same format. agsy syncs them like any other agent, with `.local` in each copy's name, such as `.claude/agents/<name>.local.md`. It also adds lines to the project's `.gitignore` that ignore `.agsy/agents.local.toml` and those copies, so local agents are never committed. `agsy install` adds the lines too, so they're in place before anyone makes a local agent.

A local agent can't share its name with a project agent, and `.agsy/agents.toml` is still needed, even with no agents in it.

## Choosing tools

`agsy install` asks which tools you use, with checkboxes, and saves the answer in `.agsy/config.toml`:

```toml
tools = ["claude-code", "codex"]
```

agsy writes copies and hooks only for those tools. To change them, run `agsy install` again, or edit the list and run `agsy sync`. The copies agsy made for a tool you drop are removed, and `agsy install` also takes out its hook. If `config.toml` is missing, `sync` and `check` stop with an error rather than guess. In scripts and CI, `agsy install --tools claude-code,codex` skips the checkboxes.

To give an agent to only some of those tools, list them in its `tools` field:

```toml
[agents.researcher]
description = "Researches a question across the codebase."
tools = ["gemini-cli"]
instructions = '''
...
'''
```

A tool in an agent's list that isn't in `config.toml` is skipped. So taking a tool off an agent's list, or dropping it from `config.toml`, removes that agent's copy from the tool's folder on the next sync.

## What it writes

| Tool | In `config.toml` | Agents | Hooks |
|---|---|---|---|
| Claude Code | `claude-code` | `.claude/agents/<name>.md` | `.claude/settings.json` |
| Codex | `codex` | `.codex/agents/<name>.toml` | `.codex/hooks.json` |
| Gemini CLI | `gemini-cli` | `.gemini/agents/<name>.md` | `.gemini/settings.json` |
| Grok Build | `grok-build` | `.cursor/agents/<name>.md` and `.grok/agents/<name>.md` | `.grok/hooks/agsy.json` |

`readonly: true` becomes `tools: Read, Grep, Glob` for Claude Code, `readonly: true` for Grok Build, and only `read_file` and `grep_search` for Gemini CLI. Codex has no equivalent, so it isn't mapped.

Each copy starts with a comment, `Generated by agsy from .agsy/agents.toml`, which ends with a fingerprint of the copy. agsy only ever removes or overwrites files with that comment. If a file without it is where a copy belongs, such as your own agent with the same name, `agsy sync` and `agsy check` stop with an error that names it. If someone edits a copy by hand, `agsy sync` and `agsy check` stop with an error that names it, instead of overwriting the change.

`agsy install` adds hook entries that run `agsy sync --hook <event>` to each settings file, and leaves everything else in it as it was. Running it again changes nothing. Since the hooks run agsy, everyone who works in the project with these tools should install it, as with pre-commit. Without agsy, the copies still work, but each tool reports a failed hook.

## When something's wrong

If agsy can't sync, for example after a typo in `.agsy/agents.toml` or a hand edit to a copy, the hook doesn't fail. It replies with the problem, which goes to the AI, so it can fix it, and to you:

```text
agsy: .agsy/agents.toml: [agents.reviewer]: unknown field 'readOnly'. The fields are description, readonly, tools, instructions.
```

Nothing is blocked, and each tool keeps the last good copies until the problem is fixed. Who sees the problem depends on what each tool lets a hook do:

| Tool | When a session starts | After the AI edits a file |
|---|---|---|
| Claude Code | The AI and you | The AI and you |
| Codex | The AI and you | The AI and you |
| Gemini CLI | The AI and you | The AI and you |
| Grok Build | You | The AI and you |

`codex exec` runs no session-start hooks, and Codex runs a project's hooks only after you trust them in `/hooks`. To stop a broken file before it reaches anyone else, run `agsy check` in CI.

## Commands

```text
agsy install   choose your tools, add sync hooks to their settings, then sync
agsy sync      copy the agents in .agsy/agents.toml into each tool's folder
agsy check     report on agsy's files and the copies, and exit 1 if anything is wrong
agsy watch     sync on every change to .agsy/agents.toml until Ctrl+C
```

`agsy help`, `agsy --help` or `-h` lists the commands, and `agsy --version`, `-V` or `-v` shows the version. Run the commands anywhere in the project. agsy works from the root of the git repository. `sync` prints nothing when everything is already in sync.

## CI and pre-commit

`agsy check` changes nothing. It reports on each of agsy's files, then the copies, and shows every broken file at once:

```console
$ agsy check
error  .agsy/agents.toml: [agents.reviewer]: unknown field 'readOnly'. The fields are description, readonly, tools, instructions.
ok     .agsy/agents.local.toml: 1 local agent
error  no .agsy/config.toml in /path/to/project. Run agsy install to choose your tools.
       The copies are checked once the errors above are fixed.
```

It exits with 1 when anything is wrong, so it can fail a CI job.

With [pre-commit](https://pre-commit.com), add this to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/stevethetechguy/agsy
    rev: v0.12.0
    hooks:
      - id: agsy-check
```

## Updating and uninstalling

```sh
uv tool upgrade agsy      # or: pipx upgrade agsy
uv tool uninstall agsy    # or: pipx uninstall agsy
```

[CHANGELOG.md](CHANGELOG.md) lists what changed in each release. Before uninstalling, remove the `agsy sync` hook entries from the four settings files. The copies are ordinary files, so every tool keeps its agents.

## Contributing

Issues and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) covers running the tests and making a release.

## License

[MIT](LICENSE)
