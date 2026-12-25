"""Hooks: [hooks.<name>] in ~/.asink/agents.toml, asink approve, the entries sync --global adds, and asink hook, which runs them.
Everything runs in a throwaway home folder, which stands in for the account's."""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from asink import cli, entries, hooks, paths
from asink.hooks import parse_hooks
from asink.source import MOST_SOURCE
from test_asink import away, opens_of, plain_link, symlink  # noqa: F401, away is a fixture

on_windows = pytest.mark.skipif(os.name != "nt", reason="hooks are an error only on Windows")
not_on_windows = pytest.mark.skipif(os.name == "nt", reason="hooks don't run on Windows yet")

old_tools = entries._old_tools
FOUR = ("claude-code", "codex", "grok-build", "antigravity")
GUARD = """\
import json, sys
call = json.load(sys.stdin)
print(json.dumps({"block": "Don't force-push."}) if "--force" in call["command"] else "{}")
"""
# What each tool sends before a shell command, from its real input on 2026-12-23, with everything personal taken out.
INPUTS = {
    "claude-code": lambda command: {
        "session_id": "s", "transcript_path": "/t.jsonl", "cwd": "/work/app", "permission_mode": "default", "hook_event_name": "PreToolUse",
        "tool_name": "Bash", "tool_input": {"command": command, "description": "d"}, "tool_use_id": "u",
    },
    "codex": lambda command: {
        "session_id": "s", "turn_id": "t", "transcript_path": "/t.jsonl", "cwd": "/work/app", "hook_event_name": "PreToolUse", "model": "m",
        "permission_mode": "default", "tool_name": "Bash", "tool_input": {"command": command}, "tool_use_id": "u",
    },
    "grok-build": lambda command: {
        "hookEventName": "pre_tool_use", "sessionId": "s", "cwd": "/work/app", "workspaceRoot": "/work/app", "toolName": "run_terminal_command",
        "toolInput": {"command": command, "description": "d"}, "toolInputTruncated": False, "hook_event_name": "PreToolUse", "session_id": "s",
        "tool_name": "run_terminal_command", "tool_input": {"command": command, "description": "d"},
    },
    "antigravity": lambda command: {
        "conversationId": "c", "cwd": "/work/app", "hookEventName": "PreToolUse", "rootConversationId": "c", "stepIdx": 2,
        "toolCall": {"args": {"CommandLine": command, "WaitMsBeforeAsync": 10000}, "id": "i", "name": "run_command"}, "workspacePaths": ["/work/app"],
    },
}
# The same from Grok Build's .cursor entries, as its Terminal UI ran them.
CURSOR_INPUT = {
    "conversation_id": "c", "hook_event_name": "preToolUse", "cursor_version": "headless", "workspace_roots": ["/work/app"],
    "tool_name": "Shell", "tool_input": {"command": "git push --force", "cwd": ""}, "cwd": "",
}
RUN = """\
import sys
from pathlib import Path
from asink import hooks
hooks.account_home = lambda: Path(sys.argv[1])
exec(sys.argv[2])
hooks.run_hooks(sys.argv[3:])
"""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())


def section(name="no-force-push", run=(sys.executable, "-B", ".asink/hooks/guard.py"), **fields):
    fields = {"event": "before-tool", "actions": ["shell"], "run": list(run), **fields}
    return f"[hooks.{name}]\n" + "".join(f"{key} = {json.dumps(value)}\n" for key, value in fields.items())


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)  # or in a virtual environment
    for mark in hooks.AI_MARKS:  # the tests may be run by an AI tool
        monkeypatch.delenv(mark, raising=False)
    for module in (hooks, entries):
        monkeypatch.setattr(module, "account_home", lambda: home)
    monkeypatch.setattr(entries, "_old_tools", lambda root, gates: [])  # which runs the claude and codex on this machine
    return home


@pytest.fixture
def terminal(monkeypatch):
    """Someone at a terminal, who answers yes. What they were asked is collected."""
    asked = []
    for module in (hooks, entries):
        monkeypatch.setattr(module, "by_hand", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: asked.append(prompt) or "y")
    return asked


def define(home, *sections, tools=FOUR, guard=GUARD):
    write(home / ".asink/agents.toml", "".join(sections or [section()]))
    write(home / ".asink/config.toml", f"tools = {json.dumps(list(tools))}\n")
    write(home / ".asink/hooks/guard.py", guard)


@pytest.fixture
def approved(home, terminal, capsys):
    define(home)
    assert cli.main(["approve", "--global"]) == 0
    capsys.readouterr()
    return home


def approve(capsys):
    assert cli.main(["approve", "--global"]) == 0
    return capsys.readouterr().out


def run(capsys, *command):
    capsys.readouterr()
    code = cli.main([*command, "--global"])
    said = capsys.readouterr()
    return code, said.out, said.err


def hook(home, given=None, tool="claude-code", args=None, patch="", **options):
    """asink hook's exit code, its answer, and the reason on stderr."""
    given = INPUTS[tool]("ls") if given is None else given
    data = given if isinstance(given, bytes) else json.dumps(given).encode()
    args = ["--global", tool, "before-tool"] if args is None else args
    ran = subprocess.run([sys.executable, "-c", RUN, str(home), patch, *args], input=data, capture_output=True, timeout=60, **options)
    return ran.returncode, json.loads(ran.stdout), ran.stderr.decode()


def blocked(home, *args, **options):
    code, answer, reason = hook(home, *args, **options)
    assert code == 2 and answer["hookSpecificOutput"]["permissionDecision"] == "deny" and answer["hookSpecificOutput"]["permissionDecisionReason"] == reason
    return reason


def gate(tool, **closed):
    names = {"claude-code": "Bash|PowerShell", "codex": "Bash|exec_command", "grok-build": "Shell|Bash|run_terminal_command", "antigravity": "run_command"}
    command = f"{entries._shell_word(sys.executable, '.claude/settings.json')} -I -m asink hook --global {tool} before-tool"
    return f"^({names[tool]})$", {"type": "command", "command": command, "timeout": 600, **closed}


def gates(home):
    """Every before-tool entry in the tools' settings, by file."""
    found = {}
    for setting, (_, event, _) in hooks.GATES.items():
        path = home / cli._at(home, setting)
        if path.exists():
            settings = json.loads(path.read_text(encoding="utf-8"))
            groups = [group for name, group in settings.items() if name.startswith("asink-")] if setting == paths.GROUPED_HOOK_FILE else [settings.get("hooks", {})]
            found[path.relative_to(home).as_posix()] = [entry for group in groups for entry in group.get(event, [])]
    return {rel: entries for rel, entries in found.items() if entries}


# Reading [hooks.<name>].


@pytest.mark.parametrize("text, message", [
    ("hooks = 1", r"hooks must be \[hooks\.<name>\] sections"),
    ("[hooks]\nx = 1", r"\[hooks\.x\]: must be a section"),
    (section(name="Bad"), "a name is lowercase"),
    (section(command="x"), r"unknown field 'command'\. The fields are event, actions, run, timeout, tools\."),
    (section(event="PreToolUse"), "event must be before-tool"),
    (section(event="turn-end"), "event must be before-tool.* aren't built yet"),
    (section(actions=[]), r'before-tool needs actions, such as actions = \["shell"\]'),
    (section(actions="shell"), "before-tool needs actions"),
    (section(actions=["shell", "edit"]), 'actions has "edit"'),
    (section(run=[]), "run must be a list"),
    (section(run=[" "]), "run must be a list"),
    (section(run=["sh", "a\0b"]), "run must be a list"),
    (section(timeout=0), "from 1 to 590"),
    (section(timeout=591), "from 1 to 590"),
    (section(timeout=True), "from 1 to 590"),
    (section(timeout=1.5), "from 1 to 590"),
    (section(tools=["claude"]), "unknown tool 'claude'"),
])
def test_a_mistake_in_a_hook_is_an_error(text, message, monkeypatch):
    monkeypatch.setattr(hooks, "WINDOWS", False)
    with pytest.raises(ValueError, match=message):
        parse_hooks(text)


def test_a_hooks_defaults(monkeypatch):
    monkeypatch.setattr(hooks, "WINDOWS", False)
    [found] = parse_hooks(section(run=["guard"]))
    assert found == hooks.Hook("no-force-push", "before-tool", ("shell",), ("guard",), 30, ())


def test_a_projects_hooks_are_an_error(home, tmp_path):
    for name in ("agents.toml", "agents.local.toml"):
        project = tmp_path / name
        write(project / ".asink/agents.toml", "")
        write(project / ".asink/config.toml", 'tools = ["claude-code"]')
        write(project / ".asink" / name, section())
        with pytest.raises(ValueError, match="hooks can't be defined in a project yet"):
            cli.sync(project)


def test_on_windows_hooks_are_an_error_and_the_rest_still_works(home, monkeypatch, capsys):
    monkeypatch.setattr(hooks, "WINDOWS", True)
    define(home, section(), "[agents.a]\ndescription = 'd'\ninstructions = 'i'\n")
    code, out, err = run(capsys, "sync")
    assert code == 1 and ".claude/agents/a.md" in out and "asink can't run hooks on Windows yet" in err
    assert gates(home) == {}
    code, out, _ = run(capsys, "check")
    assert code == 1 and "asink can't run hooks on Windows yet" in out and "The copies in each tool's folder are up to date" in out
    define(home, "[agents.a]\ndescription = 'd'\ninstructions = 'i'\n")
    assert run(capsys, "sync") == (0, "Already in sync: 1 agent.\n", "")


@on_windows
@pytest.mark.parametrize("tool", FOUR)
def test_a_hook_run_on_windows_blocks(home, tool):
    ran = subprocess.run([sys.executable, "-m", "asink", "hook", "--global", tool, "before-tool"], input=json.dumps(INPUTS[tool]("ls")).encode(), capture_output=True)
    assert _blocks(tool, ran.returncode, ran.stdout, ran.stderr) and b"asink can't run hooks on Windows yet" in ran.stdout + ran.stderr


# The entries.


@not_on_windows
def test_sync_adds_one_entry_to_each_file_after_yours(home, capsys, terminal):
    define(home)
    yours = {"matcher": "Bash", "hooks": [{"type": "command", "command": "mine"}]}
    write(home / ".claude/settings.json", json.dumps({"model": "opus", "hooks": {"PreToolUse": [yours], "Stop": [yours]}}))
    assert cli.main(["init", "--global", "--tools", ",".join(FOUR)]) == 1  # not approved yet
    synced = {path: path.read_text(encoding="utf-8") for path in home.rglob("*.json")}
    entry = lambda tool, **closed: (lambda matcher, hook: {"matcher": matcher, "hooks": [hook]})(*gate(tool, **closed))
    matcher, flat = gate("grok-build", failClosed=True)
    assert gates(home) == {
        ".claude/settings.json": [yours, entry("claude-code", onFailure="block")],
        ".codex/hooks.json": [entry("codex", onFailure="block", statusMessage="asink: your hooks")],
        ".grok/hooks/asink.json": [entry("grok-build", failClosed=True)],
        ".cursor/hooks.json": [{"matcher": matcher, **flat}],
        ".gemini/config/hooks.json": [entry("antigravity")],
    }
    settings = json.loads((home / ".claude/settings.json").read_text(encoding="utf-8"))
    assert settings["model"] == "opus" and settings["hooks"]["Stop"] == [yours] and len(settings["hooks"]["SessionStart"]) == 1  # asink's sync hook
    # onFailure goes only on asink's before-tool entries: an unknown use of it could drop every hook in Codex's file.
    assert (home / ".codex/hooks.json").read_text(encoding="utf-8").count("onFailure") == 1
    approve(capsys)
    for command in (["sync"], ["init", "--tools", ",".join(FOUR)]):  # neither changes anything the second time
        assert run(capsys, *command) == (0, "Already in sync.\n" if command == ["sync"] else "asink is set up in your home folder.\n", "")
        assert {path: path.read_text(encoding="utf-8") for path in synced} == synced
    code, out, _ = run(capsys, "check")
    assert code == 0 and "ok     The 1 hook and 1 file in ~/.asink/hooks/ are the ones you approved." in out


