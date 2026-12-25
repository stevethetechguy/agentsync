# Commands

[README](../README.md) · [Install](install.md) · [Agents](agents.md) · [Import](import.md) · [Open models](open-models.md) · [Every project](global.md) · [Skills](skills.md) · [MCP servers](mcp-servers.md) · [Hooks](hooks.md) · [Permissions](permissions.md) · [Files](files.md) · **Commands**

Start here:

```text
asink init      choose your tools, add sync hooks to their settings, then sync
asink import    choose agents from your tools' folders to put in .asink/agents.toml
asink sync      copy the agents in .asink/agents.toml into each tool's folder
```

Also:

```text
asink check     report on asink's files and the copies, and exit 1 if anything is wrong
asink watch     sync on every change to .asink/agents.toml, or to a skill it copies, until Ctrl+C
asink approve   approve the hooks in ~/.asink/agents.toml, after showing what changed
asink upgrade   upgrade asink to the newest version, or to the one you name. On Windows, give the command that does
```

Add `--global` to `init`, `import`, `sync`, `check` or `watch` for the agents in your home folder. `asink approve` is always for your home folder, with or without `--global`. `asink help`, `asink --help` or `-h` lists the commands, and `asink --version` or `-V` shows the version. Run the commands anywhere in the project. asink works from the nearest folder above with a `.git` or `.asink/` of yours, usually the root of the git repository. That's never your home folder, unless you're in it, so a `.git` there for your dotfiles doesn't turn a project's commands into `--global` ones. On macOS and Linux, a `.git` or `.asink/` another account owns doesn't count, as with git's `safe.directory`, so another user can't leave one in a shared folder such as `/tmp` for you to work under. `sync` says so when everything is already in sync. The hooks then print nothing.

## When something's wrong

If asink can't sync, for example after a typo in `.asink/agents.toml` or a hand edit to a copy, the hook doesn't fail. It replies with the problem, which goes to the AI, so it can fix it, and to you:

```text
asink: .asink/agents.toml: [agents.reviewer]: unknown field 'desciption'. Did you mean description?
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

## CI and pre-commit

`asink check` changes nothing. It reports on each of asink's files, then on everything `asink sync` would change, such as the copies. It shows every broken file at once, with up to 20 problems in each agents file, and the first problem in each of up to 20 skills:

```console
$ asink check
error  .asink/agents.toml: [agents.reviewer]: unknown field 'desciption'. Did you mean description?
ok     .asink/agents.local.toml: 1 local agent
error  no .asink/config.toml in /path/to/project. Run asink init to choose your tools.
       The copies are checked once the errors above are fixed.
```

It exits with 1 when anything is wrong, so it can fail a CI job. Any command run by hand exits with 70 if asink itself fails, which is a bug to [report](https://github.com/stevethetechguy/asink-cli/issues), not a problem in your files.

With [pre-commit](https://pre-commit.com), add this to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/stevethetechguy/asink-cli
    rev: v0.19.0
    hooks:
      - id: asink-check
```
