"""Importing the agents you already have: reading them in the tools' folders, and working out what each becomes in agents.toml, and what it could
do there that it can't now, or would lose. cli.py asks you which to take, and makes the changes."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, replace
from pathlib import Path

from .paths import CODEX_FOLDER, MARKDOWN_FOLDERS, TOOLS, _at, _command, _contents, _inside, _is_link, _message, _named, _read, _short, is_home
from .skills import FIELD, MOST_BYTES, MOST_FILES, VALUE, _check_text
from .source import (
    ANTIGRAVITY_MODELS, GRANTS, LOCAL_SOURCE, MOST_SOURCE, NAME, SERVER, SOURCE, WORDS, Agent, _block, _safe, _string, _unmet, generated, load_agents, load_toml, parse_agents,
    problems_in,
)

IMPORTED = ".asink/imported"  # where the originals are saved, each at its own path

# What follows was tested in Claude Code 2.1.358, Codex 0.180.0 and Grok Build 2.0.25. For Gemini CLI and Antigravity, it's from their docs and source.
# Read it again on each release: a tool that gives one of these another meaning could make asink lose a limit without a word.

# The fields that an agent can do no more without. Any other, one that asink doesn't know included, may be a limit, so an agent with it isn't checked.
HARMLESS = {
    "claude": {"color", "effort", "skills", "memory", "mcpServers"},
    "codex": {"model_reasoning_effort"},  # not skills, which can hide some
    "gemini": {"display_name", "temperature", "mcpServers", "mcp_servers"},
    "cursor": {"is_background"},
    "grok": {"color", "effort", "background"},
    "antigravity": set(),
}
LOOSE_SANDBOXES = ("workspace-write", "danger-full-access")  # the sandbox_mode of an agent that nobody meant to limit. Codex ignores the field anyway.
# Fields that look like limits, but that the tool ignores.
IGNORED = {
    "claude": {"Tools", "allowedTools", "allowed-tools"},
    "codex": {"sandbox_mode", "mcp_servers", "approval_policy", "web_search"},
}
# The tools of GRANTS that make each word give nothing new: all of any one set. Any one that edits can change every file, but fetching isn't searching.
ENOUGH = {
    "claude": {"read": [{"Read"}], "edit": [{"Edit"}, {"Write"}], "shell": [{"Bash"}], "web": [{"WebFetch", "WebSearch"}],  # PowerShell isn't everywhere
               "agents": [{"Agent"}]},
    "gemini": {
        "read": [{"read_file"}, {"read_many_files"}], "edit": [{"write_file"}, {"replace"}], "shell": [{"run_shell_command"}],
        "web": [{"google_web_search", "web_fetch"}],
    },
}
MOST_NOTES, MOST_NAME = 1000, 64  # characters in an agent's line before its files, all of which are shown, and in its name, for its files' names
EVERY = {"read": "file", "edit": "file", "shell": "command", "web": "site", "agents": "agent"}  # what Claude Code allows, whatever is in brackets after a tool's name
DOES = {"edit": "edit files", "shell": "run commands", "web": "use the web", "agents": "start other agents"}  # what each word lets an agent do, for its line
OLDER = {"claude": {"Task": "Agent"}, "gemini": {}}  # older names that a tool still takes, and what asink writes
# What "Bash(git *)" and "Agent(worker)" don't do in Grok Build, which reads Claude Code's folder too, but knows only the plain names.
IN_GROK = {"shell": "gives no shell", "agents": "starts no agents"}
MCP_TOOL = {"claude": re.compile(r"mcp__(.+?)(?:__(.+))?"), "gemini": re.compile(r"mcp_([^_]+)_(.+)")}
# A tool's name in a list. Claude Code splits text at commas and spaces too, but not in brackets.
TOOL_NAME = {"claude": re.compile(r"[\w*.:-]+(?:\([^()]*\))?"), "gemini": re.compile(r"[\w*.-]+")}
TOOL_NAMES = {"claude": re.compile(rf"[, ]*{TOOL_NAME['claude'].pattern}(?:[, ]+{TOOL_NAME['claude'].pattern})*[, ]*"), "gemini": TOOL_NAME["gemini"]}
NAME_LINE = re.compile(rb"""^[ \t]*["']?name["']?[ \t]*[:=][ \t]*["']?([\w-]+)""", re.MULTILINE)


@dataclass(frozen=True)
class Original:
    """An agent's file in a tool's folder, and what it says."""
    rel: str
    tool: str
    data: bytes
    mode: int
    agent: Agent
    changes: list[str]  # what it could do that it can't now, and the limits it would lose
    without: list[str]  # what goes, that it can do no more without


@dataclass(frozen=True)
class Found:
    """An agent to offer you: as agents.toml will have it, its files, whether it keeps every limit, and its line in the list."""
    agent: Agent
    files: list[Original]
    checked: bool
    line: str
    new: bool  # or it's in agents.toml already, so only its files are left to replace


def find_agents(root: Path, tools: list[str]) -> tuple[list[Found], list[str]]:
    """The agents in the tools' folders that aren't asink's: those it can take, and a line for each file it leaves out."""
    existing = {agent.name: agent for agent in load_agents(root)}
    originals, left, room = [], [], MOST_BYTES
    taken: dict[str, list[str]] = {}  # each file that isn't asink's, by its path in one case, as macOS and Windows take names
    shared: dict[tuple[int, int], list[str]] = {}  # the tools' folders by where they are, since a link can make two of them one
    claimed = set()  # the tool of each file left out, and the name it seems to have
    for tool, fmt in [(tool, fmt) for tool in TOOLS if tool in tools for fmt in TOOLS[tool][1]]:  # in this order, wherever config.toml has them
        folder, below = _folder(root, fmt), 0
        place = _inside(root, folder)
        names = sorted(os.listdir(place)) if place.is_dir() else []
        if names:
            shared.setdefault((place.stat().st_dev, place.stat().st_ino), []).append(folder)
        if len(names) > MOST_FILES:
            raise ValueError(f"{folder} has more than {MOST_FILES:,} files, too many for asink to import from. Move some of them out.")
        for name in names:
            rel, path, data = f"{folder}/{name}", place / name, b""
            if name.startswith(".") or fmt == "gemini" and name.startswith("_"):  # which Gemini CLI doesn't read
                continue
            if room < 0:
                raise ValueError(f"the agents in the tools' folders are over {MOST_BYTES // 1024 ** 2} MiB, too much to import from. Move some of them out.")
            linked = _is_link(path)
            if not linked and path.is_dir() or path.suffix != _suffix(fmt):
                taken.setdefault(rel.casefold(), []).append(rel)
                below += not linked and path.is_dir() and fmt not in ("codex", "gemini")  # those two read no folder in it
                continue
            try:
                data, mode = ((_read(_inside(root, rel)) or "").encode(), 0) if linked else _contents(path, MOST_SOURCE)
                room -= len(data)
                if generated(data.decode("utf-8", "replace").replace("\r\n", "\n")):
                    continue
                if linked:
                    raise ValueError("is a link, and asink takes only a file. Put the file itself there.")
                if len(data) > MOST_SOURCE:
                    raise ValueError("is over 1 MiB, more than asink reads.")
                originals.append(Original(rel, tool, data, mode & 0o777, *_convert(tool, fmt, path.stem, _named(rel), data, tools)))
            except (OSError, ValueError) as error:
                if found := NAME_LINE.search(data):
                    claimed.add((tool, found[1].decode("utf-8", "replace")))
                left.append(f"{_named(rel)}: {_message(error).removeprefix(_named(rel)).lstrip(': ')}")
            taken.setdefault(rel.casefold(), []).append(rel)
        if below:
            left.append(f"{folder}: asink doesn't read the {below} folder{'' if below == 1 else 's'} in it. Move an agent there up to {folder} itself.")
    for folders in shared.values():
        if len(folders) > 1 and any(original.rel.rpartition("/")[0] in folders for original in originals):  # replacing one would replace the other
            raise ValueError(f"{' and '.join(folders)} are one folder, through a link, so asink can't import from them. Remove the link, then run {_command(root, 'import')}.")
    by_name: dict[str, list[Original]] = {}
    for original in originals:
        by_name.setdefault(original.agent.name, []).append(original)
    offers = [_offer(root, tools, existing.get(name), files, taken, claimed, left) for name, files in by_name.items()]
    return [offer for offer in offers if offer], left


