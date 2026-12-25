"""asink's own files, .asink/agents.toml, .asink/agents.local.toml and .asink/config.toml: reading and checking them."""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path

from .paths import TOOLS, _command, _from_home, _inside, _message, _named, _reason, _short, _start, is_home

SOURCE = ".asink/agents.toml"
# Agents in .asink/agents.local.toml are synced like the others, with .local in each
# copy's name, so a few .gitignore lines keep the file and its copies out of git.
LOCAL_SOURCE = ".asink/agents.local.toml"
LOCAL = ".local"
CONFIG = ".asink/config.toml"
MOST_SOURCE = 1024 * 1024  # bytes in any of them, since asink hook reads agents.toml before every shell command
MOST_PARTS = 50  # in one TOML key or [header], with dots between them. Python's reader takes time that grows with their number squared.
MOST_PROBLEMS, MOST_SAID = 20, 2000  # reported at once, and characters in each, which only a name or list made to be long reaches
# TOML's strings and comments, whose dots aren't between the parts of a key. An unfinished string runs to the end of the text, where
# Python's reader stops too. Each ++ and *+ never goes back over what it matched, so this reads any text once.
TOML_TEXT = re.compile(
    r'''"{3}(?:[^"\\]++|\\.|"(?!""))*+(?:"{3,5}|.*)|'{3}(?:[^']++|'(?!''))*+(?:'{3,5}|.*)'''
    r'''|"(?:[^"\\\n]++|\\.)*+(?:"|.*)|'[^'\n]*+(?:'|.*)|#[^\n]*+''', re.DOTALL
)
# The fields an [agents.<name>] section can have, and their types.
FIELDS = {  # in the order an agent lists them
    "description": str, "readonly": bool, "can": list, "mcp": list, "model": dict, "tools": list, "instructions": str,
}
REQUIRED = ["description", "instructions"]
# What an agent can do beyond reading, as can lists it.
WORDS = ("edit", "shell", "web", "agents")
ANTIGRAVITY_MODELS = ("inherit", "flash", "pro")
NEWER = "If it's from a newer asink, run asink upgrade."  # ends an error for a name asink doesn't know, if it has no better hint

NAME = re.compile(r"[a-z0-9][a-z0-9-]*")  # the whole name, with fullmatch: $ would let a final newline through
# Names Windows keeps for devices, with an extension after them too, so con.md is the console there, not a file.
WINDOWS_DEVICE = re.compile(r"con|prn|aux|nul|com[0-9]|lpt[0-9]")
# An MCP server's name. "__" ends the server's name in Claude Code's names for its tools, so a _ is only ever
# between other characters: github_ would give mcp__github___*, which could match the server github's too.
SERVER = re.compile(r"[A-Za-z0-9-]+(?:_[A-Za-z0-9-]+)*")
# Git's <<<<<<< and >>>>>>> lines. "=======" alone is left out: Markdown uses it under headings.
# Inside an instructions block, these lines would still be valid TOML, so they're checked first.
CONFLICT_MARKER = re.compile(r"^(<{7}|>{7})( |$)", re.MULTILINE)

# Characters a person can't see but an AI reads, which can hide words from whoever reviews an agent: controls but for tabs, line breaks and form feeds,
# those that change the text's direction, Unicode's tags, and others with no width, or blank. Some are part of ordinary text, so each of
# these is fine once: after a letter in a script from Arabic to Khmer and the like, or between ASCII and such a letter, one that shapes or
# splits words; between two emoji, the one that joins them; after a symbol, one that picks how it's drawn; and anywhere, a soft hyphen or a
# left-to-right mark. hidden_characters allows a right-to-left mark too, where it belongs. From U+40000 on, Unicode has only tags, variants
# of characters, and codes it gives no meaning.
_LETTERS = r"\u0620-\u109f\u1780-\u17b3\u17b6-\u17ff\u1820-\u18aa\u1900-\u1cff\ua800-\uabff\U00011000-\U00011fff"
_EMOJI = r"\u2190-\u21ff\u2300-\u23ff\u2460-\u27bf\u2900-\u2bff\U0001f000-\U0001faff"
HIDDEN = re.compile(
    r"[\x00-\x08\x0b\x0e-\x1f\x7f-\x9f\u00ad\u034f\u061c\u070f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u2028-\u202e\u2060-\u206f"
    r"\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufffb\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U00040000-\U0010ffff]"
    r"(?<!(?<![\u00ad\u200e\u200f])[\u00ad\u200e])"
    rf"(?<![{_LETTERS}][\u200b-\u200d\u180b-\u180f])(?<![!-~\u00bb][\u200b-\u200d](?=[{_LETTERS}]))"
    rf"(?<![{_EMOJI}\ufe0f]\u200d(?=[{_EMOJI}]))"
    rf"(?<![#*0-9\u00a9\u00ae\u203c\u2049\u2122\u2139\u3030\u303d\u3297\u3299{_EMOJI}][\ufe0e\ufe0f])"
)