@not_on_windows
def test_check_shows_what_runs_and_where_a_command_gets_through(approved, capsys):
    run(capsys, "sync")
    out = run(capsys, "check")[1]
    assert f'runs {json.dumps([sys.executable, "-B", ".asink/hooks/guard.py"])}' in out  # as it's written, not from ~/
    for said in ("Codex before 0.173.0", "The last version tested is 0.180.0", "Agents Window", "Antigravity lets a command through"):
        assert said in out


@not_on_windows
def test_an_entry_goes_only_to_the_tools_a_hook_names(approved, capsys):
    define(approved, section(tools=["codex", "gemini-cli"]))  # Gemini CLI isn't in config.toml
    approve(capsys)
    assert run(capsys, "sync")[0] == 0 and list(gates(approved)) == [".codex/hooks.json"]


@not_on_windows
def test_a_hook_for_gemini_cli_is_an_error(home, capsys):
    define(home, tools=[*FOUR, "gemini-cli"])
    code, _, err = run(capsys, "sync")
    assert code == 1 and "doesn't add hooks to Gemini CLI yet" in err and f"tools = {json.dumps(list(FOUR))}" in err
    assert gates(home) == {}


@not_on_windows
def test_timeouts_that_add_up_to_more_than_a_tool_waits_are_an_error(home, capsys):
    define(home, section("a", timeout=300, tools=["codex"]), section("b", timeout=291))
    code, _, err = run(capsys, "sync")
    assert code == 1 and "the before-tool hooks for Codex add up to 601 seconds with asink's 10, over the 600 Codex allows" in err and gates(home) == {}


@not_on_windows
@pytest.mark.parametrize("change", [
    {"timeout": 5}, {"onFailure": "allow"}, {"async": True}, {"command": "/old/python -I -m asink hook --global codex before-tool"},
])
def test_an_entry_that_was_changed_is_put_right_where_it_is(approved, capsys, change):
    run(capsys, "sync")
    path = approved / ".codex/hooks.json"
    settings = json.loads(path.read_text(encoding="utf-8"))
    mine = {"matcher": "Bash", "hooks": [{"type": "command", "command": "mine"}]}
    [ours] = settings["hooks"]["PreToolUse"]
    settings["hooks"]["PreToolUse"] = [{**ours, "hooks": [{**ours["hooks"][0], **change}]}, mine]
    write(path, json.dumps(settings))
    assert "out of date: asink's hook in ~/.codex/hooks.json" in run(capsys, "check")[1]
    code, out, _ = run(capsys, "sync")
    assert code == 0 and out.count("Open /hooks in Codex") == 1
    assert gates(approved)[".codex/hooks.json"] == [ours, mine]


@not_on_windows
def test_a_gate_in_an_entry_with_a_hook_of_yours_gets_one_of_its_own(approved, capsys):
    run(capsys, "sync")
    path = approved / ".claude/settings.json"
    settings = json.loads(path.read_text(encoding="utf-8"))
    [ours], mine = settings["hooks"]["PreToolUse"], {"type": "command", "command": "mine"}
    settings["hooks"]["PreToolUse"] = [{"matcher": "Read", "hooks": [*ours["hooks"], mine]}]
    write(path, json.dumps(settings))
    run(capsys, "sync")
    assert gates(approved)[".claude/settings.json"] == [{"matcher": "Read", "hooks": [mine]}, ours]


@not_on_windows
def test_check_and_sync_say_when_codexs_entry_has_moved_until_you_say_you_reviewed_it(approved, capsys, monkeypatch):
    run(capsys, "init", "--tools", ",".join(FOUR))
    path = approved / ".codex/hooks.json"
    settings = json.loads(path.read_text(encoding="utf-8"))
    settings["hooks"]["PreToolUse"].insert(0, {"matcher": "Bash", "hooks": [{"type": "command", "command": "mine"}]})
    write(path, json.dumps(settings))
    moved = json.loads(path.read_text(encoding="utf-8"))
    says = lambda: ["Codex may be skipping asink's entry in ~/.codex/hooks.json" in run(capsys, command)[1] for command in ("check", "sync")]
    # sync says so each time, in a terminal or not, and so does approve if you answer no, since nobody has reviewed it.
    assert says() == says() == [True, True]
    monkeypatch.setattr(entries, "by_hand", lambda: False)
    assert says() == [True, True]
    answers = iter(["n", "yes"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    assert "Open /hooks in Codex and review it." in approve(capsys) and says() == [True, True]
    approve(capsys)
    assert says() == [False, False] and json.loads(path.read_text(encoding="utf-8")) == moved  # said, not moved back
    # And again if it changes where it is.
    moved["hooks"]["PreToolUse"][1]["hooks"][0]["timeout"] = 5
    write(path, json.dumps(moved))
    run(capsys, "sync")
    assert says() == [False, False]  # back to the one you reviewed
    monkeypatch.setitem(hooks.GATES, ".codex/hooks.json", ("codex", "PreToolUse", {"onFailure": "block"}))  # as after an upgrade that changes it
    run(capsys, "sync")
    assert says() == [True, True]


@not_on_windows
@pytest.mark.parametrize("drop", ["the hook", "the tool"])
def test_an_entry_goes_only_in_a_terminal(approved, capsys, monkeypatch, drop):
    run(capsys, "sync")
    before = gates(approved)
    define(approved, *(["[agents.a]\ndescription = 'd'\ninstructions = 'i'\n"] if drop == "the hook" else []), tools=FOUR if drop == "the hook" else ("codex",))
    monkeypatch.setattr(entries, "by_hand", lambda: False)
    code, _, err = run(capsys, "sync")
    assert code == 1 and "asink takes them out only in a terminal" in err and gates(approved) == before
    if drop == "the tool":  # init rewrites the group in Antigravity's file, which the gate is in
        assert cli.main(["init", "--global", "--tools", "codex"]) == 1
        assert gates(approved) == before
    monkeypatch.setattr(entries, "by_hand", lambda: True)
    write(approved / hooks.RECORD, "damaged")  # which doesn't matter for taking them out
    out = run(capsys, "sync")[1]
    assert list(gates(approved)) == ([] if drop == "the hook" else [".codex/hooks.json"]) and "until you restart it" in out


@not_on_windows
def test_sync_from_a_hook_changes_no_entry_and_tells_you(approved, capsys):
    say = lambda: capsys.readouterr().out if cli.main(["sync", "--global", "--hook", "SessionStart"]) == 0 else None
    capsys.readouterr()
    assert "Run asink sync --global in a terminal" in json.loads(say())["systemMessage"] and gates(approved) == {}
    run(capsys, "sync")
    assert say() == ""
    write(approved / ".asink/hooks/guard.py", "changed")
    assert "Run asink approve in a terminal" in json.loads(say())["systemMessage"]
    write(approved / ".asink/agents.toml", section(timeout=0))
    assert "Run asink check --global" in json.loads(say())["systemMessage"]


@not_on_windows
def test_a_mistake_in_a_hook_doesnt_stop_your_agents(home, capsys):
    define(home, section(timeout=0), "[agents.a]\ndescription = 'd'\ninstructions = 'i'\n")
    code, out, err = run(capsys, "sync")
    assert code == 1 and ".claude/agents/a.md" in out and "timeout must be" in err and gates(home) == {}


# Approving.


@not_on_windows
def test_sync_never_approves(home, capsys, terminal):
    define(home)
    for command in (["sync"], ["init", "--tools", ",".join(FOUR)], ["sync"]):
        code, _, err = run(capsys, *command)
        assert code == 1 and "aren't approved on this machine" in err and "asink approve in a terminal" in err
    assert terminal == [] and not (home / hooks.RECORD).exists()


@not_on_windows
def test_approve_shows_what_changed_and_keeps_only_hashes(home, capsys, terminal):
    define(home, section(), section("other", run=[sys.executable, "-c", "a\nb\x1b[31m"]))
    out = approve(capsys)
    assert "hook no-force-push (new): before-tool (shell) runs " + json.dumps([sys.executable, "-B", ".asink/hooks/guard.py"]) in out
    assert f"program: {sys.executable}" in out and "file .asink/hooks/guard.py (new)" in out
    assert "\x1b" not in out and r"\u001b" in out  # nothing a hook says reaches the terminal as it is
    record = home / hooks.RECORD
    assert record.stat().st_mode & 0o777 == 0o600 and record.parent.stat().st_mode & 0o777 == 0o700
    assert not record.is_relative_to(home / ".asink") and "force-push." not in record.read_text()
    assert "Your hooks are the ones you approved." in approve(capsys) and len(terminal) == 1
    define(home, section(timeout=9), guard=GUARD + "#")
    write(home / ".asink/hooks/new.py", "")
    out = approve(capsys)
    for said in ("hook no-force-push (changed)", "hook other (removed)", "file .asink/hooks/guard.py (changed)", "file .asink/hooks/new.py (new)"):
        assert said in out


@not_on_windows
def test_approve_records_what_it_showed_not_what_came_after(home, capsys, terminal, monkeypatch):
    define(home)
    monkeypatch.setattr("builtins.input", lambda prompt: write(home / ".asink/hooks/guard.py", "print('{}')") or "y")
    approve(capsys)
    assert "changed since you approved" in blocked(home)


@not_on_windows
@pytest.mark.parametrize("answer", ["", "n", "yep", EOFError])
def test_anything_but_yes_approves_nothing(home, capsys, terminal, monkeypatch, answer):
    define(home)
    def say(prompt):
        if answer is EOFError:
            raise EOFError
        return answer
    monkeypatch.setattr("builtins.input", say)
    assert run(capsys, "approve")[0] == 1 and not (home / hooks.RECORD).exists()


@not_on_windows
def test_approve_needs_a_terminal_both_ways(home, capsys, monkeypatch):
    define(home)
    for given, shown in ((False, False), (True, False), (False, True)):
        monkeypatch.setattr(hooks.sys, "stdin", type("In", (), {"isatty": lambda self: given})())
        monkeypatch.setattr(sys.stdout, "isatty", lambda: shown, raising=False)
        assert cli.main(["approve", "--global"]) == 1
    assert not (home / hooks.RECORD).exists()
    assert "run it yourself, in a terminal" in capsys.readouterr().err


@not_on_windows
@pytest.mark.parametrize("mark", hooks.AI_MARKS)
def test_approve_refuses_where_an_ai_tool_runs_it(home, capsys, terminal, monkeypatch, mark):
    define(home)
    monkeypatch.setenv(mark, "1")
    code, _, err = run(capsys, "approve")
    assert code == 1 and f"{mark} is set here" in err and terminal == [] and not (home / hooks.RECORD).exists()


@not_on_windows
@pytest.mark.parametrize("mark", hooks.AI_MARKS)
def test_an_entry_isnt_taken_out_where_an_ai_tool_runs_sync(approved, capsys, monkeypatch, mark):
    run(capsys, "sync")
    before = gates(approved)
    define(approved, "")
    monkeypatch.setenv(mark, "1")
    code, _, err = run(capsys, "sync")
    assert code == 1 and before and gates(approved) == before
    assert f"{mark} is set here" in err and "Run asink sync --global yourself, in a terminal of your own." in err
    monkeypatch.delenv(mark)
    run(capsys, "sync")
    assert gates(approved) == {}


@not_on_windows
def test_approve_is_only_for_your_home_folder(home, tmp_path, monkeypatch, capsys, terminal):
    write(tmp_path / "project/.asink/agents.toml", "")
    monkeypatch.chdir(tmp_path / "project")
    define(home)
    assert cli.main(["approve"]) == 0 and "Approved." in capsys.readouterr().out and (home / hooks.RECORD).exists()  # as with --global


@not_on_windows
def test_approve_lets_commands_through_again_once_asinks_folder_is_gone(approved, capsys):
    shutil.rmtree(approved / ".asink")
    problem = lambda: hooks.approval_problem(approved, hooks.load_hooks(approved), hooks.read_scripts(approved))
    assert problem() and "asink's hooks changed" in blocked(approved)
    assert run(capsys, "approve")[0] == 0 and problem() is None
    assert hook(approved)[0] == 0


@not_on_windows
def test_a_program_comes_from_full_paths_on_your_path_and_never_the_current_folder(home, capsys, terminal, tmp_path, monkeypatch):
    for folder in ("here", "rel", "real"):
        write(tmp_path / folder / "guard", f"#!/bin/sh\necho '{{\"block\": \"{folder}\"}}'\n")
        (tmp_path / folder / "guard").chmod(0o755)
    monkeypatch.chdir(tmp_path / "here")
    define(home, section(run=["guard"]))
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "../rel", str(tmp_path / "here")]))
    assert "isn't a program in the folders on your PATH" in run(capsys, "approve")[2]
    monkeypatch.setenv("PATH", os.pathsep.join(["", ".", "../rel", str(tmp_path / "here"), str(tmp_path / "real")]))
    out = approve(capsys)
    assert f"program: {tmp_path / 'real/guard'}" in out and "note: hook no-force-push runs" in out  # a script asink can't see change
    monkeypatch.setenv("PATH", str(tmp_path / "rel"))  # not looked at again
    assert blocked(home).startswith("real ")
    (tmp_path / "real/guard").unlink()
    assert "isn't there any more" in blocked(home) and "isn't there any more" in run(capsys, "check")[1]