def _folder(root: Path, fmt: str) -> str:
    return CODEX_FOLDER if fmt == "codex" else _at(root, MARKDOWN_FOLDERS[fmt])


def _suffix(fmt: str) -> str:
    return ".toml" if fmt == "codex" else ".md"


def _offer(
    root: Path, tools: list[str], own: Agent | None, files: list[Original], taken: dict[str, list[str]], claimed: set[tuple[str, str]], left: list[str],
) -> Found | None:
    """What to offer for the files with one agent's name, or None if none of them can be taken. own is the agent of that name in agents.toml. Where
    tools differ, it's the first one's, and the others keep theirs."""
    name, base, kept, apart, source = files[0].agent.name, own, [], [], LOCAL_SOURCE if own and own.local else SOURCE

    def in_the_way(tool: str) -> bool:
        """Whether a file that would stay is where this agent's copy goes, or has its name."""
        mine = {file.rel for file in files if file.tool == tool}
        places = [f"{_folder(root, fmt)}/{name}{_suffix(fmt)}".casefold() for fmt in TOOLS[tool][1]]
        return (tool, name) in claimed or any(rel not in mine for place in places for rel in taken.get(place, ()))

    for tool in dict.fromkeys(file.tool for file in files):
        here = [file for file in files if file.tool == tool]
        agent, why = here[0].agent, None
        if len({file.rel.rpartition("/")[0] for file in here}) < len(here) or in_the_way(tool):
            why = f"another file there has the name {name} too, or is where its copy would go. Rename one of them."
        elif any(file.agent != agent for file in here):
            why = "isn't the same as the one in Grok Build's other folder. Make them the same, or delete one."
        elif own and not (_alike(own, agent) and own.model.get(tool) == agent.model.get(tool)):
            why = f"{source} has an agent named {name} already, which isn't the same. Rename one of them."
        elif own and own.tools and tool not in own.tools:
            why = f"{source} has this agent already, but its tools leave out {TOOLS[tool][0]}. Add {json.dumps(tool)} to them, then run asink import."
        elif clash := next((file for file in here if saved(root, file.rel) not in (None, file.data)), None):
            why = f"{_named(f'{IMPORTED}/{clash.rel}')} is there already, from another import, and isn't the same. Move that one out."
        if why:
            left += [f"{_named(file.rel)}: {why}" for file in here]
        elif base is None or _alike(base, agent):
            base = base or agent
            kept += here
            continue
        apart.append(tool)
    if not kept:
        return None
    # What's lost goes first, and all of it is said, so nothing a file can hold hides it.
    changes = sorted(dict.fromkeys(note for file in kept for note in file.changes), key=lambda note: not note.startswith("would lose"))
    without = [*dict.fromkeys(note for file in kept for note in file.without)]
    if own:
        agent, limits = own, [f"already in {source}"]
    else:
        # A tool that has another file in the way keeps it, and one that can't enforce the agent's limits doesn't get it.
        apart += [tool for tool in tools if tool not in apart and in_the_way(tool)]
        weak = [tool for tool in tools if tool not in apart and _unmet(tool, base)]
        goes = tuple(tool for tool in tools if tool not in (*apart, *weak))
        agent = replace(base, model={file.tool: file.agent.model[file.tool] for file in kept if file.agent.model}, tools=() if len(goes) == len(tools) else goes)
        limits = [f"{_may(agent)}{f', so not in {_tools(weak)}' if weak else ''}"] if agent.limited else []
        limits += [f"not in {_tools(apart)}, which {'keeps its' if len(apart) == 1 else 'keep their'} own"] if apart else []
    goes = agent.tools or tools
    if agent.limited and "claude-code" in goes and "grok-build" in tools and "grok-build" not in goes:
        if own or any(file.tool == "claude-code" for file in kept):  # so Grok Build reads it there today, or will at the next sync
            limits.append("Grok Build also reads Claude Code's copy, without all its limits")
        else:
            changes.append("Grok Build would also read Claude Code's copy, without all its limits")
    notes = [*changes, *limits, *([f"without {', '.join(without)}"] if without else []), f"from {', '.join(_named(file.rel) for file in kept)}"]
    if len("; ".join(notes[:-1])) > MOST_NOTES:  # all but its files, so nothing it would get or lose is ever cut
        left += [f"{_named(file.rel)}: has more fields, tools and MCP servers than its line has room for. Take out those it doesn't need." for file in kept]
        return None
    return Found(agent, kept, not changes, "; ".join(notes), not own)