RIGHT_TO_LEFT = re.compile(r"(?<![\u00ad\u200e\u200f])\u200f(?![\u00ad\u200e\u200f])")  # one mark, not beside another

# How keys that services give out start. No list can be complete.
KEY = re.compile(
    r"(?<![A-Za-z0-9])(?:gh[opusr]_[A-Za-z0-9]{8}|github_pat_\w{8}|glpat-[\w-]{8}|xox[a-z]-[\w-]{8}|shp(?:at|ca|pa|ss)_[A-Za-z0-9]{8}"
    r"|(?:AKIA|ASIA)(?=[A-Z]*\d)[A-Z0-9]{16}(?![A-Za-z0-9])|AIza[\w-]{8}|ya29\.[\w-]{8}|SG\.[\w-]{16,}\.[\w-]{16}|eyJ[\w-]{8})|-----BEGIN"
)
# Starts that are also how ordinary names begin, as in sk-learn and npm_config_registry, so what follows must look random too, or be about as
# long as a key with no break in it.
KEY_OR_WORD = re.compile(r"(?<![A-Za-z0-9])(?:sk|npm|hf|gsk|pypi|xai|xapp|tvly|figd|ntn|glsa|dop_v1|lin_api|whsec|[srp]k_(?:live|test))[_-]([\w-]+)")
_LONG = re.compile(r"(?=[A-Za-z]{0,23}\d)[A-Za-z0-9]{24}")
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)


# Keys pasted where a name belongs.

NOT_SHOWN = "What's there isn't shown, in case it's a secret."


def random_looking(text: str, least: int = 20) -> bool:
    """Whether text has a long run of letters and digits that switches between capitals, small letters and digits as often as
    a random key does: every 2 or 3 characters. In words, such as OAUTH2CLIENTCREDENTIALS, a run of one kind is longer."""
    runs = re.findall(rf"[A-Za-z0-9]{{{least},}}", text)
    return any(re.search(r"\d", run) and len(run) < 4 * len(re.findall(r"[A-Z]?[a-z]+|[A-Z]+|\d+", run)) for run in runs)


def has_key(text: str) -> bool:
    return bool(KEY.search(text)) or any(random_looking(rest, 16) or _LONG.search(rest) for rest in KEY_OR_WORD.findall(text))


def _safe(name: str, quote: str = "") -> str:
    """A name from asink's own files, for a message, as _named gives it, unless it could be a key. Hiding a name costs less than
    refusing one, so any long run of letters and digits counts."""
    hidden = has_key(name) or UUID.search(name) or re.search(r"(?=[A-Za-z]{0,15}\d)[A-Za-z0-9]{16}", name)
    return "(not shown, in case it's a key)" if hidden else _named(name, quote)


def named_character(char: str) -> str:
    """A character you can't see, by its code and its name in Unicode, if it has one."""
    import unicodedata  # only here, since asink hook loads this module before every shell command

    name = unicodedata.name(char, "")
    return f"the invisible character U+{ord(char):04X}{f' ({name})' if name else ''}"


