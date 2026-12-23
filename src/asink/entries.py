"""asink's entries in each tool's settings, the hooks that run asink sync and those that run your own hooks: finding, writing and
updating them, and the command they run in your home folder."""

from __future__ import annotations

import json
import math
import os
import re
import shlex
import site
import stat
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .hooks import (
    APPROVE, ENTRY_TIMEOUT, EVENT, GATE_NOTES, GATES, LIMITS, SCRIPTS, SHELL_TOOLS, Files, Hook, _described, _sum, account_home, ai_mark, approval_problem,
    by_hand, check_hooks, check_scripts, load_hooks, own_terminal, read_scripts,
)
from .paths import (
    FLAT_HOOK_FILE, GROUPED_HOOK_FILE, HOOK_FILES, HOOK_GROUP, TOOLS, _apply, _at, _check_way, _command, _contents, _find_program, _from_home,
    _inside, _message, _named, _read, _reason, escaped, is_home, project_here, shown,
)
from .source import CONFIG, MOST_SOURCE, load_config, load_toml

# In a project, each hook runs "asink sync --hook <event>": plain words, so it runs the same in sh, bash,
# cmd and PowerShell. In your home folder, it runs asink's Python by its full path (_hook_command).
HOOK_COMMAND = "asink sync"
# The hooks you write, in your home folder, run through an entry of their own in each tool's settings, a gate.
GATE_COMMAND = "asink hook"
# The start of a command that runs asink's Python by its full path. A word is in or out of quotes, and only of one command.
_WORD = r"""(?:'[^']*'|"[^"]*"|[^\s'";&|])+"""
PYTHON_COMMAND = rf"(?:{_WORD} /d /c )?{_WORD} (?:-I|-E -P) -m "  # on Windows, Codex's may start with cmd.exe (_shell_word). -E -P came before -I
SYNC_HOOK = re.compile(rf"(?:{HOOK_COMMAND}|(?:{PYTHON_COMMAND})?{HOOK_COMMAND} --global) --hook (.*)", re.DOTALL)  # and the event
# The gate you said you had reviewed in Codex, and where it was in the file, since Codex's trust goes by both. Only asink approve writes it.
PLACE = ".local/state/asink/codex-place.json"
# The shells that may run each settings file's hooks on Windows. Codex uses PowerShell, or cmd.exe without it,
# and Antigravity uses cmd.exe. Both hand cmd.exe the command as it is. Gemini CLI and Grok Build's Agents
# Window use PowerShell, and Claude Code uses Git Bash, or PowerShell without it. Neither looks in the current
# folder, as cmd.exe does. Grok Build's Terminal UI, "grok" here, reads ~/.claude/settings.json and
# .cursor/hooks.json as well as its own (_hook_shells).
# On macOS and Linux, every tool runs hooks through sh, or a shell like it.
HOOK_SHELLS = {
    ".claude/settings.json": ("git-bash", "powershell", "grok"),
    ".codex/hooks.json": ("powershell", "cmd"),
    ".gemini/settings.json": ("powershell",),
    ".grok/hooks/asink.json": ("grok",),
    ".cursor/hooks.json": ("powershell", "grok"),
    ".agents/hooks.json": ("cmd",),
}


def _hook_problems(root: Path) -> list[str]:
    """What check --global says about asink's hooks in your home folder: the settings files init --global
    would change, each named once, by what's wrong with them. init updates them, not sync, since Codex
    asks you to trust a hook again when its command changes."""
    try:
        changed = _hook_files(root, load_config(root))
    except (OSError, ValueError) as error:
        return [f"error  {_message(error)}"]
    if _user_installed():  # which init would refuse, so not a line that says to run it
        try:
            _check_python()
        except ValueError as error:
            return [f"error  {error}"]
    by_name = [rel for rel, (_, stale) in changed.items() if any(command.startswith(HOOK_COMMAND) for command in stale)]
    moved = [rel for rel, (_, stale) in changed.items() if stale and rel not in by_name]
    other = [rel for rel in changed if rel not in by_name + moved]
    fix, names = _command(root, "init"), lambda rels: ", ".join(map(_named, rels))
    return [f"error  {problem}" for rels, problem in [
        (by_name, f"asink's hooks in {names(by_name)} run asink by name, as asink wrote them before 0.15.1, so on Windows a tool could run "
                  f"a program named asink from a project's folder instead. Run {fix} to name asink's Python by its full path."),
        (moved, f"asink's hooks in {names(moved)} run asink on another Python than this asink's, {_named(_from_home(Path(_python())))}, such as one "
                f"it was installed on before, or with other options. Run {fix} to update them."),
        (other, f"asink's hooks in {names(other)} aren't the ones {fix} adds for the tools in {CONFIG}. Run {fix} to update them."),
    ] if rels]


