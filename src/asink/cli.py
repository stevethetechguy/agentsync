"""asink: write your AI coding agents once, in .asink/agents.toml, and copy them into the
format each coding tool reads."""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Collection, Iterator

from . import __version__
from .entries import _check_hook_commands, _check_python, _hook_files, _hook_notice, _hook_problems, _sync_hooks, gate_notice, report_gates, review_codex, switched_off, sync_gates
from .hooks import ai_mark, approve, by_hand, hook_reply, own_terminal, run_hooks
from .importer import IMPORTED, Found, Original, added_text, check_same, find_agents, save_place, saved
from .mcp import report_servers, server_notice, sync_servers
from .paths import (
    CODEX_FOLDER, HOOK_FILES, MARKDOWN_FOLDERS, SKILL_COPIES, TOOLS, _apply, _at, _check_way, _command, _contents, _copy_folders, _find_program,
    _from_home, _inside, _message, _named, _read, _real, _to_paste, _where, _windows_order, _write, check_version, escaped, find_root, is_home, shown,
)
from .permissions import permission_notice, report_permissions, sync_permissions
from .skills import SKILLS, make_changes, plan_skills, report_skills, watched_skills
from .source import (
    ASKS, CONFIG, FINGERPRINT_SLOT, GRANTS, LOCAL, LOCAL_SOURCE, MARKER, MCP_ASKS, MOST_PROBLEMS, MOST_SAID, MOST_SOURCE, SOURCE, Agent, Unenforced, _block, _header_in, _read_source, _string, _unmet, check_tools, generated, load_agents,
    load_config, parse_sections, problems_in, read_agents, refuse,
)