def _without_marks(found: re.Match[str]) -> str:
    """A line with a space for each right-to-left mark, if it has a right-to-left letter. On any other line a mark is left in, since there it
    only changes the order the words show in, so that "Do not run it" could be "run it Do not" to an AI."""
    import unicodedata

    line = found.group()
    if "\u200f" in line and any(char.isalpha() and unicodedata.bidirectional(char) in ("R", "AL") for char in line):
        return RIGHT_TO_LEFT.sub("\xa0", line)
    return line


def hidden_characters(text: str, where: str) -> Iterator[str]:
    """A problem for each line of text with HIDDEN characters in it. where is what the text is, for "line 2 of instructions"."""
    if "\u200f" in text:
        text = re.sub(r"[^\n\r\f]+", _without_marks, text)  # an agent's \r starts a line in its copies, and a terminal shows \f as one
    line, start, found = 1, 0, HIDDEN.search(text)
    while found:
        line += text.count("\n", start, found.start())
        start = text.find("\n", found.start())
        start = len(text) if start < 0 else start
        more = sum(1 for _ in HIDDEN.finditer(text, found.end(), start))
        others = f", and {more:,} more like it" if more else ""
        yield f"line {line}{where} has {named_character(found.group())}{others}, which an AI reads but you can't see. Take {'them' if more else 'it'} out."
        found = HIDDEN.search(text, start)


class NotTOML(ValueError):
    """What Python's reader says is wrong with TOML."""


def toml_reason(error: Exception) -> str:
    """What's wrong with TOML, which can name a key you wrote twice. If that looks like a secret, only where it is."""
    reason = _reason(error)
    if _safe(reason) == _named(reason):
        return reason
    where = re.search(r"\(at [^()]*\)$", reason)
    return f"a mistake {where.group() if where else 'in it'}, not shown, in case it's a key"


def load_toml(text: str, parse_float: Callable[[str], object] = float) -> dict:
    """What TOML says, or a ValueError that says what's wrong with it. asink reads all its TOML here, so a key of thousands of parts,
    as a cloned repository could commit, is refused before Python's reader, which would take minutes over it."""
    bare = TOML_TEXT.sub(lambda found: "\n" * found.group().count("\n"), text)  # so a line keeps its number
    for number, line in enumerate(bare.split("\n"), 1):
        if line.count(".") >= MOST_PARTS and any(key.count(".") >= MOST_PARTS for key in re.split(r"[=,\[\]{}]", line)):
            raise ValueError(f"a key or [header] has more than {MOST_PARTS} parts with dots between them (at line {number})")
    try:
        return tomllib.loads(text, parse_float=parse_float)
    except tomllib.TOMLDecodeError as error:
        raise NotTOML(toml_reason(error)) from None
    except RecursionError as error:
        raise ValueError(toml_reason(error)) from None
    except ValueError:  # Python's own, for a whole number of over 4,300 digits
        raise ValueError("a number is too long") from None


def load_own(text: str, filename: str) -> dict:
    """The TOML of one of asink's own files, or an error that names the file, and says which line is wrong before Python's reason."""
    try:
        return load_toml(text)
    except NotTOML as error:
        reason, line = str(error), re.search(r"\(at line (\d+)", str(error))
        bare = TOML_TEXT.sub("", text.split("\n")[int(line[1]) - 1]) if line else ""
        lower = ", and write true or false in lowercase" if re.search(r"\b(True|False)\b", bare) else ""
        hint = "" if reason.startswith(("Cannot", "Duplicate")) else f"Check its quotes and brackets{lower}. "  # those are for a name that's there twice
        raise ValueError(f"{filename}: {f'line {line[1]}' if line else 'this'} isn't valid TOML. {hint}{reason[0].upper()}{reason[1:]}") from None
    except ValueError as error:
        raise ValueError(f"{filename}: {error}") from None


# Problems, which are reported together.


class Problems(ValueError):
    """Several problems, each with a line of its own where there's room for one."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__(" ".join(problems))
        self.problems = problems


class Unenforced(Problems):
    """Agents with limits that a tool they go to can't enforce."""


