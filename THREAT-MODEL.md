# asink threat model

What can go wrong when something hostile touches asink, what stops it, and what doesn't. [ARCHITECTURE.md](ARCHITECTURE.md) says how each part works.

It covers agents, importing them, MCP servers, skills, hooks and permissions, as they are on `main`. Update this file in the same pull request as any change to a boundary, a control or an accepted risk.

## Scope and assets

asink is a command-line program that one person runs on their own computer, with their own permissions. It has no server, no accounts and no telemetry. It writes text files that AI coding tools read.

| Asset | Why an attacker wants it |
|---|---|
| Your account on this computer | asink, the tools and every hook run with your permissions |
| Your files outside the project | asink writes files, so it could be steered into writing or deleting the wrong ones |
| Your home folder's agents, skills, MCP servers, hooks and permissions | They apply in every project you open |
| An agent's limits (`readonly`, `can`, `mcp`) | A copy that drops one gives the agent more power than you wrote |
| Secrets, such as MCP tokens | asink should never hold, print or write one |
| asink's releases on PyPI | A bad one runs on every user's computer |

## Actors and trust boundaries

| Actor | Trusted? |
|---|---|
| You, at a terminal | Yes |
| A cloned repository, or a later commit to one you already use | **No.** It controls every file in the project, symlinks included. |
| The AI in a session | **No.** It can be wrong, or steered by text it reads. It often can edit files and run commands as you. |
| The AI tools | Yes, to do what they document. Their own trust step decides when a project's hooks run. |
| Another account on the same computer | **No** |
| PyPI, GitHub, uv and pipx | Yes |
| Someone who opens a pull request here | **No** |

| Boundary | What crosses it |
|---|---|
| B1: project files to asink's file changes | Paths, symlinks, file names, the text of copies |
| B2: definitions to what an agent may do | Agent fields, a skill's fields and text |
| B3: project text to messages | Names and paths, shown to you and to the AI |
| B4: definitions to programs that run | MCP servers and hooks, in your home folder only |
| B5: the session asink starts in to asink's own program, and to those it runs | The current folder, `PATH` and environment variables |
| B6: a tool call to your hook | The command the AI wants to run, from any project |
| B7: a project's settings to your own hooks | Settings that switch hooks off |
| B8: `~/.asink/agents.toml` to each tool's own rules | Commands to allow, ask about or deny |
| B9: this repository to PyPI | Pull requests, Actions, the build |

## Attack surface

| Entry point | Who controls it | What it reaches |
|---|---|---|
| `.asink/agents.toml`, `agents.local.toml`, `config.toml` | The project | Copies in the project, and what asink prints |
| `.agents/skills/` | The project | Copies in `.claude/skills/` |
| The tools' folders and settings in a project | The project | What asink reads, updates or removes there. With `asink import`, also `agents.toml`. |
| `~/.asink/` | You, and any program running as you | Everything in your home folder that asink writes |
| `asink sync --hook`, run by a tool | The tool's session | A sync, at session start and after an edit |
| `asink hook --global` | The tool's session | Your own hook scripts |
| `asink upgrade` | You, or an AI that reads asink's hint | uv or pipx, by its full path, which installs from PyPI. On Windows, it only prints that command. |
| Pull requests, tags | Contributors, the maintainer | The tests, a release |

## Threats