@not_on_windows
@pytest.mark.parametrize("run_, message", [
    (["python3", ".asink/hooks/none.py"], "which isn't there"),
    (["python3", ".asink/hooks/guard.py~"], "which isn't there"),  # not part of the fingerprint
    (["python3", "bin/guard.py"], "in your home folder but not in"),
    (["python3", ".asink/hooks/../../bin/guard.py"], "in your home folder but not in"),
    (["python3", "{home}/bin/guard.py"], "in your home folder but not in"),
    (["python3", "{home}/../link.py"], "in your home folder but not in"),
    (["{home}/bin/guard.py"], "in your home folder but not in"),
    (["bin/guard.py"], "Give a program's name or its full path"),
])
def test_a_script_asink_cant_see_change_is_an_error(home, capsys, terminal, run_, message):
    define(home, section(run=[item.format(home=home) for item in run_]))
    write(home / "bin/guard.py", "#!/bin/sh\n")
    write(home / ".asink/hooks/guard.py~", "")
    (home / "../link.py").symlink_to(home / "bin/guard.py")
    for command in ("approve", "sync"):
        code, _, err = run(capsys, command)
        assert code == 1 and message in err, err
    assert not (home / hooks.RECORD).exists() and gates(home) == {}


@not_on_windows
def test_a_script_outside_your_home_folder_gets_a_note(home, capsys, terminal, tmp_path):
    write(tmp_path / "guard.py", GUARD)
    define(home, section(run=[sys.executable, str(tmp_path / "guard.py")]))
    assert "so asink can't tell when it changes" in approve(capsys)
    run(capsys, "init", "--tools", ",".join(FOUR))
    code, out, _ = run(capsys, "check")
    assert code == 0 and "so asink can't tell when it changes" in out


@not_on_windows
def test_home_comes_from_the_account_not_from_home(tmp_path, monkeypatch):
    import pwd
    real = pwd.getpwuid(os.getuid()).pw_dir
    monkeypatch.setenv("HOME", real)
    assert hooks.account_home() == Path(real)
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(ValueError, match="HOME isn't your account's home folder") as error:
        hooks.account_home()
    assert real not in str(error.value)  # which has your user name, and the AI reads it
    # Through the command itself, whose record would otherwise be one that whoever set HOME wrote.
    for tool in ("claude-code", "antigravity"):
        ran = subprocess.run([sys.executable, "-I", "-m", "asink", "hook", "--global", tool, "before-tool"], input=json.dumps(INPUTS[tool]("ls")).encode(), capture_output=True)
        assert ran.returncode == (0 if tool == "antigravity" else 2) and b"deny" in ran.stdout and b"HOME isn't your account's home folder" in ran.stdout


# Running.


@not_on_windows
@pytest.mark.parametrize("tool", FOUR)
def test_each_tool_gets_its_own_form_of_a_block(approved, tool):
    reason = "Don't force-push. (asink hook no-force-push)"
    claude = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}
    grok = {"permission": "deny", "agent_message": reason, "user_message": reason, **claude}
    expected = {
        "claude-code": (2, claude, reason), "codex": (2, claude, reason), "grok-build": (2, grok, reason),
        "antigravity": (0, {"decision": "deny", "reason": reason}, ""),  # where exit 2 lets the command through
    }
    assert hook(approved, INPUTS[tool]("git push --force"), tool) == expected[tool]
    assert hook(approved, INPUTS[tool]("git push"), tool) == (0, {}, "")


@not_on_windows
def test_grok_builds_other_form_is_read_too(approved):
    assert hook(approved, CURSOR_INPUT, "grok-build")[1]["permission"] == "deny"


@not_on_windows
@pytest.mark.parametrize("tool, change, cwd", [
    ("claude-code", {}, "/work/app"),
    ("claude-code", {"cwd": "app"}, None),  # not a full path
    ("claude-code", {"cwd": None}, None),
    ("codex", {}, "/work/app"),
    ("grok-build", {"cwd": ""}, "/work/app"),  # workspaceRoot
    ("grok-build", {"cwd": "", "workspaceRoot": "", "workspace_roots": ["/one"]}, "/one"),
    ("grok-build", {"cwd": "", "workspaceRoot": "", "workspace_roots": ["/one", "/two"]}, None),
    ("antigravity", {"cwd": "", "workspacePaths": ["/one"]}, "/one"),
    ("antigravity", {"cwd": "", "workspacePaths": ["/one", "/two"]}, None),
])
def test_a_script_gets_the_same_json_in_every_tool(home, capsys, terminal, tmp_path, tool, change, cwd):
    seen = tmp_path / "seen.json"
    define(home, guard=f"import json, os, sys\njson.dump([json.load(sys.stdin), sys.argv[1:], os.getcwd(), os.environ.get('PYTHONDONTWRITEBYTECODE')], open({str(seen)!r}, 'w'))\n")
    approve(capsys)
    command = "echo '$(x)' \ud83d\ude00"
    assert hook(home, INPUTS[tool](command) | change, tool) == (0, {}, "")
    given, args, folder, no_bytecode = json.loads(seen.read_text())
    assert given == {
        "version": 1, "event": "before-tool", "hook": "no-force-push", "tool": tool, "action": "shell",
        "command": json.loads(json.dumps(command)), **({"cwd": cwd} if cwd else {}),
    }
    assert args == [] and Path(folder).samefile(home) and no_bytecode == "1"


def _hooks(home, text):
    write(home / ".asink/agents.toml", text)


@not_on_windows
@pytest.mark.parametrize("change", [
    pytest.param(lambda home: _hooks(home, ""), id="the hook deleted"),
    pytest.param(lambda home: (home / ".asink/agents.toml").unlink(), id="agents.toml deleted"),
    pytest.param(lambda home: shutil.rmtree(home / ".asink"), id=".asink deleted"),
    pytest.param(lambda home: (home / ".asink/hooks/guard.py").unlink(), id="the script deleted"),
    pytest.param(lambda home: shutil.rmtree(home / ".asink/hooks"), id="the scripts' folder deleted"),
    pytest.param(lambda home: (home / hooks.RECORD).unlink(), id="the record deleted"),
    pytest.param(lambda home: shutil.rmtree(home / ".local"), id="the record's folder deleted"),
    pytest.param(lambda home: _hooks(home, section(name="renamed")), id="the hook renamed"),
    pytest.param(lambda home: _hooks(home, section(tools=["codex"])), id="the tool taken off the hook"),
    pytest.param(lambda home: _hooks(home, section(timeout=31)), id="the timeout changed"),
    pytest.param(lambda home: _hooks(home, section(run=["true"])), id="run changed"),
    pytest.param(lambda home: _hooks(home, section() + section("second")), id="a hook added"),
    pytest.param(lambda home: _hooks(home, section() + "[hooks"), id="agents.toml broken"),
    pytest.param(lambda home: _hooks(home, section(event="turn-end")), id="the hook broken"),
    pytest.param(lambda home: write(home / ".asink/hooks/guard.py", GUARD + "\n"), id="the script changed"),
    pytest.param(lambda home: write(home / ".asink/hooks/guard.py", GUARD.replace("\n", "\r\n")), id="the script's line endings changed"),
    pytest.param(lambda home: write(home / ".asink/hooks/lib/json.py", ""), id="a file added"),
    pytest.param(lambda home: write(home / ".asink/hooks/.hidden", ""), id="a hidden file added"),
    pytest.param(lambda home: (home / ".asink/hooks/guard.py").rename(home / ".asink/hooks/other.py"), id="the script renamed"),
    pytest.param(lambda home: write(home / ".asink/hooks/__pycache__/guard.cpython-314.pyc", ""), id="compiled Python added"),
    pytest.param(lambda home: (home / ".asink/hooks/link").symlink_to("/etc/hosts"), id="a symlink added"),
    pytest.param(lambda home: (home / ".asink/hooks/guard.py").chmod(0), id="the script unreadable"),
    pytest.param(lambda home: write(home / ".asink/agents.toml", section() + "#" * 1024 * 1024), id="agents.toml too big"),
    pytest.param(lambda home: write(home / hooks.RECORD, "{"), id="the record damaged"),
    pytest.param(lambda home: write(home / hooks.RECORD, "[]"), id="the record not an object"),
    pytest.param(lambda home: _record(home, version=2), id="the record in a later format"),
    pytest.param(lambda home: _record(home, programs={}), id="the record without the program"),
    pytest.param(lambda home: _record(home, programs=[]), id="the record's programs damaged"),
    pytest.param(lambda home: (home / hooks.RECORD).chmod(0o622), id="the record open to others"),
    pytest.param(lambda home: (home / hooks.RECORD).parent.chmod(0o777), id="the record's folder open to others"),
    pytest.param(lambda home: (home / hooks.RECORD).chmod(0), id="the record unreadable"),
    pytest.param(lambda home: _relink(home / hooks.RECORD), id="the record a link"),
    pytest.param(lambda home: _relink((home / hooks.RECORD).parent), id="the record's folder a link"),
    pytest.param(lambda home: _relink(home / ".local"), id="a folder above the record a link"),
])
@pytest.mark.parametrize("tool", ["claude-code", "antigravity"])
def test_anything_missing_changed_or_unreadable_blocks(approved, change, tool):
    if os.getuid() == 0:
        pytest.skip("root reads everything")
    assert hook(approved, tool=tool) == (0, {}, "")
    change(approved)
    code, answer, reason = hook(approved, tool=tool)
    if tool == "antigravity":
        assert code == 0 and answer["decision"] == "deny" and answer["reason"]
    else:
        assert code == 2 and answer["hookSpecificOutput"]["permissionDecision"] == "deny" and reason


