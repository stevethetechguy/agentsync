# Agents

[README](../README.md) · [Install](install.md) · **Agents** · [Import](import.md) · [Open models](open-models.md) · [Every project](global.md) · [Skills](skills.md) · [MCP servers](mcp-servers.md) · [Hooks](hooks.md) · [Permissions](permissions.md) · [Files](files.md) · [Commands](commands.md)

Each coding tool reads its agents from its own folder, in its own format: Markdown with frontmatter, or TOML for Codex. asink keeps all your agents in one file, `.asink/agents.toml`, and writes the copy each tool expects.

## .asink/agents.toml

Each agent is an `[agents.<name>]` section. The name is lowercase letters, digits and hyphens, but not one Windows keeps for a device, such as `con`, `nul` or `com1`, since its copies couldn't be files there.

| Field | | |
|---|---|---|
| `description` | required | When to use the agent. The tools show it, and use it to decide when to delegate. |
| `can` | optional | What the agent can do: `["read"]` to only read, plus any of `edit`, `shell`, `web` and `agents`. The tools for everything else are withheld, but with `shell`, a command can still change files and reach the network, and with `agents`, it can start an agent that has fewer limits. [Limiting an agent](#limiting-an-agent) says which tools can do this. |
| `mcp` | optional | The MCP servers an agent with `can` can still use, by name, such as `["github"]`. |
| `model` | optional | The model the agent uses in each tool, such as `{ claude-code = "opus" }`. [Choosing models](#choosing-models) has more. |
| `tools` | optional | The tools that get the agent, such as `["gemini-cli"]`. Without it, the agent goes to every tool in `.asink/config.toml`. |
| `instructions` | required | What the agent does, usually Markdown. Text between `'''` and `'''` is used exactly as written, with nothing to escape, except that whitespace at the ends of lines, such as spaces and tabs, and blank lines at the end are dropped, as whitespace fixers such as pre-commit's would drop them from the copies. A line that starts with `<<<<<<<` or `>>>>>>>` is taken for a merge conflict, so indent one you mean as an example. |

An unknown field or section is an error, so a typo such as `desciption` doesn't go unnoticed. So is a file that isn't UTF-8, as TOML requires, rather than characters lost in the copies. A BOM at its start, as Notepad can add, is fine.

A character an AI reads but you can't see is an error too, in a `description` or `instructions`, since it could hide words from you: Unicode tags, zero-width characters, those that change the text's direction, and control characters other than tabs, line breaks and form feeds. asink names the line and the character's code, so you can take it out. The ones in emoji such as families, and in scripts such as Persian and Hindi, are fine, and so is a single soft hyphen or left-to-right mark. A single right-to-left mark is fine only on a line with Hebrew, Arabic or other right-to-left letters. The tags in the flags of England, Scotland and Wales aren't, nor are the characters from U+E0100 that pick a variant of a Japanese kanji, or an icon font's from U+F0001, such as Nerd Fonts' Material Design icons. Icons from U+E000 to U+F8FF are fine.

### Limiting an agent

An agent without `can` can use every tool the session has. To limit it, list what it can do:

```toml
can = ["read"]             # only reads
can = ["read", "shell"]    # also runs commands
can = ["read", "agents"]   # also starts other agents, in Claude Code
```

A whole agent with limits:

```toml
[agents.implementer]
description = "Makes the change a plan describes. Doesn't run commands."
can = ["read", "edit", "web"]
mcp = ["github"]
tools = ["claude-code", "gemini-cli"]
instructions = '''
...
'''
```

- `can` lists what the agent can do: `read` and search files, which every agent can, `edit` files, run commands with `shell`, search and fetch from the `web`, and start other `agents`. The tools for anything it doesn't list are withheld, and so is every MCP server `mcp` doesn't name.
- `shell` reaches further than its name. A command can change files, as `sed -i` does, and reach the network, as `curl` does. So `shell` without `edit` or `web` takes away only the tools for those, and doesn't stop the agent doing either. To keep an agent from changing files, leave out `shell` too.
- `agents` lets an agent start other agents: yours, the tool's own, and any others there. Each one has its own limits, not those of the agent that started it. So an agent with `can = ["read", "agents"]` can get anything done that some agent there can do, and the tool's own general agent can do everything. Use it to keep a coordinator on its task. Don't use it to keep an agent you don't trust from editing files. Your own `deny` rules in Claude Code still hold for every agent it starts, and a `deny` of `Agent(worker)` in the project's settings there keeps it from starting `worker`.
- `mcp` names servers you've set up, in each tool's own settings or [with asink](mcp-servers.md). It never defines one, so no copy asink writes can start a program. A name is letters, digits, hyphens and single underscores between them.
- Write a server's name as it appears in the names of its tools. Claude Code turns any other character, such as a space or `.`, into `_`, so `my.server` is `my_server` there. It gives a plugin's server a longer name, such as `plugin_my-plugin_github`, and a claude.ai connector one that starts with `claude_ai_`. Gemini CLI can't take a name with `_`, so for an agent that goes to both, name the server `my-server` in each tool's settings.

In Claude Code and Gemini CLI, a limited agent gets an exact list of tools:

| | Claude Code | Gemini CLI |
|---|---|---|
| Reading, always | `Read`, `Grep`, `Glob` | `read_file`, `read_many_files`, `list_directory`, `glob`, `grep_search` |
| `edit` | `Edit`, `Write`, `NotebookEdit` | `write_file`, `replace` |
| `shell` | `Bash`, `PowerShell` | `run_shell_command` |
| `web` | `WebFetch`, `WebSearch` | `google_web_search`, `web_fetch` |
| `agents` | `Agent` | can't |
| `mcp = ["github"]` | `mcp__github__*` | `mcp_github_*` |

Any other tool is withheld too, such as Claude Code's `TodoWrite`. By default, Claude Code lets agents start agents down to three levels below your session. Grok Build has one limit, its read-only mode, which leaves the web on, so it takes only `can = ["read", "web"]`.

`readonly = true` is the older way to write `can = ["read"]`, and still works. The one difference is that Grok Build takes it too, and leaves the web on there.

### What each tool can enforce

asink never writes a limit into a copy for a tool that won't enforce it. If an agent goes to a tool that can't enforce its limits, `sync`, `check` and `init` stop with an error before any file changes:

| | Claude Code | Gemini CLI | Grok Build | Codex | Antigravity |
|---|---|---|---|---|---|
| `can = ["read"]` | yes | yes | no | no | no |
| `can = ["read", "web"]` | yes | yes | yes | no | no |
| `can = ["read", "shell"]` | yes | yes | no | no | no |
| `can = ["read", "edit", "shell", "web"]`, or any with `edit` or `shell` | yes | yes | no | no | no |
| `can = ["read", "agents"]`, or any with `agents` | yes | no | no | no | no |
| `can = ["read"]` with `mcp = ["github"]` | yes | yes | no | no | no |
| `can = ["read"]` with `mcp = ["my_server"]`, or any name with `_` | yes | no | no | no | no |

"Yes" means the tool withholds the tools for everything the agent doesn't list. It doesn't limit what a command does: with `shell`, an agent can still change files and reach the network, whether or not it has `edit` or `web`. Nor does it limit the agents that one with `agents` starts.

- **Codex** can't keep an agent off your MCP servers, or from editing files or using the web.
- **Antigravity** gives every agent every MCP server you've set up there, whatever the agent's copy says.
- **Grok Build**'s read-only mode takes away edits, commands and MCP servers together, and leaves the web on in its Terminal UI. Its Agents Window gives none of these agents the web, so `can = ["read", "web"]` is stricter there. Run from the `grok` command line, a read-only agent can't start another agent either, but it can still send a message to an agent in the session that has no limits, which may then act on it. When a whole Grok session runs as a read-only agent, with `GROK_AGENT=<name>`, its limit has no effect: it could still run commands when we tested it in Grok 2.0.25.
- **Gemini CLI** reads `mcp_my_server_*` as a server named `my`, so it can't be given one with `_` in its name. None of its agents can start another.

The error names the tools and the fix:

```text
asink: .asink/agents.toml: [agents.reviewer]: Codex can't keep an agent from editing files, Grok Build can't keep one off the web, and Antigravity can't keep one off your MCP servers, so reviewer can't be held to can = ["read"] there. Leave them out with tools = ["claude-code", "gemini-cli"]. Or to keep Grok Build, use can = ["read", "web"], which allows the web in every tool. Or delete the can line, which removes all of reviewer's limits. Without its own copy, Grok Build can still load reviewer's Claude Code copy, without all its limits.
```

An agent's `tools` decides where asink writes its copies, not which tools read them. Grok Build also reads `.claude/agents/`, so an agent that goes to Claude Code but not to Grok Build still turns up there, without all its limits. From the `grok` command line, a read-only one can't edit files or run commands, but can use your MCP servers. One with `agents` can start other agents there too, and can still use your MCP servers. When an agent goes to both, that command line uses Grok Build's own copy, with its limits. Its Agents Window ignores the list of tools in a Claude Code copy.

Goose reads `.claude/agents/` too, and ignores the limits there. An agent that's read-only in Claude Code can edit files and run commands in Goose, as one did when we tested Goose 1.64.0. Other tools, such as Copilot, read `.claude/agents/` or `.agents/agents/` too.

### Choosing models

`model` names a model for each tool, since each has its own:

```toml
model = { claude-code = "opus", codex = "gpt-6-luna", antigravity = "flash" }
```

asink writes the name as you give it, and doesn't check that the tool has that model. For Antigravity it's `inherit`, `flash` or `pro`. Grok Build's goes to both its forms. In a tool you don't name, the agent uses the session's model. To run agents on a model on your own computer, see [Using open models](open-models.md).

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