def _may(agent: Agent) -> str:
    """What an agent with limits can do, in words."""
    if agent.readonly:
        return "read-only"
    does = ["read", *(DOES[word] for word in WORDS if word in agent.can), *([f"use MCP: {', '.join(agent.mcp)}"] if agent.mcp else [])]
    return f"can {', '.join(does[:-1])} and {does[-1]}" if len(does) > 1 else "can only read"


def _tools(tools: list[str]) -> str:
    return ", ".join(TOOLS[tool][0] for tool in tools)


def _alike(one: Agent, other: Agent) -> bool:
    """Whether two agents say and may do the same, whatever their models and tools."""
    return replace(one, model={}, tools=(), local=False) == replace(other, model={}, tools=(), local=False)


# Reading an agent's file. Whatever asink can't read for sure is an error that says why, and the file is left out.


def _convert(tool: str, fmt: str, stem: str, where: str, data: bytes, tools: list[str]) -> tuple[Agent, list[str], list[str]]:
    """The agent that a file makes, what it could do that it can't now or would lose, and what goes that it can do no more without."""
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError as error:
        raise ValueError(f"isn't UTF-8 text, at byte {error.start}. Save it as UTF-8.") from None
    if fmt == "codex":
        fields = load_toml(text)
        body = fields.pop("developer_instructions", None)
    else:
        _check_text(where, data)  # the whole file, so the line it gives is the file's own
        fields, body = _frontmatter(text)
    said = {"name": fields.pop("name", None), "description": fields.pop("description", None), "instructions": body}
    if fmt == "cursor" and not said["name"]:
        said["name"] = stem
    for key, value in said.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"needs {key}{'' if key == 'instructions' else ', as text on one line'}, for asink to take it.")
    name = said["name"]
    if not NAME.fullmatch(name):
        better = re.sub(r"[^a-z0-9]+", "-", name[:100].lower()).strip("-")
        raise ValueError(f"a name is lowercase letters, digits and hyphens. Change its name{f' to {_safe(better)}' if better else ''} there, then run asink import.")
    if len(name) > MOST_NAME:
        raise ValueError(f"its name has more than {MOST_NAME} characters. Give it a shorter one there, then run asink import.")
    if fmt == "gemini" and fields.pop("kind", "local") != "local":
        raise ValueError("is a remote agent, which asink can't copy.")
    changes, without, model, readonly, can, mcp = [], [], fields.pop("model", None), False, None, None
    if model is not None and not isinstance(model, str):
        raise ValueError("model isn't text on one line.")
    if tool == "antigravity" and model and model not in ANTIGRAVITY_MODELS:
        model, without = None, ["its model"]
    if fmt in ("cursor", "grok"):
        readonly = fields.pop("readonly", "false") == "true"
    if "tools" in fields and fmt != "codex":
        if fields["tools"] in (None, "", [], "null", "~"):
            raise ValueError("tools is empty, which means no tools in one tool and every tool in another. List its tools, or take the field out.")
        if fmt in GRANTS:
            can, mcp, changes, without = _limits(fmt, fields.pop("tools"), tools)
    lost = []
    for key in fields:
        shown = _safe(_short(key))
        if key in HARMLESS[fmt] or fmt == "codex" and key == "sandbox_mode" and fields[key] in LOOSE_SANDBOXES:
            without.append(shown)
        elif key == "sandbox_mode" and fmt == "codex" and fields[key] == "read-only":
            changes.append(f'sandbox_mode = "read-only" does nothing in Codex today, and would go. For that limit, give it can = ["read"] in {SOURCE}')
        elif key in IGNORED.get(fmt, ()):
            changes.append(f"{shown} does nothing in {TOOLS[tool][0]} today, and would go")
        else:
            lost.append(shown)
    changes += [f"would lose {', '.join(lost)}"] if lost else []
    agent = Agent(name, said["description"], readonly, said["instructions"].strip("\n") + "\n", can=can, mcp=mcp, model={} if model in (None, "", "inherit") else {tool: model})
    try:
        section = _section(agent)
        section.encode()
        return parse_agents(section)[0], changes, without  # by the rules agents.toml has
    except UnicodeEncodeError:
        raise ValueError("has half of a character, written as an escape. Take it out.") from None
    except ValueError as error:
        raise ValueError(problems_in(error)[0].removeprefix(f"{SOURCE}: ").removeprefix(f"[agents.{_safe(_short(name))}]: ")) from None