def _hook_files(root: Path, tools: list[str]) -> dict[str, tuple[str | None, list[str]]]:
    """The tools' settings files whose hooks init changes: each one's new text, or None to remove it, and
    asink's commands in it that this asink writes otherwise, such as asink by name, as before 0.15.1, for
    check --global to name. A tool that was dropped loses asink's hook, and everything else in each file
    is kept. A file that isn't a JSON object is an error, before any is changed."""
    changes: dict[str, tuple[str | None, list[str]]] = {}
    hooked = {setting for tool in tools for setting in TOOLS[tool][2]}
    for setting, events in HOOK_FILES.items():
        rel = _at(root, setting)
        path = root / rel
        if setting not in hooked and HOOK_COMMAND not in (_read(path) or ""):
            continue  # a tool you don't use, with no asink hook to take out
        raw = _read_settings(path, rel) if path.exists() else "{}"
        settings, before = _settings(raw, rel), _settings(raw, rel)  # before, to see whether init changes anything
        command = lambda event: {"type": "command", "command": _hook_command(root, setting, event)}
        taken: list[tuple[str, str]] = []  # asink's commands in the file, and the event of each
        if setting == GROUPED_HOOK_FILE:  # asink's hooks are a group of their own, with no "hooks" list around an event's
            group = settings.pop(HOOK_GROUP, None)
            group = group if isinstance(group, dict) else {}
            for entries in group.values():
                taken += [(hook["command"], "antigravity") for _, hook in _asinks_hooks(entries, "antigravity")]
            if setting in hooked:  # "--hook antigravity", for a reply in Antigravity's format
                ours = lambda matcher: {"matcher": matcher, "hooks": [command("antigravity")]} if matcher else command("antigravity")
                settings[HOOK_GROUP] = {
                    event: _updated(group.get(event), "antigravity", ours(matcher)) or [ours(matcher)] for event, matcher in events.items()
                }
        else:
            hooks = settings.setdefault("hooks", {})
            if not isinstance(hooks, dict) or not all(isinstance(entries, list) for entries in hooks.values()):
                raise ValueError(f'{rel}: "hooks" must be an object with a list of hooks for each event, such as {{"Stop": [...]}}.')
            was = dict(hooks)  # each event's hooks before init
            for event in list(hooks):  # take out asink's hooks first, so running it again adds nothing
                hooks[event] = [kept for entry in hooks[event] if (kept := _without_asink(entry, event, taken))]
                if not hooks[event]:
                    del hooks[event]
            if setting in hooked:
                for event, matcher in events.items():
                    entry = command(event) if setting == FLAT_HOOK_FILE else {"hooks": [command(event)]}
                    ours = {"matcher": matcher, **entry} if matcher else entry
                    hooks[event] = _updated(was.get(event), event, ours) or [*hooks.get(event, []), ours]
                if setting == FLAT_HOOK_FILE:
                    settings = {"version": 1, **settings}
            if not hooks and before.get("hooks") != {}:  # an empty one of yours stays
                del settings["hooks"]
        if settings != before:  # so a file init has nothing to change in stays exactly as it was
            empty = not settings or (setting == FLAT_HOOK_FILE and set(settings) == {"version"})
            stale = [ours for ours, event in taken if setting in hooked and ours != _hook_command(root, setting, event)]
            changes[rel] = None if empty else _settings_text(settings, raw), stale
    return changes


def _hook_rewrites(root: Path) -> tuple[dict[str, tuple[str, list[str]]], list[Exception]]:
    """The settings files whose hooks of asink's run asink otherwise than this asink writes them, such as
    by name, as before 0.15.1: each one's text with those commands rewritten where they are, and the
    commands. Then what's wrong with each file that can't be rewritten, which doesn't stop the others.
    Nothing is added or taken out, which init does. For sync --global, and a hook's notice."""
    rewrites, problems = {}, []
    for setting in HOOK_FILES:
        rel = _at(root, setting)
        path = root / rel
        try:
            _check_way(root, rel)
            raw = _read_settings(path, rel) if path.exists() else ""
            if HOOK_COMMAND not in raw:
                continue  # no hook of asink's
            settings, grouped, stale = _settings(raw, rel), setting == GROUPED_HOOK_FILE, []
            events = settings.get(HOOK_GROUP if grouped else "hooks")
            for name, entries in events.items() if isinstance(events, dict) else []:
                event = "antigravity" if grouped else name
                for _, hook in _asinks_hooks(entries, event):
                    if hook["command"] != (now := _hook_command(root, setting, event)):
                        stale.append(hook["command"])
                        hook["command"] = now
            if stale:
                rewrites[rel] = _settings_text(settings, raw), stale
        except (OSError, ValueError) as error:
            problems.append(error)
    return rewrites, problems


def _sync_hooks(root: Path) -> tuple[list[str], list[str]]:
    """What sync --global run by hand does after the copies: rewrite asink's hooks in your home folder that
    run asink otherwise than this asink writes them, in every file it can, once the checks init --global
    makes pass. What it changed, and what's wrong with the files it couldn't. Never from a hook, since in
    a session, asink may be a project's own. A hook is never added or taken out."""
    rewrites, errors = _hook_rewrites(root)
    problems = [_message(error) for error in errors]
    if not rewrites:
        return [], problems
    try:
        _check_python()
    except ValueError as error:
        return [], [f"didn't update asink's hooks in {', '.join(map(_named, rewrites))}: {error}", *problems]
    changes = []
    for rel, (text, _) in rewrites.items():
        try:
            changes += _apply(root, {rel: text})
        except (OSError, ValueError) as error:
            problems.append(_message(error))
    return changes, problems


def _hook_notice(root: Path) -> str | None:
    """A line for you, from a global hook as a session starts, when asink's global hooks run asink
    otherwise than this asink writes them. Not for the AI, which shouldn't fix it: run in a project,
    asink could name that project's Python in every hook. If asink's Python can't be named in one, and
    sync --global can't update any other, it points to check --global, which says why. None if all is well,
    or a settings file can't be read, since its hooks may be up to date. check --global explains that too."""
    rewrites, errors = _hook_rewrites(root)
    stale = [command for _, commands in rewrites.values() for command in commands]
    if not stale:
        return "asink: asink can't update your global hooks. Run asink check --global in a terminal to see why." if any(isinstance(error, HookCommandError) for error in errors) else None
    how = "run asink by name, as before 0.15.1" if any(command.startswith(HOOK_COMMAND) for command in stale) else "run asink on another Python, or with other options, than this asink does"
    return f"asink: your global hooks {how}. Run asink sync --global in a terminal, outside any project, to update them."


