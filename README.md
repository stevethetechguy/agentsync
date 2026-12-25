<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/stevethetechguy/asink-cli/main/assets/asink-logo-dark.png">
  <img alt="asink" src="https://raw.githubusercontent.com/stevethetechguy/asink-cli/main/assets/asink-logo.png" width="360">
</picture>

[![PyPI](https://img.shields.io/pypi/v/asink-cli?label=pypi)](https://pypi.org/project/asink-cli/)
[![tests](https://github.com/stevethetechguy/asink-cli/actions/workflows/test.yml/badge.svg)](https://github.com/stevethetechguy/asink-cli/actions/workflows/test.yml)
[![python](https://img.shields.io/pypi/pyversions/asink-cli?label=python)](https://pypi.org/project/asink-cli/)
[![license](https://img.shields.io/badge/license-MIT-green)](https://github.com/stevethetechguy/asink-cli/blob/main/LICENSE)

Write your AI coding agents once. Use them in Claude Code, Codex, Gemini CLI, Grok Build and Antigravity.

An agent is a set of instructions you save under a name, such as a code reviewer, so your AI tool can hand work to it. Each tool wants its agents in its own folder and format. You keep yours in one file, and asink writes each tool's copy.

It's for you if you use two or more of these tools, or work with people who use different ones. With only one, you don't need it yet.

asink never overwrites an agent you wrote yourself, and it stops if a tool can't enforce an agent's limits:

```console
$ asink sync        # one agent, three tools
wrote .claude/agents/reviewer.md
wrote .codex/agents/reviewer.toml
wrote .gemini/agents/reviewer.md

$ asink sync        # the same agent, now with can = ["read"], so it can only read
asink: .asink/agents.toml: [agents.reviewer]: Codex can't keep an agent from
editing files, so reviewer can't be held to can = ["read"] there. Leave it out
with tools = ["claude-code", "gemini-cli"], or delete the can line, which removes
all of reviewer's limits.

$ asink sync        # with that tools line added
wrote .claude/agents/reviewer.md
wrote .gemini/agents/reviewer.md
removed .codex/agents/reviewer.toml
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
   Report what you find.
   '''
   ```

   This agent can use every tool your session has. To limit it, see [What works where](#what-works-where).

3. Run `asink sync`.

4. Start a new session in one of your tools, and ask it to use the reviewer agent.

From then on, the copies update when a session starts and after the AI edits a file. Codex waits until you trust the hooks in `/hooks`, and Gemini CLI and Grok Build until you trust the folder.

Commit `.asink/`, the copies and the settings files `init` changed, so every tool has every agent on a fresh clone. Everyone who works in the project should install asink. Without it, the copies still work, but each tool reports a failed hook.

**Already have agents?** Run `asink import`. It shows the agents in your tools' folders and what would change for each, and you choose which ones asink takes over. It saves your originals in `.asink/imported/` before it replaces them. [More on importing](https://github.com/stevethetechguy/asink-cli/blob/main/docs/import.md).

## What works where

| | Claude Code | Codex | Gemini CLI | Grok Build | Antigravity |
|---|---|---|---|---|---|
| Agents | yes | yes | yes | yes | yes |
| Agents with `can = ["read"]` | yes | no | yes | only with `"web"` too | no |
| Skills | yes | yes | yes | yes | yes |
| MCP servers | yes | yes | yes | yes | no `bearer` or `headers` |
| Your own hooks, on macOS and Linux | yes | yes | no | Terminal UI | yes |
| Permissions | yes | no `allow` | yes | Terminal UI | CLI, no `allow` |

To limit an agent, list what it can do: `can = ["read"]` for one that only reads, or `can = ["read", "shell"]` for one that also runs commands. With `shell`, a command can still change files and reach the network. In Claude Code, `"agents"` lets it start other agents, even ones with fewer limits, so it can get done what it can't do itself. Where a tool can't enforce that, asink stops with an error. An agent with no limits can use every tool its session has. [More on limits, models and local agents](https://github.com/stevethetechguy/asink-cli/blob/main/docs/agents.md). Grok Build's limits have gaps: it also reads Claude Code's copies, without all their limits, and a limit has no effect when a whole session runs as that agent.

## More than agents

<a id="skills"></a><a id="mcp-servers"></a><a id="hooks"></a><a id="permissions"></a>
asink can also share [skills](https://github.com/stevethetechguy/asink-cli/blob/main/docs/skills.md), [MCP servers](https://github.com/stevethetechguy/asink-cli/blob/main/docs/mcp-servers.md), [hooks](https://github.com/stevethetechguy/asink-cli/blob/main/docs/hooks.md) and [permissions](https://github.com/stevethetechguy/asink-cli/blob/main/docs/permissions.md) between your tools. Each is off until you add it. Hooks and permissions catch mistakes. They aren't a security boundary.

## Before you rely on it

- **Your files stay yours.** asink stops rather than overwrite an agent you made or a copy someone edited by hand. In a project, it never changes a file outside it. [What it writes](https://github.com/stevethetechguy/asink-cli/blob/main/docs/files.md)
- **On Windows,** a cloned project could hold an `asink.cmd` that runs in asink's place. [Set one variable](https://github.com/stevethetechguy/asink-cli/blob/main/docs/files.md#windows) to stop it.
- **Before you uninstall,** [take out your hooks, servers and permissions](https://github.com/stevethetechguy/asink-cli/blob/main/docs/install.md#uninstalling). Hooks left behind can block every shell command.
- **It's small.** There's no background process, and no network access except in `asink upgrade`.

`asink check` changes nothing, and exits with 1 if anything is wrong, so it [works in CI and pre-commit](https://github.com/stevethetechguy/asink-cli/blob/main/docs/commands.md).

## Docs

[Install](https://github.com/stevethetechguy/asink-cli/blob/main/docs/install.md) · [Agents](https://github.com/stevethetechguy/asink-cli/blob/main/docs/agents.md) · [Import](https://github.com/stevethetechguy/asink-cli/blob/main/docs/import.md) · [Open models](https://github.com/stevethetechguy/asink-cli/blob/main/docs/open-models.md) · [Every project](https://github.com/stevethetechguy/asink-cli/blob/main/docs/global.md) · [Skills](https://github.com/stevethetechguy/asink-cli/blob/main/docs/skills.md) · [MCP servers](https://github.com/stevethetechguy/asink-cli/blob/main/docs/mcp-servers.md) · [Hooks](https://github.com/stevethetechguy/asink-cli/blob/main/docs/hooks.md) · [Permissions](https://github.com/stevethetechguy/asink-cli/blob/main/docs/permissions.md) · [Files](https://github.com/stevethetechguy/asink-cli/blob/main/docs/files.md) · [Commands](https://github.com/stevethetechguy/asink-cli/blob/main/docs/commands.md)

## Contributing

Issues and pull requests are welcome: see [CONTRIBUTING.md](https://github.com/stevethetechguy/asink-cli/blob/main/CONTRIBUTING.md). Report a security problem [privately](https://github.com/stevethetechguy/asink-cli/blob/main/SECURITY.md). [Releases](https://github.com/stevethetechguy/asink-cli/releases) lists what changed.

## License

[MIT](https://github.com/stevethetechguy/asink-cli/blob/main/LICENSE)