def _frontmatter(text: str) -> tuple[dict[str, str | list[str] | None], str]:
    """The fields at the top of a Markdown agent, and the text below them. It reads only the plainest YAML: a value on its
    field's line, or a list, so that no limit can hide from asink that a tool would see."""
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError("doesn't start with a line that is just ---, then its fields, then another ---, so asink can't read it as an agent.")
    end, fields, key, indent = lines.index("---", 1), {}, "", ""
    for number, line in enumerate(lines[1:end], 2):
        line = line.rstrip(" ")
        if not line:
            continue
        found, item, value = FIELD.fullmatch(line), re.fullmatch(r"( *)- +(.*)", line), None
        good = line.isprintable()
        if item and key and (fields[key] is None or indent == item[1] and isinstance(fields[key], list)):
            fields[key], indent = fields[key] or [], item[1]
            fields[key].append(item[2])
            good = good and bool(VALUE.fullmatch(item[2]))
        elif found and not found[1]:
            key, value, indent = found[2], found[3], None
            if key in fields:
                raise ValueError(f"has {_safe(_short(key))} twice. Take one out.")
            good = good and (key != "readonly" or value in ("true", "false"))  # Grok Build takes no other form of it for a limit, or not always
            if value and value.startswith("[") and value.endswith("]"):
                fields[key] = [part.strip(" ") for part in value[1:-1].split(",")] if value[1:-1].strip(" ") else []
                good = good and all(part and VALUE.fullmatch(part) and not re.search(r"[\[\]{}]", part) for part in fields[key])
            else:
                fields[key] = value
                good = good and (value is None or bool(VALUE.fullmatch(value)))
        else:
            good = False
        if not good:
            raise ValueError(f"line {number} isn't in the plain form asink reads: name: value on one line, in \"double quotes\" if it has a colon or another symbol YAML reads.")
    plain = lambda value: json.loads(value) if value.startswith('"') else value[1:-1].replace("''", "'") if value.startswith("'") else value
    fields = {key: value and ([plain(part) for part in value] if isinstance(value, list) else plain(value)) for key, value in fields.items()}
    return fields, "\n".join(lines[end + 1:])


