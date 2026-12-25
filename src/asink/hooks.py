"""Hooks, which you write once, in [hooks.<name>] sections in ~/.asink/agents.toml: reading and checking them, approving them,
and running them when a tool is about to run a shell command. A hook answers nothing, or blocks the command. Whatever goes wrong
blocks it too. The entries that run asink hook in each tool's settings are in entries.py."""

from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import stat
import sys
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import NoReturn

from .paths import FLAT_HOOK_FILE, HOOK_FILES, TOOLS, _apply, _check_way, _contents, _from_home, _inside, _is_link, _message, _named, _remove, _short, _start, check_version, escaped, project_here, shown
from .source import NAME, NEWER, SOURCE, WINDOWS_DEVICE, _read_source, _safe, check_tools, parse_sections

WINDOWS = os.name == "nt"  # where hooks don't run yet: finding your home folder there without the environment isn't settled
SCRIPTS = ".asink/hooks"  # the files your hooks run
MOST_FILES, MOST_BYTES = 1000, 16 * 1024 * 1024  # in SCRIPTS, since asink reads it all before every shell command
MOST_INPUT, MOST_OUTPUT = 16 * 1024 * 1024, 1024 * 1024  # bytes, of a tool's input, and of what a hook prints
MOST_REASON = 10_000  # characters of a hook's reason
# Files that aren't part of a hook: what macOS, Windows and editors leave behind.
NOISE = re.compile(r"\.DS_Store|Thumbs\.db|.*\.swp|.*~")
FILE_NAME = re.compile(r"[ -\[\]-~]+")  # printable ASCII, with no \

HOOK_FIELDS = ("event", "actions", "run", "timeout", "tools")
EVENT, ACTION = "before-tool", "shell"  # the only ones so far
LATER_EVENTS, LATER_ACTIONS = ("session-start", "after-tool", "turn-end"), ("edit", "mcp")
# Seconds. Every entry has the same timeout, so changing a hook's own never changes the entry, which Codex would ask you to
# review again. asink answers well before it, at OWN_TIME and what its hooks may take, since past it some tools let the command through.
ENTRY_TIMEOUT, MOST_TIMEOUT, OWN_TIME, TIMEOUT = 600, 590, 3, 30

# Each settings file asink adds an entry to: its tool, that tool's name for before-tool, and what makes the tool block the command if
# asink can't run. Never another value for Codex's onFailure: it then drops every hook in the file. Antigravity has no such setting.
GATES = {
    ".claude/settings.json": ("claude-code", "PreToolUse", {"onFailure": "block"}),
    # /hooks in Codex shows the statusMessage. Never change it: Codex would skip every user's entry until they reviewed it again.
    ".codex/hooks.json": ("codex", "PreToolUse", {"onFailure": "block", "statusMessage": "asink: your hooks"}),
    ".grok/hooks/asink.json": ("grok-build", "preToolUse", {"failClosed": True}),
    ".cursor/hooks.json": ("grok-build", "preToolUse", {"failClosed": True}),
    ".agents/hooks.json": ("antigravity", "PreToolUse", {}),
}
# What each tool calls its shell tools. Gemini CLI isn't here, so a hook that goes to it is an error, until hooks are tested there.
SHELL_TOOLS = {
    "claude-code": ("Bash", "PowerShell"),
    "codex": ("Bash", "exec_command"),
    "grok-build": ("Shell", "Bash", "run_terminal_command"),  # in the Agents Window, then in the Terminal UI
    "antigravity": ("run_command",),
}
# What asink check says about each tool a hook goes to.
GATE_NOTES = {
    "codex": "Codex before 0.173.0 may let a command through if asink can't run. The last version tested is 0.180.0. In any version, no hook sees text sent to a shell that's already running. After you update Codex, open /hooks. It can skip a hook you reviewed before, without telling you.",
    "grok-build": "hooks haven't been tested in Grok Build's Agents Window, only in its Terminal UI.",
    "antigravity": "Antigravity lets a command through, and says nothing, if asink can't run. By its docs, no hook sees text sent to a shell that's already running.",
}

# What asink approve and check say about every hook, as docs/hooks.md does.
LIMITS = (
    "A hook catches mistakes, such as an AI running git push --force. It isn't a security boundary. A project's own settings can switch your hooks off "
    "in Claude Code, Codex and Antigravity, and the tool may not tell you. The AI can also get around a hook. In a project you don't trust, use the "
    "tool's own permissions and sandbox."
)
APPROVED = "These hooks catch mistakes. A project's settings can switch them off in some tools: see https://github.com/stevethetechguy/asink-cli/blob/main/docs/hooks.md"