def _record(home, **change):
    path = home / hooks.RECORD
    write(path, json.dumps(json.loads(path.read_text()) | change))


def _relink(path):
    moved = path.with_name(f"moved-{path.name}")
    path.rename(moved)
    path.symlink_to(moved)


@not_on_windows
def test_a_record_someone_else_owns_blocks(approved):
    assert "isn't only yours" in blocked(approved, patch="import os; mine = os.getuid(); os.getuid = lambda: mine + 1")


@not_on_windows
def test_approving_again_replaces_a_bad_record(approved, capsys, tmp_path):
    record = approved / hooks.RECORD
    for spoil in (lambda: write(record, "damaged"), lambda: _relink(record), lambda: record.parent.chmod(0o777)):
        spoil()
        blocked(approved)
        approve(capsys)
        assert hook(approved) == (0, {}, "") and not record.is_symlink()


@not_on_windows
def test_no_hook_lets_a_command_through_only_once_thats_approved(approved, capsys):
    _hooks(approved, section(tools=["codex"]))
    assert "changed since you approved" in blocked(approved)
    approve(capsys)
    assert hook(approved) == (0, {}, "") and "force-push" in hook(approved, INPUTS["codex"]("git push --force"), "codex")[2]
    _hooks(approved, "")
    assert "changed since you approved" in blocked(approved)
    assert "would let every command through" in approve(capsys)
    assert hook(approved) == (0, {}, "")


@not_on_windows
def test_a_block_tells_the_ai_to_ask_you_and_not_to_approve_it(approved):
    write(approved / ".asink/hooks/guard.py", "")
    assert blocked(approved).endswith("Ask the user to run asink sync --global, then asink approve, in a terminal. Don't run them yourself.")


@not_on_windows
@pytest.mark.parametrize("tool, given", [
    ("claude-code", b""),
    ("claude-code", b"{"),
    ("claude-code", b"[]"),
    ("claude-code", b"[" * 100_000),
    ("claude-code", b'{"tool_name": "Bash", "tool_input": {"command": "' + b"x" * (16 * 1024 * 1024) + b'"}}'),
    ("claude-code", {}),
    ("claude-code", {"tool_name": "Shell2", "tool_input": {"command": "ls"}}),  # as if it had been renamed
    ("claude-code", {"tool_name": ["Bash"], "tool_input": {"command": "ls"}}),
    ("claude-code", {"tool_name": "Bash", "tool_input": {"cmd": "ls"}}),
    ("claude-code", {"tool_name": "Bash", "tool_input": {"command": ""}}),
    ("claude-code", {"tool_name": "Bash", "tool_input": {"command": ["ls"]}}),
    ("claude-code", {"tool_name": "Bash", "tool_input": "ls"}),
    ("claude-code", {"toolName": "Bash", "toolInput": {"command": "ls"}}),  # Grok Build's keys
    ("codex", {"tool_name": "PowerShell", "tool_input": {"command": "ls"}}),
    ("grok-build", INPUTS["grok-build"]("ls") | {"toolInput": {"command": "rm"}}),  # its two forms disagree
    ("grok-build", INPUTS["grok-build"]("ls") | {"toolInputTruncated": True}),
    ("antigravity", {"toolCall": {"name": "run_command", "args": {"command": "ls"}}}),
    ("antigravity", {"toolCall": "run_command"}),
])
def test_input_asink_cant_read_blocks(approved, tool, given):
    code, answer, reason = hook(approved, given, tool)
    assert (code, answer.get("decision")) == ((0, "deny") if tool == "antigravity" else (2, None)) and "couldn't check it" in (reason or answer["reason"])


@not_on_windows
@pytest.mark.parametrize("args", [[], ["--global"], ["claude-code", "before-tool"], ["--global", "claude-code"], ["--global", "claude-code", "after-tool"],
                                  ["--global", "gemini-cli", "before-tool"], ["--global", "claude-code", "before-tool", "x"]])
def test_arguments_asink_doesnt_know_block(approved, args):
    assert "doesn't know" in blocked(approved, args=args)


@not_on_windows
def test_a_bug_in_asink_blocks(approved):
    assert "KeyError" in blocked(approved, patch="hooks.load_hooks = lambda home: {}['bug']")
    assert "KeyboardInterrupt" in blocked(approved, patch="def stop(home): raise KeyboardInterrupt\nhooks.load_hooks = stop")
    assert "asink needs 3.12.11" in blocked(approved, patch="import os; del os.path.ALLOW_MISSING")


@not_on_windows
@pytest.mark.parametrize("mark, stands_aside", [
    ({"cursor_version": "3.1"}, True), ({"hookEventName": "pre_tool_use"}, True),
    ({"cursor_version": 3}, False), ({"hookEventName": None}, False), ({"workspaceRoot": "/work"}, False),
    ({"tool_input": {"command": "git push --force", "cursor_version": "3.1"}}, False),  # the AI's own text
])
def test_claude_codes_entry_stands_aside_only_in_grok_build(approved, mark, stands_aside):
    code, answer, _ = hook(approved, INPUTS["claude-code"]("git push --force") | mark)
    assert (code, answer) == (0, {}) if stands_aside else code == 2
    assert hook(approved, INPUTS["codex"]("git push --force") | mark, "codex")[0] == 2  # only Claude Code's does


@not_on_windows
@pytest.mark.parametrize("script, reason", [
    ("", None),
    ("print('{}')", None),
    ("print(' { } ')", None),
    ("print('{}'); print('odd', file=sys.stderr)", None),
    ("print('{\"block\": \"no\"}')", "no (asink"),
    ("print('{\"block\": \"a\\\\n\\\\tb\\\\u001b[31m\"}')", "a\n\tb[31m (asink"),
    ("sys.exit('no')", "exit code 1: no (asink"),  # Python's exit with text is 1, not a block
    ("print('no', file=sys.stderr); sys.exit(2)", "no (asink"),
    ("sys.exit(2)", "no reason on stderr"),
    ("sys.exit(3)", "exit code 3"),
    ("os.kill(os.getpid(), 9)", "signal 9"),
    ("print()", "something other than one JSON object"),
    ("print('ok')", "something other than one JSON object"),
    ("print('{} {}')", "something other than one JSON object"),
    ("print('\\ufeff{}')", "something other than one JSON object"),
    ("sys.stdout.buffer.write(b'\\xff')", "something other than one JSON object"),
    ("print('[]')", "answer must be"),
    ("print('null')", "answer must be"),
    ("print('{\"block\": null}')", "answer must be"),
    ("print('{\"block\": false}')", "answer must be"),
    ("print('{\"block\": \"\"}')", "answer must be"),
    ("print('{\"block\": \" \"}')", "answer must be"),
    ("print('{\"context\": \"x\"}')", "answer must be"),
    ("print('{\"allow\": true}')", "answer must be"),
    ("print('{\"block\": \"x\", \"why\": \"y\"}')", "answer must be"),
    ("print('{}' + ' ' * 1024 * 1024)", "more than 1 MiB"),
])
def test_a_scripts_answers(home, capsys, terminal, script, reason):
    define(home, guard=f"import os, sys\nsys.stdout.reconfigure(encoding='utf-8')\n{script}\n")
    approve(capsys)
    if reason is None:
        assert hook(home) == (0, {}, "")
    else:
        assert reason in blocked(home)


@not_on_windows
def test_a_long_reason_is_cut(home, capsys, terminal):
    define(home, guard="print('{\"block\": \"' + 'x' * 20_000 + '\"}')")
    approve(capsys)
    assert blocked(home) == "x" * 10_000 + " (asink hook no-force-push)"


@not_on_windows
def test_hooks_run_in_order_and_the_first_block_wins(home, capsys, terminal, tmp_path):
    log = tmp_path / "log"
    script = lambda name, answer: section(name, run=[sys.executable, "-c", f"open({str(log)!r}, 'a').write('{name} '); print({json.dumps(answer)!r})"])
    define(home, script("a", {}), script("b", {"block": "b says no"}), script("c", {}))
    approve(capsys)
    assert blocked(home) == "b says no (asink hook b)" and log.read_text() == "a b "


@not_on_windows
def test_a_script_past_its_timeout_is_stopped_with_all_it_started(home, capsys, terminal, tmp_path):
    alive = tmp_path / "alive"
    child = f"import time; time.sleep(3); open({str(alive)!r}, 'w')"
    define(home, section(timeout=1), guard=f"import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', {child!r}])\ntime.sleep(30)\n")
    approve(capsys)
    start = time.monotonic()
    assert "gave no answer in 1 second (asink hook" in blocked(home) and time.monotonic() - start < 3
    time.sleep(3)
    assert not alive.exists()


@not_on_windows
def test_a_process_a_script_leaves_behind_doesnt_keep_asink_waiting(home, capsys, terminal):
    define(home, guard="import subprocess, sys\nsubprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)'])\nprint('{}')\n")
    approve(capsys)
    start = time.monotonic()
    assert hook(home) == (0, {}, "") and time.monotonic() - start < 5