def _read_settings(path: Path, rel: str) -> str:
    """A settings file's text, or an error that names it if it isn't UTF-8, as JSON must be."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{rel} isn't UTF-8 text, at byte {error.start}. Save it as UTF-8.") from None


def _settings(raw: str, rel: str) -> dict:
    """A settings file's JSON object, or an error that says what's wrong with it."""
    try:
        settings = json.loads(raw, parse_float=_number, parse_constant=_number)
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{rel} isn't valid JSON: {_reason(error)}") from None
    if not isinstance(settings, dict):
        raise ValueError(f"{rel} must hold a JSON object, between {{ and }}.")
    return settings


def _settings_text(settings: dict, raw: str) -> str:
    """settings as JSON, indented as raw is, or with 2 spaces, and with its characters as they are, except
    a lone surrogate, from an escape such as \\ud800, which UTF-8 can't hold."""
    indent = re.search(r"\n([ \t]+)\S", raw)
    text = json.dumps(settings, indent=indent.group(1) if indent else 2, ensure_ascii=False, allow_nan=False) + "\n"
    return re.sub("[\ud800-\udfff]", lambda found: f"\\u{ord(found.group()):04x}", text)


def _number(text: str) -> float:
    """A number in a settings file, or an error for one JSON can't hold: NaN and Infinity, which Python
    reads though they aren't JSON, and a number too big for a float, as 1e400, which it reads as infinity.
    Written back, each would be NaN or Infinity, which the tools' JSON readers reject."""
    number = float(text)
    if not math.isfinite(number):
        raise ValueError(f"{_named(text)} isn't a number JSON can hold")
    return number


def _without_asink(entry: object, event: str, taken: list[tuple[str, str]], ours: Callable[[object, str], bool] | None = None) -> object:
    """The hook entry without asink's commands for the event, which go in taken, with the event, or None
    if nothing else is left. Only the commands asink adds count, so a hook of yours that runs asink sync stays."""
    ours = ours or _ours
    if not isinstance(entry, dict) or not isinstance(entry.get("hooks", []), list):
        return entry  # a shape asink never writes, so not asink's
    hooks = entry["hooks"] if "hooks" in entry else [entry]  # the Agents Window's format has one command, and no "hooks" list
    kept = []
    for hook in hooks:
        if isinstance(hook, dict) and ours(hook.get("command"), event):
            taken.append((hook["command"], event))
        else:
            kept.append(hook)
    if len(kept) == len(hooks):
        return entry
    return {**entry, "hooks": kept} if kept and "hooks" in entry else None


def _asinks_hooks(entries: object, event: str, ours: Callable[[object, str], bool] | None = None) -> list[tuple[dict, dict]]:
    """asink's hooks for the event among its entries in a settings file, each with the entry it's in. Those that run asink sync, or
    the kind ours says."""
    ours = ours or _ours
    found = []
    for entry in entries if isinstance(entries, list) else []:
        hooks = entry.get("hooks", [entry]) if isinstance(entry, dict) else []  # the Agents Window's has no "hooks" list
        found += [(entry, hook) for hook in (hooks if isinstance(hooks, list) else []) if isinstance(hook, dict) and ours(hook.get("command"), event)]
    return found


def _updated(entries: object, event: str, ours: dict) -> list | None:
    """The event's entries, with asink's hook where it is, now running the command in ours, the entry asink
    adds, and any field you added to it, such as a timeout, kept. None if it isn't there once, for the same
    tool calls, for init to add it."""
    found = _asinks_hooks(entries, event)
    if len(found) != 1:
        return None
    [(entry, hook)], [command] = found, ours.get("hooks", [ours])
    if entry.get("matcher") != ours.get("matcher") or ("hooks" in entry) != ("hooks" in ours) or hook.get("type") != command["type"]:
        return None
    hook["command"] = command["command"]
    return entries


def _ours(command: object, event: str) -> bool:
    """Whether a hook's command is one asink adds for the event: in a project, asink sync by name, and in
    your home folder, a Python by its full path, quoted for a shell or not, which may be one asink has
    since moved from, or asink by name, as before 0.15.1. Not a list, which a command may be too."""
    found = isinstance(command, str) and SYNC_HOOK.fullmatch(command)
    return bool(found) and found[1] == event


def _is_gate(command: object, event: str) -> bool:
    """Whether a hook's command is one of asink's gates, for any tool, since each file is only one tool's."""
    return isinstance(command, str) and bool(re.fullmatch(rf"(?:{PYTHON_COMMAND})?{GATE_COMMAND} --global [a-z-]+ {EVENT}", command))


class HookCommandError(ValueError):
    """asink's Python has a path that can't be written in a tool's hooks."""


