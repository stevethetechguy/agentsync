# Installation

[README](../README.md) · **Install** · [Agents](agents.md) · [Import](import.md) · [Open models](open-models.md) · [Every project](global.md) · [Skills](skills.md) · [MCP servers](mcp-servers.md) · [Hooks](hooks.md) · [Permissions](permissions.md) · [Files](files.md) · [Commands](commands.md)

With [uv](https://docs.astral.sh/uv/):

```sh
uv tool install asink-cli
```

Or with [pipx](https://pipx.pypa.io):

```sh
pipx install asink-cli
```

The package is `asink-cli`, since PyPI doesn't allow the name `asink`. The command it installs is `asink`.

asink runs on macOS, Linux and Windows, with Python 3.12.11 or later, but not 3.13.0 to 3.13.3, since 3.12.11 and 3.13.4 are the first releases that can follow symlinks as strictly as asink needs. uv downloads a Python for you if you have none. On an older one, such as Ubuntu 24.04's 3.12.3, uv and pipx install an older asink instead, so name a newer Python: `uv tool install --python 3.14 asink-cli`, or `pipx install --python 3.14 asink-cli` if you have it. On 3.13.0 to 3.13.3, as Ubuntu 25.04 has, uv installs this asink anyway, since it checks only the lowest version asink needs. Every command then stops with a message that names your Python and the fix, `uv tool install --python 3.14 --reinstall asink-cli`, which uv runs on a Python 3.14 it downloads if you don't have one.

asink's one dependency, [questionary](https://github.com/tmbo/questionary), draws the checkboxes in `asink init` and `asink import`.

## Upgrading and uninstalling

```sh
asink upgrade                  # the newest version
asink upgrade 0.13.0           # the version you name
uv tool uninstall asink-cli    # or: pipx uninstall asink-cli
```

`asink upgrade` uses the tool that installed asink, uv or pipx. It looks for that tool only in the full paths on your PATH, never in the current folder, and on Windows only as `uv.exe` or `pipx.exe`. If it isn't there, asink prints the command for you to run. A version that doesn't exist is an error, and asink stays as it is. Plain `asink upgrade` never moves to an older version.

From 0.16.0, a `readonly` agent can't go to Codex or Antigravity, since neither can enforce it: before, its Codex copy had no limits, and its Antigravity copy could use every MCP server. If one of yours goes to either, every sync, check and hook stops with [an error](agents.md#what-each-tool-can-enforce), and every copy stays as it was until you do one of these:

- Give the agent the `tools` list the error names, which leaves those tools out. The next sync removes its copies there. If the agent goes only to Codex or Antigravity, the error has no list to name: to keep `readonly`, give the agent a tool from your `config.toml` that can enforce it, such as `tools = ["claude-code"]`.
- Drop `readonly`, if the agent may edit files, run commands and use your MCP servers in every tool.

Do the same in `.asink/agents.local.toml` and `~/.asink/agents.toml`. Other agents' copies don't change. Everyone who works in a project needs 0.16.0 before its agents use `can`, `mcp` or `model`: an older asink stops at a field it doesn't know, rather than write a copy without it.

Everyone who works in a project needs 0.17.0 before its `agents.toml` has `[skills]`, and so does every machine that shares your `~/.asink/agents.toml` before it has `[skills]`, `[mcp.<name>]`, `[hooks.<name>]` or `[permissions.<name>]`.

From 0.17.0, on Windows, a link in a project that leads to a network folder is an error, wherever asink reads: [What it writes](files.md) says which links those are. Remove the link, or use a relative one that stays in the project. Links in your home folder work as before.

From 0.18.0, asink stops at a few things that could make it hang: a key or `[section]` name with more than 50 parts in one of its TOML files, and a skill with more than 20 of `$ARGUMENTS[` or `${CLAUDE_` left open on one line, or with names such as `$1` more than 4 deep inside one another.

From 0.19.0, a character an AI reads but you can't see is an error in an agent's `description` or `instructions`, and in a skill's `.md` and `.txt` files. [Agents](agents.md#asinkagentstoml) says which ones, and [Skills](skills.md) what else is refused there. Take out the character the error names. Until then, no copy in that project is updated. A bug in asink also exits with 70 now, not 1, when you run a command by hand.

If you ran `asink init --global` before 0.15.1, run `asink sync --global` or `asink init --global` in a terminal, outside any project, after upgrading, so your global hooks name asink's Python by its full path. Until they do, Claude Code, Codex, Gemini CLI and Grok Build's Terminal UI show you a line as a session starts, if they run your global hooks there. It says to update the hooks, or, if asink can't, how to see why. Antigravity and Grok Build's Agents Window show nothing, so if you use only those, run `asink check --global` to find out. [Agents for every project](global.md) has the details.

[Releases](https://github.com/stevethetechguy/asink-cli/releases) lists what changed in each version.

### Uninstalling

Before uninstalling, remove the `asink sync` hook entries from each tool's settings file. If you defined MCP servers, hooks or permissions, delete their sections and run `asink sync --global` in a terminal first. Otherwise the servers and rules stay in each tool, and the hooks' entries block every shell command once asink is gone. The copies are ordinary files, so every tool keeps its agents.