# What you approved: hashes, and where each hook's program is. Outside ~/.asink/, which people keep in their dotfiles, since an
# approval is for one machine. Only asink approve writes it.
RECORD = ".local/state/asink/home-hooks.json"
RECORD_VERSION = 1
APPROVE, SYNC = "asink approve", "asink sync --global"
PUT_BACK = f"Put the file back, or take the hook's section out and run {SYNC}, then {APPROVE}, in a terminal."
# Variables that AI tools set for the commands they run. One only ever makes asink approve refuse.
AI_MARKS = (
    "CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_MANAGED_BY_NPM", "CODEX_SANDBOX", "CODEX_THREAD_ID", "GROK_AGENT", "GROK_SESSION_ID",
    "CURSOR_AGENT", "ANTIGRAVITY_AGENT", "ANTIGRAVITY_CONVERSATION_ID", "GEMINI_CLI", "AI_AGENT",
)

Files = dict[str, str]  # each file in SCRIPTS, by its path there, and the SHA-256 of what's in it


# Reading and checking [hooks.<name>].


@dataclass(frozen=True)
class Hook:
    name: str
    event: str
    actions: tuple[str, ...]
    run: tuple[str, ...]  # the program, then its arguments
    timeout: int = TIMEOUT
    tools: tuple[str, ...] = ()  # empty: every tool in config.toml


def load_hooks(root: Path) -> list[Hook]:
    """The hooks in ~/.asink/agents.toml, or an empty list if there's no file, which load_agents reports."""
    text = _read_source(root, SOURCE)
    return [] if text is None else parse_hooks(text)