def _hook_command(root: Path, setting: str, event: str) -> str:
    """The command of asink's hook for the event, in a tool's settings file. In a project, asink by
    name, since the file is committed. In your home folder, the Python asink runs on, by its full path,
    so no tool looks asink up. On Windows, cmd.exe looks in the folder it's in first, the project's,
    where a cloned repo can leave an asink.cmd, and Codex runs your hooks there even before you trust
    the project. -I keeps that Python from reading PYTHONPATH, PYTHONHOME and PYTHONUSERBASE, which a
    project could set, and from importing a module in the current folder. It also leaves out user
    site-packages, and so an asink installed with pip install --user, which _check_python refuses."""
    if not is_home(root):
        return f"{HOOK_COMMAND} --hook {event}"
    python = _shell_word(_python(), setting)
    if python is None:  # PowerShell and Git Bash, which read it differently in quotes, never look in the current folder
        return f"{HOOK_COMMAND} --global --hook {event}"
    # -I doesn't stop PYTHONEXECUTABLE, or on macOS __PYVENV_LAUNCHER__, from pointing Python at another
    # virtualenv's asink. A project can set those for a tool, as with env in Claude Code's settings, but that's for
    # the tool's own trust step to stop: such a project could set DYLD_INSERT_LIBRARIES or LD_PRELOAD, or add a hook.
    return f"{python} -I -m asink sync --global --hook {event}"


def _python() -> str:
    """The Python asink runs on, by its full path, with no .. in it. Its symlinks are kept, since
    resolving a virtualenv's python would name the Python the virtualenv was made from."""
    return os.path.normpath(os.path.abspath(sys.executable))


def _check_python() -> None:
    """An error, before init --global changes any file, or sync --global any hook, if your global hooks
    can't count on the Python asink runs on: one in uv's cache, as uvx and uv run --with run asink, which
    uv deletes when the command ends or it cleans the cache, or in pipx's, as pipx run runs asink, or one
    inside the project you're in, such as its .venv, which would run that project's code in every project,
    or one that doesn't run this asink when the hooks run it, as with pip install --user."""
    python, prefix = _python(), Path(sys.prefix).resolve()
    install = f"Install asink with uv tool install asink-cli or pipx install asink-cli, then run {_command(Path.home(), 'init')}"
    # uv's cache has a CACHEDIR.TAG, and folders such as archive-v0 and builds-v0 in it. A virtualenv uv makes has the tag too.
    if any(re.fullmatch(r"[a-z]+-v\d+", folder.name) and (folder.parent / "CACHEDIR.TAG").is_file() for folder in prefix.parents):
        raise ValueError(f"asink is running from uv's cache, as uvx and uv run --with run it, and uv deletes it when it cleans the cache or sooner, so your global hooks would stop working. {install}.")
    # pipx run names a virtualenv in its cache with a hash. pipx install's, in venvs, is named asink-cli, with the --suffix you gave.
    if re.fullmatch(r"[0-9a-f]{15}(-[0-9a-f]{8})?", prefix.name) and (prefix / "pipx_metadata.json").is_file():
        raise ValueError(f"asink is running from pipx's cache, as pipx run runs it, and pipx deletes it after 14 days or sooner, so your global hooks would stop working. {install}.")
    if (project := project_here()) and prefix.is_relative_to(project):
        raise ValueError(
            f"asink is running on a Python inside this project, in {_named(_from_home(prefix))}. Your global hooks would run it "
            f"in every project, and this project's code can change it. {install} outside this project."
        )
    command = [python, "-I", "-m", "asink", "--version"]  # as the hooks run it
    try:
        ran = subprocess.run(command, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=60)
        said = ran.stdout.strip() or (ran.stderr.strip().splitlines() or [f"nothing, and exit code {ran.returncode}"])[-1]
    except subprocess.TimeoutExpired:
        said = "nothing for 60 seconds"
    except OSError as error:  # such as a Python that isn't there
        said = _message(error)
    if said != f"asink {__version__}":
        if _user_installed():
            raise ValueError(
                "asink was installed with pip install --user, which your global hooks don't support. They run Python with -I, which leaves out packages "
                f"installed that way, since a project could change where Python looks for them. {install}."
            )
        raise ValueError(
            f"your global hooks would run {_named(_from_home(Path(python)))} -I -m asink, and that gave {_named(said)}, "
            f"not asink {__version__}. {install}."
        )


def _user_installed() -> bool:
    """Whether this asink is in user site-packages, where pip install --user puts it."""
    return Path(__file__).resolve().is_relative_to(Path(site.getusersitepackages()).resolve())


def _check_hook_commands(root: Path, tools: list[str]) -> None:
    """An error, before init --global changes any file, if asink's Python can't be named in a tool's hooks. It
    gives each reason, and says how to go on without the tools that's true of, and what that removes."""
    left_out: list[str] = []
    reasons: dict[str, str] = {}  # each once, though it names the first of the settings files it's true of
    for tool in tools:
        for setting in TOOLS[tool][2]:
            try:
                _hook_command(root, setting, "")  # the event makes no difference
            except HookCommandError as error:
                reasons.setdefault(str(error).replace(setting, ""), str(error))
                if tool not in left_out:
                    left_out.append(tool)
    if not reasons:
        return
    message = " Also, ".join(reasons.values())
    if others := [tool for tool in tools if tool not in left_out]:
        names = " and ".join(filter(None, [", ".join(left_out[:-1]), left_out[-1]]))
        message += (
            f" Or run {_command(root, 'init')} --tools {','.join(others)}, which leaves out {names} and removes any hooks and "
            f"agent copies asink made for {'them' if len(left_out) > 1 else 'it'}."
        )
    raise ValueError(message)


