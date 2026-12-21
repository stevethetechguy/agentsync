# asink architecture

How asink is put together, and why. This document governs the structure: change it when the structure changes, and record any gap between it and the code under [Drift](#drift).

It describes:
- 0.15.0, as built (`src/asink/cli.py` at `bf899ec`, with the release's later fixes listed under [Drift](#drift)).
- The per-agent fields `can`, `mcp` and `model`, approved for 0.16.0 but **not built yet**. Everything that doesn't exist yet for them is marked **0.16.0**.
- Hooks you write once for every tool, designed but **not approved or built**. Their parts are marked **Hooks**. Seven decisions (hooks D1 to D7) and seven tests in the real tools (T9 to T15) are open: see [Open questions](#open-questions).

**Release order, decided by the owner:** 0.16.0 first, then hooks, then packages (sharing agents between projects, with a lock file). The hooks design assumes 0.16.0's `can` words and its strict rule are already in the code.

The diagrams are in [`diagrams/`](diagrams), in PlantUML. Render them with `plantuml diagrams/*.puml`.

| Diagram | Shows |
|---|---|
| `01-context.puml` | asink, the people and tools around it, and the hostile repository it must withstand |
| `02-components.puml` | The parts of `cli.py`, and what calls what |
| `03-data-model.puml` | asink's files, the agent and hook models, copies and hook entries |
| `04-sync-sequence.puml` | A sync from a tool's hook, with every error branch |
| `04-hook-sequence.puml` | **Hooks:** a hook that can block a tool call, with every error branch |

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

**Hooks** let you write a hook once, as a `[hooks.<name>]` section, and have it run in every tool:
- `asink sync` adds an entry to each tool's hook settings that runs `asink hook <tool> <event> <fingerprint>`.
- When the tool fires it, asink reads the tool's input, gives your script the same JSON in every tool, and turns the script's answer into the tool's own.
- Phase 1 covers the moments all six forms share one to one:
  - A session starts.
  - Before a shell command, an edit or an MCP call. A hook can block it.
  - After one. A hook can tell the AI something.
  - A turn ends. A hook can keep the AI working.
- The [Hook map](#hook-map) places every other moment in phase 2 (a workaround is needed) or later (some tool can't do it at all).

## Requirements and assumptions

| Dimension | Pinned |
|---|---|
| Functional | **F1** Read `.asink/agents.toml` (and, in a project, `.asink/agents.local.toml`). Reject anything outside the schema, with a message that names the file and the section. **F2** For each agent, write a copy for each tool in `.asink/config.toml`, or in the agent's `tools`, in that tool's format. **F3** Remove copies asink wrote that are no longer wanted. Never overwrite or remove a file asink didn't write, or a copy edited by hand. **F4** Add and remove asink's sync hooks in each tool's settings, keeping everything else in them. **F5** Do the same with `--global`, for `~/.asink/` and the tools' folders in your home folder. **F6** `asink check` exits 1 when anything is wrong or out of date, for CI. **F7** `asink watch` and `asink upgrade`. **F8 (0.16.0)** `can`, `mcp` and `model`, each becoming a setting the tool enforces, never an instruction. **F9 (Hooks)** Hooks written once run in every tool in `config.toml`, with one input and one answer for your script. A crash, a timeout or a bad answer blocks, wherever asink is running. A hook a tool can't honour is an error, never dropped. |
| Actors | You. The AI in each tool, which gets asink's errors through the hooks. The five coding tools. CI. A hostile cloned repository. PyPI, plus uv or pipx (`upgrade` only). **Hooks:** your hook scripts, which asink runs with your permissions. |
| Scale | ASSUMED: up to about 50 agents per file, and one project per run. A sync runs at every session start and after every AI edit, in every project with asink's hooks. **Hooks:** ASSUMED up to about 20 hooks per file. A hook before a tool runs on every tool call it matches. |
| Latency | ASSUMED: a hook sync stays well under 100 ms. questionary is imported only for `init`'s checkboxes. **Hooks:** ASSUMED asink adds at most 100 ms before your script starts. `asink --version` takes 68 ms (median of 15 runs, 0.15.0, Python 3.14, on the owner's Mac), and its imports without `urllib.request` take 48 ms against 23 ms for Python alone. So the budget holds if `asink hook` imports no `urllib` or questionary and reads only `agents.toml` and `.asink/hooks/`. |
| Durability | The source is `agents.toml`, in git. The copies are derived from it and committed. A failed sync writes nothing. Each file is written whole (a temp file, then a replace). Nothing of yours is ever lost: asink changes only its own copies, its hook entries, its `.gitignore` lines and `config.toml`. **Hooks:** `asink hook` writes no file in the project or your home folder. |
| Constraints | Python 3.12.11+, not 3.13.0 to 3.13.3 (see [Drift](#drift)). Standard library plus questionary (CONTRIBUTING.md). One module. macOS, Linux and Windows. No network access except `asink upgrade`. Small: 668 non-blank, non-comment lines in 0.15.0 (`df419a8`), about 721 after 0.16.0, and about 895 after hooks phase 1 (range 870 to 930). The README makes no line-count claim. |

## Style

**Chosen: a single-module command-line program, started by the tools' own hooks.** A pure planning step, `plan()`, works out every change and checks all of them before `_apply()` makes any.

**Runner-up: a background watcher.** It would be `asink watch`, always on, as a login item or a service. It lost for three reasons:
- It needs installing and supervising on three operating systems.
- It runs when no tool asked for anything.
- It can't reach the AI, which is what makes a broken `agents.toml` fixable mid-session.

The hooks already fire at the right moments, and `asink watch` stays for editing outside any tool.

Also considered: a plugin or extension per tool. That's five codebases in five plugin systems, for what is one file transformation.

**Hooks keep the same shape.** Each tool starts `asink hook` for an event. It runs your scripts, answers, and exits.
- **Runner-up: an asink process that stays running,** which the tools' entries would reach in a few milliseconds instead of about 70. It lost for two reasons. It's a background process to install and supervise, and asink has none. And an entry that can't reach it fails open in three tools, which makes one more way for a gate to fail.
- **Also considered: your script's command written straight into each tool's settings,** with no asink at run time. It's the fastest. But your script would then face six input formats and six answer formats, and translating them is the reason this feature exists.

## Components

All in `src/asink/cli.py`. The 0.16.0 parts are grey in `02-components.puml`, and the hooks parts blue.

| Component | Responsibility (one sentence) | Interface | Depends on | Data it owns | Failure mode |
|---|---|---|---|---|---|
| Command line | Runs one command and turns any error into a message, or into JSON in hook mode. | `main(argv) -> exit code` | every component below | none | `asink: <message>` on stderr and exit 1. In hook mode, JSON on stdout and exit 0. **Hooks:** `asink hook` turns any error into the event's failure answer (see [Hooks](#hooks)). |
| Root finder | Decides which folder is the project, and where each tool reads there. | `find_root`, `is_home`, `_at`, `HOME_PATHS` | none | none | None. With no `.git` or `.asink/` above it, below your home folder, the folder you're in is taken as the project. |
| Source reader | Reads asink's TOML files from inside the project, and rejects anything outside the schema. | `read_agents`, `load_agents`, `load_config`, `parse_agents`, `check_tools`, `_read_source` | Path guard, `tomllib` | `FIELDS`, `NAME`, `TOOLS`. **Hooks:** `HOOK_FIELDS`, the event and action words. | A `ValueError` naming the file and section. Nothing is written. **Hooks:** a hook run reads only the `[hooks]` sections, so a mistake in an agent never blocks a tool call. |
| Renderers | Turn an agent into one format's copy text. | `render_markdown(fmt, agent)`, `render_codex(agent)`, `_string`, `_header`, `_fingerprinted` | `READONLY`. 0.16.0: the grant table. | none | None at run time. Values are validated first, then written as JSON strings, which YAML and TOML both read back exactly. |
| Planner | Works out every change (copies, removals, `.gitignore`, `init`'s files) and checks all of them before any is made. | `plan(root, tools, files) -> {path: text or None}` | Source reader, Renderers, Ownership check, Path guard. 0.16.0: the limits check. **Hooks:** Hook entries. | none | A `ValueError`: not asink's file, edited by hand, or a symlink out of the project. 0.16.0 adds: a tool can't enforce a limit. |
| Ownership check | Tells asink's copies from your files, and a hand edit from asink's own text. | `generated(text)`, `edited_by_hand(text)`, `_header_in` | `hashlib` | `HEADER`, the fingerprint | A copy whose header was removed counts as yours, so asink refuses to overwrite it. That's safe, and the message says so. |
| Path guard | Resolves where a path really is, and refuses one that a symlink takes out of the project or into `.git`. | `_inside(root, rel) -> Path`, `_real` | `os.path.realpath` | none | A `ValueError` before any change. A symlink chain it can't follow is refused rather than guessed at. |
| Writer | Makes the planned changes: removals first, then each file written whole. | `_apply`, `_write`, `_remove` | Path guard | none | An `OSError` partway through (a full disk, a permission). Each file is whole, but not every file may be changed. The next sync converges. |
| Hook installer | Saves `config.toml`, and adds or removes asink's hook entries in each tool's settings, keeping the rest. | `init(root, tools)`, `ask_tools`, `_without_asink` | Planner, Writer, questionary | `HOOK_FILES`, `HOOK_COMMAND` | Invalid JSON in a settings file is a `ValueError` before any file changes. **Hooks (D2):** the settings code moves into Hook entries, inside `plan()`, so `init` saves `config.toml` and the starter, then plans. |
| Hook reply | Turns a sync error into the JSON each tool's hook protocol shows the AI and you. | `hook_reply(event, error) -> str` | none | each tool's reply shape | Never fails the hook: exit 0. **Hooks:** it also reports a hook that failed where nothing can be blocked. |
| Reporter | Lists each of asink's files and the state of the copies, for `asink check`. | `report(root) -> (lines, ok)`, `check(root)` | Source reader, Planner | none | `ok` is false, so the exit code is 1. **Hooks:** it also lists each hook, what it runs, and the fingerprint. |
| Watcher | Syncs whenever the agents files' contents change, until Ctrl+C. | `watch(root)` | Planner, Writer | none | Prints the error, and retries on the next save. **Hooks:** it watches `.asink/hooks/` too. |
| Upgrader | Asks PyPI for asink's versions and reinstalls through uv or pipx. | `upgrade(version)`, `_release` | `urllib`, `subprocess` | `PYPI` | An error, and nothing changes. It's the only network access. **Hooks:** `urllib.request` is imported only here, which saves about 11 ms on every hook run (measured). |
| Message guards | Keep a name or path from a file from adding lines, escape codes, or words that pass for asink's own. | `_named(value)`, `shown(text, root)` | none | none | None. |
| Grant table (0.16.0) | Holds each format's tool names for reading, for each word, and its MCP pattern. | A constant for `claude` and `gemini`. It replaces `READONLY` for them, and Grok's copies keep `readonly: true`. | none | The tables in [Contracts](#0160-the-new-fields) | A tool renames one of its tools: the copy turns stricter, and the agent quietly loses that tool. |
| Limits table and check (0.16.0) | Stops the sync before any write when a tool can't enforce an agent's limits. | A constant keyed by tool, checked in `plan()` before rendering | `Agent`, `config.toml` | The limits table | A wrong "can enforce" entry would write a weaker copy everywhere. One test per row guards against it. |
| Hook table (Hooks) | Holds, for each tool's settings file, its event names, its matcher for each action, where its input keeps each field, its answer of each kind, and its extra entry fields. | Constants | none | The tables in [Hooks](#hooks) | A tool renames a field or a tool: a gate can't tell the action, so it blocks. An after-tool context is lost, and reported as a failure. One test per row. |
| Hook fingerprint (Hooks) | Fingerprints the hooks and every file in `.asink/hooks/`, so any change gives every entry a new command. | `hook_fingerprint(root, hooks) -> str` | Path guard, `hashlib` | none | A file there that a symlink takes out of the project is a `ValueError`: the sync stops, and a hook run blocks. |
| Hook entries (Hooks) | Works out asink's entries in each tool's settings: the sync hook's, and one for each event your hooks use there, keeping everything else. | `_settings(root, tools, hooks) -> {path: text}`, called by `plan()` | Hook table, Hook fingerprint, Path guard | `HOOK_FILES`, the hook table | Invalid JSON in a settings file is a `ValueError` before any file changes, as today. |
| Hook runner (Hooks) | Runs `asink hook`: reads the tool's input, checks the fingerprint, runs the scripts that match, and answers in the tool's format. | `run_hooks(tool, event, fingerprint, is_global) -> exit code`, printing the answer. It finds the root by the fingerprint. | Source reader, Hook fingerprint, Hook table, `subprocess` | none | Any error becomes the event's failure answer, a block before a tool. Not caught: asink unable to start, or killed. Then Claude Code and Grok Build block, and Codex, Gemini CLI and Antigravity let the call through. |

## Data model

See `03-data-model.puml`.

**asink's files:**

| File | Holds | Committed |
|---|---|---|
| `.asink/agents.toml` | `[agents.<name>]` sections, and nothing else. **Hooks:** `[hooks.<name>]` sections too. | yes |
| `.asink/agents.local.toml` | The same, for your machine only. Copies get `.local` in their names. Project only. **Hooks:** no hooks, since their entries go in committed settings files. | no: asink adds `.gitignore` lines |
| `.asink/config.toml` | `tools = [...]`, at least one | yes |
| `.asink/hooks/` (Hooks) | The scripts your hooks run. asink fingerprints every file in it. | yes |
| `~/.asink/agents.toml`, `~/.asink/config.toml`, `~/.asink/hooks/` | The same, for every project (`--global`) | n/a |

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

**A hook** (Hooks, `Hook`, a frozen dataclass):

| Field | Type | Rules |
|---|---|---|
| name | the section name | As an agent's name. Unique among hooks. |
| `event` | text | required: `session-start`, `before-tool`, `after-tool` or `turn-end` |
| `actions` | list of `shell`, `edit`, `mcp` | required for `before-tool` and `after-tool`, and an error for the other events. 0.16.0's words, plus `mcp`. `read` and `web` come later ([Hook map](#hook-map)). |
| `run` | list of text | required: the program, then its arguments. Run without a shell, in the folder that holds `.asink/`. |
| `timeout` | whole seconds | optional, 1 to 600. Default 30. |
| `tools` | list of tool names | optional, as for agents |

**Copies:** at most one per format the agent goes to, so at most six per agent. Paths are in [Contracts](#copies). A copy path is unique ignoring case, because macOS and Windows see `Reviewer.md` and `reviewer.md` as one file.

**Hook entries (Hooks):** at most one per event per settings file, for the hooks that go to that file's tool. See [Hooks](#hooks).

**Consistency:**
- The copies are a pure function of the agents files, `config.toml`, and whether the root is your home folder.
- **Hooks:** the hook entries are a pure function of the hooks, the files in `.asink/hooks/`, `config.toml`, and whether the root is your home folder. A hook run only reads.
- Ownership and hand edits are told by the header: its fingerprint is the first 12 hex digits of the copy's SHA-256, taken with the fingerprint slot blank.
- `plan()` checks every change before `_apply()` makes any.
- `_apply()` isn't atomic across files, but each file is, and a second sync converges. No transaction is needed beyond that.

**Indexes:** none. Each run reads asink's files and every copy folder, which is the only access pattern. A hook run reads `agents.toml` and `.asink/hooks/`, and no copy folder or `config.toml`.

**Retention:** a copy lives as long as its agent and tool do. Dropping either removes the copy at the next sync. **Hooks:** an entry lives as long as some hook uses its event for its tool.

**Migration:**
- There's no schema version. New fields are optional.
- An unknown field is an error, so an older asink stops at a field it doesn't know instead of writing a weaker copy. For example, 0.15.0 reports "unknown field 'can'".
- That makes mixed versions in a team fail safe. **Hooks:** an asink without hooks stops at "unknown section 'hooks'". The entries are a different matter: see [Risks](#risks-and-bottlenecks).

## Contracts

### Command line

| Command | Does | Output | Exit |
|---|---|---|---|
| `asink init [--global] [--tools a,b]` | Saves the tools (checkboxes in a terminal; otherwise `--tools`, or the current `config.toml`, or all five on a first run), adds the hooks, writes a starter `agents.toml` if there's none, then syncs | one line per change | 0, or 1 |
| `asink sync [--global]` | Writes and removes copies. **Hooks (D2):** and keeps asink's entries in each tool's settings up to date. | `wrote`, `updated` or `removed <path>`, one line each. Nothing when everything is in sync. | 0, or 1 |
| `asink sync [--global] --hook <event>` | The same, run by a tool's hook | nothing, or the reply below | always 0 |
| `asink hook [--global] <tool> <event> <fingerprint>` (Hooks) | Run by a tool's hook entry: runs the hooks that match | the tool's answer, as JSON | 0, or 2 to block where the tool reads exit 2 |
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

### Sync hooks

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

`init` takes out only hook entries whose command is exactly one it adds, and keeps the rest of each file, including its indentation. **Hooks (D2):** `asink sync` keeps these entries too, so a sync puts back a sync entry that's missing and takes out one for a tool no longer in `config.toml`.

### Hooks

Designed, not approved or built. It comes after 0.16.0.

**Example:**

```toml
[hooks.no-force-push]
event = "before-tool"
actions = ["shell"]
run = ["python3", ".asink/hooks/no_force_push.py"]
timeout = 5

[hooks.tests-pass]
event = "turn-end"
run = ["python3", ".asink/hooks/tests_pass.py"]
timeout = 300
tools = ["claude-code", "codex"]
```

**Events (phase 1):**

| `event` | When | Your script can answer |
|---|---|---|
| `session-start` | A session starts, or resumes, in each tool's own sense | nothing: it runs, and only a failure is reported |
| `before-tool` | Before a shell command, an edit, or an MCP call, as `actions` says | block the call, with a reason for the AI |
| `after-tool` | After one | context: text for the AI |
| `turn-end` | The AI finishes its reply | block the stop: keep working, with the reason as the AI's next instruction |

**What your script gets on stdin,** the same in every tool:

```json
{
  "version": 1,
  "event": "before-tool",
  "hook": "no-force-push",
  "tool": "codex",
  "action": "shell",
  "command": "git push --force origin main",
  "cwd": "/Users/sam/code/app"
}
```

- `action` is there for `before-tool` and `after-tool`, and `command` when the action is `shell`.
- `continued` is there for `turn-end`. It's always `false` in phase 1, since a turn already continued runs no turn-end hooks (D5), and it lets phase 2 lift that limit.
- `cwd` is the folder the tool ran `asink hook` in, which asink takes from its own working folder rather than from each tool's input.
- The script runs in the folder that holds `.asink/`: the project's root, or your home folder for a global hook. So a path in `run` is from there.
- `run`'s first item is the program. With a `/` in it, it's a path from that folder. Without one, it's looked up on your PATH, as the shell would, with Windows' extensions too.
- Phase 2 adds fields, such as an edit's paths. A change that breaks a script raises `version`.

**How your script answers:**
- **Nothing to say:** exit 0, with nothing on stdout, or `{}`.
- **`{"block": "<reason>"}`:** before a tool, the call is blocked, and the reason goes to the AI, and to you where the tool shows it. At turn end, the AI keeps working, with the reason as its next instruction.
- **`{"context": "<text>"}`:** after a tool, text for the AI.
- **Exit 2, with the reason on stderr,** means the same as `block` (before a tool, at turn end) or `context` (after a tool), as in Claude Code's own hooks.
- **Anything else is a failure:** another exit code, output that isn't one JSON object, an unknown key, a key the event can't take (such as `context` at session start), or no answer within `timeout`.

**More than one hook for an event:** they run one at a time, in the file's order.
- Before a tool, the first block wins, and the hooks after it don't run.
- After a tool, every hook runs, and their contexts are joined, each after its hook's name.
- At turn end, the first block wins. **A turn that a turn-end hook already continued runs no turn-end hooks (D5).** So a hook keeps the AI working at most once in a row.

**Failures.** asink fails closed wherever it's running:

| What fails | `before-tool` | `after-tool`, `session-start` | `turn-end` |
|---|---|---|---|
| Your script: a crash, an exit code other than 0 or 2, no answer within `timeout`, or an answer asink can't read | Blocked, with a reason that names the hook and what went wrong | The AI and you are told, as the sync hook tells them a problem | The AI stops, and the AI and you are told |
| asink at run time: `agents.toml` isn't valid TOML, the fingerprint doesn't match, the tool's input can't be read, a tool name asink can't place, or a bug in asink | The same | The same | The same |
| asink can't start, or the tool kills it at the entry's timeout | Claude Code (`onFailure`) and Grok Build (`failClosed`) block. Codex, Gemini CLI and Antigravity let the call through, and report a failed hook (D3). | The tool reports a failed hook | The AI stops |

What keeps that last row rare:
- **One catch-all.** Every error in `asink hook` becomes the event's failure answer, as every error in `asink sync --hook` becomes a reply today.
- **asink's own timer.** asink stops a script at its `timeout`. Each entry's `timeout` is the sum of its hooks' timeouts plus 5 seconds, so the tool never needs to stop asink.
- **No waiting on pipes.** A script's output goes to temporary files, so a process the script leaves behind can't keep asink waiting.
- **A short path.** `asink hook` reads `agents.toml` and `.asink/hooks/` only, and imports neither questionary nor `urllib`. A hook's `tools` says whether it runs for the tool in the command, so `config.toml` isn't needed.
- **Limits.** asink reads at most 16 MiB of the tool's input, and 1 MiB of a script's output. More is a failure.
- **Only exits 0 and 2, and never an empty reason.** Codex lets a call through on exit 2 with nothing on stderr.

**asink never approves a call.** "Nothing to say" leaves each tool's own permission rules and prompts in charge. asink never writes Claude Code's `permissionDecision: "allow"`, Grok Build's `permission: "allow"` or Antigravity's `auto_approve`, which would skip a prompt you'd otherwise see.

**The entries asink writes.** One per event that the tool's hooks use, beside the sync entries:

| Settings file | `session-start` | `before-tool` | `after-tool` | `turn-end` | A `before-tool` entry also has |
|---|---|---|---|---|---|
| `.claude/settings.json` | `SessionStart` | `PreToolUse` | `PostToolUse` | `Stop` | `"onFailure": "block"` |
| `.codex/hooks.json` | `SessionStart` | `PreToolUse` | `PostToolUse` | `Stop` | nothing: Codex 0.160.1 has no such setting |
| `.gemini/settings.json` | `SessionStart` | `BeforeTool` | `AfterTool` | `AfterAgent` | nothing: Gemini CLI has no such setting |
| `.grok/hooks/asink.json` | `sessionStart` | `preToolUse` | `postToolUse` | `stop` | `"failClosed": true` |
| `.cursor/hooks.json` | `sessionStart` | `preToolUse` | `postToolUse` | `stop` | `"failClosed": true` |
| `.agents/hooks.json`, group `asink` | `SessionStart` | `PreToolUse` | `PostToolUse` | `Stop` | nothing: Antigravity has no such setting |

- **The command** is `asink hook <tool> <event> <fingerprint>`, or `asink hook --global ...` at home. `<tool>` is the tool the file belongs to, and `<event>` is asink's name for the event.
- **Both Grok Build files say `grok-build`.** So the Terminal UI, which reads both, runs the entry once, as it does the sync entry.
- **Each Grok Build file keeps 0.15.0's shape.** `.grok/hooks/asink.json` holds matcher groups, each with a `hooks` list, under Cursor's camelCase names. The Terminal UI maps those to its own events and tests the matcher against its own tool names. `.cursor/hooks.json` holds Cursor's flat entries, for the Agents Window. The Terminal UI runs a flat `preToolUse` entry only before its shell tool, and skips any flat entry when another hook runs the same command, so there the `.grok` entry runs, once.
- **`timeout`** is in seconds, except in Gemini CLI, which takes milliseconds.

**Matchers.** A `before-tool` or `after-tool` entry matches the tool names of the actions its hooks name:

| | `shell` | `edit` | `mcp` |
|---|---|---|---|
| Claude Code | `Bash`, `PowerShell` | `Edit`, `Write`, `NotebookEdit` | `mcp__.*` |
| Codex | `Bash`, `exec_command` | `apply_patch`, `Edit`, `Write` | `mcp__.*` |
| Gemini CLI | `run_shell_command` | `write_file`, `replace` | `mcp_.*` |
| Grok Build, both files | `Shell`, `Bash`, `run_terminal_command` | `Write`, `Edit`, `search_replace`, `write`, `hashline_edit` | `MCP:.*`, `mcp__.*`, `.+__.+` |
| Antigravity | `run_command` | `write_file`, `edit_file` | `call_mcp_tool`, `mcp_.*` |

- **Every matcher is written whole,** as `^(a|b|c)$`. Each tool reads it as a regular expression, and without the anchors `Write` would also take a tool such as `TodoWrite`.
- **asink places the tool name it's given in an action with the same patterns,** also whole. Grok Build's row holds the names of both forms and the Terminal UI's own names, since either can arrive (T10).
- **A name in no pattern, before a tool, is a failure,** so the call is blocked. The anchors make that a sign of a renamed tool, never a near miss.
- **A hook for one action never sees another's calls.** An entry's matcher is the union of its hooks' actions, and asink runs only the hooks whose actions include the call's.

**Reading each tool's input:**

| | Tool name | Shell command | Turn already continued | Also |
|---|---|---|---|---|
| Claude Code, Codex, Gemini CLI | `tool_name` | `tool_input.command` | `stop_hook_active` | |
| Grok Build | `tool_name` or `toolName` | `tool_input.command` or `toolInput.command` | `stopHookActive` or `stop_hook_active`, or `loop_count` above 0 | The Terminal UI's `Stop` fires once more as a session ends: turn-end hooks run only when `reason` is missing or `end_turn`. |
| Antigravity | `toolCall.name` | `toolCall.args.CommandLine` | `continuationActive` | `result`, to keep the tool's output in an after-tool answer. A `Stop` whose `rootConversationId` differs from `conversationId` is a subagent's, and runs no turn-end hook (T14). |

**Writing each tool's answer:**

| | Nothing to say | Block before a tool | Context after a tool | Keep working at turn end |
|---|---|---|---|---|
| Claude Code, Codex | `{}` | Exit 2, the reason on stderr, and `hookSpecificOutput.permissionDecision: "deny"` with the reason on stdout | `hookSpecificOutput.additionalContext` | `{"decision": "block", "reason": "..."}` |
| Gemini CLI | `{}` | Exit 2, the reason on stderr, and `{"decision": "deny", "reason": "..."}` | `hookSpecificOutput.additionalContext`. Never exit 2, which hides the tool's result. | `{"decision": "deny", "reason": "..."}`, which retries the turn |
| Grok Build | `{}` | Exit 2, the reason on stderr, and both `permission: "deny"` with `agent_message` and `user_message`, and Claude Code's form | `additional_context`, and Claude Code's form, as the sync reply does | `{"decision": "block", "reason": "...", "followup_message": "..."}` |
| Antigravity | `{}` | Exit 0 and `{"decision": "deny", "reason": "..."}`. Exit 2 is a failure there, which lets the call through. | `overwriteResult`: the tool's output, then the context, as the sync reply does | `{"decision": "continue", "reason": "..."}` |

**Grok Build runs each hook once.** It runs `.claude/settings.json`'s hooks as well as its own.
- **The Terminal UI** runs a command found in several files once, so `.grok/hooks/asink.json` and `.cursor/hooks.json` don't double up.
- **The Agents Window** runs every matching hook from every source.
- **So Claude Code's entry stands aside in Grok Build.** When `asink hook claude-code ...` gets input that marks Grok Build, it answers `{}` and runs nothing. The marks are `cursor_version`, `workspace_roots`, `workspaceRoot`, or a camelCase `hookEventName`, none of which Claude Code sends. Grok Build's own entries run the hooks, in both forms' answer formats.
- **Environment variables aren't used.** An integrated terminal can pass `CURSOR_VERSION` to Claude Code, which would then skip its own hooks.
- **T9** checks the marks. Without `grok-build` in `config.toml`, asink's hooks don't run in Grok Build at all, as no copies are written for it.

**The fingerprint** is the first 32 hex digits of a SHA-256 over two things:
- Every hook in the file, in order, with its defaults filled in.
- Every file in `.asink/hooks/`, with its path. Line endings are read as `\n`, so Windows checkouts agree. Names that start with a dot, and `__pycache__` folders, are left out.

It's in every entry's command, so any change to a hook or a script there changes every entry. `asink hook` works it out again before it runs anything, and blocks if it differs. So Codex and Gemini CLI, which review an entry's command, review every change, and a changed script never runs under an old approval. A program a hook runs from elsewhere, such as `npm`, or a script in `scripts/`, is covered only by its name, as in a hook you write into a tool's settings yourself.

**Which folder's hooks run.** The fingerprint also names the source. From the folder the tool ran `asink hook` in, asink looks upward for the nearest folder with `.asink/` that you own, below your home folder, whose fingerprint is the command's, and runs that folder's hooks. So a session that moves into a nested repository still runs the hooks of the project the tool loaded. If no folder matches, the call is blocked with the fingerprint error. `--global` always uses your home folder.

**Taking entries out.** asink recognises its hook entries by their whole command: `asink hook`, then `--global` or nothing, a tool, an event and 32 hex digits. It takes out only those, as it takes out only its exact sync commands today.

**`asink check`** adds a line for each hook, and the fingerprint, so you can match it to what Codex shows in `/hooks`:

```console
$ asink check
ok     .asink/agents.toml: 2 agents, 2 hooks
ok     .asink/config.toml: claude-code, codex, grok-build
ok     hook no-force-push: before-tool (shell) runs python3 .asink/hooks/no_force_push.py
ok     hook tests-pass: turn-end runs python3 .asink/hooks/tests_pass.py, in claude-code and codex
ok     Hook fingerprint 3f9a1c2b7d10e4f5a6b7c8d9e0f1a2b3, over 2 hooks and 2 files in .asink/hooks/
ok     The copies, and asink's entries in each tool's settings, are up to date.
```

It doesn't look for the programs on your PATH, so it gives the same answer on every machine. A path in `run` under `.asink/hooks/` that isn't there is an error.

**Errors** (each after `<file>: [hooks.x]: `):
- `unknown field 'command'. The fields are event, actions, run, timeout, tools.`
- `event must be session-start, before-tool, after-tool or turn-end`
- `before-tool needs actions, such as actions = ["shell"]`, and `session-start has no actions`
- `actions has "read". A hook can watch shell, edit and mcp.`
- `run must be a list: the program, then its arguments, such as ["python3", ".asink/hooks/check.py"]`
- `timeout must be a whole number of seconds, from 1 to 600`
- `run names .asink/hooks/check.py, which isn't there`
- In `.asink/agents.local.toml`: `hooks can't be local, since the settings their entries go in are committed. Put a hook for your machine only in ~/.asink/agents.toml.`
- The unknown-section message becomes `Agents go in [agents.<name>] sections, and hooks in [hooks.<name>].`

**The strict rule for hooks.** A hook going to a tool that can't honour it is an error that names the tool and suggests a `tools` list without it, as in 0.16.0. Phase 1 holds only what every tool can do, so it has no such case yet. Phase 2 and later bring them, such as a `read` hook for Codex.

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
| Hooks | See [Hooks](#hooks). A blocked call's reason: `<the script's reason> (asink hook no-force-push)`. A changed fingerprint: `asink's hooks changed after this tool loaded its entry. Run asink sync, then reload the tool's hooks or start a new session. In Codex, trust the new entry in /hooks.` |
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

## Hook map

Every hook moment in the six forms of the five tools, and where each stands. It's the reference for hooks: phase 1 builds only the rows marked so.
- **Phase 1:** one to one in all six. Built first.
- **Phase 2:** every form has it, or has the data to make it, but one or more needs a workaround.
- **Later:** a hard gap: some form has no way to do it.
- **Not planned:** one tool only.

**Sources.** Each tool's hook docs, fetched on 2026-12-21, at these versions:
- Claude Code 2.1.353 (code.claude.com/docs/en/hooks).
- Codex 0.160.1: learn.chatgpt.com/docs/hooks, and its source, `codex-rs/hooks`.
- Gemini CLI 0.71.1: geminicli.com/docs/hooks, and its source, `packages/core/src/hooks`.
- Grok Build's Terminal UI 2.0.25: docs.grok.com/build/features/hooks, and the user guide that ships with it.
- Grok Build's Agents Window (the desktop app, on Cursor 3.35.11): docs.grok.com/build/agents-window/hooks and its third-party hooks page.
- Antigravity CLI 1.6.1: antigravity.google/docs/hooks, workspace-trust and changelog.

No hook has been run in a real tool yet. T9 to T15 do that, before phase 1 is built.

| Moment | Claude Code | Codex | Gemini CLI | Grok TUI | Agents Window | Antigravity | Status |
|---|---|---|---|---|---|---|---|
| Session starts | `SessionStart` | `SessionStart` | `SessionStart` | `SessionStart` | `sessionStart`, not awaited | `SessionStart` | **Phase 1**, running only |
| ...gives the AI context | `additionalContext` | `additionalContext` | `additionalContext` | none: `systemMessage` reaches only you | `additional_context` | `injectSteps` | **Later**: Grok TUI |
| ...only for some starts | `startup\|resume\|clear\|compact\|fork` | the same | `startup\|resume\|clear` | `new\|load` | matcher ignored | matcher ignored | **Phase 2**: asink filters on the source |
| Session ends | `SessionEnd` | `SessionEnd`, main thread | `SessionEnd`, not awaited | `SessionEnd`, 1.5 s | `sessionEnd` | none | **Later**: Antigravity |
| Prompt submitted: block it | `UserPromptSubmit` | `UserPromptSubmit` | `BeforeAgent` | `UserPromptSubmit` | `beforeSubmitPrompt` | none: `PreInvocation` with `terminate` (unverified) | **Phase 2**: Antigravity |
| ...add context | yes | yes | yes | discarded | no field | none | **Later**: Grok Build |
| Before a tool: shell | `PreToolUse` | `PreToolUse` | `BeforeTool` | `PreToolUse` | `preToolUse` | `PreToolUse` | **Phase 1** |
| Before a tool: edit | `PreToolUse` | `PreToolUse` on `apply_patch` | `BeforeTool` | `PreToolUse` | `preToolUse` | `PreToolUse` | **Phase 1**, without the path |
| ...the edited path | `file_path` | only inside the patch text | `file_path` | key undocumented | key undocumented | `Path` | **Phase 2** |
| Before a tool: MCP | `mcp__s__t` | `mcp__s__t` | `mcp_s_t` | `s__t` | `MCP:<tool>` | `call_mcp_tool` | **Phase 1**, without the server's name |
| ...the server's name | `mcp_server.name` | from the tool name | ambiguous when it has `_` | from the tool name | only in `beforeMCPExecution` | `ServerName` | **Phase 2** |
| Before a tool: read | `Read` | none: reads go through the shell | `read_file` | `read_file` | `Read` | `read_file` | **Later**: Codex |
| Before a tool: web | `WebFetch\|WebSearch` | none: hosted, no hook | `google_web_search\|web_fetch` | `web_search\|web_fetch` | `WebFetch\|WebSearch` | `search_web` | **Later**: Codex |
| Before a tool: start a subagent | `Agent` | `spawn_agent` | the agent's name | `spawn_subagent` | `Task` | `invoke_subagent` | **Phase 2** |
| After a tool: tell the AI | `additionalContext` | `additionalContext` | `additionalContext` | `additionalContext` | `additional_context` | `overwriteResult` | **Phase 1** |
| ...the tool's result | `tool_response` | `tool_response` | `tool_response.llmContent` | `toolResult` | `tool_output`, as JSON text | `result` | **Phase 2**: one shape to make |
| After a tool fails | `PostToolUseFailure` | `PostToolUse` | `AfterTool`'s `error` | `PostToolUseFailure` | `postToolUseFailure` | `PostToolUse`'s `error` | **Phase 2** |
| Subagent starts | `SubagentStart` | `SubagentStart` | none | `SubagentStart` | `subagentStart` | none | **Later**: Gemini CLI, Antigravity. Blocking a start is phase 2, above. |
| Subagent stops | `SubagentStop` | `SubagentStop` | none | `SubagentStop` | `subagentStop` | `Stop`, inferred | **Later**: Gemini CLI |
| Turn ends: keep working | `Stop` | `Stop` | `AfterAgent` | `Stop`, also at session end | `stop` | `Stop` | **Phase 1**, once in a row |
| Turn ends on an API error | `StopFailure` | none | none | `StopFailure` | `stop` with `status: "error"` | `Stop` with `ERROR` | **Later**: Codex, Gemini CLI |
| Turn interrupted | `Interrupt` | `Interrupt` | none | `StopCancelled` | `stop` with `status: "aborted"` | `Stop` with `USER_CANCELED` | **Later**: Gemini CLI |
| Before compaction | `PreCompact` | `PreCompact` | `PreCompress` | `PreCompact` | `preCompact` | none | **Later**: Antigravity |
| After compaction | `PostCompact` | `PostCompact` | none | `PostCompact` | none | none | **Later** |
| Notification | `Notification` | none | `Notification` | `Notification` | none | none | **Later** |
| Permission asked or denied | `PermissionRequest`, `PermissionDenied` | `PermissionRequest` | none | `PermissionDenied` | none | none | **Later** |
| Each model call | none | `PreModelRequest`, `PostModelRequest` | `BeforeModel`, `AfterModel` | none | `afterAgentThought` | `PreInvocation`, `PostInvocation` | **Later** |
| One tool's own events, such as `CwdChanged` or `workspaceOpen` | many | none | none | none | a few | none | **Not planned** |

**How the forms fail**, which decides how phase 1 fails closed:

| | Claude Code | Codex | Gemini CLI | Grok TUI | Agents Window | Antigravity |
|---|---|---|---|---|---|---|
| A hook crashes or times out | goes ahead | goes ahead | goes ahead | goes ahead | goes ahead | goes ahead |
| A malformed answer | goes ahead | goes ahead | goes ahead | goes ahead | **blocked**, for permission hooks | goes ahead |
| Setting to block on failure | `onFailure: "block"`, 2.1.295+ (not for `Stop`) | none in 0.160.1 (on `main` only) | none | `failClosed: true` (`PreToolUse` and prompts) | `failClosed: true` | none |
| Default timeout | 600 s | 600 s | 60 s, set in ms | **5 s**, and 600 s for `PostToolUse` and `Stop` | not documented | 30 s |
| Exit 2 before a tool | blocks | blocks, if stderr isn't empty | blocks | blocks | blocks | **a failure: goes ahead** |
| Turn-end limit | 8 in a row | not documented | not documented | 8 | `loop_limit`, 5 | 10 |

Not mapped yet, and later at the earliest: answers that rewrite a tool's input, answers that ask you instead of blocking, and hooks for one agent (only Claude Code and Grok's TUI take hooks in an agent's file).

**Keeping it current.** Five tools ship often, and the map is only as good as its last check.
- **On each asink release:** re-run T9 to T15 on the tools' current versions, re-read the six docs pages, and update the versions above and any cell that changed.
- **A row that changes status** gets a line under [Drift](#drift) until the code follows.
- **In the code:** each phase 1 cell (event names, matchers, input keys, answers) is one row of the hook table, and one test pins each row. A test checks that the README's hook table matches the code's, as for 0.16.0's limits.
- **A new shared moment,** such as Antigravity adding `SessionEnd`, moves its row from later to phase 1 or 2.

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
| Release order | 0.16.0, then hooks, then packages (owner's decision) | Hooks first | Hooks reuse 0.16.0's words and strict rule, and both change `parse_agents` | Hooks wait for 0.16.0 |
| Hook phases (Hooks) | Phase 1 is only what all six forms do one to one | Build each moment where most tools have it, with errors for the rest | Nothing in phase 1 rests on a workaround, and its strict-rule table starts empty | Edit gates can't see the path, and MCP gates can't see the server, until phase 2 |
| Where hooks are written (Hooks, D1) | `[hooks.<name>]` sections in `agents.toml` and `~/.asink/agents.toml` | `.asink/hooks.toml` | One file, and one parser with its strict rules. An older asink stops at the unknown section rather than ignoring hooks. | `agents.toml` also holds what runs code. Packages must refuse hooks from a package's file. |
| Local hooks (Hooks) | Not allowed | `[hooks]` in `agents.local.toml` | Their entries would land in committed settings files, different on each machine | A hook for your machine only goes in `~/.asink/agents.toml`, and runs in every project |
| Who keeps hook entries current (Hooks, D2) | `asink sync`, for all of asink's entries, the sync hook's included | `asink init` only | A changed hook gets its new command at the next sync, as a copy does, and `asink check` catches entries no one updated | sync now writes the tools' settings files, and puts back a sync entry you took out |
| How asink knows which tool called (Hooks) | Named in the command, from the file the entry is in | Read stdin alone; environment variables | Claude Code's and Codex's inputs share field names, so stdin alone can't always tell them apart. A terminal can leak `CURSOR_VERSION`. | One command per tool, so Grok Build sees two entries: the next row |
| Grok Build running Claude Code's entry (Hooks) | Claude Code's entry stands aside when its input marks Grok Build | Run it as Grok Build when `grok-build` isn't in `config.toml` | Each hook runs once, through Grok Build's own entries, in both forms | A Grok Build user who leaves `grok-build` out of `config.toml` gets no hooks there |
| A review that sees only `asink hook` (Hooks, D6) | A fingerprint of the hooks and `.asink/hooks/` in each command, checked again at run time | asink's own trust list in `~/.asink/` | Codex reviews and Gemini CLI warns on every change, and a changed script never runs under an old approval. No state outside the repository. | Codex asks again after every change to a hook script. A change mid-session blocks gates until the tool reloads its hooks. |
| Gates where asink's own failure goes ahead (Hooks, D3) | Allowed in Codex, Gemini CLI and Antigravity | Refuse `before-tool` hooks there | Those tools hold the gate whenever asink runs, as they hold any hook of yours whose program runs | If asink can't start there, the call goes ahead |
| How a hook's program is given (Hooks, D7) | `run`, a list: the program, then its arguments, with no shell | A string split into words; a string run by a shell | The same on every system, with nothing to quote, and no shell to differ between sh, cmd and PowerShell | No pipes or `&&` in `run`: put them in a script |
| How a script answers (Hooks) | One JSON object on stdout, or exit 2 with the reason on stderr | JSON only; exit codes only | One shape in every tool, and Claude Code hooks move over unchanged | Two ways to say the same thing |
| What asink answers (Hooks) | A block, or nothing | Pass a script's "allow" through | No hook can skip a prompt you'd otherwise see | none: each tool's own rules stay in charge |
| Turn-end repeats (Hooks, D5) | At most once in a row | Each tool's own limit | Every form gives the flag this needs, and two forms' limits aren't documented | A hook that wants several rounds gets one |
| Hooks for one agent (Hooks, D4) | Later | Phase 1, for Claude Code and Grok's TUI, an error elsewhere | Only two of six forms take hooks in an agent's file | A hook can't follow one agent yet |
| Running a script (Hooks) | Output to temporary files, under asink's own timer | Pipes | A process the script leaves behind can't keep asink waiting past the tool's timeout | Two temporary files per script run, in the system's temporary folder |
| Matchers (Hooks) | Written whole, `^(...)$`, and asink places a tool name with the same patterns | Each tool's patterns as written today | No near miss, such as `TodoWrite` for `Write`, reaches asink to be blocked as unknown | T10 to T14 must show each tool reads the anchors |
| The root at run time (Hooks) | The nearest folder above, with `.asink/`, whose fingerprint is the command's | `find_root` alone | A session that moves into a nested repository keeps its gates working | A fingerprint for each folder tried, only when the nearest doesn't match |
| Grok Build's two files (Hooks) | 0.15.0's shapes: matcher groups in `.grok`, flat entries in `.cursor`, the same command in both | Claude Code's names in `.grok` | One spelling per file. The Terminal UI runs the command once, and runs the `.grok` group for every action. | It rests on the Terminal UI's deduplication, as the sync hook already does (T9) |

## Security

**Threat model: a hostile cloned repository.** You clone it, trust the folder in a tool, and asink's hooks run on its files. It controls everything in the project: `.asink/`, the copies, the tools' settings, and symlinks. There's no `THREAT-MODEL.md` yet. This section and the security review behind 0.15.0 are its inputs.

| Boundary | What crosses it | Controls |
|---|---|---|
| B1: repo files → asink's file changes | Paths, symlinks, file names | Every read of `.asink/`, and every write and removal, goes through `_inside`. Writes are refused out of the project or into `.git`, and a symlink chain that can't be followed is refused too. A temp file opened with `x` never follows a planted symlink. File modes are kept. **Hooks:** `.asink/hooks/` is read through `_inside` too. |
| B2: repo content → tool permissions | Agent fields, rendered into copies | A closed schema, and values written as JSON strings. `YAML_UNSAFE` and `TOML_CONTROL` escape what YAML and TOML can't hold. Merge-conflict lines are refused. **0.16.0:** values come from a closed set (`can`), a pattern (`mcp`), or one-line text (`model`). No MCP definitions are ever written. |
| B3: repo content → messages to the AI and you | Names, paths, symlink targets. **Hooks:** a script's reason or context. | `_named` quotes anything that isn't plain, and `shown` escapes every unprintable character, so a file can't add lines or terminal escape codes. **Hooks:** a script's text keeps its line breaks and tabs, loses other control characters, is cut at 10,000 characters, and ends with the hook's name. |
| B4: network | PyPI's version list, and the installer | `asink upgrade` only, over HTTPS. The install itself runs through uv or pipx, from PyPI. |
| B5 (Hooks): repo hook definitions → programs run by the tools | `run` lists, and the scripts in `.asink/hooks/` | asink writes entries only into the project's own settings files, so each runs only behind that tool's own gate (below). asink never runs a hook itself: only a tool's entry, through `asink hook`, does. The fingerprint makes a reviewed entry stop working when its hooks change. `asink hook --global` reads only `~/.asink/`. |
| B6 (Hooks): a tool's input → your scripts | The tool call the AI proposes, from any project | asink passes it as JSON data, never through a shell. A global hook gets input from every project you open, hostile ones included, so a script must treat every field as text and never hand it to a shell. The README says so. |

**Each tool's gate before a project's hooks run**, and what asink's fingerprint adds (Hooks):

| Tool | A project's hooks run after | Each hook reviewed? | The fingerprint adds |
|---|---|---|---|
| Claude Code | You accept the folder's trust dialog. `claude -p` and the SDK treat every folder as trusted. | no | nothing: a changed hook runs with no new prompt, as any hook in the file would |
| Codex | You trust the project, then each hook's hash in `/hooks`. A changed hook is skipped until you trust it again. | yes | every change to a hook, or to a file in `.asink/hooks/`, is a changed hook to review |
| Gemini CLI | Folder trust, only if `security.folderTrust.enabled` is on, which it isn't by default | a one-time warning for each new name and command, after which it runs | every change warns again |
| Grok Build, Terminal UI | `/hooks-trust` or `--trust`. Headless runs wait for it too. | no | nothing |
| Grok Build, Agents Window | A trusted workspace. Its docs contradict themselves (T15). | no | nothing |
| Antigravity | The App's Restricted Mode, or the CLI's trust prompt at start | no | nothing |

**asink keeps every tool behind its own gate, and adds no gate of its own** (D6). Its entries are ordinary entries in each tool's project settings, so they wait for exactly what any hook written there waits for. A gate of asink's own wouldn't stop a hostile repository, which can write a direct entry instead.

**What a hostile repository can do with hooks:**
- Define hooks that run its code. That's the baseline: it can write the same entries directly, and they run after the same gate.
- Make a review in Codex's `/hooks` show only `asink hook codex before-tool <fingerprint>`, not the program behind it. That's a little worse than a direct entry, which shows its command. `asink check` lists what each hook runs, and the README says to read it before trusting asink's entries in a project you didn't write.

**What it can't do with hooks:**
- Run anything through `asink sync`, `check`, `init` or `watch`, which never run a hook.
- Reach your global hooks, or put a hook into them.
- Change a script after Codex's review, or Gemini CLI's warning, without the entry's command changing too.

**A hook isn't a boundary against the AI in the same session.** The AI can edit `.asink/` and the tools' settings files, unless your gates stop it, and phase 1's edit gates can't see the path. Each tool's own permission rules are the place for that.

- **Authentication and authorization:** none. asink is a local program with your permissions.
- **Secrets:** asink handles none, and never writes an `env` or `headers` value. **Hooks:** scripts inherit the tool's environment, as any hook does. asink adds nothing to it.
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
- **`asink check`:** one line per file, and exit 1 on any problem. In CI, that's the alert. **Hooks:** a line per hook, saying what it runs, and the fingerprint.
- **Hooks:** a blocked call's reason names the hook. A hook that fails where nothing can be blocked is reported like a sync problem. A run that blocks nothing leaves no trace, and asink keeps no log of hook runs: each tool's own hook log or transcript is where to look.

The gap: an error in a hook reaches only those the tool shows hook output to. A broken `agents.toml` can wait unseen until a session start, or until CI runs `asink check`.

## Risks and bottlenecks

- **First thing to break: asink's per-tool tables drift from the tools themselves.** The tables are paths, formats, hook events and matchers, reply shapes, tool names and, in 0.16.0, what each tool can enforce. Five tools ship often. Tests found tool names that changed between releases, and an Antigravity behaviour its docs contradict (its `tools` list doesn't withhold MCP).
  - **Hooks** add the most surface yet: four events, three matchers, input keys and four answer shapes, in six forms.
  - Mitigation: re-run the tool checks (now T9 to T15 too) on each asink release, and pin every table row with a test.
- **First to slow down under load:** `plan()`, which reads every file in all six copy folders on every hook run. At tens of agents that's milliseconds. It grows with the number of files in those folders, yours included.
- **Hooks: the first cost you'd notice is time on every gated tool call.** asink takes about 60 ms before your script starts, and hooks for one event run one after another.
- **Single points of failure:**
  - `agents.toml`: it's in git, and a failed sync changes nothing.
  - **0.16.0:** the limits table. One wrong "can enforce" entry would write a weaker copy into every project that upgrades.
  - **Hooks:** asink itself, for gates in Codex, Gemini CLI and Antigravity. If it can't start there (not installed, a broken install), the call goes ahead, and the tool reports a failed hook (D3). Codex's `onFailure`, on its `main` branch but not released, would close this for Codex.
  - PyPI, for `upgrade` only.
- **Hooks running at the same time.** The Terminal UI reads two hook files, and tools fire hooks in parallel.
  - Handled: each file is written whole, removals tolerate a file already gone, and a file that vanishes while being read is taken as gone.
  - Windows can't replace a file another process has open, so the replace is retried four times.
  - **Hooks:** `asink hook` writes nothing, so any number can run at once.
- **Mixed asink versions in a team.** They fail safe: an older asink errors on a field it doesn't know.
  - A 0.15.0 asink still writes a Codex copy for a `readonly` agent with no `tools` list, which 0.16.0 refuses. Both agree once the `tools` list is added.
  - **Hooks:** an asink without `asink hook` fails every hook entry with exit 2, from its argument parser. A gate then blocks every call it matches, which is safe. A turn-end entry keeps the AI working until the tool's own limit (5 to 10 turns), and in Antigravity, exit 2 lets everything through. The README's hooks section starts with the version it needs.
- **Hooks: a change mid-session blocks gates until the tool reloads its hooks.** Claude Code and the Agents Window reload on their own. The Terminal UI reloads with `r` in `/hooks`. Codex, Gemini CLI and Antigravity are checked in T11 to T14. The error says what to do.
- **Hooks: anything else that changes in `.asink/hooks/` changes the fingerprint,** such as a build output. Then gates block until a sync. Keep only scripts there.
- **Hooks on Windows.** `run` must name a program every machine on the team has: there's often no `python3`. A `.cmd` program needs care with no shell. Untested ([Open questions](#open-questions)).
- **0.16.0, Gemini CLI's underscore limit** rests on reading its code, not a run. Google refused the account the check needed.
- **0.16.0, Grok Build's cloud Agents Window view is untested.** A cloud agent could load the committed `.cursor/agents` copies. The same harness refused the same way on the two surfaces tested, so a leak is unlikely, but it isn't shown. **Hooks:** cloud agents defer `sessionStart` and MCP hooks, which phase 1 doesn't claim for that view.
- **0.16.0, Gemini CLI users moving to Antigravity** lose `can` agents. Antigravity takes none until it honours `tools` for MCP.

## Open questions

| # | Question | Who, and when | What it changes |
|---|---|---|---|
| Cloud view | In Grok Build's cloud Agents Window view, on a pushed repository: does a cloud agent load `.cursor/agents`, and does `readonly` refuse there too? | Optional, when convenient | Nothing, unless it shows a leak. Then Grok Build's limits row becomes "no limits only". The Terminal UI and the desktop app's local agent panel refuse the same way (T1, T2). |
| Naming | The README calls the `.cursor` form "the Agents Window". In the desktop app tested, the view by that name offered only GitHub and cloud repositories, and the local `.cursor` agents ran in an editor window's agent panel. | With 0.16.0's README | The README's wording |
| T4 | Does Gemini CLI really refuse an MCP server whose name has `_`, and match `mcp_github_*` exactly? | When a Google account Gemini CLI still serves is available | Whether the underscore row stays |
| T8 | Does Grok's `readonly` let through an MCP tool its server marks `readOnlyHint: true`? | Before 0.16.0, if cheap | The README's Grok sentence |
| T3b | Does Antigravity still give restricted agents MCP tools? | On each asink release | Whether Antigravity can take restricted agents |
| Q3 | Rename asink's own `tools` field, since every tool uses `tools` for a tool allowlist? | A later breaking release | The schema. Hooks use the same field. |
| D1 | MCP server definitions, if ever wanted | Not planned | They'd be only in `~/.asink/agents.toml`, only for tools that can take them, and only after confirming each tool's `${VAR}` expansion in agent files |
| R6 | A `skills` list per agent | Parked | One more list field, like `mcp`. Nothing in the schema blocks it. |
| | A `THREAT-MODEL.md` | `security-engineer`, when wanted | The Security section. Hooks add B5 and B6. |
| Hooks D1 | Where hooks are written: `[hooks.<name>]` in `agents.toml` (recommended), or `.asink/hooks.toml` | The owner, before phase 1 | The schema, and the README |
| Hooks D2 | Who keeps asink's entries current: `asink sync` (recommended), or `asink init` only | The owner, before phase 1 | Whether sync writes settings files |
| Hooks D3 | Gates in Codex, Gemini CLI and Antigravity, which let a call through when asink can't start: allow (recommended), or refuse | The owner, before phase 1 | Whether three tools take `before-tool` hooks |
| Hooks D4 | Hooks for one agent: later (recommended), or Claude Code and Grok's TUI in phase 1 | The owner, before phase 1 | The schema |
| Hooks D5 | Turn-end repeats: once in a row (recommended), or each tool's limit | The owner, before phase 1 | One rule in the runner, and whether T12 and T13 must find Codex's and Gemini CLI's limits |
| Hooks D6 | The review that sees only `asink hook`: a fingerprint in the command (recommended), or asink's own trust list | The owner, before phase 1 | The command, and whether asink keeps state in `~/.asink/` |
| Hooks D7 | `run` as a list (recommended), or a string split into words | The owner, before phase 1 | The schema |
| T9 | Does Grok Build run each hook once in both forms, and what in Claude Code's entry's input marks Grok Build? | Before phase 1 | How Claude Code's entry stands aside |
| T10 | Do Grok Build's entries match shell, edit and MCP calls, block with the reason, leave `{}` neutral under `failClosed`, and keep a `timeout` over 5 s, in both forms? | Before phase 1 | Grok Build's rows in the hook table |
| T11 | Claude Code: the four events, `onFailure`, subagents' calls, and reloading a changed entry | Before phase 1 | Claude Code's rows |
| T12 | Codex: the four events, re-review of a changed entry, exit 2 with no stderr, and subagents' calls | Before phase 1 | Codex's rows |
| T13 | Gemini CLI: the four events, subagents' calls (undocumented), timeouts in ms, and the warning on a changed command | Before phase 1, with an account Gemini CLI serves | Gemini CLI's rows. If subagents' calls skip `BeforeTool`, gates there become an error. |
| T14 | Antigravity: the four events, deny at exit 0, and whether `Stop` fires for subagents | Before phase 1 | Antigravity's rows |
| T15 | Does the Agents Window run a project's `.cursor/hooks.json` before the workspace is trusted? | Before phase 1 | The Agents Window's row in the gates table, and the README |
| Codex `onFailure` | When a Codex release documents `onFailure: "block"` for project hooks | On each asink release | Codex gates fail closed even when asink can't start |
| Packages | Can a package bring hooks? Recommended: never, or only by an explicit setting in your own `agents.toml`, with the package's scripts in the fingerprint | With the packages design | Whether code from another repository can run through asink |
| Windows | Running `run` lists on Windows: `.cmd` programs, and how each tool starts `asink hook` there | Before hooks ship, if a Windows machine is available | The README's hook section |

## Drift

- There was no earlier architecture document, so there's no drift against one.
- **This document is ahead of the code for 0.16.0 and hooks**, on purpose, and every such part is marked. Until 0.16.0 is built:
  - `FIELDS` has four keys.
  - `READONLY` still writes Antigravity's `tools: [read_file]`, and Codex gets an unrestricted copy.
  - The quick start and `STARTER` show a `readonly` reviewer.
- **Until hooks are built:** there's no `asink hook`, no `[hooks]` section, and only `init` writes settings files.
- **Checked against the code at `bf899ec`:** the copy paths, the hook files, events and matchers, the reply shapes, the `readonly` mapping, the exit codes and the messages quoted here. No other drift was found.
- **0.15.0 was released from `df419a8`, not `bf899ec`** (found on 2026-12-21, while designing hooks). The release adds 33 lines (668, against 635). None of it changes a contract above, but this document doesn't describe it yet:
  - `find_root` takes a `.git` or `.asink/` for the project only if you own it (`_yours`).
  - Paths in your home folder are shown from `~/` in every message, the system's errors included (`_from_home`, `_message`).
  - `init` refuses a settings number it would write back as `NaN` or `Infinity` (`_number`).
  - `asink sync --hook` replies to any exception, a bug in asink included, so a sync hook never fails.
  - asink needs Python 3.12.11 or later, but not 3.13.0 to 3.13.3, and every command stops with the fix on one of those.
  - The README's table of who sees a sync problem now lists the Agents Window and Antigravity reaching the AI after an edit.