**Mitigated:** a control stops it. **Partly:** a control narrows it, and the rest is under [Accepted risks](#accepted-risks). **Open:** nothing in asink stops it. **Open, accepted:** the same, and it's under Accepted risks.

### Files (B1)

| Threat | Mitigation | Status |
|---|---|---|
| A project's symlink sends a write or a removal outside the project, or into `.git` | In a project, every path goes through `_inside`, which refuses it. Temporary files never follow a planted link. | Mitigated |
| On Windows, a project's link leads to a network or device path, and just opening it makes the computer connect there, maybe signing in as you | From 0.17.0, asink reads where each link on the way leads, without following it, and refuses one that leads to such a path. In tests on Windows, it refused both kinds of link, a file's and a folder's, in every place they try, and none was seen to be opened first. Those links lead to places on the same computer, not to another one. It doesn't check links in your home folder, which are yours. A link swapped in between the check and the read is followed. | Partly |
| asink deletes or overwrites your own file | It touches only files with its header and a matching fingerprint. A copy edited by hand is an error. A shared settings file keeps everything that isn't asink's. | Mitigated |
| A forged "unfinished" mark in a skill's copy makes asink delete a file of yours | The mark lists sums of path and contents, so it can only name a file whose exact contents the attacker already knows | Partly |
| A folder is swapped for a link while asink reads a skill | Each file is opened once, without following a link in its place. A folder swapped and put back in that moment isn't seen. | Partly |
| `asink import` loses an agent you wrote | The one command that replaces your files, and only those you choose. Each original is saved in `.asink/imported/`, byte for byte, and read back. It's replaced only if it's still as asink first read it. A saved file is never written over. A stop at any point leaves the original in its place or saved. Something that changes a file in the moment between the last check and the write can still lose that change. | Partly |
| A project's link makes the place where import saves an original the original itself, or another file of yours | `save_place` refuses any link below `.asink/`, and a saved file that is the original | Mitigated |
| Another account leaves a `.git` or `.asink/` in a shared folder above you | On macOS and Linux, one that another account owns doesn't count | Mitigated |
| A huge project makes every session slow | Skills are limited to 1,000 files and folders, and 16 MiB. The search for stray copies stops at 10,000. asink's own TOML files stop at 1 MiB, and a key or `[header]` in one at 50 parts, since Python's TOML reader takes far longer over a long one. The time asink takes grows about in step with a file's size: a few seconds for a full-size TOML file made to be slow, and up to about 15 to read 16 MiB of such skills, which `check` does twice. Your agents' old copies, `.gitignore` and the tools' settings have no size limit. `asink import` reads at most 1,000 files in each tool's folder, 1 MiB from each, and 16 MiB in all. | Partly |

### Limits and messages (B2, B3)

| Threat | Mitigation | Status |
|---|---|---|
| A copy is looser than the agent you wrote | A closed list of fields. A limit a tool can't enforce is an error, not a weaker copy. Grok Build is an exception: see the next row. | Partly |
| A whole Grok Build session run as a limited agent, with `GROK_AGENT=<name>`, ignores its limit | None. asink writes `readonly: true`, the only limit it can set there, and Grok 2.0.25 applies it only to a subagent. In our test, the session kept every tool and ran a command. This covers every agent asink limits in Grok Build, those with `can = ["web"]` too. The docs say so. | Open, accepted |
| An imported agent can do more than before, or loses a limit, without you knowing | It then starts unchecked, and its line says what changes, before anything a file's name or fields could push it off with. An agent with no limits starts checked, since it has none to lose. A field asink doesn't know counts as a limit. A file asink can't read for sure is left out: it reads only the plainest YAML. What it knows of each tool's fields was tested in Claude Code, Codex and Grok Build, and is from the docs and source for Gemini CLI and Antigravity. A tool can change what a field means. | Partly |
| Something in a session imports a project's agents | `asink import` asks you in a terminal, and refuses where an AI tool's variables are set. An AI can get past both, or edit `agents.toml` itself. `--global` reads only your home folder. | Partly |
| Injected text in one tool's agent spreads to every tool through an import | None, as for any agent. You choose each one by its name and path, and the docs say to read it first. | Open |
| A private agent is committed after an import | A line before the question says that `agents.toml` is committed. asink doesn't look at what git ignores. The saved originals have a `.gitignore` of their own. | Partly |
| A value breaks out of its YAML or TOML field and adds a power | Values are checked, then written as escaped strings | Mitigated |
| A limited agent starts one with fewer limits, and so gets done what it can't do itself | asink withholds this from every limited agent unless `can` has `"agents"`, and refuses the word for every tool but Claude Code. A started agent has its own limits, not its parent's: in our test in Claude Code 2.1.358, one held to reading started one that ran commands and wrote files. Grok Build's command line reads Claude Code's copy, so the word works there too: in our test in 2.0.25, such an agent started one that ran a command and wrote a file, and could use an MCP server itself. In Claude Code, your own `deny` rules held for the agents it started. | Partly |
| A tool reads another tool's copy and ignores its limits | asink follows links in the tools' folders and refuses what it finds. Grok Build still reads `.claude/agents/`, and other tools may. Goose does, and ignores every limit there: in our test in Goose 1.64.0, an agent that's read-only in Claude Code ran a command and wrote a file. Only [docs/agents.md](docs/agents.md) says so, since asink can't know who runs Goose. `asink import` says so for Grok Build, and an agent that would be new to it there starts unchecked. | Partly |
| A skill gives itself power: tools without asking, hooks, a command that runs as it loads | Only shared fields are allowed. Commands Claude Code runs on loading, and `.claude` and `.claude-plugin` folders, are errors. | Mitigated |
| A skill pulls a file from outside itself into the AI's context with `@path` | Refused where Claude Code is known or likely to read one. The rest is in [docs/skills.md](docs/skills.md). | Partly |
| Text in an agent or skill steers the AI | None. It's instructions, and asink copies it as written. | Open |
| Text in an agent or skill hides words from whoever reviews it, but not from the AI | Characters you can't see are refused in an agent's text, and in a skill's `.md` and `.txt` files: controls, those that change the text's direction, Unicode's tags, and others with no width. So is a carriage return on its own in those files, which makes a terminal hide what comes before it. Those that emoji and some scripts need are allowed one at a time, where they belong, and so is one soft hyphen or left-to-right mark anywhere, and one right-to-left mark on a line with Hebrew, Arabic or other right-to-left letters. So a few bits a letter can still hide in the text, and on such a line, the marks and the letters themselves can still change the order the words show in. asink checks what a TOML string says, not how its line looks in `agents.toml`, so a right-to-left letter that's written as an escape, or that a `\` at a line's end joins on, counts too. It doesn't check comments. asink doesn't look in a skill's other files, or for letters that look alike. | Partly |
| A name or path adds lines or terminal codes to asink's messages | Anything that isn't plain is quoted and escaped | Mitigated |

### MCP servers (B4)

| Threat | Mitigation | Status |
|---|---|---|
| A cloned repository adds a server, which starts a program | `[mcp.<name>]` in a project is an error | Mitigated |
| Something in a session changes your servers through asink | Only `sync --global` and `init --global` change them, never a hook or `watch`. The AI can run those commands if it can run a shell. | Partly |
| asink replaces a server that's yours | A private record says which are asink's. Without it, every server counts as yours. | Mitigated |
| A secret ends up in a settings file, a message or a command line | Only names of variables are written. Known kinds of keys are refused, and never repeated. One asink can't recognise gets through. | Partly |

### Hooks (B5, B6, B7)

Your own hooks are in your home folder only. They run before a shell command, and their one answer is to block. They work in Claude Code, Codex, Grok Build and Antigravity, on macOS and Linux.

| Threat | Mitigation | Status |
|---|---|---|
| A project puts a program named `asink` where a home hook finds it | Home hooks name asink's Python by its full path, with `-I`. On Windows, a path that needs quotes can't be written that way for some tools. | Partly |
| The same, for a hook in a project, on Windows | `sync`, `check` and `init` report one. `NoDefaultCurrentDirectoryInExePath` stops it, if you set it. | Partly |
| A project's environment variables make asink's Python, or your script's, run other code | For asink's own, `-I` stops most. Your script gets the environment as it is, so `PYTHONPATH` can replace what it imports, unless its `run` has `-I` too, as [docs/hooks.md](docs/hooks.md) says to. A script started by its own path can also get another Python from the session's `PATH`. All of this works only once the tool treats the project as trusted. | Partly |
| A cloned repository adds or changes one of your hooks | Hooks come only from `~/.asink/`, and the command names no project | Mitigated |
| **A project's settings switch your hooks off** | In Antigravity, asink's hook gets a group of its own, with a random name (tested on 1.6.3). A project that learns the name can still switch it off. Nothing stops it in Claude Code, or in a Codex project you trust. For these two, `sync` and `check` run by hand print a note when they find such a setting. They don't see one for a single run, an administrator's, or every other case, so no note proves nothing. They read those files, also in folders above and a worktree's main checkout, through the same link checks as the rest, up to 1 MiB each. On macOS and Linux, a forged `.git` file can make asink look in a folder it names, but asink reads only whether hooks are off there, and uses that only if git's own file in it names the project back. On Windows it never looks there. | Partly |
| A changed, added or missing hook runs, or opens the gate, under an old approval | asink compares every hook, and every file in `~/.asink/hooks/`, with what you approved, and blocks on any difference. It doesn't see changes to code kept elsewhere, though `approve` prints a note about `-m` and `--option=path`, or to a file swapped between the check and the run. | Partly |
| A session's environment points asink at another record of approvals | Your home folder comes from the system's account database. If `HOME` disagrees, asink blocks. | Mitigated |
| The AI approves its own hook | `asink approve` needs a terminal, and refuses where an AI tool's variables are set. An AI that acts as you can get past both. | Partly |
| An AI takes asink's hooks out through asink | `sync` and `init` take an entry out only in a terminal, and not where an AI tool's variables are set. An AI can get past both, or edit the settings itself. | Partly |
| The hook fails, and the command runs anyway | asink blocks on any error, before the tool's time limit, and if the tool stops it. If asink can't start at all, Claude Code from 2.1.295 (by its docs), Codex from 0.173.0 and Grok Build's Terminal UI block too. Antigravity doesn't. | Partly |
| Codex skips the hook, without a word, until you review it there | `sync` and `check` say so until you tell `asink approve` that you have. An update of Codex can undo the review, and asink can't see that. | Partly |
| A command reaches the shell without the hook seeing it | None. Codex runs no hook for text sent to a shell that's already open, and by their docs, asink's hook doesn't see that in Antigravity either, nor the commands Claude Code runs as it loads a skill, or those of its Monitor tool before 2.1.314. | Open |
| A hostile command attacks the hook that checks it | asink passes it only as JSON on stdin. Your script must still treat it as text, never as code. | Partly |

### Programs asink runs (B5)

`asink upgrade` runs uv or pipx, except on Windows, where it prints the command for you to run. For MCP servers and hooks in your home folder, asink also runs `claude` and `codex`.

| Threat | Mitigation | Status |
|---|---|---|
| A project holds a program with the name of one of these, and asink runs it instead | From 0.17.0, asink looks only in the full paths on your `PATH`, never in the current folder, and on Windows takes only a `.exe`. Another folder of the project still counts if its full path is on your `PATH`. The command `asink upgrade` prints on Windows has the program's full path too, since cmd looks in the current folder first. If there's no way to write it that works in both cmd and PowerShell, or the program is pipx and its path needs quotes, asink gives only its name, and says to run it in your home folder. | Partly |
| A project's environment, such as `UV_DEFAULT_INDEX`, makes `asink upgrade`, or the command it prints on Windows, install from another place | None in asink. It works only once the tool or your shell takes the project's variables. | Open |

### Permissions (B8)

`allow`, `ask` and `deny` for shell commands, in your home folder only.

| Threat | Mitigation | Status |
|---|---|---|
| A cloned repository adds an `allow`, so its code runs without a question | `[permissions.<name>]` in a project is an error | Mitigated |
| Something in a session changes your rules through asink | Only `sync --global` and `init --global` change them, and they print each change. Without a terminal, or where an AI tool's variables are set, they never add an `allow`, or remove or weaken an `ask` or `deny`. An AI can get past both, or edit the tools' files itself. | Partly |
| A command breaks out of its rule and allows more | Commands hold only characters that mean nothing special in any tool's rules | Mitigated |
| An `allow` covers more than it seems to | A shell, or a program that starts others, is refused unless what it runs comes right after it. No list is complete. | Partly |
| An `allow` lets a command leave the sandbox | asink writes no `allow` for Codex or Antigravity | Mitigated |
| asink removes or loosens a rule of yours | A record says which rules are asink's, and without it, every rule is yours. In Gemini CLI, where the highest number wins, `allow` has the lowest and stays out of plan mode. `ask` can still turn a `deny` of yours with a lower number into a question. | Partly |
| A tool ignores a rule that asink reports as set | `check` compares files, not what a tool does with them. It names the parts of Grok Build and Antigravity that take no limits. A Gemini CLI project you trust can replace all your rules, and rules don't follow `CLAUDE_CONFIG_DIR` or `CODEX_HOME`, though `check` says if one is set. Antigravity may drop asink's rules when it saves a setting, which `check` then reports. | Partly |
| `check` repeats a secret from a rule of yours | It lists your rules that look like asink's, but hides those that seem to hold a key. One it can't recognise is shown. | Partly |

### Releases (B9)

| Threat | Mitigation | Status |
|---|---|---|
| A pull request publishes a release or reads a secret | Tests get read access only, and there's no stored PyPI token. Publishing needs a `v*` tag on `main`, and the maintainer's approval. | Mitigated |
| An action or build tool turns hostile | Actions are pinned to commits and `setuptools` to a version, and the jobs that run the tests and the build can't publish. A hostile build tool could still change the package, and approving a release wouldn't show that. | Partly |
| The maintainer's GitHub or PyPI account is taken over | Release tags can't be moved or deleted, and each release waits for the maintainer's approval. Someone in the maintainer's account could give it. | Open |

## Accepted risks

**Hooks and permissions are a guard against mistakes, not a security boundary.** They catch an AI that's about to run `git push --force`. A command written another way, such as `git -C . push`, gets past a rule for `git push`. They don't hold against a hostile project, or an AI set on getting around them. Use the tool's sandbox for that.

| Risk | Why | Accepted | Revisit when |
|---|---|---|---|
| A project's environment can take over asink's Python in a home hook | By then the tool trusts the project, which can run its own hooks anyway | Maintainer, 2026-12-23 | A tool applies a project's variables before you trust it, or while its hooks stay off |
| A project's settings can switch your hooks off, without the tool saying so | The switch is the tool's, and asink's hook can't report that it didn't run | Maintainer, 2026-12-23 | A tool lets your own settings win, or hooks start in projects |
| Codex before 0.173.0 lets a command through if asink can't start | It ignores the setting that blocks. asink warns, and still adds the hook, which works as long as asink starts. | Maintainer, 2026-12-23 | Few people use those versions |
| Claude Code before 2.1.295 lets a command through if asink can't start | As for Codex: asink warns, and the hook works as long as asink starts | Maintainer, 2026-12-23 | Few people use those versions |
| Antigravity lets a command through if asink can't start | It has no setting for it. [docs/hooks.md](docs/hooks.md) and `check` say so. | Maintainer, 2026-12-23 | Antigravity adds one |
| An AI with a shell can act as you: edit `~/.asink/`, or run `asink sync --global` | asink can't tell it from you. The tool's permissions can. | Maintainer, 2026-12-23 | A tool offers a way to tell them apart |
| `asink approve` records a program's path, not its contents, nor what a script loads from elsewhere | It would block after every update of Python or Node. A program found inside the project you're in, or in an active virtual environment, is refused. The path can still be in a project, if you wrote it in full, another project's folder is on your `PATH`, or a link of yours goes through one. `approve` shows the path. | Maintainer, 2026-12-23 | Hooks start in projects |
| A hook's own code can change unseen if `run` names it in a way asink doesn't recognise, such as `python3 -m name` or `--config=path` | asink can't know what every program does with its arguments. [docs/hooks.md](docs/hooks.md) says to keep a hook's code in `~/.asink/hooks/`, and `approve` prints a note about these two forms. | Maintainer, 2026-12-23 | Hooks start in projects |
| A script swapped between asink's check and its run would run unapproved | It needs a program already running as you, at that moment | Maintainer, 2026-12-23 | Hooks start in projects |
| A project's environment can change what your hook's script imports, and so let a command through | As for asink's Python: by then the tool trusts the project. `-I` in `run` closes it for `PYTHONPATH`. | Maintainer, 2026-12-23 | As for asink's Python |
| A Gemini CLI project you trust can switch off every rule in your home folder | The switch, `policyPaths`, is the tool's. [docs/permissions.md](docs/permissions.md) says to look for it before you trust a project. | Maintainer, 2026-12-23 | Gemini CLI lets your own rules win |
| After Grok Build's `/import-claude`, an `allow` you remove from asink lives on in Grok Build's own settings | asink doesn't edit that file. [docs/permissions.md](docs/permissions.md) says to remove it by hand. | Maintainer, 2026-12-23 | asink writes Grok Build's own rules |
| In Gemini CLI, asink's `ask` can turn your own `deny` into a question | A lower number would let your own `allow` beat asink's `ask`. [docs/permissions.md](docs/permissions.md) says to give your `deny` 999. | Maintainer, 2026-12-23 | Gemini CLI lets the strictest rule win |
| An `allow` can cover a program that runs anything, such as `python` or `make` | No list is complete, and you wrote the rule. [docs/permissions.md](docs/permissions.md) says so. | Maintainer, 2026-12-23 | Rules come from anywhere but your own file |
| You check an agent that asink left unchecked, and it then has more power, or fewer limits, in every tool it goes to | Its line says what changes, and nothing happens until you press enter. asink doesn't ask a second time. | Maintainer, 2026-12-24 | People report it |
| You import a private agent, and its text is committed in `agents.toml` and the copies | One line before the question says so. asink doesn't check what git ignores, or mark which agents are private. | Maintainer, 2026-12-24 | People report it |
| A tool changes what a field means, or Gemini CLI or Antigravity differs from its docs, so an agent that starts checked loses a limit | asink's lists are checked by hand on each release | Maintainer, 2026-12-24 | A tool changes its agent fields |
| A change made to an original between asink's last check and its write is lost | It needs an editor or program to save at that moment. The version asink read is saved. | Maintainer, 2026-12-24 | asink can replace a file only if it's unchanged |
| A whole Grok Build session run as a limited agent, with `GROK_AGENT=<name>`, ignores its limit | Someone has to choose to run a session that way. asink can't set any other limit there, and [docs/agents.md](docs/agents.md) says so. | Maintainer, 2026-12-24 | Grok Build applies `readonly` to a whole session |
| A limited agent with `can = ["agents"]` can start one with fewer limits, and tell it what to do. Text that misleads the first can reach the second. Grok Build's command line reads Claude Code's copy, so the same is true there, and the first can also use your MCP servers. | asink withholds this from every limited agent unless the word is there. Claude Code doesn't hold a started agent to its parent's limits. Your own `deny` rules in Claude Code still hold for the agents it starts there. [docs/agents.md](docs/agents.md) says so. | Not yet. Proposed on 2026-12-25, and waiting for the maintainer. | Claude Code can hold a started agent to its parent's limits, or to named agents, or another tool takes the word |
| A skill's `@path` after a quote or closing bracket can pass | Claude Code doesn't seem to read one there, though its docs don't say. A repository can commit `.claude/skills/` itself anyway. | Maintainer, 2026-12-23 | Claude Code documents where an `@path` counts |
| A skill's folder, swapped for a link and back while asink reads it, can bring in outside text | It needs a program already running as you | Maintainer, 2026-12-23 | Skills are read from anywhere but your own files |
| A link swapped in between asink's check and its read is followed | It needs a program already running as you, or another account that can write to the project, at that moment | Maintainer, 2026-12-23 | Python can open a path without following any link on Windows |
| A project's folder whose full path is on your `PATH` can hold a program that asink runs, or on Windows tells you to run, as uv or pipx, or runs as `claude` or `codex` | You, or a tool you use, put it there, and your own shell would run that program too | Maintainer, 2026-12-23 | asink runs one of these from a hook |
| A forged mark can delete a file in a skill's copy | Only one whose exact contents the attacker knows | Maintainer, 2026-12-23 | The mark's format changes |
| A secret asink doesn't recognise in `url` or `args` is written, printed and passed to `claude` | No list of patterns is complete. [docs/mcp-servers.md](docs/mcp-servers.md) says what it misses. | Maintainer, 2026-12-23 | A new kind of key is common |

## Controls and enforcement

| Class | Control | What keeps it |
|---|---|---|
| Writing outside the project | `_inside` in `paths.py` | Tests with planted links |
| Opening a link that leads to another computer | `_check_way` in `paths.py`, called before a project's file is opened | Tests that plant a link in each place asink opens. On Windows, a named pipe would show a file's link being opened, and a record of Python's own calls a folder's. With the check switched off, both do. |
| Running a project's program by name | `_find_program` in `paths.py`, and `_to_paste` for the command `asink upgrade` gives on Windows | Tests with a program of the same name in the current folder, one of them pasting that command into cmd and PowerShell on Windows |
| Losing your files | Headers, fingerprints, the records of MCP servers and permissions, and the order in which `import_agents` in `cli.py` saves and replaces | Tests that edit, add and interrupt, and one that stops an import at each step |
| Injected fields and text | A closed list of fields, one escaping function per format, `_named` and `escaped` | Tests with hostile values |
| Hidden text | `HIDDEN` in `source.py` | Tests that each kind is refused, and that ordinary text in several scripts is copied |
| Limits an import would lose | The tables at the top of `importer.py`, of what each tool's fields do | A test for each field and name. Checked in the real tools on each release. |
| Limits a tool can't enforce | The `LIMITS` table in `source.py` | A test for each row. Checked in the real tools on each release. |
| Power from a project | MCP servers, hooks and permissions are refused outside your home folder | Tests |
| Home settings changed behind your back | MCP servers, hook entries and permissions change only when you run asink, and permissions loosen only in a terminal of your own | Tests that a hook changes none of them, and of each way to loosen a rule |
| Unapproved hooks | The approval record, checked before any hook runs | A test for each kind of edit and deletion |
| Hooks switched off by a project | The random group name in Antigravity, and the wording in the README and [docs/hooks.md](docs/hooks.md) | A real run in each tool on each release |
| Copies out of date | `asink check` in CI, or as a pre-commit hook | Your own project's setup |

Not automated: no linter runs in CI. On pull requests, `uv audit` checks the packages in `uv.lock` for known vulnerabilities, and blocks a merge if it finds one. GitHub scans the repository for secrets, its Python and workflows for known kinds of mistakes (CodeQL), and its dependencies for known vulnerabilities (Dependabot alerts). CodeQL and Dependabot only report: neither blocks a merge. Every row that depends on a tool's behaviour can go stale when that tool updates.

## Secrets handling

- **asink needs none.** For MCP servers, you write a variable's name, and each tool reads its value.
- **`~/.asink/mcp.json`** holds each `url` and `args` as you wrote them, so only you can read it (mode 0600).
- **`~/.asink/permissions.json`** holds the rules asink added, also mode 0600. Commands that look like they hold a key are refused.
- **The approval record** is in `~/.local/state/asink/`, also private. It holds hashes, program paths and where asink's entry is in Codex's file, not scripts. It's outside `~/.asink/` so it doesn't travel with your dotfiles.
- **Your hook scripts** get the tool's environment, secrets included, as any hook does.
- **Releases** use PyPI's trusted publishing, so no token is stored or rotated.
- **This repository** has GitHub's secret scanning and push protection on. They catch known kinds of keys only.
- **If a secret gets out,** rotate it first. Deleting it from a file doesn't take it back, and it stays in git's history.

## Supply chain

- **One runtime dependency,** `questionary`, and what it needs. It loads only for the checkboxes in `init` and `import`, never in a hook. Users get the newest version that fits, not the one in `uv.lock`.
- **Actions** are pinned to commits. Dependabot proposes updates weekly, a week after each comes out.
- **CI permissions** start from none. Each job lists what it needs. Only the PyPI job can ask for a publishing identity, and only the GitHub Release job can write to the repository.
- **Releases** run every test first, on macOS, Linux and Windows, then build without a cache, and wait for the maintainer's approval before publishing.
- **`main`** takes changes only through a pull request whose tests pass. It needs no second reviewer, since there's one maintainer.

## Deliberately not

- **Stopping a repository from defining its own hooks, agents or MCP servers.** It can commit each tool's own files without asink. asink's job is to add no new way in.
- **Judging the text of agents and skills.** Read them before you use them, as you would a script.
- **Protecting you from a program already running as you.** It can change asink, the tools and your files directly.
- **Sandboxing.** An agent with `shell` can do what a shell can. That's for the tool to limit.
- **Hooks, MCP servers and permissions in projects.** None is built, and a project's `allow` never will be. Hooks in projects need the open points in [Approving hooks](ARCHITECTURE.md#approving-hooks-h1) settled first.
- **Hooks on Windows, in Gemini CLI, and in Grok Build's Agents Window.** asink refuses the first two, and says that the third is untested.