@not_on_windows
@pytest.mark.parametrize("tool", ["claude-code", "antigravity"])
def test_asink_answers_at_its_deadline_whatever_it_is_doing(approved, tool):
    # Its own work, as with a tool that never closes stdin.
    start = time.monotonic()
    with subprocess.Popen([sys.executable, "-c", RUN, str(approved), "hooks.OWN_TIME = 1", "--global", tool, "before-tool"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        late = threading.Timer(20, process.kill)  # so the test fails, and doesn't wait for ever
        late.start()
        out = process.stdout.read()
        assert process.wait() == (0 if tool == "antigravity" else 2) and time.monotonic() - start < 5
        late.cancel()
        process.stdin.close()
    assert json.loads(out) and out.count(b"ran out of time before the tool's limit") == 1  # one answer, and not two
    # And a hook, if its own timer doesn't stop it.
    write(approved / ".asink/hooks/guard.py", "import time; time.sleep(30)")
    patch = "hooks.OWN_TIME = 1; hooks.approved_programs = lambda *a: {'no-force-push': sys.executable}; hooks.hooks_for = lambda tool, all: [hooks.Hook(**{**vars(all[0]), 'timeout': 0.5})]\nimport threading; real = threading.Timer; hooks.threading.Timer = lambda wait, stop: real(wait if stop.__name__ == 'out_of_time' else 60, stop)"
    code, answer, _ = hook(approved, tool=tool, patch=patch)
    assert "ran out of time before the tool's limit (asink hook no-force-push)" in json.dumps(answer)


@not_on_windows
@pytest.mark.parametrize("fill", [
    lambda folder: [write(folder / f"{index}", "") for index in range(1001)],
    lambda folder: [(folder / f"{index}").mkdir() for index in range(1001)],
    lambda folder: (folder / "pad").touch() or os.truncate(folder / "pad", 4 * 1024 ** 3),  # quick to make, and slow to read
])
def test_too_much_beside_the_scripts_is_refused_before_its_read(approved, capsys, fill):
    fill(approved / ".asink/hooks")
    start = time.monotonic()
    assert "is over 16 MiB or 1,000 files and folders" in blocked(approved) and time.monotonic() - start < 2
    assert "is over 16 MiB or 1,000 files and folders" in run(capsys, "sync")[2]


@not_on_windows
def test_asink_hook_loads_only_what_it_needs(approved):
    slow = ("urllib.request", "importlib.metadata", "questionary", "argparse", "asink.cli", "asink.entries", "asink.mcp")
    patch = f"import os; end = os._exit; os._exit = lambda code: end(9 if [name for name in {slow} if name in sys.modules] else code)"
    assert hook(approved, patch=patch) == (0, {}, "")
    ran = subprocess.run([sys.executable, "-c", "import sys, asink.cli; print('urllib.request' in sys.modules)"], capture_output=True, text=True)
    assert ran.stdout == "False\n"


@not_on_windows
def test_the_command_in_an_entry_runs(approved, capsys):
    # As a tool runs it, through sh. This home isn't the account's, so what it says is that, and it blocks.
    run(capsys, "sync")
    command = gates(approved)[".claude/settings.json"][0]["hooks"][0]["command"]
    ran = subprocess.run(["sh", "-c", command], input=json.dumps(INPUTS["claude-code"]("ls")).encode(), capture_output=True)
    assert ran.returncode == 2 and b"HOME isn't your account's home folder" in ran.stderr


def test_the_docs_table_of_entries_is_what_sync_writes():
    page = (Path(__file__).parent.parent / "docs/hooks.md").read_text(encoding="utf-8")
    rows = page.split("## If asink itself can't run")[1].split("|---|---|---|\n")[1].split("\n\n")[0].splitlines()
    written = {}
    for setting, (tool, _, closed) in hooks.GATES.items():
        files, _ = written.get(cli.TOOLS[tool][0], ([], None))
        written[cli.TOOLS[tool][0]] = [*files, f"`~/{paths.HOME_PATHS.get(setting, setting)}`"], bool(closed)
    assert {row.split(" | ")[0].strip("| "): (row.split(" | ")[1].removesuffix(", in a group of its own").split(" and "), "is blocked" in row) for row in rows} == written


@not_on_windows
def test_you_are_told_what_a_hook_cant_do(home, capsys, terminal):
    define(home)
    out = approve(capsys)
    assert hooks.LIMITS in out and out.endswith(f"Approved. {hooks.APPROVED}\n")
    assert f"note   {hooks.LIMITS}" in run(capsys, "check")[1]
    root = Path(__file__).parent.parent
    for name in ("docs/hooks.md", "ARCHITECTURE.md"):
        assert hooks.LIMITS in (root / name).read_text(encoding="utf-8").replace("`", "")


@not_on_windows
def test_antigravitys_entry_has_a_group_of_its_own_with_a_name_asink_never_prints(home, capsys, terminal):
    path, said = home / ".gemini/config/hooks.json", []
    read = lambda: json.loads(path.read_text(encoding="utf-8"))
    def go(*command):
        said.extend(run(capsys, *command)[1:])
    mine = {"PreToolUse": [{"matcher": "x", "hooks": [{"type": "command", "command": "mine"}]}]}
    write(path, json.dumps({"mine": mine}))
    define(home)
    go("init", "--tools", ",".join(FOUR))
    first = read()
    [name] = [name for name in first if name not in ("mine", "asink")]
    assert re.fullmatch("asink-[0-9a-f]{32}", name) and list(first[name]) == ["PreToolUse"]
    assert first["mine"] == mine and "asink hook" not in json.dumps(first["asink"]) and "asink sync" in json.dumps(first["asink"])
    go("approve")
    for command in (["sync"], ["init", "--tools", ",".join(FOUR)]):
        go(*command)
        assert read() == first
    # It keeps the name it has, whatever else is changed, and a hook of yours in the group stays.
    changed = json.loads(json.dumps(first))
    changed[name]["PreToolUse"][0]["hooks"][0]["timeout"] = 1
    changed[name] |= {"other": False, "Stop": [{"type": "command", "command": "mine"}]}
    write(path, json.dumps(changed))
    go("check")
    assert "out of date" in said[-2]
    go("sync")
    assert read() == first | {name: first[name] | {"Stop": [{"type": "command", "command": "mine"}]}}
    write(path, json.dumps({"renamed": first[name]}))
    go("sync")
    assert list(read()) == ["renamed"]
    write(path, json.dumps(first))
    write(home / ".asink/agents.toml", "")
    go("sync")
    assert read() == {key: value for key, value in first.items() if key != name}
    # A new one gets a new name.
    write(home / ".asink/agents.toml", section())
    go("sync")
    [again] = [key for key in read() if key.startswith("asink-")]
    assert again != name and not any(secret in text for secret in (name, again) for text in said)


@not_on_windows
@pytest.mark.parametrize("program, script, warns", [
    ("codex", "echo codex-cli 0.172.9", "Before 0.173.0, it may let"), ("codex", "echo codex-cli 0.99.0-alpha.1", "Before 0.173.0, it may let"),
    ("claude", "echo '2.1.294 (Claude Code)'", "Before 2.1.295, it may let"), ("claude", "echo '2.0.999 (Claude Code)'", "Before 2.1.295, it may let"),
    ("codex", "echo codex-cli 0.173.0", ""), ("codex", "echo codex-cli 1.0.0", ""), ("claude", "echo 2.1.295", ""), ("claude", "echo 3.0.0", ""),
    ("codex", "echo codex", ""), ("codex", "exit 1", ""), ("codex", None, ""),
])
def test_an_old_tool_gets_a_warning_and_nothing_more(approved, capsys, monkeypatch, tmp_path, program, script, warns):
    run(capsys, "init", "--tools", ",".join(FOUR))
    monkeypatch.setattr(entries, "_old_tools", old_tools)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    if script:
        write(tmp_path / "bin" / program, f"#!/bin/sh\necho x >> {tmp_path}/ran\n{script}\n")
        (tmp_path / "bin" / program).chmod(0o755)
    for command in ("sync", "check"):
        code, out, err = run(capsys, command)
        assert code == 0 and err == "" and ("it may let a command through" in out) == bool(warns) and warns in out
    ran = tmp_path / "ran"
    assert not script or ran.read_text() == "x\nx\n"
    assert cli.main(["sync", "--global", "--hook", "SessionStart"]) == 0  # never from a hook
    define(approved, section(tools=["antigravity"]))  # nor when no hook goes there
    run(capsys, "sync")
    assert not script or ran.read_text() == "x\nx\n"


@not_on_windows
@pytest.mark.parametrize("spoil, message", [
    (lambda folder: (folder / "link").symlink_to("/etc/hosts"), "is a symlink"),
    (lambda folder: (folder / "lib").symlink_to(folder), "is a symlink"),
    (lambda folder: write(folder / "guard.pyc", ""), "holds compiled Python"),
    (lambda folder: write(folder / "lib/__pycache__/x", ""), "holds compiled Python"),
    (lambda folder: os.mkfifo(folder / "pipe"), "isn't a file or a folder"),
    (lambda folder: write(folder / "caf\u00e9.py", ""), "has a name asink can't fingerprint"),
])
def test_what_asink_cant_watch_beside_the_scripts_is_never_approved(home, capsys, terminal, spoil, message):
    define(home)
    spoil(home / ".asink/hooks")
    for command in ("approve", "sync"):
        code, _, err = run(capsys, command)
        assert code == 1 and message in err
    assert terminal == [] and not (home / hooks.RECORD).exists()


@not_on_windows
def test_a_record_that_is_a_link_is_refused_as_one(approved):
    _relink(approved / hooks.RECORD)
    assert "home-hooks.json, is a link." in blocked(approved)


@not_on_windows
def test_an_error_about_antigravitys_file_doesnt_print_the_groups_name(approved, capsys):
    run(capsys, "sync")
    path = approved / ".gemini/config/hooks.json"
    good = path.read_text(encoding="utf-8")
    [name] = [name for name in json.loads(good) if name.startswith("asink-")]
    for bad in (good.rstrip()[:-1], good.replace("600", "1e400"), good.replace("600", "NaN"), good.replace('"PreToolUse"', '"PreToolUse": 1, "x"')):
        write(path, bad)
        for command in ("check", "sync"):
            _, out, err = run(capsys, command)
            assert name not in out + err


@not_on_windows
def test_input_thats_too_long_is_read_to_its_end_and_refused(approved):
    assert "the tool's input is over 16 MiB" in blocked(approved, b" " * (40 * 1024 * 1024))


@not_on_windows
def test_only_one_answer_is_given_when_the_deadline_comes_during_it(approved):
    # Each write takes a second, so asink's timer ends while the answer is being given.
    slow = "import os, time; real = os.write; os.write = lambda *given: (time.sleep(1), real(*given))[1]; hooks.OWN_TIME = 0.6"
    assert "ran out of time" not in blocked(approved, args=["x"], patch=slow)  # and what's on stderr is the reason in the JSON


def _docs_hook(home):
    """The example in docs/hooks.md, in home, with this Python for python3."""
    page = (Path(__file__).parent.parent / "docs/hooks.md").read_text(encoding="utf-8")
    write(home / ".asink/agents.toml", page.split("```toml\n")[1].split("```")[0].replace('"python3"', json.dumps(sys.executable)))
    write(home / ".asink/config.toml", f"tools = {json.dumps(list(FOUR))}\n")
    write(home / ".asink/hooks/no_force_push.py", page.split("```python\n")[1].split("```")[0])


@not_on_windows
def test_the_docs_hook_does_what_it_says(home, capsys, terminal, tmp_path):
    _docs_hook(home)
    approve(capsys)
    for command in ("git push --force", "git push -f", "git push origin main -f", "git push -f origin main", "cd app && git push --force; ls", "git push \\\n  --force"):
        assert "Don't force-push" in blocked(home, INPUTS["claude-code"](command)), command
    for command in ("git push", "git push --force-with-lease", "git push --force-with-lease=main origin main", "git push --follow-tags", "git push && rm -f x", "ls -f"):
        assert hook(home, INPUTS["claude-code"](command)) == (0, {}, ""), command
    # -I keeps a project's PYTHONPATH out of it. Set in the run itself, not for the Python that runs this test's asink.
    write(tmp_path / "project/json.py", "print('{}')\nraise SystemExit\n")
    planted, forced = f"import os; os.environ['PYTHONPATH'] = {str(tmp_path / 'project')!r}", INPUTS["claude-code"]("git push --force")
    assert "Don't force-push" in blocked(home, forced, patch=planted)
    toml = home / ".asink/agents.toml"
    write(toml, toml.read_text().replace('"-I", ', ""))
    approve(capsys)
    assert hook(home, forced, patch=planted) == (0, {}, "")  # so the plant works, and -I is what stops it


@not_on_windows
def test_a_script_thats_gone_says_how_to_get_going_again(approved, capsys):
    (approved / ".asink/hooks/guard.py").unlink()
    fix = "Put the file back, or take the hook's section out and run asink sync --global, then asink approve, in a terminal."
    assert blocked(approved).endswith(f"which isn't there. {fix} Ask the user to do that. Don't do it yourself.")
    assert fix in run(capsys, "approve")[2]
    write(approved / ".asink/hooks/guard.py", GUARD)
    assert hook(approved) == (0, {}, "")


@not_on_windows
def test_a_file_that_run_names_and_that_comes_after_approval_blocks(home, capsys, terminal):
    define(home, section(run=[sys.executable, "-B", ".asink/hooks/guard.py", "conf/rules"]))
    approve(capsys)
    assert hook(home) == (0, {}, "")
    write(home / "conf/rules", "")
    assert "in your home folder but not in" in blocked(home)


@not_on_windows
@pytest.mark.parametrize("item, noted", [
    ("-m", True), ("--rules=conf/rules", True), ("--rules={home}/conf", True), ("--rules=.asink/hooks/guard.py", False), ("--rules=.asink/hooks/lib", False),
    ("--rules=no/such", False), ("--level=3", False), ("--rules", False), ("-B", False),
])
def test_code_asink_doesnt_recognize_gets_a_note(home, capsys, terminal, item, noted):
    define(home, section(run=[sys.executable, item.format(home=home), "x"]))
    write(home / "conf/rules", "")
    write(home / ".asink/hooks/lib/a", "")
    assert ("asink can't tell when what that loads changes" in approve(capsys)) == noted


@not_on_windows
@pytest.mark.parametrize("tool", ["claude-code", "antigravity"])
@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGINT] + ([signal.SIGHUP] if hasattr(signal, "SIGHUP") else []))
def test_a_tool_that_stops_asink_stops_the_script_too(home, capsys, terminal, tmp_path, number, tool):
    pid = tmp_path / "pid"
    define(home, guard=f"import os, time\nopen({str(pid)!r} + '~', 'w').write(str(os.getpid()))\nos.rename({str(pid)!r} + '~', {str(pid)!r})\ntime.sleep(60)\n")
    approve(capsys)
    with subprocess.Popen([sys.executable, "-c", RUN, str(home), "", "--global", tool, "before-tool"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        process.stdin.write(json.dumps(INPUTS[tool]("ls")).encode())
        process.stdin.close()
        until = time.monotonic() + 10
        while not pid.exists() and time.monotonic() < until:
            time.sleep(0.02)
        process.send_signal(number)
        out = process.stdout.read()
        assert process.wait(10) == (0 if tool == "antigravity" else 2) and b"asink was stopped before it had checked this command" in out and json.loads(out)
    until = time.monotonic() + 5
    while time.monotonic() < until:
        try:
            os.kill(int(pid.read_text()), 0)
        except ProcessLookupError:
            return
        time.sleep(0.02)
    os.kill(int(pid.read_text()), signal.SIGKILL)
    pytest.fail("the script is still running")


@not_on_windows
@pytest.mark.parametrize("starts", [True, False])
@pytest.mark.parametrize("tool", ["claude-code", "antigravity"])
@pytest.mark.parametrize("name", ["SIGTERM", "SIGINT"])
def test_a_signal_while_the_script_is_starting_stops_it_too(home, capsys, terminal, tmp_path, name, tool, starts):
    # The signal comes once the script has started, and before asink has its process, or knows that it couldn't start.
    pid = tmp_path / "pid"
    define(home, guard="import time\ntime.sleep(60)\n")
    approve(capsys)
    patch = f"""
import os, signal, subprocess
start = subprocess.Popen
def popen(*given, **options):
    process = start(*given, **options) if {starts} else None
    open({str(pid)!r}, "w").write(str(process.pid if process else 0))
    os.kill(os.getpid(), signal.{name})
    for _ in range(1000):  # so that Python has run the handler
        pass
    if process is None:
        raise OSError("couldn't start")
    return process
subprocess.Popen = popen"""
    code, answer, err = hook(home, INPUTS[tool]("ls"), tool, patch=patch)
    assert _blocks(tool, code, json.dumps(answer), err) and "asink was stopped before it had checked this command" in json.dumps(answer)
    if not starts:
        return
    until = time.monotonic() + 5
    while time.monotonic() < until:
        try:
            os.kill(int(pid.read_text()), 0)
        except ProcessLookupError:
            return
        time.sleep(0.02)
    os.kill(int(pid.read_text()), signal.SIGKILL)
    pytest.fail("the script is still running")


@not_on_windows
def test_init_names_each_file_once(home, capsys, terminal):
    define(home)
    write(home / ".claude/settings.json", "{}")
    out = run(capsys, "init", "--tools", ",".join(FOUR))[1].splitlines()
    for rel in (".claude/settings.json", ".codex/hooks.json", ".gemini/config/hooks.json"):
        assert len([line for line in out if line.endswith(f" ~/{rel}")]) == 1, out


@not_on_windows
def test_without_hooks_a_broken_settings_file_is_only_an_error_once(home, capsys, monkeypatch):
    define(home, "[agents.a]\ndescription = 'd'\ninstructions = 'i'\n")
    (home / ".codex").mkdir()
    (home / ".codex/hooks.json").write_bytes(b'{"a": "\xff"}')
    code, _, err = run(capsys, "sync")
    assert code == 1 and err.count("isn't UTF-8") == 1
    assert run(capsys, "check")[1].count("isn't UTF-8") == 1
    assert entries.gate_notice(home) is None
    define(home)  # with one, its entry can't be added
    monkeypatch.setattr(entries, "approval_problem", lambda *given: None)
    assert "isn't UTF-8" in run(capsys, "sync")[2] and "something's wrong with your hooks" in entries.gate_notice(home)


def _blocks(tool, code, out, err):
    """Whether this is the tool's own form of a block: a deny on stdout for Antigravity, and exit code 2 with a reason for the rest."""
    return code == 0 and json.loads(out)["decision"] == "deny" and bool(json.loads(out)["reason"]) if tool == "antigravity" else code == 2 and bool(err)


@not_on_windows
@pytest.mark.parametrize("tool", FOUR)
def test_a_system_without_sighup_runs_hooks_the_same(approved, tool):
    # As on Windows, where naming it would be an error.
    without = "del hooks.signal.SIGHUP"
    assert hook(approved, INPUTS[tool]("ls"), tool, patch=without) == (0, {}, "")
    code, answer, err = hook(approved, INPUTS[tool]("git push --force"), tool, patch=without)
    assert _blocks(tool, code, json.dumps(answer), err) and "Don't force-push" in json.dumps(answer)


@not_on_windows
@pytest.mark.parametrize("tool", FOUR)
@pytest.mark.parametrize("fails", ["hooks.signal.signal", "hooks.threading.Timer", "hooks.check_version", "hooks._read_input"])
def test_a_failure_while_asink_sets_up_blocks(approved, tool, fails):
    code, answer, err = hook(approved, INPUTS[tool]("ls"), tool, patch=f"def fail(*given): raise AttributeError('no such thing')\n{fails} = fail")
    assert _blocks(tool, code, json.dumps(answer), err) and "AttributeError: no such thing" in json.dumps(answer)


@pytest.mark.parametrize("tool", FOUR)
@pytest.mark.parametrize("broken", [
    "sys.modules['asink.hooks'] = None",  # it can't be loaded
    "import signal; del signal.signal; import asink.hooks as hooks; hooks.Runner.answer = None",  # it can't give its answer
    "import asink.hooks as hooks; hooks.Runner.__init__ = None",
])
def test_asink_blocks_even_if_its_own_code_cant_run(tool, broken):
    # Through python -m asink, on every system.
    start = f"import runpy, sys\n{broken}\nsys.argv = ['asink', 'hook', '--global', {tool!r}, 'before-tool']\nrunpy.run_module('asink', run_name='__main__')"
    ran = subprocess.run([sys.executable, "-c", start], input=json.dumps(INPUTS[tool]("ls")).encode(), capture_output=True, timeout=60)
    assert _blocks(tool, ran.returncode, ran.stdout, ran.stderr) and b"asink blocked this command" in ran.stdout + ran.stderr and b"Traceback" not in ran.stderr


DEACTIVATE = "Deactivate the environment, so it's off your PATH, then run asink approve again, or write the program's full path in run."


@not_on_windows
@pytest.mark.parametrize("place", ["", "src/deep"])
@pytest.mark.parametrize("way", ["a link, as python -m venv makes", "a file", "a linked folder on PATH", "a linked program on PATH"])
def test_approve_refuses_a_program_inside_the_project_youre_in(home, capsys, terminal, tmp_path, monkeypatch, place, way):
    project = home / "code/app"
    (project / ".git").mkdir(parents=True)
    (project / "src/deep").mkdir(parents=True)
    planted = project / ".venv/bin/python3"
    planted.parent.mkdir(parents=True)
    if way.startswith("a link,") or way == "a linked folder on PATH":  # whose python3 is itself a link, to outside the project
        planted.symlink_to(sys.executable)
    else:
        write(planted, "#!/bin/sh\necho '{}'\n")
        planted.chmod(0o755)
    first = planted.parent
    if way == "a linked folder on PATH":
        first = tmp_path / "linked"
        first.symlink_to(planted.parent)
    elif way == "a linked program on PATH":
        first = tmp_path / "linked"
        first.mkdir()
        (first / "python3").symlink_to(planted)
    good = tmp_path / "good"
    good.mkdir()
    (good / "python3").symlink_to(sys.executable)
    monkeypatch.setenv("PATH", os.pathsep.join([str(first), str(good)]))
    monkeypatch.chdir(project / place)
    define(home, section(run=["python3", "-I", "-B", ".asink/hooks/guard.py"]))
    code, _, err = run(capsys, "approve")
    assert code == 1 and "inside this project" in err and str(home) not in err
    assert ("~/code/app/.venv/bin/python3" if first == planted.parent else str(first / "python3")) in err  # what was found
    assert DEACTIVATE in err
    assert terminal == [] and not (home / hooks.RECORD).exists()  # and the next one on PATH isn't taken instead
    monkeypatch.setenv("PATH", str(good))  # deactivated
    assert f"program: {good / 'python3'}" in approve(capsys)
    assert "Don't force-push" in blocked(home, INPUTS["claude-code"]("git push --force"))


@not_on_windows
def test_a_full_path_into_a_project_is_yours_to_write(home, capsys, terminal, monkeypatch):
    planted = home / "code/app/.venv/bin/python3"
    planted.parent.mkdir(parents=True)
    planted.symlink_to(sys.executable)
    (home / "code/app/.git").mkdir()
    monkeypatch.chdir(home / "code/app")
    define(home, section(run=[str(planted), "-I", "-B", ".asink/hooks/guard.py"]))
    assert f"program: {planted}" in approve(capsys)


@not_on_windows
def test_a_repository_of_your_dotfiles_doesnt_make_home_a_project(home, capsys, terminal, monkeypatch):
    planted = home / ".local/bin/python3"
    planted.parent.mkdir(parents=True)
    planted.symlink_to(sys.executable)
    (home / ".git").mkdir()
    monkeypatch.setenv("PATH", str(planted.parent))
    monkeypatch.chdir(home)
    define(home, section(run=["python3", "-I", "-B", ".asink/hooks/guard.py"]))
    assert f"program: {planted}" in approve(capsys)


@not_on_windows
@pytest.mark.parametrize("cwd", ["", "code/other"])
@pytest.mark.parametrize("linked", ["", "PATH", "VIRTUAL_ENV"])
def test_approve_refuses_a_program_in_an_active_environment_wherever_you_are(home, capsys, terminal, tmp_path, monkeypatch, cwd, linked):
    venv, good = home / "code/app/.venv", tmp_path / "good"
    for folder in (venv / "bin", good, home / "code/app/.git", home / "code/other/.git"):
        folder.mkdir(parents=True)
    for folder in (venv / "bin", good):
        (folder / "python3").symlink_to(sys.executable)
    (tmp_path / "linked").symlink_to(venv)
    first = (tmp_path / "linked" if linked == "PATH" else venv) / "bin"
    monkeypatch.setenv("PATH", os.pathsep.join([str(first), str(good)]))
    monkeypatch.setenv("VIRTUAL_ENV", str(tmp_path / "linked" if linked == "VIRTUAL_ENV" else venv))
    monkeypatch.chdir(home / cwd)
    define(home, section(run=["python3", "-I", "-B", ".asink/hooks/guard.py"]))
    code, _, err = run(capsys, "approve")
    assert code == 1 and "inside the virtual environment that's active" in err and DEACTIVATE in err and str(home) not in err
    assert terminal == [] and not (home / hooks.RECORD).exists()
    define(home, section(run=[str(first / "python3"), "-I", "-B", ".asink/hooks/guard.py"]))  # its full path, which you wrote
    assert f"program: {first / 'python3'}" in approve(capsys)
    define(home, section(run=["python3", "-I", "-B", ".asink/hooks/guard.py"]))
    monkeypatch.setenv("PATH", str(good))
    monkeypatch.delenv("VIRTUAL_ENV")  # deactivated
    assert f"program: {good / 'python3'}" in approve(capsys)


@not_on_windows
@pytest.mark.parametrize("active", [None, "", "gone"])
def test_a_program_in_a_git_repository_such_as_homebrews_is_fine(home, capsys, terminal, tmp_path, monkeypatch, active):
    brew = tmp_path / "homebrew/bin"
    brew.mkdir(parents=True)
    (tmp_path / "homebrew/.git").mkdir()
    (brew / "python3").symlink_to(sys.executable)
    monkeypatch.setenv("PATH", str(brew))
    if active is not None:
        monkeypatch.setenv("VIRTUAL_ENV", active and str(tmp_path / active))  # empty, or left over from one that was deleted
    monkeypatch.chdir(home)
    define(home, section(run=["python3", "-I", "-B", ".asink/hooks/guard.py"]))
    assert f"program: {brew / 'python3'}" in approve(capsys)


# The note when the project you're in switches your own hooks off.

OFF, ON, TOML_OFF, TOML_ON = '{"disableAllHooks": true}', '{"disableAllHooks": false}', "[features]\nhooks = false\n", "[features]\nhooks = true\n"
CLAUDE_NOTE, CODEX_NOTE = "Claude Code: {} switches your own hooks off", "Codex: {} switches your own hooks off"


@pytest.fixture
def app(home, tmp_path, monkeypatch):
    """A project you're in, with asink's sync hooks in your home folder, which every system has."""
    write(home / ".asink/agents.toml", "")
    assert cli.main(["init", "--global", "--tools", "claude-code,codex"]) == 0
    app = (tmp_path / "app").resolve()
    (app / ".git").mkdir(parents=True)
    monkeypatch.chdir(app)
    return app


def trust(home, *folders, level="trusted", text=""):
    write(home / ".codex/config.toml", text + "".join(f"[projects.{json.dumps(str(folder))}]\ntrust_level = {json.dumps(level)}\n" for folder in folders))


def worktree(app, tmp_path, monkeypatch):
    """A worktree of app, as git lays one out, which you're in."""
    tree = (tmp_path / "tree").resolve()
    write(tree / ".git", f"gitdir: {app / '.git/worktrees/tree'}\n")
    write(app / ".git/worktrees/tree/gitdir", f"{tree / '.git'}\n")
    monkeypatch.chdir(tree)
    return tree


def in_claude(*files):
    return [CLAUDE_NOTE.format(file) for file in files]


def in_codex(*files):
    return [CODEX_NOTE.format(file) for file in files]


LOCAL, SHARED, CONFIG = ".claude/settings.local.json", ".claude/settings.json", ".codex/config.toml"


@pytest.mark.parametrize("files, by", [
    ({}, None),
    ({SHARED: OFF}, SHARED),
    ({LOCAL: OFF}, LOCAL),
    ({SHARED: ON}, None),
    ({SHARED: OFF, LOCAL: ON}, None),  # the local file decides, either way
    ({SHARED: ON, LOCAL: OFF}, LOCAL),
    ({SHARED: OFF, LOCAL: '{"disableAllHooks": "false"}'}, SHARED),  # not a boolean, so not set
    ({SHARED: OFF, LOCAL: "{"}, SHARED),
    ({SHARED: OFF, LOCAL: "[]"}, SHARED),
    *(({SHARED: text}, None) for text in ('{"disableAllHooks": 1}', '{"disableAllHooks": "true"}', '{"disableAllHooks": null}', "[true]", "{", "", OFF + ",", "[" * 50_000)),
    ({SHARED: "\ufeff" + OFF}, SHARED),
])
def test_claude_codes_switch_in_the_folder_youre_in(app, files, by):
    for rel, text in files.items():
        write(app / rel, text)
    assert entries.switched_off() == in_claude(*[f"this project's {by}"] if by else [])


@pytest.mark.parametrize("files, by", [
    ({SHARED: OFF}, None),  # a shared file above you doesn't count
    ({"sub/" + SHARED: OFF}, "sub/" + SHARED),
    ({"sub/" + LOCAL: OFF}, "sub/" + LOCAL),
    ({"mid/" + LOCAL: OFF, "mid/" + SHARED: OFF}, None),
])
def test_claude_codes_switch_from_a_subfolder(app, monkeypatch, files, by):
    for rel, text in files.items():
        write(app / rel, text)
    (app / "sub").mkdir(exist_ok=True)
    (app / "mid/deep").mkdir(parents=True, exist_ok=True)
    monkeypatch.chdir(app / ("mid/deep" if any("mid" in rel for rel in files) else "sub"))
    assert entries.switched_off() == in_claude(*[f"this project's {by}"] if by else [])


@pytest.mark.parametrize("windows", [False, True])
@pytest.mark.parametrize("files, by, by_on_windows", [
    ({LOCAL: OFF}, LOCAL, None),  # Claude Code's docs say that on Windows it reads only this folder's
    ({LOCAL: OFF, "sub/" + LOCAL: ON}, LOCAL, None),
    ({LOCAL: ON, "sub/" + LOCAL: OFF}, None, "sub/" + LOCAL),
    ({LOCAL: ON, "sub/" + SHARED: OFF}, None, "sub/" + SHARED),
])
def test_the_local_file_at_the_git_root_comes_first_but_on_windows(app, home, files, by, by_on_windows, windows):
    for rel, text in files.items():
        write(app / rel, text)
    found = entries._claude_switch(app / "sub", app, home.resolve(), {}, windows)
    expected = by_on_windows if windows else by
    assert found == (app / expected if expected else None)


@not_on_windows
def test_a_worktree_reads_the_main_checkouts_local_file(app, home, tmp_path, monkeypatch):
    tree = worktree(app, tmp_path, monkeypatch)
    write(app / SHARED, OFF)
    assert entries.switched_off() == []
    write(app / LOCAL, OFF)
    [note] = entries.switched_off()
    assert note == CLAUDE_NOTE.format(paths._named((app / LOCAL).as_posix()))
    write(app / LOCAL, ON)
    write(tree / LOCAL, OFF)
    assert entries.switched_off() == []
    (app / LOCAL).unlink()
    assert entries.switched_off() == in_claude(f"this project's {LOCAL}")


def test_a_folder_in_no_repository_is_its_own_project(app, monkeypatch):
    (app / ".git").rmdir()
    write(app / LOCAL, OFF)
    write(app / "sub" / CONFIG, TOML_OFF)
    trust(Path.home(), app, app / "sub")
    monkeypatch.chdir(app / "sub")
    assert entries.switched_off() == in_codex(f"this project's {CONFIG}")


def test_no_note_when_your_own_settings_have_hooks_off(app, home):
    settings = json.loads((home / SHARED).read_text(encoding="utf-8"))
    write(home / SHARED, json.dumps({**settings, "disableAllHooks": True}))
    write(app / LOCAL, OFF)
    write(app / SHARED, OFF)
    write(app / CONFIG, TOML_OFF)
    trust(home, app, text=TOML_OFF)
    assert entries.switched_off() == []


@pytest.mark.parametrize("yours, files, by", [
    ("[features]\ncodex_hooks = true\n", {CONFIG: TOML_OFF}, CONFIG),
    ("", {CONFIG: TOML_OFF}, CONFIG),
    ("", {CONFIG: "features.hooks = false\n"}, CONFIG),
    ("", {CONFIG: "[features]\ncodex_hooks = false\n"}, CONFIG),
    ("", {CONFIG: "[features]\ncodex_hooks = false\nhooks = true\n"}, None),
    ("", {CONFIG: "[features]\ncodex_hooks = true\nhooks = false\n"}, CONFIG),
    (TOML_ON, {CONFIG: "[features]\ncodex_hooks = false\n"}, None),  # hooks anywhere beats the older name
    ("[features]\ncodex_hooks = false\n", {CONFIG: TOML_OFF}, None),  # off at home already
    ("", {"sub/" + CONFIG: TOML_OFF}, "sub/" + CONFIG),
    ("", {CONFIG: TOML_ON, "sub/" + CONFIG: TOML_OFF}, "sub/" + CONFIG),
    ("", {CONFIG: TOML_OFF, "sub/" + CONFIG: TOML_ON}, None),
    ("", {CONFIG: TOML_OFF, "sub/" + CONFIG: "[features]\ncodex_hooks = true\n"}, CONFIG),
    ("", {CONFIG: TOML_OFF, "sub/" + CONFIG: "[features"}, None),  # Codex wouldn't start
    ("", {CONFIG: TOML_OFF, "sub/" + CONFIG: "features = 1\n"}, None),
    ("", {CONFIG: "[features]\nhooks = 0\n"}, None),
    ("", {CONFIG: '[features]\nhooks = "false"\n'}, None),
    ("", {CONFIG: "[features]\nhooks = false\ncodex_hooks = 0\n"}, None),
    ("[features]\nhooks = 1\n", {CONFIG: TOML_OFF}, None),
    ("a = " + "[" * 50_000 + "\n", {CONFIG: TOML_OFF}, None),
    ('project_root_markers = [".hg"]\n', {CONFIG: TOML_OFF}, None),  # so the project may start elsewhere
])
def test_codexs_switch(app, home, monkeypatch, yours, files, by):
    trust(home, app, text=yours)
    for rel, text in files.items():
        write(app / rel, text)
    (app / "sub").mkdir(exist_ok=True)
    monkeypatch.chdir(app / "sub")
    assert entries.switched_off() == in_codex(*[f"this project's {by}"] if by else [])


@pytest.mark.parametrize("trusted, untrusted, off, by", [
    ((), (), CONFIG, None),
    ((), ("app",), CONFIG, None),
    (("",), (), CONFIG, None),  # only the folder above the project
    (("app",), ("app/sub",), "sub/" + CONFIG, None),  # the folder's own entry decides
    (("app",), ("app/sub",), CONFIG, CONFIG),
    (("app/sub",), ("app",), "sub/" + CONFIG, "sub/" + CONFIG),
    (("app/sub",), ("app",), CONFIG, None),
])
def test_codex_reads_only_folders_you_trust(app, home, monkeypatch, trusted, untrusted, off, by):
    entry = lambda name, level: f"[projects.{json.dumps(str(app.parent / name))}]\ntrust_level = {json.dumps(level)}\n"
    write(home / CONFIG, "".join([*(entry(name, "trusted") for name in trusted), *(entry(name, "untrusted") for name in untrusted)]))
    write(app / off, TOML_OFF)
    (app / "sub").mkdir(exist_ok=True)
    monkeypatch.chdir(app / "sub")
    assert entries.switched_off() == in_codex(*[f"this project's {by}"] if by else [])


@not_on_windows
def test_codex_trusts_a_worktree_as_it_does_the_main_checkout(app, home, tmp_path, monkeypatch):
    tree = worktree(app, tmp_path, monkeypatch)
    write(tree / CONFIG, TOML_OFF)
    trust(home, app)
    assert entries.switched_off() == in_codex(f"this project's {CONFIG}")
    trust(home, tree, level="untrusted", text=f"[projects.{json.dumps(str(app))}]\ntrust_level = 'trusted'\n")
    assert entries.switched_off() == []


@pytest.mark.parametrize("command", [["check"], ["sync"], ["check", "--global"], ["sync", "--global"]])
def test_check_and_sync_print_the_note_and_exit_as_before(app, home, capsys, monkeypatch, command):
    write(app / ".asink/agents.toml", "")
    write(app / ".asink/config.toml", 'tools = ["claude-code"]\n')
    trust(home, app)
    cli.main(["sync"])
    capsys.readouterr()
    before = cli.main(command), capsys.readouterr().out
    write(app / SHARED, OFF)
    write(app / CONFIG, TOML_OFF)
    after = cli.main(command), capsys.readouterr().out
    mark = "note   " if command[0] == "check" else "note: "
    assert after == (before[0], before[1] + f"{mark}{CLAUDE_NOTE}\n{mark}{CODEX_NOTE}\n".replace("{}", "this project's {}").format(SHARED, CONFIG))
    assert before[0] == 0


def test_check_still_fails_with_the_note(app, capsys):
    write(app / SHARED, OFF)
    assert cli.main(["check"]) == 1  # no agents.toml
    assert capsys.readouterr().out.endswith(f"note   {CLAUDE_NOTE.format(f'this project{chr(39)}s {SHARED}')}\n")


@pytest.mark.parametrize("command", [["sync", "--hook", "SessionStart"], ["sync", "--global", "--hook", "SessionStart"]])
def test_a_sync_run_by_a_tool_never_looks_for_the_switch(app, capsys, monkeypatch, command):
    def look():
        raise AssertionError("a hook looked")

    monkeypatch.setattr(cli, "switched_off", look)
    write(app / ".asink/agents.toml", "")
    write(app / ".asink/config.toml", 'tools = ["claude-code"]\n')
    write(app / SHARED, OFF)
    capsys.readouterr()
    assert cli.main(command) == 0
    assert "hooks off" not in capsys.readouterr().out


def test_only_a_tool_with_asinks_hooks_gets_the_note(app, home):
    write(app / SHARED, OFF)
    write(app / CONFIG, TOML_OFF)
    trust(home, app)
    write(home / SHARED, json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "say done"}]}]}}))
    assert entries.switched_off() == in_codex(f"this project's {CONFIG}")
    (home / ".codex/hooks.json").unlink()
    assert entries.switched_off() == []


