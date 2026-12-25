# asink architecture

How asink is put together, and why. This document governs the structure: change it when the structure changes, and record any gap between it and the code under [Drift](#drift).

It describes:
- asink 0.19.0, apart from what [Drift](#drift) lists. Its code is in the modules [Splitting cli.py](#splitting-clipy) and the [Components](#components) describe, split from one at `c454c64` ([#42](https://github.com/stevethetechguy/asink-cli/pull/42)). The base is 0.15.0, released on 2026-12-22 from `df419a8`. Later versions are marked where they add something. The first two were released the same day on PyPI and GitHub:
  - **0.15.1:** the Windows fix for asink's own global sync entries ([#33](https://github.com/stevethetechguy/asink-cli/pull/33), [#36](https://github.com/stevethetechguy/asink-cli/pull/36), [#37](https://github.com/stevethetechguy/asink-cli/pull/37) and [#39](https://github.com/stevethetechguy/asink-cli/pull/39)). It's tagged `v0.15.1` at `cf87f89`. [#38](https://github.com/stevethetechguy/asink-cli/pull/38), in the same tag, runs one macOS test job on a pull request, and all three on `main` and for a release.
  - **0.16.0:** the per-agent fields `can`, `mcp` and `model`, the limits check and the link check ([#35](https://github.com/stevethetechguy/asink-cli/pull/35)). It's tagged `v0.16.0` at `cc92b00`.
  - **0.17.0:** MCP servers, skills, step 1 of hooks and step 1 of permissions, each described below. On Windows, the Path guard also reads a project's links before it opens them.
  - **0.18.0:** the note when a project [switches your hooks off](#security), and limits on what a project's TOML files and skills can hold, so that none makes asink hang.
  - **0.19.0:** `asink import`, described in [Importing agents](#importing-agents). asink also reports every problem with your agents at once, refuses characters an AI reads but you can't see, and exits with 70 for a bug of its own.
- Hooks you write once for every tool, **approved on 2026-12-21. [Step 1](#a-smaller-phase-1) is built, on 2026-12-23, and the rest isn't**. On 2026-12-23 the owner asked to go ahead with them. The [split of `cli.py`](#splitting-clipy) that prepares for them was merged that day. Their parts are marked **Hooks**. This is the design's third revision, after two security reviews and tests in the real tools. The owner decided all seven of its decisions (hooks D1 to D7), each as recommended, and they're in the [Decision record](#decision-record). On 2026-12-22 the owner amended D2 and D3, and settled the form of global entries. T9 to T14 were partly answered in the real tools on 2026-12-23. What they change was approved that day too, as H1 to H5, and H1 after a security review: [What the tests changed](#what-the-tests-changed).
- Permission rules for each tool's main AI, **approved on 2026-12-23. Step 1, command rules at home, is built, on 2026-12-23, and the rest isn't**. The owner decided P1 to P9, each as recommended. It's all in one section, [Permissions](#permissions). PT1 to PT4 are answered, and PT5 to PT7 are open.
- MCP servers you define once for every tool, **approved on 2026-12-23, and built** in [#46](https://github.com/stevethetechguy/asink-cli/pull/46), with a follow-up in [#49](https://github.com/stevethetechguy/asink-cli/pull/49). The owner decided M1 to M8, each as recommended. It's all in one section, [MCP servers](#mcp-servers). MT1 and MT3 are answered, and MT4 in part. MT2, MT5, MT6 and MT7 are still open.
- What else the tools share, **approved on 2026-12-23**. Skills are built, in [#47](https://github.com/stevethetechguy/asink-cli/pull/47). It covers skills, slash commands, ignore files, project instructions, and the rules every synced thing must keep. It's all in one section, [Skills and the rest](#skills-and-the-rest). The owner decided S1 to S6, each as recommended. ST1 is answered, and ST2 to ST4 are still open.
- Importing the agents you already have, **approved and built on 2026-12-23**. The owner decided IM1 to IM9. It's all in one section, [Importing agents](#importing-agents).
- 1.0.0: agents that start agents, **decided by the coordinator under the owner's rule of 2026-12-25, and built**, and which open-source tools come after it, **decided the same way, not built**. What 1.0.0 promises is **proposed**. All of it is in [1.0.0](#100).

**Release order, decided by the owner:** 0.15.1 first, then 0.16.0, both released, then MCP servers, then skills, then hooks, then packages (sharing agents between projects, with a lock file). MCP servers (M8) and skills (S6) went ahead of hooks on 2026-12-23. Importing agents comes next, before hooks step 2 (IM7). Permissions come after hooks (P9), before or after packages. 0.17.0 releases MCP servers, skills, and step 1 of hooks and of permissions together. 0.15.1 makes asink's own global sync entries name its Python by an absolute path, as the hooks design worked out, ahead of hooks; the owner chose to release 0.15.0 as it was and fix this there. Hooks use the same form. The hooks design builds on 0.16.0's `can` words and its strict rule, which are in the code now. Packages bring no hooks in their first release.

The diagrams are in [`diagrams/`](diagrams), in PlantUML. Render them with `plantuml diagrams/*.puml`.

| Diagram | Shows |
|---|---|
| `01-context.puml` | asink, the people and tools around it, and the hostile repository it must withstand |
| `02-components.puml` | The parts of asink, by module, and what calls what |
| `03-data-model.puml` | asink's files, the agent and hook models, copies and hook entries |
| `04-sync-sequence.puml` | A sync from a tool's hook, with every error branch |
| `04-hook-sequence.puml` | **Hooks:** a hook that can block a tool call, with every error branch |
| `05-mcp-sequence.puml` | **MCP servers:** a global sync, with its error branches |
| `06-import-sequence.puml` | **Import:** what it writes and in what order, with its error branches |

## Where to start

For whoever picks this up next. As of 2026-12-23, in build order:

| # | Work | State | Read | Check first |
|---|---|---|---|---|
| 1 | Agents, 0.16.0 | Built and released | [Components](#components), [Contracts](#contracts) | The checks marked "on each asink release" in [Open questions](#open-questions) |
| 2 | The split of `cli.py` | Built, merged | [Splitting cli.py](#splitting-clipy) | None |
| 3 | MCP servers at home | Built, released in 0.17.0 ([#46](https://github.com/stevethetechguy/asink-cli/pull/46), [#49](https://github.com/stevethetechguy/asink-cli/pull/49)) | [MCP servers](#mcp-servers) | MT2, MT5, MT6, MT7, and the rest of MT4 |
| 4 | Skills | Built, released in 0.17.0 ([#47](https://github.com/stevethetechguy/asink-cli/pull/47)) | [Skills](#skills) | ST2, ST3 |
| 5 | Hooks, step 1: at home, block a shell command | Built, released in 0.17.0, macOS and Linux only | [A smaller phase 1](#a-smaller-phase-1), [Approving hooks](#approving-hooks-h1), then the rest of [Hooks](#hooks) | T17, before Windows. |
| 6 | Importing agents | Built, released in 0.19.0 | [Importing agents](#importing-agents) | Nothing more |
| 7 | Hooks, steps 2 to 4 | Approved, not started | [A smaller phase 1](#a-smaller-phase-1), then the rest of [Hooks](#hooks) | For step 4, the three points in [Approving hooks](#approving-hooks-h1) |
| 8 | Permissions, step 1: command rules at home. Then in projects. | Step 1: built, released in 0.17.0. In projects: not started. | [Permissions](#permissions) | PT6, PT7 |
| | Agents that start agents, for 1.0.0 | Built, not released | [Agents that start agents](#agents-that-start-agents) | Nothing more |
| | What 1.0.0 promises | **Proposed** | [What 1.0.0 promises](#what-100-promises) | The owner approves it |
| | Open-source tools, after 1.0.0. The docs page on open models and the Goose line go in 1.0.0. | The page and the Goose line are written. The tools aren't built: OS1, OS2 and OS5 are decided, and OS3, OS4 and OS6 proposed, except the Goose line. | [Open-source tools](#open-source-tools) | OT1 to OT4 for the tools |
| | Packages | For 1.1. Their design is on another branch. | "Packages" in [Open questions](#open-questions) | |

- **The designs:** MCP servers (#43) are merged. #45 holds the rest: skills (#44) and hooks.
- **Before adding anything new,** read [What every synced thing must keep](#what-every-synced-thing-must-keep).
- **Decisions are the owner's.** The settled ones are in the [Decision record](#decision-record), and the unsettled ones in [Open questions](#open-questions).
- **Test with throwaway folders.** Don't run a tool signed out or with an empty home folder: it may open a sign-in page.

## Overview

asink keeps AI coding agents in one file, `.asink/agents.toml`. It writes a copy of each agent into the folder and format that each coding tool reads: Claude Code, Codex, Gemini CLI, Grok Build (its Terminal UI and its Agents Window) and Antigravity. A hook in each tool runs `asink sync` when a session starts and after the AI edits a file, so the copies follow the source. You commit the copies, so a fresh clone works with no asink installed.

asink is a small Python program, run once per command, with no background process. Everything it does follows one shape:
1. Read asink's files.
2. Work out every change, and check all of them.
3. Make the changes, or make none and say why.

**0.16.0** adds three optional fields per agent:
- `can`: what the agent may do beyond reading (`edit`, `shell`, `web`).
- `mcp`: MCP servers, by name.
- `model`: a model for each tool.

It also adds one rule: if a tool can't enforce a limit an agent sets, the sync stops with an error. asink never writes a copy that looks restricted but isn't.

**Hooks** let you write a hook once, as a `[hooks.<name>]` section, and have it run in every tool:
- `asink sync` adds an entry to each tool's hook settings that runs `asink hook <tool> <event>`.
- When the tool fires it, asink reads the tool's input, gives your script the same JSON in every tool, and turns the script's answer into the tool's own.
- Phase 1 covers the moments all six forms share one to one:
  - A session starts.
  - Before a shell command, an edit or an MCP call. A hook can block it.
  - After one. A hook can tell the AI something.
  - A turn ends. A hook can keep the AI working.
- asink never approves a call, and fails closed for as long as it runs, to a deadline that ends before the tool's timeout.
- The [Hook map](#hook-map) places every other moment in phase 2 (a workaround is needed) or later (some tool can't do it at all).

## Requirements and assumptions

| Dimension | Pinned |
|---|---|
| Functional | **F1** Read `.asink/agents.toml` (and, in a project, `.asink/agents.local.toml`). Reject anything outside the schema, with a message that names the file and the section. **F2** For each agent, write a copy for each tool in `.asink/config.toml`, or in the agent's `tools`, in that tool's format. **F3** Remove copies asink wrote that are no longer wanted. Never overwrite or remove a file asink didn't write, or a copy edited by hand. **F4** Add and remove asink's sync hooks in each tool's settings, keeping everything else in them. **F5** Do the same with `--global`, for `~/.asink/` and the tools' folders in your home folder. **F6** `asink check` exits 1 when anything is wrong or out of date, for CI. **F7** `asink watch` and `asink upgrade`. **F8 (0.16.0)** `can`, `mcp` and `model`, each becoming a setting the tool enforces, never an instruction. **F9 (Hooks)** Hooks written once run in every tool in `config.toml`, with one input and one answer for your script. A crash, a timeout or a bad answer blocks, wherever asink is running, and asink always answers before the tool's timeout. A hook a tool can't honour is an error, never dropped. The sync hook never installs a hook. |
| Actors | You. The AI in each tool, which gets asink's errors through the hooks. The five coding tools. CI. A hostile cloned repository. PyPI, plus uv or pipx (`upgrade` only). **Hooks:** your hook scripts, which asink runs with your permissions. Three more attackers: a hostile later commit in a project you trust, the AI against your own guard hooks, and a package author. |
| Scale | ASSUMED: up to about 50 agents per file, and one project per run. A sync runs at every session start and after every AI edit, in every project with asink's hooks. **Hooks:** ASSUMED up to about 20 hooks per file. A hook before a tool runs on every tool call it matches. |
| Latency | ASSUMED: a hook sync stays well under 100 ms. questionary is imported only for `init`'s checkboxes. **Hooks:** ASSUMED asink adds at most 100 ms before your script starts. `asink --version` takes 68 ms (median of 15 runs, 0.15.0, Python 3.14, on the owner's Mac), and its imports without `urllib.request` take 48 ms against 23 ms for Python alone. So the budget holds if `asink hook` imports no `urllib` or questionary and reads only `agents.toml` and `.asink/hooks/`. |
| Durability | The source is `agents.toml`, in git. The copies are derived from it and committed. A failed sync writes nothing. Each file is written whole (a temp file, then a replace). Nothing of yours is ever lost: asink changes only its own copies, its hook entries, its `.gitignore` lines and `config.toml`. **Hooks:** and its `.gitattributes` line. **Hooks:** `asink hook` writes no file in the project or your home folder. |
| Constraints | Python 3.12.11+, not 3.13.0 to 3.13.3 (see [Drift](#drift)). Standard library plus questionary (CONTRIBUTING.md). Four modules, with imports in one direction only. macOS, Linux and Windows. No network access except `asink upgrade`. Small: 668 non-blank, non-comment lines in 0.15.0 (`df419a8`), 995 in 0.15.1 (`cf87f89`), and 1,268 with 0.16.0 (`cc92b00`). Hooks phase 1 was estimated to add about 270 more: see [Open questions](#open-questions) on the module's size. The README makes no line-count claim. |

## Style

**Chosen: a small command-line program of four modules, started by the tools' own hooks.** A pure planning step, `plan()`, works out every change and checks all of them before `_apply()` makes any.

**Runner-up: a background watcher.** It would be `asink watch`, always on, as a login item or a service. It lost for three reasons:
- It needs installing and supervising on three operating systems.
- It runs when no tool asked for anything.
- It can't reach the AI, which is what makes a broken `agents.toml` fixable mid-session.

The hooks already fire at the right moments, and `asink watch` stays for editing outside any tool.

Also considered: a plugin or extension per tool. That's five codebases in five plugin systems, for what is one file transformation.

**Hooks keep the same shape.** Each tool starts `asink hook` for an event. It runs your scripts, answers, and exits.
- **Runner-up: an asink process that stays running,** which the tools' entries would reach in a few milliseconds instead of about 60. It lost for two reasons. It's a background process to install and supervise, and asink has none. And an entry that can't reach it fails open in two tools, and a third on Windows, which makes one more way for a gate to fail.
- **Also considered: your script's command written straight into each tool's settings,** with no asink at run time. It's the fastest. But your script would then face six input formats and six answer formats, and translating them is the reason this feature exists.

## Components

The code is in `src/asink/`. Each module imports only from those above it in this table:

| Module | Components |
|---|---|
| `paths.py` | Root finder, Path guard, Writer, Message guards |
| `source.py` | Source reader, Grant table, Limits table, and what tells asink's copies from yours |
| `hooks.py` | Hook table, Hook fingerprint, Approval, Program resolver, Hook runner, and Hook reply. It reads the `[hooks]` sections too. |
| `entries.py` | Global entry command, the Hook installer's settings code, Hook entries, and the note when a project switches your hooks off |
| `cli.py` | The rest: Command line, Planner, Renderers, Ownership check, Hook installer, Reporter, Watcher, Upgrader, Stand-in check, Limits check, Link check |

Three more: `mcp.py` for [MCP servers](#mcp-servers), below `entries.py`, `skills.py` for [Skills](#skills), below `source.py`, and `importer.py` for [Importing agents](#importing-agents), below `skills.py`. `permissions.py`, for [Permissions](#permissions), comes after `mcp.py`.

In `02-components.puml`, the 0.15.1 parts are green, the 0.16.0 parts grey, and the hooks parts blue.

| Component | Responsibility (one sentence) | Interface | Depends on | Data it owns | Failure mode |
|---|---|---|---|---|---|
| Command line | Runs one command and turns any error into a message, or into JSON in hook mode. | `main(argv) -> exit code` | every component below | none | `asink: <message>` on stderr and exit 1. For a bug in asink, its traceback and exit 70. On Windows, output in a pipe or a file is UTF-8, unless `PYTHONIOENCODING` is set. In hook mode, JSON on stdout and exit 0, for any error. **Hooks:** `asink hook` turns any error, `KeyboardInterrupt` and the Python version check included (it catches `BaseException`), and its own deadline, into the event's failure answer (see [Hooks](#hooks)). An argument it doesn't know gives exit 2 with the reason on stderr. |
| Root finder | Decides which folder is the project, and where each tool reads there. | `find_root`, `is_home`, `_at`, `HOME_PATHS` | none | The tables of tools, their folders and their hook files: `TOOLS`, `HOOK_FILES` | None. With no `.git` or `.asink/` above it, below your home folder, the folder you're in is taken as the project. |
| Source reader | Reads asink's TOML files from inside the project, and rejects anything outside the schema. It refuses a file over 1 MiB, and a key or `[header]` of more than 50 parts, before `tomllib` reads it. `load_toml` does that for all of asink's TOML, so nothing else calls `tomllib`. It also refuses characters you can't see in an agent's text (`HIDDEN`), and the skills' checks use the same rule. | `read_agents`, `load_agents`, `load_config`, `parse_agents`, `check_tools`, `_read_source`, `load_toml` | Path guard, `tomllib` | `FIELDS`, `NAME`. **Hooks:** `HOOK_FIELDS`, the event and action words. | A `ValueError` naming the file and section, with every problem in an agents file. Nothing is written. **Hooks:** a hook run reads only the `[hooks]` sections, so a mistake in an agent never blocks a tool call. |
| Renderers | Turn an agent into one format's copy text. | `render_markdown(fmt, agent)`, `render_codex(agent)`, `_string`, `_header`, `_fingerprinted` | 0.16.0: the grant table. | none | None at run time. Values are validated first, then written as JSON strings, which YAML and TOML both read back exactly. |
| Planner | Works out every change (copies, removals, `.gitignore`, `init`'s files) and checks all of them before any is made. | `plan(root, tools, files) -> {path: text or None}` | Source reader, Renderers, Ownership check, Path guard. 0.15.1: the stand-in check. 0.16.0: the limits check and the link check. **Hooks:** Hook entries. | none | A `ValueError`: not asink's file, edited by hand, or a symlink out of the project. 0.16.0 adds: a tool can't enforce a limit, or a link leads a tool to a copy it shouldn't read. |
| Ownership check | Tells asink's copies from your files, and a hand edit from asink's own text. | `generated(text)`, `edited_by_hand(text)`, `_header_in` | `hashlib` | `HEADER`, the fingerprint | A copy whose header was removed counts as yours, so asink refuses to overwrite it. That's safe, and the message says so. |
| Path guard | Resolves where a path really is, and refuses one that a symlink takes out of the project or into `.git`. | `_inside(root, rel) -> Path`, `_real`. 0.15.1: `_link_target`. 0.17.0: `_check_way(root, rel)`, and `_check_ways(root)` in `cli.py`. | `os.path.realpath`. 0.15.1: `os.readlink`, on Windows | none | A `ValueError` before any change. A loop, or a chain of symlinks the system can't follow, is refused rather than guessed at. **0.15.1:** a link to a file that doesn't exist yet is followed too. On Windows, `realpath` can get such a link wrong, so asink follows it one step at a time, each from where it really is, until no link is left, and checks and writes only that place. On macOS and Linux, `realpath` does it. **0.17.0:** on Windows, in a project, `_check_way` first follows the path one name at a time, looking only at the links themselves, and gives a `ValueError` for one that leads to a network or device path, before anything opens it. `_check_ways` does this for every path in `PROJECT_PATHS` as a command starts, so a new project path must be added there. Your home folder isn't checked. |
| Writer | Makes the planned changes: removals first, then each file written whole. | `_apply`, `_write`, `_remove` | Path guard | none | An `OSError` partway through (a full disk, a permission). Each file is whole, but not every file may be changed. The next sync converges. |
| Hook installer | Saves `config.toml`, and adds or removes asink's hook entries in each tool's settings, keeping the rest. | `init(root, tools)`, `ask_tools`, `_without_asink` | Planner, Writer, questionary. 0.15.1: Global entry command. | `HOOK_COMMAND` | Invalid JSON in a settings file is a `ValueError` before any file changes. **0.15.1:** `_hook_files` works out the entries, for `init` and `check --global` alike, and `_hook_rewrites` finds the global ones that are out of date, and the files it can't rewrite, which don't stop the others. **Hooks (D2):** the settings code moves into Hook entries, inside `plan()`, so `init` saves `config.toml` and the starter, then plans. `init` also adds the `.gitattributes` line for `.asink/hooks/`, beside its `.gitignore` lines. |
| Hook reply | Turns a sync error into the JSON each tool's hook protocol shows the AI and you. | `hook_reply(event, error) -> str` | none | each tool's reply shape | Never fails the hook: exit 0. **Hooks:** it also reports a hook that failed where nothing can be blocked, and hooks with no entry yet. |
| Reporter | Lists each of asink's files and the state of the copies, for `asink check`. | `report(root) -> (lines, ok)`, `check(root)` | Source reader, Planner | none | `ok` is false, so the exit code is 1. **Hooks:** it also lists each hook and what it runs (as JSON), a `note` where a gate fails open, and the fingerprint. It walks the project, except `.git`, for a planted `asink.*`. |
| Watcher | Syncs whenever the agents files' contents change, until Ctrl+C. | `watch(root)` | Planner, Writer | none | Prints the error, and retries on the next save. **Hooks:** it watches `.asink/hooks/` too, and never adds an entry. |
| Upgrader | Asks PyPI for asink's versions and reinstalls through uv or pipx. On Windows, prints the command that does. | `upgrade(version)`, `_release` | `urllib`, `subprocess` | `PYPI` | An error, and nothing changes. It's the only network access. **Hooks:** `urllib.request` is imported only here, which saves about 11 ms on every hook run (measured). |
| Message guards | Keep a name or path from a file from adding lines, escape codes, or words that pass for asink's own. | `_named(value)`, `shown(text, root)` | none | none | None. |
| Global entry command (0.15.1) | Works out the command of a global sync entry, for the shells that may run it, and checks that its Python will do. | `_hook_command(root, setting, event)`, `_shell_word`, `_check_python()`, `_check_hook_commands(root, tools)` | `subprocess`, `GROK_SHELL` | `HOOK_SHELLS`: the shells that may run each settings file's hooks on Windows | A `ValueError` before `init --global` changes any file. `sync --global` rewrites the entries it can, and reports the rest. **Hooks:** it writes global hook entries too. |
| Stand-in check (0.15.1) | Stops at a program named asink in the project's folder, `.asink/` or `.agents/`. | `_no_stand_ins(root)`, first in `plan()`, and in `report()` | `PATHEXT`, on Windows | `STAND_INS` | It only detects one. Where cmd.exe runs the program in asink's place, asink never starts. |
| Grant table (0.16.0) | Holds each format's tool names for reading, for each word, and its MCP pattern. | `GRANTS`, for `claude` and `gemini`, written by `_limits(tool, agent)`. Grok's copies get `readonly: true`. | none | The tables in [Contracts](#0160-the-new-fields) | A tool renames one of its tools: the copy turns stricter, and the agent quietly loses that tool. |
| Limits table and check (0.16.0) | Stops the sync before any write when a tool can't enforce an agent's limits. | `_check_limits(agents, tools)`, in `plan()` before rendering | `Agent`, `config.toml` | `LIMITS`: what each tool can't enforce. `ASKS`: what an agent's limits can ask, and how an error says it. | A wrong "can enforce" entry would write a weaker copy everywhere. A test for each tool guards against it, and two more check that the table in [docs/agents.md](docs/agents.md) and the `readonly` row in the README match. |
| Link check (0.16.0) | Stops the sync before any write when a tool would read a copy it shouldn't, through a symlink or left behind by one. | `_check_links(root, wanted)`, `_check_reach(root, tools, limited, stale, agents)`, in `plan()` | Path guard, Ownership check, the tools' folders of agents | `MOST_ENTRIES`, 10,000 | A `ValueError` that names the paths, and the link if there's one ([The new fields](#0160-the-new-fields)). Past 10,000 files and folders under one tool's folder it can't check them all, and stops if another tool's copy with limits could be there. |
| Hook table (Hooks) | Holds, for each tool's settings file, its event names, its matcher for each action, where its input keeps each field, its answer of each kind, its extra entry fields, and its maximum timeout. | Constants | none | The tables in [Hooks](#hooks) | A tool renames a field or a tool: a gate can't tell the action, so it blocks. An after-tool context is lost, and reported as a failure. One test per row. |
| Hook fingerprint (Hooks) | Checks `.asink/hooks/` against its limits and refusals, then fingerprints its raw bytes with the hooks, so any change needs a new approval. | `hook_fingerprint(root, hooks) -> str` | Path guard, `hashlib` | The noise list | A symlink, compiled Python, an odd name or an oversized folder is a `ValueError`: the sync stops, and a hook run blocks. |
| Approval (Hooks) | Shows what changed, asks you in a terminal, and records the hashes and program paths you approved. | `asink approve [--global]` | Hook fingerprint, Program resolver, Message guards | One private record for each folder, in a state folder outside `~/.asink/` | A missing or bad record blocks every gate, and says why. No terminal, or an AI tool's mark, is a refusal. |
| Program resolver (Hooks) | Finds a hook's program through PATH's absolute entries only, never the current folder. One inside the project you're in, or the active virtual environment (`VIRTUAL_ENV`), is an error, unless `run` has its full path. | `find_program(name, root) -> Path` | `os` | none | Not found is a `ValueError`, so the call is blocked. |
| Hook entries (Hooks) | Works out asink's entries in each tool's settings: the sync hook's, and one for each event and action your hooks use there, keeping everything else. In hook mode and `watch`, it only updates and removes. | `_settings(root, tools, hooks, adding) -> {path: text}`, called by `plan()` | Hook table, Hook fingerprint, Path guard | `HOOK_FILES`, the hook table | Invalid JSON in a settings file, a timeout over a tool's maximum, or an interpreter path a command can't hold is a `ValueError` before any file changes. |
| Hook runner (Hooks) | Runs `asink hook`: reads the tool's input, compares the whole set of hooks with the approved record, runs the scripts that match to a deadline, and answers once in the tool's format. | `run_hooks(tool, event, is_global) -> exit code`, printing the answer | Source reader, Hook fingerprint, Approval, Hook table, `subprocess`, `threading` | none | Any error, and the deadline, become the event's failure answer, a block before a tool. Not caught: asink unable to start. Then Claude Code, Codex with `onFailure`, Grok Build, and Gemini CLI on macOS and Linux block. Antigravity, and Gemini CLI on Windows, let the call through. |

## Data model

See `03-data-model.puml`.

**asink's files:**

| File | Holds | Committed |
|---|---|---|
| `.asink/agents.toml` | `[agents.<name>]` sections, and nothing else. **Hooks:** `[hooks.<name>]` sections too. | yes |
| `.asink/agents.local.toml` | The same, for your machine only. Copies get `.local` in their names. Project only. **Hooks:** no hooks, since their entries go in committed settings files. | no: asink adds `.gitignore` lines |
| `.asink/config.toml` | `tools = [...]`, at least one | yes |
| `.asink/hooks/` (Hooks) | The scripts your hooks run. asink fingerprints every file in it, and refuses symlinks and compiled Python there. At most 16 MiB and 1,000 files and folders. | yes, with a `.gitattributes` line (`.asink/hooks/** -text`) so every checkout has the same bytes |
| `~/.asink/agents.toml`, `~/.asink/config.toml`, `~/.asink/hooks/` | The same, for every project (`--global`) | n/a |

**An agent** (`Agent`, a frozen dataclass):

| Field | Type | Rules |
|---|---|---|
| name | the section name | `[a-z0-9][a-z0-9-]*`, and not a Windows device name such as `con` or `com1`. Unique across `agents.toml` and `agents.local.toml`. |
| `description` | text | required, not blank |
| `readonly` | `true` or `false` | optional. The older way to write a read-only agent, and still read as before. The docs teach only `can`. |
| `tools` | list of tool names | optional. Empty means every tool in `config.toml`. A tool that isn't in `config.toml` is skipped. |
| `instructions` | text | required. Line endings become `\n`, whitespace at line ends is dropped, and blank lines at the end are dropped. |
| `can` (0.16.0) | list of `read`, `edit`, `shell`, `web`, `agents` (1.0.0) | optional. `["read"]` means the same as `[]`, and a message repeats the one you wrote. Not with `readonly`. |
| `mcp` (0.16.0) | list of server names | optional. Names are letters, digits, hyphens and single underscores between them. Needs `readonly` or `can`. |
| `model` (0.16.0) | table of tool to model name | optional. One line, no control characters, and no space at either end. Antigravity's value is `inherit`, `flash` or `pro`. |

**A hook** (Hooks, `Hook`, a frozen dataclass):

| Field | Type | Rules |
|---|---|---|
| name | the section name | As an agent's name. Unique among hooks. |
| `event` | text | required: `session-start`, `before-tool`, `after-tool` or `turn-end` |
| `actions` | list of `shell`, `edit`, `mcp` | required for `before-tool` and `after-tool`, and an error for the other events. 0.16.0's words, plus `mcp`. `read` and `web` come later ([Hook map](#hook-map)). |
| `run` | list of text | required: the program, then its arguments. Run without a shell, in the folder that holds `.asink/`. |
| `timeout` | whole seconds | optional, 1 to 590. Default 30. |
| `tools` | list of tool names | optional, as for agents |

**Copies:** at most one per format the agent goes to, so at most six per agent. Paths are in [Contracts](#copies). A copy path is unique ignoring case, because macOS and Windows see `Reviewer.md` and `reviewer.md` as one file.

**Hook entries (Hooks):** at most one per event per settings file, for the hooks that go to that file's tool. See [Hooks](#hooks).

**Consistency:**
- The copies are a pure function of the agents files, `config.toml`, and whether the root is your home folder.
- **Hooks:** the hook entries are a pure function of the hooks, the files in `.asink/hooks/`, `config.toml`, whether the root is your home folder, and, for global entries, the path of asink's interpreter. A hook run only reads.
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
| `asink init [--global] [--tools a,b]` | Saves the tools (checkboxes in a terminal; otherwise `--tools`, or the current `config.toml`, or all five on a first run), adds the hooks, writes a starter `agents.toml` if there's none, then syncs. In your home folder it needs `--global`, or it stops before it asks or writes anything. | one line per change, then that asink is set up, and what to do next: import the agents it found, or add the first. **0.15.1:** with `--global`, it first checks asink's Python ([Sync hooks](#sync-hooks)). | 0, or 1 |
| `asink sync [--global]` | Writes and removes copies. **0.15.1:** with `--global`, it then rewrites asink's sync entries that are out of date, where they are, and never adds or removes one. If it can't rewrite one file's, it updates the others, reports it, and exits 1. **Hooks (D2):** and adds, updates and removes asink's entries in each tool's settings. | `wrote`, `updated` or `removed <path>`, one line each. With nothing to change, `Already in sync: 1 agent.`, or `No agents yet.` and how to add one. And a `note: ...` line if the project you're in [switches your hooks off](#security). | 0, or 1 |
| `asink sync [--global] --hook <event>` | The same, run by a tool's hook. **0.15.1:** it never rewrites an entry. **Hooks:** in a project, it updates and removes entries, but never adds one (F8). With `--global`, it never changes one (D2). | nothing, or the reply below | 0, even on an error. Only Ctrl+C (130), or no event's name after `--hook` (2), which asink never writes, give another. |
| `asink approve [--global]` (Hooks) | Shows the hooks that changed, asks, and records your approval. Always for your home folder, with or without `--global`. Only in a terminal ([Approving hooks](#approving-hooks-h1)) | what changed, and a question | 0, or 1 if you refuse or it can't ask |
| `asink hook [--global] <tool> <event>` (Hooks) | Run by a tool's hook entry: runs the hooks that match | the tool's answer, as JSON | 0, or 2 to block where the tool reads exit 2 reliably: not Antigravity, nor Codex on Windows (D3) |
| `asink check [--global]` | Reports without changing anything. **0.15.1:** with `--global`, also the settings files whose sync entries `init --global` would change, and why. | `ok     ...` and `error  ...` lines. **Hooks:** and `note   ...` lines, which don't change the exit code, one of them if the project you're in [switches your hooks off](#security). | 0, or 1 if anything is wrong |
| `asink import [--global]` | Puts the agents in the tools' folders that aren't asink's in `agents.toml`, after you choose, and replaces the originals, which it saves first ([Importing agents](#importing-agents)). Only in a terminal. | what it left out, the checkboxes, then one line per change | 0, or 1 on an error, or if there's something to import and it can't ask. 130 for Ctrl+C. |
| `asink watch [--global]` | Syncs on every change to the agents files | timestamped lines | runs until Ctrl+C (130) |
| `asink upgrade [VERSION]` | Reinstalls through uv or pipx. On Windows, changes nothing and gives the command to run, since neither can replace asink's Python while it runs. | the command it runs | 0, or 1. On Windows, 1 unless it's already installed, so a script doesn't go on as if it were upgraded. |
| `asink`, `asink help`, `-h`, `-V` | Help, or the version | | `asink` alone: 2. Otherwise 0. |

**Exit 70 is a bug in asink:** an exception it didn't expect, shown with its traceback. Exit 1 is for what you can fix. 70 is `EX_SOFTWARE` in `sysexits.h`, and no coding tool gives it a meaning. None sees it anyway: `sync --hook` exits 0 on any error, and `asink hook` only 0 or 2. An error from the system, such as a full disk, is exit 1. If asink's own code can't load, Python exits 1.

**Before `asink init`, or in the wrong folder,** every command that needs asink's files, but `asink approve`, stops with one error, `asink isn't set up in ~/shop. Run asink init here, or go to the project where you did.` `_check_set_up` looks for `agents.toml` and `config.toml`. If only one is missing, or a link or permissions hide them, the error says so. `asink approve` goes on without them, since a hook blocks every shell command once `~/.asink/` is gone, until you approve that there are none.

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

**`readonly = true`:**

| Format | Written |
|---|---|
| Claude Code | `tools: Read, Grep, Glob` |
| Gemini CLI | `tools:` with `read_file`, `read_many_files`, `list_directory`, `glob`, `grep_search` |
| Grok Build (both copies) | `readonly: true` |
| Antigravity, Codex | Nothing: from 0.16.0, it's an error. Before, Antigravity's copy had `tools:` with `read_file`, and still reached every MCP server, and Codex's had no limits. |

### Sync hooks

`asink init` adds an entry to each tool's settings. Each entry runs `asink sync --hook <event>`, or `asink sync --global --hook <event>` at home:

| Settings file | Events (matcher) |
|---|---|
| `.claude/settings.json` | `SessionStart`; `PostToolUse` (`Write\|Edit`) |
| `.codex/hooks.json` | `SessionStart`; `PostToolUse` (`apply_patch\|Edit\|Write`) |
| `.gemini/settings.json` | `SessionStart`; `AfterTool` (`write_file\|replace`) |
| `.grok/hooks/asink.json`, `.cursor/hooks.json` | `sessionStart`; `postToolUse` (`Write\|Edit`). The Terminal UI reads both files, and runs a hook found in both only once. |
| `.agents/hooks.json` | Group `asink`: `SessionStart`; `PostToolUse` (`write_file\|edit_file`). Each runs `--hook antigravity`. |

**The reply.** On success the hook prints nothing, with one exception in 0.15.1 (below). On an error, it prints one JSON object and exits 0, so the tool is never blocked:
- **Most tools:** `{"systemMessage": "asink: <error>", "hookSpecificOutput": {"hookEventName": "<event>", "additionalContext": "asink couldn't update the agent copies: <error>"}}`. For Grok Build's events, it adds `"additional_context"` with the same text.
- **Antigravity, after an edit:** `{"overwriteResult": "<the tool's output>\n\n<message>"}`.
- **Antigravity, otherwise:** `{"injectSteps": [{"systemMessage": {"systemMessage": "<message>"}}]}`.

`init` takes out only hook entries whose command is exactly one it adds, and keeps the rest of each file, including its indentation. **Hooks (D2):** `asink sync`, run by hand, keeps these entries too, so it puts back a sync entry that's missing and takes out one for a tool no longer in `config.toml`. In hook mode it only updates and removes, and with `--global` it changes no entry.

**0.15.1: global sync entries (F1).** They become `<python> -I -m asink sync --global --hook <event>`, with the absolute path of asink's interpreter, so no tool looks `asink` up from the project's folder. Project entries are unchanged.
- **The flag (decided on 2026-12-22, built in [#39](https://github.com/stevethetechguy/asink-cli/pull/39)).** `-I` ignores `PYTHONPATH` and `PYTHONHOME`, and keeps the current folder and the user site-packages off the module path.
  - It replaces the `-E -P` that #33 first merged, before any release. Those left the user site-packages on, and `PYTHONUSERBASE`, which `-E` doesn't cover, chooses where they are.
  - So an asink installed with `pip install --user` isn't supported for global hooks. `init`, `sync` and `check` with `--global` say so, and tell you to use uv or pipx, which install into a virtualenv.
  - Entries already written with `-E -P` still count as asink's, and are rewritten like any other that's out of date.
  - `-I` doesn't cover `PYTHONEXECUTABLE`, `__PYVENV_LAUNCHER__` or `OPENSSL_CONF`, which can still make asink's Python run other code, on every system: see [Python's environment](#pythons-environment).
- **The path** is quoted for the shells that run each settings file's hooks:
  - macOS and Linux: `sh` quoting.
  - Windows, Antigravity (cmd.exe): with `\`, in double quotes where needed.
  - Windows, Codex (PowerShell, or cmd.exe only where it finds no PowerShell): with `\`. No quoting reads the same in both, so a path that needs quotes goes through cmd.exe, itself named by its full path: `C:\Windows\System32\cmd.exe /d /c "<python>" -I -m asink ...`. A path with a symbol, such as `&`, `%`, `$` or `(`, is an error before any hook changes, never asink by name.
  - Windows, the rest (PowerShell or Git Bash): with `/`. No quoting reads the same in both, so if the path needs quotes, the entry runs `asink sync --global` by name, as before. Neither shell looks in the current folder.
  - Windows with `GROK_SHELL` set to `cmd`: Grok Build's Terminal UI runs its hooks, and those in `~/.claude/settings.json` and `~/.cursor/hooks.json`, through cmd.exe. The path has `/` with `GROK_SHELL` or without, which all three shells run. One that needs quotes is an error if `GROK_SHELL` is `cmd` as `init` runs, since Grok Build can't pass quotes to cmd.exe.
- **Checks first.** `init --global`, and `sync --global` before it rewrites an entry, stop if asink runs from anywhere in uv's cache (as with `uvx` or `uv run --with`), from pipx's (as with `pipx run`), or on a Python inside the project you're in, or if `<python> -I -m asink --version` doesn't print this version. If a tool's shells can't take the path, `init --global` changes nothing, and its error gives the `--tools` to go on with. `sync --global` updates the other tools' entries, then reports that one.
- **Upgrading.** Entries an earlier asink wrote stay until you run `asink sync --global` or `asink init --global`. A hook never rewrites them, since in a session the asink that runs could be a project's own. Until then, a global hook says so at session start, or points you to `asink check --global` if none of them can be updated, in `systemMessage`, which reaches you and not the AI. Antigravity and the Agents Window have no such field there, so only `asink check --global` tells you.
- **What counts as asink's.** `init` also recognises global entries an earlier asink wrote, by name or with another Python. It updates asink's entry where it is, and keeps fields you added to it, such as a `timeout`: asink owns only the command and the matcher.

### Hooks

Approved on 2026-12-21, with D1 to D7 decided as recommended. **Only [step 1](#a-smaller-phase-1) is built:** at home, `before-tool`, `shell`, and one answer, block. What this section says of other events and actions, and of projects, isn't. This is revision 3. Revision 2 came after a security review, whose findings are cited here as F1 to F9. The review and the design's working notes aren't in this repository. Revision 3 came after tests in the real tools, and a second review: [What the tests changed](#what-the-tests-changed) and [Approving hooks](#approving-hooks-h1), approved on 2026-12-23 as H1 to H5.

**Example:**

```toml
[hooks.no-force-push]
event = "before-tool"
actions = ["shell"]
run = ["python3", "-I", "-B", ".asink/hooks/no_force_push.py"]
timeout = 5

[hooks.tests-pass]
event = "turn-end"
run = ["python3", "-I", "-B", ".asink/hooks/tests_pass.py"]
timeout = 300
tools = ["claude-code", "codex"]
```

`-B` keeps Python from writing `__pycache__` beside the scripts, which asink refuses (see the fingerprint, below).

**Events (phase 1):**

| `event` | When | Your script can answer |
|---|---|---|
| `session-start` | A session starts, or resumes, in each tool's own sense | nothing: it runs, and only a failure is reported |
| `before-tool` | Before a shell command, an edit, or an MCP call, as `actions` says | block the call, with a reason for the AI |
| `after-tool` | After one | context: text for the AI |
| `turn-end` | The AI finishes its reply | block the stop: keep working, with the reason as the AI's next instruction |

**What your script gets on stdin,** the same in every tool, from a temporary file:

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

- `action` is there for `before-tool` and `after-tool`.
- `command` is there when the action is `shell`, always as a non-empty string. If the tool's input has no such string, asink fails before the script runs.
- `continued` is there for `turn-end`. It's always `false` in phase 1, since a turn already continued runs no turn-end hooks (D5), and it lets phase 2 lift that limit.
- `cwd` is the folder the tool names in its input, never asink's own working folder: see [Where `cwd` comes from](#where-cwd-comes-from). It's left out if the tool names none.
- Every value may be text the AI chose. A script must never hand one to a shell.
- Phase 2 adds fields, such as an edit's paths. A change that breaks a script raises `version`.

#### Where `cwd` comes from

Approved by the owner on 2026-12-23, and built for step 1's four tools. It changes the contract approved on 2026-12-21, which took `cwd` from asink's own working folder.

**The problem.** Antigravity 1.6.1 ran a global hook in `~/.gemini/config`, not in the project (tested on 2026-12-23). So a guard that reads `cwd` would see the wrong folder there. Antigravity's docs say the same: the `cwd` in its input is "not the hook process's working directory".

**The fix.** `cwd` is the folder the tool names in its input. asink never uses its own working folder for it:

| Tool | `cwd` is |
|---|---|
| Claude Code, Codex, Gemini CLI | `cwd` |
| Grok Build | `cwd`. If that's missing or empty, `workspaceRoot`, or `workspace_roots` when it lists exactly one folder. |
| Antigravity | `cwd`, from App 2.38 and CLI 1.5.22. If that's missing or empty, `workspacePaths` when it lists exactly one folder. |

- In Grok Build's `.cursor` form, a shell call's `cwd` is the folder the call names, by its user guide, not always the session's.
- If none of these is an absolute path, asink leaves `cwd` out. The script still runs, and [docs/hooks.md](docs/hooks.md) says a hook that needs `cwd` must block without it.
- It's text from the tool. asink passes it on, and never reads files or picks hooks by it.
- asink never finds a project's hooks by the input's `cwd` (F4), since the input could name another project. Where it starts from in each tool is under [What the tests changed](#what-the-tests-changed). Antigravity runs a **project's** entry in `.agents/` (T14, tested), so the search upwards still finds the project.
- **Runner-up: keep asink's own folder, and leave `cwd` out for Antigravity.** It's less to maintain, but a guard would lose the folder in one tool that does give it.
- **Cost:** one more row per tool in the hook table, to test on each release. The tests of 2026-12-23 confirmed these fields, except in Gemini CLI and the Agents Window: see [What the tests changed](#what-the-tests-changed).

**How your script runs:**
- **Without a shell,** with exactly `run`'s items as its arguments. Nothing from the tool's input goes into an argument or an environment variable; it goes only on stdin.
- **In the folder that holds `.asink/`:** the project's root, or your home folder for a global hook. A relative path in `run` is from there, and must stay inside it.
- **The program, `run`'s first item:**
  - An absolute path is used as it is.
  - A path with a `/` is from that folder.
  - A bare name is looked up when you approve the hook, not at run time (H1), in PATH's **absolute** entries only, with `PATHEXT` on Windows. Empty entries, `.`, relative entries such as `node_modules/.bin`, and the current folder are never searched (F1). That's not `shutil.which`, which searches the current folder first on Windows.
  - The absolute path found is recorded, and is what's started. If it's gone, that's a failure.
- **Its environment** is the tool's, plus `PYTHONDONTWRITEBYTECODE=1`.
- **In its own process group,** with stdin, stdout and stderr through temporary files. At its timeout, or asink's deadline, asink stops the whole group, or the whole process tree on Windows. It does the same, and blocks, if the tool stops asink with SIGTERM, SIGHUP or SIGINT, since the group isn't the tool's.

**How your script answers:**
- **Nothing to say:** exit 0, with nothing on stdout, or `{}`. [docs/hooks.md](docs/hooks.md) says to print `{}` only as its last step.
- **`{"block": "<reason>"}`:** before a tool, the call is blocked, and the reason goes to the AI, and to you where the tool shows it. At turn end, the AI keeps working, with the reason as its next instruction.
- **`{"context": "<text>"}`:** after a tool, text for the AI.
- **Exit 2, with the reason on a non-empty stderr,** means the same as `block` (before a tool, at turn end) or `context` (after a tool), as in Claude Code's own hooks.
- **Anything else is a failure (F7):**
  - another exit code;
  - stdout that isn't exactly one JSON object, with only whitespace around it (so no byte-order mark, no second object, no array);
  - an unknown key, or a key the event can't take (such as `context` at session start);
  - a `block` or `context` that isn't a non-empty string, such as `null`, `false`, `0`, `[]` or `""`;
  - exit 2 with an empty stderr;
  - more than 1 MiB of output;
  - no answer within `timeout`.

**More than one hook for an event:** they run one at a time, in the file's order.
- Before a tool, the first block wins, and the hooks after it don't run.
- After a tool, every hook runs, and their contexts are joined, each after its hook's name.
- At turn end, the first block wins. **A turn that a turn-end hook already continued runs no turn-end hooks (D5).** So a hook keeps the AI working at most once in a row.

**Failures.** asink fails closed for as long as it runs, and it runs to a deadline:

| What fails | `before-tool` | `after-tool`, `session-start` | `turn-end` |
|---|---|---|---|
| Your script: a crash, an exit code other than 0 or 2, no answer within `timeout`, or an answer that breaks the contract | Blocked, with a reason that names the hook and what went wrong | The AI and you are told, as the sync hook tells them a problem | The AI stops, and the AI and you are told |
| asink at run time: `agents.toml` isn't valid TOML; a `[hooks]` section is invalid; the hooks aren't the approved ones, or there's no record; `.asink/hooks/` is over its limits or holds what asink refuses; the tool's input can't be read, or lacks a key the action needs; a tool name asink can't place; a program not found; an argument asink doesn't know; a bug in asink; or asink's deadline | The same | The same | The same |
| asink can't start, or the tool stops it at the entry's timeout | See the next table | The tool reports a failed hook | The AI stops |

What each tool does with a gate when asink can't run (D3), as the security review corrected it:

| Tool | asink can't start (not installed, interpreter gone) | asink crashes before its catch-all, or is killed |
|---|---|---|
| Claude Code | blocked (`onFailure: "block"`) | blocked |
| Grok Build, both forms | blocked (`failClosed: true`) | blocked |
| Gemini CLI, macOS and Linux | blocked: the shell's exit 127 or 126, with text, reads as a deny (read in its source; T13) | goes ahead |
| Gemini CLI, Windows | goes ahead: PowerShell reports a missing command as exit 1 | goes ahead |
| Codex | blocked with `onFailure: "block"` (tested on 0.180.0; 0.173.0 works too). 0.170.0 ignores it: goes ahead, with a failed-hook notice. | the same |
| Antigravity | goes ahead, silently | goes ahead |

**The deadline, and the other bounds (F5).** One instant command, `truncate -s 4G .asink/hooks/pad`, once made asink hash for about 12 seconds, past the tool's timeout, which opens three tools. So:
- **A timer covers asink's whole run.**
  - It allows 3 seconds for asink's own work, and adds the timeouts of the scripts it runs.
  - When it fires, asink stops the running script, prints the event's failure answer, and exits.
  - Each entry's `timeout` is always 600 seconds (H1), and the hooks for one event and action may add up to 590. So asink answers at least 7 seconds before the tool would stop it, unless Python alone takes longer than that to start.
- **One writer.** The main path and the timer answer through one function, under a lock. Only one answer is ever printed, since two objects read as malformed, which fails open in three tools.
- **Limits, checked before reading:**
  - an agents file over 1 MiB, in every command;
  - `.asink/hooks/` over 16 MiB, or over 1,000 files and folders, checked with `stat`;
  - the tool's input over 16 MiB. asink still reads it to the end, so the tool never sees a broken pipe;
  - a script's output over 1 MiB.

  Each of these is a failure.
- **One catch-all, over `BaseException`.** Every exception, `KeyboardInterrupt` included, and the Python version check, become the event's failure answer.
- **A short start.** `asink hook` reads `agents.toml` and `.asink/hooks/` only, and imports neither questionary nor `urllib`. A hook's `tools` says whether it runs for the tool in the command, so `config.toml` isn't needed.
- **Only exits 0 and 2, and never an empty reason.** Without `onFailure`, Codex lets a call through on exit 2 with nothing on stderr (tested). On Windows, asink blocks in Codex with exit 0 and a JSON deny instead (D3). An argument asink doesn't know gives exit 2 with the reason on stderr.

**asink never approves a call.** "Nothing to say" leaves each tool's own permission rules and prompts in charge. asink never writes Claude Code's `permissionDecision: "allow"`, Grok Build's `permission: "allow"` or Antigravity's `auto_approve`, which would skip a prompt you'd otherwise see.

**The entries asink writes.** One for each event the tool's hooks use, and for each action where the event has them, beside the sync entries:

| Settings file | `session-start` | `before-tool` | `after-tool` | `turn-end` | A `before-tool` entry also has |
|---|---|---|---|---|---|
| `.claude/settings.json` | `SessionStart` | `PreToolUse` | `PostToolUse` | `Stop` | `"onFailure": "block"` |
| `.codex/hooks.json` | `SessionStart` | `PreToolUse` | `PostToolUse` | `Stop` | `"onFailure": "block"` (H2). Its docs don't describe it yet. `"statusMessage": "asink: your hooks"`, which `/hooks` shows. It never changes, or Codex would skip every user's entry until a new review. |
| `.gemini/settings.json` | `SessionStart` | `BeforeTool` | `AfterTool` | `AfterAgent` | nothing: Gemini CLI has no such setting |
| `.grok/hooks/asink.json` | `sessionStart` | `preToolUse` | `postToolUse` | `stop` | `"failClosed": true` |
| `.cursor/hooks.json` | `sessionStart` | `preToolUse` | `postToolUse` | `stop` | `"failClosed": true` |
| `.agents/hooks.json`, group `asink` | `SessionStart` | `PreToolUse` | `PostToolUse` | `Stop` | nothing: Antigravity has no such setting. `SessionStart` and `Stop` are flat lists of commands, and the other two are matcher groups (tested). |

- **A project's command** (step 4) is `asink hook <tool> <event>`.
  - It's committed, so it can't name a path on your machine.
  - On Windows, Antigravity runs hooks through cmd.exe, which looks in the current folder first, so a planted `asink.cmd` could run instead (F1). So do Codex where it finds no PowerShell, and Grok Build's Terminal UI when `GROK_SHELL` is `cmd`. PowerShell doesn't look there. `asink check` and `asink sync` report such a file, and [docs/files.md](docs/files.md) says to set `NoDefaultCurrentDirectoryInExePath=1`.
- **A global command** is `<python> -I -m asink hook --global <tool> <event>`. It has the form of 0.15.1's global sync entries (decided on 2026-12-22), described in full under [Sync hooks](#sync-hooks).
  - `<python>` is the absolute path of the interpreter asink is installed with.
  - No tool looks asink up, so nothing in a project's folder can stand in for it. The exception is the by-name entry, below.
  - `-I` makes that Python ignore `PYTHONPATH`, `PYTHONHOME`, the user site-packages and the current folder, so a project's environment, such as Gemini CLI's `.env`, can't use those to take it over. Three other variables still can, once a tool applies them: see [Python's environment](#pythons-environment).
  - The path is written for each tool's shells, spaces included. A path no command can hold for a tool is an error, with the fix: install asink elsewhere.
  - **By name:** on Windows, where the path needs quotes, the entries only PowerShell or Git Bash run (Claude Code, Gemini CLI, Grok Build) are `asink hook --global ...`. Neither shell looks in the current folder. But that asink is found on PATH, and starts without `-I`, so a `PYTHONPATH` in the tool's environment reaches it.
- **`<tool>`** is the tool the file belongs to. **`<event>`** is asink's name for the event. Outside the paths of Python and cmd.exe, and the switches that start them, every character is in `[a-z0-9 -]`, so no shell any tool uses can read anything into it.
- **Both Grok Build files say `grok-build`.** So the Terminal UI, which reads both, runs the entry once, as it does the sync entry.
- **Each Grok Build file keeps 0.15.0's shape.** `.grok/hooks/asink.json` holds matcher groups, each with a `hooks` list, under Cursor's camelCase names. The Terminal UI maps those to its own events and tests the matcher against its own tool names. `.cursor/hooks.json` holds Cursor's flat entries, for the Agents Window. The Terminal UI runs a flat `preToolUse` entry only before its shell tool, and skips any flat entry when another hook runs the same command, so there the `.grok` entry runs, once.
- **`timeout`** is always 600 seconds, so that changing a hook's own timeout doesn't change the entry (H1). It's in seconds everywhere except Gemini CLI, which takes milliseconds.
- **Each tool's maximum timeout** is in the hook table. No tool documents one, so it's 600 seconds for every tool (600,000 ms for Gemini CLI). Claude Code and Codex both waited 605 seconds and still blocked (tested), so neither stops a hook at 600. In Grok Build and Antigravity, a hook that took 590 seconds under a 600-second entry blocked (tested). Gemini CLI isn't measured. An entry over its tool's maximum is a strict-rule error. A tool that silently capped the timeout would stop asink early, and three tools let the call through then.

**Who adds entries (F8).**
- `asink sync` and `asink init`, when you run them, add, update and remove asink's entries.
- In a project, `asink sync --hook`, which the tools run, and `asink watch` only update or remove entries that are already there.
- **Global entries change only when you run `asink sync --global` or `asink init --global` (D2, amended on 2026-12-22).** A running hook never rewrites them, and nor does `asink watch --global`, since the asink that runs in a session could be a project's own. After you change a global hook, its gates block until you run `asink approve` (H1).
- A hook with no entry yet is reported, as `asink: 2 hooks aren't installed in Claude Code yet. Run asink sync to install them.`
- So trusting a folder whose only hook is asink's sync hook never gives it a way to install code.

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
- **A name in no pattern, or one that isn't a string, before a tool, is a failure,** so the call is blocked. The anchors make that a sign of a renamed tool, never a near miss.
- **A hook for one action never sees another's calls.** Each action has its own entry (H1), and asink runs only the hooks whose actions include the call's.

**Reading each tool's input:**

| | Tool name | Shell command | Turn already continued | Also |
|---|---|---|---|---|
| Claude Code, Codex, Gemini CLI | `tool_name` | `tool_input.command` | `stop_hook_active` | |
| Grok Build | `tool_name` or `toolName` | `tool_input.command` or `toolInput.command` | `stopHookActive` or `stop_hook_active`, or `loop_count` above 0 | The Terminal UI's `Stop` fires once more as a session ends: turn-end hooks run only when `reason` is missing or `end_turn`. |
| Antigravity | `toolCall.name` | `toolCall.args.CommandLine` | `continuationActive` | `result`, to keep the tool's output in an after-tool answer. A `Stop` whose `rootConversationId` differs from `conversationId` is a subagent's, and runs no turn-end hook (tested). The same goes for `SessionStart`. |

Each key is read at its exact place, with the type it must have. A shell action whose command is missing, or isn't a non-empty string, is a failure.

**Writing each tool's answer:**

| | Nothing to say | Block before a tool | Context after a tool | Keep working at turn end |
|---|---|---|---|---|
| Claude Code; Codex on macOS and Linux | `{}` | Exit 2, the reason on stderr, and `hookSpecificOutput.permissionDecision: "deny"` with the reason on stdout | `hookSpecificOutput.additionalContext` | `{"decision": "block", "reason": "..."}` |
| Codex on Windows (D3, amended on 2026-12-22) | `{}` | Exit 0, and `hookSpecificOutput.permissionDecision: "deny"` with the reason on stdout. PowerShell can turn exit 2 into 1, which lets the call through. T12 confirms it. | the same | the same |
| Gemini CLI | `{}` | Exit 2, the reason on stderr, and `{"decision": "deny", "reason": "..."}` | `hookSpecificOutput.additionalContext`. Never exit 2, which hides the tool's result. | `{"decision": "deny", "reason": "..."}`, which retries the turn |
| Grok Build | `{}` | Exit 2, the reason on stderr, and both `permission: "deny"` with `agent_message` and `user_message`, and Claude Code's form | `additional_context`, and Claude Code's form, as the sync reply does | `{"decision": "block", "reason": "...", "followup_message": "..."}` |
| Antigravity | `{}` | Exit 0 and `{"decision": "deny", "reason": "..."}`. Exit 2 is a failure there, which lets the call through. | `overwriteResult`: the tool's output, then the context, as the sync reply does | `{"decision": "continue", "reason": "..."}` |

**Grok Build runs each hook once.** It runs `.claude/settings.json`'s hooks as well as its own.
- **The Terminal UI** runs a command found in several files once, so `.grok/hooks/asink.json` and `.cursor/hooks.json` don't double up.
- **The Agents Window** runs every matching hook from every source.
- **So Claude Code's entry stands aside in Grok Build (F6).** It's the one place asink decides by itself to run no hooks, so the rule is narrow, and leans toward running:
  - It stands aside only on a **top-level** `cursor_version` whose value is a string (the Agents Window), or a **top-level** camelCase `hookEventName` whose value is a string (the Terminal UI). Both are Grok-only.
  - A mark inside `tool_input`, which is the AI's text, or a mark of another type, doesn't count.
  - `workspace_roots` and `workspaceRoot` aren't marks, since Claude Code could add keys like them.
  - When it stands aside, it answers `{}` and runs nothing; Grok Build's own entries run the hooks. Otherwise it runs them, since in Grok Build a double run is a nuisance, while in Claude Code a skipped gate is a hole.
- **Environment variables aren't used.** An integrated terminal can pass `CURSOR_VERSION` to Claude Code, which would then skip its own hooks.
- **T9** checks the marks in Grok Build, and **T11** checks on each Claude Code release that it sends neither. Without `grok-build` in `config.toml`, asink's hooks don't run in Grok Build at all, as no copies are written for it.

**The fingerprint (D6, moved by H1 from the command to the approved record)** is `h` followed by all 64 hex digits of a SHA-256. It's taken over one canonical JSON object (sorted keys, no whitespace) holding:
- every hook in the file, in order, with its defaults filled in;
- every file in `.asink/hooks/`, as `[path, sha256 of its raw bytes]`, sorted by path.

What the review changed (F2, F3, F9):
- **Raw bytes.** Line endings aren't changed: a shell script that behaves differently under CRLF must get a different fingerprint. `asink init` and `asink sync` add `.asink/hooks/** -text` to `.gitattributes`, under an asink header, so every checkout has the committed bytes.
- **Every file, dot-files included.** Only exact noise is left out: `.DS_Store`, `Thumbs.db`, and names ending `.swp` or `~`.
- **Refused:**
  - symlinks;
  - `__pycache__` folders and `.pyc` files, which Python can load in place of a script;
  - anything but regular files and folders;
  - names outside printable ASCII, or with a backslash.
- **256 bits,** since an attacker who writes both versions needs only a collision. The `h` keeps any shell from reading the value as a number.

`asink hook` works it out before it runs anything, and blocks if it isn't the approved one. **What it covers, and no more:** a changed hook, or a changed file in `.asink/hooks/`, never runs under an old approval. Whatever a script loads from elsewhere, and the programs and environment it runs with, aren't covered:
- `npm run` scripts and `node_modules`;
- `uv run` and `pyproject.toml`;
- PATH;
- `PYTHONPATH` and `NODE_OPTIONS`.

[docs/hooks.md](docs/hooks.md) says to keep a hook's code in `.asink/hooks/`, importing only the standard library or files there.

**Which folder's hooks run (F4, changed by H1).** `--global` always uses your home folder, which is all step 1 needs. In a project, asink starts from the folder in [this table](#what-the-tests-changed), and takes the nearest one with `.asink/`. A hostile clone inside your project can't borrow its trust: its folder has no approval on your machine, so its hooks block.

**Taking entries out.** asink recognises its hook entries by their whole command shape, project or global, as above. It takes out only those and its own sync commands, and keeps everything else.

**`asink check`** adds a line for each hook, a `note` line for where each gate fails open, and whether the hooks are approved. It names the last Codex version tested, and warns if an entry's position changed:

```console
$ asink check
ok     .asink/agents.toml: 2 agents, 2 hooks
ok     .asink/config.toml: claude-code, codex, grok-build
ok     hook no-force-push: before-tool (shell) runs ["python3", "-I", "-B", ".asink/hooks/no_force_push.py"]
note   Codex before 0.173.0 may let a command through if asink can't run. The last version tested is 0.180.0. ...
ok     hook tests-pass: turn-end runs ["python3", "-I", "-B", ".asink/hooks/tests_pass.py"], in claude-code and codex
ok     The 2 hooks and 3 files in .asink/hooks/ are the ones you approved
ok     The copies, and asink's entries in each tool's settings, are up to date.
```

- `run` is printed as a JSON list, so `["python3 x.py"]` and `["python3", "x.py"]` can't look alike.
- A `note` line doesn't change the exit code.
- `check` doesn't look programs up on your PATH, so it gives the same answer on every machine.
- It walks the whole project, except `.git`, for a planted `asink.*`.

**Errors** (each after `<file>: [hooks.x]: `):
- `unknown field 'command'. The fields are event, actions, run, timeout, tools.`
- `event must be session-start, before-tool, after-tool or turn-end`
- `before-tool needs actions, such as actions = ["shell"]`, and `session-start has no actions`
- `actions has "read". A hook can watch shell, edit and mcp.`
- `run must be a list: the program, then its arguments, such as ["python3", "-I", "-B", ".asink/hooks/check.py"]`
- `timeout must be a whole number of seconds, from 1 to 590`. 590 leaves asink's 10 seconds within a tool's 600.
- In `.asink/agents.local.toml`: `hooks can't be local, since the settings their entries go in are committed. Put a hook for your machine only in ~/.asink/agents.toml.`
- The unknown-section message becomes `Agents go in [agents.<name>] sections, and hooks in [hooks.<name>].`

**Errors about the whole set,** from `asink sync` and `asink check`:
- `run names .asink/hooks/check.py, which isn't there`
- `the before-tool hooks for Antigravity add up to 640 seconds with asink's 10, over the 600 Antigravity allows. Lower their timeouts, or leave Antigravity out with tools = [...].`
- `.asink/hooks/lib is a symlink`
- `.asink/hooks/__pycache__ holds compiled Python, which can run in place of a script. Delete it, and run Python hooks with -B.`
- `.asink/hooks/ is over 16 MiB or 1,000 files and folders`
- `.asink/hooks/<name> has a name asink can't fingerprint the same way on every machine`
- `asink.cmd is in the project. On Windows, a tool can run it in place of asink. Delete it.` This applies to `asink` with `.exe`, `.com`, `.bat`, `.cmd` or `.ps1`, and to a file at the root named like a hook's program, such as `python3.bat`. `asink check` looks through the whole project except `.git`. `asink sync`, which runs after every edit, looks at the root and `.asink/` only. 0.15.1 already has a first form of this check, with other folders and extensions: see [Drift](#drift).
- With `--global`, 0.15.1's errors for a Python the entries can't use, or a path a tool's shells can't take ([Sync hooks](#sync-hooks)).

**The strict rule for hooks.** A hook going to a tool that can't honour it is an error that names the tool and suggests a `tools` list without it, as in 0.16.0. In phase 1 the only case is a tool's maximum timeout. Phase 2 and later bring more, such as a `read` hook for Codex.

#### What the tests changed

**Approved on 2026-12-23, with H1 to H5 decided as recommended. Built as far as step 1 goes.** T9 to T14 were run that day, as far as one Mac allows: Claude Code 2.1.357, Codex 0.180.0, Grok Build's Terminal UI 2.0.25 and Antigravity CLI 1.6.3, all headless, with hooks in a project. Gemini CLI was only read in its source, and the Agents Window wasn't run. The facts below are now in the tables of this section. The decisions are [H1 to H5](#decisions-h1-to-h5).

**What held:** the four events, the matchers, the blocks with their reasons, "nothing to say", the after-tool context, and one extra turn at most, in all four. A subagent's calls are gated too.

**What didn't:**

| Finding | What the design does |
|---|---|
| **Codex can fail closed.** With `"onFailure": "block"`, all five kinds of failure blocked the call. Without it, all five let it through. | Writes it, always with that exact value (H2) |
| **An `onFailure` value Codex doesn't know drops every hook in the file,** asink's sync hook included. A field it doesn't know is ignored. | Never writes another value |
| **A changed entry in Codex is skipped until you review it.** `codex exec` says nothing. Trust goes with an entry's place in the file and its exact text: command, timeout, matcher, `onFailure`, `statusMessage`. | A command that stays the same, and asink's own approval: [Approving hooks](#approving-hooks-h1). |
| **Text sent to a shell that's already running fires no hook in Codex.** Its docs say so too. | States it, and prints a `note`. There's no real fix: Codex ignores your own setting to turn those shells off, and only an organisation's managed settings can (D). |
| **The folder a hook runs in, and the `cwd` in its input, differ by tool.** | See the table below |
| **Antigravity fires `SessionStart` for each subagent,** as it does `Stop`. | Runs neither for a subagent: when `conversationId` isn't `rootConversationId` |
| **A turn can end twice.** In Claude Code and Antigravity, the event fires while a background subagent still works, and again when it finishes. | Runs the hook each time. The docs must say, once these are built, that a turn-end hook must be safe to run twice. |
| **A failed hook in Antigravity goes ahead,** and only its log says so. It has no setting to block. | As approved in D3: a `note` in `check` |

**Which project, and which `cwd`:**

| Tool | asink looks for the project from | The script's `cwd` is |
|---|---|---|
| Claude Code | `CLAUDE_PROJECT_DIR`, which Claude Code sets. It stayed the project's root after a `cd` (T). If it's missing, the hook's own folder. | The input's `cwd`: the session's current folder, which follows `cd` (T) |
| Codex | The hook's own folder: always the session's (T) | The input's `cwd`: the call's folder, which the AI can choose (T) |
| Gemini CLI | The hook's own folder (S) | The input's `cwd`, the same folder (S) |
| Grok Build, Terminal UI | The hook's own folder: the project's root (T) | The input's `cwd`: the project's root, **even after a `cd` that lasted** (T) |
| Grok Build, `.cursor` entries | The hook's own folder. Not tested in the Agents Window. | `workspace_roots`, when it lists one folder. `cwd` was empty on tool events and missing at turn end (T, in the Terminal UI). |
| Antigravity | The hook's own folder: `<project>/.agents` (T) | The input's `cwd`: the project (T) |

- **From there, asink takes the nearest folder with `.asink/`,** at or above it, that you own, below your home folder. It never uses the input's `cwd` for this, since the AI can choose it in Codex.
- **`cwd` is information only, as approved.** It isn't always where the command will run, so a guard shouldn't rest on it. A script that needs the project uses its own working folder, which is the one that holds `.asink/`.

#### Approving hooks (H1)

**Approved by the owner on 2026-12-23, subject to a security review. The review agreed, with the changes below, which are part of the design.** It replaces D6's fingerprint in each command, and F4's way of finding a project.

**Why.** A hook that changed must not run under an old approval. D6 put the fingerprint in each command for that. But Codex skips a changed entry until you review it, so every edit to a hook opened its gate there. And Claude Code and Grok Build review nothing.

**How it works.** The command stays the same. asink keeps a hash of the hooks you approved, outside the repository. When a tool runs `asink hook`, asink compares the hooks as they are now with that hash, and blocks if they differ.

| | A changed hook | Codex's gate after an edit |
|---|---|---|
| D6: a fingerprint in each command | Reviewed in Codex, a warning in Gemini CLI, nothing elsewhere | Open until you review it |
| **H1: a steady command, and a record of what you approved** | Not run by asink, in any tool, until you approve it | Closed |
| Also considered: the hash in a file in the repository | Runs at once, since a commit can change both | Closed |

**What it doesn't cover:**
- **A hook that doesn't run through asink.** Anyone who can change a tool's settings can add one there.
- **What a script loads from elsewhere:** other imports, `node_modules`, `PYTHONPATH`.
- **The contents of the program itself,** such as `python3`. Its path is recorded, not its bytes.
- **An AI that can act as you.** The rules for `asink approve` make it harder, but a hook isn't a boundary against the AI.

**1. A missing hook blocks.**
- asink first compares the whole set, every hook and every file in `.asink/hooks/`, with the record. Only then does it choose which hooks apply.
- "No hook matches" lets a call through only when the set is approved.
- No `agents.toml`, no `.asink/` folder or no record means block. So deleting a hook doesn't remove its gate.
- One test for each kind of deletion and each kind of edit.

**2. The environment doesn't choose the record.**
- On macOS and Linux, asink takes your home folder from the system's account database. If `Path.home()` says otherwise, it blocks.
- Windows needs an equivalent that doesn't read `USERPROFILE`. Which one isn't settled (T17).

**3. Approving is a command of its own: `asink approve [--global]`.**
- `sync` never approves. It needs a terminal, for input and for output, and has no option to skip that.
- It refuses when it sees an environment variable that a known AI tool sets. Such a mark only ever causes a refusal, never an approval.
- It shows each `run` as a JSON list, the program's absolute path, and the files that changed, all escaped. It records the hash of exactly the bytes it showed.
- **Without a terminal, `sync` never approves or removes a gate.** It says so, and exits 1.
- The message the AI gets on a block says to ask you to run it, and not to run it itself.

**4. The record.**
- One small file for each folder, with the latest approval only. It holds hashes, not copies of your scripts, and a format version.
- It's private to you, and written whole.
- It lives in a state folder of yours **outside `~/.asink/`**, since people sync that folder between machines with their dotfiles. An approval must not travel with it.

**5. The program is settled when you approve.**
- asink finds the absolute path of `run`'s first item then, shows it, and records it. At run time it uses that path, and blocks if it's gone. It doesn't look at PATH again.
- A script inside the root but outside `.asink/hooks/` is refused. Any other script outside gets a `note`, since asink can't tell when it changes.

**6. A bad record blocks, and says why:** missing, unreadable, a link, owned by someone else, or in a format asink doesn't know.
- `asink approve` works without reading the old record.
- In a terminal, `asink sync --global` can take asink's entries out even when the record is damaged.
- [docs/hooks.md](docs/hooks.md) says how to take them out by hand.

**7. Codex ties its own trust to the file, the event and the entry's position.** So moving asink's entry can switch it off, even with the same command.
- asink adds entries at the end and keeps their order. `sync` and `check` warn when an entry's position changed.
- Each action has an entry of its own, so watching `edit` later leaves the `shell` entry alone.
- The timeout in an entry is always 600 seconds, and asink keeps its own shorter deadline.
- Codex still reviews each entry once, when it's new, and skips it until then. `sync` and `check` say to open `/hooks` in Codex until you tell `asink approve` that you reviewed it.

**8. Before hooks in a project (step 4),** three things must be settled:
- **The gap between checking a script and running it.** Either asink runs a private copy it has checked, or it's shown that the AI's sandbox can't write there.
- **CI,** where nobody can approve.
- **Claude Code's project folder.** `CLAUDE_PROJECT_DIR`, in the table above, is an environment variable, and rule 2 says the environment mustn't choose the record.

#### A smaller phase 1

Everything approved for phase 1 is still wanted. This is the order, smallest first:

| Step | What | Why there |
|---|---|---|
| **1** | **In your home folder, `before-tool`, for `shell`, and one answer: block** | It covers a common need, such as stopping `git push --force`, in every project. A cloned repository can't add a hook to it, and there's no project to find. A hook catches mistakes, such as an AI running `git push --force`. It isn't a security boundary. A project's own settings can switch your hooks off in Claude Code, Codex and Antigravity, and the tool may not tell you. The AI can also get around a hook. In a project you don't trust, use the tool's own permissions and sandbox. |
| 2 | `edit` and `mcp` | Only more rows in the table |
| 3 | `after-tool`, `turn-end`, `session-start` | Three more kinds of answer, and the rules for subagents and turns that end twice |
| 4 | Hooks in a project | Needs the table of folders above, the three points in [Approving hooks](#approving-hooks-h1), and a planted `asink` on Windows ruled out |

**Step 1 needs:** the `[hooks]` section at home, the runner with its deadline, the fingerprint, `asink approve` with its record and program lookup, and one entry per tool. That's about 300 lines (an estimate). It goes to Claude Code, Codex, Grok Build and Antigravity. Gemini CLI waits for one real run (H4).

#### Decisions H1 to H5

Decided by the owner on 2026-12-23, each as recommended. H1 was approved subject to a security review, which agreed with changes. H2 has conditions from the same review.

| # | Decision | Options | Chosen |
|---|---|---|---|
| H1 | How does asink notice that a hook changed? | (a) A steady command. asink keeps a hash of what you approved, and blocks a changed hook until you approve it. (b) As approved in D6: the fingerprint in each command. | **(a).** With (b), every edit to a hook switches it off in Codex until you review it. Cost: you approve each change once on each machine. It also replaces F4's way of finding a project, which reads the fingerprint in the command, with the table of folders above. |
| H2 | Do we use Codex's `onFailure` now? | (a) Yes. (b) Wait until its docs describe it, as D3 said. | **(a).** It worked in every test. It works in 0.173.0, and 0.170.0 ignores it. Cost: Codex could change it without notice. |
| H3 | Where do hooks start? | (a) Your home folder first, projects later. (b) Projects first. (c) Both at once. | **(a).** It's smaller and safer, and most guards belong there. Cost: a team can't share a hook yet. A hook catches mistakes, such as an AI running `git push --force`. It isn't a security boundary. A project's own settings can switch your hooks off in Claude Code, Codex and Antigravity, and the tool may not tell you. The AI can also get around a hook. In a project you don't trust, use the tool's own permissions and sandbox. |
| H4 | What about tools we couldn't test? | (a) Gemini CLI is an error until a real run. Grok Build goes ahead, with a `note` for the Agents Window until it's tested. (b) Write them all, with a `note`. | **(a).** A guard that may not work is worse than none. Cost: a hook needs a `tools` list if you use Gemini CLI. |
| H5 | What's in the first release of hooks? | (a) Step 1 only. (b) Steps 1 to 3. (c) All of phase 1. | **(a).** You get a working guard soon, and learn from it. Cost: more releases. |

**Conditions on H2:**
- asink writes `"onFailure": "block"` on `before-tool` entries only. A test pins that.
- `check` names the last Codex version tested, and [docs/hooks.md](docs/hooks.md) states the risk. Both are updated after a test on each Codex release.

**Settled while building step 1:**
- **`hooks.py` reads the `[hooks.<name>]` sections,** as `mcp.py` does its own.
- **A problem with a hook stops the entries but not the agents' copies,** as for MCP servers. `sync --global` exits 1 for as long as the hooks aren't approved.
- **The record** is `~/.local/state/asink/home-hooks.json`. asink refuses it if any folder on the way there is a link, since a dotfiles tool can link a whole folder. A file beside it, `codex-place.json`, has the entry you said you reviewed in Codex, as a hash, and its place. Only `approve` writes either one. `approve` asks, once the entry is there and isn't the one in that file, and `sync` and `check` print a `note` until you say yes. Nothing else ends it, since only Codex knows what you reviewed.
- **An entry is all asink's.** `sync` takes out a field you added, since one such as `async` would open the gate.
- **`run`'s files.** An argument that names a file in your home folder outside `.asink/hooks/` is refused, whether or not it's a script. So is a first item that's a script given by its path. One found by name on PATH gets a `note`.
- **Grok Build's `toolInputTruncated`** blocks when it's true, since a script would see only part of the command. So do its two forms of input when they disagree.
- **In Antigravity's file, the entry has a group of its own,** apart from the sync hooks' group `asink`. Its name is `asink-` and 128 random bits, kept only in that file. `sync` finds the group by the entry's command, and keeps the name it has. asink never prints it: say "asink's hook group".
- **Versions.** `sync --global` and `check --global`, run by hand, run `codex --version` and `claude --version` if a hook goes there, and warn below 0.173.0 and 2.1.295. They don't refuse, and say nothing if they can't tell. An entry's own `sync` never does this.
- **Not on Windows.** A `[hooks]` section there is an error, until T17.
- **`__version__` is looked up only when asked for,** since that takes longer than the rest of asink's start.
- **Time:** asink adds about 29 ms to a script's own, of which Python's start is 14 (medians of 30 runs, on one Mac).

**Checked in the real tools on 2026-12-23, before step 1's release:**
- **T16:** an entry in the home file, with a 600-second timeout, blocks in Claude Code 2.1.357, Codex 0.180.0, after a review in `/hooks`, Grok Build 2.0.25 and Antigravity 1.6.3, there in a group of its own.
- **Timeouts:** a hook that took 590 seconds under that entry still blocked in Grok Build and Antigravity.
- **Codex:** `onFailure` works in Codex 0.173.0. 0.170.0 ignores it. An entry reviewed on an older Codex can need a new review after an upgrade.

### Errors

Every error is a `ValueError` or an `OSError`, printed as one line: `asink: <where>: <what's wrong>. <the fix>.` Any name or path from a file goes through `_named`, and every printed line goes through `shown`.

The problems in an agents file, and in the skills, are raised together as one `Problems`, a `ValueError`. `sync`, `check`, `init` and `watch` print a line for each, in order. Its limits keep a hostile project from flooding you or the AI:
- **At most 20,** then a line that there are more. In an agents file, asink stops looking there, so it isn't slow either.
- **At most 2,000 characters each.**
- **A sync hook passes on the first 3.**
- **One problem for each skill,** the first in it.
- **Bad TOML is one problem,** since Python's reader stops at it.
- **Limits a tool can't enforce** are checked once the files themselves are fine.

| Kind | Example |
|---|---|
| Schema | `.asink/agents.toml: [agents.reviewer]: unknown field 'desciption'. Did you mean description?` A typo of a required field is one problem, not two. |
| TOML | `.asink/agents.toml: line 2 isn't valid TOML. Check its quotes and brackets. Invalid value (at line 2, column 15)` |
| Not set up | `asink isn't set up in ~/shop. Run asink init here, or go to the project where you did.` |
| Config | `no .asink/config.toml in <root>. Run asink init to choose your tools.` |
| Ownership | `.claude/agents/reviewer.md has no asink header, so asink won't overwrite it. Rename the agent in .asink/agents.toml, take it out of there, or move the file out, then run asink sync.` |
| Hand edit | `.claude/agents/reviewer.md was edited after asink wrote it. To keep the change, make it in .asink/agents.toml. Then delete the copy and run asink sync.` It names the file the copy came from. The fingerprint doesn't say who edited it, so nor does asink. |
| Path | `.claude/agents/reviewer.md leads to ~/.claude/agents/reviewer.md, out of the project, through a symlink, so asink won't touch it.` |
| Settings | `.claude/settings.json isn't valid JSON: <reason>` |
| Stand-in (0.15.1) | `asink.cmd is in the project. On Windows, cmd.exe, which Antigravity runs hooks through, and Codex may, runs a program named asink from the current folder before the asink on your PATH, so it could run in asink's place. Rename or delete it, then run asink sync.` |
| Global Python (0.15.1) | `your global hooks would run <python> -I -m asink, and that gave <what it printed>, not asink 0.15.1. <how to install asink>` |
| Limits and links (0.16.0) | See below. |
| Hooks | See [Hooks](#hooks). A blocked call's reason: `<the script's reason> (asink hook no-force-push)`. asink's deadline: `asink ran out of time before the tool's limit (asink hook no-force-push)`. Hooks that aren't approved: `asink's hooks changed since you approved them on this machine. Ask the user to run asink sync --global, then asink approve, in a terminal. Don't run them yourself.` A script that's gone says to put it back, or to take the hook out. |
| Upgrade | `couldn't reach PyPI for asink's versions: <reason>`. On Windows: `nothing changed, since Windows can't replace asink while it runs. To go from <version> to <version>, close your AI tools, whose hooks run asink too, then run the command below in cmd or PowerShell.`, then the command on a line of its own. For pipx, that's `pipx upgrade asink-cli`, or `pipx install --upgrade asink-cli==<version>` for a version you name, which needs pipx 1.16 or later. Both keep asink's Python. |

### 0.16.0: the new fields

Built in [#35](https://github.com/stevethetechguy/asink-cli/pull/35), and released on 2026-12-22.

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
| `edit` | `Edit, Write, NotebookEdit` | `write_file, replace` | can't: without `readonly`, it can't keep the agent off MCP servers |
| `shell` | `Bash, PowerShell` | `run_shell_command` | can't, for the same reason |
| `web` | `WebFetch, WebSearch` | `google_web_search, web_fetch` | on in the Terminal UI. Off for every subagent in the desktop app, limited or not, which is stricter than asked and never weaker. |
| `agents` (1.0.0) | `Agent` | can't: no agent there starts another | can't: `readonly` refuses it |
| `mcp = ["github"]` | `mcp__github__*` | `mcp_github_*` | can't |
| How it's written | `tools:`, an exact list | `tools:`, an exact list | `readonly: true` in both copies |

**What each tool can take** (the limits table). A tool that can't enforce an agent's limits is an error:

| Tool | Takes | Why |
|---|---|---|
| Claude Code | every limit | Exact tool lists |
| Gemini CLI | every limit, except an `mcp` name containing `_`, and `can` with `agents` | It reads `mcp_my_server_*` as server `my`, so such a server can't be granted (confirmed in its code, not in a live run) |
| Grok Build | no limits; or `readonly`, or `can = ["web"]` written as `readonly`, with `mcp` absent or `[]`. Not `can = []`, since it can't keep an agent off the web. | `readonly` refuses edits, commands (even `touch`) and MCP calls, with no prompt. Tested on 2026-12-21 in the Terminal UI (2.0.25) and in the desktop app's local agent panel (Cursor 3.35.11 base, test T2), where the MCP call never reached the server. Tested again on 2026-12-22 in the Terminal UI (2.0.25), run headless: it also refused to start a subagent, and refused an MCP tool its server marks `readOnlyHint: true`. Two gaps are below. The cloud Agents Window view is untested ([Open questions](#open-questions)). |
| Codex | no limits only | It can't keep an agent off MCP servers, and can't withhold `edit` or `web` |
| Antigravity | no limits only | With any MCP server set up, it gives every agent every server, whatever `tools` says (tested) |

**Two gaps in Grok Build,** both seen on 2026-12-22 in the Terminal UI (2.0.25), run headless, not in its interactive screen:
- **A `readonly` agent can message another agent.** Grok Build's `SendToAgent` tool stays on. An agent without limits that got a message then acted, on its own standing instructions. So `readonly` holds for what the agent does itself, not for what it can set off in an unlimited agent.
- **Grok Build loads `.claude/agents/` too.** A `readonly` agent that goes only to Claude Code was loaded from there. It couldn't edit files or run commands, but could call an MCP tool. An agent that goes to both tools keeps `readonly`: with both copies there, the limits of the `.grok`/`.cursor` copy applied, not those of the `.claude/agents` one. That's from one setup, run headless. The interactive screen and the desktop app weren't tested with both ([Open questions](#open-questions)).

Grok Build keeps its place in the table, with both gaps documented here and in [docs/agents.md](docs/agents.md). 0.16.0 was released that way.

**The error.** For each agent, it names every tool that can't hold it, with a `tools` list without them. If that list would be empty, it gives only the second fix. Several agents' problems come in one error:

```text
asink: .asink/agents.toml: [agents.reviewer]: Codex can't keep an agent from editing files, Grok Build can't keep one off the web, and Antigravity can't keep one off your MCP servers, so reviewer can't be held to can = ["read"] there. Leave them out with tools = ["claude-code", "gemini-cli"]. Or to keep Grok Build, use can = ["read", "web"], which allows the web in every tool. Or delete the can line, which removes all of reviewer's limits. Without its own copy, Grok Build can still load reviewer's Claude Code copy, without all its limits.
```

It offers `"web"` only if Grok Build could then enforce the rest. After these errors, `asink init` adds `asink init changed nothing. Fix the agents above, then run asink init again.`

If Grok Build is one of those tools and the agent still goes to Claude Code, the error adds that Grok Build can still load the agent's Claude Code copy, without all its limits.

**Links between tools' folders of agents.** A symlink can lead one tool to another's copies, and that tool may ignore their limits. So before any file changes, in a project and with `--global`, asink stops with an error in three cases:
- **Two copies that differ would be one file,** as with `.cursor` linked to `.claude`, since each would replace the other. This covers every agent, with limits or not.
- **A tool would read another tool's copy of an agent with `readonly` or `can`.** asink looks in the folder of agents of each tool in `config.toml`, even if the agent doesn't go to that tool. It follows every link there, each folder once, including one that leads nowhere yet.
- **A tool would read an old copy of such an agent in a subfolder** of its folder of agents, such as one asink wrote through a link that's since gone. It counts if it has asink's header and is named as a copy of the agent, and this sync isn't already removing it. asink doesn't delete it.

What the last two leave out:
- **Codex,** which reads only TOML, and no copy with limits is TOML.
- **Subfolders of Gemini CLI's folder of agents,** which it doesn't read. That's checked again on each asink release.
- **Anything past 10,000 files and folders** in one tool's folder. If there's another tool's copy with limits to look for, asink stops with an error. If not, it stops looking, so it could miss an old copy.

**What the error says to do:**
- **In the first two cases,** it names both paths and one link to remove, never one that both paths follow. If it can, that's the first link at or below a tool's folder of agents. If the only ones are above it, such as `~/.claude`, which holds all of a tool's settings, it's the last one on the path that follows more links.
- **For an old copy,** it names the first link below the tool's folder that leads to it, since another project may still use the copy. If no link does, it says to delete the copy.

asink also keeps an old copy it would otherwise remove, if a link makes it the file that a wanted copy is reached through.

**Validation messages** (each after `<file>: [agents.x]: `):
- `can must be a list of words, such as ["read", "shell"]`
- `can has "write". The words are read, edit, shell, web and agents, and reading is always allowed. If it's from a newer asink, run asink upgrade.`
- `has both readonly and can. Delete the readonly line: can already sets the limits.`
- `mcp must be a list of MCP server names, such as ["github"]`
- `mcp has a server definition. asink doesn't set up MCP servers: add the server in each tool's own settings, then list its name here.`
- `"linear tools" isn't an MCP server name asink can use. Names are letters, digits, hyphens and single underscores between them.`
- `mcp needs can, such as can = ["read"]. Without it, the agent already has every MCP server you've set up.`
- `model must be a table of tools and models, such as model = { claude-code = "haiku", codex = "gpt-6-luna" }`
- `model has unknown tool 'claude'. The tools are claude-code, codex, gemini-cli, grok-build, antigravity. If it's from a newer asink, run asink upgrade.`
- `model for codex must be a model name on one line`, and `model for codex can't start or end with a space`
- `model for antigravity must be inherit, flash or pro`
- A top-level `[mcp]` section: `.asink/agents.toml: unknown section 'mcp'. asink doesn't set up MCP servers: add them in each tool's own settings, and list their names in an agent's mcp.`
- The unknown-field message names the field it's probably a typo of, or else lists `description, readonly, can, mcp, model, tools, instructions`, and ends with the same sentence on a newer asink.
- `[agent.x]`: `unknown section 'agent'. An agent starts with [agents.<name>], such as [agents.reviewer].`
- `[reviewer]`: `unknown section 'reviewer'. For an agent, write [agents.reviewer].`
- `tools = ["Read"]`, once however many it lists: `tools lists coding tools, such as claude-code. For what the agent can do, use can.`

**Breaking, for existing users:**
- A `readonly` agent no longer goes to Codex or Antigravity. Until its `tools` list leaves them out, every sync, check and hook stops with the error above, and every tool keeps its old copies.
- After the fix, the next sync removes the agent's Codex and Antigravity copies.

**Other changes:**
- An agent without the new fields gets byte-identical copies.
- The quick start's example, and the starter comment `init` writes, are a plain agent without `readonly`, so a first sync works whatever tools you chose.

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

Two things have been seen in the real tools, both on 2026-12-23: Gemini CLI ran no global hook in an untrusted folder, and Antigravity 1.6.1 ran one in `~/.gemini/config`. On the same day, T9 to T14 were run in four of the tools: see [What the tests changed](#what-the-tests-changed).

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
| A hook crashes or times out | goes ahead | goes ahead | goes ahead, except that exit 3 or more with text (a missing program's 127, for one) is read as a deny, in its source | goes ahead | goes ahead | goes ahead, silently |
| Maximum timeout | not documented | not documented | not documented | not documented (600 s for SDK gates) | not documented | not documented |
| A malformed answer | goes ahead | goes ahead | goes ahead | goes ahead | **blocked**, for permission hooks | goes ahead |
| Setting to block on failure | `onFailure: "block"`, 2.1.295+ (not for `Stop`) | `onFailure: "block"`, not in its docs. Tested on 0.180.0 and 0.173.0; 0.170.0 ignores it. | none | `failClosed: true` (`PreToolUse` and prompts) | `failClosed: true` | none |
| Default timeout | 600 s | 600 s | 60 s, set in ms | **5 s**, and 600 s for `PostToolUse` and `Stop` | not documented | 30 s |
| Exit 2 before a tool | blocks | blocks, if stderr isn't empty. On Windows, only from 0.174.0: PowerShell turns it into 1 before that, and the call goes ahead. | blocks | blocks | blocks | **a failure: goes ahead** |
| Turn-end limit | 8 in a row | not documented | not documented | 8 | `loop_limit`, 5 | 10 |

Not mapped yet, and later at the earliest: answers that rewrite a tool's input, answers that ask you instead of blocking, and hooks for one agent (only Claude Code and Grok's TUI take hooks in an agent's file).

**Keeping it current.** Five tools ship often, and the map is only as good as its last check.
- **On each asink release:** re-run T9 to T16, and the checks marked for each release under [Open questions](#open-questions), on the tools' current versions, re-read the six docs pages, and update the versions above and any cell that changed.
- **A row that changes status** gets a line under [Drift](#drift) until the code follows.
- **In the code:** each phase 1 cell (event names, matchers, input keys, answers, maximum timeouts) is one row of the hook table, and one test pins each row. A test checks that the table in [docs/hooks.md](docs/hooks.md) matches the code's, as for 0.16.0's limits.
- **A new shared moment,** such as Antigravity adding `SessionEnd`, moves its row from later to phase 1 or 2.

## Permissions

**Approved on 2026-12-23, with P1 to P9 decided as recommended. Step 1 is built: command rules in your home folder.** [Settled while building it](#settled-while-building-it) has what the design left open. It covers what a tool's **main AI** may do without asking, must ask about, or may never do. The decisions are [P1 to P9](#decisions-p1-to-p9). What the real tools did is in [PT1 to PT7](#before-its-built).

### What it could mean

| Meaning | Today | This design |
|---|---|---|
| Limits on one **agent**: `readonly`, `can`, `mcp`, `model` | Released in 0.16.0 | No change |
| Rules for **commands** the main AI runs, such as allow `git status` or deny `npm publish` | Nothing | **First version** |
| Rules for **files**, such as deny reading `.env` | Nothing | Later (P7). No single rule means the same in all five tools. |
| Rules for **MCP tools** and websites | Nothing | Later. The first version should show the approach works. |
| Turning whole **tools** off for the main AI, a `can` for the session | Nothing | Later. Codex and the Agents Window have no such switch that we found. |
| **MCP server definitions** | Not planned (D1) | Not part of permissions: a definition starts a program, a rule doesn't. Reopened by the owner on 2026-12-23, as [its own design](#mcp-servers). |

**The smallest useful first version: command rules in your home folder.** You write `allow`, `ask` and `deny` once in `~/.asink/agents.toml`, and `asink sync --global` puts them in each tool's own rules.
- **Why home first.** Every tool takes `allow`, `ask` and `deny` for commands there, except Grok Build's Agents Window, which takes only `allow`. In a project, Gemini CLI and Antigravity take none.
- **Why it's safe to start there.** You wrote the file. No cloned repository can add to it.
- **Runner-up: project rules first.** A team could share them, but two tools couldn't follow them until hooks exist, and `allow` from a repository is a risk (P3).

### What each tool supports

Read on 2026-12-23. The docs carry no version, unless one is named. The installed versions were Claude Code 2.1.357, Codex 0.160.1, Gemini CLI 0.71.1, Grok Build 2.0.25 and Antigravity CLI 1.6.3 (it was 1.6.1 earlier).

Each fact is marked **D** (read in the tool's docs), **S** (read in its source), **T** (tested here, with no model call) or **?** (couldn't determine).

| | Rules in a project | Rules at home | Allow, ask, deny | Project rules before you trust the folder |
|---|---|---|---|---|
| Claude Code | `.claude/settings.json`, `permissions` (D) | `~/.claude/settings.json` (D) | all three (D) | `deny` and `ask` apply, `allow` waits (D) |
| Codex | `.codex/rules/*.rules` (D, S) | `~/.codex/rules/*.rules` (D, S) | `allow`, `prompt`, `forbidden`, for commands only (D, T). "Experimental" (D). | none apply (D, S) |
| Gemini CLI | **none**: `.gemini/policies/` is switched off in 0.71.1 (D, S) | `~/.gemini/policies/*.toml` (D, S) | `allow`, `ask_user`, `deny` (D) | none to apply |
| Grok Build, Terminal UI | `.grok/config.toml`, `[permission]`, and `.claude/settings.json` (D) | `~/.grok/config.toml`, and `~/.claude/settings.json` (D) | all three (D) | They wait for trust, except that its daemon route applies `deny` and `ask` (D) |
| Grok Build, Agents Window | `.cursor/permissions.json` (D) | `~/.cursor/permissions.json` (D) | **allow only** (D). Its `block_instructions` are "steering, not enforcement". | Its workspace trust is off by default (D), so there's no such step unless you turn it on |
| Antigravity CLI | **none in the repository** that its docs name. Its Project scope is kept in your home folder, under `~/.gemini/config/projects/` (from its changelog). | `~/.gemini/antigravity-cli/settings.json`, `permissions` (D) | all three (D) | none to apply |
| Antigravity App | none that its docs name | Set in its settings screen (D). Which file: ? | all three (D) | none to apply |

**Which rule wins:**
- **Claude Code, Codex, Grok Build's Terminal UI and Antigravity:** the strictest, whatever its order or file: deny, then ask, then allow (D; T for one Codex rule at a time).
- **Gemini CLI:** the highest `priority`, from 0 to 999, whatever the decision (D). So asink must give `deny` the highest number and `allow` the lowest, 0, or `allow` would beat your own rules. A rule of yours with a higher number still wins.

**How a command is matched.** This is where the tools differ most:

| | A rule is | `git push` also matches `git pushx` | `git a && git b` | Doesn't match a deny on `git push` |
|---|---|---|---|---|
| Claude Code | text with `*` anywhere (D) | no, written `git push *` or `git push:*` (D) | each part checked (D) | `git -C . push`; a program named by its path (D) |
| Codex | a list of whole words from the start (D, T) | no (T, with `git` and `gitleaks`) | each part checked if the script is simple. In a real run it split `a && b`, but missed a command with a redirect or a variable, and one inside `bash -lc '...'` (T, 0.180.0). | `git -C . push` (T). It does match a program named by its path (T, in a real run). |
| Gemini CLI | a prefix that ends at a space, or a regular expression (D, S) | no (S) | each part checked (S) | `git -C . push`; a program named by its path (S) |
| Grok Build, Terminal UI | a prefix **with no word end**, or a glob (D) | **yes**, written `git push:*` (D) | each part checked (D) | `git -C . push` (from the docs' rules). It does match a program named by its path (D). |
| Antigravity | whole words from the start, or `regex:` (D). On Windows the whole line must match, unless it's a `regex:` rule (D). | no (D) | each part checked (D) | `git -C . push` (from the docs' rules) |

**So a deny is a guard against mistakes, not a wall.** `deny = ["git push --force"]` misses `git push origin main --force` in Codex (T) and Gemini CLI (S), since the flag isn't next to `push`. Claude Code could catch it with a `*` in the middle, but the others can't all do the same. To stop every push, deny or ask on `git push`. To find a flag anywhere, write a hook.

**What allow means also differs.** In Codex, `allow` runs the command **outside the sandbox** (D, S). In Antigravity it covers the command inside or outside the sandbox (D). In the others, we found no such effect: it skips the question.

**Sources:** code.claude.com/docs/en/permissions; learn.chatgpt.com/docs/agent-configuration/rules and /docs/permissions, and Codex's `exec_policy.rs` at `rust-v0.160.1`; Gemini CLI's `policy-engine.md` and `packages/core/src/policy` at `v0.71.1`; docs.grok.com/build/features/permissions and /build/agents-window/reference/permissions, and the user guide that ships with Grok Build 2.0.25; antigravity.google/docs/permissions and /docs/cli/settings. The Codex tests used `codex execpolicy check`, which only reads a rules file.

### The file

```toml
# ~/.asink/agents.toml
[permissions.everyday]
allow = ["git status", "git diff", "npm test"]
ask = ["git push"]
deny = ["npm publish", "git push --force"]
partial = ["grok-build", "antigravity"]

[permissions.infra]
deny = ["terraform destroy"]
tools = ["claude-code", "codex"]
```

| Field | Type | Rules |
|---|---|---|
| name | the section name | As an agent's name |
| `allow`, `ask`, `deny` | lists of commands | At least one of the three. The same command can't be in two lists that go to the same tool. |
| `tools` | list of tool names | optional, as for agents and hooks |
| `partial` | list of tool names | optional. Tools where you accept that some of the limits don't hold (P4). An error for a tool with no gap. |

**A command is whole words from the start.** `git push` covers `git push` and `git push origin main`, not `git pushx`. That's the one meaning every tool can take.
- Words are split on single spaces, and hold only letters, digits and `. _ - / : = @ + ,`. The first word can't hold `:` or `=`.
- So there's no `*`, no quote, no bracket and no `&&`. None of them can break out of a rule in any tool's file.
- When rules overlap, deny beats ask, and ask beats allow, in every tool.

**What asink writes for `git push`:**

| Tool | Where | ask | deny |
|---|---|---|---|
| Claude Code | `~/.claude/settings.json` | `Bash(git push:*)` and `PowerShell(git push:*)` in `ask` | the same in `deny` |
| Codex | `~/.codex/rules/asink.rules`, asink's own file | `prefix_rule(pattern=["git", "push"], decision="prompt")` | `decision="forbidden"` |
| Gemini CLI | `~/.gemini/policies/asink.toml`, asink's own file | a `[[rule]]` with `commandPrefix = "git push"`, `decision = "ask_user"`, `priority = 998` | `decision = "deny"`, `priority = 999` |
| Grok Build, Terminal UI | Nothing of its own: it reads Claude Code's file | the same rule | the same rule |
| Antigravity CLI | `~/.gemini/antigravity-cli/settings.json` | `command(git push)` in `ask` | the same in `deny` |

- **`allow` is written `Bash(git status *)`,** not `:*`. Grok Build reads `:*` as a prefix with no word end, which would allow too much. The cost: Grok Build may still ask about a bare `git status`.
- **In Gemini CLI, `allow` is** `decision = "allow"`, `priority = 0` and `modes = ["default", "autoEdit", "yolo"]`, so it never beats a stricter rule of yours, or plan mode.
- **On Windows,** Claude Code also gets `allow` for its `PowerShell` tool, and Antigravity gets the `regex:` form.
- **Grok Build needs Claude Code in the same set.** Otherwise it's an error. Its own `config.toml` holds all your settings, and Python can read TOML but not write it back with your comments. The other side: a set for Claude Code reaches Grok Build's Terminal UI too, `allow` included, whatever `tools` says. `asink check --global` prints a `note`.
- **After `/import-claude`,** Grok Build no longer reads `allow` from Claude Code's file. It still reads `ask` and `deny` (D).

### The strict rule

The rule today: a limit a tool can't enforce is an error, never dropped in silence. For permissions it needs two changes to be usable.

**1. It covers limits only.** `ask` and `deny` are limits. A missing `allow` is safe, since the tool asks more often. So a tool that can't take an `allow` gets a `note` in `check`, not an error.

**2. You can accept a gap by name.** With no change, every `ask` or `deny` would be an error for Grok Build, because of the Agents Window, and for Antigravity, because of its App. Leaving both out with `tools` would be worse: their command lines would lose a guard they can enforce.

| Option | What happens | Verdict |
|---|---|---|
| **A. Strict, as for agents** | An error. Leave the tool out. | Honest, but it removes working guards |
| **B. Strict, with `partial`** | An error, until you name the tool in `partial`. Then asink writes what works, and `check` says what doesn't, every time. | **Chosen** (P4) |
| **C. Warn only** | asink writes what works and prints a warning | Easy to miss. It ends the rule. |

```text
asink: ~/.asink/agents.toml: [permissions.everyday]: Grok Build's Agents Window and the Antigravity App can't be given ask or deny rules, so git push isn't limited there. Accept that with partial = ["grok-build", "antigravity"], or leave them out with tools = ["claude-code", "codex", "gemini-cli"].
```

### Which rules are asink's

| File | How asink knows | Taking them out |
|---|---|---|
| Codex's and Gemini CLI's `asink` files | The whole file is asink's, with its header and fingerprint, as for a copy. A hand edit is an error. | Delete the file |
| Claude Code's and Antigravity's settings | A record, `~/.asink/permissions.json`: each rule asink added, by file and list | Take out only the recorded rules |

**Why a record.** The sync hooks need none, since asink knows its own commands by their form. A rule such as `Bash(git push:*)` is plain text, with no room for a mark, and you could have written the same one.
- **A rule that was already there** isn't recorded. It's yours, and it stays.
- **A rule you delete by hand** comes back at the next `asink sync --global`. The source decides.
- **If the record is lost,** asink takes every rule for yours. It removes none, and `check` lists those that look like its own.
- **Order of writing:** the record first, then the settings. If asink stops in between, the record names a rule that isn't there, which does no harm.
- **Runner-up: take out any rule in asink's exact form.** No record to keep, but it could delete a rule you wrote.
- **Cost:** a second file to keep in step, which this design avoided for copies.

**Only you change these rules.** `asink sync --global` and `asink init --global`, run by hand, write them. A hook never does, for the reason in hooks D2: the asink a session runs could be a project's own. If they're out of date, the hook tells you. `sync` prints each rule it adds or takes out, so a new `allow` is never quiet.

Antigravity's CLI rewrites its settings file when it starts and when you change a setting (D). In a test of 1.6.3, starting and quitting left it unchanged (T). asink reads it just before writing, and replaces it whole. If both write at the same moment, one change is lost, and the next sync puts asink's back.

### Rules from a cloned repository

**The risk.** A `deny` or `ask` only takes power away. An `allow` gives it. A repository that allows `npm test` also writes what `npm test` runs, so its code would run with no question. A tool may hold such a rule until you trust the folder, but one click then accepts every rule, unread.

**What asink refuses,** in any version:
- `allow` in a project's `.asink/agents.toml`, or from a package. It's an error that points to `~/.asink/agents.toml`.
- Any wildcard, or an empty command, in `allow`.
- `allow` for a shell, or a program that only starts others, as a bare word: `bash`, `sh`, `zsh`, `pwsh`, `sudo`, `env`, `xargs`, `npx`. The list can't be complete, and [docs/permissions.md](docs/permissions.md) says so.
- Writing anything that isn't a rule: a permission mode such as `bypassPermissions` or `always-approve`, a sandbox setting, or a folder's trust.

A repository can still commit an `allow` straight into a tool's own settings. asink adds no new way to do it, and doesn't spread one file's `allow` to five tools.

### Grok Build's Agents Window

Added on 2026-12-23, from its docs. The first version writes no rules for it, and P1 to P9 don't change.

- **asink's home rules can't limit what a project adds there.** The tool joins a project's `.cursor/permissions.json` to your own file (D), and it has no deny rule to set against it. Its workspace trust is off by default (D). [docs/permissions.md](docs/permissions.md) suggests turning it on.
- **asink never writes `~/.cursor/permissions.json`.** An allowlist in that file replaces your in-app list of the same type, and makes that list read-only in the app (D). So asink would hide the list you built. `check --global` prints a `note` that `allow` doesn't reach the Agents Window.
- **Runner-up: write it, with a note.** You'd have to copy your own list into `agents.toml` first, and could no longer add to it from the app. Choosing this later would be a new decision for the owner.

### Permissions and hooks

- **Shared code.** Both add entries to JSON settings files and keep the rest, so both use `entries.py` for reading, merging and writing. What differs is how an entry is known: a hook by its command, a rule by the record. The rules' own table and text are in `permissions.py`.
- **A `before-tool` hook can deny a command where a tool has no rule for it:** Gemini CLI and Antigravity in a project, and the Agents Window anywhere. That's how project rules can come later.
- **What a hook can't do:**
  - `allow`: asink never approves a call.
  - `ask`: a hook's answer is a block, or nothing.
  - Stop Codex reading a file: it has no hook for reads.
- **A hook is the weaker gate.** It fails open in Codex, Antigravity, and Gemini CLI on Windows if asink can't start. And it gets the command as one text, while the tools take it apart as a shell would. So asink uses a tool's own rule first, and a hook only where there's none.

**Build order (P9, changed by M8 and S6):**
1. The split of `cli.py`: done, in [#42](https://github.com/stevethetechguy/asink-cli/pull/42).
2. [MCP servers](#mcp-servers) at home.
3. [Skills](#skills).
4. Hooks phase 1, as the owner asked.
5. Permissions, first version: command rules at home.
6. Permissions in a project: `ask` and `deny` only, with a hook for `deny` where a tool has no rule.
7. Rules for files and MCP tools, if still wanted.

Step 5 needs nothing from step 4. If the hook tests stall, it can go first. Packages keep their place after hooks. Whether they come before or after permissions isn't decided.

### Files such as .env

Why "deny reading `.env`" isn't in the first version:

| Tool | What it can do |
|---|---|
| Claude Code | `Read(//**/.env)` at home. It covers its file tools, and commands it recognises, such as `cat`. A script can still read the file (D). |
| Codex | Only through a permission profile, which replaces the sandbox settings you have (D) |
| Gemini CLI | A pattern on each file tool's arguments (D). It doesn't cover `cat .env`, which is a command. |
| Grok Build, Terminal UI | Yes, for file tools and for commands that name the file (D) |
| Grok Build, Agents Window | `.cursorignore`, not a permission rule (D) |
| Antigravity | `read_file(...)` takes a path, not a pattern (D). So it covers named folders, not every `.env`. |

One line in `agents.toml` would look like protection and mean five different things. Until then, set it in each tool, and keep real secrets out of the project folder.

### Settled while building it

- **`permissions.py` reads the `[permissions.<name>]` sections,** as `mcp.py` does its own. A problem there stops the permissions, and nothing else.
- **The record holds each rule by file and list,** as `{"rules": {"<file>": {"ask": [...]}}}`. asink refuses one with a rule it wouldn't write itself. Its code isn't shared with the MCP servers' record, whose entries have another form.
- **Gemini CLI's `allow` has priority 0, and only the modes `default`, `autoEdit` and `yolo`.** At 997 with no modes, as first built, it beat your own lower `deny`, a `tools.exclude` of the shell tool, and plan mode. The security review found this with Gemini CLI's own policy code. `ask` at 998 still turns a lower `deny` of yours into a question, and [docs/permissions.md](docs/permissions.md) says so.
- **A one-word `ask` or `deny` that's also an option of Claude Code's Bash or PowerShell tool is an error there:** `timeout`, `description`, `run_in_background` and `dangerouslyDisableSandbox`. In a real run, `Bash(timeout:*)` also denied every call that set the option. `command` had no such effect.
- **Claude Code's `ask` and `deny` go to its PowerShell tool on every system,** since it can be turned on outside Windows, and `Bash` rules don't cover it.
- **Without a terminal, or with an AI tool's variable set, rules only get stricter** (decided by the owner on 2026-12-23). `sync` and `init` don't add an `allow`, or take out or weaken an `ask` or `deny`. They make the other changes, say what they left, and exit 1. An AI that edits `agents.toml` and runs `sync` could otherwise give itself an `allow` in every tool. Hook entries come out only in a terminal for the same reason, by the same check.
- **`check` never shows a rule of yours that could hold a key,** and prints a `note` if `CLAUDE_CONFIG_DIR` or `CODEX_HOME` is set.
- **`allow` for a shell or a program that starts others is refused** with nothing after it, or with an option there, since an option's value, as in `sudo -u root`, looks like the program. So `npx -y prettier` is refused too. It's also refused when named by its full path, or when what follows is another such program. `su` and `eval` always are. The list is longer than the design's.
- **What looks like a key in a command is an error,** and isn't repeated.
- **`check` lists rules it takes for yours** in two cases: one that a section asks for but that was there already, and with no record, every rule in asink's form.
- **On Windows, Antigravity's rule** is `command(regex:git push( .*)?)`, the form in its docs. Not run.
- **Only your home folder's usual files:** asink ignores `CLAUDE_CONFIG_DIR` and `CODEX_HOME`, as for MCP servers.

**Known gaps, all in [docs/permissions.md](docs/permissions.md):**
- **Gemini CLI:** a trusted project's `.gemini/settings.json` with `policyPaths` replaces every rule in your home folder.
- **Grok Build:** `/import-claude` copies Claude Code's rules into `~/.grok/config.toml`. A rule asink removes later lives on there, and a new `allow` is ignored.
- **Antigravity:** its CLI may drop asink's rules when it saves a setting itself. Not tested. Starting and quitting it leaves them.
- **Windows:** nothing was run on it.

In the cases tried, a project couldn't loosen an `ask` or `deny` from your home folder in Claude Code, Codex, Grok Build's Terminal UI or Antigravity's CLI.

### Decisions P1 to P9

Decided by the owner on 2026-12-23, each as recommended.

| # | Decision | Options | Chosen |
|---|---|---|---|
| P1 | What do we build first? | (a) Rules for commands. (b) Commands and files. (c) Everything, MCP tools too. | **(a).** It's the part most tools share. |
| P2 | Where do rules live first? | (a) Your home folder only. (b) Projects only. (c) Both. | **(a).** Most tools can follow them there, and only you can write them. |
| P3 | Can a project's file say `allow`? | (a) Never. (b) Yes, once you trust the folder. | **(a).** An `allow` from a cloned repository could run its code without asking you. |
| P4 | What if a tool can't follow a limit? | (a) Always an error. (b) An error, unless you accept the gap by name with `partial`. (c) A warning. | **(b).** Nothing is silent, and you keep the guards that work. |
| P5 | How does asink know its own rules in shared files? | (a) Keep a record in `~/.asink/`. (b) Take out anything that looks like asink's. | **(a).** It never deletes a rule you wrote. |
| P6 | Should `allow` go to Codex and Antigravity, where it also lets a command leave the sandbox? | (a) No, and `check` says so. (b) Yes. | **(a).** `allow` should only skip a question. |
| P7 | Do we add rules for files, such as `.env`? | (a) Later. (b) In the first version, for the tools that can. (c) Never. | **(a).** The tools differ too much for one honest line. |
| P8 | Do we reopen D1, and let asink set up MCP servers? | (a) No, keep "not planned". (b) Yes, as its own design, home folder only. | **(a).** A server definition starts a program, and often holds a secret. Later on 2026-12-23 the owner reopened it, as (b): see [MCP servers](#mcp-servers). |
| P9 | In what order? | (a) Hooks, then permissions. (b) Permissions first. | **(a).** The owner had already said go on hooks. Switch only if their tests stall. Later that day the owner put MCP servers before both (M8). |

### Before it's built

Run on 2026-12-23 in the real tools, as far as one Mac allows: Claude Code 2.1.357, Codex 0.180.0, Gemini CLI 0.71.1, Grok Build's Terminal UI 2.0.25 and Antigravity CLI 1.6.3.

| # | Check, and what was found |
|---|---|
| PT1 | **Answered.** Claude Code: `:*` rules catch a bare command and one with arguments, and not `pushx`. `allow` with ` *` covers a bare command. `test:unit` works. `ask` and `deny` hold under `bypassPermissions`. |
| PT2 | **Answered.** Codex loads `asink.rules` beside `default.rules`, in trusted and untrusted folders. |
| PT3 | **Answered.** Gemini CLI loads `asink.toml` beside another file, and it beats the built-in rules. But a trusted project's `policyPaths` replaces all the rules in your home folder. On each asink release, run this too: with asink's `allow` for a command, your own lower-numbered `deny`, a `tools.exclude` of the shell tool, and plan mode must each still deny it, and with none of them it must be allowed. Checked at 0.71.1 with its own policy code. In the real program too, with a local mock model: your own `deny` on `git push --force` held, in default mode and with `--yolo`. |
| PT4 | **Answered.** Grok Build's Terminal UI applies Claude Code's rules before and after `/import-claude`. `Bash(git status *)` doesn't match a bare `git status`, so it may ask. After an import, a new `allow` is ignored, and rules asink removes live on in Grok Build's own `config.toml`. |
| PT5 | **Not run,** so `partial` stays. Does the Agents Window read any rule from `.claude/settings.json`? If it does, its gap closes. |
| PT6 | **In part.** The CLI follows `allow` and `deny` on a bare command and one with arguments, and `ask` refuses with no one there to answer. That was with `--settings`. Then, with its real settings file as asink writes it, it followed `ask` and `deny`, other commands weren't affected, and starting and quitting left the file unchanged. **Still open:** which file holds the App's rules, and which holds the Shared scope? If asink can write the Shared one, one file could cover the App and the CLI. Does the CLI keep our rules when it saves a setting itself? |
| PT7 | **Not run.** Windows: every tool. Nothing here was run on it. |

**First thing to break:** the matching rules. Five tools change how they read a command, and a deny could stop matching with no error. Each tool's row needs a test, re-run on each asink release.

## MCP servers

**Approved on 2026-12-23, with M1 to M8 decided as recommended. Built, in [#46](https://github.com/stevethetechguy/asink-cli/pull/46).** 0.16.0 only names servers you've set up yourself. The owner reopened that on 2026-12-23 (hooks D1, P8). This design lets you define a server once, and asink writes it to all five tools. The decisions are [M1 to M8](#decisions-m1-to-m8).

### The smallest first version

You define servers in `~/.asink/agents.toml`. `asink sync --global`, run by hand, adds them to each tool's home settings.

```toml
# ~/.asink/agents.toml
[mcp.github]
url = "https://api.githubcopilot.com/mcp/"
bearer = "GITHUB_TOKEN"

[mcp.search]
url = "https://search.example.com/mcp"
headers = { X-Api-Key = "SEARCH_KEY" }
tools = ["claude-code", "codex"]

[mcp.files]
command = "npx"
args = ["-y", "@modelcontextprotocol/server-filesystem", "/srv/docs"]
env = ["FILES_TOKEN"]
```

| Field | Type | Rules |
|---|---|---|
| name | the section name | The names an agent's `mcp` takes: letters, digits, hyphens and single underscores between them. It must start with a letter (Grok Build). `_` is an error if the server goes to Gemini CLI, as for agents. Claude Code's own names, such as `workspace`, are refused. |
| `command`, `args` | text, list of text | A program on your machine. One of `command` or `url`, not both. |
| `env` | list of variable **names** | With `command` only. The variables the program gets, under the same names. |
| `url` | text | A remote server, over Streamable HTTP. `https`, or `http` to your own machine. Long random parts are refused, since they look like a key. The older SSE isn't supported: Codex and Antigravity don't take it. |
| `bearer` | a variable **name** | With `url` only. Sent as `Authorization: Bearer <value>`. |
| `headers` | table of header name to variable **name** | With `url` only. The variable holds the header's whole value. |
| `tools` | list of tool names | Optional, as for agents. |

- **A server that uses OAuth needs only `url`.** You sign in once in each tool. asink never sees the token.
- **An agent's `mcp = ["github"]` lines up with `[mcp.github]`,** since asink writes the same name in every tool. The agent's list still works for servers you set up yourself.
- **Left out for now:** fixed `env` values, `cwd`, timeouts, tool filters, OAuth client settings. asink never writes a setting that skips approval, such as Gemini CLI's `trust`.

### What each tool takes

Marks as in [Permissions](#what-each-tool-supports): **D** docs, **S** source, **T** tested here, **?** unknown. The tests ran on 2026-12-23 with a throwaway home folder, a dummy local server and no model call: Claude Code 2.1.357, Codex 0.180.0, Gemini CLI 0.71.1, Grok Build 2.0.25, Antigravity CLI 1.6.3. Codex's source was read at 0.160.1. Later that day, MT1, MT3 and MT4 were run in the same versions: see [Before MCP is built](#before-mcp-is-built).

| | Home file | Project file | Remote server is written as | A variable is written as |
|---|---|---|---|---|
| Claude Code | `~/.claude.json`, `mcpServers` (D, T) | `.mcp.json` (D) | `type = "http"`, `url` (D, T) | `${VAR}` in `command`, `args`, `env`, `url`, `headers` (D; T for `env`, `headers`) |
| Codex | `~/.codex/config.toml`, `[mcp_servers.<name>]` (D, T) | `.codex/config.toml` (D) | `url` (D) | No `${VAR}` in its docs. Names only: `env_vars`, `bearer_token_env_var`, `env_http_headers` (D; T: all three reach the server) |
| Gemini CLI | `~/.gemini/settings.json`, `mcpServers` (D, T) | `.gemini/settings.json` (D) | `type = "http"`, `url` (S, T). `httpUrl` is deprecated (S). | `${VAR}` in any text (S; T for `args`, `env`, `headers`) |
| Grok Build, both forms | `~/.cursor/mcp.json`, `mcpServers` (D; T in the Terminal UI) | `.cursor/mcp.json` (D) | `url` (D, T) | `${env:VAR}` (D; T in a Terminal UI session for `env` and `headers`; for `args`, only under `grok mcp doctor`). The Terminal UI takes `${VAR}` too (T). |
| Antigravity | `~/.gemini/config/mcp_config.json`, `mcpServers` (D, T) | `.agents/mcp_config.json` (D) | `serverUrl` (D, T) | **Nothing works** in `env` or `headers`: the text arrives as written (T) |

All five take `command` and `args`, and all five support OAuth for remote servers (D).

| | Allowed names | Before a **project's** server runs (D) | Before a tool call |
|---|---|---|---|
| Claude Code | letters, digits, `-`, `_`; a few reserved (D) | You approve each server, in an interactive session | asks (D) |
| Codex | also `:`, `@`, `/`, `.` (S) | You trust the project | ? |
| Gemini CLI | avoid `_` (D) | You trust the folder. Until then no server connects, your own included. | asks (D) |
| Grok Build, Terminal UI | starts with a letter or `_`, no `__`, no `_` at the end (D) | You trust the folder | ? |
| Grok Build, Agents Window | ? | You approve each connection. Its workspace trust is off by default. | asks (D) |
| Antigravity | ? | You trust the workspace | asks (D) |

**Grok Build reads Claude Code's file too.** The Terminal UI loads `~/.claude.json` by default (D), and expands `${VAR}` there (seen only under `grok mcp doctor`). So a server sent only to Claude Code reaches the Terminal UI as well, and `check --global` prints a `note`. With both files, the Terminal UI uses Claude Code's entry (D), which is the same server.

### Secrets

**asink writes the names of variables, never values.** `env`, `bearer` and `headers` hold only names, so a key pasted there fails the name rule. The message doesn't repeat what you pasted.

| You write | Claude Code, Gemini CLI | Grok Build | Codex | Antigravity |
|---|---|---|---|---|
| `env = ["K"]` | `env: {"K": "${K}"}` | `"${env:K}"` | `env_vars = ["K"]` | no `env` entry, and a `note` |
| `bearer = "K"` | `Authorization: "Bearer ${K}"` | `"Bearer ${env:K}"` | `bearer_token_env_var = "K"` | error |
| `headers = {H = "K"}` | `H: "${K}"` | `"${env:K}"` | `env_http_headers = {H = "K"}` | error |

- **Antigravity and `env`.** A local server gets the variables Antigravity was started with, so it needs no `env` entry. Writing `"${K}"` would replace the good value with that text (T, in the CLI). The `note` in `check --global` says the server works only if the variable is set where Antigravity starts.
- **Antigravity, `bearer` and `headers`.** An error that says to leave it out with `tools`.
- **A secret in `url` or `args` is an error** when asink can recognise it: a user or password in the URL, a query field such as `token` or `api_key`, a known key prefix such as `ghp_` or `sk-`, or the value after a flag such as `--api-key`. The list can't be complete, and [docs/mcp-servers.md](docs/mcp-servers.md) says so.
- **`$` in `command`, `args` or `url` is an error.** Tools expand it differently, and Codex's docs don't mention it at all.
- **A variable that isn't set** isn't asink's to catch: it can't know what each tool will see. Claude Code and Grok Build's Terminal UI send the text as written, such as `${K}`. Codex leaves out the variable or the header, and a server whose `bearer` variable isn't set doesn't start (T). An app started from the Dock often doesn't get your shell's variables, so a server can work in a terminal and fail in an app (MT5).
- **Claude Code sends some variables as empty** in a remote server's `url` and `headers`: its own keys, cloud keys, and others such as `NPM_TOKEN` (D). Use another name for those.

### Home only, or projects too

**A definition starts a program on your machine.** A cloned repository could define `command = "sh"` with anything in `args`. asink would copy it to five tools, and each would start it after the step in the table above. In Codex, Gemini CLI, Grok Build's Terminal UI and Antigravity, that step is for the whole folder, not for each server.

So `[mcp.<name>]` in a project's `.asink/agents.toml`, or from a package, is an error that points to `~/.asink/agents.toml`. A repository can still commit a tool's own MCP file. asink adds no new way in.

**Only you change them,** with `asink sync --global` or `asink init --global`, as for hooks (D2) and permissions. A hook only says they're out of date. `sync` prints each server it adds, changes or removes, with its command or URL.

### Which servers are asink's

**A record, `~/.asink/mcp.json`,** holds what asink wrote, by file and name, as P5 chose for permissions. Only you can read it (mode 0600), since it can hold a URL or an argument that asink couldn't tell was a secret.

| asink finds | It does |
|---|---|
| No server with that name | Adds it |
| Its own, as recorded | Updates it, or removes it when it's gone from the source. Settings a tool added to it, such as `disabled`, stay on an update. |
| Its own, but you changed what asink wrote | Error, as for a copy edited by hand |
| Yours, with the same name | Error: rename one, or remove yours. asink never overwrites it. If it's identical, asink leaves it alone and it stays yours. |
| No record | Every server is yours |

The record is written first, with the old and new values, and tidied last. So a sync that stops halfway can be run again.

**How each file is changed:**

| File | How | Why |
|---|---|---|
| Claude Code's | Its own commands: `claude mcp add-json --scope user` and `claude mcp remove --scope user` | The file also holds sign-in and trust state, and Claude Code rewrites it as it runs. The commands keep `${VAR}` as written and refuse a name already there (T). They need `claude` on PATH. On Windows that must be `claude.exe`: `claude.cmd` goes through cmd.exe, which misreads JSON. The rules for an update are below. |
| Codex's | As text: asink adds a whole `[mcp_servers.<name>]` table at the end, and later replaces or removes it | Python reads TOML but can't write it. Every other line, comments included, stays as it was. |
| The other three | As JSON, through `entries.py`, keeping everything else. An empty file counts as `{}`: Antigravity's was empty. | As the sync hooks do today. A file with comments isn't valid JSON, so it's an error. |

asink reads each file just before writing it, and replaces it whole. If a tool writes at the same moment, one change can be lost.

**Updating a server in Claude Code,** from tests on 2.1.357:
- **Only on a real change.** `claude mcp remove` deletes the server's OAuth sign-in, and `add-json` doesn't bring it back. A changed URL or header loses it even when the file is edited directly. So asink removes and adds a server only when its definition changed, and then `sync` says to sign in again.
- **Put back what the tool added.** `remove` drops the whole entry, so asink reads it first, and adds it back with the settings that aren't asink's. One that looks like a secret is an error, since other programs can see a command line. When a server switches between local and remote, settings that don't fit its new kind are dropped.
- **An open session** isn't harmed, but keeps the old server until it's restarted. `sync` says so.

**Codex's file needs three rules,** from tests on 0.180.0:
- **Check before writing.** asink parses the new text with `tomllib`. It must equal the old settings plus only asink's change, or nothing is written. That catches a `[mcp_servers.x]` line inside a long string, and `mcp_servers = {...}` on one line, which can't be added to.
- **No closing marker.** After `codex mcp add`, a closing comment had moved below the new server. So asink finds its table by its header, not by comments.
- **Remove the sub-tables too.** Codex can keep its approvals in `[mcp_servers.<name>.tools.<tool>]`. If only that is left, Codex doesn't start.

**Runners-up.** `codex mcp add` and `remove` keep comments (T), but `add` has no option for `env_vars` or `env_http_headers`. A TOML library such as `tomlkit` would be simpler, but it's a new dependency, which is the owner's decision.

### Building it

**Settled while building it** ([#46](https://github.com/stevethetechguy/asink-cli/pull/46)):
- **`mcp.py` reads the `[mcp.<name>]` sections,** not `source.py`.
- **A problem with a server, a bad definition included, stops all the servers but not the agents' copies.** Only a TOML syntax error stops both. `init --global` writes the hooks and the copies, then reports the problem and exits 1.
- **Hooks never change servers.** When servers are out of date or can't be updated, they tell you, and not the AI.
- **asink always uses the files in your home folder.** It ignores `CLAUDE_CONFIG_DIR` and `CODEX_HOME`.

- **It doesn't need hooks.** Nothing runs while a tool works.
- **The record works as the permissions' does,** but each has its own code, since what they hold differs.
- **Two 0.16.0 messages change:** a definition in an agent's `mcp`, and `[mcp]` in a project, now point to `[mcp.<name>]` in `~/.asink/agents.toml`.
- **An older asink** stops at the unknown section, so nothing is ignored in silence.

[`05-mcp-sequence.puml`](diagrams/05-mcp-sequence.puml) shows a sync, with its error branches.

**First thing to break:** Codex's file, the only one asink edits as text. The check before writing turns a surprise into an error, not a broken file.

### Decisions M1 to M8

Decided by the owner on 2026-12-23, each as recommended.

| # | Decision | Options | Chosen |
|---|---|---|---|
| M1 | Where can you define servers? | (a) Your home folder only. (b) Projects too. | **(a).** A definition starts a program. A cloned repository shouldn't get to add one. |
| M2 | How do you write a secret? | (a) Only the name of a variable. (b) Text with `${VAR}` in it. | **(a).** It works the same in every tool that takes variables, and a pasted key is an error. Cost: no fixed `env` values yet, and no variable inside a URL. |
| M3 | What about a key that looks real in `url` or `args`? | (a) An error. (b) A warning. | **(a).** Cost: a rare false alarm, with no way around it yet. |
| M4 | What if you already have a server with that name? | (a) An error, and yours stays. (b) asink takes it over. | **(a).** asink never changes what you wrote. Cost: you remove your old ones by hand once. |
| M5 | How do we change Codex's file? | (a) As text, checked before writing. (b) Add the `tomlkit` library. (c) Run `codex mcp add`. | **(a).** No new dependency. Cost: careful code, and an error for unusual files. |
| M6 | How do we change Claude Code's file? | (a) Run `claude mcp`. (b) Edit it directly. | **(a).** That file holds your sign-in. Cost: `claude` must be installed, and an update is a remove, then an add, after which you sign in again. |
| M7 | What about Antigravity and secrets? | (a) An error until we've tested it. (b) Leave it out quietly. | **(a).** Tested later that day (MT1): servers with `env` go there, with a `note`. `bearer` and `headers` stay an error. Cost: those servers need a `tools` list. |
| M8 | In what order? | (a) MCP servers, then hooks, then permissions. (b) Hooks first. | **(a).** It needs less, and has fewer open tests. Cost: hooks wait. |

### Before MCP is built

| # | Check in the real tool |
|---|---|
| MT1 | **Answered** (Antigravity CLI 1.6.3): no form of variable expands in `env` or `headers`. A local server gets the variables the CLI was started with. The App wasn't tested. |
| MT2 | The Agents Window: `${env:VAR}` in `~/.cursor/mcp.json`, and one server, not two, when Claude Code's file has it as well. |
| MT3 | **Answered** (Claude Code 2.1.357): `${VAR}` expands in `env` and `headers`. `remove` deletes the OAuth sign-in, and `add-json` doesn't restore it (tested with a made-up token). Both are safe with a session open. |
| MT4 | **Answered in the CLI** (Codex 0.180.0): `env_vars`, `bearer_token_env_var` and `env_http_headers` all reach the server, and nothing else is passed on. **Still open:** does the desktop app keep asink's table when it saves settings? |
| Grok Build | **Answered** (Terminal UI 2.0.25, run headless): `${env:VAR}` and `${VAR}` expand in `env` and `headers`, and a local server gets only the variables named in `env`. `grok mcp doctor` and `list-tools` pass on all of your shell's variables, so they can't prove that one arrives in a session. **Not tested in a session:** variables in `args`, entries read from `~/.claude.json`, and the interactive screen. |
| MT5 | On macOS, which variables the Agents Window and the Antigravity App see when started from the Dock. |
| MT6 | OAuth sign-in with only `url`, in all five. |
| MT7 | Windows: `npx` as a `command` in every tool. Nothing here was run on it. |

**Sources:** code.claude.com/docs/en/mcp; learn.chatgpt.com/docs/extend/mcp, and Codex's `mcp_types.rs` and `mcp_cmd.rs` at `rust-v0.160.1`; Gemini CLI's `mcp-server.md`, `trusted-folders.md`, `settings.ts`, `envVarResolver.ts` and `mcp-client.ts` at `v0.71.1`; docs.grok.com/build/agents-window/mcp, and the user guide that ships with Grok Build 2.0.25; antigravity.google/docs/mcp.

## Skills and the rest

**Approved on 2026-12-23, with S1 to S6 decided as recommended. Skills are built, in [#47](https://github.com/stevethetechguy/asink-cli/pull/47).** What else should asink keep in step? The test: at least four of the five tools have it, and they don't already share one file. The decisions are [S1 to S6](#decisions-s1-to-s6).

| | Who has it | Answer |
|---|---|---|
| [Skills](#skills) | All five. All but Claude Code already read `.agents/skills/`. | **Build it:** one copy, for Claude Code |
| [Slash commands and prompts](#slash-commands-and-prompts) | All five, in different forms | Nothing to build: write a skill |
| [Ignore files](#ignore-files) | Two of the six forms | No |
| [Project instructions](#project-instructions) | All five | No sync needed: keep one `AGENTS.md` |
| Personal instructions, for every project | All five, each in its own place | Later (S5) |
| Rules for some paths only | Claude Code, Grok Build and Antigravity | No. An `AGENTS.md` in a subfolder does most of it. |
| Plugins and extensions | All five, each with its own format and marketplace | No. asink's packages are its answer to sharing. |

Marks as in [Permissions](#what-each-tool-supports). This part was read in docs and source on 2026-12-23. ST1 was run later that day.

### Skills

A skill is a folder with a `SKILL.md`: a name, a description, instructions, and any files they need. All five tools use this one format.

| Tool | Reads `.agents/skills/` | Reads `~/.agents/skills/` |
|---|---|---|
| Claude Code | **No:** only `.claude/skills/` (D, T in 2.1.357) | **No:** only `~/.claude/skills/` |
| Codex | yes (D, T in 0.180.0) | yes (D) |
| Gemini CLI | yes, in a trusted folder (D, S) | yes (D, S) |
| Grok Build, both forms | yes (D). The Terminal UI waits for folder trust, and didn't list one in a test, perhaps for that reason (ST3). | yes (D) |
| Antigravity | yes (D, T in the CLI) | yes (D) |

**So you write a skill once, in `.agents/skills/<name>/`, and asink copies it to `.claude/skills/<name>/`.** With `--global`, it does the same between the two home folders. You turn it on in `agents.toml`:

```toml
[skills]
copy = true
```

- **Why you turn it on.** A project may already have skills there, from elsewhere. One that asink refuses would otherwise stop every sync after an upgrade.
- **The copy** is the whole folder, so relative paths still work. `SKILL.md` gets asink's header inside its `---` block, as an agent's copy does. The fingerprint covers every file in the folder. You commit the copies.
- **Yours stay yours.** A skill in `.claude/skills/` with the same name and no header is an error, as for an agent. asink removes only its own copies.
- **Limits:** 1,000 files and folders and 16 MiB, for all of `.agents/skills/` together. So that a skill can't stall the check for what Claude Code would run or read, `SKILL.md` can have at most 20 of `$ARGUMENTS[` or `${CLAUDE_` left open on one line, and names such as `$1` at most 4 deep inside one another.
- **Links are refused:** inside a skill, a skill that is itself a link, and a link where its copy goes, even one to its own source.
- **Folders refused inside a skill:** `.claude-plugin`, which makes Claude Code load the skill as a plugin, with hooks and MCP servers (D), `.claude` and `.git`.
- **No `tools` list.** The other tools read the source itself, so asink can't keep a skill from them.

**Characters you can't see** are refused in `SKILL.md` and in a skill's other `.md` and `.txt` files, by the rule for an agent's text. So is a carriage return on its own. An agent may have one, written as `\r`, since its copies don't. A skill's scripts and other files may need one, so asink doesn't look there.

**What a `SKILL.md` may say.** Only `name`, `description`, `license`, `compatibility` and `metadata`, each on a plain line. Those come from the shared standard, and none gives a skill any power. Everything else is an error:
- **`allowed-tools` and `hooks`.** In Claude Code, the first lets a skill use tools without asking, and the second runs commands. A project's file never gives power.
- **A `` !`command` `` line.** Claude Code runs it when the skill loads. Grok Build's Terminal UI shows it to the AI as text.
- **`disable-model-invocation`.** Only Claude Code and Grok Build document it, so in the others the AI could still start the skill.

`$ARGUMENTS` gets a `note`: Claude Code and Grok Build's Terminal UI fill it in, and the others' docs don't mention it.

**Runner-up: a link from `.claude/skills` to `.agents/skills`.** It needs no copying, and Claude Code follows it (D). But git on Windows often checks a link out as a small text file, and then Claude Code finds no skill. And nothing would check the fields above.

**Known gap:** Grok Build reads both folders. The Terminal UI keeps one skill per name (D). The Agents Window might list it twice (ST2).

**Cost:** with 100 skills, a hook run takes about 115 to 150 ms, against 69 ms without `[skills]` (measured on one Mac).

### Slash commands and prompts

**No feature of its own. A skill is already a command you can run by name.**

| Tool | Run a skill by name | Its own command files |
|---|---|---|
| Claude Code | `/name` (D) | `.claude/commands/*.md`, the older form (D) |
| Codex | `$name` (D) | Custom prompts: deprecated in favour of skills, and home only (D) |
| Gemini CLI | Ask for it. Its docs show no `/name`. | `.gemini/commands/*.toml` (D) |
| Grok Build, both forms | `/name` (D) | The Terminal UI reads `commands/*.md` (D) |
| Antigravity | `/name` (D) | None in the docs read |

Writing command files too would mean a second format for the same text, in tools that are moving away from it. The cost: in Gemini CLI you ask for the skill in words.

### Ignore files

**Not planned.** Only two of the six forms have one:

| Tool | Keeping files from the AI |
|---|---|
| Gemini CLI | `.geminiignore` (D) |
| Grok Build, Agents Window | `.cursorignore`. It doesn't cover the terminal or MCP tools (D). |
| Grok Build, Terminal UI | No such file (D). A setting makes it skip what `.gitignore` lists (D). |
| Claude Code, Codex | None found in the docs read. Their own [permission settings](#files-such-as-env) can deny a file. |
| Antigravity | None found in the docs read |

An ignore file looks like protection, and in one of the two it's documented as partial. Rules for files are already "later" (P7).

### Project instructions

**No sync needed: keep one `AGENTS.md`.** The owner decided on 2026-12-23 to skip this if Claude Code reads it, and it does.

| Tool | Reads `AGENTS.md` | Evidence |
|---|---|---|
| Claude Code | Yes, from 2.1.277, if there's no `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the folder or above it | Docs, and tested in a trusted project with 2.1.357 |
| Codex | Yes | Docs, and tested with 0.180.0 |
| Antigravity | Yes | Docs, and tested in the CLI |
| Grok Build | Yes, once the folder is trusted | Docs. In an untrusted folder, the Terminal UI listed none (tested). A trusted one wasn't tested. |
| Gemini CLI | **Not by default.** Its docs name `GEMINI.md`, and a setting that adds other names. | Docs. Not tested. |

For Gemini CLI, set this once in `~/.gemini/settings.json`. The docs should say so, and asink doesn't write it:

```json
{ "context": { "fileName": ["AGENTS.md", "GEMINI.md"] } }
```

### What every synced thing must keep

These hold for agents today, and any new kind must keep them:

| # | Rule | Agents (built) | MCP servers, hooks, permissions, skills (designed) |
|---|---|---|---|
| I1 | There's one source, and you never edit a copy | yes | yes |
| I2 | asink changes and removes only what it wrote. Yours stays, even with the same name. The one exception is `asink import`, which replaces the files you choose, and saves them first. | yes, by header | By header where the file is asink's, by its command for a hook, by a record in a shared file |
| I3 | Check everything first. An error writes nothing. | yes | yes. A problem with MCP servers stops only the servers. Claude Code's command can still fail halfway, and the next sync finishes. |
| I4 | It means the same in every tool, or it's an error that names the fix | yes | yes. Permissions can accept a gap by name (P4). |
| I5 | Nothing looks stricter than it is | yes, with the gaps listed under [Security](#security) | yes |
| I6 | A project's file never gives power | yes | `allow`, MCP servers and a skill's `allowed-tools` are refused. Hooks are the exception: a project can define one, and it runs only behind the tool's own gate. |
| I7 | What runs a program or skips a question in every project changes only when you run asink by hand | n/a. Global agent copies do follow a hook, but they're only text. | yes. Global skill copies follow a hook too, for the same reason. |
| I8 | No secret is written | n/a | yes: names of variables only |
| I9 | A fresh clone works with no asink installed | yes | Skills: yes. Hooks need asink. The rest live at home. |
| I10 | `sync` prints each change, `check` finds what's out of date, and a second sync changes nothing | yes | yes |
| I11 | A project's sync never writes outside the project | yes | yes |
| I12 | If the tools already share a file, asink leaves it alone | n/a | `AGENTS.md`, and `.agents/skills/` itself |

### Decisions S1 to S6

Decided by the owner on 2026-12-23, each as recommended.

| # | Decision | Options | Chosen |
|---|---|---|---|
| S1 | Do we sync skills? | (a) Yes: write them in `.agents/skills/`, and asink copies them for Claude Code. (b) A link instead of a copy. (c) No. | **(a).** Four tools already read that folder. Cost: the copies show up in your commits. |
| S2 | What about skill fields that give power, or that only some tools follow? | (a) An error. (b) Copy them as they are. | **(a).** Cost: some skills from elsewhere need an edit first, or can't be copied. |
| S3 | Is it on by default? | (a) No, you add `[skills]`. (b) Yes. | **(a).** An upgrade never breaks a sync that works. Cost: two more lines to write. |
| S4 | Slash commands and ignore files? | (a) Neither. (b) Commands. (c) Ignore files. | **(a).** A skill is already a command, and too few tools have ignore files. |
| S5 | Personal instructions, for every project? | (a) Later. (b) Now. | **(a).** Most people already have those files, so asink would mostly find yours and stop. Cost: you keep them in step by hand. |
| S6 | When do we build skills? | (a) After MCP servers, before hooks. (b) After hooks. (c) After permissions. | **(a).** It's small, and reuses the agents' code. Cost: hooks wait a little longer. |

**Build order:** MCP servers, skills, hooks, permissions at home, permissions in a project.

### Before skills are built

| # | Check in the real tool |
|---|---|
| ST1 | **Answered** on 2026-12-23: Claude Code 2.1.357 reads `.claude/skills/`, and not `.agents/skills/`. It loaded a copy made by [#47](https://github.com/stevethetechguy/asink-cli/pull/47), asink's header included. |
| ST2 | The Agents Window lists a skill once, not twice, when both folders have it. |
| ST3 | **Answered for two:** Codex 0.180.0 and Antigravity's CLI read `.agents/skills/`. **Still open:** Gemini CLI, and Grok Build in a trusted folder. The Terminal UI didn't list the skill in the test's folder, perhaps because the folder wasn't trusted. |
| ST4 | Gemini CLI with the `context.fileName` setting, and Grok Build in a trusted folder, both read `AGENTS.md`. |

**Sources:** code.claude.com/docs/en/skills and /memory; learn.chatgpt.com/docs/build-skills, /custom-prompts and /agent-configuration/agents-md; Gemini CLI's `skills.md`, `custom-commands.md`, `gemini-ignore.md`, `gemini-md.md` and `skillManager.ts` at `v0.71.1`; docs.grok.com/build/agents-window/skills, /rules, /reference/ignore-file, /reference/permissions and /agent/security, and the user guide that ships with Grok Build 2.0.25; antigravity.google/docs/skills, /rules, /slash-commands and /customization-discovery.

## Importing agents

**Approved and built on 2026-12-23.** The [checks in the real tools](#checks-in-the-real-tools-for-import) are done. `asink import` takes the agents you already have in your tools' folders and puts them in `.asink/agents.toml`, so you don't retype them.

Marks as in [Permissions](#what-each-tool-supports): **D** docs, **S** source, **T** tested here, **?** unknown.

### The smallest first version of import

1. You run `asink init` as today. If it finds agents that aren't asink's, it ends with a note that names `asink import`.
2. `asink import` reads the agents in the folders of the tools in `config.toml`, and says what it found.
3. In a terminal, you check the ones asink should take over. Those that keep every limit are checked already.
4. asink saves each original in `.asink/imported/`, adds the agents to `agents.toml`, and replaces the originals with its copies.

`asink import --global` does the same for your home folder. An import never takes agents from one to the other.

```console
$ asink import
left out  .codex/agents/pr_explorer.toml: a name is lowercase letters, digits and hyphens. Change its name to pr-explorer there, then run asink import.
The agents you choose go in .asink/agents.toml, which you commit. Leave out any you want to keep private.
3 agents. 1 isn't checked, because importing it would change what it can do, or drop what may be a limit. Read its line first.
? Which agents should asink take over? (space to check, enter to confirm)
   [x] implementer  from .claude/agents/implementer.md, .codex/agents/implementer.toml
   [ ] researcher   would also get WebFetch; can read and use the web, so not in Codex; from .claude/agents/researcher.md
   [x] reviewer     can read and run commands, so not in Codex; from .claude/agents/reviewer.md
saved   .asink/imported/.claude/agents/implementer.md
saved   .asink/imported/.codex/agents/implementer.toml
saved   .asink/imported/.claude/agents/reviewer.md
updated .asink/agents.toml
wrote .claude/agents/implementer.md
wrote .codex/agents/implementer.toml
wrote .claude/agents/reviewer.md
wrote .gemini/agents/implementer.md
wrote .gemini/agents/reviewer.md
Your originals are in .asink/imported/. Delete it once the new copies work for you.
```

An agent you don't check, or that's left out, stays as it is and keeps working in its own tool. What an agent would lose comes first on its line, then what it would get, and its files last. So nothing a file can hold, such as a long name or hundreds of made-up fields, can hide it. An agent whose line would have more than 1,000 characters before its files is left out. A line wider than the terminal goes on several, since the checkboxes would cut it. asink counts columns for this, as a Chinese character takes two.

### What people have

| Tool | Files | Fields besides the name, description and instructions |
|---|---|---|
| Claude Code | `.claude/agents/**/*.md`, subfolders too. The `name` field counts, not the file's name (D). | `tools`, `disallowedTools`, `model`, `permissionMode`, `maxTurns`, `mcpServers`, `hooks`, `skills`, `memory`, `isolation`, `effort`, `color` and more (D) |
| Codex | `.codex/agents/*.toml`. The `name` field counts (D). | `model`, `model_reasoning_effort`, `features.*`, `skills.*` (D). `sandbox_mode`, `mcp_servers`, `approval_policy` and `web_search` do nothing there (T). |
| Gemini CLI | `.gemini/agents/*.md`, no subfolders, and not `_*.md` (S) | `kind`, `display_name`, `tools`, `mcpServers` or `mcp_servers`, `model`, `temperature`, `max_turns`, `timeout_mins` (D, S) |
| Grok Build, Agents Window | `.cursor/agents/*.md`. The name can come from the file's name (D). | `model`, `readonly`, `is_background` (D) |
| Grok Build, Terminal UI | `.grok/agents/*.md` (D) | `tools`, `readonly`, `hooks` and `isolation` limit it. `disallowedTools`, `permissionMode`, `maxTurns`, `capabilityMode` and `mcpInheritance` did nothing in the one way of running it that was tested. Its reader knows 27 fields (T). |
| Antigravity | `.agents/agents/<name>.md` or `<name>/agent.md`, and `~/.gemini/config/agents/` at home (D) | `tools`, `model`, `commandExecutionPolicy`, `excludeDefaultComponents`, `mainAgent`, `subagent`, `mcpServers`, `skills`, `hooks` and more (D) |

**What they write in practice.** Counted in four public collections on 2026-12-23. They're published agents, so people's own may differ.

| | 407 Markdown agents, for Claude Code |
|---|---|
| No `tools`, so no limits | 190 |
| A tool list that fits `can` | 172 |
| Fits, but lists a tool asink has no word for, such as `TaskList` | 5 |
| Would get more than its list | 4 |
| A name asink doesn't take | 2 |
| Frontmatter outside the plain form asink reads | 34, of which 31 are in one collection |

So 367 of 407, or 90%, would be checked already. The built code gives the same 367. The only fields used were `name`, `description`, `tools`, `model` and `color`. Of 179 Codex agents, 76 would be checked already, 101 not, and 2 left out for their names. 100 set `sandbox_mode = "read-only"`, and 75 `"workspace-write"` (IM9).

### What each field becomes

| Theirs | In `agents.toml` |
|---|---|
| `name`, `description`, the text | The same. Spaces at line ends go, as for every agent. |
| `model` | `model = { <that tool> = "..." }`. `inherit` is left out. |
| No `tools` in Claude Code or Gemini CLI, or only `*` | No limits |
| A tool list in Claude Code or Gemini CLI | `can`, from the table below, and `mcp` for a whole server, such as `mcp__github__*` or `mcp__github` |
| `readonly: true` in either of Grok Build's folders | `readonly = true` |

**A tool list always becomes `can`, never `readonly`.** `Read, Grep, Glob` is `can = ["read"]`. With `readonly = true`, the agent would also go to Grok Build, where it could use the web, which its list didn't allow.

| The list has | `can` gets | Why that's no more |
|---|---|---|
| `Read` | nothing: always there | Searching reaches no file that reading doesn't |
| `Edit` or `Write` | `edit` | Each can already change any file |
| `Bash` | `shell` | It can already run anything |
| `WebFetch` and `WebSearch` | `web` | One alone would gain the other, so that's a difference |
| `Agent`, or `Task`, its older name | `agents` (1.0.0) | It can already start any agent |

Gemini CLI's own names map the same way. Any other name of these words' tools still gives the word, and what's new is a difference: `NotebookEdit` alone, or `PowerShell` where there may be none. The older `MultiEdit` gives nothing in Claude Code now, so its line says `without MultiEdit`.

**An empty `tools` is left out.** In Claude Code it means no tools, and in Grok Build's `.grok/agents` every tool (T). So is a list with no name that asink knows, which Claude Code doesn't start (T).

**Everything else is said, never dropped in silence.** There are four cases:

| Case | Examples | What import does |
|---|---|---|
| **The agent can do no more than before** | In Claude Code, `color`, `effort`, `skills`, `memory`, `mcpServers`, or a tool with no word such as `TaskList`. In Codex, `sandbox_mode = "workspace-write"` or `"danger-full-access"` (IM9). | Checked. Its line says `without color`. |
| **It could do more, or loses a limit** | One web tool of two; one tool of an MCP server; no `Read`; `disallowedTools`; `permissionMode`; `hooks`, which may be a guard; `maxTurns`; `isolation`; `features.*` and `skills.*` in Codex; `tools` in Grok Build or Antigravity; **any field asink doesn't know** | **Not checked.** Its line says what it would get or lose. Checking it is your choice, one agent at a time. |
| **Its author may think it has a limit that it doesn't** | `Bash(git *)` or `Agent(worker)` in `tools`, which already allows every command, or every agent, in Claude Code, though `Agent(worker)` does limit a whole session run as that agent; `sandbox_mode = "read-only"`, or a value asink doesn't know, in Codex; `allowedTools` in Claude Code | **Not checked.** Its line says that it has no effect today, or for `Agent(worker)`, where it has one. For `sandbox_mode = "read-only"`, it also says how to get that limit: `can = ["read"]`. |
| **asink can't tell what it says** | YAML past the plain form, a field twice, an empty `tools`, a `readonly` that isn't just `true` or `false`, a tool list with a character asink doesn't expect, no name, a link, not UTF-8, a remote agent | Left out, with the reason and the fix |

The first case is a closed list for each tool (`HARMLESS`), so a field a tool adds later counts as a limit until asink knows it. `skills` is in Claude Code's list and not in Codex's, where it can hide some. Antigravity's is empty, and Grok Build's leaves out `skills` and `mcpServers`, since nobody has tested what they take away.

**Which tools it goes to.** An imported agent gets no `tools` if every tool in `config.toml` can take it. Otherwise asink writes the list for you: the tools that can enforce its limits, by the same `LIMITS` table `sync` uses. So the first `sync` after an import can't stop on a limit. A tool also stays out of the list if a file that asink leaves alone has the agent's name there, or is where its copy would go.

### What happens to the originals

They can't just stay. Tested with 0.18.0's code:
- **An original where asink's copy goes** stops every sync, and every hook reports it: "has no asink header".
- **An original with another file name,** such as `code_review.md` with `name: reviewer`, is worse. `sync` and `check` both say all is well, and Claude Code finds two agents named `reviewer`. It loads only one (D), which may be the old one.

| Option | For | Against |
|---|---|---|
| A. Leave them, and say what to delete | asink touches nothing of yours | Every sync fails until you've deleted each by hand, and the second case fails in silence |
| B. Replace them once you say yes | Least to clean up | In your home folder there's often no git to bring one back |
| **C. Save them first, then replace** (IM1) | You can always go back, and it works at once | A folder to delete later |

**The saved files** go to `.asink/imported/`, at the same path as before, byte for byte and with the same mode. No tool reads agents there. asink never deletes them, and never writes over one: if a different file is already there, that agent is left out. Each is on the disk (`fsync`), and read back, before anything is replaced. A link on the way there is an error, since a repository could commit one that makes the saved file the original itself, which would then have no copy.

**The order of writing,** so that stopping anywhere loses nothing. [`06-import-sequence.puml`](diagrams/06-import-sequence.puml) shows it.
1. Work out everything, and run `plan()` on the result. Any problem stops here, with nothing changed.
2. Save the originals, after the folder's `.gitignore`.
3. Write `agents.toml`.
4. For each original, read it again. If it changed, stop. If not, write its copy, or remove it if its file name differs. Then make the other changes.

The originals and `agents.toml` are also compared with what was read before step 2, since you may take a while to answer.

If it stops after step 3, `sync` gives the "no asink header" error for the originals in its way, and running `asink import` again finishes: an agent that's already in `agents.toml` with the same content only has its original replaced. An agent that starts unchecked does so again then, so check it again. When it stops, it looks whether any original is still in its place. If none is, only copies are missing, and it names `asink sync`, since import would find nothing.

### Private agents and git

**`.asink/imported/` is never for git.** asink puts a `.gitignore` holding `*` in it before anything else, so git ignores the whole folder, and your own `.gitignore` doesn't change (tested). Two things to do, which the docs say too:
- **Commit** `agents.toml` and the copies.
- **Delete** `.asink/imported/` once the new copies work. `git clean -x` deletes it too, so it isn't a lasting backup.

**A private agent would become a shared one.** If git ignores `.claude/agents/mine.md`, importing it puts its text in `agents.toml`, and in copies in every tool's folder, all of which you commit. So before the question, import prints one line (IM8):

> The agents you choose go in .asink/agents.toml, which you commit. Leave out any you want to keep private.

asink doesn't run git, or look at what git ignores. To share a private agent between your own tools, write it in `.asink/agents.local.toml` by hand. With `--global` there's no such line, since nothing there is committed.

### The same agent in several tools

| What import finds | What it does |
|---|---|
| The same name, text and limits in several tools | One agent, with each tool's model |
| **The same name, but something differs** | Takes the one from the first tool in the order Claude Code, Codex, Gemini CLI, Grok Build, Antigravity. The others stay as they are: asink leaves those tools out of the agent's `tools`, and says so. |
| An agent with limits that goes to Claude Code but not to Grok Build, where you use both | Grok Build reads `.claude/agents/` too, without all the limits (IT4). The line says so. If the agent wasn't in `.claude/agents/` before, that's something new it could do, so it starts unchecked. |
| Grok Build's two folders differ | Neither is taken from there |
| A name asink doesn't allow, such as `pr_explorer` | Left out, with a name that works. asink doesn't rename it, since other agents' text may mention it. |
| A name already in `agents.toml` or `agents.local.toml` | The same content: finishes the import, as above. If its `tools` leave this tool out, it's left out, and the line says to add it. Otherwise left out: rename one. |
| Two files in one tool with the same name | Both left out |
| Two tools' folders that a link makes one | An error, before anything is written: replacing one tool's original would replace the other's |
| A name over 64 characters | Left out, since its files' names must have room for it |

In the second row, nothing is overwritten and no question is needed. To join them later, delete the other file and edit `tools`. This row is also what happens when Claude Code's agent has a tool list and Codex's twin can't: Codex keeps its own.

### Agents that are left out

Each gets one line, `left out  <its file>: <why>. <the fix>`, with its first problem only, as for skills.
- **The limits are those of [Errors](#errors):** at most 20 lines, then one that says how many more there are, and 2,000 characters each.
- **They aren't an error.** The other agents go on, so these lines don't go through `refuse`, which raises. The exit code is 0 if the import went through.
- **What stops the whole import** does go through it: a problem in your own `agents.toml`, found before any question is asked, or one from `plan()`. Each problem gets its line, and the exit code is 1.
- **A bug in asink** exits with 70, as everywhere. The order of writing above still holds, so the originals are safe.

### In a terminal, and outside one

- **Nothing changes until you press enter.** Before the question, in a project, a line says that these go in a file you commit (IM8), and the next says how many agents there are and how many aren't checked, since a short window shows only some of them. You check one at a time: questionary's keys that check or swap all of them, `a` and `i`, are off. So Ctrl+C is the dry run, and there's no option for one.
- **Outside a terminal, or where an AI tool's variable is set,** import prints the same list, changes nothing, and exits 1 if there was something to import. It uses `by_hand()` and `ai_mark()`, as `asink approve` does.
- **Why an AI can't run it.** It replaces files you wrote, and an unchecked box is a decision about power. An AI can still get around this, or edit `agents.toml` itself. That's accepted already.
- **There's no `--yes`.** A script that needs one can write `agents.toml` itself.
- **`asink init` only prints a note** as its last line, such as `asink is set up in ~/shop. Found 6 agents that asink didn't make. To bring them in, run asink import.` It counts those import would offer. Its questions, and what it does in CI, stay as they are.
- **Without a `config.toml`,** import stops with the message `sync` has, which says to run `asink init`.

### Reading and writing the text

**Reading.** Python has no YAML reader. asink reads the plain form its skills code reads now: `name: value` on one line, in quotes if it needs them, plus a list. Anything else leaves the agent out, with the line's number. A guess could miss a limit that the tool sees. Codex's files are TOML, read by `load_toml`.

**Writing.** asink adds the new sections at the end of `agents.toml`, and changes no byte above them, so your comments and line endings stay.
- **Text goes in `'''`.** If it has `'''` or a form feed in it, it goes in `"""` with escapes, as Codex's copies do.
- **Checked before writing,** as for Codex's settings: the new file, read with `parse_agents`, must give your old agents unchanged plus exactly the new ones. So `agents = {...}` on one line, which can't be added to, is an error and not a broken file.
- **The rules for text are the ones `agents.toml` has.** What it refuses, import leaves out.
- **Characters you can't see are found in the original,** before `parse_agents` sees them, so the line number is the one in your file. For Markdown, that's the skills code's `_check_text` on the whole file, after a check that it's UTF-8. For Codex, it's `hidden_characters` on each value, since TOML can write one as an escape.

Tested with [#60](https://github.com/stevethetechguy/asink-cli/pull/60)'s code: the text of all 407 Markdown and 179 Codex samples came back exactly, but for spaces at line ends and blank lines at either end, and none was refused. So did made-up text with `'''`, `"""`, `\` and a form feed. Escape codes and U+2028 were refused.

### Threats to import

A cloned repository controls every file import reads there.

| Threat | What covers it |
|---|---|
| A link sends a read or a write out of the project | `_inside` and `_check_way`, with `.asink/imported` added to `PROJECT_PATHS`. An agent file that is itself a link is left out, at home too. |
| A file swapped while it's read, a pipe, or a huge file | `_contents`: one open, no link followed, regular files only, up to 1 MiB. At most 1,000 files in a folder, and 16 MiB in all. The new `agents.toml` must stay under 1 MiB. |
| Slow YAML or TOML | One line at a time, with the skills code's patterns. `load_toml` limits TOML. |
| A field hides from asink, so a limit is lost | The strict reader, and unknown fields count as limits |
| Text hidden from you, but not from the AI | Refused, as in `agents.toml` ([above](#reading-and-writing-the-text)) |
| A flood of problems | 20 lines at most, and one for each agent |
| A name, path or field adds lines or terminal codes to the list | `_safe`, `_named` and `shown`. Import never prints a description, an instruction or the value of a field it doesn't know. A tool's name from a list is printed, in quotes if it isn't plain. |
| **Injected text spreads from one tool to five** | **Nothing stops it,** as for any agent asink copies. You choose each one by name and path. The docs should say to read an agent from a project you didn't write before you import it. |
| A project's agent reaches your home folder | It can't: `--global` reads only your home folder |
| Your work is lost | Saved first, checked again before it's replaced, never overwritten |
| A link makes the place to save an original the original itself, or a file of yours | `save_place` refuses any link below `.asink/`, and a saved file that is the original |

### What it changes in asink

| Component | Responsibility | Interface | Depends on | Failure mode |
|---|---|---|---|---|
| Importer (`importer.py`, below `skills.py`) | Reads agents in the tools' formats, and works out what each becomes and what it would gain or lose. | `find_agents(root, tools)`, `added_text(root, text, agents)`, `save_place`, `saved`, `check_same` | Source reader, Path guard, the skills code's `FIELD`, `VALUE` and `_check_text` | An agent it can't read is left out and named. The others go on. |
| Command line | Asks, then makes the changes in order | `asink import [--global]` | Importer, Planner, Writer, questionary | One message, exit 1. Nothing is lost. |
| Planner | Takes agents that aren't on disk yet, and the originals it may replace | Two more arguments to `plan()` | as now | A wrong entry in the second would overwrite a file of yours. So only import passes it, and only files it has saved. |

- **The `GRANTS` and `LIMITS` tables,** and what tells asink's copies from yours, moved from `cli.py` to `source.py`, so `importer.py` can read them. `_check_limits` stayed.
- **What each tool's fields do** is in the tables at the top of `importer.py`: `HARMLESS`, `LOOSE_SANDBOXES`, `IGNORED`, `ENOUGH`.
- **Size:** 467 new lines of code, and 58 moved, against an estimate of 270. The tests are 728, against 370. No new dependency. Most of the extra is reading each tool's fields as IT1 to IT3 found them, and what to do when files share a name or a path. Non-blank and non-comment lines, docstrings included.

**Later, if people ask:**
- Agents in subfolders. The first version says how many it saw and didn't read.
- Text over several lines in YAML (`|` and `>`).
- Choosing between two versions of one agent.
- Importing skills, MCP servers, hooks or permissions.
- A warning in `check` when a file of yours has the same `name` as an asink agent, under another file name. It's a gap today, without import.

**First thing to break:** the list of fields that take nothing away. If a tool gives one of them a new meaning, import would lose a limit without unchecking the box. Read it again on each asink release.

### Decisions IM1 to IM9

Decided by the owner on 2026-12-23, and IM9 on 2026-12-24. IM1 to IM7 are as recommended, and IM8 is a fourth option the owner chose.

| # | Decision | Options | Chosen |
|---|---|---|---|
| IM1 | What happens to the originals? | (a) Save them in `.asink/imported/`, then replace them. (b) Replace them, with no copy. (c) Leave them, with instructions. | **(a).** Nothing is lost, and the tools work at once. Cost: a folder to delete later. |
| IM2 | An agent that would get more, or lose a limit? | (a) Offer it unchecked, with what changes. (b) Never import it. (c) Import it, with a note. | **(a).** You choose each one, knowingly. Cost: someone can check a box without reading it. (b) is stricter, but leaves out more than half of the Codex sample. |
| IM3 | The same agent differs between tools? | (a) Take the first tool's, and leave the others alone. (b) Ask which one. (c) Leave them all out. | **(a).** Nothing is overwritten. Cost: the other tools' versions stay out of asink until you join them. |
| IM4 | Should `asink init` offer it? | (a) A note at the end. (b) A question in `init`. (c) No mention. | **(a).** New users find it, and `init` stays simple. Cost: one more command to run. |
| IM5 | Can it run outside a terminal, or by an AI? | (a) It only shows the list. (b) A `--yes` option. | **(a).** It replaces your files. Cost: no scripted import. |
| IM6 | How do we read YAML? | (a) Only the plain form, with our own code. (b) Add PyYAML. | **(a).** It read 92% of the sample, with nothing new to trust. Cost: some people edit a line first. |
| IM7 | When do we build it? | (a) Next, before hooks step 2. (b) After hooks and permissions. | **(a).** New users meet this first. Cost: hooks steps 2 to 4 wait. |
| IM8 | An agent that git ignores, so it's private? | (a) Ask git, and offer it unchecked. (b) Ask git, and put it in `agents.local.toml`. (c) Don't look, and say so in the docs. (d) Don't look, and say it before the question. | **(d).** You know which are private, and asink never runs git. Cost: someone can miss the line. |
| IM9 | A Codex agent with a `sandbox_mode`, which does nothing there? | (a) Offer them all unchecked. (b) Start `workspace-write` and `danger-full-access` checked, `without sandbox_mode`. `read-only`, and any value asink doesn't know, start unchecked. | **(b).** The field does nothing in Codex 0.180.0 in any session mode, and only `read-only` was plainly meant as a limit. Cost: if Codex starts to apply the field, `workspace-write` would be a limit that an import drops, so check it on each release. |

### Checks in the real tools, for import

Run on 2026-12-23 in Claude Code 2.1.358, Codex 0.180.0 and Grok Build 2.0.25.

| # | Check | Found |
|---|---|---|
| IT1 | Codex: does an agent's `sandbox_mode = "read-only"` do anything? | **Answered: no.** Nor does `"workspace-write"`, in any session mode, nor do `mcp_servers`, `approval_policy` and `web_search`. `features.shell_tool = false` is a real limit, and `skills.*` can hide skills. |
| IT2 | Claude Code: how is `tools` read? | **Answered.** Empty, in any way, or a number: no tools. Missing, or `"*"`: every tool. Names count by case, those it doesn't know are ignored, and with none it knows, the agent doesn't start. What's in brackets is ignored: `Bash(git *)` gives all of Bash, and in `disallowedTools`, `Bash(touch *)` takes all of it away. `mcp__demo` is the whole server, and `mcp__*` none. `Tools`, `allowedTools` and `allowed-tools` do nothing. With `tools` twice, the last one wins. |
| IT3 | Grok Build's Terminal UI: every field an agent file can have | **Answered.** `tools`, `readonly: true`, `hooks` and `isolation` are limits. An empty `tools` is none, and nor is a `readonly` of `"true"`, `yes` or `true # note`. With `tools`, MCP servers stay on. `Bash(git *)` in a file in `.claude/agents/` gives no shell there, and `Bash` does, so where you use Grok Build, import's line says that it would get one. `disallowedTools`, `permissionMode`, `maxTurns`, `capabilityMode` and `mcpInheritance` did nothing in the one way of running it that was tested, so import treats them as limits. |
| IT4 | All five: a real agent of each, imported, still starts and keeps its limits | **Answered on 2026-12-24 in Claude Code, Codex and Grok Build.** Nine agents were imported, and each started with its text and its limits. Nothing was lost at 133 stopping points. Gemini CLI and Antigravity were checked against their docs only. Grok Build also ran an agent from Claude Code's copy without all its limits, so import says so. |

**Sources:** code.claude.com/docs/en/sub-agents; learn.chatgpt.com/docs/agent-configuration/subagents; geminicli.com/docs/core/subagents, and `agentLoader.ts` on Gemini CLI's `main`; docs.grok.com/build/features/subagents and /build/agents-window/subagents, and the user guide that ships with Grok Build; antigravity.google/docs/subagents. All read on 2026-12-23. The samples: `VoltAgent/awesome-claude-code-subagents` at `bb1ae62`, `VoltAgent/awesome-codex-subagents` at `89cb1ca`, `contains-studio/agents` at `a5a480c` and `wshobson/agents` at `dcc9d91`.

## 1.0.0

**Proposed on 2026-12-24.** Agents that start agents, the clearer errors, the docs page for open models and the line on Goose are built. The rest isn't. It holds what 1.0.0 promises and two designs: [agents that start agents](#agents-that-start-agents) ([#65](https://github.com/stevethetechguy/asink-cli/issues/65)) and [open-source tools](#open-source-tools).

**The owner's rule of 2026-12-25:** choose what's intuitive, the path of least resistance, and the less confusing. The coordinator applied it:

| Decided by the coordinator under that rule | Still proposed |
|---|---|
| AG1 to AG5, as recommended | [What 1.0.0 promises](#what-100-promises) |
| Q3: [`tools` keeps its name](#two-clearer-errors) | OS3, OS4 and OS6, until that work starts, except the Goose line in OS6, which goes in 1.0.0 |
| OS1, OS2 and OS7: Qwen Code, then OpenCode, one in each release after 1.0.0, and a docs page for open models in 1.0.0 | |
| OS5: a first `asink init` with no terminal always takes today's five tools | |
| Agent packages come in 1.1 | |

Marks: **D** from the tool's own docs, **S** read in its source, **T** tested, **?** not verified. All read on 2026-12-24. The tests used a pretend local model and a separate home folder, with no account.

### What it must do

| Dimension | Requirement |
|---|---|
| Functional | One agent can be limited and still start other agents. A new tool gets copies like the first five. |
| Never drop a limit silently | A tool that can't give or withhold what an agent asks is an error that names the tool |
| Existing files | The same `agents.toml` and `config.toml` give the same bytes in every file |
| Small | No new dependency, no new module, no new command |
| Scale | `ASSUMED`: as today, tens of agents and one person or a small team |
| Latency | `ASSUMED`: as today. One more folder to read on each sync. |
| Durability | As today: asink never overwrites a file you wrote |
| Constraints | `ASSUMED`: one maintainer, so each tool added is a table to check again on every release |

**Shape:** more rows in the tables asink has. The runner-up is a plug-in for each tool, so others could add tools without a release. It lost because a wrong limits row writes a copy that looks limited and isn't, so each row needs asink's own tests. It would also be an interface to keep stable from 1.0.0 on.

### What 1.0.0 promises

**Proposed for the owner on 2026-12-25.** The text, for the README or a page in `docs/`:

> **What won't break before 2.0.0**
> - **Your files.** An `agents.toml` or `config.toml` that works in 1.0.0 works in every 1.x, and means the same.
> - **Commands.** Every command and option keeps its name and what it does.
> - **Exit codes.** 0: all is well. 1: something needs you, and asink says what. 2: asink doesn't know the command or option, or you gave none. 70: a bug in asink. 130: Ctrl+C. Run by a tool, `asink sync --hook <event>` exits with 0 whatever is wrong in your files, and `asink hook` answers in the form that tool reads.
> - **Where copies go.** Each tool's copies stay in the folder they're in.
>
> **What may change in any release**
> - What asink prints. In scripts, use the exit code.
> - The exact text of the copies. A sync may rewrite them after an upgrade.
> - The files asink keeps for itself, and which Python versions it runs on.
> - What follows from a change in a coding tool. If a tool moves its folder, the copies move too. If it stops enforcing a limit, asink gives an error there, and never drops the limit.
> - What a security fix needs. The release notes will say so.
>
> **What a later 1.x may add**
> - Commands, options, sections, fields, words for `can`, and tools. You get a new tool only if you choose it.
> - An older asink doesn't skip what it doesn't know: it gives an error. In a project, it then changes nothing. In your home folder, it may still update the parts it does know. So upgrade everyone on a project before you use something new.

**Not kept yet:** "You get a new tool only if you choose it". A first `asink init` with no terminal takes every tool in `TOOLS`. That stays today's five, by OS5 (a). So the first new tool must also meet the three points in [How a new tool leaves existing projects alone](#how-a-new-tool-leaves-existing-projects-alone).

| Decision | Alternative | Why | Cost |
|---|---|---|---|
| Promise the formats, commands, exit codes and folders | Promise the copies' text too | The text has to follow five tools | Copies can show up in a diff after an upgrade |
| A limit a tool stops enforcing becomes an error, even in 1.x | Keep the file working, with a warning | asink's first rule is never to drop a limit silently | A tool's change can stop a sync that worked the day before |

#### Two clearer errors

Both are built, for 1.0.0.

1. **A name that a newer asink may know:** an unknown section, field, `can` word, tool or setting in `config.toml`. The error ends with one more sentence, `NEWER`, unless it has a better hint, as for a near miss or `[agent.x]`. That goes for the sections at home too, and for `--tools`.

   ```
   asink: .asink/agents.toml: unknown section 'packages'. Agents go in [agents.<name>] sections, ... If it's from a newer asink, run asink upgrade.
   ```

2. **`tools = ["Read"]` in an agent.** `tools` keeps its name (Q3), so this is the likely mistake. If the unknown name is a coding tool's own, one of those in `GRANTS`, or a word for `can`, the error is this one, once however many there are, and not the one above:

   ```
   asink: .asink/agents.toml: [agents.reviewer]: tools lists coding tools, such as claude-code. For what the agent can do, use can.
   ```

   `Bash(git *)` counts by its name before the bracket. Only an agent's `tools` gets it, not `--tools`, `config.toml` or the sections at home, which have no `can`.

The cost: in a hook's reply the AI sees the first sentence, and may run `asink upgrade` itself. That installs only asink's newest release from PyPI. On Windows, it installs nothing, and gives the command that does.

### Agents that start agents

**Built on 2026-12-25, for 1.0.0.** Before it, a limited agent couldn't start another one in Claude Code, since asink left `Agent` out of its list. A coordinator, which only hands out work, couldn't be written with limits.

#### The word

```toml
[agents.coordinator]
description = "Splits a task and hands out the parts"
can = ["agents"]          # reads, and starts other agents. No edits, commands or web of its own.
tools = ["claude-code"]
instructions = "..."
```

- `"agents"` is a fourth word, after `edit`, `shell` and `web`. It combines with them and with `mcp` in any way.
- It means every agent the tool offers there: yours, the tool's own and those you didn't write with asink.
- `readonly = true` and `can = []` still don't allow it.
- An agent with no limits is as it was.

#### Which tools can

A tool must do both: let a limited agent start agents, and withhold that from the others.

| Tool | Withholds it | Allows it, with the other limits kept | `can = ["agents"]` | Source |
|---|---|---|---|---|
| Claude Code | yes, with no `Agent` in `tools` | yes, with `Agent` in `tools`. Nested up to three layers by default. At the last one, Claude Code withholds it. | works | T, 2.1.358, on 2026-12-25. D: [sub-agents](https://code.claude.com/docs/en/sub-agents), [tools reference](https://code.claude.com/docs/en/tools-reference) |
| Gemini CLI | always | no. An agent can't start another, even with `tools: ["*"]`. | error | D: `docs/core/subagents.md`. S: `local-executor.ts` at `6506765` |
| Grok Build | with `readonly: true` | no. `readonly` is its one limit, and it refuses this too. | error | T, 2.0.25, on 2026-12-22 |
| Codex | takes no limited agent | no | error, as for any `can` today | [The limits table](#0160-the-new-fields) |
| Antigravity | takes no limited agent | no | error, as for any `can` today | the same |

So only Claude Code takes it today. Of the open-source tools below, Qwen Code (T), Kimi Code (T), OpenCode (S) and Kilo Code (S) could.

**In the tables:** `agents`, last in `WORDS`; in `GRANTS`, `Agent` for it in Claude Code, and an empty list in Gemini CLI; a new entry in `ASKS`, "agents"; and that entry, last, in `LIMITS` for `gemini-cli` and `grok-build`. Codex and Antigravity need nothing, since "no MCP" stops them first.

**The error,** for an agent with `can = ["agents"]` in a project with Claude Code, Gemini CLI and Grok Build:

```text
asink: .asink/agents.toml: [agents.coordinator]: Gemini CLI can't let an agent with limits start other agents, and Grok Build can't keep one off the web, so coordinator can't be held to can = ["agents"] there. Leave them out with tools = ["claude-code"]. Or to keep Gemini CLI, take "agents" out of can. Or delete the can line, which removes all of coordinator's limits. Without its own copy, Grok Build can still load coordinator's Claude Code copy, without all its limits.
```

It's in the form `_check_limits` gives every limit: the fixes that keep the limits come first, and the one that removes them all comes last. Taking "agents" out is offered only where it's all a tool lacks, and names the tools it would keep if others lack more. In `LIMITS`, "agents" comes last for each tool, since taking it out doesn't fix the others. So Grok Build's reason here is the web, not the word.

`_check_can`'s message lists the fourth word.

#### What a started agent can do

**It has its own limits, not its parent's.** A coordinator that can't run commands can start an agent that can. The tool's own general agent has every tool, your MCP servers included.
- Claude Code: T, 2.1.358. An agent held to reading started one that ran commands, wrote files and used an MCP server. The tool's own general agent could too.
- Qwen Code: T, 0.31.1. An agent held to reading started one with 19 tools, among them the shell, writing files and both MCP servers.
- Kimi Code: T, 2.11.0. The same, with 17 tools.

asink can't close this, because Claude Code, the one tool that takes the word, doesn't hold a started agent to its parent's limits. So `"agents"` is a wide permission, like `"shell"`, and the docs must say so.

[docs/agents.md](docs/agents.md#limiting-an-agent) and the accepted risks in [THREAT-MODEL.md](THREAT-MODEL.md#accepted-risks) say so. Your own `permissions.deny` rules in Claude Code do hold for a started agent (T).

#### Named agents only

Left for later. Claude Code reads `Agent(worker, reviewer)` only for a session's main agent. In an agent's own file it ignores the names, and allows every agent (T, 2.1.358). So asink would have to refuse the field in all five tools.

Kimi Code can do it (T): with `subagents: twin`, starting `coder` was refused. OpenCode and Kilo Code can too (S). If one of those is added, a field of its own, such as `starts = ["worker"]`, fits without changing what `"agents"` means. A word such as `"agents:worker"` would put a second syntax in `can`.

#### Import

| In a Claude Code agent's `tools` | Before | Now |
|---|---|---|
| `Agent`, or its older name `Task` | `without Agent`, checked | `can` gets `"agents"`. Nothing to report. |
| `Agent(worker, reviewer)` | `without` it, checked | Unchecked, as `Bash(git *)` is: it already allows every agent, unless a whole session runs as this agent, with `claude --agent` (T, 2.1.358), and this would allow every agent there too. With Grok Build in `config.toml`, its line adds `in Grok Build it starts no agents today, and would`. |
| Only `Agent` or `Task` | left out: no tool asink knew | Unchecked: it would also get `Read`, `Grep` and `Glob` |
| Neither | not allowed | the same |
| `disallowedTools` with `Agent`, and no `tools` | unchecked: it would lose that | the same |

- An agent already imported `without Agent` stays that way. Add the word by hand.
- An agent with `Agent` in Claude Code and the same limits in Gemini CLI now differs between them, so IM3 applies: the first tool's is taken, and the other is left alone.

#### Existing files

No copy changes, because no file has the word. An older asink stops with an error on it, and changes nothing.

#### Decisions AG1 to AG5

Decided by the coordinator under the owner's rule of 2026-12-25, each as recommended.

| # | Decision | Options | Chosen |
|---|---|---|---|
| AG1 | The word | (a) `"agents"`. (b) `"delegate"`. (c) A field, `start_agents = true`. | **(a).** A plain noun, and the same list as the other three. Cost: it can be read as "can edit agents". |
| AG2 | A tool that can't | (a) An error that names it. (b) Write the copy without it, with a note. | **(a).** It's asink's rule, and a coordinator that can't start agents is useless. Cost: the word works in one tool of five today. |
| AG3 | A started agent with fewer limits | (a) Allow it, and say so in the docs and threat model. (b) Also print a note on each `asink check`. (c) Refuse the word unless every agent in the file is limited. | **(a).** Cost: someone can miss it. (b) repeats a line about something you chose. (c) gives false comfort, since the tool's own general agent has no limits. |
| AG4 | Named agents | (a) Later, as its own field. (b) Now. | **(a).** Cost: a coordinator can start any agent until then. (b) would be an error in all five tools. |
| AG5 | When | (a) Before 1.0.0. (b) In 1.1. | **(a).** It's small, and it tests the promise's rule for new words. Cost: 1.0.0 waited for checks AT1 to AT3. |

**Checks in the real tools,** answered on 2026-12-25 with a pretend model and a separate home folder:

| # | Check | Answer |
|---|---|---|
| AT1 | Claude Code: with `tools: Read, Grep, Glob, Agent`, does the agent start another, and is it still refused edits, commands and MCP servers? Without `Agent`, is it refused? | **Yes to all** (2.1.358). `Task`, the older name, works the same. By default, agents nest three levels below the main session. |
| AT2 | Claude Code: does your `permissions.deny` hold for the started agent? | **Yes** (2.1.358), with the rules in your settings or the project's |
| AT3 | Grok Build's Terminal UI reads `.claude/agents/` too. What does `Agent` in `tools` allow there? | **It starts agents there too** (2.0.25), as `Task` does. The agent was refused edits and commands, and could still use an MCP server, as without the word. `Agent(worker)` started none, so import says that `Agent` would be new there. `_check_reach` stays as it is. |

### Open-source tools

#### What was found

| Tool | Licence | Active | Project folder for agents | Home folder | Format |
|---|---|---|---|---|---|
| [OpenCode](https://github.com/anomalyco/opencode) | MIT (S) | 2.6.7, 2026-12-22. 1.x, last 2026-11-17, still has three times the npm downloads. | `.opencode/agents/` (D, T) | `~/.config/opencode/agents/` (D) | Markdown, YAML header (T) |
| [Qwen Code](https://github.com/QwenLM/qwen-code) | Apache-2.0 (S) | 0.31.1, 2026-12-24 | `.qwen/agents/` (D, T) | `~/.qwen/agents/` (D) | Markdown, YAML header (T) |
| [Kimi Code](https://github.com/MoonshotAI/kimi-code) | MIT (S) | 2.11.0, 2026-12-23 | `.kimi-code/agents/` (D, T), `.agents/agents/` (D, T) | the same two in home (D) | Markdown, YAML header (T) |
| [Kilo Code](https://github.com/Kilo-Org/kilocode) | MIT (S) | 7.11.3, 2026-12-23 | `.kilo/agents/` (D) | `~/.config/kilo/agents/` (D) | Markdown, YAML header (D) |
| [Mistral Vibe](https://github.com/mistralai/mistral-vibe) | Apache-2.0 (S) | 3.2.9, 2026-12-23 | `.vibe/agents/` (D) | `~/.vibe/agents/` (D) | TOML (D) |
| [Cline](https://github.com/cline/cline) | Apache-2.0 (S) | 4.1.30, 2026-12-16 | `.cline/agents/` (D) | `~/.cline/agents/` (D) | `.yml` or `.yaml`, YAML header and text (S) |
| [Goose](https://github.com/aaif-goose/goose) | Apache-2.0 (S) | 1.64.0, 2026-12-17 | `.goose/agents/`, `.agents/agents/`, `.claude/agents/` (D, S) | the same three in home (S) | Markdown, YAML header (D) |
| [OpenHands](https://github.com/OpenHands/OpenHands) | MIT (S) | 1.60.0, 2026-12-24 | `.agents/agents/`, `.openhands/agents/`, in its SDK (D). In the app: ? | the same two in home (D) | Markdown, YAML header (D) |
| [Crush](https://github.com/charmbracelet/crush) | FSL-1.1-MIT: not open source until it turns into MIT (S) | 1.2.1, 2026-12-24 | none: its agents are built in (S) | none (S) | none |

| Tool | Can one agent be limited? | Reads other tools' agents | Skills | MCP settings | Hooks that can run `asink sync --hook` |
|---|---|---|---|---|---|
| OpenCode | Yes, to exact tools (T, 1.19.6 and 2.6.7). Not to MCP servers by name: `github_*` also matches a server `github_x` (S). It overrides your own rules: [below](#opencode). | no (S) | `.opencode/`, `.claude/`, `.agents/skills/` (D) | `opencode.json` (D) | None. Only plugins in JavaScript or TypeScript (D). |
| Qwen Code | Yes, to exact tools (T). Not to a whole MCP server: `mcp__demo__*` gave nothing, and only full tool names work (T). | no (`.claude/agents/`: T; others: S) | `.qwen/`, `.agents/skills/` (D) | `mcpServers` in `.qwen/settings.json` (D) | `SessionStart`, `PostToolUse` in `.qwen/settings.json`. At home: T. In a project, only once you trust the folder (T). |
| Kimi Code | Yes, to exact tools, whole MCP servers and named agents (T) | `.agents/agents/`, Antigravity's (T) | `.kimi-code/`, `.agents/skills/` (D) | `.kimi-code/mcp.json` (D), at home T | At home only, in `~/.kimi-code/config.toml` (D; `SessionStart` T) |
| Kilo Code | Yes, in OpenCode 1's form, with the same override (S) | no (S) | `.kilo/`, `.claude/`, `.agents/skills/` (D) | `kilo.json` (D) | ? |
| Mistral Vibe | Yes, `enabled_tools` narrows the session's (D). Not run. | no (D) | `.vibe/`, `.agents/skills/` (D) | `mcp_servers` in `config.toml` (D) | `session_start`, `post_tool` in `.vibe/hooks.toml` (D) |
| Cline | Yes, `tools` filters the built-in ones (S). Not run. MCP servers: ? | no (S) | `.cline/`, `.agents/skills/` (D) | `~/.cline/data/settings/` (D) | Scripts in `.cline/hooks/` (D). Which event fits: ? |
| Goose | **No.** It reads only the name, description and model (S, and T: the limits had no effect). | **`.claude/agents/` and `.agents/agents/`** (D, S) | `.agents/`, `.claude/skills/` (D) | its own config (?) | `SessionStart`, in a plugin folder `.agents/plugins/<name>/` (D) |
| OpenHands | Yes, in its SDK: `tools`, by its own names (S). In the app: ? | `.agents/agents/`, Antigravity's (D) | `.agents/skills/` (D) | per agent (D). In the app: ? | per agent (D). In the app: ? |
| Crush | No agent files (S) | no (S) | `.crush/`, `.claude/`, `.agents/skills/` (S) | `crush.json` (?) | It has hooks (S). Which event fits: ? |

**Where it comes from:**
- **Source and docs in each repository, at:** OpenCode `16cf4be`, Qwen Code `2c4f804`, Kimi Code `b34cf0d`, Kilo Code `d2870f2`, Mistral Vibe `41cad90`, Cline `9989d14`, Goose `250d77d`, OpenHands `b2060e8`, with its `software-agent-sdk` and `docs` repositories, and Crush `1cda8eb`. Releases, licences and downloads: GitHub and npm.
- **OpenCode:** `packages/core/src/config/plugin/agent.ts`, `permission.ts`, and the docs under `services/site/src/docs/content/`.
- **Qwen Code:** `docs/users/features/sub-agents.md`, `skills.md`, `hooks.md` and `mcp.md`; `subagent-manager.ts`, `agent-core.ts`.
- **Kimi Code:** `docs/en/customization/agents.md`, `skills.md`, `hooks.md` and `mcp.md`.
- **Kilo Code:** `custom-subagents.md`, `cli.md`, `config/agent.ts`, `subagent-permissions.ts`.
- **Mistral Vibe:** its built-in `vibe` skill (`SKILL.md`), `agents/models.py`, `vibe_schema.py`.
- **Cline:** `docs/getting-started/config.mdx`, `docs/features/subagents.mdx`, `configured-agent-config.ts`, `runtime-builder.ts`.
- **Goose:** `custom-agents.md`, `hooks.md`, `sources.rs`, `summon.rs`.
- **OpenHands:** `sdk/guides/agent-file-based.mdx`, `overview/skills.mdx`, `subagent/registry.py`.
- **Crush:** `internal/config/config.go`.

#### Tools that already read asink's copies

- **Goose reads `.claude/agents/` and drops the limits there** (T, 1.64.0: an agent held to reading ran a command and wrote a file). An agent that's read-only in Claude Code isn't in Goose. That's worse than the Grok Build gap, and it's there today. asink can't stop it. `docs/agents.md` says so, next to the Grok Build gap, and so does the threat model:

  > Goose reads `.claude/agents/` too, and ignores the limits there. An agent that's read-only in Claude Code can edit files and run commands in Goose, as one did when we tested Goose 1.64.0.

- **Goose, Kimi Code and OpenHands read `.agents/agents/`,** where asink writes Antigravity's copies. Those are never limited, so no limit is lost. Choosing Antigravity already gives these three your unlimited agents. Kimi Code started one (T).
- Goose takes `model: inherit` in a copy as a model's name (T, 1.64.0).

#### Which first

**Qwen Code first, then OpenCode.**

| | Qwen Code | OpenCode | Kimi Code, the runner-up |
|---|---|---|---|
| For it | The same shape as Gemini CLI. Limits exact. Hooks like Claude Code's. | By far the most used: about 20 million npm downloads a month, against 1.3 million each for the other two | The best limits of all, and named agents |
| Against it | `mcp` is an error there | A form of its own, an override to accept, and no hooks | It ignores `model` (D), so asink would have to refuse one for it. No hooks in a project. |
| Code (an estimate) | 50 to 80 lines | 130 to 220 lines, and a plugin if it syncs by itself | 60 to 90 lines |
| Tests (an estimate) | 100 to 150 lines | 200 to 300 lines | 100 to 150 lines |

Kilo Code could follow OpenCode, since it takes OpenCode 1's form. Goose and OpenHands need no code, only docs. Crush has nothing to sync.

#### Qwen Code

| Table | Entry |
|---|---|
| `MARKDOWN_FOLDERS` | `qwen`: `.qwen/agents` |
| `TOOLS` | `qwen-code`: "Qwen Code", `["qwen"]`, `[".qwen/settings.json"]` |
| `HOOK_FILES` | `.qwen/settings.json`: `SessionStart`, and `PostToolUse` with `write_file\|edit` |
| `GRANTS` | read: `read_file`, `list_directory`, `glob`, `grep_search`. edit: `edit`, `write_file`, `notebook_edit`. shell: `run_shell_command`. web: `web_fetch`, `web_search`. agents: `agent`. |
| `LIMITS` | `("some MCP",)` |
| `render_markdown`, `_limits` | A YAML list, as for Gemini CLI, with no `kind`. Never an empty list, which means every tool there (D). `can = []` still lists the reading tools. |
| Import | `HARMLESS`, `IGNORED`, `ENOUGH`, `EVERY`, `DOES`, `MCP_TOOL`, `TOOL_NAME` and `TOOL_NAMES` |

Tested on 0.31.1 with a copy in asink's form, header included:
- it was offered only its reading tools;
- calls to the shell, to write a file, to start an agent and to an MCP tool were refused;
- with a rule of your own that denies a file or a command, the rule still held;
- `model` was used.

#### OpenCode

**Which form.** OpenCode 1 and 2 read the same folder and take limits in different fields.

| Copy | In 1.19.6 | In 2.6.7 |
|---|---|---|
| Version 1's `permission`: deny `"*"`, then allow the reading tools | only those (T) | only those (T) |
| Version 2's `permissions`, the same | **no limits: it got the shell, writing and MCP servers** (T) | only those (T) |
| Version 1's `permission`: deny each tool by name | only the reading tools (T) | the reading tools, and `execute` and `question` too (T) |

So asink would write version 1's form, though version 2 calls it deprecated. The third row shows why a list of what to deny isn't safe: a later release adds tools.

**The catch.** The last rule that matches wins, and an agent's come after your own. With `read` allowed in the copy, an agent read a file that the user's global settings denied (T, both versions). Allowing the shell would override a denied command in the same way (S). No other tool asink writes for is known to do this. asink would be limiting an agent and, in the same line, loosening your own rule for it.

**Syncing.** OpenCode runs no command at session start. Copies update when another tool's hook, `asink watch` or you run a sync. A plugin would be JavaScript that asink writes and keeps up to date.

#### How a new tool leaves existing projects alone

Copies and hooks follow `config.toml`, so an existing project gets neither. Three places need care:
1. **`.gitignore`.** For a project with local agents, asink writes a line for every folder in `MARKDOWN_FOLDERS`, chosen or not (T, at `446c187`). A new folder there would change `.gitignore` on the next sync. The line for a new tool must wait until it's chosen. The first five stay as they are.
2. **The first `asink init`.** With no terminal, it chooses every tool in `TOOLS`. It must keep choosing the first five (OS5). In the checkboxes, a new tool starts unchecked.
3. **The Windows link check.** `PROJECT_PATHS` has every folder, so a network link at `.qwen` would become an error in a project that doesn't use it. It should look at a new tool's folder only if the tool is chosen, or was.

At home, MCP servers, hooks and permissions go to every tool in `config.toml`. The first release for a new tool would cover agents, skills and the sync hook. A hook or a permission rule that would reach it is an error that names it, since those are limits. An MCP server isn't a limit, so that's a note.

Skills need no code: every tool in the table reads `.agents/skills/`, from its docs, or its source for Crush.

#### Open models

**asink needs no code for them. A docs page is enough.**
- `model` already takes any name for each tool but Antigravity, such as `model = { opencode = "ollama/<name>" }` once OpenCode is added.
- Which server a name leads to is the tool's own setting, often with a key or an address. asink stays out of it, as it does for the five.
- The page, [docs/open-models.md](docs/open-models.md), shows how to point each tool at a local model, and says that asink doesn't check that a model exists.
- It says one more thing: a limit holds whatever the model, because the tool enforces it, but a small model may follow an agent's instructions less well.

It's for 1.0.0, and covers the tools asink has. Its connection settings were checked against a stand-in for Ollama's API, with no real model (OT5).

#### Decisions OS1 to OS7

OS1, OS2, OS5 and OS7 are decided by the coordinator under the owner's rule of 2026-12-25, as recommended. OS3, OS4 and OS6 stay proposed until that work starts, except the line on Goose in `docs/agents.md`, which goes in 1.0.0.

| # | Decision | Options | Recommended |
|---|---|---|---|
| OS1 | Which tools | (a) Qwen Code, then OpenCode. (b) OpenCode first. (c) Kimi Code first. (d) None. | **(a).** Qwen Code proves the path for a sixth tool at the least cost. Cost: the tool most people use comes second. (b) reaches them sooner, but starts with the hardest one. |
| OS2 | When | (a) After 1.0.0, one in each release. (b) Qwen Code before it. (c) Both before it. | **(a).** A tool only adds, so it can't break the promise. Cost: 1.0.0 has no open-source tool. (b) costs about one more release before 1.0.0. |
| OS3 | OpenCode's override of your own rules | (a) Take limited agents, and say it in the docs. (b) Refuse limited agents there, as in Codex. (c) Write a list of what to deny. | **(b), at first.** asink shouldn't loosen a rule you set. Cost: only agents without limits go there. (a) is more useful, and can come later without breaking a file. (c) let two tools through in the test. |
| OS4 | Syncing in OpenCode | (a) No hook, and `asink init` says so. (b) A small plugin that asink writes. | **(a).** Cost: with OpenCode alone, you run `asink sync` or `asink watch`. (b) puts code in a second language into every project. |
| OS5 | Tools chosen by a first `init` with no terminal | (a) Always the first five. (b) Every tool asink knows. | **(a).** Cost: a fixed list to explain. (b) would put `.qwen/` in new projects of people who never heard of it. |
| OS6 | Goose | (a) Say in the docs that it drops limits. (b) Make a limited Claude Code agent an error or a note. | **(a).** asink can't know who runs Goose. Cost: a gap that only the docs close. |
| OS7 | Open models | (a) A docs page. (b) Provider settings in `agents.toml`. | **(a).** Cost: you set up each tool's provider yourself. (b) would bring addresses and keys into asink. |

With OS3 (b), OpenCode is smaller than the estimate above: about 60 to 90 lines. It needs its own entry in `ASKS`, since the reason isn't that OpenCode can't limit an agent: "limit {one} without overriding your own permission rules".

**Checks before each is built:**

| # | Check | What it changes |
|---|---|---|
| OT1 | Qwen Code: what does it do with the reply of `asink sync --hook`, and does it show an error to you or the AI? | The reply's form for `qwen-code` |
| OT2 | Qwen Code: do a project's hooks run once the folder is trusted? | Whether a project syncs by itself, or needs the home hooks |
| OT3 | Qwen Code on Windows: how does it start a hook? | The [Windows](#open-questions) row |
| OT4 | OpenCode: does an agent with `mode: subagent` and no limits follow your own rules in 1 and 2? | OS3 (b) |
| OT5 | **Answered on 2026-12-25** in Claude Code 2.1.358, Codex 0.180.0 and Grok 2.0.25, against a stand-in for Ollama's API. No real model was run. | The docs page |
| OT6 | **Answered on 2026-12-25** in Goose 1.64.0: with a limited copy in `.claude/agents/`, the agent ran a command and wrote a file | OS6's wording |

### What breaks first

**First thing to break:** the limits tables, as today, now for more tools that release every few days. Qwen Code's tool names are the ones to check on each asink release.

**Only the words in `03-data-model.puml` change.** No part, flow or file model is new. `01-context.puml` would name the new tools once they're built.

## Decision record

The rows marked hooks D1 to D7 were decided by the owner on 2026-12-21, one by one, each as recommended. The other hooks rows came with the approval of the design. The rows marked P1 to P9, who can loosen a permission rule, `cwd`, F1, M1 to M8, S1 to S6, H1 to H5 and IM1 to IM8 were decided on 2026-12-23, and IM9 on 2026-12-24.

| Decision | Chosen | Alternatives | Rationale | Cost accepted |
|---|---|---|---|---|
| Program shape (changed 2026-12-23, with [#42](https://github.com/stevethetechguy/asink-cli/pull/42)) | A few modules that import in one direction, standard library plus questionary | One module, as it was until then; more dependencies | `cli.py` had passed the size set for revisiting it, and hooks and MCP servers would add more. Installs stay fast, and there's still little to trust. | Contributors read several files, and `git blame` needs `-C` across the move |
| What triggers a sync | The tools' own hooks, plus `asink watch` | A background service | No service to install or supervise. Errors reach the AI, which can fix them. | Each tool's hook protocol to track. Some tools show hook output only to the AI. |
| Where copies live | Committed to the repository | Generated on install or checkout | A fresh clone works in every tool with no asink installed | Copies show up in diffs and reviews |
| Telling asink's files from yours | A header line with a fingerprint in each copy | A manifest of generated files | The copy carries its own proof, with no second file to lose or merge | A header in every copy. A copy whose header is removed counts as yours. |
| Order of work | Plan everything, check everything, then apply | Write as you go | A problem found anywhere means nothing is half done | Every copy folder is read on every run |
| Errors in hooks | Reply with JSON and exit 0 | Fail the hook, or block the tool | Never blocks your work, and the AI sees the problem and can fix it | A problem can go unseen where a tool shows hook output to no one. `asink check` in CI is the backstop. |
| Symlinks in a project | Refuse any change or read that a symlink takes out of the project, or into `.git` | Follow them | A cloned repository controls its symlinks, so following one lets it write anywhere | A deliberate symlink out of a project is refused. Home mode allows symlinks, for dotfiles. |
| Writing values into YAML and TOML | JSON strings | A YAML library | No dependency, and both formats read JSON strings back exactly | Quoted descriptions look unusual |
| A missing `config.toml` | An error | Guess every tool | asink never guesses which tools you use | One more step for a new clone without it |
| Permissions (0.16.0) | A closed vocabulary, `can` = edit, shell, web, and from 1.0.0, agents, translated per tool | Raw frontmatter per tool; Claude's tool names everywhere | Only a closed vocabulary lets asink check whether a copy weakens anything, and it keeps arbitrary keys out of copies | Coarse: no per-command or per-path rules |
| How a limit is written (0.16.0) | Exact allowlists | Denylists | A tool a later release adds is withheld, not granted | Restricted agents lose tools outside the words, such as `TodoWrite`. From 1.0.0, `Agent` has a word. |
| A limit a tool can't enforce (0.16.0) | An error that names the fix | Skip the tool; warn | Loud, one code path, and `agents.toml` says exactly where each agent goes. Skipping Grok would expose the Claude copy to it. | Restricted agents need `tools` lists whenever Codex or Antigravity is in `config.toml` |
| What `readonly` and `can` cover (0.16.0) | MCP servers too: only those `mcp` names | Each tool's own tools only; check the machine for configured servers | One line means the same in every tool, and `check` gives the same answer on every machine | Codex and Antigravity take only agents with no limits. Antigravity loses the `readonly` agents 0.15.0 gave it. |
| Meaning of `readonly` (0.16.0) | Each tool's read-only mode | Exactly `can = []` | Keeps 0.15.0's copies for Claude Code, Gemini CLI and Grok Build, and keeps Grok Build in | Whether a `readonly` agent can use the web differs per tool |
| Grok Build's `readonly` with two known gaps (0.16.0, 2026-12-22) | Keep Grok Build in the limits table, and document both gaps | Take only agents without limits there | `readonly` refused every edit, command, MCP call and subagent the agent tried itself. Leaving Grok Build out wouldn't help: it would still load the Claude Code copy, without all its limits. | A `readonly` agent can message an unlimited one, which may act. A `readonly` agent that goes only to Claude Code can use your MCP servers in Grok Build. |
| The Agents Window (0.16.0) | Test it before relying on it. T2 showed that `readonly` refuses edits, commands and MCP calls in the desktop app, so nothing changed. | Ship on an assumption; treat it as unable to withhold MCP | A 5-minute test settled it, and the limits table stands as designed | A manual test before release. The cloud view is still untested. |
| How models are set (0.16.0) | A per-tool table in each agent | Tiers mapped in `config.toml`; one value for every tool | No change to `config.toml`, which `init` rewrites. Each tool's value is in plain sight. | The table repeats across agents |
| Grok Build's model (0.16.0) | One value for both copies | A key for each form | `config.toml` names tools, not forms | The value must be valid in both catalogs (assumed) |
| MCP servers (0.16.0) | Names only, from every file | Definitions in `~/.asink/agents.toml` | No file asink writes can start a program. Claude Code starts agent-file servers with folder trust alone, a weaker gate than `.mcp.json`'s per-server approval. | Servers are set up in each tool's own settings |
| `mcp` without limits (0.16.0) | An error | Allow it | Without limits, the agent already has every server | `mcp` needs `readonly` or `can` |
| `_` in server names (0.16.0) | An error only for agents that go to Gemini CLI | Refuse `_` everywhere | Doesn't charge other tools for Gemini CLI's limit | One more limits row, resting on a reading of Gemini CLI's code |
| The quick start's example (0.16.0) | A plain agent | The `readonly` reviewer | The first sync works whatever tools you chose | `readonly` is explained in [docs/agents.md](docs/agents.md) |
| The field's name (0.16.0) | `can` | `allow`, `permissions` | Reads as a sentence. `allow` suggests rule syntax asink doesn't take. | An unusual name |
| Release order | 0.15.1, then 0.16.0, then MCP servers (M8), then skills (S6), then hooks, then packages (owner's decision) | Hooks first; the Windows fix held for hooks, or before 0.15.0 | Hooks reuse 0.16.0's words and strict rule, and both change `parse_agents`. The Windows fix is small, and needn't wait for hooks. | Hooks wait for 0.16.0. 0.15.0 was released with the Windows gap, which 0.15.1 closes. |
| Hook phases (Hooks) | Phase 1 is only what all six forms do one to one | Build each moment where most tools have it, with errors for the rest | Nothing in phase 1 rests on a workaround | Edit gates can't see the path, and MCP gates can't see the server, until phase 2 |
| Where hooks are written (Hooks, D1, decided 2026-12-21) | `[hooks.<name>]` sections in `agents.toml` and `~/.asink/agents.toml` | `.asink/hooks.toml` | One file, and one parser with its strict rules. An older asink stops at the unknown section rather than ignoring hooks. | `agents.toml` also holds what runs code. Packages bring no hooks in their first release. |
| Local hooks (Hooks) | Not allowed | `[hooks]` in `agents.local.toml` | Their entries would land in committed settings files, different on each machine | A hook for your machine only goes in `~/.asink/agents.toml`, and runs in every project |
| Who keeps hook entries current (Hooks, D2, decided 2026-12-21, amended 2026-12-22) | `asink sync` and `init`, run by hand, add, update and remove all of asink's entries. In a project, the sync hook and `watch` only update and remove. Global entries change only through `asink sync --global` or `asink init --global`, run by you. | `asink init` only; the sync hook adding too; the sync hook updating global entries | A changed hook gets its new command at the next sync. A folder trusted for its sync hook never gains a hook through it (F8). The asink a session runs could be a project's own, so it never writes what every project runs. | One `asink sync` by hand after writing a hook, and `asink sync --global` after every change to a global hook, whose gates block until then. sync puts back a sync entry you took out. |
| How asink knows which tool called (Hooks) | Named in the command, from the file the entry is in | Read stdin alone; environment variables | Claude Code's and Codex's inputs share field names, so stdin alone can't always tell them apart. A terminal can leak `CURSOR_VERSION`. | One command per tool, so Grok Build sees two entries: the next row |
| Grok Build running Claude Code's entry (Hooks) | Claude Code's entry stands aside only on a top-level `cursor_version` or camelCase `hookEventName` string, and runs its hooks otherwise | Four marks, looked for anywhere; act as Grok Build when `grok-build` isn't in `config.toml` | Each hook runs once in Grok Build, and nothing the AI writes, or a generic key Claude Code might add, switches off Claude Code's gates (F6) | If a Grok form loses both marks, hooks run twice there |
| A review that sees only `asink hook` (Hooks, D6, decided 2026-12-21, **replaced by H1**) | A fingerprint in each command, checked again at run time: 256 bits over the hooks and the raw bytes of every file in `.asink/hooks/`, with no symlinks or compiled Python there | asink's own trust list in `~/.asink/` | Codex reviews and Gemini CLI warns on every change there, and a changed file there never runs under an old approval. No state outside the repository. | Codex asks again after every change. A `.gitattributes` line. Code a hook loads from outside `.asink/hooks/` isn't covered. |
| Gates where asink's own failure goes ahead (Hooks, D3, decided 2026-12-21) | Allowed in Codex, Antigravity, and Gemini CLI on Windows, with a deadline, `check`'s notes, and Codex's `onFailure` once released | Refuse `before-tool` hooks there | Refusing pushes people to a direct hook, which fails open on any error. asink's fails open only when asink can't run. | If asink can't start there, the call goes ahead |
| How a gate blocks in Codex on Windows (Hooks, D3, amended 2026-12-22) | Exit 0 and a JSON deny | Exit 2, with Codex 0.174.0 as the minimum; no `before-tool` hooks for Codex there | Codex runs hooks through PowerShell, whose `-Command` turns exit 2 into 1, and Codex before 0.174.0 doesn't put it back. In its source, 0.160.1 and 0.179.0 both block on the JSON at exit 0. | Codex's answer differs by system, and rests on its source until T12 |
| How a hook's program is given (Hooks, D7, decided 2026-12-21) | `run`, a list: the program, then its arguments, with no shell, and the tool's input only on stdin | A string split into words; a string run by a shell | The same on every system, with nothing to quote, and nothing for an input to inject into | No pipes or `&&` in `run`: put them in a script |
| Finding a hook's program (Hooks) | Absolute PATH entries only, never the current folder | `shutil.which`; the system's own lookup | Both search the current folder on Windows, and follow relative entries everywhere (F1) | A program reachable only through a relative PATH entry isn't found |
| asink in global entries (0.15.1 and Hooks, decided 2026-12-22) | Its interpreter's absolute path, with `-I -m asink`, written for each tool's shells, for sync and hook entries alike | A bare `asink`; `-E -P`, as #33 merged with; refusing any path with a space | Nothing in a project's folder can stand in for asink. `-I` also turns off the user site-packages, whose place `PYTHONUSERBASE` sets. One form for both kinds of entry. | `PYTHONEXECUTABLE`, `__PYVENV_LAUNCHER__` and `OPENSSL_CONF` can still make that Python run other code ([Python's environment](#pythons-environment)). `pip install --user` isn't supported for global hooks: use uv or pipx. On Windows, a path that needs quotes leaves the entries only PowerShell and Git Bash run with asink by name, without `-I`, and sends Codex's through cmd.exe. A path no command can hold for a tool is an error. |
| How a script answers (Hooks) | One JSON object on stdout, or exit 2 with the reason on stderr, read strictly: known keys, non-empty strings, one object | JSON only; reading values for truth | One shape in every tool, Claude Code hooks move over unchanged, and `{"block": null}` can't read as nothing to say (F7) | Scripts must be exact |
| What asink answers (Hooks) | A block, or nothing | Pass a script's "allow" through | No hook can skip a prompt you'd otherwise see | none: each tool's own rules stay in charge |
| A deadline on asink's run (Hooks) | 3 s for asink's own work plus the scripts' timeouts, one writer, and limits checked before reading | A timer on scripts only | One instant command made asink run past the tool's timeout, which opens three tools (F5) | A large `.asink/hooks/` folder is refused |
| Maximum timeouts (Hooks) | 600 s for every tool, until measured. An entry over it is a strict-rule error. | Ignore the maximums | A tool that silently capped a timeout would stop asink early, and three tools let the call through then | A hook's `timeout` stops at 590 |
| Turn-end repeats (Hooks, D5, decided 2026-12-21) | At most once in a row | Each tool's own limit | Every form gives the flag this needs, and two forms' limits aren't documented | A hook that wants several rounds gets one |
| Hooks for one agent (Hooks, D4, decided 2026-12-21) | Later | Phase 1, for Claude Code and Grok's TUI, an error elsewhere | Only two of six forms take hooks in an agent's file | A hook can't follow one agent yet |
| Running a script (Hooks) | Stdin, stdout and stderr through temporary files, its own process group, stopped whole at its timeout | Pipes | A process the script leaves behind can't keep asink waiting, and nothing writes to the tool's pipe | Three temporary files per script run |
| Matchers (Hooks) | Written whole, `^(...)$`, and asink places a tool name with the same patterns | Each tool's patterns as written today | No near miss, such as `TodoWrite` for `Write`, reaches asink to be blocked as unknown | T10 to T14 must show each tool reads the anchors |
| The root at run time (Hooks, **replaced by H1**) | The outermost folder above, below your home folder, with `.asink/`, whose fingerprint is the command's | The nearest; `find_root` alone; the tool's project folder | A hostile clone nested in your project can't borrow its hooks (F4), and a session in a nested repository keeps its gates | A fingerprint for each folder tried |
| Grok Build's two files (Hooks) | 0.15.0's shapes: matcher groups in `.grok`, flat entries in `.cursor`, the same command in both | Claude Code's names in `.grok` | One spelling per file. The Terminal UI runs the command once, and runs the `.grok` group for every action. | It rests on the Terminal UI's deduplication, as the sync hook already does (T9) |
| Packages and hooks (Hooks) | No hooks from packages in their first release | Hooks with an opt-in | A package author is a fourth attacker, and the conditions for doing it safely need the lock file first | Teams can't share hooks through packages yet |
| Where a hook's `cwd` comes from (Hooks, decided 2026-12-23) | The tool's own input, and left out if it names no folder | asink's own working folder; that, but left out for Antigravity | Antigravity runs a global hook outside the project, so asink's folder is wrong there | One more row per tool to test on each release |
| Python's environment (F1, decided 2026-12-23) | Accept and document that `PYTHONEXECUTABLE`, `__PYVENV_LAUNCHER__` and `OPENSSL_CONF` can make asink's Python run other code | `env -u` in each global entry; a cleaned environment | In no case found did a project's variables reach a global hook before you, or a mode or setting you chose, treated the folder as trusted. `env -u` for the two Python variables doesn't cover `OPENSSL_CONF`. | A project you trust can take over your global hooks. Reopened on the [conditions below](#pythons-environment). |
| What permissions cover first (P1, P7, decided 2026-12-23) | Rules for commands. Rules for files come later. | Commands and files; everything, MCP tools too | It's the part most tools share. One line for `.env` would mean five different things. | "Deny reading `.env`" is still set in each tool |
| Where permission rules live (P2, P3, decided 2026-12-23) | Your home folder first. Never an `allow` from a project or a package. | Projects first; both; `allow` after folder trust | Most tools can follow them there, and only you can write them. An `allow` from a clone could run its code without asking. | A team can't share rules yet, and never an `allow` |
| A permission a tool can't follow (P4, decided 2026-12-23) | An error for `ask` and `deny`, unless you accept the gap by name with `partial`. A `note` for `allow`. | Always an error; a warning | Nothing is silent, and the guards that work stay | One more field, needed for Grok Build and Antigravity |
| Telling asink's rules from yours (P5, decided 2026-12-23) | A record in `~/.asink/permissions.json` | Take out any rule in asink's form | A rule is plain text with no room for a mark. asink never deletes one you wrote. | A second file to keep in step |
| `allow` in Codex and Antigravity (P6, decided 2026-12-23) | Not written, and `check` says so | Write it | There it also lets the command leave the sandbox | Those two ask more often |
| Who can loosen a permission rule (decided 2026-12-23) | Only you, in a terminal with no AI tool's variable set. Elsewhere, `sync` and `init` only make rules stricter, say what they left, and exit 1. | Make every change anywhere | An AI that edits `agents.toml` and runs `sync` could otherwise give itself an `allow` in every tool | A script can't loosen a rule, and an AI that sets out to get around the check can |
| MCP server definitions (P8, decided 2026-12-23) | Not planned (D1). **Reopened by the owner later that day:** [MCP servers](#mcp-servers) is the design, approved with M1 to M8. | Its own design, home folder only | A definition starts a program, and often holds a secret | Until it's built, servers are set up in each tool |
| Order of hooks and permissions (P9, decided 2026-12-23) | MCP servers (M8), then skills (S6), then hooks, then permissions | Permissions first | The owner had already said go on hooks | Permissions wait, unless the hook tests stall |
| Where MCP servers are defined (M1, decided 2026-12-23) | `~/.asink/agents.toml` only | Projects too | A definition starts a program, and a cloned repository shouldn't get to add one | A team can't share servers through asink |
| How an MCP secret is written (M2, M3, decided 2026-12-23) | Only as a variable's name. A value that looks like a key, in `url` or `args`, is an error. | `${VAR}` inside text; a warning | It works the same in every tool that takes variables, and no key reaches a synced file unnoticed where asink can recognise it | No fixed `env` values, no variable inside a URL, and a rare false alarm |
| A server you already have (M4, decided 2026-12-23) | An error, and yours stays | asink takes it over | asink never changes what you wrote | You remove your old servers by hand once |
| Changing Codex's settings (M5, decided 2026-12-23) | As text, checked with `tomllib` before writing | The `tomlkit` library; `codex mcp add` | No new dependency, and your comments stay | Careful code, and an error for unusual files |
| Changing Claude Code's settings (M6, decided 2026-12-23) | Its own `claude mcp` commands, and only when a definition changed | Edit `~/.claude.json` directly | That file holds your sign-in, and Claude Code rewrites it as it runs. A direct edit of a URL or header loses the server's OAuth sign-in too (MT3). | `claude` must be installed, and after an update you sign in to that server again |
| Antigravity and MCP secrets (M7, decided 2026-12-23) | `env`: no entry is written, with a `note`. `bearer` and `headers`: an error. Settled by MT1. | Leave the server out quietly | No variable expands there, but a local server gets the ones Antigravity started with. A gap is never silent. | Servers with `bearer` or `headers` need a `tools` list |
| When MCP servers are built (M8, decided 2026-12-23) | Before hooks and permissions | Hooks first | It needs less, and has fewer open tests | Hooks wait |
| Skills (S1, S3, decided 2026-12-23) | Written in `.agents/skills/`, and copied to `.claude/skills/` for Claude Code, once you add `[skills]` with `copy = true` | A link; on by default; no skills | By their docs, the other four tools read that folder already, and an upgrade never breaks a sync that works | The copies show up in your commits |
| Skill fields that give power, or that only some tools follow (S2, decided 2026-12-23) | An error | Copy them as they are | A project's file never gives power, and a skill means the same everywhere | Some skills from elsewhere need an edit first |
| Slash commands and ignore files (S4, decided 2026-12-23) | Neither | Commands; ignore files | A skill is already a command, and only two of the six forms have an ignore file | In Gemini CLI, you ask for a skill in words |
| How asink notices a changed hook (H1, decided 2026-12-23, after a security review) | A command that stays the same, and a private record of what you approved, outside `~/.asink/`. Only `asink approve`, in a terminal, writes it. | A fingerprint in each command (D6); the hash in a file in the repository | An edit no longer opens Codex's gate, and asink runs no changed hook in any tool until you approve it | A file outside the repository. You approve each change once on each machine. |
| Codex's `onFailure` (H2, decided 2026-12-23) | Used now, on `before-tool` entries only | Wait for its docs, as D3 said | It blocked on all five kinds of failure tested | It isn't in Codex's docs, so it's tested again on each release |
| Where hooks start (H3, decided 2026-12-23) | Your home folder | Projects first; both at once | Smaller and safer, and no cloned repository can add to it | A team can't share a hook yet |
| Tools the hook tests didn't reach (H4, decided 2026-12-23) | Gemini CLI: an error until a real run. Grok Build: a `note` for the Agents Window. | Write them all, with a `note` | A guard that may not work is worse than none | A `tools` list, if you use Gemini CLI |
| The first release of hooks (H5, decided 2026-12-23) | Step 1: at home, `before-tool`, `shell`, block | Steps 1 to 3; all of phase 1 | A working guard soon, to learn from | More releases |
| Personal instructions (S5, decided 2026-12-23) | Later | Now | Most people already have those files, so asink would mostly find yours and stop | You keep them in step by hand |
| When skills are built (S6, decided 2026-12-23) | After MCP servers, before hooks | After hooks; after permissions | Small, and it reuses the agents' code | Hooks wait a little longer |
| Agents you already have (IM1, IM3, decided 2026-12-23) | `asink import` saves the originals in `.asink/imported/`, then replaces them. Where tools differ, it takes the first tool's and leaves the others. | Replace with no copy; leave them, with instructions; ask which one | Left in place, they stop every sync, or define the agent twice unseen | A folder to delete later. Differing versions stay out of asink until you join them. |
| An imported agent that would get more, or lose a limit (IM2, decided 2026-12-23) | Offered unchecked, with what changes | Never import it; import it with a note | Each one is your choice, and no limit goes in silence | Someone can check a box without reading it |
| Where import runs (IM4, IM5, decided 2026-12-23) | Only in your own terminal. Elsewhere it shows the list. `init` prints a note. | `--yes`; a question in `init` | It replaces files you wrote | No scripted import, and one more command |
| Reading YAML for import (IM6, decided 2026-12-23) | Only the plain form, with asink's own code | PyYAML | No new dependency, and a limit asink can't read is never guessed at | Some people edit a line first |
| Private agents in an import (IM8, decided 2026-12-23) | One line before the question, which says the agents go in a file you commit | Ask git which files it ignores; put those in `agents.local.toml`; only say so in the docs | You know which are private, and asink never runs git | Someone can miss the line, and commit a private agent |
| A Codex agent's `sandbox_mode` in an import (IM9, decided 2026-12-24) | `workspace-write` and `danger-full-access` start checked. `read-only`, and values asink doesn't know, don't. | Start them all unchecked | The field does nothing in Codex 0.180.0 in any session mode, and only `read-only` was plainly meant as a limit | If Codex starts to apply it, an import would drop a limit |
| When import is built (IM7, decided 2026-12-23) | Next, before hooks step 2 | After hooks and permissions | New users meet this first | Hooks steps 2 to 4 wait |

## Security

**Threat model: a hostile cloned repository.** You clone it, trust the folder in a tool, and asink's hooks run on its files. It controls everything in the project: `.asink/`, the copies, the tools' settings, and symlinks. **Hooks** add three more attackers, from their security review:
- a hostile later commit in a project you already trust;
- the AI in a session, mistaken or steered, against your own guard hooks;
- a package author, once packages exist.

[THREAT-MODEL.md](THREAT-MODEL.md) is the security document: the threats, what stops each one, and the risks the maintainer accepted. This section says how the parts work, and where the two differ, that file wins. Its boundaries have numbers of their own.

| Boundary | What crosses it | Controls |
|---|---|---|
| B1: repo files → asink's file changes | Paths, symlinks, file names | Every read of `.asink/`, and every write and removal, goes through `_inside`. Writes are refused out of the project or into `.git`, and a symlink chain that can't be followed is refused too. A temp file opened with `x` never follows a planted symlink. File modes are kept. **Hooks:** `.asink/hooks/` is read through `_inside` too, and may hold no symlinks at all. |
| B2: repo content → tool permissions | Agent fields, rendered into copies | A closed schema, and values written as JSON strings. `YAML_UNSAFE` and `TOML_CONTROL` escape what YAML and TOML can't hold. Merge-conflict lines are refused. **0.16.0:** values come from a closed set (`can`), a pattern (`mcp`), or one-line text (`model`). No MCP definitions are ever written. |
| B3: repo content → messages to the AI and you | Names, paths, symlink targets. **Hooks:** a script's reason or context. | `_named` quotes anything that isn't plain, and `shown` escapes every unprintable character, so a file can't add lines or terminal escape codes. **Hooks:** a script's text keeps its line breaks and tabs, loses other control characters, is cut at 10,000 characters, and ends with the hook's name. |
| B4: network | PyPI's version list, and the installer | `asink upgrade` only, over HTTPS. The install itself runs through uv or pipx, from PyPI. |
| B5 (Hooks): repo hook definitions → programs run by the tools | `run` lists, and the files in `.asink/hooks/` | Project entries go only into the project's own settings files, so each runs only behind that tool's own gate. asink never runs a hook itself: only a tool's entry, through `asink hook`, does. A hook or a file in `.asink/hooks/` that changed doesn't run until you approve it (H1). The sync hook and `watch` never add an entry, and never change a global one. `asink hook --global` reads only `~/.asink/`. |
| B6 (Hooks): a tool's input → your scripts | The tool call the AI proposes, from any project | asink passes it as JSON on stdin only, never in an argument, an environment variable or a shell. A global hook gets input from every project you open, hostile ones included, so a script must treat every field as text. [docs/hooks.md](docs/hooks.md) says so of `command`. |
| B7 (Hooks): program lookup → what runs as `asink` or as a hook's program | PATH, and on Windows the current folder | Global entries name asink's interpreter by its absolute path, with `-I`, or name asink where only PowerShell or Git Bash runs them and the path needs quotes. A hook's program is found through absolute PATH entries only, never the current folder. Project entries on Windows rely on `NoDefaultCurrentDirectoryInExePath`, and `asink check` reports a planted `asink.*`. |
| B8 (Hooks): the tool's input → asink's choice to run hooks or stand aside | Top-level keys of the tool's JSON | Only two Grok-only marks, at the top level, with string values, make Claude Code's entry stand aside. Anything else runs the hooks. |
| B9 (Hooks): time → asink's answer before the tool's timeout | The size of `.asink/hooks/`, the input, and the scripts | A deadline over asink's whole run, limits checked before reading, and one writer. |

**Each tool's gate before hooks run** (Hooks). In every tool, asink adds its own: it runs no hook you haven't approved on this machine ([Approving hooks](#approving-hooks-h1)).

| Tool | A project's hooks run after | Your user (global) hooks run | Each hook reviewed? |
|---|---|---|---|
| Claude Code | You accept the folder's trust dialog. `claude -p` and the SDK treat every folder as trusted. | in every session, unless the project's settings set `disableAllHooks`, which follows settings precedence | no |
| Codex | You trust the project, then each hook's hash in `/hooks`. A changed hook is skipped until you trust it again. | **even in untrusted projects** | yes |
| Gemini CLI | Folder trust, unless you turn `security.folderTrust.enabled` off. It's on by default, and a project can't turn it off. | only in folders you trust, or with folder trust off, or with `--skip-trust`. In an untrusted folder, no global hook ran at all (seen on 2026-12-23). Nearly all of the project's `.env` is applied where they do run. | a one-time warning for each new name and command, after which it runs |
| Grok Build, Terminal UI | `/hooks-trust` or `--trust`. Headless runs wait for it too. | in every session | no |
| Grok Build, Agents Window | A trusted workspace. Workspace trust is off by default, and then every workspace counts as trusted (read in the app's code at 3.35.11, not tested: T15). | in every session | no |
| Antigravity | The App's Restricted Mode, or the CLI's trust prompt at start | in every session | no |

**asink keeps every tool behind its own gate for project entries, and adds no gate of its own** (D6). Its project entries are ordinary entries in each tool's project settings, so they wait for exactly what any hook written there waits for. A gate of asink's own wouldn't stop a hostile repository, which can write a direct entry instead. Global entries run with no project gate, except in Gemini CLI, and in Codex even in an untrusted project. That's why they must never be found through the project's folder (B7).

**What a hostile repository can do with hooks:**
- Define hooks that run its code. That's the baseline: it can write the same entries directly, and they run after the same gate.
- Make a review in Codex's `/hooks` show only `asink hook codex before-tool`, not the program behind it, unless T12 shows a `statusMessage` works there. `asink check` lists what each hook runs, and once hooks work in projects, the docs must say to read it before trusting asink's entries in a project you didn't write.
- Steer what your global hooks get, through the AI, and the environment they run in, through Gemini CLI's `.env` or Claude Code's settings `env`.
- Switch your global hooks off, with its own settings, in Claude Code, Codex and Antigravity, and the tool may not tell you. For Claude Code and Codex, `switched_off` in `entries.py` looks for `disableAllHooks`, and for `hooks` or `codex_hooks` under `[features]`, in the files each tool reads for the folder you're in. `sync` and `check` print what it finds as a note, only when you run them, never from a hook. It follows what Claude Code 2.1.357 and Codex 0.180.0 did, so an update can make it wrong. Claude Code also ignores a whole settings file with a value of the wrong type under some other keys, which asink doesn't check, so a note can be wrong there. It doesn't see a setting for one run or an administrator's, and gives no note where Codex's `project_root_markers` is set, or where it can't read a file safely. It finds a worktree's main checkout from its `.git` file, without running git, and only if git's `.git/worktrees/<name>/gitdir` there names that `.git` back. On Windows it never looks there.
- Change what a hook does through files it reaches outside `.asink/hooks/`, which the fingerprint doesn't cover.

**What it can't do with hooks:**
- Run anything through `asink sync`, `check`, `init` or `watch`, which never run a hook.
- Install a hook through the sync hook you trusted.
- Change a hook or a file in `.asink/hooks/` after Codex's review, or Gemini CLI's warning, without the entry's command changing too.
- Change your global hooks' definitions, or add one.
- Stand in for asink in a global entry, or for a hook's program, through its own folder.
- Run your project's hooks inside a clone nested in it: asink takes the outermost match.
- Make the tool kill asink with a large file, which would open three tools' gates.

So global hooks guard your own sessions against mistakes, not against the project you're in. The README and [docs/hooks.md](docs/hooks.md) say so.

**A hook isn't a boundary against the AI in the same session.** The AI can edit `.asink/` and the tools' settings files, unless your gates stop it, and phase 1's edit gates can't see the path. In Codex, `write_stdin` feeds a shell an earlier gated command started, without running `PreToolUse` again (tested on 0.180.0). Codex's own docs call hooks "a useful guardrail, not a complete enforcement boundary". Each tool's own permission rules are the place for a boundary.

**Accepted risks (Hooks),** as designed. [THREAT-MODEL.md](THREAT-MODEL.md#accepted-risks) has the current list:
- A gate in Codex, Antigravity, or Gemini CLI on Windows lets the call through if asink can't start (D3).
- Codex's review is blind to what changed, unless `statusMessage` works.
- A hook isn't a boundary against the AI.
- Global hooks don't protect against a hostile project.
- Project entries on Windows depend on `NoDefaultCurrentDirectoryInExePath` in tools that use cmd.exe.
- The fingerprint covers the hooks and `.asink/hooks/` only.
- A project's environment can take over asink's Python in a global hook, once the tool treats the folder as trusted (F1, accepted on 2026-12-23): see [Python's environment](#pythons-environment).

- **Authentication and authorization:** none. asink is a local program with your permissions.
- **Secrets:** asink handles none, and never writes an `env` or `headers` value. **Hooks:** scripts inherit the tool's environment, as any hook does. asink adds only `PYTHONDONTWRITEBYTECODE=1`.
- **Data:** at rest, plain files in your repository. In transit, only PyPI.

**What a hostile repository can still do:**
- It can commit an unrestricted agent, hooks, or MCP settings directly. asink adds no capability to that.
- It can name an MCP server you set up (0.16.0). That gains nothing, because an agent without limits already has every server.

**Outside asink's guarantee: tools that read another tool's folder.**
- Grok Build reads `.claude/agents/`, and its Agents Window ignores `tools:`. In its Terminal UI, an agent loaded from there could call an MCP tool its `tools:` left out (tested on 2026-12-22). So an agent whose `tools` leave Grok Build out still reaches it through its Claude Code copy, without all its limits.
- In Grok Build, a `readonly` agent can message an agent without limits, through `SendToAgent`.
- Goose reads `.claude/agents/` and ignores every limit there (tested on 2026-12-25). Copilot and others read `.claude/agents/` or `.agents/agents/`.
- [docs/agents.md](docs/agents.md) says this.

**Gaps in 0.15.0 that 0.16.0 closes:**
- A `readonly` agent gets an unrestricted Codex copy.
- A `readonly` agent's Antigravity copy can use every MCP server you've set up (the 0.15.0 README said so).

**A gap in 0.15.0 that 0.15.1 closes:** on Windows, its global sync entries run a bare `asink`, as they did since before 0.14.1. Where a tool runs hooks through cmd.exe, it can find a planted `asink.cmd` first: Antigravity, and Codex where it finds no PowerShell, there even in an untrusted project. The owner chose to release 0.15.0 and fix this in 0.15.1 ([#33](https://github.com/stevethetechguy/asink-cli/pull/33)), which moves global entries to an absolute interpreter path (B7). Entries already written stay as they are until you run `asink sync --global` or `asink init --global`.

## Observability

asink is a command-line program. It has no logs, metrics, traces or telemetry, by design. What you can see:
- **stdout:** one line per change (`wrote`, `updated`, `removed`), or one that says there was nothing to change. From a hook, nothing when all is in sync.
- **stderr:** `asink: <message>` and exit 1, outside hook mode, or a traceback and exit 70 for a bug in asink.
- **Hook mode:** JSON for the AI and you. Who sees it depends on each tool; [docs/commands.md](docs/commands.md) lists it per tool. **0.15.1:** a global hook also says at session start, to you only, that the global entries are out of date. **Hooks:** the sync hook also says when a hook has no entry yet.
- **`asink check`:** one line per file, and exit 1 on any problem. In CI, that's the alert. **Hooks:**
  - a line per hook, with what it runs as a JSON list;
  - a `note` line where a gate fails open if asink can't run;
  - whether the hooks are approved;
  - errors for missing or stale entries and for planted files.
- **Hooks:** a blocked call's reason names the hook. A hook that fails where nothing can be blocked is reported like a sync problem. A run that blocks nothing leaves no trace, and asink keeps no log of hook runs: each tool's own hook log or transcript is where to look.

The gap: an error in a hook reaches only those the tool shows hook output to. A broken `agents.toml` can wait unseen until a session start, or until CI runs `asink check`.

## Risks and bottlenecks

- **First thing to break: asink's per-tool tables drift from the tools themselves.** The tables are paths, formats, hook events and matchers, reply shapes, tool names and, in 0.16.0, what each tool can enforce. Five tools ship often. Tests found tool names that changed between releases, and an Antigravity behaviour its docs contradict (its `tools` list doesn't withhold MCP).
  - **Hooks** add the most surface yet: four events, three matchers, input keys, four answer shapes and a maximum timeout, in six forms.
  - Mitigation: re-run the tool checks (now T9 to T16 too) on each asink release, and pin every table row with a test.
- **First to slow down under load:** `plan()`, which reads every file in all six copy folders on every hook run. At tens of agents that's milliseconds. It grows with the number of files in those folders, yours included. **0.16.0:** if any agent has limits, it also looks through those folders' subfolders and links, up to 10,000 files and folders for each.
- **Hooks: the first cost you'd notice is time on every gated tool call.** asink takes about 60 ms before your script starts, and hooks for one event run one after another.
- **Single points of failure:**
  - `agents.toml`: it's in git, and a failed sync changes nothing.
  - **0.16.0:** the limits table. One wrong "can enforce" entry would write a weaker copy into every project that upgrades.
  - **Hooks:** asink itself, for gates in Codex, Antigravity, and Gemini CLI on Windows. If it can't start there (not installed, a broken install), the call goes ahead (D3). Codex's `onFailure` closes this for Codex (H2).
  - PyPI, for `upgrade` only.
- **Hooks running at the same time.** The Terminal UI reads two hook files, and tools fire hooks in parallel.
  - Handled: each file is written whole, removals tolerate a file already gone, and a file that vanishes while being read is taken as gone.
  - Windows can't replace a file another process has open, so the replace is retried four times.
  - **Hooks:** `asink hook` writes nothing, so any number can run at once.
- **Mixed asink versions in a team.** They fail safe: an older asink errors on a field it doesn't know.
  - A 0.15.0 asink still writes a Codex copy for a `readonly` agent with no `tools` list, which 0.16.0 refuses. Both agree once the `tools` list is added.
  - **Hooks:** an asink without `asink hook` fails every hook entry with exit 2, from its argument parser. A gate then blocks every call it matches, which is safe, except in Codex before 0.174.0 on Windows, where it goes ahead. A turn-end entry keeps the AI working until the tool's own limit (5 to 10 turns), and in Antigravity, exit 2 lets everything through. [docs/install.md](docs/install.md) says which version hooks need.
- **Hooks: a change mid-session blocks gates until the tool reloads its hooks.** Claude Code and the Agents Window reload on their own. The Terminal UI reloads with `r` in `/hooks`. Claude Code, the Terminal UI and Antigravity took a changed entry on the next call (tested, headless). Codex keeps the old one to the end of the turn, then skips the new one until you review it (tested). Gemini CLI isn't tested. The error says what to do.
- **Hooks: anything else in `.asink/hooks/` changes the fingerprint,** dot-files included. Compiled Python there is refused. Running a hook's helper by hand without `python -B` leaves a `__pycache__` that blocks gates until it's deleted. Keep only scripts there.
- **Hooks: unknown maximum timeouts.** 600 seconds is assumed for every tool. Claude Code and Codex allow at least 605, and Grok Build and Antigravity at least 590 (tested). Gemini CLI isn't measured.
- **Hooks on Windows:**
  - Project entries rely on `NoDefaultCurrentDirectoryInExePath` in Antigravity, in Codex where it finds no PowerShell, and in Grok Build's Terminal UI when `GROK_SHELL` is `cmd`.
  - In Codex, a gate blocks with exit 0 and a JSON deny, since PowerShell can lose exit 2 (D3). T12 must confirm it.
  - Gemini CLI starts `powershell.exe` by name to run each hook, global ones included, so one in the project's folder could run instead. The same variable stops that.
  - If asink's path needs quotes, global entries in Claude Code, Gemini CLI and Grok Build run asink by name, without `-I`.
  - `run` must name a program every machine on the team has: there's often no `python3`.
  - A `.cmd` program needs care with no shell.
  - Mostly untested ([Open questions](#open-questions)).
- **0.16.0, Gemini CLI's underscore limit** is confirmed in its code, not in a live run, which needs an account Gemini CLI serves.
- **0.16.0, Grok Build's cloud Agents Window view is untested.** A cloud agent could load the committed `.cursor/agents` copies. The same harness refused the same way on the two surfaces tested, so a leak is unlikely, but it isn't shown. **Hooks:** cloud agents defer `sessionStart` and MCP hooks, which phase 1 doesn't claim for that view.
- **0.16.0, Gemini CLI users moving to Antigravity** lose `can` agents. Antigravity takes none until it honours `tools` for MCP.

## Open questions

| # | Question | Who, and when | What it changes |
|---|---|---|---|
| Cloud view | In Grok Build's cloud Agents Window view, on a pushed repository: does a cloud agent load `.cursor/agents`, and does `readonly` refuse there too? | Optional, when convenient | Nothing, unless it shows a leak. Then Grok Build's limits row becomes "no limits only". The Terminal UI and the desktop app's local agent panel refuse the same way (T1, T2). |
| Naming | [docs/files.md](docs/files.md) calls the `.cursor` form "the Agents Window". In the desktop app tested, the view by that name offered only GitHub and cloud repositories, and the local `.cursor` agents ran in an editor window's agent panel. | Still open: 0.16.0's README kept the name, and the docs do | The docs' wording |
| T4 | Gemini CLI's MCP names, in a live run. Its code (0.71.1) settles the question: it matches a server's name exactly, and reads `mcp_my_server_*` as server `my`. | Optional, with an account Gemini CLI serves | Nothing, unless a run disagrees with the code |
| T8 | Answered on 2026-12-22, in Grok Build 2.0.25, run headless: `readonly` refuses an MCP tool its server marks `readOnlyHint: true` too. | On each asink release | Grok Build's row in the limits table |
| `SendToAgent` | Does Grok Build still let a `readonly` agent message an agent without limits? And in its interactive screen and the Agents Window? | On each asink release | The gap documented for Grok Build |
| Two copies in Grok Build | Answered on 2026-12-22 for the Terminal UI (2.0.25), run headless, in one setup: with a Claude Code copy and a Grok Build copy, the limits of the `.grok`/`.cursor` one applied. Not tested in the interactive screen or the desktop app. | On each asink release | If it's ever the Claude Code copy, a `readonly` agent in both tools could use your MCP servers in Grok Build, and its row in the limits table is wrong |
| Grok Build and Claude Code's copy | What does Grok Build do with each word of `can` in Claude Code's copy? Answered for `agents` on 2026-12-25 ([AT3](#agents-that-start-agents)). | On each asink release, and for each new word | The gaps in [docs/agents.md](docs/agents.md) and the threat model |
| Gemini CLI's subfolders | Does Gemini CLI read subfolders of its agents folder yet? At 0.71.1 its source reads only the top. | On each asink release | The link check's exemption for them. If it does, the exemption lets limited copies through. |
| T3b | Does Antigravity still give restricted agents MCP tools? | On each asink release | Whether Antigravity can take restricted agents |
| Q3 | Rename asink's own `tools` field, since every tool uses `tools` for a tool allowlist? | Answered on 2026-12-25, decided by the coordinator under the owner's rule of 2026-12-25: no. | [A clearer error](#two-clearer-errors) for `tools = ["Read"]` |
| D1, M1 to M8 | MCP server definitions | Answered on 2026-12-23: the owner approved [M1 to M8](#decisions-m1-to-m8). | Nothing more |
| MT2, MT4 to MT7 | The [checks in the real tools](#before-mcp-is-built) for MCP servers. MT1 and MT3 were answered on 2026-12-23, and MT4 except for the desktop app. | Before they're released | Which tools take variables, and how each file is changed |
| PT5 to PT7 | The [checks in the real tools](#before-its-built) for permissions that are still open: the Agents Window, Antigravity's App and what its CLI does when it saves a setting, and Windows | Before permissions are released, PT6 above all | Each tool's row in the rules table, and `partial` |
| S1 to S6 | Whether and how asink syncs [skills](#skills-and-the-rest) | Answered on 2026-12-23: the owner approved [S1 to S6](#decisions-s1-to-s6). | Nothing more |
| ST2 to ST4 | The [checks in the real tools](#before-skills-are-built) for skills and `AGENTS.md` | Before skills are released. ST1 was answered on 2026-12-23, and ST3 for two tools. | Where skills reach, and [docs/skills.md](docs/skills.md) |
| IM1 to IM9 | Whether and how asink [imports the agents you already have](#decisions-im1-to-im9) | Answered on 2026-12-23, and IM9 on 2026-12-24, by the owner | Nothing more |
| IT4 | The [check in the real tools](#checks-in-the-real-tools-for-import) for import | Answered on 2026-12-24 for Claude Code, Codex and Grok Build. Gemini CLI and Antigravity were checked against their docs only. | Nothing more |
| AG1 to AG5 | Whether and how a limited agent can [start other agents](#decisions-ag1-to-ag5) | Answered: decided by the coordinator under the owner's rule of 2026-12-25, as recommended, and built. | Nothing more |
| 1.0.0's promise | Is [this](#what-100-promises) what 1.0.0 promises? | The owner, before 1.0.0. Proposed on 2026-12-25. | What a 1.x release may change |
| OS1 to OS7 | Which [open-source tools](#decisions-os1-to-os7) asink adds, and when | OS1, OS2, OS5 and OS7: decided by the coordinator under the owner's rule of 2026-12-25. OS3, OS4 and OS6, except the Goose line: the owner, when that work starts. | The tools tables, and what a first `asink init` chooses |
| R6 | A `skills` list per agent | Parked | One more list field, like `mcp`. Nothing in the schema blocks it. |
| | A `THREAT-MODEL.md` | Answered on 2026-12-23: [THREAT-MODEL.md](THREAT-MODEL.md) | Nothing more |
| T9 | **Answered in the Terminal UI** (2.0.25): each hook ran once per event, and Claude Code's entry gets a top-level camelCase `hookEventName` string there. `.cursor` entries are off by default there, and each is reported as a load error. **Still open:** the Agents Window, and a broken pipe on stdin. | Before `grok-build` hooks drop their `note` | How Claude Code's entry stands aside |
| T10 | **Answered in the Terminal UI:** the entries match shell, edit and MCP calls and no near miss, block with the reason, and block on every failure with `failClosed`. **Still open:** all of it in the Agents Window; a broken pipe; an older version and `failClosed`; the maximum timeout. | Before `grok-build` hooks drop their `note` | Grok Build's rows in the hook table |
| T11 | **Answered** (Claude Code 2.1.357): the four events, `onFailure`, subagents' calls, a changed entry, the folder after a `cd`, no Grok mark in the input (re-run on each release), and a timeout over 600 s. **Still open:** a version before 2.1.295 and `onFailure`; settings `env` reaching hooks; `disableAllHooks`. | Before phase 1 | Claude Code's rows |
| T12 | **Answered** (Codex 0.180.0): the four events, a changed entry, exit 2 with no stderr, subagents' calls, trust for each entry by place and hash, and a timeout over 600 s. **Still open:** `statusMessage` in `/hooks`; a run of an older version with `onFailure`. On Windows: which shell runs hooks, and that exit 0 with a JSON deny blocks the call through it (D3); a planted `asink.cmd`, trusted and untrusted, with PowerShell and without; `commandWindows` with `NoDefaultCurrentDirectoryInExePath`; a forward-slash interpreter path (0.15.1's CI ran one through cmd.exe, but not through Codex). | Before phase 1 | Codex's rows |
| T13 | Gemini CLI: **nothing run yet.** Read in its source at 0.71.1: timeouts are in ms, a broken pipe is ignored, and subagents' calls go through the same check. **Still open:** the four events, subagents' calls and the warning on a changed command, in a run. Blocked with no asink (exit 127); goes ahead on a crash (exit 1); the maximum timeout; `PYTHONPATH` from a project `.env`. Answered earlier: in an untrusted folder, no global hook ran. | Before Gemini CLI gets hooks (H4), with an account it serves | Gemini CLI's rows. If subagents' calls skip `BeforeTool`, gates there become an error. |
| T14 | **Answered** (Antigravity CLI 1.6.3): the four events, deny at exit 0, the folder a project's entry runs in, the input's `cwd`, and that `Stop` and `SessionStart` fire for subagents. **Still open:** `edit_file`; whether `{}` skips a prompt; the maximum timeout; a broken pipe; the App; on Windows, a planted `asink.cmd`. | Before phase 1 | Antigravity's rows |
| T16 | **Answered** on 2026-12-23: entries in the **home** folder block in Claude Code 2.1.357, Codex 0.180.0, after a real review in `/hooks`, Grok Build 2.0.25 and Antigravity 1.6.3. | Before step 1 is released | Whether step 1 works as designed |
| T17 | On Windows: where to get your home folder without reading `USERPROFILE`, and a private state folder | Before hooks run on Windows | H1's record there |
| H1 to H5 | [What the hook tests change](#decisions-h1-to-h5) | Answered on 2026-12-23: the owner approved all five. | Nothing more |
| T15 | Does the Agents Window run a project's `.cursor/hooks.json` before the workspace is trusted? Read in the app's code (3.35.11) on 2026-12-23, not tested: only a trusted workspace's file loads, and with workspace trust off, the default, every workspace counts as trusted. | Before phase 1 | The Agents Window's row in the gates table, and [docs/hooks.md](docs/hooks.md) |
| Codex `onFailure` | Answered on 2026-12-23: it's released, and works for project hooks. Its docs don't describe it. In the source of 0.160.1 to 0.172.0 the field is unknown, and unknown fields there are ignored; not run. | One run of an older version, before step 1 is released | Codex gates fail closed even when asink can't start |
| Packages | Packages bring **no hooks in their first release** (the hooks security review's recommendation). Later, only with: an opt-in by package and hook name in your own `agents.toml`; the lock file pinning each package's hooks and files by hash, inside the fingerprint; no automatic fetch or update; no `--global` hooks from a package; and the docs saying a package hook runs as the project's own code. | With the packages design | Whether code from another repository can run through asink |
| Module size | Answered on 2026-12-23: `cli.py` had 1,268 lines with 0.16.0, past the 990 set here, and was [split](#splitting-clipy). Next: does the planner need a module of its own? | When `cli.py` passes 990 lines again | The [Components](#components) table |
| F1's conditions | Does any tool now apply a project's variables before trust, or pass them to global hooks where project hooks stay off? | On each asink release | If one does, F1 is [reopened](#pythons-environment) |
| Windows | Running `run` lists on Windows: `.cmd` programs, and how each tool starts `asink hook` there. A quoting for an interpreter path with a space that every tool's shell reads the same way: 0.15.1 found none, so some tools' entries run asink by name there. | Before hooks ship, if a Windows machine is available | [docs/hooks.md](docs/hooks.md), and whether those entries can name asink's Python |

### Python's environment

**The question:** can a cloned repository run its own code through your global hooks, by setting a variable that asink's Python reads? The `security-engineer` answered it on 2026-12-23.

**What can redirect asink's Python, despite `-I`:**
- `PYTHONEXECUTABLE` and `__PYVENV_LAUNCHER__`. CPython reads both on every system, not only macOS. Tested on macOS. For Linux and Windows, worked out from CPython's `getpath.py`, run with mocks.
- `OPENSSL_CONF`. It runs code in the real asink, since asink loads `hashlib`. So starting global entries with `env -u` for the two Python variables doesn't close this.

**When a project's variables reach a global hook:**

| Tool | Reached |
|---|---|
| Claude Code | after you trust the folder, and with `claude -p` |
| Gemini CLI | after you trust the folder, with folder trust off, or with `--skip-trust` |
| Codex | not reached |
| Grok Build, Terminal UI | not reached |

In no case found did they reach one before you, or a mode or setting you chose, treated the folder as trusted. By then, the project can run its own hooks anyway. This table doesn't cover the Agents Window or Antigravity.

**Accepted by the owner on 2026-12-23,** as the `security-engineer` recommended: document it, and leave it to each tool's own trust step. Reopen it if a tool:
- applies a project's variables before you trust the project; or
- passes them to global hooks where the project's own hooks stay off.

So F1 holds for a project's **folder**, not for its environment once a tool applies it.

### Splitting cli.py

**Done on 2026-12-23,** in [#42](https://github.com/stevethetechguy/asink-cli/pull/42), merged at `c454c64`. It only moved code. The boundaries follow who calls whom, so no import goes in a circle: each module imports only from those above it.

| Module | Holds | Lines |
|---|---|---|
| `paths.py` | The root finder, path guard, message guards and writer (`_apply` and `_copy_folders` too), and the shared tables of tools, their folders and their hook files | 192 |
| `source.py` | `Agent`, reading and checking `agents.toml` and `config.toml`. Later the `[hooks]` sections. | 178 |
| `hooks.py` (added with hooks step 1) | The hook reply, which moved, and the new hook table, fingerprint, approval, program resolver and hook runner | |
| `entries.py` | asink's entries in each tool's settings: finding, writing and updating them, and the global entry command with its shells and checks. Later the hook entries. | 343 |
| `cli.py` | The commands, and the planner with its renderers, limits and link check. `hook_reply` was here until `hooks.py` came. | 590 |

Lines are non-blank and non-comment, at `c454c64`. The size of `hooks.py` is the old estimate, not redone.

- **Runner-up: only `hooks.py`, with the rest left in `cli.py`.** It's the smallest change, but the runner needs the source reader and path guard, and `cli.py` needs the runner, so the two would import each other.
- **Also considered: moving the planner out too.** Nothing in hooks needs it, so it can wait.
- **Cost:** contributors read four files, not one. `git blame` needs `-C` across the move. Each hook run imports a few more files, within the 100 ms budget but to be measured.

## Drift

- There was no earlier architecture document, so there's no drift against one.
- **This document is ahead of the code for [permissions](#permissions) in a project, and for hooks past [step 1](#a-smaller-phase-1),** on purpose, and every such part is marked.
- **0.15.1 goes beyond the hooks design in two ways** that hooks phase 1 has to fit in:
  - `init` keeps fields you add to asink's sync entries, such as a `timeout`. An entry for your hooks keeps none.
  - The check for a program named asink looks in the project's folder, `.asink/` and `.agents/`, in `sync`, `check` and `init` alike. It covers the extensions in Windows' default `PATHEXT`, `.py`, `.pyw` and `.ps1`, and on Windows your own `PATHEXT`. The hooks design has `check` walk the whole project and `sync` look at the root and `.asink/`, for five extensions.
- **Until hooks are built in projects,** only `init` writes a project's settings files. In your home folder, `sync --global` run by hand also rewrites asink's sync entries, and adds, updates and removes your hooks' entries.
- **Codex's shell on Windows** (found on 2026-12-22): this document said Codex runs hooks through cmd.exe. In its source, at 0.160.1 and 0.179.0 alike, it's PowerShell, and cmd.exe only where it finds none. Not run on Windows. The statements above are corrected, and D3 is amended for it.
- **Gemini CLI's folder trust** (found on 2026-12-22): this document said it's off by default. In its source, at 0.71.1, it's on. The table of gates is corrected.
- **The hooks design calls its function for asink's entries `_settings`,** a name the code now uses for reading one settings file. Phase 1 needs another name for one of them.
- **Python's environment** (corrected on 2026-12-23): this document said two variables could redirect asink's Python on macOS only. They can on every system, and `OPENSSL_CONF` can run code too. The code's comment on `-I` says macOS only for `__PYVENV_LAUNCHER__`, doesn't mention `OPENSSL_CONF`, and leaves all of it to each tool's own trust step, which the owner accepted on 2026-12-23. Only the comment's facts need correcting: see [Python's environment](#pythons-environment).
- **Gemini CLI's global hooks** (found on 2026-12-23): this document said they run in every session. In an untrusted folder, no global hook ran at all. The table of gates is corrected.
- **Antigravity's working folder** (found on 2026-12-23): the hooks design took `cwd` from asink's own working folder. Antigravity 1.6.1 ran a global hook in `~/.gemini/config`, so `cwd` would have been wrong there. The design is [corrected](#where-cwd-comes-from), and nothing was built on the old one.
- **Checked against the code at `cc92b00`:** the copy paths, the hook files, events and matchers, the reply shapes, the grant and limits tables, the link rule, the exit codes and the messages quoted here. Beyond the points in this section, no other drift was found.
- **The 0.16.0 word table contradicted the limits table** (found on 2026-12-22): it let Grok Build take `edit` with `shell`. The limits table was right, and the code follows it.
- **0.15.0 is tagged at `df419a8`, not `bf899ec`** (found on 2026-12-21, while designing hooks). The commits after `bf899ec` add 33 lines (668, against 635). None of it changes a contract above. What they add, which this document describes only in part:
  - `find_root` takes a `.git` or `.asink/` for the project only if you own it (`_yours`).
  - Paths in your home folder are shown from `~/` in every message, the system's errors included (`_from_home`, `_message`).
  - `init` refuses a settings number it would write back as `NaN` or `Infinity` (`_number`).
  - `asink sync --hook` replies to any exception, a bug in asink included, so a sync hook never fails.
  - asink needs Python 3.12.11 or later, but not 3.13.0 to 3.13.3, and every command stops with the fix on one of those.
  - The table of who sees a sync problem, now in [docs/commands.md](docs/commands.md), lists the Agents Window and Antigravity reaching the AI after an edit.