def refuse(problems: Iterable[str], kind: type[Problems] = Problems) -> None:
    """An error if there are any problems, with the first MOST_PROBLEMS. It looks for no more, so a file full of them takes no longer."""
    found = list(islice(problems, MOST_PROBLEMS + 1))
    if len(found) > MOST_PROBLEMS:
        found[MOST_PROBLEMS:] = [f"There are more than {MOST_PROBLEMS} problems. Fix these to see the rest."]
    if found:
        raise kind([problem if len(problem) <= MOST_SAID else f"{problem[:MOST_SAID]}..." for problem in found])


def problems_in(error: Exception) -> list[str]:
    """Each problem an error has, as a message."""
    return error.problems if isinstance(error, Problems) else [_message(error)]


# Reading .asink/agents.toml.


@dataclass(frozen=True)
class Agent:
    name: str
    description: str
    readonly: bool
    instructions: str
    local: bool = False
    tools: tuple[str, ...] = ()  # empty: every tool in config.toml
    can: tuple[str, ...] | None = None  # the WORDS it lists, or None without can
    mcp: tuple[str, ...] | None = None  # MCP servers' names, or None without mcp
    model: dict[str, str] = field(default_factory=dict)  # by tool
    written: tuple[str, ...] = field(default=(), compare=False)  # can as you wrote it, for messages

    @property
    def limited(self) -> bool:
        return self.readonly or self.can is not None

    @property
    def stem(self) -> str:
        return f"{self.name}{LOCAL}" if self.local else self.name


def parse_sections(text: str, filename: str) -> dict:
    """An agents file's TOML, or an error that says what's wrong with it."""
    text = text.replace("\r\n", "\n")
    if CONFLICT_MARKER.search(text):
        raise ValueError(f"{filename}: has merge conflict markers. Resolve the conflict, then run asink sync.")
    return load_own(text, filename)


def _near(name: str, names: list[str]) -> str | None:
    """The one of names that this is probably a typo of."""
    import difflib  # only here, since asink hook loads this module before every shell command

    return next(iter(difflib.get_close_matches(_short(name).lower(), names, 1, 0.8)), None)


def parse_agents(text: str, filename: str = SOURCE, local: bool = False, home: bool = False) -> list[Agent]:
    """The agents in an agents file, or an error with every problem in it. Only the one in your home folder can have [mcp.<name>],
    [hooks.<name>] and [permissions.<name>] sections too, which mcp.py, hooks.py and permissions.py read."""
    data = parse_sections(text, filename)
    refuse(_problems(data, filename, local, home))
    agents = []
    for name, fields in data.get("agents", {}).items():
        readonly = fields.get("readonly", False)
        # \r\n and \r, as escapes can write them, become \n, as a copy is read back: by asink, which
        # would see a hand edit, and by Codex, whose TOML can't hold a lone \r.
        instructions = fields["instructions"].replace("\r\n", "\n").replace("\r", "\n")
        # Spaces at the ends of lines, and blank lines at the end, go: whitespace fixers such as pre-commit's
        # would take them out of the copies, which asink would then see as edited by hand.
        instructions = re.sub(r"(?<![ \t\v\f])[ \t\v\f]+$", "", instructions, flags=re.MULTILINE).rstrip("\n") + "\n"
        agents.append(Agent(
            name, fields["description"], readonly, instructions, local, tuple(fields.get("tools", ())),
            can=tuple(word for word in WORDS if word in fields["can"]) if "can" in fields else None,
            mcp=tuple(dict.fromkeys(fields["mcp"])) if "mcp" in fields else None,
            model=fields.get("model", {}), written=tuple(dict.fromkeys(fields.get("can", ()))),
        ))
    return agents