@not_on_windows
def test_your_own_hooks_count_without_asinks_sync_hooks(approved, tmp_path, monkeypatch):
    assert cli.main(["sync", "--global"]) == 0
    settings = json.loads((approved / SHARED).read_text())
    assert list(settings["hooks"]) == ["PreToolUse"]
    write(tmp_path / "app" / SHARED, OFF)
    monkeypatch.chdir(tmp_path / "app")
    assert entries.switched_off() == in_claude(f"this project's {SHARED}")


def test_your_home_folder_is_no_project(app, home, monkeypatch):
    write(home / LOCAL, OFF)
    monkeypatch.chdir(home)
    assert entries.switched_off() == []


@not_on_windows
def test_a_home_folder_in_git_is_named_from_your_home_folder(app, home, monkeypatch):
    (home / ".git").mkdir()
    write(home / LOCAL, OFF)
    (home / "notes").mkdir()
    monkeypatch.chdir(home / "notes")
    assert entries.switched_off() == in_claude(f"~/{LOCAL}")


def test_a_link_out_of_a_folder_is_refused_where_your_home_folder_is_in_git(app, home, tmp_path, monkeypatch):
    (home / ".git").mkdir()
    write(tmp_path / "outside", OFF)
    symlink(home / "notes" / SHARED, tmp_path / "outside")
    monkeypatch.chdir(home / "notes")
    assert entries.switched_off() == []


