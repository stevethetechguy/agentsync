# agentsync

Keep one `agents/` folder as the source of truth, and copy those agents into the folders Claude, Grok, Gemini, and ChatGPT/Codex actually read.

## Install

From a clone of this repo:

```bash
pip install -e .
```

## Use it in a project

From the project root:

```bash
agentsync install
```

That creates `agents/` if needed, writes the tool hook files, syncs any agent copies, and starts the watcher.

Put agent files in `agents/`. Each file needs `name` and `description` in the frontmatter. The filename must match `name`.

```markdown
---
name: example-qa
description: Answers questions about this project.
readonly: true
---

You answer questions about this project. You do not edit files.
```

## Commands

```bash
agentsync install   # set up hooks, sync, and start the watcher
agentsync sync      # copy once
agentsync start     # start the watcher in the background
agentsync watch     # watch in the foreground
```

While the watcher is running, saving a file in `agents/` updates every tool copy.

## What it writes

- Claude Code: `.claude/agents/`
- Grok Build: `.cursor/agents/` and `.grok/agents/`
- Gemini CLI: `.gemini/agents/`
- ChatGPT / Codex: `.codex/agents/`