def _problems(data: dict, filename: str, local: bool, home: bool) -> Iterator[str]:
    """Each problem in an agents file, in the order it's there, found as it's asked for."""
    for key in data:
        if key == "skills":
            yield from _check_skills(data[key], filename, local)
        elif key in ("mcp", "hooks", "permissions") and home:
            continue
        elif key == "mcp":
            yield (
                f"{filename}: MCP servers can't be defined in a project, since a definition starts a program, and a cloned repository could "
                "bring one. Define them in [mcp.<name>] sections in ~/.asink/agents.toml, then run asink sync --global."
            )
        elif key == "hooks":
            yield (
                f"{filename}: hooks can't be defined in a project yet. Define them in [hooks.<name>] sections in ~/.asink/agents.toml, "
                "then run asink sync --global."
            )
        elif key == "permissions":
            yield (
                f"{filename}: permissions can't be set in a project, since a cloned repository could allow its own code to run without asking you. "
                "Set them in [permissions.<name>] sections in ~/.asink/agents.toml, then run asink sync --global."
            )
        elif key != "agents" and _near(key, ["agents"]):
            yield f"{filename}: unknown section {_safe(key, "'")}. An agent starts with [agents.<name>], such as [agents.reviewer]."
        elif key != "agents" and _like_an_agent(key, data[key]):
            yield f"{filename}: unknown section {_safe(key, "'")}. For an agent, write [agents.{key.lower()}]."
        elif key != "agents":
            yield (
                f"{filename}: unknown section {_safe(key, "'")}. Agents go in [agents.<name>] sections, [skills] turns on copying skills, "
                f"and MCP servers, hooks and permissions go in [mcp.<name>], [hooks.<name>] and [permissions.<name>] sections in ~/.asink/agents.toml. {NEWER}"
            )
    sections = data.get("agents", {})
    if not isinstance(sections, dict):
        yield f"{filename}: agents must be [agents.<name>] sections"
        return
    for name, fields in sections.items():
        where = f"{filename}: [agents.{_safe(_short(name))}]"
        if not NAME.fullmatch(name):
            yield f"{where}: a name is lowercase letters, digits and hyphens"
        elif WINDOWS_DEVICE.fullmatch(name):
            yield f"{where}: Windows keeps that name for a device, so its copies can't be files there"
        if not isinstance(fields, dict):
            yield f"{where}: must be a section, with fields on the lines below it"
            continue
        missing, meant = [key for key in FIELDS if key not in fields], set()
        for key, value in fields.items():
            if key not in FIELDS and (near := _near(key, missing)):
                meant.add(near)
                yield f"{where}: unknown field {_safe(key, "'")}. Did you mean {near}?"
            elif key not in FIELDS:
                yield f"{where}: unknown field {_safe(key, "'")}. The fields are {', '.join(FIELDS)}. {NEWER}"
            elif key in FIELD_CHECKS:
                yield from FIELD_CHECKS[key](value, where)
            elif not isinstance(value, FIELDS[key]):
                yield f"{where}: {key} must be {'true or false' if FIELDS[key] is bool else 'text'}"
            elif FIELDS[key] is str:
                yield from (f"{where}: {problem}" for problem in hidden_characters(value, f" of {key}"))
        for key in REQUIRED:
            if key not in meant and isinstance(value := fields.get(key, ""), str) and not value.strip():
                yield f"{where}: needs {key}"
        if "readonly" in fields and "can" in fields:
            yield f"{where}: has both readonly and can. Delete the readonly line: can already sets the limits."
        if "mcp" in fields and fields.get("readonly", False) is False and "can" not in fields and not meant & {"readonly", "can"}:
            yield f"{where}: mcp needs can, such as can = [\"read\"]. Without it, the agent already has every MCP server you've set up."


def _like_an_agent(name: str, section: object) -> bool:
    """Whether a section seems to be an agent's, without the agents. before its name: it's empty, or has a field only an agent does."""
    named = NAME.fullmatch(name.lower()) and _safe(_short(name)) == name
    return bool(named) and isinstance(section, dict) and (not section or bool(section.keys() & (FIELDS.keys() - {"mcp", "tools"})))


def _check_skills(skills: object, filename: str, local: bool) -> Iterator[str]:
    if local:
        yield f"{filename}: skills can't be local, since their copies are committed. Put [skills] in {SOURCE}."
        return
    for key in skills if isinstance(skills, dict) else ():
        if key != "copy":
            yield f"{filename}: [skills]: unknown field {_safe(key, "'")}. The only field is copy. {NEWER}"
    if not isinstance(skills, dict) or not isinstance(skills.get("copy"), bool):
        yield f"{filename}: [skills]: needs copy = true, to copy the skills in .agents/skills to Claude Code, or copy = false."


