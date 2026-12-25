# Skills

[README](../README.md) · [Install](install.md) · [Agents](agents.md) · [Import](import.md) · [Open models](open-models.md) · [Every project](global.md) · **Skills** · [MCP servers](mcp-servers.md) · [Hooks](hooks.md) · [Permissions](permissions.md) · [Files](files.md) · [Commands](commands.md)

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
- **A character an AI reads but you can't see is an error,** as [in an agent](agents.md#asinkagentstoml), in `SKILL.md` and in a skill's other `.md` and `.txt` files. So is a carriage return on its own there, since a terminal then shows only what comes after it. asink doesn't look in the rest, such as scripts, so read those yourself.
- **asink doesn't judge what a skill says.** It refuses only what's listed here, so read a skill before you use it.
- **Leave files that git ignores out of a skill.** They'd be in your copy but not in anyone else's, so `asink check` would fail for them. asink itself leaves out `__pycache__`, `.DS_Store`, `Thumbs.db`, and names that end in `.swp` or `~`.

To stop, set `copy = false` or take the section out, and the next sync removes the copies.
