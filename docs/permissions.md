# Permissions

[README](../README.md) · [Install](install.md) · [Agents](agents.md) · [Import](import.md) · [Open models](open-models.md) · [Every project](global.md) · [Skills](skills.md) · [MCP servers](mcp-servers.md) · [Hooks](hooks.md) · **Permissions** · [Files](files.md) · [Commands](commands.md)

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

## A deny catches mistakes. It isn't a wall.

An AI that wants to run a command can write it another way, and a rule won't see it. None of the tools catches `git -C . push` with a rule for `git push`. A script that runs `git push` gets past every rule. So does a command inside `bash -lc '...'` in Codex. For a real limit, use a sandbox, or keep the credentials away from the tool.

`deny = ["git push --force"]` is weaker than it looks. It misses `git push origin main --force`, since `--force` doesn't come right after `push`. Write this instead, and look at each push before you say yes:

```toml
ask = ["git push"]
```

Or stop every push with `deny = ["git push"]`. To look for `--force` anywhere in a command, write a [hook](hooks.md), which catches mistakes too, and isn't a wall either.

To stop a program, deny the program itself, not a wrapper around it such as `nohup`.

## Where the rules go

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

## Limits of permissions

- **Codex** splits `a && b` and checks each part, but it misses a command with a redirect, such as `git push > log`, or with a variable in it.
- **Gemini CLI: a project you trust can switch your rules off.** If its `.gemini/settings.json` sets `policyPaths`, Gemini CLI reads those rules instead of all the ones in your home folder, asink's and yours. Look for it before you trust a project.
- **Gemini CLI: asink's `ask` can loosen a `deny` of yours.** There, the rule with the highest priority wins. asink's `deny` has 999, and its `ask` has 998, so an `ask` turns your own `deny` for the same command into a question if yours has a lower number. Give yours 999, or put the command in asink's `deny`. An `allow` from asink has 0, the lowest, so it never beats a rule of yours with a higher number. It doesn't apply in plan mode.
- **Grok Build ignores a new `allow` after `/import-claude`.** It still follows `ask` and `deny` in Claude Code's file.
- **Grok Build keeps old rules after `/import-claude`.** The import copies them into its own `~/.grok/config.toml`. If asink takes one out later, take it out there by hand.
- **Grok Build may still ask about an allowed command with nothing after it,** such as a bare `git status`. Its `ask` and `deny` cover a little more than you wrote: `git push` covers `git pushx` there too.
- **Grok Build's Agents Window lets a project add its own `allow`,** and asink can't limit that. Its workspace trust is off by default, so turn it on.
- **Antigravity: run `asink check --global` after you change a setting in it.** Its CLI follows these rules, and starting and quitting it leaves them in its settings file. We haven't tested what happens when the CLI saves a setting there itself, which may drop them. `check` finds missing rules, and `asink sync --global` puts them back. With no one there to answer, `ask` refuses the command.
- **Windows: not tested in any tool.** There, Antigravity gets a `regex:` rule. Try a rule with a harmless command before you count on it.

## What asink changes

- **Only in your home folder.** `[permissions.<name>]` in a project is an error, since a cloned repository could allow its own code to run without asking you.
- **Only by hand.** A hook, or `asink watch`, never changes the rules. If they're out of date as a session starts, a hook tells you, in the tools that can show you a line.
- **Only you can loosen them.** Without a terminal, or where a variable that an AI tool sets is found, such as `CLAUDECODE`, `sync` and `init` never add an `allow`, or take out or weaken an `ask` or `deny`. They make the stricter changes, say what they left as it was, and exit with 1. Run `asink sync --global` in a terminal of your own to finish. Like a deny, this catches mistakes. An AI that sets out to get around it can.
- **Your own rules stay yours.** asink keeps a list of the rules it added in `~/.asink/permissions.json`, and takes out only those. A rule that was already there isn't on the list, so it stays even if you take it out of `agents.toml`. Don't delete the list: without it, asink takes every rule in Claude Code's and Antigravity's settings for yours, and removes none. `asink check --global` then lists those that look like its own, but only while `agents.toml` has a `[permissions.<name>]` section. So if the list is lost, run it before you delete the sections, then take out by hand the rules you don't want.
- **A rule you delete by hand comes back** at the next `asink sync --global`. Delete it in `~/.asink/agents.toml`.
- **asink's own two files are only asink's.** If you edit one, asink stops with an error. Put your own rules in another file in the same folder.
- **A problem stops the permissions in every tool** before one is changed. Your agents, skills and MCP servers are still synced.

To remove the rules, delete the sections and run `asink sync --global` in a terminal.