def _check_can(can: object, where: str) -> Iterator[str]:
    if not isinstance(can, list) or not all(isinstance(word, str) for word in can):
        yield f'{where}: can must be a list of words, such as ["read", "shell"]'
        return
    for word in dict.fromkeys(can):
        if word not in (*WORDS, "read"):  # read is what every agent can do, so listing it changes nothing
            yield f"{where}: can has {_safe(word, '"')}. The words are read, edit, shell, web and agents, and reading is always allowed. {NEWER}"


def _check_mcp(mcp: object, where: str) -> Iterator[str]:
    if isinstance(mcp, dict) or isinstance(mcp, list) and any(isinstance(server, dict) for server in mcp):
        yield (
            f"{where}: mcp has a server definition. Define the server in an [mcp.<name>] section in ~/.asink/agents.toml, "
            "or in each tool's own settings, then list its name here."
        )
        return
    if not isinstance(mcp, list) or not all(isinstance(server, str) for server in mcp):
        yield f'{where}: mcp must be a list of MCP server names, such as ["github"]'
        return
    for server in dict.fromkeys(mcp):
        if has_key(server) or random_looking(server):
            yield f"{where}: mcp has what looks like a key where a server's name goes. {NOT_SHOWN}"
        elif not SERVER.fullmatch(server):
            yield f"{where}: {_safe(server, '"')} isn't an MCP server name asink can use. Names are letters, digits, hyphens and single underscores between them."


def _check_model(model: object, where: str) -> Iterator[str]:
    if not isinstance(model, dict):
        yield f'{where}: model must be a table of tools and models, such as model = {{ claude-code = "haiku", codex = "gpt-6-luna" }}'
        return
    for tool, name in model.items():
        if tool not in TOOLS:
            yield f"{where}: model has unknown tool {_safe(tool, "'")}. The tools are {', '.join(TOOLS)}. {NEWER}"
        elif tool == "antigravity":
            if name not in ANTIGRAVITY_MODELS:
                yield f"{where}: model for antigravity must be inherit, flash or pro"
        elif not isinstance(name, str) or not name.strip() or not name.isprintable():  # no line break or control character is printable
            yield f"{where}: model for {tool} must be a model name on one line"
        elif name != name.strip():
            yield f"{where}: model for {tool} can't start or end with a space"


def _check_tools(tools: object, where: str) -> Iterator[str]:
    if not isinstance(tools, list) or not all(isinstance(tool, str) for tool in tools):
        yield f'{where}: tools must be a list of names, such as ["claude-code", "codex"]'
        return
    for tool in dict.fromkeys(tools):
        if tool not in TOOLS:
            yield f"{where}: unknown tool {_safe(tool, "'")}. The tools are {', '.join(TOOLS)}. {NEWER}"
    if not tools:
        yield f"{where}: choose at least one tool"


def _check_agents_tools(tools: object, where: str) -> Iterator[str]:
    """_check_tools, with one problem for all that belongs in can, such as Read and Bash."""
    if isinstance(tools, list) and all(isinstance(tool, str) for tool in tools):
        abilities = {name.casefold() for grants in GRANTS.values() for word in ("read", *WORDS) for name in (word, *grants[word])}
        rest = [tool for tool in tools if tool.partition("(")[0].casefold() not in abilities]  # Bash(git *) too
        if len(rest) < len(tools):
            yield f"{where}: tools lists coding tools, such as claude-code. For what the agent can do, use can."
            if not rest:
                return
        tools = rest
    yield from _check_tools(tools, where)


FIELD_CHECKS = {"can": _check_can, "mcp": _check_mcp, "model": _check_model, "tools": _check_agents_tools}


