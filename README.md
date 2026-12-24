<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/stevethetechguy/asink-cli/main/assets/asink-logo-dark.png">
  <img alt="asink" src="https://raw.githubusercontent.com/stevethetechguy/asink-cli/main/assets/asink-logo.png" width="360">
</picture>

[![PyPI](https://img.shields.io/pypi/v/asink-cli?label=pypi)](https://pypi.org/project/asink-cli/)
[![tests](https://github.com/stevethetechguy/asink-cli/actions/workflows/test.yml/badge.svg)](https://github.com/stevethetechguy/asink-cli/actions/workflows/test.yml)
[![python](https://img.shields.io/pypi/pyversions/asink-cli?label=python)](https://pypi.org/project/asink-cli/)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Write your AI coding agents once. Use them in Claude Code, Codex, Gemini CLI, Grok Build and Antigravity.

Each coding tool reads its agents from its own folder, in its own format. asink keeps all your agents in one file, `.asink/agents.toml`, and writes the copy each tool expects.

It can share four more things, once you add a section for them. It copies your [skills](#skills) to the folder Claude Code reads, and the other tools read them where you keep them. It adds the [MCP servers](#mcp-servers) you define to each tool's settings. On macOS and Linux, it runs your own [hooks](#hooks), scripts that can block a shell command before the AI runs it. It turns your [permissions](#permissions), the commands to allow, ask about or deny, into each tool's own rules.

```console
$ asink sync
wrote .claude/agents/reviewer.md
wrote .codex/agents/reviewer.toml
wrote .gemini/agents/reviewer.md
wrote .cursor/agents/reviewer.md
wrote .grok/agents/reviewer.md
wrote .agents/agents/reviewer.md
```

- **One file for all your agents.** Add a section to `.asink/agents.toml` for each one. Each tool gets its own format: Markdown with frontmatter, or TOML for Codex.
- **Stays in sync on its own.** Hooks run a sync when a session starts and after the AI edits a file. If something's wrong, such as a typo in `.asink/agents.toml`, the hook tells the AI so it can fix it, and shows you the message. It never blocks the tool.
- **Leaves your files alone.** It only removes or overwrites files it generated, never an agent you made in a tool's folder, and it won't overwrite a copy someone edited by hand. In a project, it never changes a file outside it or in `.git`, and never reads agents from outside it.
- **Small.** A short Python program, with no background process, and no network access except in `asink upgrade`. Its one dependency, [questionary](https://github.com/tmbo/questionary), draws the checkboxes in `asink init`.
- **Works on a fresh clone.** Commit the copies, and every tool has every agent.

## Installation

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

## Quick start

In your project:

```sh
asink init
```

It asks which tools you use, adds the sync hooks to their settings and creates `.asink/agents.toml`. Add an agent to it:

```toml
[agents.reviewer]
description = "Reviews code changes for bugs. Use after making edits."
instructions = '''
You review the current changes for bugs, missing tests and unclear names.
Report what you find. Don't edit files.
'''
```

It reaches every tool the next time a session starts or the AI edits a file. To sync right away, run `asink sync`. Commit `.asink/agents.toml` and the copies.

## .asink/agents.toml

Each agent is an `[agents.<name>]` section. The name is lowercase letters, digits and hyphens, but not one Windows keeps for a device, such as `con`, `nul` or `com1`, since its copies couldn't be files there.

| Field | | |
|---|---|---|
| `description` | required | When to use the agent. The tools show it, and use it to decide when to delegate. |
| `readonly` | optional | `true` keeps the agent from editing files, running commands and using MCP servers, in each tool's own way. [Limiting an agent](#limiting-an-agent) says which tools can. |
| `can` | optional | What the agent can do beyond reading: any of `edit`, `shell` and `web`, such as `["edit", "web"]`. The tools for everything else are withheld, but with `shell`, a command can still change files and reach the network. Not with `readonly`. |
| `mcp` | optional | The MCP servers an agent with `readonly` or `can` can still use, by name, such as `["github"]`. |
| `model` | optional | The model the agent uses in each tool, such as `{ claude-code = "opus" }`. [Choosing models](#choosing-models) has more. |
| `tools` | optional | The tools that get the agent, such as `["gemini-cli"]`. Without it, the agent goes to every tool in `.asink/config.toml`. |
| `instructions` | required | What the agent does, usually Markdown. Text between `'''` and `'''` is used exactly as written, with nothing to escape, except that whitespace at the ends of lines, such as spaces and tabs, and blank lines at the end are dropped, as whitespace fixers such as pre-commit's would drop them from the copies. A line that starts with `<<<<<<<` or `>>>>>>>` is taken for a merge conflict, so indent one you mean as an example. |

An unknown field or section is an error, so a typo such as `readOnly` doesn't go unnoticed. So is a file that isn't UTF-8, as TOML requires, rather than characters lost in the copies. A BOM at its start, as Notepad can add, is fine.

A character an AI reads but you can't see is an error too, in a `description` or `instructions`, since it could hide words from you: Unicode tags, zero-width characters, those that change the text's direction, and control characters other than tabs, line breaks and form feeds. asink names the line and the character's code, so you can take it out. The ones in emoji such as families, and in scripts such as Persian and Hindi, are fine, and so is a single soft hyphen or left-to-right mark. A single right-to-left mark is fine only on a line with Hebrew, Arabic or other right-to-left letters. The tags in the flags of England, Scotland and Wales aren't, nor are the characters from U+E0100 that pick a variant of a Japanese kanji, or an icon font's from U+F0001, such as Nerd Fonts' Material Design icons. Icons from U+E000 to U+F8FF are fine.

### Limiting an agent

An agent with no `readonly` or `can` can use every tool the session has. To limit it, set one of them:

```toml
[agents.implementer]
description = "Makes the change a plan describes. Doesn't run commands."
can = ["edit", "web"]
mcp = ["github"]
tools = ["claude-code", "gemini-cli"]
instructions = '''
...
'''
```

- `readonly = true` is each tool's read-only mode: no edits, no commands that change anything, and no MCP servers except those in `mcp`. Whether the agent can use the web differs: it can in Grok Build's Terminal UI, and can't in Claude Code or Gemini CLI.
- `can` lists what the agent can do beyond reading: `edit` files, run commands with `shell`, and search and fetch from the `web`. The tools for anything it doesn't list are withheld, and so is every MCP server `mcp` doesn't name. `can = []` leaves only reading.
- `shell` reaches further than its name. A command can change files, as `sed -i` does, and reach the network, as `curl` does. So `shell` without `edit` or `web` takes away only the tools for those, and doesn't stop the agent doing either. To keep an agent from changing files, leave out `shell` too.
- `mcp` names servers you've set up, in each tool's own settings or [with asink](#mcp-servers). It never defines one, so no copy asink writes can start a program. A name is letters, digits, hyphens and single underscores between them.
- Write a server's name as it appears in the names of its tools. Claude Code turns any other character, such as a space or `.`, into `_`, so `my.server` is `my_server` there. It gives a plugin's server a longer name, such as `plugin_my-plugin_github`, and a claude.ai connector one that starts with `claude_ai_`. Gemini CLI can't take a name with `_`, so for an agent that goes to both, name the server `my-server` in each tool's settings.

In Claude Code and Gemini CLI, a limited agent gets an exact list of tools:

| | Claude Code | Gemini CLI |
|---|---|---|
| Reading, always | `Read`, `Grep`, `Glob` | `read_file`, `read_many_files`, `list_directory`, `glob`, `grep_search` |
| `edit` | `Edit`, `Write`, `NotebookEdit` | `write_file`, `replace` |
| `shell` | `Bash`, `PowerShell` | `run_shell_command` |
| `web` | `WebFetch`, `WebSearch` | `google_web_search`, `web_fetch` |
| `mcp = ["github"]` | `mcp__github__*` | `mcp_github_*` |

Any other tool is withheld too, such as Claude Code's `Agent` and `TodoWrite`. Grok Build has one limit, `readonly: true`, and gets it for `readonly = true` and for `can = ["web"]`.

### What each tool can enforce

asink never writes a limit into a copy for a tool that won't enforce it. If an agent goes to a tool that can't enforce its limits, `sync`, `check` and `init` stop with an error before any file changes:

| | Claude Code | Gemini CLI | Grok Build | Codex | Antigravity |
|---|---|---|---|---|---|
| `readonly = true` | yes | yes | yes | no | no |
| `can = []` | yes | yes | no | no | no |
| `can = ["web"]` | yes | yes | yes | no | no |
| `can = ["edit", "shell", "web"]`, or any with `edit` or `shell` | yes | yes | no | no | no |
| `readonly = true` with `mcp = ["github"]` | yes | yes | no | no | no |
| `readonly = true` with `mcp = ["my_server"]`, or any name with `_` | yes | no | no | no | no |

"Yes" means the tool withholds the tools for everything the agent doesn't list. It doesn't limit what a command does: with `shell`, an agent can still change files and reach the network, whether or not it has `edit` or `web`.

- **Codex** can't keep an agent off your MCP servers, or from editing files or using the web.
- **Antigravity** gives every agent every MCP server you've set up there, whatever the agent's copy says.
- **Grok Build**'s `readonly` takes away edits, commands and MCP servers together, and leaves the web on in its Terminal UI. Its Agents Window gives none of these agents the web, so `can = ["web"]` is stricter there. Run from the `grok` command line, a read-only agent can't start another agent either, but it can still send a message to an agent in the session that has no limits, which may then act on it.
- **Gemini CLI** reads `mcp_my_server_*` as a server named `my`, so it can't be given one with `_` in its name.

The error names the tools and the fix:

```text
asink: .asink/agents.toml: [agents.reviewer]: Codex can't keep an agent from editing files, and Antigravity can't keep one off your MCP servers, so reviewer can't be readonly there. Leave them out with tools = ["claude-code", "gemini-cli", "grok-build"], or drop readonly.
```

An agent's `tools` decides where asink writes its copies, not which tools read them. Grok Build also reads `.claude/agents/`, so an agent that goes to Claude Code but not to Grok Build still turns up there, without all its limits. From the `grok` command line, a read-only one can't edit files or run commands, but can use your MCP servers. When an agent goes to both, that command line uses Grok Build's own copy, with its limits. Its Agents Window ignores the list of tools in a Claude Code copy. Other tools, such as Copilot and Goose, read `.claude/agents/` or `.agents/agents/` too.

### Choosing models

`model` names a model for each tool, since each has its own:

```toml
model = { claude-code = "opus", codex = "gpt-6-luna", antigravity = "flash" }
```

asink writes the name as you give it, and doesn't check that the tool has that model. For Antigravity it's `inherit`, `flash` or `pro`. Grok Build's goes to both its forms. In a tool you don't name, the agent uses the session's model.

### Local agents

Put agents you want to keep on your machine in `.asink/agents.local.toml`, in the same format. asink syncs them like any other agent, with `.local` in each copy's name, such as `.claude/agents/<name>.local.md`. It also adds lines to the project's `.gitignore` that ignore `.asink/agents.local.toml` and those copies, so local agents are never committed. The rest of `.gitignore` stays as it was, line endings included. `asink init` adds the lines too, so they're in place before anyone makes a local agent.

A local agent can't share its name with a project agent, and `.asink/agents.toml` is still needed, even with no agents in it.

## Choosing tools

`asink init` asks which tools you use, with checkboxes, and saves the answer in `.asink/config.toml`:

```toml
tools = ["claude-code", "codex"]
```

asink writes copies and hooks only for those tools. To change them, run `asink init` again. The copies asink made for a tool you drop are removed, and its hook is taken out. If you edit the list instead, `asink sync` adds and removes the copies, but not the hooks, until you run `asink init`. If `config.toml` is missing, `sync` and `check` stop with an error rather than guess. In scripts and CI, `asink init --tools claude-code,codex` skips the checkboxes. Outside a terminal, plain `asink init` doesn't ask: it keeps the tools in `config.toml`, or on a first run, chooses all five.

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

## Skills

A skill is a folder with a `SKILL.md`: a name, a description, instructions, and any files they need. By their docs, Codex, Gemini CLI, Grok Build and Antigravity read skills from `.agents/skills/`, some only once you trust the folder. Claude Code reads only `.claude/skills/`. So keep yours in `.agents/skills/<name>/`, and asink copies them for Claude Code once you add this to `.asink/agents.toml`:

```toml
[skills]
copy = true
```

`asink sync` and the hooks then keep `.claude/skills/` up to date, and `asink check` reports on it. Commit the copies too. With `--global`, asink copies from `~/.agents/skills/` to `~/.claude/skills/`. Every asink used in the project must be new enough to know `[skills]`, since an older one stops at a section it doesn't know.

A `SKILL.md` starts like this, and can also have `license`, `compatibility` and `metadata`:

```markdown
---
name: release-notes
description: "Writes release notes. Use when: a version is ready."
---
```

- **Write each field on one line,** in double quotes if it has a colon or another symbol YAML reads. Only the lines of `metadata` go below it, indented. The name is the folder's: lowercase letters, digits and hyphens.
- **Any other field is an error.** Some give a skill power: `allowed-tools` lets it use tools without asking, and `hooks` runs commands. The rest, such as `model`, work in only some tools.
- **Anything else that could run a command by itself is an error too:** `` !`command` `` and a block that starts with ` ```! `, which Claude Code runs as it loads the skill, and a `.claude-plugin` or `.claude` folder, which can bring hooks or more skills. In a command, the `!` starts a line or follows a space, so `println!` is fine. asink also looks for one that `$1`, `$ARGUMENTS` or `${CLAUDE_...}` would complete, since Claude Code fills those in first.
- **An `@path` to a file outside the skill is an error,** such as `@~/.ssh/config`, `@../notes.md` or `@.env`, since Claude Code can put that file into the skill's text. One in the skill, such as `@references/style.md`, is fine. asink can't tell `@README.md` from a name such as `@pytest.fixture`, or a path with no file ending, such as `@docs/setup`, from a package such as `@types/node`, so it lets them all through. Nor does it catch every `@path` right after a quote, backquote or closing bracket.
- **To use any of these,** keep the skill only in `.claude/skills/`, where asink leaves it alone.
- **Your own skills stay yours.** asink changes and removes only the copies it made, which it knows by a line at the top of their `SKILL.md`. If a skill of yours in `.claude/skills/` has the same name, or someone edited a copy or added a file to it, asink stops with an error that names it. If you linked `.claude/skills/<name>` to the skill yourself, remove only the link. `.claude/skills` itself can be a link, but only to a folder that holds nothing but skills, and never to `.agents/skills`.
- **A skill can't have links in it,** or be one, or have a file whose name some system can't hold, or that has more than plain letters, such as `café.md`. All of `.agents/skills/` can have up to 1,000 files and folders, and 16 MiB.
- **A character an AI reads but you can't see is an error,** as [in an agent](#asinkagentstoml), in `SKILL.md` and in a skill's other `.md` and `.txt` files. So is a carriage return on its own there, since a terminal then shows only what comes after it. asink doesn't look in the rest, such as scripts, so read those yourself.
- **Leave files that git ignores out of a skill.** They'd be in your copy but not in anyone else's, so `asink check` would fail for them. asink itself leaves out `__pycache__`, `.DS_Store`, `Thumbs.db`, and names that end in `.swp` or `~`.

To stop, set `copy = false` or take the section out, and the next sync removes the copies.

## Agents for every project

Agents you want in every project go in your home folder:

```sh
asink init --global
```

It works as in a project, with your home folder in the project's place. It asks which tools you use and saves them in `~/.asink/config.toml`, adds the sync hooks to each tool's settings there, such as `~/.claude/settings.json`, and creates `~/.asink/agents.toml`. Each tool gets its copies in its folder in your home folder, such as `~/.claude/agents/`, and reads them in every project. Antigravity is the exception: it reads its agents from `~/.gemini/config/agents/` and its hooks from `~/.gemini/config/hooks.json`.

`sync`, `check` and `watch` take `--global` too. The hooks run `asink sync --global`, so they keep the copies in your home folder up to date from any project. Codex runs them only after you trust them in `/hooks`, and Gemini CLI only in folders you trust. Grok Build runs them in every folder, as it does all your own hooks. `asink sync --global` updates the copies at any time. There's no `agents.local.toml` in your home folder, since nothing there is committed.

These hooks run in every project you open, so they name the Python asink is installed with by its full path, rather than `asink`, which a tool would look up:

```text
/Users/sam/.local/share/uv/tools/asink-cli/bin/python -I -m asink sync --global --hook SessionStart
```

On Windows, cmd.exe looks for `asink` in the project's folder before it looks on your PATH. Antigravity runs hooks through cmd.exe, and so does Codex where it finds no PowerShell, even in a project you haven't trusted. So with `asink` by name, a cloned repository's `asink.cmd` could run as soon as you opened it. `-I` keeps that Python from reading `PYTHONPATH` and `PYTHONUSERBASE`, which a project could set for a tool, and from importing a module in the project's folder. A project's hooks still run asink by name, since they're committed for everyone: [What it writes](#what-it-writes) says how to stop cmd.exe looking in a project's folder at all, and what asink does about a program named asink in a project.

The path is quoted where each tool's shell needs it. On Windows, Claude Code, Gemini CLI and Grok Build run hooks through PowerShell or Git Bash, which read quotes differently, so if the path has a space or another character that needs quotes, their hooks run `asink sync --global` by name instead. Neither shell looks in the current folder. Codex uses PowerShell, or cmd.exe without it, so there such a path is run through cmd.exe, itself named by its full path, which both can do: `C:\Windows\System32\cmd.exe /d /c "C:\Users\Sam Lee\...\python.exe" -I ...`. If the path also has a symbol, such as `&`, `%` or `(`, no command works in both, so `asink init --global` stops with an error, before it changes any file, and names the `--tools` to go on with, which removes Codex's hooks and copies. `asink sync --global` leaves Codex's hooks as they are and reports it.

The exception is Grok Build's Terminal UI with the environment variable `GROK_SHELL` set to `cmd`: it then runs hooks through cmd.exe, its own and those in `~/.claude/settings.json` and `~/.cursor/hooks.json`. The path in those hooks has `/`, which cmd.exe, PowerShell and Git Bash all run. If it needs quotes, which Grok Build can't pass to cmd.exe, `asink init --global` stops with an error if `GROK_SHELL` is `cmd` as it runs, so run it again after you set that.

`asink check --global` names the settings files whose hooks `asink init --global` would change, and why: their hooks still run asink by name, as before 0.15.1, or run asink on another Python, such as one it was installed on before, or with other options, or don't match the tools in `~/.asink/config.toml`. `asink init --global` updates them. So does `asink sync --global`, when you run it yourself, for hooks that run asink by name, on another Python or with other options: it rewrites them where they are, but never adds or takes out a hook, which is `init`'s job. Codex then asks you to trust them again in `/hooks`, since their command changed. If `asink sync --global` can't rewrite the hooks in one file, it still updates the others, then says what's wrong with that one and exits with 1.

A hook never rewrites them, since in a session, the asink that runs could be a project's own. Instead, as a session starts, a global hook that finds them out of date tells you, not the AI: `asink: your global hooks run asink by name, as before 0.15.1. Run asink sync --global in a terminal, outside any project, to update them.` If the only ones left to update are ones asink can't write, such as Codex's when the path has a symbol, the line is `asink: asink can't update your global hooks. Run asink check --global in a terminal to see why.` If you set `GROK_SHELL` only for Grok Build, set it in that terminal too, or `check` can't see the problem. The hook says nothing of a settings file asink can't read, since its hooks may be up to date, but `asink check --global` does. Claude Code, Codex, Gemini CLI and Grok Build's Terminal UI show the line to you. Antigravity and Grok Build's Agents Window have no line for you alone at a session's start, so there the hook says nothing, and `asink check --global` is the way to find out.

Run `asink init --global` and `asink sync --global` with asink installed by uv or pipx, as in [Installation](#installation), or with pip in a virtualenv of its own, outside any project. They don't work with `pip install --user`: the hooks run Python with `-I`, which leaves out packages installed that way, since a project could change where Python looks for them. `init` then stops with an error before it changes any file, `sync` leaves the hooks as they are, and `asink check --global` says so too. Before `init` changes any file, or `sync` rewrites a hook, each stops with an error if asink is running from uv's cache, as `uvx` and `uv run --with` run it, since uv deletes that when it cleans its cache or sooner, or from pipx's cache, as `pipx run` runs it, since pipx deletes that after 14 days or sooner, or on a Python inside the project you're in, such as the project's `.venv`, since that project's code would then run in every project. It also runs the command once, as `<python> -I -m asink --version`, and stops if that doesn't print its own version.

## MCP servers

Define an MCP server once, in `~/.asink/agents.toml`, and asink adds it to every tool:

```toml
[mcp.github]
url = "https://api.githubcopilot.com/mcp/"
bearer = "GITHUB_TOKEN"
tools = ["claude-code", "codex", "gemini-cli", "grok-build"]

[mcp.files]
command = "/usr/local/bin/mcp-server-filesystem"
args = ["/srv/docs"]
env = ["FILES_TOKEN"]
```

For `command`, install the program and give its full path. With `npx -y <package>`, a project's `node_modules` or `.npmrc` can decide what runs, if a tool starts the server in that project's folder.

Then run this in a terminal:

```sh
asink sync --global
```

It prints each server it adds, updates or removes, with what it runs. `asink init --global` does the same. `asink check --global` says what's out of date, and changes nothing.

| Field | | |
|---|---|---|
| `command` | this or `url` | A program on your machine. |
| `args` | optional, with `command` | The program's arguments, as a list. |
| `env` | optional, with `command` | The **names** of the variables the program needs. |
| `url` | this or `command` | A remote server's address, over Streamable HTTP. It starts with `https://`, or `http://` for your own machine. |
| `bearer` | optional, with `url` | The **name** of the variable that holds the token. It's sent as `Authorization: Bearer <value>`. |
| `headers` | optional, with `url` | Other headers, each with the **name** of the variable that holds its value, such as `{ X-Api-Key = "SEARCH_KEY" }`. |
| `tools` | optional | The tools that get the server. Without it, every tool in `~/.asink/config.toml`. |

A server's name is letters, digits, hyphens and single underscores between them, and starts with a letter. Gemini CLI misreads a name with `_`, so that's an error there. A server that signs you in with OAuth needs only `url`: sign in once in each tool.

### Where each server goes

| Tool | File | How asink changes it |
|---|---|---|
| Claude Code | `~/.claude.json` | With `claude mcp`, so `claude` must be on your PATH |
| Codex | `~/.codex/config.toml` | As text, so the rest stays as it is, your comments too. A comment on one of asink's own lines is lost when asink changes or removes that line. |
| Gemini CLI | `~/.gemini/settings.json` | As JSON |
| Grok Build | `~/.cursor/mcp.json` | As JSON |
| Antigravity | `~/.gemini/config/mcp_config.json` | As JSON |

These are always the files in your home folder. asink doesn't follow `CLAUDE_CONFIG_DIR` or `CODEX_HOME`.

### Secrets

Write the name of a variable, never the secret itself. asink writes only that name into each tool's settings.

- **A pasted key is an error.** asink looks for known kinds of keys, for passwords in an address, for values given to names such as `token` or `--api-key`, and in a `url`, for long random-looking parts. The error doesn't repeat what you pasted.
- **It can't recognise every secret,** so check `url` and `args` yourself. It misses a UUID, a short key and one with no digits, unless something else gives them away, and now and then another random key. In `args`, it accepts what follows `--key` and `--auth`, which is often a plain word, and doesn't look for random-looking text, or inside JSON. It also misses a header such as `Api-Key:<value>`, with no space and no `--header` or `-H`, since ordinary arguments look the same. A secret it misses is written to every tool's settings, printed by `asink sync`, and given to `claude` on its command line.
- **`$` in `command`, `args` or `url` is an error,** since the tools read it differently.
- **List every variable a server needs in `env`.** Codex passes on no others. Nor does Grok Build, in a session run with `grok -p`. There, `grok mcp doctor` and `grok mcp list-tools` pass on all your variables, so they can work where a session fails. Grok Build's interactive screen wasn't tested.
- **Set the variable where you start the tool.** An app you open from the Dock may not have your shell's variables. A confusing 401 usually means the variable isn't set there. Claude Code and Grok Build then send its name, as in `${GITHUB_TOKEN}`. Codex leaves out the variable or header, and doesn't start a server whose `bearer` variable isn't set.
- **Antigravity can't read variables from its settings.** `bearer` and `headers` are an error there, so leave Antigravity out with `tools`. `env` works only for variables that are set where you start Antigravity, and asink prints a note that says so.
- **Claude Code sends some variables as empty** to remote servers, such as `ANTHROPIC_API_KEY` and `NPM_TOKEN`. Use another name for those.

### Limits

- **Only in your home folder.** `[mcp.<name>]` in a project is an error, since a definition starts a program, and a cloned repository could bring one.
- **Only by hand.** A hook, or `asink watch`, never changes servers. If they're out of date as a session starts, a hook tells you, in the tools that can show you a line.
- **Your own servers stay yours.** If you already have a server with the same name, asink stops with an error. If it's identical, asink leaves it alone.
- **A server changed by hand is an error,** as for an agent's copy. Settings you or the tool add, such as `enabled` in Codex, stay.
- **Changing a server from `command` to `url`, or back, takes out added settings that may not fit,** such as `env` in Codex, which wouldn't start with it. Codex's approvals go too, since it's really a new server. asink prints the names of what it takes out.
- **Codex merges its settings files.** If a project's `.codex/config.toml`, or a profile, has a server with the same name but of the other kind, `command` or `url`, Codex doesn't start there. asink doesn't look at those files, so rename one of the two.
- **Any of these problems stops the servers in every tool** before one is changed. Your agents are still synced. If something fails later, such as `claude`, the other tools are still updated. Run `asink sync --global` again to finish.
- **Updating a server in Claude Code removes it and adds it back.** You may have to sign in to it again, and restart open sessions. asink does this only when the server changed.
- **On Windows, asink needs `claude.exe`.** It can't use `claude.cmd`, since cmd.exe would misread what it's given.
- **Grok Build's Terminal UI also reads Claude Code's servers,** so one that goes only to Claude Code turns up there too.
- **No fixed `env` values, working folder, timeouts or OAuth settings yet,** and not the older SSE servers.

### Removing a server

Delete its section and run `asink sync --global`. asink removes it from every tool. Taking a tool out of the server's `tools`, or out of `~/.asink/config.toml`, removes it from that tool.

asink keeps a list of what it added in `~/.asink/mcp.json`. It names variables, never their values, but it holds each `url` and `args` as you wrote them, so only you can read the file. Don't delete it: without it, asink takes every server for yours, and never removes one.

## Hooks

A hook is a script of yours that runs before the AI's shell commands, and can block one. Write it once, and asink runs it in Claude Code, Codex, Grok Build and Antigravity, in every project. It needs macOS or Linux. On Windows, a `[hooks.<name>]` section is an error for now, and everything else asink does there still works.

A hook catches mistakes, such as an AI running `git push --force`. It isn't a security boundary. A project's own settings can switch your hooks off in Claude Code, Codex and Antigravity, and the tool may not tell you. The AI can also get around a hook. In a project you don't trust, use the tool's own permissions and sandbox.

If a project switches hooks off, run `asink sync --global` yourself after a change.

When you run `asink sync` or `asink check` yourself, asink looks at the folder you're in, with `--global` too, and prints a note if a settings file there switches off your own hooks in Claude Code or Codex:

```text
note   Claude Code: this project's .claude/settings.json switches your own hooks off
```

The exit code stays the same. You get it only for a tool that has asink's hooks in your home folder. **No note doesn't mean your hooks are on.** asink doesn't see a setting given for one run, one an administrator makes, or every other case, and says nothing about a file it can't read safely. A note can be wrong too: Claude Code ignores a settings file with some other mistakes in it, which asink doesn't look for.

Hooks need `asink init --global` first, as in [Agents for every project](#agents-for-every-project). Then define one in `~/.asink/agents.toml`:

```toml
[hooks.no-force-push]
event = "before-tool"
actions = ["shell"]
run = ["python3", "-I", "-B", ".asink/hooks/no_force_push.py"]
timeout = 5
```

Put the script in `~/.asink/hooks/no_force_push.py`:

```python
import json, re, sys

call = json.load(sys.stdin)
if re.search(r"\bpush\b[^;&|]*\s(-f|--force)(?![\w-])", call["command"]):
    print(json.dumps({"block": "Don't force-push. Ask the user first."}))
else:
    print("{}")
```

It blocks `git push -f` and `git push --force`, and lets `git push --force-with-lease` through, since that refuses to overwrite commits you haven't fetched.

**Always give Python `-I`.** Without it, Python also loads code from the folders in `PYTHONPATH`, which a project can set, so a file there named `json.py` could switch your hook off. With `-I`, a script can't import the files beside it, so keep each hook in one file.

Then run these in a terminal:

```sh
asink approve --global   # shows what will run, and asks you
asink sync --global      # adds an entry to each tool's settings
```

**If you use Codex,** open `/hooks` there and review the new entry, then run `asink approve --global` again, which asks whether you have. Until you review it, Codex skips it without a word. `sync` and `check` say so until you tell `approve` that you have.

| Field | | |
|---|---|---|
| `event` | required | `before-tool`, the only one so far. |
| `actions` | required | `["shell"]`, the only one so far. |
| `run` | required | The program, then its arguments, as a list. There's no shell, so put a pipe or `&&` in a script. It runs in your home folder. |
| `timeout` | optional | Seconds, from 1 to 590. Without it, 30. All the hooks for one tool can add up to 590. |
| `tools` | optional | The tools that get the hook. Without it, every tool in `~/.asink/config.toml`. Gemini CLI is an error, since hooks haven't been tested there, so if you use it, list the others here. |

### What a script gets, and what it can answer

It gets one JSON object on stdin, the same in every tool:

```json
{"version": 1, "event": "before-tool", "hook": "no-force-push", "tool": "codex", "action": "shell", "command": "git push --force", "cwd": "/Users/sam/code/app"}
```

- **The AI chose `command`,** so treat it as text, and never hand it to a shell.
- **`cwd` is the folder the tool names,** which isn't always where the command will run. It's left out if the tool names none.
- **To say nothing,** print `{}`, as the script's last step, or nothing at all, and exit with 0. The tool's own rules and questions then decide. asink never approves a command.
- **To block the command,** print `{"block": "why"}`, or exit with 2 and the reason on stderr. The AI gets the reason.
- **Anything else blocks it too:** another exit code, any other output, or no answer in time.
- **With more than one hook,** they run in order, and the first block wins.

### Approving

asink runs only what you approved. If a hook changes, or a file in `~/.asink/hooks/`, or either one is added or deleted, asink blocks every shell command in the tools that have its entry until you run `asink approve --global` again, after `asink sync --global` if you took a hook out. That includes deleting `~/.asink/` or a hook's section, so a missing hook never reads as "nothing to say".

- **It asks you, not the AI.** It needs a terminal, and refuses if it finds a variable that an AI tool sets, such as `CLAUDECODE`. `asink sync` never approves.
- **It's for one machine.** The approval is in `~/.local/state/asink/`, which holds only hashes, the path of each hook's program, and where asink's entry is in Codex's file. Don't sync that folder with your dotfiles: asink refuses it if it's a link.
- **A program's path is settled as you approve,** from the full paths on your PATH. A name found inside the project you're in, or in a virtual environment that's active, is an error: deactivate the environment and run `asink approve --global` again, or write the full path in `run`. If the program goes, asink blocks until you approve again.
- **Keep a Python hook in one file in `~/.asink/hooks/`,** and import only the standard library. asink can't tell when anything else changes, such as a package or the program itself. It doesn't recognize code named with `-m` or `--option=path` either, so `approve` prints a note about those. A script or other file that `run` names elsewhere in your home folder is an error, and one outside it gets a note.
- **Start a script with `python3` in `run`,** not by its own path. A script that starts with `#!/usr/bin/env python3` finds Python on the PATH of the tool's session, not the one you approved.
- **That folder can have up to 1,000 files and folders, and 16 MiB,** with no symlinks and no compiled Python. `-B` keeps Python from leaving any.
- **`HOME` must be your account's own home folder,** or asink blocks.

### If asink itself can't run

| Tool | Entry in | If asink can't run |
|---|---|---|
| Claude Code | `~/.claude/settings.json` | The command is blocked from 2.1.295, by its docs. Before that, it goes ahead |
| Codex | `~/.codex/hooks.json` | The command is blocked from 0.173.0. Before that, it may go ahead |
| Grok Build | `~/.grok/hooks/asink.json` and `~/.cursor/hooks.json` | The command is blocked |
| Antigravity | `~/.gemini/config/hooks.json`, in a group of its own | The command goes ahead, and nothing says so |

- **Codex relies on a setting its docs don't describe,** `onFailure`. It was last tested in Codex 0.180.0.
- **Codex trusts a hook by its place in the file.** If you add one before asink's, or remove one, `sync` and `check` say so until you open `/hooks`, review asink's, and run `asink approve --global`.
- **After you update Codex, open `/hooks`.** It can skip a hook you reviewed before, without telling you. `sync` and `check` warn you if your Codex is older than 0.173.0, or your Claude Code older than 2.1.295.
- **Grok Build's Agents Window hasn't been tested.** Its Terminal UI has. Without `grok-build` in `~/.asink/config.toml`, asink's hooks don't run in Grok Build, though it reads Claude Code's settings.

### What a hook doesn't see

- **Text sent to a shell that's already running,** in Codex, and in Antigravity by its docs (`manage_task` with `send_input`).
- **A skill's `!` commands in Claude Code,** by its docs.
- **Commands of Claude Code's Monitor tool before 2.1.314,** by its docs.

### Removing a hook

Delete its section, then run `asink sync --global` and `asink approve --global` in a terminal. `sync` takes an entry out only in a terminal, and not where it finds a variable that an AI tool sets, so an AI doesn't do it by accident. Restart the sessions you have open, since they may keep the old entry.

If asink is gone or broken and every command is blocked, take the entries out by hand: in each file in the table above, delete the `PreToolUse` or `preToolUse` entry whose command ends in `asink hook --global <tool> before-tool`.

## Permissions

Say once which commands your tools' main AI may run without asking, must ask about, or may never run, in `~/.asink/agents.toml`:

```toml
[permissions.everyday]
allow = ["git status", "git diff", "npm test"]
ask = ["git push"]
deny = ["npm publish"]
partial = ["grok-build", "antigravity"]

[permissions.infra]
deny = ["terraform destroy"]
tools = ["claude-code", "codex"]
```

Permissions need `asink init --global` first, once, since it asks which tools you use. Then run `asink sync --global` in a terminal. It prints every rule it adds or takes out, and so does `asink init --global`. `asink check --global` says what's out of date, and changes nothing.

| Field | | |
|---|---|---|
| `allow` | one of these three | Commands that run without a question. |
| `ask` | one of these three | Commands the tool must ask you about. |
| `deny` | one of these three | Commands the tool refuses. |
| `tools` | optional | The tools that get these rules. Without it, every tool in `~/.asink/config.toml`. |
| `partial` | optional | Tools where you accept that `ask` and `deny` don't work everywhere: `grok-build`, `antigravity` or both. |

- **A command is whole words from the start.** `git push` covers `git push` and `git push origin main`, but not `git pushx`. There's no `*`, quote or `&&`: words hold only letters, digits and `. _ - / : = @ + ,`, with one space between them, and the first can't have `:` or `=`.
- **The strictest rule wins:** `deny`, then `ask`, then `allow`. The same command in two lists for one tool is an error.
- **`allow` for something that can start any program is an error.** For a shell, or a program that starts others, such as `bash`, `sudo`, `env`, `timeout` or `npx`, name what it runs right after it, with no option between: `bash test.sh` and `npx prettier` are fine, but `bash -c`, `sudo -u root` and `npx -y prettier` aren't. `su` and `eval` never are. asink's list of these can't be complete. `python`, `node` and `make` can run anything too, and allowing `npm test` allows whatever a project's `package.json` says it runs, so check what you allow.

### A deny catches mistakes. It isn't a wall.

An AI that wants to run a command can write it another way, and a rule won't see it. None of the tools catches `git -C . push` with a rule for `git push`. A script that runs `git push` gets past every rule. So does a command inside `bash -lc '...'` in Codex. For a real limit, use a sandbox, or keep the credentials away from the tool.

`deny = ["git push --force"]` is weaker than it looks. It misses `git push origin main --force`, since `--force` doesn't come right after `push`. Write this instead, and look at each push before you say yes:

```toml
ask = ["git push"]
```

Or stop every push with `deny = ["git push"]`. To look for `--force` anywhere in a command, write a [hook](#hooks), which catches mistakes too, and isn't a wall either.

To stop a program, deny the program itself, not a wrapper around it such as `nohup`.

### Where the rules go

| Tool | File | `allow` | `ask`, `deny` |
|---|---|---|---|
| Claude Code | `~/.claude/settings.json`, beside your own rules | yes | yes |
| Codex | `~/.codex/rules/asink.rules`, asink's own file | no | yes |
| Gemini CLI | `~/.gemini/policies/asink.toml`, asink's own file | yes | yes |
| Grok Build | None of its own: its Terminal UI reads Claude Code's | in the Terminal UI | in the Terminal UI, not the Agents Window |
| Antigravity | `~/.gemini/antigravity-cli/settings.json`, beside your own rules | no | in the CLI, not the App |

- **`allow` doesn't go to Codex or Antigravity,** where it would also let the command run outside the sandbox. They may still ask, and `asink check --global` says so.
- **`ask` and `deny` can't reach Grok Build's Agents Window or the Antigravity App.** So a section with either is an error for those tools until you list them in `partial`, or leave them out with `tools`. `asink check --global` reminds you of what you accepted.
- **Grok Build needs Claude Code in the same section,** since it reads Claude Code's file. For the same reason, rules that go only to Claude Code reach Grok Build's Terminal UI too.
- **`ask` or `deny` for only `timeout`, `description`, `run_in_background` or `dangerouslyDisableSandbox` is an error in Claude Code.** They're also options of its own tool for commands, so the rule would limit other commands too. Add the next word, such as `timeout 60`, or leave Claude Code out with `tools`.
- **Claude Code has a second tool for commands, PowerShell,** which you can turn on outside Windows too. `ask` and `deny` cover both tools everywhere, and `allow` covers PowerShell only on Windows.
- These are always the files in your home folder. asink doesn't follow `CLAUDE_CONFIG_DIR` or `CODEX_HOME`, so a tool that does won't see the rules. `asink check --global` prints a note if one is set.

### Limits of permissions

- **Codex** splits `a && b` and checks each part, but it misses a command with a redirect, such as `git push > log`, or with a variable in it.
- **Gemini CLI: a project you trust can switch your rules off.** If its `.gemini/settings.json` sets `policyPaths`, Gemini CLI reads those rules instead of all the ones in your home folder, asink's and yours. Look for it before you trust a project.
- **Gemini CLI: asink's `ask` can loosen a `deny` of yours.** There, the rule with the highest priority wins. asink's `deny` has 999, and its `ask` has 998, so an `ask` turns your own `deny` for the same command into a question if yours has a lower number. Give yours 999, or put the command in asink's `deny`. An `allow` from asink has 0, the lowest, so it never beats a rule of yours with a higher number. It doesn't apply in plan mode.
- **Grok Build ignores a new `allow` after `/import-claude`.** It still follows `ask` and `deny` in Claude Code's file.
- **Grok Build keeps old rules after `/import-claude`.** The import copies them into its own `~/.grok/config.toml`. If asink takes one out later, take it out there by hand.
- **Grok Build may still ask about an allowed command with nothing after it,** such as a bare `git status`. Its `ask` and `deny` cover a little more than you wrote: `git push` covers `git pushx` there too.
- **Grok Build's Agents Window lets a project add its own `allow`,** and asink can't limit that. Its workspace trust is off by default, so turn it on.
- **Antigravity: run `asink check --global` after you change a setting in it.** Its CLI follows these rules, and starting and quitting it leaves them in its settings file. We haven't tested what happens when the CLI saves a setting there itself, which may drop them. `check` finds missing rules, and `asink sync --global` puts them back. With no one there to answer, `ask` refuses the command.
- **Windows: not tested in any tool.** There, Antigravity gets a `regex:` rule. Try a rule with a harmless command before you count on it.

### What asink changes

- **Only in your home folder.** `[permissions.<name>]` in a project is an error, since a cloned repository could allow its own code to run without asking you.
- **Only by hand.** A hook, or `asink watch`, never changes the rules. If they're out of date as a session starts, a hook tells you, in the tools that can show you a line.
- **Only you can loosen them.** Without a terminal, or where a variable that an AI tool sets is found, such as `CLAUDECODE`, `sync` and `init` never add an `allow`, or take out or weaken an `ask` or `deny`. They make the stricter changes, say what they left as it was, and exit with 1. Run `asink sync --global` in a terminal of your own to finish. Like a deny, this catches mistakes. An AI that sets out to get around it can.
- **Your own rules stay yours.** asink keeps a list of the rules it added in `~/.asink/permissions.json`, and takes out only those. A rule that was already there isn't on the list, so it stays even if you take it out of `agents.toml`. Don't delete the list: without it, asink takes every rule in Claude Code's and Antigravity's settings for yours, and removes none. `asink check --global` then lists those that look like its own, but only while `agents.toml` has a `[permissions.<name>]` section. So if the list is lost, run it before you delete the sections, then take out by hand the rules you don't want.
- **A rule you delete by hand comes back** at the next `asink sync --global`. Delete it in `~/.asink/agents.toml`.
- **asink's own two files are only asink's.** If you edit one, asink stops with an error. Put your own rules in another file in the same folder.
- **A problem stops the permissions in every tool** before one is changed. Your agents, skills and MCP servers are still synced.

To remove the rules, delete the sections and run `asink sync --global` in a terminal.

## What it writes

| Tool | In `config.toml` | Agents | Hooks |
|---|---|---|---|
| Claude Code | `claude-code` | `.claude/agents/<name>.md` | `.claude/settings.json` |
| Codex | `codex` | `.codex/agents/<name>.toml` | `.codex/hooks.json` |
| Gemini CLI | `gemini-cli` | `.gemini/agents/<name>.md` | `.gemini/settings.json` |
| Grok Build | `grok-build` | `.cursor/agents/<name>.md` and `.grok/agents/<name>.md` | `.grok/hooks/asink.json` and `.cursor/hooks.json` |
| Antigravity | `antigravity` | `.agents/agents/<name>.md` | `.agents/hooks.json`, in a group named `asink` |

With `[skills]` on, Claude Code gets a copy of each skill too, in `.claude/skills/<name>/`. The other tools read `.agents/skills/` itself: see [Skills](#skills).

Grok Build comes in two forms. Its Terminal UI, the `grok` command, reads `.grok/`, and its Agents Window, which was Cursor, reads `.cursor/`. The Terminal UI reads `.cursor/hooks.json` too, but runs asink's hook only once, since it's the same in both files. Grok Build loads a project's agents, and runs its hooks, only once you trust the folder.

Each copy starts with a comment, `# Generated by asink from .asink/agents.toml. Edit that file instead.`, which ends with a fingerprint of the copy. In a Markdown copy, it's the line after the opening `---`. asink only ever removes or overwrites files that start with that line, so your own agent that just mentions it is left alone. If a file without it is where a copy belongs, such as your own agent with the same name, `asink sync` and `asink check` stop with an error that names it. A name that differs only in case counts as the same, since macOS takes it for the same file: `Reviewer.md` for `reviewer.md`, as Windows does too, and also `Weiß.md` for `weiss.md`, since macOS folds case as Unicode does. If someone edits a copy by hand, or its fingerprint, `asink sync` and `asink check` stop with an error that names it, instead of overwriting the change. A copy where git left a merge conflict at that line, after two branches changed the agent, is simply rewritten.

In a project, asink changes files only inside it, and never in `.git`, and reads `.asink/` only inside it. If a symlink would take a write or a removal out of the project, as a cloned repository's `.claude` linked to `../../.claude` would, or into `.git`, or would take `.asink/` out of the project, `asink sync`, `check` and `init` stop with an error that names it and where it leads. So does a symlink asink can't follow to its end, such as a chain too long for the system to look up, rather than guess where it leads. On Windows, so does a link in a project that leads to a network folder or a device, which asink never opens. That includes a full path to the network folder the project itself is in, and a path that starts with `\` but names no drive, such as `\dir`. Use a relative link instead. Other symlinks within the project work as usual. So do those in your home folder with `--global`, such as `~/.claude` linked to a dotfiles repository.

The exception, in both, is a link that lets a tool read a copy it shouldn't, or an old copy that's still where a tool reads it. asink stops with an error that names the paths, and the link if there's one, before it changes any file, if:

- two copies that differ would be one file, as with `.cursor` linked to `.claude`, since each would replace the other.
- a tool would read another tool's copy of an agent with `readonly` or `can`, whose limits it may ignore. That's so even if the agent doesn't go to the first tool, as when it goes only to Claude Code and Grok Build finds its copy through `.cursor`. asink follows every link in the folders where your tools read agents, including one that leads nowhere yet.
- a tool would read an old copy of an agent with `readonly` or `can` in a subfolder of its agents, such as `.claude/agents/cursor/reviewer.md`. asink may have written it through a link you've since removed. asink doesn't delete it, in case you want it, so the error names it for you to delete, or if a link leads to it, names the link to remove, since another project may still use the copy. It doesn't look for old copies of other agents, or past the first 10,000 files and folders.

Gemini CLI reads only the top of `.gemini/agents`, so asink allows both kinds of copy in a subfolder there.

To fix the first two, remove the link the error names. That's one in a tool's folder of agents, or that folder itself, if removing it is enough, rather than one that holds all of a tool's settings, such as `~/.claude`. Taking one of the tools out of `config.toml` stops the error too, but that tool can still read the other's copies through the link. If a tool's folder of agents holds or links to more than 10,000 files and folders, asink can't check them all, and stops if there's another tool's copy of an agent with limits to look for. Move some of them out, or remove a link in that folder that leads to so many.

On Windows, cmd.exe, which Antigravity runs hooks through, and Codex where it finds no PowerShell, looks for a program in the current folder before it looks on your PATH. So a cloned repository could leave an `asink.cmd` in its folder to run in asink's place whenever a hook runs. To stop that on your computer, set the environment variable `NoDefaultCurrentDirectoryInExePath` to `1`, for example with `setx NoDefaultCurrentDirectoryInExePath 1`, then restart your tools. It covers Gemini CLI too, which starts PowerShell by name to run each hook, and so could otherwise run a `powershell.exe` in the project's folder.

`asink sync`, `check` and `init` stop with an error that names a program named asink in the project's folder, `.asink/` or `.agents/`, in any case, with an extension Windows runs: one in its `PATHEXT` as it comes, such as `asink.cmd`, `asink.exe` or `asink.js`, or `asink.py`, `asink.pyw` or `asink.ps1`, and on Windows, one in your own `PATHEXT`. That only detects it, for a teammate, for `asink check` in CI, or when you run asink yourself. When a hook runs asink by name, cmd.exe runs the program instead, so asink never gets to. asink doesn't look in other folders, such as a subfolder you start a tool in.

`asink init` adds hook entries that run `asink sync --hook <event>` to each settings file, or `asink sync --hook antigravity` for Antigravity, and keeps everything else in it, outside the group named `asink` in Antigravity's file. That group is asink's own, and `init` can remove hooks you add to it, so put yours in another group. The entries that run [your own hooks](#hooks) are added by `sync --global`, and are all asink's: a field you add to one is taken out. In your home folder, they run asink's Python instead, as [Agents for every project](#agents-for-every-project) explains. It changes a settings file only to add or take out its hooks, and then keeps the file's indentation and characters, though not always its line breaks. It only ever takes out hooks whose command is exactly one it adds, or one an earlier asink added, such as one that runs another Python, so a hook of yours that also runs `asink sync` stays. A field you add to asink's own hook, such as `timeout`, stays too: only its command, and the tool calls it runs after, are asink's. Running it again changes nothing. If a settings file isn't valid JSON, or `.asink/agents.toml` or a copy has a problem, it stops with an error before it changes any file. So does a number in a settings file that JSON can't hold: `NaN`, `Infinity`, or one so big it can only be read as infinity, such as `1e400`. Since the hooks run asink, everyone who works in the project with these tools should install it, as with pre-commit. Without asink, the copies still work, but each tool reports a failed hook.

## When something's wrong

If asink can't sync, for example after a typo in `.asink/agents.toml` or a hand edit to a copy, the hook doesn't fail. It replies with the problem, which goes to the AI, so it can fix it, and to you:

```text
asink: .asink/agents.toml: [agents.reviewer]: unknown field 'readOnly'. The fields are description, readonly, can, mcp, model, tools, instructions.
```

In messages, a name from asink's files, the name of a file in a tool's folder, or where a symlink leads, is in quotes unless it's plain, and any character that isn't printable, such as a line break of any kind or a control character, is escaped. So a cloned repository's files can't add lines of their own to a message or send escape codes to your terminal, and their words read as a name, not as asink's. A path in your home folder is shown from `~/`, so a message doesn't give the AI your user name.

Nothing is blocked, and each tool keeps the last good copies until the problem is fixed. Who sees the problem depends on what each tool lets a hook do:

| Tool | When a session starts | After the AI edits a file |
|---|---|---|
| Claude Code | The AI and you | The AI and you |
| Codex | The AI and you | The AI and you |
| Gemini CLI | The AI and you | The AI and you |
| Grok Build, Terminal UI | You | The AI and you |
| Grok Build, Agents Window | The AI | The AI |
| Antigravity | The AI | The AI |

After an edit, Antigravity's AI sees the problem after the tool's own output, which Antigravity passes to hooks from App 2.38 and CLI 1.5.22. Before those versions, the next session reports it.

`codex exec` runs no session-start hooks, and Codex runs a project's hooks only after you trust them in `/hooks`. To stop a broken file before it reaches anyone else, run `asink check` in CI.

## Commands

```text
asink init      choose your tools, add sync hooks to their settings, then sync
asink sync      copy the agents in .asink/agents.toml into each tool's folder
asink check     report on asink's files and the copies, and exit 1 if anything is wrong
asink watch     sync on every change to .asink/agents.toml, or to a skill it copies, until Ctrl+C
asink approve   approve the hooks in ~/.asink/agents.toml, after showing what changed
asink upgrade   upgrade asink to the newest version, or to VERSION
```

Add `--global` to `init`, `sync`, `check` or `watch` for the agents in your home folder. `asink approve` is only for `--global`. `asink help`, `asink --help` or `-h` lists the commands, and `asink --version` or `-V` shows the version. Run the commands anywhere in the project. asink works from the nearest folder above with a `.git` or `.asink/` of yours, usually the root of the git repository. That's never your home folder, unless you're in it, so a `.git` there for your dotfiles doesn't turn a project's commands into `--global` ones. On macOS and Linux, a `.git` or `.asink/` another account owns doesn't count, as with git's `safe.directory`, so another user can't leave one in a shared folder such as `/tmp` for you to work under. `sync` prints nothing when everything is already in sync.

## CI and pre-commit

`asink check` changes nothing. It reports on each of asink's files, then on everything `asink sync` would change, such as the copies. It shows every broken file at once, with up to 20 problems in each agents file, and the first problem in each of up to 20 skills:

```console
$ asink check
error  .asink/agents.toml: [agents.reviewer]: unknown field 'readOnly'. The fields are description, readonly, can, mcp, model, tools, instructions.
ok     .asink/agents.local.toml: 1 local agent
error  no .asink/config.toml in /path/to/project. Run asink init to choose your tools.
       The copies are checked once the errors above are fixed.
```

It exits with 1 when anything is wrong, so it can fail a CI job. Any command run by hand exits with 70 if asink itself fails, which is a bug to [report](https://github.com/stevethetechguy/asink-cli/issues), not a problem in your files.

With [pre-commit](https://pre-commit.com), add this to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/stevethetechguy/asink-cli
    rev: v0.18.0
    hooks:
      - id: asink-check
```

## Upgrading and uninstalling

```sh
asink upgrade                  # the newest version
asink upgrade 0.13.0           # the version you name
uv tool uninstall asink-cli    # or: pipx uninstall asink-cli
```

`asink upgrade` uses the tool that installed asink, uv or pipx. It looks for that tool only in the full paths on your PATH, never in the current folder, and on Windows only as `uv.exe` or `pipx.exe`. If it isn't there, asink prints the command for you to run. A version that doesn't exist is an error, and asink stays as it is. Plain `asink upgrade` never moves to an older version.

From 0.16.0, a `readonly` agent can't go to Codex or Antigravity, since neither can enforce it: before, its Codex copy had no limits, and its Antigravity copy could use every MCP server. If one of yours goes to either, every sync, check and hook stops with [an error](#what-each-tool-can-enforce), and every copy stays as it was until you do one of these:

- Give the agent the `tools` list the error names, which leaves those tools out. The next sync removes its copies there. If the agent goes only to Codex or Antigravity, the error has no list to name: to keep `readonly`, give the agent a tool from your `config.toml` that can enforce it, such as `tools = ["claude-code"]`.
- Drop `readonly`, if the agent may edit files, run commands and use your MCP servers in every tool.

Do the same in `.asink/agents.local.toml` and `~/.asink/agents.toml`. Other agents' copies don't change. Everyone who works in a project needs 0.16.0 before its agents use `can`, `mcp` or `model`: an older asink stops at a field it doesn't know, rather than write a copy without it.

Everyone who works in a project needs 0.17.0 before its `agents.toml` has `[skills]`, and so does every machine that shares your `~/.asink/agents.toml` before it has `[skills]`, `[mcp.<name>]`, `[hooks.<name>]` or `[permissions.<name>]`.

From 0.17.0, on Windows, a link in a project that leads to a network folder is an error, wherever asink reads: [What it writes](#what-it-writes) says which links those are. Remove the link, or use a relative one that stays in the project. Links in your home folder work as before.

From 0.18.0, asink stops at a few things that could make it hang: a key or `[section]` name with more than 50 parts in one of its TOML files, and a skill with more than 20 of `$ARGUMENTS[` or `${CLAUDE_` left open on one line, or with names such as `$1` more than 4 deep inside one another.

If you ran `asink init --global` before 0.15.1, run `asink sync --global` or `asink init --global` in a terminal, outside any project, after upgrading, so your global hooks name asink's Python by its full path. Until they do, Claude Code, Codex, Gemini CLI and Grok Build's Terminal UI show you a line as a session starts, if they run your global hooks there. It says to update the hooks, or, if asink can't, how to see why. Antigravity and Grok Build's Agents Window show nothing, so if you use only those, run `asink check --global` to find out. [Agents for every project](#agents-for-every-project) has the details.

[Releases](https://github.com/stevethetechguy/asink-cli/releases) lists what changed in each version. Before uninstalling, remove the `asink sync` hook entries from each tool's settings file. If you defined MCP servers, hooks or permissions, delete their sections and run `asink sync --global` in a terminal first. Otherwise the servers and rules stay in each tool, and the hooks' entries block every shell command once asink is gone. The copies are ordinary files, so every tool keeps its agents.

## Contributing

Issues and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) covers running the tests and making a release.

## License

[MIT](LICENSE)
