<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/stevethetechguy/asink-cli/main/assets/asink-logo-dark.png">
  <img alt="asink" src="https://raw.githubusercontent.com/stevethetechguy/asink-cli/main/assets/asink-logo.png" width="360">
</picture>

[![PyPI](https://img.shields.io/pypi/v/asink-cli?label=pypi)](https://pypi.org/project/asink-cli/)
[![tests](https://github.com/stevethetechguy/asink-cli/actions/workflows/test.yml/badge.svg)](https://github.com/stevethetechguy/asink-cli/actions/workflows/test.yml)
[![python](https://img.shields.io/pypi/pyversions/asink-cli?label=python)](https://pypi.org/project/asink-cli/)
[![license](https://img.shields.io/badge/license-MIT-green)](https://github.com/stevethetechguy/asink-cli/blob/main/LICENSE)

Write your AI coding agents once. Use them in Claude Code, Codex, Gemini CLI, Grok Build and Antigravity.

You keep them in one file, and asink writes the copy each tool expects. It never overwrites an agent you wrote yourself, and it stops if a tool can't enforce an agent's limits:

```console
$ asink sync        # one agent, five tools
wrote .claude/agents/reviewer.md
wrote .codex/agents/reviewer.toml
wrote .gemini/agents/reviewer.md
wrote .cursor/agents/reviewer.md
wrote .grok/agents/reviewer.md
wrote .agents/agents/reviewer.md

$ asink sync        # the same agent, now with readonly = true
asink: .asink/agents.toml: [agents.reviewer]: Codex can't keep an agent from
editing files, and Antigravity can't keep one off your MCP servers, so reviewer
can't be readonly there. Leave them out with tools = ["claude-code",
"gemini-cli", "grok-build"], or drop readonly.
```

The second sync changed no files.

## Installation

With [uv](https://docs.astral.sh/uv/):

```sh
uv tool install --python 3.14 asink-cli
```

Or with [pipx](https://pipx.pypa.io):

```sh
pipx install --python 3.14 asink-cli
```

It runs on macOS, Linux and Windows. Keep the `--python 3.14`: on an older Python, such as 3.12.10, you can get an old asink without a word. uv downloads Python 3.14 if you don't have it. [More on installing](https://github.com/stevethetechguy/asink-cli/blob/main/docs/install.md)

## Quick start

1. In your project, run `asink init`. It asks which tools you use, with all five checked, so uncheck those you don't. Then it adds a hook to each one's settings that keeps the copies in sync.

2. Add an agent to `.asink/agents.toml`:

   ```toml
   [agents.reviewer]
   description = "Reviews code changes for bugs. Use after making edits."
   instructions = '''
   You review the current changes for bugs, missing tests and unclear names.
   Report what you find. Don't edit files.
   '''
   ```

3. Run `asink sync`.

4. Start a new session in one of your tools, and ask it to use the reviewer agent.

From then on, the copies update when a session starts and after the AI edits a file. Codex waits until you trust the hooks in `/hooks`, and Gemini CLI and Grok Build until you trust the folder.

Commit `.asink/`, the copies and the settings files `init` changed, so every tool has every agent on a fresh clone. Everyone who works in the project should install asink. Without it, the copies still work, but each tool reports a failed hook.

**Already have agents?** Run `asink import`. It shows the agents in your tools' folders and what would change for each, and you choose which ones asink takes over. It saves your originals in `.asink/imported/` before it replaces them. [More on importing](https://github.com/stevethetechguy/asink-cli/blob/main/docs/import.md).

## What works where

| | Claude Code | Codex | Gemini CLI | Grok Build | Antigravity |
|---|---|---|---|---|---|
| Agents | yes | yes | yes | yes | yes |
| `readonly` agents | yes | no | yes | yes | no |
| Skills | yes | yes | yes | yes | yes |
| MCP servers | yes | yes | yes | yes | no `bearer` or `headers` |
| Your own hooks, on macOS and Linux | yes | yes | no | Terminal UI | yes |
| Permissions | yes | no `allow` | yes | Terminal UI | CLI, no `allow` |

Where `readonly` says no, asink stops with an error. An agent with no limits can use every tool its session has. [More on limits, models and local agents](https://github.com/stevethetechguy/asink-cli/blob/main/docs/agents.md). Grok Build's limits have gaps: it also reads Claude Code's copies, without all their limits, and `readonly` has no effect when a whole session runs as that agent.

## More than agents

Each of these is off until you add a section for it. The last three go only in [your home folder](https://github.com/stevethetechguy/asink-cli/blob/main/docs/global.md), so a cloned project can't bring its own through asink.

### Skills

Keep them in `.agents/skills/`, and asink copies them for Claude Code. By their docs, the other tools read them there. asink refuses characters you can't see, and parts it knows can run commands or grant tools, but doesn't judge the rest, so read a skill before you use it. [Skills](https://github.com/stevethetechguy/asink-cli/blob/main/docs/skills.md)

### MCP servers

Define a server once for every tool. Write the names of variables, never the secrets: asink stops at many pasted keys, but can't recognize them all. [MCP servers](https://github.com/stevethetechguy/asink-cli/blob/main/docs/mcp-servers.md)

### Hooks

A script of yours can block a shell command before the AI runs it. It catches mistakes. It isn't a security boundary: a project's settings can switch your hooks off in Claude Code, Codex and Antigravity, maybe without a word, and an AI can get around one. [Hooks](https://github.com/stevethetechguy/asink-cli/blob/main/docs/hooks.md)

### Permissions

Say once which commands to allow, ask about or deny. A deny isn't a wall either: `git -C . push` gets past a rule for `git push`. For a real limit, use a sandbox. The rules haven't been tested on Windows. [Permissions](https://github.com/stevethetechguy/asink-cli/blob/main/docs/permissions.md)

## Before you rely on it

- **Your files stay yours.** asink stops rather than overwrite an agent you made or a copy someone edited by hand. In a project, it never changes a file outside it. [What it writes](https://github.com/stevethetechguy/asink-cli/blob/main/docs/files.md)
- **On Windows,** a cloned project could hold an `asink.cmd` that runs in asink's place. [Set one variable](https://github.com/stevethetechguy/asink-cli/blob/main/docs/files.md#windows) to stop it.
- **Before you uninstall,** [take out your hooks, servers and permissions](https://github.com/stevethetechguy/asink-cli/blob/main/docs/install.md#uninstalling). Hooks left behind can block every shell command.
- **It's small.** There's no background process, and no network access except in `asink upgrade`.

`asink check` changes nothing, and exits with 1 if anything is wrong, so it [works in CI and pre-commit](https://github.com/stevethetechguy/asink-cli/blob/main/docs/commands.md).

## Docs

[Install](https://github.com/stevethetechguy/asink-cli/blob/main/docs/install.md) · [Agents](https://github.com/stevethetechguy/asink-cli/blob/main/docs/agents.md) · [Import](https://github.com/stevethetechguy/asink-cli/blob/main/docs/import.md) · [Every project](https://github.com/stevethetechguy/asink-cli/blob/main/docs/global.md) · [Skills](https://github.com/stevethetechguy/asink-cli/blob/main/docs/skills.md) · [MCP servers](https://github.com/stevethetechguy/asink-cli/blob/main/docs/mcp-servers.md) · [Hooks](https://github.com/stevethetechguy/asink-cli/blob/main/docs/hooks.md) · [Permissions](https://github.com/stevethetechguy/asink-cli/blob/main/docs/permissions.md) · [Files](https://github.com/stevethetechguy/asink-cli/blob/main/docs/files.md) · [Commands](https://github.com/stevethetechguy/asink-cli/blob/main/docs/commands.md)

## Contributing

Issues and pull requests are welcome: see [CONTRIBUTING.md](https://github.com/stevethetechguy/asink-cli/blob/main/CONTRIBUTING.md). Report a security problem [privately](https://github.com/stevethetechguy/asink-cli/blob/main/SECURITY.md). [Releases](https://github.com/stevethetechguy/asink-cli/releases) lists what changed.

## License

[MIT](https://github.com/stevethetechguy/asink-cli/blob/main/LICENSE)