def _shell_word(path: str, setting: str, windows: bool = os.name == "nt") -> str | None:
    """path, as a command starts with it in every shell that may run the setting's hooks, or None for asink
    by name, where only shells that never look in the current folder run them, and no quoting reads the
    same in each. On Windows, Git Bash takes \\ for an escape, and PowerShell runs a name in quotes only
    after &, which cmd.exe and Git Bash read as something else. An error if cmd.exe may run them and there's
    no way to give it the path."""
    if not windows:
        return shlex.quote(path)
    shells, plain = _hook_shells(setting), re.fullmatch(r"[\w\\/.:-]+", path)
    if "cmd" in shells:
        path = path.replace("/", "\\")
        if plain:
            return path
        if "powershell" not in shells:
            return f'"{path}"'  # in quotes, cmd.exe reads only %NAME% as other than itself
        # PowerShell and cmd.exe both run cmd.exe by its own full path, which needs no quotes, and hand it the path in
        # quotes. It keeps those only around a path with no symbols (cmd /?). /d skips the commands AutoRun sets.
        if not re.fullmatch(r"[\w\\.:' -]+", path):
            raise HookCommandError(
                f"on Windows, Codex runs the hooks in {setting} through PowerShell or cmd.exe, and there's no way to write a path such as "
                f"{_named(_from_home(Path(path)))} that both run. Install asink where its path has no symbols, then run {_command(Path.home(), 'init')}."
            )
        return rf'{os.environ.get("SystemRoot", r"C:\Windows")}\System32\cmd.exe /d /c "{path}"'
    if "cmd-escaped" not in shells:
        return path.replace("\\", "/") if plain else None
    if not plain:
        raise HookCommandError(
            f"with GROK_SHELL set to cmd, Grok Build runs the hooks in {setting} through cmd.exe, which can't run a path that needs quotes, "
            f"as {_named(_from_home(Path(path)))} does, since Grok Build escapes them, and which would look for asink in the project's folder first. "
            f"Install asink where its path has no spaces or symbols, or set GROK_SHELL to powershell, then run {_command(Path.home(), 'init')}."
        )
    # With /, as without GROK_SHELL=cmd, so hooks stay up to date where only init, or only the session, has it.
    return path.replace("\\", "/")


def _hook_shells(setting: str) -> set[str]:
    """The shells that may run the setting's hooks on Windows, from HOOK_SHELLS. Grok Build's Terminal UI
    uses PowerShell, or Git Bash without it, unless GROK_SHELL names cmd. Then it uses cmd.exe, and hands
    it the command with each quote in it escaped as \\", which cmd.exe doesn't read as an escape."""
    grok = ("cmd-escaped",) if os.environ.get("GROK_SHELL", "").strip().lower() in ("cmd", "cmd.exe") else ("powershell", "git-bash")
    return {shell for name in HOOK_SHELLS[setting] for shell in (grok if name == "grok" else (name,))}


# The gates: the entries that run your hooks, each before a tool's shell commands.


@dataclass
class Gate:
    """What to change in one tool's settings file."""
    rel: str
    change: str  # added, updated or removed
    text: str | None = None  # the file's new text, or None to remove it
    place: dict | None = None  # the gate, as a hash, and where it then is in the event's list


def _gate(root: Path, setting: str, wanted: bool) -> Gate | None:
    """A settings file's gate, as it should be. change is empty if it is already. None if there's none, and shouldn't be. The entry is
    all asink's, with no field of yours kept, since one such as async would open it. A new one goes last, and one that's there stays
    where it is, since Codex trusts a hook by its place, yours too."""
    tool, event, closed = GATES[setting]
    rel, grouped, flat = _at(root, setting), setting == GROUPED_HOOK_FILE, setting == FLAT_HOOK_FILE
    _check_way(root, rel)
    if not wanted and (not (root / rel).exists() or GATE_COMMAND.encode() not in (root / rel).read_bytes()):
        return None  # before it's read as text, so a file that's broken, but not asink's to change, isn't an error here
    raw = _read_settings(root / rel, rel) if (root / rel).exists() else "{}"
    settings, before = _settings(raw, rel), _settings(raw, rel)
    key = _gate_group(settings, event) if grouped else "hooks"
    events = settings.setdefault(key, {})
    entries = events.setdefault(event, []) if isinstance(events, dict) else None
    if not isinstance(entries, list):
        raise ValueError(f'{rel}: "{key}" must be an object with a list of hooks for each event, such as {{"Stop": [...]}}.')
    if grouped:  # and no other field
        events = settings[key] = {name: there for name, there in events.items() if isinstance(there, list)}
    hook = {"type": "command", "command": f"{_hook_python(setting)} -I -m {GATE_COMMAND} --global {tool} {EVENT}" if wanted else "", "timeout": ENTRY_TIMEOUT, **closed}
    matcher = f"^({'|'.join(SHELL_TOOLS[tool])})$"  # whole, or Bash would match a tool such as BashOutput
    entry = {"matcher": matcher, **hook} if flat else {"matcher": matcher, "hooks": [hook]}
    found = _asinks_hooks(entries, event, _is_gate)
    alone = len(found) == 1 and len(found[0][0].get("hooks", [None])) == 1  # with no hook of yours in the same entry
    if wanted and alone:
        events[event] = [entry if there is found[0][0] else there for there in entries]
    else:
        events[event] = [kept for there in entries if (kept := _without_asink(there, event, [], _is_gate))] + ([entry] if wanted else [])
    index = next(index for index, there in enumerate(entries) if there is found[0][0]) if alone else len(events[event]) - 1
    place = {"place": [index, 0], "entry": _sum(entry)} if wanted else None
    if not events[event]:
        del events[event]
    if not events:
        del settings[key]
    if flat and wanted:
        settings = {"version": 1, **settings}
    if not found and not wanted or settings == before:
        return Gate(rel, "", place=place) if wanted else None
    empty = not settings or flat and set(settings) == {"version"}
    return Gate(rel, "removed" if not wanted else "updated" if found else "added", None if empty else _settings_text(settings, raw), place)