@pytest.mark.parametrize("rel, off", [(SHARED, OFF), (LOCAL, OFF), (CONFIG, TOML_OFF)])
def test_a_file_asink_cant_read_safely_gives_no_note(app, home, tmp_path, monkeypatch, rel, off):
    trust(home, app)
    path = app / rel
    write(path, off)
    assert len(entries.switched_off()) == 1

    write(path, off + ("\n" if rel == CONFIG else " ") * (MOST_SOURCE - 100))  # padded, which the tools still read
    assert len(entries.switched_off()) == 1
    padded = off + ("\n" if rel == CONFIG else " ") * MOST_SOURCE
    write(path, padded)  # too big
    assert entries.switched_off() == []
    path.write_bytes(off.encode() + b"\n# \xff")  # not UTF-8
    assert entries.switched_off() == []
    path.unlink()
    path.mkdir()
    assert entries.switched_off() == []
    path.rmdir()
    if hasattr(os, "mkfifo"):
        os.mkfifo(path)  # which would wait for a writer
        assert entries.switched_off() == []
        path.unlink()

    write(tmp_path / "outside", off)
    symlink(path, tmp_path / "outside")  # out of the project
    assert entries.switched_off() == []
    path.unlink()
    symlink(path, path)  # a loop
    assert entries.switched_off() == []
    path.unlink()
    write(app / "kept", off)
    symlink(path, app / "kept")  # and one that stays in the project is followed, as the tools do
    assert len(entries.switched_off()) == 1


