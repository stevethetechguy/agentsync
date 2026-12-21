# asink architecture

How asink is put together, and why. This document governs the structure: change it when the structure changes, and record any gap between it and the code under [Drift](#drift).

It describes:
- 0.15.0, as built (`src/asink/cli.py` at `bf899ec`).
- The per-agent fields `can`, `mcp` and `model`, approved for 0.16.0 but **not built yet**. Everything that doesn't exist yet is marked **0.16.0**.

The diagrams are in [`diagrams/`](diagrams), in PlantUML. Render them with `plantuml diagrams/*.puml`.

| Diagram | Shows |
|---|---|
| `01-context.puml` | asink, the people and tools around it, and the hostile repository it must withstand |
| `02-components.puml` | The parts of `cli.py`, and what calls what |
| `03-data-model.puml` | asink's files, the agent model, copies and hooks |
| `04-sync-sequence.puml` | A sync from a tool's hook, with every error branch |

## Overview

asink keeps AI coding agents in one file, `.asink/agents.toml`. It writes a copy of each agent into the folder and format that each coding tool reads: Claude Code, Codex, Gemini CLI, Grok Build (its Terminal UI and its Agents Window) and Antigravity. A hook in each tool runs `asink sync` when a session starts and after the AI edits a file, so the copies follow the source. You commit the copies, so a fresh clone works with no asink installed.

asink is one Python module, run once per command, with no background process. Everything it does follows one shape:
1. Read asink's files.
2. Work out every change, and check all of them.
3. Make the changes, or make none and say why.

**0.16.0** adds three optional fields per agent:
- `can`: what the agent may do beyond reading (`edit`, `shell`, `web`).
- `mcp`: MCP servers, by name.
- `model`: a model for each tool.

It also adds one rule: if a tool can't enforce a limit an agent sets, the sync stops with an error. asink never writes a copy that looks restricted but isn't.

## Requirements and assumptions

| Dimension | Pinned |
|---|---|
| Functional | **F1** Read `.asink/agents.toml` (and, in a project, `.asink/agents.local.toml`). Reject anything outside the schema, with a message that names the file and the section. **F2** For each agent, write a copy for each tool in `.asink/config.toml`, or in the agent's `tools`, in that tool's format. **F3** Remove copies asink wrote that are no longer wanted. Never overwrite or remove a file asink didn't write, or a copy edited by hand. **F4** Add and remove asink's sync hooks in each tool's settings, keeping everything else in them. **F5** Do the same with `--global`, for `~/.asink/` and the tools' folders in your home folder. **F6** `asink check` exits 1 when anything is wrong or out of date, for CI. **F7** `asink watch` and `asink upgrade`. **F8 (0.16.0)** `can`, `mcp` and `model`, each becoming a setting the tool enforces, never an instruction. |
| Actors | You. The AI in each tool, which gets asink's errors through the hooks. The five coding tools. CI. A hostile cloned repository. PyPI, plus uv or pipx (`upgrade` only). |
| Scale | ASSUMED: up to about 50 agents per file, and one project per run. A sync runs at every session start and after every AI edit, in every project with asink's hooks. |
| Latency | ASSUMED: a hook sync stays well under 100 ms. questionary is imported only for `init`'s checkboxes. |
| Durability | The source is `agents.toml`, in git. The copies are derived from it and committed. A failed sync writes nothing. Each file is written whole (a temp file, then a replace). Nothing of yours is ever lost: asink changes only its own copies, its hook entries, its `.gitignore` lines and `config.toml`. |
| Constraints | Python 3.12+. Standard library plus questionary (CONTRIBUTING.md). One module. macOS, Linux and Windows. No network access except `asink upgrade`. Small: 635 non-blank, non-comment lines at `bf899ec`. The README makes no line-count claim. |

## Style

**Chosen: a single-module command-line program, started by the tools' own hooks.** A pure planning step, `plan()`, works out every change and checks all of them before `_apply()` makes any.

**Runner-up: a background watcher.** It would be `asink watch`, always on, as a login item or a service. It lost for three reasons:
- It needs installing and supervising on three operating systems.
- It runs when no tool asked for anything.
- It can't reach the AI, which is what makes a broken `agents.toml` fixable mid-session.

The hooks already fire at the right moments, and `asink watch` stays for editing outside any tool.

Also considered: a plugin or extension per tool. That's five codebases in five plugin systems, for what is one file transformation.

## Components

All in `src/asink/cli.py`. The 0.16.0 parts are greyed in `02-components.puml`.

| Component | Responsibility (one sentence) | Interface | Depends on | Data it owns | Failure mode |
|---|---|---|---|---|---|
| Command line | Runs one command and turns any error into a message, or into JSON in hook mode. | `main(argv) -> exit code` | every component below | none | `asink: <message>` on stderr and exit 1. In hook mode, JSON on stdout and exit 0. |
| Root finder | Decides which folder is the project, and where each tool reads there. | `find_root`, `is_home`, `_at`, `HOME_PATHS` | none | none | None. With no `.git` or `.asink/` above it, below your home folder, the folder you're in is taken as the project. |
| Source reader | Reads asink's TOML files from inside the project, and rejects anything outside the schema. | `read_agents`, `load_agents`, `load_config`, `parse_agents`, `check_tools`, `_read_source` | Path guard, `tomllib` | `FIELDS`, `NAME`, `TOOLS` | A `ValueError` naming the file and section. Nothing is written. |
| Renderers | Turn an agent into one format's copy text. | `render_markdown(fmt, agent)`, `render_codex(agent)`, `_string`, `_header`, `_fingerprinted` | `READONLY`. 0.16.0: the grant table. | none | None at run time. Values are validated first, then written as JSON strings, which YAML and TOML both read back exactly. |
| Planner | Works out every change (copies, removals, `.gitignore`, `init`'s files) and checks all of them before any is made. | `plan(root, tools, files) -> {path: text or None}` | Source reader, Renderers, Ownership check, Path guard. 0.16.0: the limits check. | none | A `ValueError`: not asink's file, edited by hand, or a symlink out of the project. 0.16.0 adds: a tool can't enforce a limit. |
| Ownership check | Tells asink's copies from your files, and a hand edit from asink's own text. | `generated(text)`, `edited_by_hand(text)`, `_header_in` | `hashlib` | `HEADER`, the fingerprint | A copy whose header was removed counts as yours, so asink refuses to overwrite it. That's safe, and the message says so. |
| Path guard | Resolves where a path really is, and refuses one that a symlink takes out of the project or into `.git`. | `_inside(root, rel) -> Path`, `_real` | `os.path.realpath` | none | A `ValueError` before any change. A symlink chain it can't follow is refused rather than guessed at. |
| Writer | Makes the planned changes: removals first, then each file written whole. | `_apply`, `_write`, `_remove` | Path guard | none | An `OSError` partway through (a full disk, a permission). Each file is whole, but not every file may be changed. The next sync converges. |
| Hook installer | Saves `config.toml`, and adds or removes asink's hook entries in each tool's settings, keeping the rest. | `init(root, tools)`, `ask_tools`, `_without_asink` | Planner, Writer, questionary | `HOOK_FILES`, `HOOK_COMMAND` | Invalid JSON in a settings file is a `ValueError` before any file changes. |
| Hook reply | Turns a sync error into the JSON each tool's hook protocol shows the AI and you. | `hook_reply(event, error) -> str` | none | each tool's reply shape | Never fails the hook: exit 0. |
| Reporter | Lists each of asink's files and the state of the copies, for `asink check`. | `report(root) -> (lines, ok)`, `check(root)` | Source reader, Planner | none | `ok` is false, so the exit code is 1. |
| Watcher | Syncs whenever the agents files' contents change, until Ctrl+C. | `watch(root)` | Planner, Writer | none | Prints the error, and retries on the next save. |
| Upgrader | Asks PyPI for asink's versions and reinstalls through uv or pipx. | `upgrade(version)`, `_release` | `urllib`, `subprocess` | `PYPI` | An error, and nothing changes. It's the only network access. |
| Message guards | Keep a name or path from a file from adding lines, escape codes, or words that pass for asink's own. | `_named(value)`, `shown(text, root)` | none | none | None. |
| Grant table (0.16.0) | Holds each format's tool names for reading, for each word, and its MCP pattern. | A constant for `claude` and `gemini`. It replaces `READONLY` for them, and Grok's copies keep `readonly: true`. | none | The tables in [Contracts](#0160-the-new-fields) | A tool renames one of its tools: the copy turns stricter, and the agent quietly loses that tool. |
| Limits table and check (0.16.0) | Stops the sync before any write when a tool can't enforce an agent's limits. | A constant keyed by tool, checked in `plan()` before rendering | `Agent`, `config.toml` | The limits table | A wrong "can enforce" entry would write a weaker copy everywhere. One test per row guards against it. |

## Data model

See `03-data-model.puml`.

**asink's files:**

| File | Holds | Committed |
|---|---|---|
| `.asink/agents.toml` | `[agents.<name>]` sections, and nothing else | yes |
| `.asink/agents.local.toml` | The same, for your machine only. Copies get `.local` in their names. Project only. | no: asink adds `.gitignore` lines |
| `.asink/config.toml` | `tools = [...]`, at least one | yes |
| `~/.asink/agents.toml`, `~/.asink/config.toml` | The same, for every project (`--global`) | n/a |

**An agent** (`Agent`, a frozen dataclass):

| Field | Type | Rules |
|---|---|---|
| name | the section name | `[a-z0-9][a-z0-9-]*`, and not a Windows device name such as `con` or `com1`. Unique across `agents.toml` and `agents.local.toml`. |
| `description` | text | required, not blank |
| `readonly` | `true` or `false` | optional |
| `tools` | list of tool names | optional. Empty means every tool in `config.toml`. A tool that isn't in `config.toml` is skipped. |
| `instructions` | text | required. Line endings become `\n`, whitespace at line ends is dropped, and blank lines at the end are dropped. |
| `can` (0.16.0) | list of `edit`, `shell`, `web` | optional. `["read"]` means the same as `[]`. Not with `readonly`. |
| `mcp` (0.16.0) | list of server names | optional. Names are letters, digits, hyphens and single underscores. Needs `readonly` or `can`. |
| `model` (0.16.0) | table of tool to model name | optional. One line, no control characters. Antigravity's value is `inherit`, `flash` or `pro`. |

**Copies:** at most one per format the agent goes to, so at most six per agent. Paths are in [Contracts](#copies). A copy path is unique ignoring case, because macOS and Windows see `Reviewer.md` and `reviewer.md` as one file.

**Consistency:**
- The copies are a pure function of the agents files, `config.toml`, and whether the root is your home folder.
- Ownership and hand edits are told by the header: its fingerprint is the first 12 hex digits of the copy's SHA-256, taken with the fingerprint slot blank.
- `plan()` checks every change before `_apply()` makes any.
- `_apply()` isn't atomic across files, but each file is, and a second sync converges. No transaction is needed beyond that.

**Indexes:** none. Each run reads asink's files and every copy folder, which is the only access pattern.

**Retention:** a copy lives as long as its agent and tool do. Dropping either removes the copy at the next sync.

**Migration:**
- There's no schema version. New fields are optional.
- An unknown field is an error, so an older asink stops at a field it doesn't know instead of writing a weaker copy. For example, 0.15.0 reports "unknown field 'can'".
- That makes mixed versions in a team fail safe.

## Contracts

### Command line

| Command | Does | Output | Exit |
|---|---|---|---|
| `asink init [--global] [--tools a,b]` | Saves the tools (checkboxes in a terminal; otherwise `--tools`, or the current `config.toml`, or all five on a first run), adds the hooks, writes a starter `agents.toml` if there's none, then syncs | one line per change | 0, or 1 |
| `asink sync [--global]` | Writes and removes copies | `wrote`, `updated` or `removed <path>`, one line each. Nothing when everything is in sync. | 0, or 1 |
| `asink sync [--global] --hook <event>` | The same, run by a tool's hook | nothing, or the reply below | always 0 |
| `asink check [--global]` | Reports without changing anything | `ok     ...` and `error  ...` lines | 0, or 1 if anything is wrong |
| `asink watch [--global]` | Syncs on every change to the agents files | timestamped lines | runs until Ctrl+C (130) |
| `asink upgrade [VERSION]` | Reinstalls through uv or pipx | the command it runs | 0, or 1 |
| `asink`, `asink help`, `-h`, `-V` | Help, or the version | | `asink` alone: 2. Otherwise 0. |

Every command finds the project with `find_root`: the nearest folder above with `.git` or `.asink/`. That's never your home folder, unless you're in it.

### Copies

| Tool (`config.toml` name) | Copy, in a project | In your home folder | Hooks file |
|---|---|---|---|
| Claude Code (`claude-code`) | `.claude/agents/<stem>.md` | the same under `~` | `.claude/settings.json` |
| Codex (`codex`) | `.codex/agents/<stem>.toml` | the same under `~` | `.codex/hooks.json` |
| Gemini CLI (`gemini-cli`) | `.gemini/agents/<stem>.md` | the same under `~` | `.gemini/settings.json` |
| Grok Build (`grok-build`) | `.cursor/agents/<stem>.md` and `.grok/agents/<stem>.md` | the same under `~` | `.grok/hooks/asink.json` and `.cursor/hooks.json` |
| Antigravity (`antigravity`) | `.agents/agents/<stem>.md` | `~/.gemini/config/agents/<stem>.md` | `.agents/hooks.json`, group `asink` (`~/.gemini/config/hooks.json` at home) |

`<stem>` is the agent's name, or `<name>.local` for a local agent.

**What a copy contains:**
- **The header.** A Markdown copy starts with `---`, then `# Generated by asink from <file>. Edit that file instead. Fingerprint: <12 hex>`, then `name`, `description`, `kind: local` (Gemini only), the limits, `model`, `---`, a blank line, and the instructions.
- **Codex copies.** The header comes first, then `name`, `description` and `developer_instructions`. **0.16.0** adds `model` before `developer_instructions` when one is set.
- **Values.** Values are JSON strings. A name YAML reads as plain text is written bare.

**`readonly = true` in 0.15.0:**

| Format | Written |
|---|---|
| Claude Code | `tools: Read, Grep, Glob` |
| Gemini CLI | `tools:` with `read_file`, `read_many_files`, `list_directory`, `glob`, `grep_search` |
| Grok Build (both copies) | `readonly: true` |
| Antigravity | `tools:` with `read_file`. That still reaches every MCP server (see 0.16.0). |
| Codex | Nothing: an unrestricted copy. That's a gap 0.16.0 closes. |

### Hooks

`asink init` adds an entry to each tool's settings. Each entry runs `asink sync --hook <event>`, or `asink sync --global --hook <event>` at home:

| Settings file | Events (matcher) |
|---|---|
| `.claude/settings.json` | `SessionStart`; `PostToolUse` (`Write\|Edit`) |
| `.codex/hooks.json` | `SessionStart`; `PostToolUse` (`apply_patch\|Edit\|Write`) |
| `.gemini/settings.json` | `SessionStart`; `AfterTool` (`write_file\|replace`) |
| `.grok/hooks/asink.json`, `.cursor/hooks.json` | `sessionStart`; `postToolUse` (`Write\|Edit`). The Terminal UI reads both files, and runs a hook found in both only once. |
| `.agents/hooks.json` | Group `asink`: `SessionStart`; `PostToolUse` (`write_file\|edit_file`). Each runs `--hook antigravity`. |

**The reply.** On success the hook prints nothing. On an error, it prints one JSON object and exits 0, so the tool is never blocked:
- **Most tools:** `{"systemMessage": "asink: <error>", "hookSpecificOutput": {"hookEventName": "<event>", "additionalContext": "asink couldn't update the agent copies: <error>"}}`. For Grok Build's events, it adds `"additional_context"` with the same text.
- **Antigravity, after an edit:** `{"overwriteResult": "<the tool's output>\n\n<message>"}`.
- **Antigravity, otherwise:** `{"injectSteps": [{"systemMessage": {"systemMessage": "<message>"}}]}`.

`init` takes out only hook entries whose command is exactly one it adds, and keeps the rest of each file, including its indentation.

### Errors

Every error is a `ValueError` or an `OSError`, printed as one line: `asink: <where>: <what's wrong>. <the fix>.` Any name or path from a file goes through `_named`, and every printed line goes through `shown`.

| Kind | Example |
|---|---|
| Schema | `.asink/agents.toml: [agents.reviewer]: unknown field 'readOnly'. The fields are description, readonly, tools, instructions.` |
| Config | `no .asink/config.toml in <root>. Run asink init to choose your tools.` |
| Ownership | `.claude/agents/reviewer.md has no asink header, so asink won't overwrite it. Rename the agent in .asink/agents.toml, or delete the file, then run asink sync.` |
| Hand edit | `... was edited by hand, so asink won't overwrite it. Make the change in .asink/agents.toml or .asink/agents.local.toml, then delete the copy and run asink sync.` |
| Path | `.claude/agents/reviewer.md leads to ~/.claude/agents/reviewer.md, out of the project, through a symlink, so asink won't touch it.` |
| Settings | `.claude/settings.json isn't valid JSON: <reason>` |
| Limits (0.16.0) | See below. |
| Upgrade | `couldn't reach PyPI for asink's versions: <reason>` |

### 0.16.0: the new fields

Approved, not built.

**Example:**

```toml
[agents.implementer]
description = "Makes the change a plan describes. Doesn't run commands."
can = ["edit", "web"]
mcp = ["github"]
model = { claude-code = "opus", gemini-cli = "gemini-3-pro" }
tools = ["claude-code", "gemini-cli"]
instructions = '''...'''
```

**Meaning:**
- **No `readonly`, `can` or `mcp`:** the agent keeps every tool the session has, as today.
- **`readonly = true`:** no file edits, no commands that change anything, and no MCP servers that `mcp` doesn't name. Each tool does this its own way.
- **`can`:** reading, plus each listed word. Everything else is withheld, including every MCP server `mcp` doesn't name.
- **`mcp`:** names servers you set up in each tool's own settings. asink never writes a server's command, URL, environment or headers, so no copy it writes can start a program.

**`model`:**
- Claude Code, Gemini CLI, Grok Build (one value for both copies) and Antigravity get `model: "<value>"`. Antigravity's value is written bare.
- Codex gets `model = "<value>"`.
- A tool with no value gets `model: inherit` in Markdown, and no line for Codex, as today.

**What each word becomes, in the tools that can take it:**

| | Claude Code | Gemini CLI | Grok Build |
|---|---|---|---|
| Reading (always) | `Read, Grep, Glob` | `read_file, read_many_files, list_directory, glob, grep_search` | always on |
| `edit` | `Edit, Write, NotebookEdit` | `write_file, replace` | only with `shell`: no `readonly` line |
| `shell` | `Bash, PowerShell` | `run_shell_command` | only with `edit`: no `readonly` line |
| `web` | `WebFetch, WebSearch` | `google_web_search, web_fetch` | on in the Terminal UI. Off for every subagent in the desktop app, limited or not, which is stricter than asked and never weaker. |
| `mcp = ["github"]` | `mcp__github__*` | `mcp_github_*` | can't |
| How it's written | `tools:`, an exact list | `tools:`, an exact list | `readonly: true` in both copies |

**What each tool can take** (the limits table). A tool that can't enforce an agent's limits is an error:

| Tool | Takes | Why |
|---|---|---|
| Claude Code | every limit | Exact tool lists |
| Gemini CLI | every limit, except an `mcp` name containing `_` | It reads `mcp_github_x_*` as server `github`, so such a server can't be granted (read in its code) |
| Grok Build | no limits; or `readonly`, or `can = ["web"]` written as `readonly`, with `mcp` absent or `[]` | `readonly` refuses edits, commands (even `touch`) and MCP calls, with no prompt. Tested on 2026-12-21 in the Terminal UI (2.0.25) and in the desktop app's local agent panel (Cursor 3.35.11 base, test T2), where the MCP call never reached the server. The cloud Agents Window view is untested ([Open questions](#open-questions)). |
| Codex | no limits only | It can't keep an agent off MCP servers, and can't withhold `edit` or `web` |
| Antigravity | no limits only | With any MCP server set up, it gives every agent every server, whatever `tools` says (tested) |

**The error.** It's one message per agent, naming every tool that can't hold it, with a `tools` list without them. If that list would be empty, it gives only the second fix:

```text
asink: .asink/agents.toml: [agents.reviewer]: Codex can't keep an agent from editing files, and Antigravity can't keep one off your MCP servers, so reviewer can't be readonly there. Leave them out with tools = ["claude-code", "gemini-cli", "grok-build"], or drop readonly.
```

**Validation messages** (each after `<file>: [agents.x]: `):
- `can must be a list of words, such as ["edit", "shell"]`
- `can has "write". The words are edit, shell and web, and reading is always allowed.`
- `has both readonly and can. Use one: readonly = true, or can with the words it needs.`
- `mcp must be a list of MCP server names, such as ["github"]`
- `mcp has a server definition. asink doesn't set up MCP servers: add the server in each tool's own settings, then list its name here.`
- `"linear tools" isn't an MCP server name asink can use. Names are letters, digits, hyphens and single underscores.`
- `mcp needs readonly or can. Without either, the agent already has every MCP server you've set up.`
- `model must be a table of tools and models, such as model = { claude-code = "haiku", codex = "gpt-6-luna" }`
- `model has unknown tool 'claude'. The tools are claude-code, codex, gemini-cli, grok-build, antigravity.`
- `model for codex must be a model name on one line`
- `model for antigravity must be inherit, flash or pro`
- A top-level `[mcp]` section: `.asink/agents.toml: unknown section 'mcp'. asink doesn't set up MCP servers: add them in each tool's own settings, and list their names in an agent's mcp.`
- The unknown-field message lists `description, readonly, can, mcp, model, tools, instructions`.

**Breaking, for existing users:**
- A `readonly` agent no longer goes to Codex or Antigravity. Until its `tools` list leaves them out, every sync, check and hook stops with the error above, and every tool keeps its old copies.
- After the fix, the next sync removes the agent's Codex and Antigravity copies.

**Other changes:**
- An agent without the new fields gets byte-identical copies.
- The quick start's example, and the starter comment `init` writes, become a plain agent without `readonly`, so a first sync works whatever tools you chose.

## Decision record

| Decision | Chosen | Alternatives | Rationale | Cost accepted |
|---|---|---|---|---|
| Program shape | One module, standard library plus questionary | A package of modules; more dependencies | Contributors read one file. Installs are fast. There's less to trust. | A long file, and the habit of keeping it short |
| What triggers a sync | The tools' own hooks, plus `asink watch` | A background service | No service to install or supervise. Errors reach the AI, which can fix them. | Each tool's hook protocol to track. Some tools show hook output only to the AI. |
| Where copies live | Committed to the repository | Generated on install or checkout | A fresh clone works in every tool with no asink installed | Copies show up in diffs and reviews |
| Telling asink's files from yours | A header line with a fingerprint in each copy | A manifest of generated files | The copy carries its own proof, with no second file to lose or merge | A header in every copy. A copy whose header is removed counts as yours. |
| Order of work | Plan everything, check everything, then apply | Write as you go | A problem found anywhere means nothing is half done | Every copy folder is read on every run |
| Errors in hooks | Reply with JSON and exit 0 | Fail the hook, or block the tool | Never blocks your work, and the AI sees the problem and can fix it | A problem can go unseen where a tool shows hook output to no one. `asink check` in CI is the backstop. |
| Symlinks in a project | Refuse any change or read that a symlink takes out of the project, or into `.git` | Follow them | A cloned repository controls its symlinks, so following one lets it write anywhere | A deliberate symlink out of a project is refused. Home mode allows symlinks, for dotfiles. |
| Writing values into YAML and TOML | JSON strings | A YAML library | No dependency, and both formats read JSON strings back exactly | Quoted descriptions look unusual |
| A missing `config.toml` | An error | Guess every tool | asink never guesses which tools you use | One more step for a new clone without it |
| Permissions (0.16.0) | A closed vocabulary, `can` = edit, shell, web, translated per tool | Raw frontmatter per tool; Claude's tool names everywhere | Only a closed vocabulary lets asink check whether a copy weakens anything, and it keeps arbitrary keys out of copies | Coarse: no per-command or per-path rules |
| How a limit is written (0.16.0) | Exact allowlists | Denylists | A tool a later release adds is withheld, not granted | Restricted agents lose tools outside the words, such as `TodoWrite` and `Agent` |
| A limit a tool can't enforce (0.16.0) | An error that names the fix | Skip the tool; warn | Loud, one code path, and `agents.toml` says exactly where each agent goes. Skipping Grok would expose the Claude copy to it. | Restricted agents need `tools` lists whenever Codex or Antigravity is in `config.toml` |
| What `readonly` and `can` cover (0.16.0) | MCP servers too: only those `mcp` names | Each tool's own tools only; check the machine for configured servers | One line means the same in every tool, and `check` gives the same answer on every machine | Codex and Antigravity take only agents with no limits. Antigravity loses the `readonly` agents 0.15.0 gave it. |
| Meaning of `readonly` (0.16.0) | Each tool's read-only mode | Exactly `can = []` | Keeps 0.15.0's copies for Claude Code, Gemini CLI and Grok Build, and keeps Grok Build in | Whether a `readonly` agent can use the web differs per tool |
| The Agents Window (0.16.0) | Test it before relying on it. T2 showed that `readonly` refuses edits, commands and MCP calls in the desktop app, so nothing changed. | Ship on an assumption; treat it as unable to withhold MCP | A 5-minute test settled it, and the limits table stands as designed | A manual test before release. The cloud view is still untested. |
| How models are set (0.16.0) | A per-tool table in each agent | Tiers mapped in `config.toml`; one value for every tool | No change to `config.toml`, which `init` rewrites. Each tool's value is in plain sight. | The table repeats across agents |
| Grok Build's model (0.16.0) | One value for both copies | A key for each form | `config.toml` names tools, not forms | The value must be valid in both catalogs (assumed) |
| MCP servers (0.16.0) | Names only, from every file | Definitions in `~/.asink/agents.toml` | No file asink writes can start a program. Claude Code starts agent-file servers with folder trust alone, a weaker gate than `.mcp.json`'s per-server approval. | Servers are set up in each tool's own settings |
| `mcp` without limits (0.16.0) | An error | Allow it | Without limits, the agent already has every server | `mcp` needs `readonly` or `can` |
| `_` in server names (0.16.0) | An error only for agents that go to Gemini CLI | Refuse `_` everywhere | Doesn't charge other tools for Gemini CLI's limit | One more limits row, resting on a reading of Gemini CLI's code |
| The quick start's example (0.16.0) | A plain agent | The `readonly` reviewer | The first sync works whatever tools you chose | `readonly` appears later in the README |
| The field's name (0.16.0) | `can` | `allow`, `permissions` | Reads as a sentence. `allow` suggests rule syntax asink doesn't take. | An unusual name |

## Security

**Threat model: a hostile cloned repository.** You clone it, trust the folder in a tool, and asink's hooks run on its files. It controls everything in the project: `.asink/`, the copies, the tools' settings, and symlinks. There's no `THREAT-MODEL.md` yet. This section and the security review behind 0.15.0 are its inputs.

| Boundary | What crosses it | Controls |
|---|---|---|
| B1: repo files → asink's file changes | Paths, symlinks, file names | Every read of `.asink/`, and every write and removal, goes through `_inside`. Writes are refused out of the project or into `.git`, and a symlink chain that can't be followed is refused too. A temp file opened with `x` never follows a planted symlink. File modes are kept. |
| B2: repo content → tool permissions | Agent fields, rendered into copies | A closed schema, and values written as JSON strings. `YAML_UNSAFE` and `TOML_CONTROL` escape what YAML and TOML can't hold. Merge-conflict lines are refused. **0.16.0:** values come from a closed set (`can`), a pattern (`mcp`), or one-line text (`model`). No MCP definitions are ever written. |
| B3: repo content → messages to the AI and you | Names, paths, symlink targets | `_named` quotes anything that isn't plain, and `shown` escapes every unprintable character, so a file can't add lines or terminal escape codes |
| B4: network | PyPI's version list, and the installer | `asink upgrade` only, over HTTPS. The install itself runs through uv or pipx, from PyPI. |

- **Authentication and authorization:** none. asink is a local program with your permissions.
- **Secrets:** asink handles none, and never writes an `env` or `headers` value.
- **Data:** at rest, plain files in your repository. In transit, only PyPI.

**What a hostile repository can still do:**
- It can commit an unrestricted agent, hooks, or MCP settings directly. asink adds no capability to that.
- It can name an MCP server you set up (0.16.0). That gains nothing, because an agent without limits already has every server.

**Outside asink's guarantee: tools that read another tool's folder.**
- Grok Build reads `.claude/agents/`, and its Agents Window ignores `tools:`. An agent whose `tools` leave Grok Build out still reaches it there through its Claude Code copy, with no limits.
- Copilot, Goose and others read `.claude/agents/` or `.agents/agents/`.
- The README must say this (0.16.0).

**Gaps in 0.15.0 that 0.16.0 closes:**
- A `readonly` agent gets an unrestricted Codex copy.
- A `readonly` agent's Antigravity copy can use every MCP server you've set up (the 0.15.0 README says so).

## Observability

asink is a command-line program. It has no logs, metrics, traces or telemetry, by design. What you can see:
- **stdout:** one line per change (`wrote`, `updated`, `removed`). Nothing when all is in sync.
- **stderr:** `asink: <message>` and exit 1, outside hook mode.
- **Hook mode:** JSON for the AI and you. Who sees it depends on each tool; the README lists it per tool.
- **`asink check`:** one line per file, and exit 1 on any problem. In CI, that's the alert.

The gap: an error in a hook reaches only those the tool shows hook output to. A broken `agents.toml` can wait unseen until a session start, or until CI runs `asink check`.

## Risks and bottlenecks

- **First thing to break: asink's per-tool tables drift from the tools themselves.** The tables are paths, formats, hook events and matchers, reply shapes, tool names and, in 0.16.0, what each tool can enforce. Five tools ship often. Tests found tool names that changed between releases, and an Antigravity behaviour its docs contradict (its `tools` list doesn't withhold MCP).
  - Mitigation: re-run the tool checks on each asink release, and pin every table row with a test.
- **First to slow down under load:** `plan()`, which reads every file in all six copy folders on every hook run. At tens of agents that's milliseconds. It grows with the number of files in those folders, yours included.
- **Single points of failure:**
  - `agents.toml`: it's in git, and a failed sync changes nothing.
  - **0.16.0:** the limits table. One wrong "can enforce" entry would write a weaker copy into every project that upgrades.
  - PyPI, for `upgrade` only.
- **Hooks running at the same time.** The Terminal UI reads two hook files, and tools fire hooks in parallel.
  - Handled: each file is written whole, removals tolerate a file already gone, and a file that vanishes while being read is taken as gone.
  - Windows can't replace a file another process has open, so the replace is retried four times.
- **Mixed asink versions in a team.** They fail safe: an older asink errors on a field it doesn't know.
  - A 0.15.0 asink still writes a Codex copy for a `readonly` agent with no `tools` list, which 0.16.0 refuses. Both agree once the `tools` list is added.
- **0.16.0, Gemini CLI's underscore limit** rests on reading its code, not a run. Google refused the account the check needed.
- **0.16.0, Grok Build's cloud Agents Window view is untested.** A cloud agent could load the committed `.cursor/agents` copies. The same harness refused the same way on the two surfaces tested, so a leak is unlikely, but it isn't shown.
- **0.16.0, Gemini CLI users moving to Antigravity** lose `can` agents. Antigravity takes none until it honours `tools` for MCP.

## Open questions

| # | Question | Who, and when | What it changes |
|---|---|---|---|
| Cloud view | In Grok Build's cloud Agents Window view, on a pushed repository: does a cloud agent load `.cursor/agents`, and does `readonly` refuse there too? | Optional, when convenient | Nothing, unless it shows a leak. Then Grok Build's limits row becomes "no limits only". The Terminal UI and the desktop app's local agent panel refuse the same way (T1, T2). |
| Naming | The README calls the `.cursor` form "the Agents Window". In the desktop app tested, the view by that name offered only GitHub and cloud repositories, and the local `.cursor` agents ran in an editor window's agent panel. | With 0.16.0's README | The README's wording |
| T4 | Does Gemini CLI really refuse an MCP server whose name has `_`, and match `mcp_github_*` exactly? | When a Google account Gemini CLI still serves is available | Whether the underscore row stays |
| T8 | Does Grok's `readonly` let through an MCP tool its server marks `readOnlyHint: true`? | Before 0.16.0, if cheap | The README's Grok sentence |
| T3b | Does Antigravity still give restricted agents MCP tools? | On each asink release | Whether Antigravity can take restricted agents |
| Q3 | Rename asink's own `tools` field, since every tool uses `tools` for a tool allowlist? | A later breaking release | The schema |
| D1 | MCP server definitions, if ever wanted | Not planned | They'd be only in `~/.asink/agents.toml`, only for tools that can take them, and only after confirming each tool's `${VAR}` expansion in agent files |
| R6 | A `skills` list per agent | Parked | One more list field, like `mcp`. Nothing in the schema blocks it. |
| | A `THREAT-MODEL.md` | `security-engineer`, when wanted | The Security section |

## Drift

- There was no earlier architecture document, so there's no drift against one.
- **This document is ahead of the code for 0.16.0**, on purpose, and every such part is marked. Until 0.16.0 is built:
  - `FIELDS` has four keys.
  - `READONLY` still writes Antigravity's `tools: [read_file]`, and Codex gets an unrestricted copy.
  - The quick start and `STARTER` show a `readonly` reviewer.
- **Checked against the code at `bf899ec`:** the copy paths, the hook files, events and matchers, the reply shapes, the `readonly` mapping, the exit codes and the messages quoted here. No other drift was found.