def _gate_group(settings: dict, event: str) -> str:
    """The name of the gate's group in Antigravity's file, which is the one it has, or a new one. It's kept only in that file, so
    never print it: say "asink's hook group"."""
    for name, group in settings.items():
        if name != HOOK_GROUP and isinstance(group, dict) and _asinks_hooks(group.get(event), event, _is_gate):
            return name
    return f"{HOOK_GROUP}-{os.urandom(16).hex()}"


def _hook_python(setting: str) -> str:
    return _shell_word(_python(), setting) or ""  # always one, but on Windows, where hooks don't run


def _gates(root: Path, hooks: list[Hook], tools: list[str]) -> tuple[dict[str, Gate], list[str]]:
    """The gate in each settings file that has one or should, and what's wrong with each file that can't be read."""
    gates, problems = {}, []
    for setting, (tool, _, _) in GATES.items():
        try:
            if gate := _gate(root, setting, tool in tools and any(not hook.tools or tool in hook.tools for hook in hooks)):
                gates[setting] = gate
        except OSError as error:
            if hooks:  # without any, what reads the file for asink's other hooks says so
                problems.append(_message(error))
        except ValueError as error:
            problems.append(_message(error))
    return gates, problems


def _checked(root: Path) -> tuple[list[Hook], Files, list[str], list[str]]:
    """Your hooks, their scripts, the tools in config.toml, and notes on the scripts. An error if anything about them is wrong."""
    hooks, tools = load_hooks(root), load_config(root)
    if not hooks:  # so nothing about the scripts stops the gates being taken out
        return [], {}, tools, []
    check_hooks(hooks, tools)
    account_home()
    files = read_scripts(root)
    return hooks, files, tools, check_scripts(root, hooks, files)


def _reviewed(root: Path) -> dict | None:
    """The gate you said you had reviewed in Codex, or None if there's none, or asink can't tell."""
    try:
        _check_way(root, PLACE)
        return _settings(_read_settings(root / PLACE, PLACE), PLACE)
    except (OSError, ValueError):
        return None


UNREVIEWED = (
    "Codex may be skipping asink's entry in {rel}, and any of yours after it, without a word: you haven't told asink that you reviewed it as it is now. "
    "It may be new, or have changed, or have moved, since Codex goes by an entry's place too. Open /hooks in Codex and review it"
)


def _review_note(root: Path, codex: Gate) -> list[str]:
    """What sync and check go on saying, until you tell asink approve that you reviewed the gate in Codex."""
    return [] if _reviewed(root) == codex.place else [f"{UNREVIEWED.format(rel=codex.rel)}, then run {APPROVE} in a terminal, which asks you about it."]


