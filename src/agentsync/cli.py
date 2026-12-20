"""agentsync command line."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
PID_FILE = ROOT / ".agents-watch.pid"
LOG_FILE = ROOT / ".agents-watch.log"
SOURCE_DIR = ROOT / "agents"
CLI = "agentsync"

MARKDOWN_TARGETS = {
    "claude": ROOT / ".claude" / "agents",
    "cursor": ROOT / ".cursor" / "agents",
    "grok": ROOT / ".grok" / "agents",
    "gemini": ROOT / ".gemini" / "agents",
}
CODEX_DIR = ROOT / ".codex" / "agents"


def parse_agent(path: Path) -> tuple[dict[str, str], str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError(f"{path} must start with YAML frontmatter")

    end = text.find("\n---\n", 4)
    if end == -1:
        raise ValueError(f"{path} is missing the closing frontmatter marker")

    meta: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if not line.strip():
            continue
        if ":" not in line:
            raise ValueError(f"{path} has a frontmatter line without ':' : {line}")
        key, value = line.split(":", 1)
        meta[key.strip()] = value.strip()

    if "name" not in meta or "description" not in meta:
        raise ValueError(f"{path} needs name and description")

    body = text[end + 5 :].lstrip("\n")
    if not body.endswith("\n"):
        body += "\n"
    return meta, body


def is_readonly(meta: dict[str, str]) -> bool:
    return meta.get("readonly", "false").lower() in {"true", "yes", "1"}


def markdown_frontmatter(tool: str, meta: dict[str, str]) -> str:
    lines = [
        "---",
        f"name: {meta['name']}",
        f"description: {meta['description']}",
    ]
    readonly = is_readonly(meta)

    if tool == "claude":
        if readonly:
            lines.append("tools: Read, Grep, Glob")
        lines.append("model: inherit")
    elif tool in {"cursor", "grok"}:
        if readonly:
            lines.append("readonly: true")
        lines.append("model: inherit")
    elif tool == "gemini":
        lines.append("kind: local")
        if readonly:
            lines.extend(["tools:", "  - read_file", "  - grep_search"])
        lines.append("model: inherit")
    else:
        raise ValueError(f"unknown markdown tool: {tool}")

    lines.append("---")
    return "\n".join(lines) + "\n\n"


def toml_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"""', '\\"""')


def codex_toml(meta: dict[str, str], body: str) -> str:
    instructions = body.replace("`", "")
    return (
        f'name = "{meta["name"]}"\n'
        f'description = "{meta["description"]}"\n'
        f'developer_instructions = """\n{toml_escape(instructions)}"""\n'
    )


def write_if_changed(path: Path, content: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.write_text(content, encoding="utf-8")
    return True


def source_agents() -> list[Path]:
    if not SOURCE_DIR.is_dir():
        raise FileNotFoundError(f"missing source folder: {SOURCE_DIR}")
    return sorted(SOURCE_DIR.glob("*.md"))


def sync_once() -> list[str]:
    changed: list[str] = []
    sources = source_agents()
    wanted = {path.stem for path in sources}

    for source in sources:
        meta, body = parse_agent(source)
        if meta["name"] != source.stem:
            raise ValueError(f"{source} name must match the filename")

        for tool, folder in MARKDOWN_TARGETS.items():
            target = folder / f"{source.stem}.md"
            content = markdown_frontmatter(tool, meta) + body
            if write_if_changed(target, content):
                changed.append(str(target.relative_to(ROOT)))

        codex_target = CODEX_DIR / f"{source.stem}.toml"
        if write_if_changed(codex_target, codex_toml(meta, body)):
            changed.append(str(codex_target.relative_to(ROOT)))

    for folder in [*MARKDOWN_TARGETS.values(), CODEX_DIR]:
        if not folder.is_dir():
            continue
        for existing in folder.iterdir():
            if existing.suffix not in {".md", ".toml"}:
                continue
            if existing.stem not in wanted:
                existing.unlink()
                changed.append(f"removed {existing.relative_to(ROOT)}")

    return changed


def snapshot() -> dict[str, float]:
    return {str(path): path.stat().st_mtime for path in source_agents()}


def watch() -> None:
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    print("agentsync: watching agents/ for changes. Press Ctrl+C to stop.")
    last = snapshot()
    sync_once()
    try:
        while True:
            time.sleep(0.5)
            current = snapshot()
            if current != last:
                changed = sync_once()
                if changed:
                    print("Synced:")
                    for item in changed:
                        print(f"  {item}")
                last = snapshot()
    finally:
        if PID_FILE.exists() and PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
            PID_FILE.unlink()


def watcher_running() -> bool:
    if not PID_FILE.exists():
        return False
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    except ValueError:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def start_watch() -> None:
    if watcher_running():
        return
    log = LOG_FILE.open("a", encoding="utf-8")
    process = subprocess.Popen(
        [sys.executable, "-m", "agentsync", "watch"],
        cwd=ROOT,
        stdout=log,
        stderr=log,
        start_new_session=True,
    )
    PID_FILE.write_text(str(process.pid), encoding="utf-8")


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def ensure_command(entries: list, command: str, nested: bool, matcher: str | None = None) -> None:
    for entry in entries:
        if nested:
            for hook in entry.get("hooks", []):
                if hook.get("command") == command:
                    return
        elif entry.get("command") == command:
            return

    if nested:
        item: dict = {"hooks": [{"type": "command", "command": command}]}
        if matcher:
            item["matcher"] = matcher
        entries.append(item)
    else:
        entries.append({"command": command})


def install() -> None:
    SOURCE_DIR.mkdir(exist_ok=True)

    claude = load_json(ROOT / ".claude" / "settings.json")
    claude_hooks = claude.setdefault("hooks", {})
    ensure_command(claude_hooks.setdefault("SessionStart", []), f"{CLI} start", nested=True)
    ensure_command(
        claude_hooks.setdefault("PostToolUse", []),
        f"{CLI} sync",
        nested=True,
        matcher="Write|Edit",
    )
    save_json(ROOT / ".claude" / "settings.json", claude)

    cursor = load_json(ROOT / ".cursor" / "hooks.json")
    cursor["version"] = 1
    cursor_hooks = cursor.setdefault("hooks", {})
    ensure_command(cursor_hooks.setdefault("sessionStart", []), f"{CLI} start", nested=False)
    ensure_command(cursor_hooks.setdefault("afterFileEdit", []), f"{CLI} sync", nested=False)
    save_json(ROOT / ".cursor" / "hooks.json", cursor)

    gemini = load_json(ROOT / ".gemini" / "settings.json")
    gemini_hooks = gemini.setdefault("hooks", {})
    after_tool = gemini_hooks.setdefault("AfterTool", [])
    gemini_command = f"{CLI} sync"
    found = False
    for entry in after_tool:
        for hook in entry.get("hooks", []):
            if hook.get("command") == gemini_command:
                found = True
    if not found:
        after_tool.append(
            {
                "matcher": "write_file|replace",
                "hooks": [
                    {
                        "name": "agentsync",
                        "type": "command",
                        "command": gemini_command,
                        "timeout": 10000,
                    }
                ],
            }
        )
    save_json(ROOT / ".gemini" / "settings.json", gemini)

    codex = load_json(ROOT / ".codex" / "hooks.json")
    codex_hooks = codex.setdefault("hooks", {})
    ensure_command(codex_hooks.setdefault("SessionStart", []), f"{CLI} start", nested=True)
    ensure_command(
        codex_hooks.setdefault("PostToolUse", []),
        f"{CLI} sync",
        nested=True,
        matcher="apply_patch|Edit|Write",
    )
    save_json(ROOT / ".codex" / "hooks.json", codex)

    gitignore = ROOT / ".gitignore"
    needed = [".agents-watch.pid", ".agents-watch.log"]
    existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
    missing = [line for line in needed if line not in existing.splitlines()]
    if missing:
        prefix = "" if not existing or existing.endswith("\n") else "\n"
        gitignore.write_text(existing + prefix + "\n".join(missing) + "\n", encoding="utf-8")


def print_changed(changed: list[str]) -> None:
    if changed:
        print("Synced:")
        for item in changed:
            print(f"  {item}")
    else:
        print("Already in sync.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync agents/ to each tool folder")
    parser.add_argument("command", choices=["install", "sync", "watch", "start"])
    args = parser.parse_args()

    try:
        if args.command == "install":
            install()
            if SOURCE_DIR.is_dir() and any(SOURCE_DIR.glob("*.md")):
                print_changed(sync_once())
            start_watch()
            print("agentsync installed.")
            return 0
        if args.command == "sync":
            print_changed(sync_once())
            return 0
        if args.command == "watch":
            watch()
            return 0
        start_watch()
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"agentsync failed: {error}", file=sys.stderr)
        return 1