def _limits(fmt: str, value: str | list[str], tools: list[str]) -> tuple[tuple[str, ...] | None, tuple[str, ...] | None, list[str], list[str]]:
    """What a list of tools comes to: can, mcp, what the agent could do that it can't now, and the tools that go. No limits, for every tool."""
    parts = value if isinstance(value, list) else [value]
    if parts == ["*"]:
        return None, None, [], []
    names = [name for part in parts for name in TOOL_NAME[fmt].findall(part)]
    plain = lambda name: OLDER[fmt].get(name, name)
    base = {plain(name.partition("(")[0]): name for name in names}
    if "*" in base or not all(TOOL_NAMES[fmt].fullmatch(part) for part in parts):  # findall leaves out what it can't read
        raise ValueError("tools isn't a list asink can read. Write it as names, with commas between them.")
    grants, rest, can, mcp, more, changes = GRANTS[fmt], dict(base), [], {}, [], []
    for word in ("read", *WORDS):
        listed = [name for name in base if name in grants[word]]
        for name in listed:
            rest.pop(name)
            if "(" in base[name]:
                so = ", unless a whole session runs as this agent, and this would allow every agent there too" if word == "agents" else ", and so would this"
                changes.append(f"{_safe(_short(base[name]), chr(34))} already allows every {EVERY[word]} in Claude Code{so}")
                if word in IN_GROK and "grok-build" in tools and not any(plain(one) in grants[word] for one in names):  # or it gives it there already
                    changes.append(f"in Grok Build it {IN_GROK[word]} today, and would")
        can += [word] if listed and word != "read" else []
        if (listed or word == "read") and not any(way <= base.keys() for way in ENOUGH[fmt][word]):
            more += [name for name in grants[word] if name not in base]
    for name in [*rest]:
        if (found := MCP_TOOL[fmt].fullmatch(base[name])) and SERVER.fullmatch(found[1]):
            rest.pop(name)
            mcp[found[1]] = mcp.get(found[1], False) or found[2] in (None, "*")  # whether the agent has the whole server
    if not mcp and not any(name in grants[word] for name in base for word in ("read", *WORDS)):
        raise ValueError("tools has none that asink knows, so what the agent may do isn't clear. List its tools, or take the field out.")
    more += [f"every tool of the MCP server {_safe(server)}" for server, whole in mcp.items() if not whole]
    return tuple(can), tuple(mcp), [*([f"would also get {', '.join(more)}"] if more else []), *changes], [_safe(_short(name)) for name in rest]