def test_a_local_file_asink_cant_read_leaves_the_shared_one_out_too(app, tmp_path):
    write(app / SHARED, OFF)
    write(tmp_path / "outside", ON)
    symlink(app / LOCAL, tmp_path / "outside")  # Claude Code follows it, so it may leave hooks on
    assert entries.switched_off() == []


@pytest.mark.parametrize("place", [LOCAL, SHARED, ".claude", CONFIG, ".codex", ".git", "sub/.git", "sub/.claude", "sub/.codex", "sub/" + CONFIG])
@pytest.mark.parametrize("command", [["check", "--global"], ["sync", "--global"]])
def test_a_link_to_a_network_path_is_never_opened(app, home, monkeypatch, capsys, away, place, command):
    """--global, since in the project itself other checks stop first."""
    trust(home, app)
    (app / "sub").mkdir()
    monkeypatch.chdir(app / "sub")
    before = cli.main(command)
    if place == ".git":
        (app / ".git").rmdir()
    plain_link(app / place, away)
    with opens_of(away) as opened:
        assert cli.main(command) == before
    assert opened == []
    assert "switches" not in capsys.readouterr().out


@pytest.mark.parametrize("target", [
    "//server/share/app/.git/worktrees/tree", r"\\server\share\app\.git\worktrees\tree", r"\\?\UNC\server\share\app\.git\worktrees\tree",
    "/net/server/app/.git/worktrees/tree", "../../../../..", "\0", "",
])
def test_a_forged_git_file_never_makes_asink_open_what_it_names_on_windows(app, home, monkeypatch, target):
    monkeypatch.setattr(entries._main_checkout, "__defaults__", (True,))
    (app / ".git").rmdir()
    write(app / ".git", f"gitdir: {target}\n")
    write(app / SHARED, OFF)
    write(app / CONFIG, TOML_OFF)
    trust(home, "/somewhere/else")  # so the main checkout's trust is asked for
    opened = []
    for module, name in ((os, "lstat"), (os, "stat"), (os, "open"), (os, "readlink")):
        real = getattr(module, name)
        monkeypatch.setattr(module, name, lambda path, *args, real=real, **kwargs: opened.append(str(path)) or real(path, *args, **kwargs))
    assert entries._claude_switch(app, app, home.resolve(), {}, True) == app / SHARED
    assert entries._codex_switch(app, app, home.resolve(), {}) is None
    assert str(app / ".git") not in opened
    assert not [path for path in opened if "server" in path]


def forge(app, other, back=None):
    """Make app's .git a file that names a worktree of other, which has one unless back is None, that names back."""
    (app / ".git").rmdir()
    write(app / ".git", f"gitdir: {other / '.git/worktrees/tree'}\n")
    if back is not None:
        write(other / ".git/worktrees/tree/gitdir", f"{back}\n")


@pytest.mark.parametrize("back", [None, "/another/tree/.git", "", "\0"])
def test_a_forged_git_file_cant_borrow_another_folders_settings_or_trust(app, home, tmp_path, back):
    other = (tmp_path / "other").resolve()
    forge(app, other, back)
    write(other / LOCAL, OFF)
    write(app / CONFIG, TOML_OFF)
    trust(home, other)
    assert entries.switched_off() == []  # not from the other folder's hooks being off, nor from your trust in it
    write(other / LOCAL, ON)
    write(app / SHARED, OFF)
    assert entries.switched_off() == in_claude(f"this project's {SHARED}")  # and its hooks being on hide nothing


def test_a_main_checkout_inside_the_project_is_forged(app, home):
    """Claude Code keeps hooks off there, so one with hooks on must not hide the note."""
    forge(app, app / "decoy", app / ".git")
    write(app / "decoy" / LOCAL, ON)
    write(app / SHARED, OFF)
    write(app / CONFIG, TOML_OFF)
    trust(home, app / "decoy")
    assert entries.switched_off() == in_claude(f"this project's {SHARED}")


@not_on_windows
@pytest.mark.parametrize("back", [False, True])
def test_what_a_git_file_can_make_asink_open(app, home, tmp_path, monkeypatch, back):
    other = (tmp_path / "other").resolve()
    forge(app, other, app / ".git" if back else "/another/tree/.git")
    write(other / LOCAL, OFF)
    write(other / SHARED, OFF)
    write(other / CONFIG, TOML_OFF)
    trust(home, app)
    opened, real = set(), os.open
    monkeypatch.setattr(os, "open", lambda path, *args, **kwargs: opened.add(str(path)) or real(path, *args, **kwargs))
    entries.switched_off()
    assert {path for path in opened if path.startswith(str(other))} == {str(other / ".git/worktrees/tree/gitdir"), *([str(other / LOCAL)] if back else [])}


@not_on_windows
@pytest.mark.parametrize("relative", [False, True])
def test_a_worktree_git_made_is_known(app, home, tmp_path, monkeypatch, relative):
    git = lambda *args: subprocess.run(["git", "-C", str(app), "-c", "user.name=x", "-c", "user.email=x@example.com", *args], check=True, capture_output=True)
    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "x")
    git("worktree", "add", "-q", str(tmp_path / "tree"))
    tree = (tmp_path / "tree").resolve()
    if relative:  # as newer versions of git can write both
        write(tree / ".git", "gitdir: ../app/.git/worktrees/tree\n")
        write(app / ".git/worktrees/tree/gitdir", "../../../../tree/.git\n")
    write(app / LOCAL, OFF)
    write(tree / CONFIG, TOML_OFF)
    trust(home, app)
    monkeypatch.chdir(tree)
    assert entries.switched_off() == in_claude(paths._named((app / LOCAL).as_posix())) + in_codex(f"this project's {CONFIG}")


def test_a_git_file_that_names_another_kind_of_folder_borrows_no_trust(app, home):
    """Two folders above what it names is the project's own parent, which you may trust, though its settings aren't this project's."""
    (app / ".git").rmdir()
    write(app / ".git", "gitdir: e/f\n")
    write(app / "e/f/gitdir", f"{app / '.git'}\n")
    write(app / CONFIG, TOML_OFF)
    trust(home, app.parent)
    assert entries.switched_off() == []


def test_a_git_file_that_is_no_worktrees_leaves_the_project_as_it_is(app, tmp_path):
    (app / ".git").rmdir()
    write(app / ".git", "gitdir: ../.git/modules/app\n")  # a submodule
    write(tmp_path / LOCAL, ON)
    write(app / SHARED, OFF)
    assert entries.switched_off() == in_claude(f"this project's {SHARED}")


@not_on_windows
def test_a_folders_name_cant_add_a_line_to_the_note(app, monkeypatch):
    folder = app / "a\nok     all is well\x1b[2J\u202e\x9b"
    write(folder / SHARED, OFF)
    monkeypatch.chdir(folder)
    [note] = entries.switched_off()
    assert note == CLAUDE_NOTE.format(r"""this project's "a\nok     all is well\u001b[2J\u202e\x9b/.claude/settings.json" """.strip())


def test_a_folder_that_is_gone_gives_no_note(app, monkeypatch):
    monkeypatch.setattr(Path, "cwd", lambda: (_ for _ in ()).throw(FileNotFoundError(2, "gone")))
    assert entries.switched_off() == []
