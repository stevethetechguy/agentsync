# MCP servers

[README](../README.md) · [Install](install.md) · [Agents](agents.md) · [Import](import.md) · [Open models](open-models.md) · [Every project](global.md) · [Skills](skills.md) · **MCP servers** · [Hooks](hooks.md) · [Permissions](permissions.md) · [Files](files.md) · [Commands](commands.md)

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

## Where each server goes

| Tool | File | How asink changes it |
|---|---|---|
| Claude Code | `~/.claude.json` | With `claude mcp`, so `claude` must be on your PATH |
| Codex | `~/.codex/config.toml` | As text, so the rest stays as it is, your comments too. A comment on one of asink's own lines is lost when asink changes or removes that line. |
| Gemini CLI | `~/.gemini/settings.json` | As JSON |
| Grok Build | `~/.cursor/mcp.json` | As JSON |
| Antigravity | `~/.gemini/config/mcp_config.json` | As JSON |

These are always the files in your home folder. asink doesn't follow `CLAUDE_CONFIG_DIR` or `CODEX_HOME`.

## Secrets

Write the name of a variable, never the secret itself. asink writes only that name into each tool's settings.

- **A pasted key is an error.** asink looks for known kinds of keys, for passwords in an address, for values given to names such as `token` or `--api-key`, and in a `url`, for long random-looking parts. The error doesn't repeat what you pasted.
- **It can't recognise every secret,** so check `url` and `args` yourself. It misses a UUID, a short key and one with no digits, unless something else gives them away, and now and then another random key. In `args`, it accepts what follows `--key` and `--auth`, which is often a plain word, and doesn't look for random-looking text, or inside JSON. It also misses a header such as `Api-Key:<value>`, with no space and no `--header` or `-H`, since ordinary arguments look the same. A secret it misses is written to every tool's settings, printed by `asink sync`, and given to `claude` on its command line.
- **`$` in `command`, `args` or `url` is an error,** since the tools read it differently.
- **List every variable a server needs in `env`.** Codex passes on no others. Nor does Grok Build, in a session run with `grok -p`. There, `grok mcp doctor` and `grok mcp list-tools` pass on all your variables, so they can work where a session fails. Grok Build's interactive screen wasn't tested.
- **Set the variable where you start the tool.** An app you open from the Dock may not have your shell's variables. A confusing 401 usually means the variable isn't set there. Claude Code and Grok Build then send its name, as in `${GITHUB_TOKEN}`. Codex leaves out the variable or header, and doesn't start a server whose `bearer` variable isn't set.
- **Antigravity can't read variables from its settings.** `bearer` and `headers` are an error there, so leave Antigravity out with `tools`. `env` works only for variables that are set where you start Antigravity, and asink prints a note that says so.
- **Claude Code sends some variables as empty** to remote servers, such as `ANTHROPIC_API_KEY` and `NPM_TOKEN`. Use another name for those.

## Limits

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

## Removing a server

Delete its section and run `asink sync --global`. asink removes it from every tool. Taking a tool out of the server's `tools`, or out of `~/.asink/config.toml`, removes it from that tool.

asink keeps a list of what it added in `~/.asink/mcp.json`. It names variables, never their values, but it holds each `url` and `args` as you wrote them, so only you can read the file. Don't delete it: without it, asink takes every server for yours, and never removes one.