GITIGNORE_HEADER = "# asink: local agents and their copies"
CONFIG_HEADER = """\
# asink settings. Run {init} to change them with checkboxes, or edit this file.
# tools: the tools that get a copy of each agent. They are claude-code, codex,
# gemini-cli, grok-build and antigravity.
"""
STARTER = """\
# Your AI coding agents. asink copies each one into the format of Claude Code, Codex,
# Gemini CLI, Grok Build and Antigravity. Add one like this, then run {sync}:
#
# [agents.reviewer]
# description = "Reviews code changes for bugs. Use after making edits."
# instructions = '''
# You review the current changes for bugs, missing tests and unclear names.
# Report what you find.
# '''
"""
# The most files and folders _check_reach looks at in each tool's folder of agents, since it runs in hooks.
MOST_ENTRIES = 10_000
# A name YAML reads as text without quotes: not one that starts with a digit, as 123 or 2024-01-01 do,
# or a word YAML 1.1 or 1.2 reads as true, false or null.
PLAIN_NAME = re.compile(r"(?!(?:y|n|yes|no|on|off|true|false|null)\Z)[a-z][a-z0-9-]*")
# Programs that cmd.exe runs for the word asink: the extensions in Windows' PATHEXT, as it comes, .py and .pyw,
# which Python's installer can add to it, and .ps1. On Windows, those in your own PATHEXT too (_stand_ins).
STAND_INS = {
    f"asink{extension}"
    for extension in (".com", ".exe", ".bat", ".cmd", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msc", ".cpl", ".py", ".pyw", ".ps1")
}
MOST_TOLD = 3  # problems that a sync hook tells the AI about
# The exit code for a bug in asink, where 1 is for a problem in your files, 2 for a command it doesn't know, and 130 for Ctrl+C. It's
# EX_SOFTWARE in sysexits.h. No tool gets it: asink sync --hook exits with 0 on any error, and asink hook with 0 or 2, which blocks.
BUG = 70
# Every file and folder asink may open in a project, but for the files in the copies' folders. _check_ways looks where each leads first.
PROJECT_PATHS = (SOURCE, LOCAL_SOURCE, CONFIG, IMPORTED, ".gitignore", ".agents", *MARKDOWN_FOLDERS.values(), CODEX_FOLDER, SKILLS, SKILL_COPIES, *HOOK_FILES)


# Writing each tool's format.


def _header(agent: Agent) -> str:
    source = LOCAL_SOURCE if agent.local else SOURCE
    return f"# {MARKER} from {source}. Edit that file instead. Fingerprint: {FINGERPRINT_SLOT}"


def _fingerprinted(text: str) -> str:
    return text.replace(FINGERPRINT_SLOT, _fingerprint(text), 1)


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def edited_by_hand(text: str) -> bool:
    """Whether a copy no longer matches the fingerprint asink wrote into it, or has lost it. A
    copy with a merge conflict at its header doesn't count: nobody needs it kept, so it's rewritten."""
    found, conflict = _header_in(text)
    fingerprint = found.group(1)
    unsigned = text.replace(f"Fingerprint: {fingerprint}", f"Fingerprint: {FINGERPRINT_SLOT}", 1)
    return not conflict and _fingerprint(unsigned) != fingerprint


def render_markdown(tool: str, agent: Agent) -> str:
    # A JSON string is also a valid YAML string, so quotes and colons are safe.
    name = agent.name if PLAIN_NAME.fullmatch(agent.name) else _string(agent.name)
    lines = ["---", _header(agent), f"name: {name}", f"description: {_string(agent.description)}"]
    if tool == "gemini":
        lines.append("kind: local")
    if agent.limited:
        lines += _limits(tool, agent)
    # Antigravity's models are plain words it reads as they are.
    model = agent.model.get(next(name for name, (_, formats, _) in TOOLS.items() if tool in formats))
    lines += [f"model: {'inherit' if model is None else model if tool == 'antigravity' else _string(model)}", "---"]
    return "\n".join(lines) + "\n\n" + agent.instructions


def _limits(tool: str, agent: Agent) -> list[str]:
    """The lines that hold an agent to its limits. plan() has checked the tool can enforce them."""
    if tool in ("cursor", "grok"):
        return ["readonly: true"]
    grants = GRANTS[tool]
    names = [name for word in ("read", *(agent.can or ())) for name in grants[word]]
    names += [grants["mcp"].format(server) for server in agent.mcp or ()]
    return [f"tools: {', '.join(names)}"] if tool == "claude" else ["tools:", *(f"  - {name}" for name in names)]


def render_codex(agent: Agent) -> str:
    model = f"model = {_string(agent.model['codex'])}\n" if "codex" in agent.model else ""
    return (
        f"{_header(agent)}\n"
        f"name = {_string(agent.name)}\n"
        f"description = {_string(agent.description)}\n"
        f"{model}"
        f"developer_instructions = {_block(agent.instructions)}\n"
    )


# Syncing.


def _check_ways(root: Path) -> None:
    """_check_way for each of PROJECT_PATHS, before a command opens any."""
    for rel in PROJECT_PATHS:
        _check_way(root, rel)


def _check_set_up(root: Path) -> None:
    """An error before asink init, or in the wrong folder, for each command that needs it. With only one of these files gone, reading it says so."""
    _check_ways(root)
    if any(os.path.lexists(root / rel) for rel in (SOURCE, CONFIG)):
        return
    for rel in (SOURCE, CONFIG):
        _inside(root, rel)  # an error if a link or permissions hide it
    fix = "To set up every project at once, run asink init --global. For one project, run asink init in it." if is_home(root) else "Run asink init here, or go to the project where you did."
    raise ValueError(f"asink isn't set up in {_where(root)}. {fix}")


def plan(
    root: Path, tools: list[str] | None = None, files: dict[str, str | None] | None = None, agents: list[Agent] | None = None, originals: Collection[str] = (),
) -> dict[str, str | None]:
    """Every change to make, as each file's new text, or None to remove it: the files given, by
    init, then the .gitignore lines that keep local agents out of git, then the copies, with the
    old ones removed, including those of tools no longer in config.toml, or in tools if given,
    or in an agent's tools. Only files asink generated are ever removed or overwritten, so agents
    you make in a tool's folder are left alone. A copy edited by hand is an error, never
    overwritten, and so is an agent's limit that a tool can't enforce, a symlink that gives two tools
    one file for different copies, and a change one takes out of the project, all before any is made.
    import gives the agents, before they're in agents.toml, and the originals, which are yours but can go, since it saves them first."""
    _check_ways(root)
    _no_stand_ins(root)
    # next, so a project without asink's files hears about agents.toml, unless init is starting it
    agents = load_agents(root, missing_ok=SOURCE in (files or {})) if agents is None else agents
    tools = load_config(root) if tools is None else tools
    refuse(_check_limits(agents, tools), Unenforced)
    wanted, limited = {}, {}  # the copies' text, and the tool and agent of each one with limits
    for agent in agents:
        for tool, fmt in [(tool, fmt) for tool in tools for fmt in TOOLS[tool][1]]:
            rel = f"{CODEX_FOLDER}/{agent.stem}.toml" if fmt == "codex" else f"{_at(root, MARKDOWN_FOLDERS[fmt])}/{agent.stem}.md"
            # An agent's tools that aren't in config.toml are skipped, so dropping a tool removes all its copies.
            if not agent.tools or tool in agent.tools:
                wanted[rel] = _fingerprinted(render_codex(agent) if fmt == "codex" else render_markdown(fmt, agent))
                if agent.limited:
                    limited[rel] = tool, agent.name
    current = {}
    for folder in _copy_folders(root):
        for path in sorted((root / folder).glob("[!.]*")):  # not names that start with a dot: no copy's does, and _write writes those first
            _check_way(root, rel := f"{folder}/{path.name}")
            current[rel] = _read(path)
    writes = {rel: text for rel, text in wanted.items() if current.get(rel) != text}
    needed, folded = _check_links(root, wanted), {rel.casefold(): rel for rel in wanted}

    def can_go(rel: str) -> bool:
        """Whether a file no longer wanted can go: not if a symlink makes it the only file of a copy that is
        wanted, unless it's that copy under a name that differs only in case, which is how it gets renamed."""
        if needed.isdisjoint(_hops(root / rel)[:1]):
            return True
        copy = root / folded.get(rel.casefold(), "")
        return copy != root and os.path.lexists(copy) and os.path.samestat(copy.lstat(), (root / rel).lstat())

    stale = [rel for rel, text in current.items() if rel not in wanted and (generated(text) or rel in originals) and can_go(rel)]
    changes = dict(files or {})
    # The .gitignore lines go before the copies, so git never sees a local agent's. init adds them before there is one.
    if not is_home(root) and (files is not None or (root / LOCAL_SOURCE).is_file()) and (ignored := ignore_local(root)):
        changes[".gitignore"] = ignored
    changes |= writes | dict.fromkeys(stale) | plan_skills(root, tools)
    for rel in changes:
        _inside(root, rel)
    _check_reach(root, tools, limited, stale, [agent.name for agent in agents if agent.limited])
    # Names that differ only in case, such as Reviewer.md and reviewer.md, or Weiß.md and weiss.md, are one
    # file on macOS, which folds case as Unicode does, and the first two on Windows, so they count as one everywhere.
    # None: removed as it was read, as by a hook running at the same time, so not yours
    theirs = [rel for rel, text in current.items() if rel.casefold() in folded and text is not None and not generated(text) and rel not in originals]
    if theirs:  # such as your own agent with the same name, or a copy whose header was lost
        one = len(theirs) == 1
        raise ValueError(
            f"{', '.join(map(_named, theirs))} {'has' if one else 'have'} no asink header, so asink won't overwrite {'it' if one else 'them'}. "
            + (f"Move or delete {'it' if one else 'them'}, then run {_command(root, 'import')} again." if originals else  # the agent may not be in agents.toml yet
               f"Rename the agent in {SOURCE}, take it out of there, or move {'the file' if one else 'those files'} out, then run {_command(root, 'sync')}.")
        )
    edited = [rel for rel in [*writes, *stale] if generated(current.get(rel)) and edited_by_hand(current[rel])]
    if edited:
        one = len(edited) == 1
        # The fingerprint doesn't say who edited it: you, a teammate, an AI or a formatter.
        sources = dict.fromkeys(LOCAL_SOURCE if Path(rel).stem.endswith(LOCAL) and not is_home(root) else SOURCE for rel in edited)
        raise ValueError(
            f"{', '.join(map(_named, edited))} {'was' if one else 'were'} edited after asink wrote {'it' if one else 'them'}. To keep the change{'' if one else 's'}, "
            f"make {'it' if one else 'them'} in {' and '.join(sources)}. Then delete {'the copy' if one else 'those copies'} and run {_command(root, 'sync')}."
        )
    return changes


def _check_limits(agents: list[Agent], tools: list[str]) -> Iterator[str]:
    """A problem for each agent that goes to a tool that can't enforce its limits, since its copy there would look
    limited but not be. It names every such tool, and how to fix it."""
    for agent in agents:
        # Each tool in config.toml the agent goes to, with what it asks that the tool can't do.
        unmet = {tool: asks for tool in dict.fromkeys(tools) if (not agent.tools or tool in agent.tools) and (asks := _unmet(tool, agent))}
        if not unmet:
            continue
        reasons = [f"{TOOLS[tool][0]} can't {ASKS[asks[0]][1].format(one='one' if i else 'an agent')}" for i, (tool, asks) in enumerate(unmet.items())]
        reason = ", and ".join(filter(None, [", ".join(reasons[:-1]), reasons[-1]]))
        only_mcp = all(ask in MCP_ASKS for asks in unmet.values() for ask in asks)  # so its other limits can stay
        servers = f"mcp = {json.dumps(agent.mcp)}"
        if only_mcp:
            limit, drop = f"have {servers}", f"delete the mcp line, so {agent.name} can't use those servers in any tool"
        else:
            limit = "be readonly" if agent.readonly else f"be held to can = {json.dumps(agent.written)}"
            limit += f" with {servers}" if agent.mcp else ""
            line = "readonly" if agent.readonly else "can"
            lines = f"{line} line" if agent.mcp is None else f"{line} and mcp lines"  # mcp needs one of them
            drop = f"delete the {lines}, which removes all of {agent.name}'s limits"
        rest = [tool for tool in dict.fromkeys(agent.tools or tools) if not _unmet(tool, agent)]
        fixes = [f"leave {'it' if len(unmet) == 1 else 'them'} out with tools = {json.dumps(rest)}"] if rest else []
        if unmet.get("grok-build") == ["no web"]:  # so with the web, it could enforce the rest
            fixes.append(f"to keep Grok Build, use can = {json.dumps([*agent.written, 'web'])}, which allows the web in every tool")
        if only := [tool for tool, asks in unmet.items() if asks == ["agents"]]:  # so without it, these could enforce the rest
            keep = f"to keep {' and '.join(TOOLS[tool][0] for tool in only)}, " if len(only) < len(unmet) else ""
            fixes.append(f'{keep}take "agents" out of can')
        fix = ", or ".join([*fixes, drop]) if len(fixes) < 2 else f"{fixes[0]}. Or {fixes[1]}. Or {drop}"  # last, as it keeps no limit
        if "grok-build" in unmet and "claude-code" in rest and "claude-code" in tools:  # it reads .claude/agents/ too
            fix += f". Without its own copy, Grok Build can still load {agent.name}'s Claude Code copy, without all its limits"
        yield f"{LOCAL_SOURCE if agent.local else SOURCE}: [agents.{agent.name}]: {reason}, so {agent.name} can't {limit} there. {fix[0].upper()}{fix[1:]}."


def _check_links(root: Path, wanted: dict[str, str]) -> set[tuple[int, int, str]]:
    """An error if symlinks lead two copies that differ to one file, where each would replace the other.
    Returns each place a wanted copy's path goes through (_hops), where nothing may be removed."""
    needed, found = set(), {}
    for rel, text in wanted.items():
        if not (hops := _hops(root / rel)):
            continue
        needed.update(hops)
        other = found.setdefault(_folded(hops[-1]), rel)
        if wanted[other] != text:
            raise ValueError(
                f"{_named(other)} and {_named(rel)} lead to the same file{_joined(root, rel, other)}, but each needs a copy of its own. "
                f"Remove the link, then run {_command(root, 'sync')}."
            )
    return needed


def _check_reach(root: Path, tools: list[str], limited: dict[str, tuple[str, str]], stale: list[str], agents: list[str]) -> None:
    """An error if a tool would find another tool's copy of an agent with limits, since it may ignore them:
    if its folder of agents, or anywhere a symlink in that folder leads, is or holds where the copy goes.
    Links are followed as a tool would, each folder once, and one that leads nowhere yet counts too.
    Also if a tool would find an old copy of such an agent below its folder, as one a link put there leaves once
    the link is gone. Only one asink wrote, by its header, and won't remove now, as it does those in stale."""
    holds: dict[tuple[int, int, str], list[tuple[str, Path, Path]]] = {}  # the copies in each place, where each is, and that place's path
    place_of = functools.cache(lambda path: _folded(_place(path)))  # since most copies share their folders
    for rel in limited:
        try:
            copy = _real(root / rel)
        except OSError:  # a loop, which is no copy
            continue
        for above in (copy, *copy.parents):
            holds.setdefault(place_of(above), []).append((rel, copy, above))
    names = {f"{agent}{suffix}.md": agent for agent in agents for suffix in ("", LOCAL)}
    known = {*holds, *(_folded(hops[0]) for rel in stale if (hops := _hops(root / rel)))}
    for tool, fmt in [(tool, fmt) for tool in dict.fromkeys(tools) for fmt in TOOLS[tool][1] if agents and fmt != "codex"]:  # Codex reads only TOML
        folder = Path(_at(root, MARKDOWN_FOLDERS[fmt]))
        seen, entries, todo = set(), 0, [folder]
        while todo:
            path = todo.pop()  # as the tool reaches it, from root
            try:
                _check_way(root, path)
                real = _real(root / path)
                place = place_of(real)
                for rel, copy, above in holds.get(place, ()):
                    owner, agent = limited[rel]
                    found = path / copy.relative_to(above)
                    if owner != tool and (fmt != "gemini" or found.parent == folder):  # Gemini CLI reads no subfolder
                        found = found.as_posix()
                        raise ValueError(
                            f"{TOOLS[tool][0]} would read {TOOLS[owner][0]}'s copy of {agent}, {_named(rel)}, as {_named(found)}{_joined(root, found, rel)}, "
                            f"and may ignore its limits. Remove the link, then run {_command(root, 'sync')}."
                        )
                agent = names.get(real.name.casefold())
                if agent and fmt != "gemini" and path.parent != folder and place not in known and generated(_read(real)):
                    # The first link below the tool's folder. Never one above it, such as ~/.claude to your dotfiles, which holds far more.
                    below = [step for step in (*reversed(path.parents), path) if step != folder and step.is_relative_to(folder)]
                    link = next((step for step in below if (root / step).is_symlink() or (root / step).is_junction()), None)
                    # Through a link, it may be another project's, which still updates it, so it's not for you to delete.
                    origin = f"elsewhere, through the link {_named(link.as_posix())}" if link else "but no longer updates"
                    raise ValueError(
                        f"{TOOLS[tool][0]} would read {_named(path.as_posix())}, a copy of {agent} that asink wrote {origin}, "
                        f"which may not have its limits. {'Remove the link' if link else 'Delete it'}, then run {_command(root, 'sync')}."
                    )
                if place in seen or not real.is_dir() or fmt == "gemini" and path != folder:
                    continue
                seen.add(place)
                with os.scandir(real) as inside:
                    for entry in inside:
                        entries += 1
                        if entries > MOST_ENTRIES:
                            break
                        if entry.is_symlink() or entry.is_junction() or entry.is_dir() or entry.name.casefold() in names:
                            todo.append(path / entry.name)
            except OSError:  # a loop, or a folder you can't read, and nor can the tool
                continue
            if entries > MOST_ENTRIES:
                if all(owner == tool for owner, _ in limited.values()):  # no other tool's copy to find, so your own files never stop a sync
                    break
                raise ValueError(
                    f"{_named(folder.as_posix())} holds, or links to, more than {MOST_ENTRIES:,} files and folders, too many for asink to check that no link there "
                    f"leads to another tool's copy of an agent with limits. Move some of them out, or remove a link in it that leads to so many, then run {_command(root, 'sync')}."
                )


def _place(path: Path) -> tuple[int, int, str]:
    """Where a path with no symlinks in it is: the nearest folder that exists, by its device and inode, and the rest of
    the path from there. Not a file's own inode, since hard links share one, and a copy is always written as a new file."""
    folder, rest = path, ""
    while not folder.is_dir():
        folder, rest = folder.parent, f"{folder.name}/{rest}" if rest else folder.name
    return folder.stat().st_dev, folder.stat().st_ino, rest


def _folded(place: tuple[int, int, str]) -> tuple[int, int, str]:
    """place, the same for names that differ only in case, which are one file on macOS and Windows."""
    return *place[:2], place[2].casefold()


def _hops(path: Path) -> list[tuple[int, int, str]]:
    """Each place (_place) path leads through: where it is, then where each symlink there leads, up to the file itself.
    Empty for links that can't be followed, such as a loop: plan() refuses to change a file there."""
    hops = []
    try:
        _real(path)  # first, so a loop is an error here, not below
        while True:
            hops.append(_place(_real(path.parent) / path.name))
            if not path.is_symlink():
                return hops
            path = _real(path.parent) / _windows_order(os.readlink(path))  # from where the link is, as its folder may be linked too
    except OSError:
        return []


def _joined(root: Path, one: str, other: str) -> str:
    """For an error: the link to remove, so that two paths no longer lead to one file. Never one both follow. The first at or
    below a tool's folder of agents, if there is one, since a link above it, such as ~/.claude to your dotfiles, holds all of a
    tool's settings. Or else the last on the path that follows more of them, which is the one that joins the two."""
    first, second = _links_on(root, one), _links_on(root, other)
    ends = [{link: inner for link, inner in links.items() if link not in others} for links, others in ((first, second), (second, first))]
    inner = [link for links in ends for link, inner in links.items() if inner]
    outer = [*max(ends, key=len)]
    return f", through the link {_named(inner[0] if inner else outer[-1])}" if inner or outer else ""


def _links_on(root: Path, rel: str) -> dict[str, bool]:
    """Each symlink, or on Windows, junction, followed on the way to rel, in order, as a path from root, and whether
    it's at or below the folder of agents rel is in, rather than on the way there."""
    above = next(len(Path(folder).parts) for folder in _copy_folders(root) if Path(rel).is_relative_to(folder)) - 1
    root, home = _real(root), is_home(root)
    place, links = root, {}
    parts = [*reversed([(part, index >= above) for index, part in enumerate(Path(rel).parts)])]
    while parts and len(links) < 100:
        part, inner = parts.pop()
        if part == "..":
            place = place.parent
            continue
        place /= part
        if place.is_symlink() or place.is_junction():
            link = place.relative_to(root).as_posix() if place.is_relative_to(root) else _from_home(place)
            if home and not link.startswith("."):  # shown() writes ~/ only before a path that starts with a dot
                link = _from_home(place)
            links.setdefault(link, inner)
            target = Path(_windows_order(os.readlink(place).removeprefix("\\\\?\\")))  # which Windows puts before a whole path
            place = Path(target.anchor) if target.is_absolute() else place.parent
            parts += [(part, inner) for part in reversed(target.parts[1:] if target.is_absolute() else target.parts)]
    return links


def _no_stand_ins(root: Path) -> None:
    """An error if the project's folder, its .asink/ or its .agents/ holds a program named asink, such
    as asink.cmd, which a cloned repo could leave there. On Windows, cmd.exe, which Antigravity runs hooks
    through, and Codex may, runs one in the current folder before the asink on your PATH. Its name counts in
    any case, as Windows' does. This finds one, as in CI, but can't stop cmd.exe running it first."""
    if is_home(root):
        return
    found, names = [], _stand_ins()
    for folder in ("", ".asink/", ".agents/"):
        try:
            for name in sorted(path.name for path in (root / folder).iterdir() if path.name.casefold() in names):
                _check_way(root, f"{folder}{name}")
                found += [f"{folder}{name}"] if (root / folder / name).is_file() else []
        except OSError:  # no such folder
            pass
    if found:
        one = len(found) == 1
        raise ValueError(
            f"{', '.join(map(_named, found))} {'is' if one else 'are'} in the project. On Windows, cmd.exe, which Antigravity runs hooks through, and Codex may, "
            f"runs a program named asink from the current folder before the asink on your PATH, so {'it' if one else 'they'} could run in asink's place. "
            f"Rename or delete {'it' if one else 'them'}, then run {_command(root, 'sync')}."
        )


def _stand_ins(windows: bool = os.name == "nt") -> set[str]:
    """STAND_INS, and on Windows, asink with each extension in your PATHEXT, which cmd.exe reads."""
    extensions = os.environ.get("PATHEXT", "").split(";") if windows else []
    return STAND_INS | {f"asink{extension}".casefold() for extension in extensions if extension}


def sync(root: Path) -> list[str]:
    return make_changes(root, plan(root))


def check(root: Path) -> list[str]:
    return [f"{'should be removed' if text is None else 'out of date'}: {_named(rel)}" for rel, text in plan(root).items()]


def _count(agents: Collection, kind: str = "") -> str:
    return f"{len(agents)} {kind}agent{'' if len(agents) == 1 else 's'}"


def _unused(root: Path) -> bool:
    """Whether there's nothing for asink to share yet: no agents, and no section for skills, MCP servers, hooks or permissions."""
    return not load_agents(root) and parse_sections(_read_source(root, SOURCE) or "", SOURCE).keys() <= {"agents"}


def in_sync(root: Path) -> str:
    """What asink sync says when it had nothing to change."""
    if _unused(root):
        return f"No agents yet. Add one to {SOURCE}, then run {_command(root, 'sync')}."
    agents = load_agents(root)
    return f"Already in sync{f': {_count(agents)}' if agents else ''}."


def report(root: Path) -> tuple[list[str], bool]:
    """What asink check prints: a line for each of asink's files, then the copies, and whether
    all is well. Each file is checked on its own, so you see every problem at once."""
    def ready(lines: list[str]) -> list[str]:
        return [shown(line, root) for line in lines]

    def errors(error: Exception) -> list[str]:
        return [f"error  {problem}" for problem in problems_in(error)]

    def status(describe: Callable[[], str]) -> list[str]:
        try:
            return [f"ok     {describe()}"]
        except (OSError, ValueError) as error:
            return errors(error)

    lines = []
    try:
        _check_set_up(root)
    except ValueError as error:
        return ready([f"error  {_message(error)}"]), False
    try:
        _no_stand_ins(root)  # whether or not asink's files are fine, since it's about what a hook runs
    except ValueError as error:
        lines.append(f"error  {_message(error)}")
    lines += status(lambda: f"{SOURCE}: {_count(read_agents(root))}")
    if (root / LOCAL_SOURCE).is_file() and not is_home(root):
        lines += status(lambda: f"{LOCAL_SOURCE}: {_count(read_agents(root, local=True), 'local ')}")
    lines += status(lambda: f"{CONFIG}: {', '.join(load_config(root))}")
    if not any(line.startswith("error") for line in lines):
        lines += report_skills(root, load_config(root))
    if any(line.startswith("error") for line in lines):
        return ready([*lines, "       The copies are checked once the errors above are fixed."]), False
    try:
        problems = check(root)
    except (OSError, ValueError) as error:
        return ready([*lines, *errors(error)]), False
    hooks = _hook_problems(root) if is_home(root) else []
    servers, servers_ok = report_servers(root) if is_home(root) else ([], True)
    gates, gates_ok = report_gates(root) if is_home(root) else ([], True)
    permissions, permissions_ok = report_permissions(root) if is_home(root) else ([], True)
    if problems:
        copies = [*(f"error  {problem}" for problem in problems), f"       Run {_command(root, 'sync')} to update them."]
    else:
        copies = ["ok     The copies in each tool's folder are up to date."]
    return ready([*lines, *copies, *hooks]) + gates + ready(servers) + permissions, not problems and not hooks and gates_ok and servers_ok and permissions_ok


def watch(root: Path, interval: float = 0.5, should_stop: Callable[[], bool] = lambda: False) -> None:
    """Sync whenever .asink/agents.toml, .asink/agents.local.toml or, with [skills], a skill changes. Errors are printed, and the next save retries."""
    last = None
    while not should_stop():
        try:
            # Compare contents, not timestamps: Windows updates a file's timestamp only
            # every ~16 ms, so a second quick save can keep the same one.
            try:
                _check_ways(root)  # each time, as a git pull can add a link
                current = [_read(root / name) for name in (SOURCE, LOCAL_SOURCE)] + [watched_skills(root)]
            except ValueError as error:
                current = str(error)  # which sync gives below, once, not on every turn
            if current != last:
                last = current
                for change in sync(root):
                    print(f"{time.strftime('%H:%M:%S')} {shown(change, root)}", flush=True)
        except (OSError, ValueError) as error:
            for problem in problems_in(error):
                print(f"{time.strftime('%H:%M:%S')} asink: {shown(problem, root)}", file=sys.stderr, flush=True)
        time.sleep(interval)


def ignore_local(root: Path) -> str | None:
    """.gitignore with the lines that keep .asink/agents.local.toml and its copies out of git
    added, or None if none are missing. Everything else in it is kept as it is, byte for byte,
    and the lines end as yours do."""
    path = root / ".gitignore"
    # surrogateescape: bytes that aren't UTF-8 are written back as they were.
    text = path.read_bytes().decode("utf-8", "surrogateescape") if path.is_file() else ""
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = [f"/{LOCAL_SOURCE}", *(f"/{folder}/*{LOCAL}.md" for folder in MARKDOWN_FOLDERS.values()), f"/{CODEX_FOLDER}/*{LOCAL}.toml"]
    missing = [line for line in lines if line not in text.splitlines()]
    if not missing:
        return None
    gap = "" if not text else newline if text.endswith("\n") else newline * 2
    return text + gap + newline.join([GITIGNORE_HEADER, *missing]) + newline


# Installing hooks.


def _checkboxes(question: str, choices: list[tuple[str, object, bool]], needs: str | None = None, one_by_one: bool = False) -> list:
    """The values you check, from the choices, each a line, its value and whether it starts checked. needs is what to say if you
    check none. one_by_one turns off questionary's keys that check every box, a, and swap them all, i."""
    import questionary  # only here, so sync and the hooks don't spend time loading it
    from questionary.prompts import common

    # questionary has no option for its marks, so draw [x] and [ ] instead of ● and ○.
    common.INDICATOR_SELECTED, common.INDICATOR_UNSELECTED = "[x]", "[ ]"
    asked = questionary.checkbox(
        question,
        choices=[questionary.Choice(line, value=value, checked=checked) for line, value, checked in choices],
        instruction="(space to check, enter to confirm)",
        validate=lambda chosen: bool(chosen) or needs or True,
        style=questionary.Style([("selected", "noreverse"), ("highlighted", "noreverse")]),  # only the mark changes
    )
    for key in "ai" if one_by_one else "":
        asked.application.key_bindings.remove(key)
    chosen = asked.ask(kbi_msg="Cancelled. Nothing changed.")  # both commands ask before they change anything
    if chosen is None:  # Ctrl+C
        raise KeyboardInterrupt
    return chosen


def ask_tools(current: list[str]) -> list[str]:
    """Checkboxes for the tools, with the current ones checked."""
    return _checkboxes("Which tools do you use?", [(name, tool, tool in current) for tool, (name, _, _) in TOOLS.items()], "Choose at least one tool.")


def init(root: Path, tools: list[str] | None = None) -> list[str]:
    """Save the tools in config.toml, and add a sync hook to each one's settings, keeping
    everything else in them. A tool that was dropped loses asink's hook. Every file is worked out
    and checked before any is changed, so a broken one stops init with nothing half done."""
    tools = check_tools(tools, "--tools") if tools is not None else load_config(root, missing_ok=True)
    if is_home(root):
        _check_python()
        _check_hook_commands(root, tools)
    _check_ways(root)
    files: dict[str, str | None] = {}  # each file init changes, and its new text, or None to remove it
    config = CONFIG_HEADER.format(init=_command(root, "init")) + f"tools = [{', '.join(json.dumps(tool) for tool in tools)}]\n"
    if _read(root / CONFIG) != config:
        files[CONFIG] = config
    files |= {rel: text for rel, (text, _) in _hook_files(root, tools).items()}
    if not (root / SOURCE).exists():
        files[SOURCE] = STARTER.format(sync=_command(root, "sync"))  # which has no agents
    # With the .gitignore lines and the copies, all checked, so a problem stops init before it changes any file.
    return make_changes(root, plan(root, tools, files))


# Importing the agents you already have.


def import_agents(root: Path) -> None:
    """Show the agents in the tools' folders that aren't asink's, ask which to take, and put those in agents.toml, with asink's copies in place of
    the originals. The order is what keeps your work: everything is checked, then each original is saved, then agents.toml has the agent, and only then is
    the original replaced, if it's still as it was. Stopped before all of them are, it finishes when it's run again. After that, only
    copies are missing, which sync writes."""
    _check_ways(root)
    tools, before = load_config(root), _source_bytes(root)
    found, left = find_agents(root, tools)
    more = [f"There are {len(left) - MOST_PROBLEMS} more that asink left out. Fix these to see the rest."] if len(left) > MOST_PROBLEMS else []
    for line in [*(_cut(f"left out  {line}") for line in left[:MOST_PROBLEMS]), *more]:
        print(shown(line, root))
    if not found:
        print("asink found no agents to import.")
        return
    width = min(max(len(one.agent.name) for one in found), 30)
    choices = [(shown(_cut(f"{one.agent.name:<{width}}  {one.line}"), root), one, one.checked) for one in found]
    mark = ai_mark()
    if mark or not by_hand():
        for line, _, checked in choices:
            print(f"[{'x' if checked else ' '}] {line}")
        command = _command(root, "import")
        raise ValueError(f"nothing changed, since asink import asks you first, in a terminal. {own_terminal(mark, command)}")
    if not is_home(root):
        print(f"The agents you choose go in {SOURCE}, which you commit. Leave out any you want to keep private.")
    unchecked = sum(not checked for _, _, checked in choices)  # said first, as a short window shows only some of the list
    look = "1 isn't checked, because importing it would change what it can do, or drop what may be a limit. Read its line first."
    if unchecked > 1:
        look = f"{unchecked} aren't checked, because importing them would change what they can do, or drop what may be a limit. Read their lines first."
    print(f"{_count(found)}.{f' {look}' if unchecked else ''}")
    # The checkboxes cut a line at the terminal's edge, which could hide what an agent would lose, so it's put on several.
    columns = max(shutil.get_terminal_size().columns - 8, 20)
    chosen: list[Found] = _checkboxes("Which agents should asink take over?", [(_on_rows(line, columns), one, checked) for line, one, checked in choices], one_by_one=True)
    if not chosen:
        print("Nothing changed.")
        return
    originals = [original for one in chosen for original in one.files]
    new = [one.agent for one in chosen if one.new]
    text = added_text(root, before.decode("utf-8", "surrogateescape"), new)
    changes = plan(root, tools, agents=[*load_agents(root), *new], originals={original.rel for original in originals})
    places = {original.rel: save_place(root, original.rel) for original in originals}
    check_same(root, originals)  # you may have taken a while to answer
    try:
        _write(root, save_place(root, ".gitignore"), "*\n")  # first, so git never sees what's saved
        for original in originals:
            if saved(root, original.rel) is None:
                _write(root, places[original.rel], original.data.decode("utf-8", "surrogateescape"), original.mode, lasting=True)
                print(shown(f"saved   {_named(places[original.rel])}", root))
            if saved(root, original.rel) != original.data:
                raise ValueError(f"{_named(places[original.rel])} isn't the same as the original, so asink left that as it is. Move it out, then run asink import again.")
        if _source_bytes(root) != before:
            raise ValueError(f"{SOURCE} changed while asink import ran, so asink left it as it is.")
        if new:
            _write(root, SOURCE, text, lasting=True)
            print(shown(f"updated {SOURCE}", root))
        for original in originals:
            check_same(root, [original])
            if original.rel in changes:
                print(shown(*_apply(root, {original.rel: changes.pop(original.rel)}), root))
        for change in make_changes(root, changes):
            print(shown(change, root))
    except BaseException:
        finish = _command(root, "import" if any(_unreplaced(root, original) for original in originals) else "sync")  # import would find none of them then
        print(shown(f"Stopped before the end. Each original is in its place, or in {IMPORTED}/. Run {finish} to finish.", root))
        raise
    print(shown(f"Your originals are in {IMPORTED}/. Delete it once the new copies work for you.", root))


def _unreplaced(root: Path, original: Original) -> bool:
    """Whether a file of yours is still where this original was, or may be."""
    folder, _, name = original.rel.rpartition("/")
    try:
        return not generated(_contents(_inside(root, folder) / name, MOST_SOURCE)[0].decode("utf-8", "replace").replace("\r\n", "\n"))
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True


def _cut(line: str) -> str:
    return line if len(line) <= MOST_SAID else f"{line[:MOST_SAID]}... and more, not shown"


def _on_rows(line: str, columns: int) -> str:
    """line on as many lines as it needs, each this many columns wide at most, as a terminal counts them: a Chinese character, for one, takes two."""
    from prompt_toolkit.utils import get_cwidth  # which questionary draws with, and only here, as it's slow to load

    rows = [""]
    for word in re.findall(r" *[^ ]+", line):
        if get_cwidth(rows[-1] + word) <= columns:
            rows[-1] += word
            continue
        rows.append(" " * 9)
        for char in word.lstrip():
            if get_cwidth(rows[-1] + char) > columns:
                rows.append(" " * 9)
            rows[-1] += char
    return "\n".join(rows)


def _source_bytes(root: Path) -> bytes:
    """agents.toml as it is, to add to and to tell whether it changed."""
    path = _inside(root, SOURCE)
    return path.read_bytes() if path.is_file() else b""


def next_step(root: Path) -> str:
    """What asink init says to do next: import the agents there are, or add the first. What import can't read is for asink import to say."""
    try:
        found = find_agents(root, load_config(root))[0]
    except (OSError, ValueError):
        found = []
    if found:
        return f"Found {_count(found)} that asink didn't make. To bring {'it' if len(found) == 1 else 'them'} in, run {_command(root, 'import')}."
    return f"Next, add an agent to {SOURCE}, then run {_command(root, 'sync')}." if _unused(root) else ""


# Upgrading asink itself, with the tool that installed it, as uv self update does.
PYPI = "https://pypi.org/pypi/asink-cli/json"
ISSUES = "https://github.com/stevethetechguy/asink-cli/issues"


def upgrade(version: str | None = None, windows: bool = os.name == "nt") -> int:
    """Install the newest asink, or the version named, and give the exit code. A version PyPI doesn't have is an
    error, and nothing changes. On Windows, uv and pipx can't replace asink's Python while it runs, and leave asink
    broken, so there it only says what to run once asink has exited, and gives 1."""
    import urllib.request  # only here, since it takes longer to load than most of asink

    try:
        with urllib.request.urlopen(PYPI, timeout=30) as response:
            pypi = json.load(response)
    except OSError as error:
        raise OSError(f"couldn't reach PyPI for asink's versions: {getattr(error, 'reason', error)}") from None
    newest = pypi["info"]["version"]
    target = version.removeprefix("v") if version else newest
    if target not in pypi["releases"]:
        raise ValueError(f"version {target} doesn't exist, so nothing changed. The newest is {newest}.")
    if target == __version__ or (not version and _release(newest) < _release(__version__)):
        print(f"asink {__version__} is already installed.")  # plain upgrade never goes back
        return 0
    # uv and pipx each leave a file in the environment they install a tool into. The newest
    # goes in as @latest, which also drops a pin an earlier install left in uv's records, and
    # --refresh-package makes uv ask PyPI again, so a release from minutes ago isn't missed.
    if (Path(sys.prefix) / "uv-receipt.toml").exists():
        command = ["uv", "tool", "install", "--refresh-package", "asink-cli", f"asink-cli=={target}" if version else "asink-cli@latest"]
    elif (Path(sys.prefix) / "pipx_metadata.json").exists():
        command = ["pipx", "install", "--force", f"asink-cli=={target}"]
    else:
        raise ValueError(f"asink upgrades itself only when uv or pipx installed it. Run: pip install asink-cli=={target}")
    program = _find_program(command[0])  # by its full path, since Windows looks for a name in the current folder first
    if windows:
        if command[0] == "uv":  # so a second try works too, if a hook running just then broke the first, or uv could choose a Python too old for asink
            command[3:3] = ["--python", f"3.{max(14, sys.version_info.minor)}"]
        else:  # both keep asink's Python, where install --force can choose pipx's own, on Windows often 3.12.10, too old for asink
            command = ["pipx", "install", "--upgrade", f"asink-cli=={target}"] if version else ["pipx", "upgrade", "asink-cli"]
        pasted = program and _to_paste(program)  # the full path, since cmd looks in the current folder first too
        if pasted and command[0] == "pipx" and '"' in pasted:  # started so from cmd, pipx.exe takes part of its own path for an argument
            pasted = None
        where = "" if pasted else ", in your home folder"
        needs = " This needs pipx 1.16 or later." if "--upgrade" in command else ""  # an older one stops, and changes nothing
        print(
            f"asink: nothing changed, since Windows can't replace asink while it runs. To go from {__version__} to {target}, close your AI tools, whose hooks "
            f"run asink too, then run the command below in cmd or PowerShell{where}.{needs}\n\n{' '.join([pasted or command[0], *command[1:]])}", file=sys.stderr,
        )
        return 1
    print(f"asink {__version__} -> {target}: {' '.join(command)}", flush=True)
    if program is None or subprocess.run([program, *command[1:]]).returncode:
        raise ValueError(f"the upgrade didn't finish. Run it yourself: {' '.join(command)}")
    return 0


def _release(version: str) -> tuple[tuple[int, ...], int]:
    """A version's numbers, then whether it's a pre-release or dev build, 0, the release, 1, or a
    post-release, 2, so 0.13.0rc1 and 0.13.0.dev0 come before 0.13.0, and 0.13.0.post1 after it."""
    numbers = re.match(r"\d+(?:\.\d+)*", version).group()
    rest = version[len(numbers):]
    return tuple(int(number) for number in numbers.split(".")), 1 if not rest else 2 if ".post" in rest else 0


# Command line.

DESCRIPTION = """\
Write AI coding agents once in .asink/agents.toml and copy them into the format
each coding tool reads.

Start here:
  init      choose your tools, add sync hooks to their settings, then sync
  import    choose agents from your tools' folders to put in .asink/agents.toml
  sync      copy the agents in .asink/agents.toml into each tool's folder

Also:
  check     report on asink's files and copies, and exit 1 if anything is wrong
  watch     sync on every change to .asink/agents.toml, or to a skill it copies
  approve   approve the hooks in ~/.asink/agents.toml, after showing changes
  upgrade   upgrade asink to the newest version, or to the one you name.
            On Windows, give the command that does"""


def bug() -> int:
    """Say that asink itself failed, with the traceback, for the exception being handled."""
    import traceback  # only here, since asink rarely needs it

    lines = [*traceback.format_exc().splitlines(), f"asink: this is a bug in asink, not a problem in your files. Please report it: {ISSUES}"]
    print("\n".join(map(escaped, lines)), file=sys.stderr)
    return BUG


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["hook"]:  # run by the tools' entries, not by you, so it isn't in the help
        run_hooks(argv[1:])
    for stream in (sys.stdout, sys.stderr):  # a character the output can't hold is escaped
        if hasattr(stream, "reconfigure"):
            # A pipe or a file on Windows gets UTF-8, which Git Bash, CI and the AI tools read, and Python itself writes from 3.15, not cp1252.
            utf8 = os.name == "nt" and not stream.isatty() and not os.environ.get("PYTHONIOENCODING")
            stream.reconfigure(encoding="utf-8" if utf8 else None, errors="backslashreplace")
    # argparse lists commands in one group, so DESCRIPTION has them instead.
    parser = argparse.ArgumentParser(
        prog="asink", usage="asink [-h] [-V] <command> ...", description=DESCRIPTION, formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-V", "--version", action="version", version=f"asink {__version__}", help="show asink's version")
    commands = parser.add_subparsers(dest="command", metavar="<command>", prog="asink", help=argparse.SUPPRESS)
    home = argparse.ArgumentParser(add_help=False)
    home.add_argument("--global", dest="home", action="store_true", help="for the agents in ~/.asink/agents.toml, which every project gets")
    init_command = commands.add_parser("init", parents=[home])
    init_command.add_argument("--tools", metavar="NAMES", help=f"comma-separated, instead of checkboxes: {','.join(TOOLS)}")
    sync_command = commands.add_parser("sync", parents=[home])
    sync_command.add_argument("--hook", metavar="EVENT", help="for the tools' hooks, with the tool's event or antigravity: print nothing, or a problem as JSON for the AI and you, and exit 0")
    for name in ("import", "check", "watch", "approve", "help"):
        commands.add_parser(name, parents=[home] if name != "help" else [])
    upgrade_command = commands.add_parser("upgrade")
    upgrade_command.add_argument("version", nargs="?", metavar="VERSION", help="such as 0.12.0")
    args = parser.parse_args(argv)
    if args.command in (None, "help"):  # plain asink shows the help too, as uv and ruff do
        parser.print_help()
        return 0 if args.command else 2

    def failed(error: Exception) -> int:
        """Say what's wrong: to a hook's tool as its reply, so the hook never fails, or else on stderr."""
        if getattr(args, "hook", None):
            print(hook_reply(args.hook, error))
            return 0
        print(f"asink: {error}", file=sys.stderr)
        return 1

    try:
        check_version()
    except ValueError as error:
        return failed(error)

    said = False  # whether anything has changed

    def say(line: str) -> None:
        nonlocal said
        said = True
        print(line)

    def add_rest(before: list[str]) -> int:
        """Update the entries that run your hooks, then your MCP servers, then your permission rules, in your home folder only, and say
        what changed, but for a file already said to be updated before. By hand only, never from a hook."""
        if not is_home(root):
            return 0
        lines, wrong = sync_gates(root)
        for line in lines:
            if not line.startswith("updated ") or not {line, line.replace("updated", "wrote", 1)} & set(before):
                say(shown(line, root))
        for problem in wrong:
            failed(ValueError(shown(problem, root)))
        changes, problems = sync_servers(root)
        for change in changes:
            say(escaped(change))  # not shown(), which would write ~/ before an argument such as .config
        for problem in problems:
            failed(ValueError(shown(problem, root)))
        changes, refused = sync_permissions(root)
        for change in changes:
            say(change)
        for problem in refused:
            failed(ValueError(problem))
        return 1 if problems or wrong or refused else 0

    root = None
    try:
        # approve is only for your home folder, so it needs no --global.
        root = Path.home() if getattr(args, "home", False) or args.command == "approve" else find_root(Path.cwd())
        if args.command in ("import", "sync", "watch"):  # and check, in its report, but not approve, which lets commands through again once ~/.asink is gone
            _check_set_up(root)
        if args.command == "check":
            lines, ok = report(root)
            print("\n".join([*lines, *(f"note   {note}" for note in switched_off())]))  # which leaves ok as it is
            if not ok:
                return 1
        elif args.command == "approve":
            code = approve()
            if not code:
                review_codex(root)
            return code
        elif args.command == "watch":
            print(shown(f"Watching {SOURCE}. Press Ctrl+C to stop.", root), flush=True)
            watch(root)
        elif args.command == "upgrade":
            return upgrade(args.version)
        elif args.command == "init":
            if is_home(root) and not args.home:
                raise ValueError("this is your home folder. Go to your project and run asink init there. To set up every project at once, run asink init --global.")
            if args.tools is not None:
                tools = [tool.strip() for tool in args.tools.split(",") if tool.strip()]
            elif sys.stdin.isatty() and sys.stdout.isatty():
                tools = ask_tools(load_config(root, missing_ok=True))
            else:
                tools = None  # not in a terminal, as in CI: keep config.toml as it is
            changes = init(root, tools)
            for change in changes:
                print(shown(change, root))
            code = add_rest(changes)
            if not code:  # or what's wrong is what to do next
                print(shown(f"asink is set up in {_where(root)}. {next_step(root)}".rstrip(), root))
            return code
        elif args.command == "import":
            import_agents(root)
        else:
            changes = sync(root)
            if not args.hook:  # a hook prints only JSON, which some tools insist on
                for change in changes:
                    say(shown(change, root))
                changes, problems = _sync_hooks(root) if is_home(root) else ([], [])  # by hand only, never from a hook
                for change in changes:
                    say(shown(change, root))
                for problem in problems:
                    failed(ValueError(shown(problem, root)))
                code = add_rest(changes) or (1 if problems else 0)
                if not said and not code:
                    print(shown(in_sync(root), root))
                for note in switched_off():
                    print(f"note: {note}")
                return code
            elif is_home(root) and args.hook in ("SessionStart", "sessionStart") and (notice := "\n".join(filter(None, [_hook_notice(root), gate_notice(root), server_notice(root), permission_notice(root)]))):
                # systemMessage, which these tools show you, not the AI. Antigravity has nothing like it, and the
                # Agents Window shows nothing at a session's start, so they say nothing.
                print(json.dumps({"systemMessage": notice}))
    except KeyboardInterrupt:
        return 130
    except Exception as error:
        if not isinstance(error, (OSError, ValueError)):
            if not getattr(args, "hook", None):
                return bug()
            error = ValueError(f"{type(error).__name__}: {error}")  # which a hook still replies with, so it never fails
        problems = [shown(problem, root) if root else escaped(problem) for problem in problems_in(error)]  # no root: the folder you're in is gone
        if getattr(args, "hook", None):  # one reply, and a short one, since the AI reads it at every edit
            if len(problems) > MOST_TOLD:
                problems[MOST_TOLD:] = [f"There are more problems. Run {_command(root, 'check')} to see them."]
            return failed(ValueError("\n".join(problems)))
        for problem in problems:
            failed(ValueError(problem))
        if args.command == "init" and isinstance(error, Unenforced):  # which init finds before it changes any file
            command = _command(root, "init")
            print(f"{command} changed nothing. Fix the agents above, then run {command} again.", file=sys.stderr)
        return 1
    return 0
