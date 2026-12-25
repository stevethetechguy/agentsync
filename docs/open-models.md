# Using open models

[README](../README.md) · [Install](install.md) · [Agents](agents.md) · [Import](import.md) · **Open models** · [Every project](global.md) · [Skills](skills.md) · [MCP servers](mcp-servers.md) · [Hooks](hooks.md) · [Permissions](permissions.md) · [Files](files.md) · [Commands](commands.md)

You can run asink's agents on a model on your own computer, with a server such as [Ollama](https://ollama.com). You set this up in each AI tool, not in asink.

| Tool | Works with Ollama |
|---|---|
| Claude Code, Codex, Grok Build | Yes, as below |
| Gemini CLI, Antigravity | Their docs show no setting for it. Both can use another address, but only for a server that speaks Gemini's API, which Ollama doesn't. |

## Before you start

1. Install Ollama, and download a model that can use tools.
2. Give it a context of at least 64,000 tokens, as Ollama advises for coding. The default can be as low as 4,000. More context needs more memory. [Ollama's guide](https://docs.ollama.com/context-length) shows how.

In the examples, replace the model's name with one that `ollama list` shows. If you already have the settings file, add these lines to it. If the server is on another computer, use `https`, since your code and prompts go to it.

This changes the model only. The tool may still contact its maker.

## Claude Code

In `~/.claude/settings.json`:

```json
{
  "model": "qwen3-coder",
  "env": {
    "ANTHROPIC_BASE_URL": "http://localhost:11434",
    "ANTHROPIC_AUTH_TOKEN": "ollama",
    "ANTHROPIC_API_KEY": "",
    "CLAUDE_CODE_MAX_CONTEXT_TOKENS": "65536",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "qwen3-coder",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "qwen3-coder",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "qwen3-coder"
  }
}
```

The token can be any word, but Claude Code won't start without one. Don't use a real key. The last three lines are for agents that ask for `opus`, `sonnet` or `haiku`.

This changes every project. To go back, remove these lines.

## Codex

In `~/.codex/config.toml`, above any `[section]`:

```toml
model = "gpt-oss:20b"
model_provider = "ollama"
model_context_window = 65536
```

Codex may warn that it doesn't know the model. It still runs. It needs no key.

## Grok Build

In `~/.grok/config.toml`:

```toml
[models]
default = "local"

[model.local]
model = "qwen3-coder"
base_url = "http://localhost:11434/v1"
api_backend = "chat_completions"
context_window = 65536
```

It needs no key.

## Your agents

Run `asink sync` as usual. An agent with no `model` uses the model you set above. To give one agent its own:

```toml
[agents.helper]
description = "Does small jobs"
model = { claude-code = "qwen3-coder", codex = "gpt-oss:20b" }
instructions = "..."
```

asink doesn't check that the model exists. If it doesn't, the tool says so when the agent starts.

An agent's limits stay the same, because the tool enforces them, not the model. A small model may follow instructions less well, and be easier to mislead.

---

Connection settings checked on 2026-12-25 with Claude Code 2.1.358, Codex 0.180.0 and Grok 2.0.25, against a stand-in for Ollama's API. No real model was run.