def parse_hooks(text: str) -> list[Hook]:
    data = parse_sections(text, SOURCE)
    if "hooks" in data and WINDOWS:
        raise ValueError(f"{SOURCE}: asink can't run hooks on Windows yet. Take the [hooks.<name>] sections out.")
    sections = data.get("hooks", {})
    if not isinstance(sections, dict):
        raise ValueError(f"{SOURCE}: hooks must be [hooks.<name>] sections")
    hooks = []
    for name, fields in sections.items():
        where = f"{SOURCE}: [hooks.{_safe(_short(name))}]"
        if not NAME.fullmatch(name) or WINDOWS_DEVICE.fullmatch(name):
            raise ValueError(f"{where}: a name is lowercase letters, digits and hyphens, and not one Windows keeps for a device")
        if not isinstance(fields, dict):
            raise ValueError(f"{where}: must be a section, with fields on the lines below it")
        for key in fields:
            if key not in HOOK_FIELDS:
                raise ValueError(f"{where}: unknown field {_safe(key, "'")}. The fields are {', '.join(HOOK_FIELDS)}. {NEWER}")
        event, actions, run, timeout = fields.get("event"), fields.get("actions"), fields.get("run"), fields.get("timeout", TIMEOUT)
        if event != EVENT:
            raise ValueError(f"{where}: event must be {EVENT}. {', '.join(LATER_EVENTS[:-1])} and {LATER_EVENTS[-1]} aren't built yet. {NEWER}")
        if not isinstance(actions, list) or not actions or not all(isinstance(action, str) for action in actions):
            raise ValueError(f'{where}: {EVENT} needs actions, such as actions = ["{ACTION}"]')
        for action in actions:
            if action != ACTION:
                raise ValueError(f"{where}: actions has {_safe(action, '"')}. A hook can watch only {ACTION} for now. {' and '.join(LATER_ACTIONS)} aren't built yet. {NEWER}")
        if not isinstance(run, list) or not run or not all(isinstance(item, str) and "\0" not in item for item in run) or not run[0].strip():
            raise ValueError(f'{where}: run must be a list: the program, then its arguments, such as ["python3", "-I", "-B", "{SCRIPTS}/check.py"]')
        if type(timeout) is not int or not 1 <= timeout <= MOST_TIMEOUT:  # True is an int too
            raise ValueError(f"{where}: timeout must be a whole number of seconds, from 1 to {MOST_TIMEOUT}")
        if "tools" in fields:
            check_tools(fields["tools"], where)
        hooks.append(Hook(name, event, tuple(dict.fromkeys(actions)), tuple(run), timeout, tuple(fields.get("tools", ()))))
    return hooks


def hooks_for(tool: str, hooks: list[Hook]) -> list[Hook]:
    """The hooks that run in a tool, or an error if they may take longer together than any tool is known to wait."""
    found = [hook for hook in hooks if not hook.tools or tool in hook.tools]
    if (total := sum(hook.timeout for hook in found)) > MOST_TIMEOUT:
        own = ENTRY_TIMEOUT - MOST_TIMEOUT
        raise ValueError(
            f"{SOURCE}: the {EVENT} hooks for {TOOLS[tool][0]} add up to {total + own} seconds with asink's {own}, over the {ENTRY_TIMEOUT} {TOOLS[tool][0]} allows. "
            f"Lower their timeouts, or leave {TOOLS[tool][0]} out with tools = [...]."
        )
    return found


def check_hooks(hooks: list[Hook], tools: list[str]) -> None:
    """An error if a hook goes to a tool that can't run it, before any entry is changed."""
    for hook in hooks:
        goes = [tool for tool in dict.fromkeys(tools) if not hook.tools or tool in hook.tools]
        if untested := [tool for tool in goes if tool not in SHELL_TOOLS]:
            rest = [tool for tool in dict.fromkeys(hook.tools or tools) if tool in SHELL_TOOLS]
            raise ValueError(
                f"{SOURCE}: [hooks.{hook.name}]: asink doesn't add hooks to {' or '.join(TOOLS[tool][0] for tool in untested)} yet, since they haven't been tested there. "
                + (f"Leave it out with tools = {json.dumps(rest)}." if rest else "Give the hook another tool, or remove it.")
            )
    for tool in tools:
        hooks_for(tool, hooks)


# The scripts, and the fingerprint of the whole set.


def read_scripts(root: Path) -> Files:
    """The sum of every file in .asink/hooks/. An error for what could run without asink seeing it change, or that's too much to
    read before every shell command."""
    folder = _inside(root, SCRIPTS)
    files, todo, count, left = {}, [""], 0, MOST_BYTES
    while todo and folder.is_dir():
        below = todo.pop()
        with os.scandir(folder / below) as inside:
            for entry in inside:
                rel = f"{below}{entry.name}"
                named = _named(f"{SCRIPTS}/{rel}")
                if NOISE.fullmatch(entry.name):
                    continue
                if _is_link(entry):
                    raise ValueError(f"{named} is a symlink, and what it leads to could change. Put the file itself there.")
                if entry.name == "__pycache__" or entry.name.endswith(".pyc"):
                    raise ValueError(f"{named} holds compiled Python, which can run in place of a script. Delete it, and run Python hooks with -B.")
                if not FILE_NAME.fullmatch(entry.name):
                    raise ValueError(f"{named} has a name asink can't fingerprint the same way on every machine. Use plain letters with no accents, and no \\.")
                count += 1
                if entry.is_dir(follow_symlinks=False):
                    todo.append(f"{rel}/")
                elif not entry.is_file(follow_symlinks=False):
                    raise ValueError(f"{named} isn't a file or a folder.")
                elif count <= MOST_FILES and entry.stat(follow_symlinks=False).st_size <= left:  # before reading it
                    data, _ = _contents(folder / rel, left)
                    left -= len(data)
                    files[rel] = hashlib.sha256(data).hexdigest()
                else:
                    left = -1
                if count > MOST_FILES or left < 0:
                    raise ValueError(f"{SCRIPTS}/ is over {MOST_BYTES // 1024 ** 2} MiB or {MOST_FILES:,} files and folders. Keep only your hooks' scripts there.")
    return files


def check_scripts(root: Path, hooks: list[Hook], files: Files) -> list[str]:
    """An error if a hook runs a script that asink can't tell has changed: one in your home folder but not in .asink/hooks/. For one
    outside your home folder, a note."""
    notes = []
    for hook in hooks:
        for index, item in enumerate(hook.run):
            if index == 0 and "/" not in item:  # looked up on PATH, when you approve it
                continue
            if (script := _script(root, item)) is not None:
                if script not in files and not any(rel.startswith(f"{script}/") for rel in files):
                    raise ValueError(f"{SOURCE}: [hooks.{hook.name}]: run names {_named(item)}, which isn't there. {PUT_BACK}")
                continue
            if index and (item == "-m" or item.startswith("-") and "=" in item and _outside(root, item.partition("=")[2], files)):
                notes.append(f"hook {hook.name} runs with {_named(item)}, and asink can't tell when what that loads changes")
                continue
            if index == 0 and not os.path.isabs(item):
                raise ValueError(f"{SOURCE}: [hooks.{hook.name}]: run starts with {_named(item)}. Give a program's name or its full path, or a script in {SCRIPTS}/.")
            path = os.path.join(root, item)
            if not os.path.isfile(path) or index == 0 and not _is_script(path):  # a program's path is recorded, not what's in it
                continue
            if _within(path, root):
                raise ValueError(
                    f"{SOURCE}: [hooks.{hook.name}]: run names {_named(item)}, which is in your home folder but not in {SCRIPTS}/, so asink couldn't tell when it changes. "
                    "Move it there."
                )
            notes.append(f"hook {hook.name} runs {_named(item)}, which isn't in {SCRIPTS}/, so asink can't tell when it changes")
    return notes


def _outside(root: Path, item: str, files: Files) -> bool:
    """Whether an option's value names something on disk, other than a file in .asink/hooks/."""
    script = _script(root, item)
    return bool(item) and (script is None or not any(f"{rel}/".startswith(f"{script}/") for rel in files)) and os.path.exists(os.path.join(root, item))


def _script(root: Path, item: str) -> str | None:
    """An item of run as a path in .asink/hooks/, or None if it isn't one, or has a .. in it, which a link could take elsewhere."""
    path = os.path.normpath(os.path.join(root, item))
    folder = os.path.join(root, SCRIPTS)
    return None if ".." in item.split("/") or not path.startswith(f"{folder}/") else path.removeprefix(f"{folder}/")


def _within(path: str, root: Path) -> bool:
    """Whether a path is in root, as it's written or once its links are followed. By what's on disk, since macOS takes /users for /Users."""
    places = [folder for place in (os.path.normpath(path), os.path.realpath(path)) for folder in Path(place).parents]
    return any(folder.exists() and folder.samefile(root) for folder in places)


def _is_script(path: str) -> bool:
    try:
        return _start(path, 2) == b"#!"
    except OSError:  # one you can run but not read isn't a script
        return False


def _sum(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def hook_fingerprint(hooks: list[Hook], files: Files) -> str:
    """Of every hook, in order and with its defaults, and every file in .asink/hooks/, so none can change, come or go unseen."""
    return f"h{_sum({'hooks': [asdict(hook) for hook in hooks], 'files': sorted(files.items())})}"


# Approving. The record says what you approved, and the environment can't choose which record that is.


class NotApproved(ValueError):
    """The hooks aren't the ones in the record, or there's no record asink can trust."""


def account_home() -> Path:
    """Your home folder by the system's own account database. An error if HOME says otherwise, since a tool or a project can set it."""
    if WINDOWS:
        raise ValueError("asink can't run hooks on Windows yet.")
    import pwd  # which Windows lacks

    try:
        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        raise ValueError("this system has no account for you, so asink can't tell where your home folder is.") from None
    if not home.is_absolute() or os.path.realpath(home) != os.path.realpath(Path.home()):
        raise ValueError("HOME isn't your account's home folder, so asink can't trust it. Unset HOME, or set it to that folder.")  # not named: the AI reads this
    return home


def _record_place(home: Path) -> Path:
    """Where the record is, or an error if a link leads there, as to your dotfiles, where an approval would travel to other machines."""
    _check_way(home, RECORD)
    path = home / RECORD
    if os.path.realpath(path.parent) != os.path.join(os.path.realpath(home), os.path.dirname(RECORD)):
        raise NotApproved(f"{_from_home(path.parent)} is a link, or is in one, so asink won't keep your approval there. Make it a folder of its own.")
    return path


def _read_record(home: Path) -> dict:
    path = _record_place(home)
    name = f"asink's record of the hooks you approved, {_from_home(path)},"
    try:
        for place in (path, path.parent):
            found = os.lstat(place)
            if stat.S_ISLNK(found.st_mode):
                raise NotApproved(f"{name} is a link.")
            if found.st_uid != os.getuid() or found.st_mode & 0o022:
                raise NotApproved(f"{name} isn't only yours: another account owns it or its folder, or can change it.")
        record = json.loads(_contents(path, MOST_BYTES)[0])
    except FileNotFoundError:
        raise NotApproved("asink's hooks aren't approved on this machine.") from None
    except OSError as error:
        raise NotApproved(f"{name} can't be read: {error.strerror}.") from None
    except (ValueError, RecursionError) as error:
        if isinstance(error, NotApproved):
            raise
        raise NotApproved(f"{name} is damaged.") from None
    if not isinstance(record, dict) or record.get("version") != RECORD_VERSION:
        raise NotApproved(f"{name} is in a format this asink doesn't know.")
    if not isinstance(record.get("fingerprint"), str) or not all(
        isinstance(record.get(key), dict) and all(isinstance(value, str) for value in record[key].values()) for key in ("programs", "hooks", "files")
    ):
        raise NotApproved(f"{name} is damaged.")
    return record


def approved_programs(home: Path, hooks: list[Hook], files: Files) -> dict[str, str]:
    """The program of each hook, by its full path, if this whole set of hooks and files is the one you approved. If not, an error."""
    record = _read_record(home)
    if record["fingerprint"] != hook_fingerprint(hooks, files):
        raise NotApproved("asink's hooks changed since you approved them on this machine.")
    for hook in hooks:
        path = record["programs"].get(hook.name, "")
        if not os.path.isabs(path) or not _runs(path):
            raise NotApproved(f"the program of hook {hook.name}, {_named(_from_home(Path(path))) if path else 'which the record lacks'}, isn't there any more.")
    return record["programs"]


def _runs(path: str) -> bool:
    return os.path.isfile(path) and os.access(path, os.X_OK)


def find_program(root: Path, name: str) -> str:
    """A hook's program, by its full path. A name is looked up in the full paths on PATH only, and never in the current folder. An error,
    not the next one on PATH, if it finds one inside the project you're in or an active virtual environment. A path you wrote yourself may be there."""
    if "/" in name:
        found = [os.path.normpath(os.path.join(root, name))]
    else:
        folders = [folder for folder in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(folder)]
        found = [os.path.join(folder, name) for folder in folders if os.path.isdir(folder) and not os.path.samefile(folder, os.curdir)]
    for path in found:
        if _runs(path):
            if "/" not in name and (inside := _project_code(path)):
                raise ValueError(
                    f"run starts with {_named(name)}, and the first one on your PATH is {_named(_from_home(Path(path)))}, inside {inside}. It would run before "
                    f"every shell command in every project, and a project's code can change it. Deactivate the environment, so it's off your PATH, then run "
                    f"{APPROVE} again, or write the program's full path in run."
                )
            return path
    raise ValueError(f"run starts with {_named(name)}, which isn't {'a program asink can run' if '/' in name else 'a program in the folders on your PATH'}")


def _project_code(path: str) -> str | None:
    """What a program on PATH is inside, if that's the project you're in, or the virtual environment that's active, wherever you are. None if
    neither. Not any git repository, which Homebrew and pyenv are."""
    active = os.environ.get("VIRTUAL_ENV", "")
    # Its folder's links are followed too, and not only its own: a virtual environment's python3 is a link to a Python outside it.
    places = (path, os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path)))
    for folder, what in ((project_here(), "this project"), (Path(active) if active else None, "the virtual environment that's active")):
        if folder and folder.is_dir() and any(_within(place, folder) for place in places):
            return what
    return None


def approve() -> int:
    """asink approve: show you the hooks as they are now, ask, and record exactly those. By hand only, since what it approves then runs
    before every shell command, and is what holds the AI back."""
    home = account_home()
    if not by_hand():
        raise ValueError("asink approve asks you first, so run it yourself, in a terminal.")
    if mark := ai_mark():
        raise ValueError(own_terminal(mark, APPROVE))
    path = _record_place(home)
    hooks, files, programs = load_hooks(home), read_scripts(home), {}
    notes = check_scripts(home, hooks, files)
    for hook in hooks:
        try:
            programs[hook.name] = find_program(home, hook.run[0])
        except ValueError as error:
            raise ValueError(f"{SOURCE}: [hooks.{hook.name}]: {error}") from None
        if "/" not in hook.run[0] and _is_script(programs[hook.name]):
            notes.append(f"hook {hook.name} runs {_named(programs[hook.name])}, which is a script outside {SCRIPTS}/, so asink can't tell when it changes")
    new = {
        "version": RECORD_VERSION, "fingerprint": hook_fingerprint(hooks, files), "programs": programs,
        "hooks": {hook.name: _sum(asdict(hook)) for hook in hooks}, "files": files,
    }
    try:
        old = _read_record(home)
    except NotApproved as error:
        print(escaped(str(error)))
        old = {"programs": {}, "hooks": {}, "files": {}}
    if new == old:
        print("Your hooks are the ones you approved.")
        return 0
    state = lambda kind, name: "new" if name not in old[kind] else "changed" if old[kind][name] != new[kind][name] else "the same"
    for hook in hooks:
        print(f"hook {hook.name} ({state('hooks', hook.name)}): {_described(hook)}")
        moved = old["programs"].get(hook.name, programs[hook.name]) != programs[hook.name]
        print(escaped(f"  program: {programs[hook.name]}{f', which was {old['programs'][hook.name]}' if moved else ''}"))
    for rel in sorted(files):
        print(escaped(f"file {SCRIPTS}/{rel} ({state('files', rel)})"))
    for kind, prefix in (("hooks", "hook "), ("files", f"file {SCRIPTS}/")):
        for name in sorted(old[kind].keys() - new[kind].keys()):
            print(escaped(f"{prefix}{name} (removed)"))
    for note in notes:
        print(escaped(f"note: {note}"))
    if hooks:
        print(LIMITS)
    else:
        print("There are no hooks now, so asink would let every command through.")
    try:
        answer = input("Approve these? They run before every shell command your AI tools run. [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        print("Not approved. Nothing changed.")
        return 1
    if path.is_symlink():  # or it would be written where the link leads
        _remove(home, RECORD)
    _apply(home, {RECORD: json.dumps(new, indent=2) + "\n"}, {RECORD: 0o600})
    path.parent.chmod(0o700)
    print(f"Approved. {APPROVED}" if hooks else "Approved.")
    return 0


def by_hand() -> bool:
    """Whether someone is at a terminal, to read what asink says and to answer."""
    return bool(sys.stdin and sys.stdout and sys.stdin.isatty() and sys.stdout.isatty())


def ai_mark() -> str | None:
    """A variable that an AI tool sets for the commands it runs, if one is set here."""
    return next((name for name in AI_MARKS if os.environ.get(name)), None)


def own_terminal(mark: str | None, command: str) -> str:
    """What to do about a command that needs you at a terminal: because of the variable found, or with none, since there's no terminal."""
    return f"{mark} is set here, as an AI tool sets it for the commands it runs. Run {command} yourself, in a terminal of your own." if mark else f"Run {command} in one."


def _described(hook: Hook) -> str:
    """What a hook runs, as a JSON list, so ["python3 x.py"] and ["python3", "x.py"] can't look alike."""
    where = f", in {' and '.join(hook.tools)}" if hook.tools else ""
    return f"{hook.event} ({', '.join(hook.actions)}) runs {json.dumps(hook.run)}, for up to {hook.timeout} second{'' if hook.timeout == 1 else 's'}{where}"


def approval_problem(root: Path, hooks: list[Hook], files: Files) -> str | None:
    """Why asink would block every command, for you, or None if the hooks are approved."""
    try:
        approved_programs(root, hooks, files)
    except NotApproved as error:
        return f"{error} Until you run {APPROVE} in a terminal, asink blocks every shell command in the tools they go to."
    return None


# Running, as asink hook --global <tool> before-tool, from a tool's entry.


class Runner:
    """One run of asink hook. It answers once, whether that's from the hooks or from the timer that ends the run, and then exits."""

    def __init__(self, tool: str | None) -> None:
        self.tool = tool
        self.hook = ""  # the one that's running
        self.process = None
        self.starting = False  # a hook's program may be running, but asink doesn't have its process yet
        self.signaled = False  # the tool stopped asink meanwhile
        self.start = time.monotonic()
        self.once = threading.Lock()  # taken to answer, and never given back
        self.timer: threading.Timer | None = None

    def allow(self, seconds: int) -> None:
        """Give the run OWN_TIME, and these seconds for its hooks, from when it started."""
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(self.start + OWN_TIME + seconds - time.monotonic(), self.out_of_time)
        self.timer.daemon = True
        self.timer.start()

    def out_of_time(self) -> None:
        self.answer("asink ran out of time before the tool's limit")

    def stopped(self, *_: object) -> None:
        """The tool is stopping asink. A hook's program is in a session of its own, so it would go on, with nothing to end it.
        While one is starting, asink can't stop it yet, so run() calls this again once it can."""
        if self.starting:
            self.signaled = True
            return
        if not self.once.locked():  # or an answer is being given, maybe by this very thread, and it stops the hook too
            self.answer("asink was stopped before it had checked this command")

    def stop(self) -> None:
        """Stop the hook that's running, and whatever it started."""
        if self.process and self.process.returncode is None:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except OSError:  # it has just ended
                pass

    def answer(self, reason: str | None) -> NoReturn:
        """Print the tool's own form of a block, with the reason, or of nothing to say, and exit. asink never says a command is allowed,
        so each tool's own rules and questions stay in charge."""
        self.once.acquire()  # whoever comes second waits here until the exit below
        self.stop()
        code, out, err = 0, {}, ""
        if reason is not None:
            reason = f"{reason} (asink hook {self.hook})" if self.hook else reason
            claude = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}
            if self.tool == "antigravity":  # where exit code 2 is a failed hook, which lets the command through
                out = {"decision": "deny", "reason": reason}
            else:
                code, err = 2, reason
                out = {"permission": "deny", "agent_message": reason, "user_message": reason, **claude} if self.tool == "grok-build" else claude
        for number, text in ((2, err), (1, json.dumps(out))):
            data = text.encode("utf-8", "replace")
            try:
                while data:
                    data = data[os.write(number, data):]
            except OSError:  # the tool has closed it
                pass
        os._exit(code)  # at once, even with the timer or a hook's own processes still there

    def decide(self, args: list[str]) -> str | None:
        """Why to block the command, or None. Anything that goes wrong is an error, which blocks it too."""
        check_version()
        if args != ["--global", self.tool, EVENT]:
            raise ValueError(f"asink hook doesn't know {_named(' '.join(args))}. Run asink sync --global to update asink's entries.")
        given = _read_input()
        # Grok Build runs Claude Code's hooks as well as its own. Only its input has one of these, as text, at the top. Its own entries run the hooks.
        if self.tool == "claude-code" and any(isinstance(given.get(mark), str) for mark in ("cursor_version", "hookEventName")):
            return None
        home = account_home()
        hooks, files = load_hooks(home), read_scripts(home)
        # The whole set first, so a hook that's gone, or no longer goes to this tool, never reads as nothing to say.
        check_scripts(home, hooks, files)  # before it, since this says what to do about a script that's gone
        programs = approved_programs(home, hooks, files)
        command, folder = _call(self.tool, given)
        ours = hooks_for(self.tool, hooks)
        self.allow(sum(hook.timeout for hook in ours))
        for hook in ours:
            self.hook = hook.name
            call = {"version": 1, "event": hook.event, "hook": hook.name, "tool": self.tool, "action": ACTION, "command": command}
            if (reason := self.run(hook, programs[hook.name], home, call | ({"cwd": folder} if folder else {}))) is not None:
                return reason
        self.hook = ""
        return None

    def run(self, hook: Hook, program: str, home: Path, call: dict) -> str | None:
        """Run a hook's program, and read its answer: why to block the command, or None. It gets the command only as JSON on stdin, never in
        an argument or a variable. Files, not pipes, so a process it leaves behind can't keep asink waiting."""
        import subprocess
        import tempfile

        with tempfile.TemporaryFile() as stdin, tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
            stdin.write(json.dumps(call).encode())
            stdin.seek(0)
            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
            self.starting = True
            try:
                self.process = subprocess.Popen([program, *hook.run[1:]], cwd=home, env=env, stdin=stdin, stdout=stdout, stderr=stderr, start_new_session=True)
            finally:  # even if it couldn't start
                self.starting = False
                if self.signaled:
                    self.stopped()
            late = threading.Event()
            timer = threading.Timer(hook.timeout, lambda: (late.set(), self.stop()))  # wait(timeout) looks only every 50 ms
            timer.daemon = True
            timer.start()
            code = self.process.wait()
            timer.cancel()
            if late.is_set():
                raise ValueError(f"the hook gave no answer in {hook.timeout} second{'' if hook.timeout == 1 else 's'}")
            said = []
            for file in (stdout, stderr):
                file.seek(0)
                said.append(file.read(MOST_OUTPUT + 1))
        if any(len(data) > MOST_OUTPUT for data in said):
            raise ValueError("the hook printed more than 1 MiB")
        return _answer(code, *said)


def run_hooks(args: list[str]) -> NoReturn:
    """asink hook. Every error, a bug in asink included, blocks the command."""
    runner = Runner(next((arg for arg in args if arg in SHELL_TOOLS), None))
    try:  # the setup too: an error outside this would end asink with exit code 1, which lets the command through in some tools
        runner.allow(0)
        for name in ("SIGTERM", "SIGHUP", "SIGINT"):
            if hasattr(signal, name):  # Windows has no SIGHUP
                signal.signal(getattr(signal, name), runner.stopped)
        reason = runner.decide(args)
    except BaseException as error:  # KeyboardInterrupt and MemoryError too
        reason = f"asink blocked this command, since it couldn't check it: {_why(error)}"
    runner.answer(reason)


def _why(error: BaseException) -> str:
    text = str(error) if isinstance(error, ValueError) else f"{type(error).__name__}: {error}"
    try:
        text = _message(error) if isinstance(error, OSError) else text
        if isinstance(error, NotApproved):
            text += f" Ask the user to run {SYNC}, then {APPROVE}, in a terminal. Don't run them yourself."
        elif PUT_BACK in text:
            text += " Ask the user to do that. Don't do it yourself."
        return shown(text, Path.home())
    except Exception:  # as when there's no home folder to show paths from
        return escaped(text) if isinstance(error, ValueError) else type(error).__name__  # the system's own errors name whole paths


def _read_input() -> dict:
    """The tool's JSON. Read to its end even if it's too long, so the tool never finds the pipe closed."""
    data = sys.stdin.buffer.read(MOST_INPUT + 1)
    if len(data) > MOST_INPUT:
        while sys.stdin.buffer.read(MOST_INPUT):
            pass
        raise ValueError("the tool's input is over 16 MiB")
    try:
        given = json.loads(data)
    except (ValueError, RecursionError):
        raise ValueError("the tool's input isn't JSON") from None
    if not isinstance(given, dict):
        raise ValueError("the tool's input isn't a JSON object")
    return given


def _call(tool: str, given: dict) -> tuple[str, str | None]:
    """The shell command a tool is about to run, and the folder it names, if that's a full path. An error if the command isn't where the tool
    puts it, as after an update that renames something."""
    if tool == "antigravity":
        call = given.get("toolCall")
        calls = [(call.get("name"), call.get("args"))] if isinstance(call, dict) else []
        key, folders = "CommandLine", given.get("workspacePaths")
    else:
        names = [("tool_name", "tool_input"), ("toolName", "toolInput")][:2 if tool == "grok-build" else 1]  # Grok Build can send both
        calls = [(given.get(name), given.get(args)) for name, args in names if name in given]
        key, folders = "command", given.get("workspace_roots")
        if tool == "grok-build" and given.get("toolInputTruncated"):
            raise ValueError("Grok Build sent only part of the command")
    commands = []
    for name, args in calls:
        if name not in SHELL_TOOLS[tool]:
            raise ValueError(f"asink doesn't know {TOOLS[tool][0]}'s tool {_named(_short(str(name)), '"')}")
        commands.append(args.get(key) if isinstance(args, dict) else None)
    if not commands or not all(isinstance(command, str) and command and command == commands[0] for command in commands):
        raise ValueError(f"{TOOLS[tool][0]}'s input has no shell command where asink looks for it")
    only = folders[0] if isinstance(folders, list) and len(folders) == 1 else None
    places = [given.get("cwd"), *([given.get("workspaceRoot")] if tool == "grok-build" else []), *([only] if tool in ("grok-build", "antigravity") else [])]
    folder = next((place for place in places if place), None)
    return commands[0], folder if isinstance(folder, str) and os.path.isabs(folder) else None


def _answer(code: int, out: bytes, err: bytes) -> str | None:
    """What a hook said: why to block the command, or None for nothing to say. Anything but exactly one of the answers it can give is an error."""
    if code == 2:
        if reason := _plain(err.decode("utf-8", "replace")):
            return reason
        raise ValueError("the hook ended with exit code 2, and no reason on stderr")
    if code:
        last = _plain(err.decode("utf-8", "replace")).rpartition("\n")[2]
        raise ValueError(f"the hook ended with {f'exit code {code}' if code > 0 else f'signal {-code}'}{f': {_short(last)}' if last else ''}")
    if not out:
        return None
    try:
        said = json.loads(out.decode("utf-8"))
    except (ValueError, RecursionError):
        raise ValueError('the hook printed something other than one JSON object, such as {"block": "why"} or {}') from None
    if said == {}:
        return None
    if not isinstance(said, dict) or said.keys() != {"block"} or not isinstance(said["block"], str) or not (reason := _plain(said["block"])):
        raise ValueError('the hook\'s answer must be {"block": "why"}, with a reason that isn\'t empty, or {}')
    return reason


def _plain(text: str) -> str:
    """A hook's text, with its line breaks and tabs but no other control characters, such as a terminal's escape codes."""
    return "".join(char for char in text if char in "\n\t" or char.isprintable()).strip()[:MOST_REASON]


# Telling the AI about a sync that failed, from the hooks that run asink sync.


def hook_reply(event: str, error: Exception) -> str:
    """What asink sync --hook prints when it can't sync: the problem, for the AI, which can fix
    it, and for you. The hook still succeeds, so nothing is blocked."""
    if event == "antigravity":  # each Antigravity hook runs --hook antigravity, and is told its event on stdin
        try:
            given = {} if sys.stdin.isatty() else json.load(sys.stdin.buffer)  # bytes, which json reads as UTF-8, not in Windows' code page
        except Exception:  # no input, not JSON, nested too deeply to read, or no stdin at all
            given = {}
        message = f"asink couldn't update the agent copies: {error}"
        if isinstance(given, dict) and given.get("hookEventName") == "PostToolUse" and isinstance(given.get("result"), str):
            # After an edit, its AI reads only the tool's output, which a hook can replace: so the output, then the problem.
            return json.dumps({"overwriteResult": f"{given['result']}\n\n{message}" if given["result"] else message})
        return json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": message}}]})  # read when a session starts
    reply = {
        "systemMessage": f"asink: {error}",
        "hookSpecificOutput": {"hookEventName": event, "additionalContext": f"asink couldn't update the agent copies: {error}"},
    }
    if event in HOOK_FILES[FLAT_HOOK_FILE]:  # Grok Build's: its Agents Window reads additional_context, and its Terminal UI the rest
        reply["additional_context"] = reply["hookSpecificOutput"]["additionalContext"]
    return json.dumps(reply)