# Writing agents.toml, and finding where the originals are saved.


def _section(agent: Agent) -> str:
    """An agent's section in agents.toml."""
    fields = {"can": None if agent.can is None else ["read", *agent.can], "mcp": agent.mcp or None, "tools": agent.tools or None}
    lines = [f"[agents.{agent.name}]", f"description = {_string(agent.description)}", *(["readonly = true"] if agent.readonly else [])]
    lines += [f"{key} = {json.dumps(value)}" for key, value in fields.items() if value is not None]
    if agent.model:
        lines.append(f"model = {{ {', '.join(f'{tool} = {_string(model)}' for tool, model in agent.model.items())} }}")
    text = agent.instructions
    plain = "'''" not in text and "\f" not in text  # which that kind of string can't hold
    return "\n".join([*lines, "instructions = " + (f"'''\n{text}'''" if plain else _block(text))]) + "\n"


def added_text(root: Path, text: str, agents: list[Agent]) -> str:
    """agents.toml, given as it is, with sections for these agents at its end, or an error if it would then say anything but that."""
    newline = "\r\n" if "\r\n" in text else "\n"
    added = "".join(f"\n{_section(agent)}" for agent in agents).replace("\n", newline)
    new = f"{text}{'' if text.endswith(chr(10)) or not text else newline}{added}"
    if len(new.encode("utf-8", "surrogateescape")) > MOST_SOURCE:
        raise ValueError(f"{SOURCE} would be over 1 MiB, more than asink reads. Choose fewer agents.")
    read = lambda text: parse_agents(text.removeprefix("\ufeff"), SOURCE, home=is_home(root))
    old = read(text)
    try:
        good = read(new) == [*old, *agents]
    except ValueError:
        good = False
    if not good:
        raise ValueError(f"asink can't add agents to {SOURCE} as it's written. Write each agent in it as an [agents.<name>] section of its own, then run asink import.")
    return new


def save_place(root: Path, rel: str) -> str:
    """The path of a file in IMPORTED, or an error if a link leads it elsewhere, such as back to the original, which would then have no copy."""
    path = f"{IMPORTED}/{rel}"
    place = _inside(root, path)
    if place != _inside(root, ".asink") / "imported" / rel or place.exists() and (root / rel).exists() and place.samefile(root / rel):
        raise ValueError(f"{IMPORTED}, where asink saves your originals, is linked with another folder. Remove the link, then run asink import.")
    return path


def saved(root: Path, rel: str) -> bytes | None:
    """What's saved of a tool's file, or None if nothing is."""
    path = root / save_place(root, rel)
    return _contents(path, MOST_SOURCE)[0] if os.path.lexists(path) else None


def check_same(root: Path, originals: list[Original]) -> None:
    """An error if a file isn't as asink read it, so what you wrote there since isn't lost."""
    for original in originals:
        folder, _, name = original.rel.rpartition("/")
        if _contents(_inside(root, folder) / name, MOST_SOURCE)[0] != original.data:
            raise ValueError(f"{_named(original.rel)} changed after asink read it, so it's as you left it. Run asink import again.")