def review_codex(root: Path) -> None:
    """The rest of asink approve: ask whether you reviewed the gate in Codex, if it's not as it was when you last did. asink can't tell, since
    only Codex knows, so nothing else may put an end to the note above."""
    try:
        hooks, _, tools, _ = _checked(root)
    except (OSError, ValueError):  # which sync and check report
        return
    codex = _gates(root, hooks, tools)[0].get(".codex/hooks.json")
    if not codex or not codex.place or codex.change or _reviewed(root) == codex.place:  # one that sync has yet to change can't have been reviewed
        return
    print(shown(f"{UNREVIEWED.format(rel=codex.rel)}.", root))
    try:
        answer = input("Have you reviewed it in Codex? [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() in ("y", "yes"):
        _apply(root, {PLACE: json.dumps(codex.place) + "\n"}, {PLACE: 0o600})
    else:
        print(f"asink sync and asink check will go on saying so. Run {APPROVE} again once you have.")


# The first version of each tool that blocks a command if asink can't run, with onFailure, and the program that gives its version.
FIRST_CLOSED = {"claude-code": ("claude", (2, 1, 295), ""), "codex": ("codex", (0, 173, 0), ", then open /hooks there")}


def _old_tools(root: Path, gates: dict[str, Gate]) -> list[str]:
    """A warning for each tool with a gate whose program on your PATH is too old to block when asink can't run. Nothing if asink can't tell.
    By hand only, since it runs them."""
    warnings = []
    for tool in dict.fromkeys(GATES[setting][0] for setting, gate in gates.items() if gate.place):
        if tool not in FIRST_CLOSED:
            continue
        command, first, then = FIRST_CLOSED[tool]
        if (program := _find_program(command)) is None:
            continue
        try:
            ran = subprocess.run([program, "--version"], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            continue
        found = re.search(rb"\b(\d+)\.(\d+)\.(\d+)", ran.stdout)
        if found and tuple(map(int, found.groups())) < first:
            name = TOOLS[tool][0]
            warnings.append(f"your {name} is {found[0].decode()}. Before {'.'.join(map(str, first))}, it may let a command through if asink can't run. Update {name}{then}.")
    return warnings


def sync_gates(root: Path) -> tuple[list[str], list[str]]:
    """What sync --global and init --global do for your hooks, run by hand, never from a hook: add, update and remove the gates. What
    changed, and what's wrong. It never approves a hook, and takes a gate out only with you there, in a terminal."""
    try:
        hooks, files, tools, _ = _checked(root)
    except (OSError, ValueError) as error:
        return [], [_message(error)]
    gates, problems = _gates(root, hooks, tools)
    lines, changes = [], {setting: gate for setting, gate in gates.items() if gate.change}
    if removed := [gate.rel for gate in changes.values() if gate.change == "removed"]:
        if (mark := ai_mark()) or not by_hand():
            problems.append(f"asink's hooks in {', '.join(map(_named, removed))} should go, but asink takes them out only in a terminal. {own_terminal(mark, _command(root, 'sync'))}")
            changes = {setting: gate for setting, gate in changes.items() if gate.change != "removed"}
    if any(gate.change != "removed" for gate in changes.values()):
        try:
            _check_python()
        except ValueError as error:
            problems.append(f"didn't add or update asink's hooks in {', '.join(_named(gate.rel) for gate in changes.values() if gate.change != 'removed')}: {error}")
            changes = {setting: gate for setting, gate in changes.items() if gate.change == "removed"}
    done = set()
    for setting, gate in changes.items():
        try:
            lines += _apply(root, {gate.rel: gate.text})
            done.add(gate.change)
            if GATES[setting][0] == "codex" and gate.change == "removed":
                lines.append("note: if you have hooks of your own after asink's in Codex, open /hooks there to review them, since they moved.")
        except (OSError, ValueError) as error:
            problems.append(_message(error))
            gates.pop(setting)
    if "removed" in done:
        lines.append("note: a session that's open may keep asink's hook until you restart it, and would then block every shell command.")
    codex = gates.get(".codex/hooks.json")
    if codex and codex.place and (not codex.change or ".codex/hooks.json" in changes):
        lines += [f"note: {note}" for note in _review_note(root, codex)]
    lines += [f"note: {warning}" for warning in _old_tools(root, gates)]
    if hooks and (problem := approval_problem(root, hooks, files)):
        problems.append(problem)
    return lines, problems


def report_gates(root: Path) -> tuple[list[str], bool]:
    """What check --global says about your hooks, ready to print, and whether all is well."""
    try:
        hooks, files, tools, notes = _checked(root)
    except (OSError, ValueError) as error:
        return [f"error  {shown(_message(error), root)}"], False
    gates, problems = _gates(root, hooks, tools)
    problems += [
        f"{'should be removed' if gate.change == 'removed' else 'missing' if gate.change == 'added' else 'out of date'}: asink's hook in {_named(gate.rel)}. "
        f"Run {_command(root, 'sync')} in a terminal." for gate in gates.values() if gate.change
    ]
    if hooks and (problem := approval_problem(root, hooks, files)):
        problems.append(problem)
    lines = [escaped(f"ok     hook {hook.name}: {_described(hook)}") for hook in hooks]  # shown() would write ~/ before a path in what it runs
    goes = {GATES[setting][0] for setting in gates if gates[setting].change != "removed"}
    notes = [*([LIMITS] if hooks else []), *notes, *(GATE_NOTES[tool] for tool in GATE_NOTES if tool in goes)]
    codex = gates.get(".codex/hooks.json")
    if codex and codex.place and not codex.change:
        notes += _review_note(root, codex)
    notes += _old_tools(root, gates)
    lines += [f"note   {shown(note, root)}" for note in notes] + [f"error  {shown(problem, root)}" for problem in problems]
    if hooks and not problems:
        one, count = len(hooks) == 1, len(files)
        lines.append(shown(f"ok     The {len(hooks)} hook{'' if one else 's'} and {count} file{'' if count == 1 else 's'} in {SCRIPTS}/ are the ones you approved.", root))
    return lines, not problems


def gate_notice(root: Path) -> str | None:
    """A line for you, from a global hook as a session starts, when your hooks aren't approved, or their entries are out of date."""
    try:
        hooks, files, tools, _ = _checked(root)
        gates, problems = _gates(root, hooks, tools)
        if hooks and approval_problem(root, hooks, files):
            return "asink: your hooks changed, or aren't approved, so asink blocks every shell command they'd check. Run asink approve --global in a terminal."
    except (OSError, ValueError):
        problems = [""]
    if problems:
        return "asink: something's wrong with your hooks. Run asink check --global in a terminal to see what."
    if any(gate.change for gate in gates.values()):
        return "asink: your hooks aren't in every tool as ~/.asink/agents.toml has them. Run asink sync --global in a terminal to update them."
    return None


# What switches your hooks off in the folder you're in.

CLAUDE_LOCAL, CLAUDE_SHARED, CODEX_CONFIG = ".claude/settings.local.json", ".claude/settings.json", ".codex/config.toml"


def switched_off() -> list[str]:
    """A note for each tool whose hooks in your home folder a setting of the project you're in switches off, for sync and check run by
    hand. Only for a tool with a hook of asink's there. It never says that hooks are on, and where asink can't tell, or can't read a
    file safely, it says nothing: these are a project's files, so nothing in them may stop a command."""
    notes = []
    for setting, find in ((CLAUDE_SHARED, _claude_switch), (".codex/hooks.json", _codex_switch)):
        try:
            folder, home = Path.cwd().resolve(), Path.home().resolve()
            settings = _settings(_setting_text(home, home, setting) or "{}", setting)
            if folder == home or not _has_asinks(settings):
                continue
            top = next((above for above in (folder, *folder.parents) if _has_git(above)), folder)
            if found := find(folder, top, home, settings):
                # From the project's folder, but for a file outside it, in a worktree's main checkout, or in your home folder.
                inside = top != home and found.is_relative_to(top)
                where = f"this project's {_named(found.relative_to(top).as_posix())}" if inside else _named(_from_home(found))
                notes.append(escaped(f"{TOOLS[GATES[setting][0]][0]}: {where} switches your own hooks off"))
        except (OSError, ValueError):
            continue
    return notes


def _claude_switch(folder: Path, top: Path, home: Path, settings: dict, windows: bool = os.name == "nt") -> Path | None:
    """The file that switches your hooks off in Claude Code, or None, as Claude Code 2.1.357 did. The first local file with
    disableAllHooks decides, either way: the one at the top, or in a worktree, the main checkout's, then this folder's. Then this
    folder's shared file, never one above. On Windows, by its docs, only this folder's local file counts."""
    if settings.get("disableAllHooks") is True:
        return None
    places = [(top, folder, CLAUDE_LOCAL), (top, folder, CLAUDE_SHARED)]
    if not windows:
        main = _main_checkout(top)
        places.insert(0, (main, main, CLAUDE_LOCAL))
    for root, place, rel in places:
        text = _setting_text(root, place, rel)
        try:
            value = _settings(text or "{}", rel).get("disableAllHooks")
        except ValueError:  # which Claude Code skips
            continue
        if isinstance(value, bool):
            return place / rel if value else None
    return None


def _codex_switch(folder: Path, top: Path, home: Path, settings: dict) -> Path | None:
    """The file that switches your hooks off in Codex, or None, as Codex 0.180.0 did. Your own config.toml comes first, then each
    one from the top down to this folder, where you trust that folder. The nearest to set hooks decides, or if none does, the
    nearest to set codex_hooks, its older name."""
    config = load_toml(_setting_text(home, home, CODEX_CONFIG) or "")
    if "project_root_markers" in config:  # so the top may be another folder
        return None
    trust = {os.path.normcase(place): entry.get("trust_level") for place, entry in _table(config, "projects").items() if isinstance(entry, dict)}
    level = lambda place: trust.get(os.path.normcase(place))
    found = _codex_flags(config, home / CODEX_CONFIG)
    if _codex_off(found):
        return None
    fallback = level(top) or level(_main_checkout(top))
    for place in reversed([place for place in (folder, *folder.parents) if place.is_relative_to(top)]):
        if place != home and (level(place) or fallback) == "trusted":
            found |= _codex_flags(load_toml(_setting_text(top, place, CODEX_CONFIG) or ""), place / CODEX_CONFIG)
    return _codex_off(found)


def _codex_flags(config: dict, path: Path) -> dict[str, tuple[bool, Path]]:
    """What a config.toml sets for hooks, by each name it has, and the file. An error for a value Codex wouldn't start with."""
    flags = {name: value for name, value in _table(config, "features").items() if name in ("hooks", "codex_hooks")}
    if not all(isinstance(value, bool) for value in flags.values()):
        raise ValueError("hooks must be true or false")
    return {name: (value, path) for name, value in flags.items()}


def _codex_off(found: dict[str, tuple[bool, Path]]) -> Path | None:
    on, path = found.get("hooks") or found.get("codex_hooks") or (True, None)
    return None if on else path


def _table(config: dict, name: str) -> dict:
    table = config.get(name, {})
    if not isinstance(table, dict):
        raise ValueError(f"{name} must be a table")
    return table


def _has_asinks(settings: dict) -> bool:
    """Whether a settings file in your home folder has a hook of asink's, for a sync or for your own hooks."""
    events = settings.get("hooks")
    ours = lambda command, event: _ours(command, event) or _is_gate(command, event)
    return isinstance(events, dict) and any(_asinks_hooks(entries, event, ours) for event, entries in events.items())


def _has_git(folder: Path) -> bool:
    """Whether folder has a .git, as the tools look for one: any, whoever owns it, and in your home folder too, unlike find_root."""
    _check_way(folder, ".git")
    return os.path.exists(folder / ".git")


def _main_checkout(top: Path, windows: bool = os.name == "nt") -> Path:
    """The main checkout's folder, if top is a git worktree, or else top. A project can forge the .git file that names it, so it counts
    only if git's own file there, .git/worktrees/<name>/gitdir, names this .git back. That opens the path the .git file gives, and
    _claude_switch then reads its local file. Never on Windows, where the path could be a network one, so there it's always top."""
    path = top / ".git"
    try:
        if windows or not stat.S_ISREG(os.lstat(path).st_mode):
            return top
        named = _limited(path)
        place = Path(os.path.normpath(top / named.removeprefix("gitdir:").strip()))
        if not named.startswith("gitdir:") or place.parts[-3:-1] != (".git", "worktrees"):
            return top  # such as a submodule
        back = os.path.normpath(place / _limited(place / "gitdir").strip())  # either may be a relative path
    except (OSError, ValueError):
        return top
    main = place.parents[2]
    return main if back == str(path) and not main.is_relative_to(top) else top  # a project can hold both halves of a forged one


def _setting_text(root: Path, folder: Path, rel: str) -> str | None:
    """A settings file's text, or None if it isn't there. An error if a link takes it out of root, or it's too big, or no plain file."""
    if is_home(root):  # which _inside lets links out of, so where your home folder is a git repository, a folder in it is checked on its own
        root = folder
    try:
        return _limited(_inside(root, (folder / rel).relative_to(root).as_posix()))
    except FileNotFoundError:
        return None


def _limited(path: Path) -> str:
    """The text of a plain file, or an error if it's over 1 MiB."""
    data, _ = _contents(path, MOST_SOURCE)
    if len(data) > MOST_SOURCE:
        raise ValueError(f"{path.name} is over 1 MiB")
    return data.decode("utf-8-sig")