def read_agents(root: Path, local: bool = False, missing_ok: bool = False) -> list[Agent]:
    """The agents in agents.toml, or with local, in agents.local.toml, which can be left out, as
    can agents.toml with missing_ok."""
    rel = LOCAL_SOURCE if local else SOURCE
    text = _read_source(root, rel)
    if text is None and (local or missing_ok):
        return []
    if text is None:
        raise FileNotFoundError(f"no {SOURCE} in {_from_home(root)}. Run {_command(root, 'init')} first.")
    return parse_agents(text, rel, local, is_home(root))


def load_agents(root: Path, missing_ok: bool = False) -> list[Agent]:
    """The agents in both files, or an error with every problem in either."""
    agents, problems = [], []
    for local in (False,) if is_home(root) else (False, True):
        try:
            agents += read_agents(root, local, missing_ok)
        except ValueError as error:
            problems += problems_in(error)
    refuse(problems)
    shared = {agent.name for agent in agents if not agent.local}
    refuse(f"{LOCAL_SOURCE}: [agents.{agent.name}] is in {SOURCE} too. Rename one of them." for agent in agents if agent.local and agent.name in shared)
    return agents


def load_config(root: Path, missing_ok: bool = False) -> list[str]:
    """The tools in .asink/config.toml. Without the file, an error, or with missing_ok, as for
    a first asink init, every tool."""
    text = _read_source(root, CONFIG)
    if text is None:
        if missing_ok:
            return list(TOOLS)
        raise ValueError(f"no {CONFIG} in {_from_home(root)}. Run {_command(root, 'init')} to choose your tools.")
    settings = load_own(text.replace("\r\n", "\n"), CONFIG)
    for key in settings:
        if key != "tools":
            raise ValueError(f"{CONFIG}: unknown setting {_safe(key, "'")}. The only setting is tools. {NEWER}")
    if "tools" not in settings:
        raise ValueError(f'{CONFIG}: needs tools, such as tools = ["claude-code", "codex"]')
    return list(dict.fromkeys(check_tools(settings["tools"], CONFIG)))  # each once, since every agent goes to each


def check_tools(tools: object, where: str) -> list[str]:
    refuse(_check_tools(tools, where))
    return tools


def _read_source(root: Path, rel: str) -> str | None:
    """One of asink's TOML files, or None if it's missing. In a project, never one a symlink leads
    to out of it, such as your global agents.toml. Text that isn't UTF-8 is an error, not
    characters lost, and a BOM at the start, as Notepad and PowerShell can write, is left out."""
    path = _inside(root, rel)
    if not path.is_file():
        return None
    data = _start(path, MOST_SOURCE + 1)
    if len(data) > MOST_SOURCE:
        raise ValueError(f"{rel} is over 1 MiB, more than asink reads.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"{rel} isn't UTF-8 text, at byte {error.start}. Save it as UTF-8.") from None


# What a copy says, for whoever writes one, and importer.py, which reads what's in the tools' folders.

MARKER = "Generated by asink"
# The header _header writes: line 1 of a Codex copy, and line 2 of a Markdown one, after "---".
# Only a file with it there is asink's. It ends with a fingerprint of the copy, so a hand edit can be spotted.
FINGERPRINT_SLOT = "<fingerprint>"
HEADER = re.compile(rf"# {MARKER} from \.asink/agents(?:\.local)?\.toml\. Edit that file instead\. Fingerprint: (.*)")
TOML_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# What JSON leaves as it is but YAML can't hold: DEL, C1 controls, U+FFFE and U+FFFF, and a BOM past
# a file's start. NEL, U+2028 and U+2029 too, which YAML reads as line breaks.
YAML_UNSAFE = re.compile(r"[\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff]")
# Each format's own names for the tools that read, those each word adds, and every tool of an MCP server.
# An agent with limits gets exactly these, so a tool a later release adds is withheld, not granted.
GRANTS = {
    "claude": {
        "read": ["Read", "Grep", "Glob"],
        "edit": ["Edit", "Write", "NotebookEdit"],
        "shell": ["Bash", "PowerShell"],
        "web": ["WebFetch", "WebSearch"],
        "agents": ["Agent"],
        "mcp": "mcp__{}__*",
    },
    "gemini": {
        "read": ["read_file", "read_many_files", "list_directory", "glob", "grep_search"],
        "edit": ["write_file", "replace"],
        "shell": ["run_shell_command"],
        "web": ["google_web_search", "web_fetch"],
        "agents": [],  # it lets no agent start another
        "mcp": "mcp_{}_*",
    },
}
# What an agent's limits can ask of a tool: whether this agent's do, and how an error says a tool can't.
# "one" stands for the agent. Those in MCP_ASKS come from mcp, and the others from readonly or can.
ASKS: dict[str, tuple[Callable[[Agent], bool], str]] = {
    "no edits": (lambda agent: agent.readonly or agent.can is not None and "edit" not in agent.can, "keep {one} from editing files"),
    "edits or commands, but no MCP": (
        lambda agent: bool({"edit", "shell"} & set(agent.can or ())), "let {one} edit files or run commands and still keep it off your MCP servers"
    ),
    "no web": (lambda agent: agent.can is not None and "web" not in agent.can, "keep {one} off the web"),  # readonly leaves the web to each tool
    "no MCP": (lambda agent: agent.limited, "keep {one} off your MCP servers"),
    "some MCP": (lambda agent: bool(agent.mcp), "keep {one} to the MCP servers it names"),
    "MCP with _": (lambda agent: any("_" in server for server in agent.mcp or ()), "keep {one} to an MCP server with _ in its name"),
    "agents": (lambda agent: "agents" in (agent.can or ()), "let {one} start other agents and keep its other limits"),
}
MCP_ASKS = ("some MCP", "MCP with _")
# What each tool can't enforce, so an agent that asks it is an error there. A wrong gap here writes a copy that
# looks limited but isn't, so each tool has a test. Checked by _check_limits before any copy is written. An error
# gives a tool's first gap, so those that no change to can would fix come first, and "agents", which taking it out fixes, last.
LIMITS = {
    "claude-code": (),
    # It can't withhold the web either, but no agent with limits gets past MCP servers.
    "codex": ("no edits", "no MCP"),
    # It reads mcp_github_x_* as the server github, so it can't be given a server named github_x.
    "gemini-cli": ("MCP with _", "agents"),
    # Its one limit, readonly, refuses edits, commands, MCP servers and starting agents together, and leaves the web on.
    "grok-build": ("some MCP", "edits or commands, but no MCP", "no web", "agents"),
    # With any MCP server set up, it gives every agent every server, whatever the agent's tools say.
    "antigravity": ("no MCP",),
}


def _unmet(tool: str, agent: Agent) -> list[str]:
    """The agent's ASKS that a tool can't meet, the one an error gives first."""
    return [ask for ask in LIMITS[tool] if ASKS[ask][0](agent)]


def _header_in(text: str | None) -> tuple[re.Match[str] | None, bool]:
    """asink's header in a file, if it's where asink puts it, and whether git left a merge
    conflict there. Two branches that change a copy both change its fingerprint, so git's
    conflict in a copy starts at the header."""
    lines = (text or "").split("\n", 3)[:3] + ["", ""]  # padded, for a file of fewer lines
    if lines[0] == "---":  # a Markdown copy, with the header in its frontmatter
        del lines[0]
    conflict = lines[0].startswith("<<<<<<< ")
    return HEADER.fullmatch(lines[1] if conflict else lines[0]), conflict


def generated(text: str | None) -> bool:
    """Whether a file is a copy that asink wrote."""
    return _header_in(text)[0] is not None


def _string(value: str) -> str:
    """value as a JSON string, which TOML and YAML both read back exactly."""
    return YAML_UNSAFE.sub(lambda m: f"\\u{ord(m.group()):04x}", json.dumps(value, ensure_ascii=False))


def _block(text: str) -> str:
    """text as a TOML string over several lines, with what one can't hold escaped."""
    text = text.replace("\\", "\\\\").replace('"""', '""\\"')
    return f'"""\n{TOML_CONTROL.sub(lambda m: f"\\u{ord(m.group()):04x}", text)}"""'
