"""Permissions: [permissions.<name>] in ~/.asink/agents.toml, and what asink sync --global does with them. Everything runs in a
throwaway home folder, and no tool is ever started."""

import json
import os
import shutil
import subprocess
import tomllib

import pytest

from asink import cli, hooks, permissions
from asink.permissions import parse_permissions, settings_rules

CLAUDE, ANTIGRAVITY = ".claude/settings.json", ".gemini/antigravity-cli/settings.json"
CODEX, GEMINI = ".codex/rules/asink.rules", ".gemini/policies/asink.toml"
RECORD = ".asink/permissions.json"
PUSH = "[permissions.push]\nask = ['git push']\npartial = ['grok-build', 'antigravity']\n"
EVERYDAY = "[permissions.everyday]\nallow = ['git status']\nask = ['git push']\ndeny = ['npm publish']\npartial = ['grok-build', 'antigravity']\n"
KEY = "ghp_" + "a1B2c3D4e5F6g7H8i9J0"  # made up, and in two parts, so no scanner takes it for real
KINDS = ("allow", "ask", "deny")
posix = pytest.mark.skipif(os.name == "nt", reason="Windows gets other rules, tested on their own, and has no such modes or links")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(permissions, "by_hand", lambda: True)
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", *hooks.AI_MARKS):  # the tests may be run by an AI tool
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    return home


def define(home, *sections, tools=tuple(cli.TOOLS)):
    write(home / ".asink/agents.toml", "".join(sections))
    write(home / ".asink/config.toml", f"tools = {json.dumps(list(tools))}\n")


def section(name="x", tools=None, partial=None, **commands):
    fields = {**commands, **({"tools": tools} if tools else {}), **({"partial": partial} if partial else {})}
    return f"[permissions.{name}]\n" + "".join(f"{key} = {json.dumps(value)}\n" for key, value in fields.items())


def run(capsys, *command):
    """A command's exit code, what it printed, and its errors."""
    capsys.readouterr()
    code = cli.main([*command, "--global"])
    said = capsys.readouterr()
    return code, said.out, said.err


def sync(capsys):
    """What a sync changed, or "" if it said there was nothing to."""
    code, out, err = run(capsys, "sync")
    assert (code, err) == (0, ""), err
    return "" if out.startswith(("Already in sync", "No agents yet.")) else out


def fine(capsys):
    """What check prints, when it finds nothing wrong with the rules. It exits with 1 here, since there are no sync hooks."""
    out = run(capsys, "check")[1]
    assert "ok     The permission rules in each tool's settings are up to date.\n" in out, out
    return out


def hook(capsys, event="SessionStart"):
    capsys.readouterr()
    assert cli.main(["sync", "--global", "--hook", event]) == 0
    return capsys.readouterr().out


def lists(home, rel):
    return json.loads((home / rel).read_text(encoding="utf-8")).get("permissions", {})


def record(home):
    return json.loads((home / RECORD).read_text(encoding="utf-8"))["rules"] if (home / RECORD).exists() else {}


def everything(home):
    return {path: path.read_bytes() for path in home.rglob("*") if path.is_file()}


def rules_only(home):
    return {path: text for path, text in everything(home).items() if path.name not in ("agents.toml", "config.toml")}


def commands(tool, kind, *names):
    return [rule for name in names for rule in settings_rules(tool, kind, name)]


# The rules table: what each tool gets.


@pytest.mark.parametrize("kind, expected", [("allow", "Bash(git push *)"), ("ask", "Bash(git push:*)"), ("deny", "Bash(git push:*)")])
def test_claude_codes_rules(kind, expected):
    both = [expected, expected.replace("Bash", "PowerShell")]  # which can be turned on outside Windows too
    assert settings_rules("claude-code", kind, "git push", windows=False) == (both[:1] if kind == "allow" else both)
    assert settings_rules("claude-code", kind, "git push", windows=True) == both


@pytest.mark.parametrize("kind", ["ask", "deny"])
def test_antigravitys_rules(kind):
    assert settings_rules("antigravity", kind, "git push", windows=False) == ["command(git push)"]
    assert settings_rules("antigravity", kind, "./a.b c++", windows=True) == [r"command(regex:\./a\.b c\+\+( .*)?)"]


@posix
def test_each_tool_gets_the_rules_it_takes(home, capsys):
    define(home, EVERYDAY)
    out = sync(capsys)
    assert lists(home, CLAUDE) == {"allow": ["Bash(git status *)"], "ask": ["Bash(git push:*)", "PowerShell(git push:*)"], "deny": ["Bash(npm publish:*)", "PowerShell(npm publish:*)"]}
    assert lists(home, ANTIGRAVITY) == {"ask": ["command(git push)"], "deny": ["command(npm publish)"]}
    header, *rules = (home / CODEX).read_text(encoding="utf-8").splitlines()
    assert header.startswith("# Generated by asink from .asink/agents.toml. Edit that file instead. Fingerprint: ")
    assert rules == ['prefix_rule(pattern=["npm", "publish"], decision="forbidden")', 'prefix_rule(pattern=["git", "push"], decision="prompt")']
    shell = {"toolName": "run_shell_command"}
    assert tomllib.loads((home / GEMINI).read_text(encoding="utf-8")) == {"rule": [
        shell | {"commandPrefix": "npm publish", "decision": "deny", "priority": 999},
        shell | {"commandPrefix": "git push", "decision": "ask_user", "priority": 998},
        shell | {"commandPrefix": "git status", "decision": "allow", "priority": 0, "modes": ["default", "autoEdit", "yolo"]},
    ]}
    assert record(home) == {CLAUDE: lists(home, CLAUDE), ANTIGRAVITY: lists(home, ANTIGRAVITY)}
    assert set(rules_only(home)) == {home / rel for rel in (CLAUDE, ANTIGRAVITY, CODEX, GEMINI, RECORD)}  # nothing for Grok Build
    # Every rule, and an allow above all, is printed.
    assert sorted(out.splitlines()) == sorted(
        [f"added rule to ~/{rel}: {rule}" for rel in (CLAUDE, GEMINI) for rule in ("allow git status", "ask git push", "deny npm publish")]
        + [f"added rule to ~/{rel}: {rule}" for rel in (CODEX, ANTIGRAVITY) for rule in ("ask git push", "deny npm publish")]
    )
    before = everything(home)
    assert sync(capsys) == "" and everything(home) == before and fine(capsys)


def test_every_tool_but_grok_build_has_a_place_for_rules():
    assert {*permissions.SETTINGS, *permissions.OWN_FILES, "grok-build"} == set(cli.TOOLS)


@pytest.mark.skipif(not shutil.which("codex"), reason="needs codex, whose execpolicy check only reads a rules file")
def test_codex_reads_the_rules_as_meant(tmp_path):
    codex = shutil.which("codex")
    write(tmp_path / "asink.rules", permissions.render_own("codex", {"git push": "ask", "npm run test:unit": "deny"}))
    for command, decision in {"git push": "prompt", "git push origin main": "prompt", "git pushx": None, "npm run test:unit -v": "forbidden", "npm run test": None}.items():
        ran = subprocess.run([codex, "execpolicy", "check", "--rules", str(tmp_path / "asink.rules"), *command.split()], capture_output=True, text=True, timeout=60)
        if ran.returncode and not ran.stdout:
            pytest.skip("this codex has no execpolicy check")
        assert json.loads(ran.stdout).get("decision") == decision, command


def test_a_section_goes_only_to_its_tools_that_are_in_config_toml(home, capsys):
    define(home, section(deny=["terraform destroy"], tools=["claude-code", "codex"]), tools=["codex", "gemini-cli"])
    sync(capsys)
    assert set(rules_only(home)) == {home / CODEX}


def test_the_same_command_in_two_sections_is_one_rule(home, capsys):
    define(home, section("a", deny=["x", "x"], tools=["claude-code"]), section("b", deny=["x"], tools=["claude-code"]))
    sync(capsys)
    assert lists(home, CLAUDE) == {"deny": commands("claude-code", "deny", "x")}


# Reading the sections.


@pytest.mark.parametrize("fields, message", [
    ("alow = ['x']", "unknown field 'alow'. The fields are allow, ask, deny, tools, partial."),
    ("tools = ['codex']", "needs a command in allow, ask or deny"), ("ask = []", "needs a command in allow, ask or deny"),
    ("ask = 'git push'", "ask must be a list of commands"), ("deny = [1]", "deny must be a list of commands"), ("allow = { x = 1 }", "allow must be a list of commands"),
    ("ask = ['x']\ntools = ['vim']", "unknown tool 'vim'"), ("ask = ['x']\ntools = []", "choose at least one tool"),
    ("ask = ['x']\npartial = 'codex'", "partial must be a list of tools"), ("ask = ['x']\npartial = ['vim']", "partial has unknown tool 'vim'"),
    *((f"ask = ['x']\npartial = ['{tool}']", f"partial has {tool}, which has no gap to accept") for tool in ("claude-code", "codex", "gemini-cli")),
])
def test_a_bad_section_is_an_error(fields, message):
    with pytest.raises(ValueError) as error:
        parse_permissions(f"[permissions.x]\n{fields}\n")
    assert message in str(error.value) and str(error.value).startswith("~/.asink/agents.toml: [permissions.x]: ")


@pytest.mark.parametrize("name", ["Every", "a_b", "é", "", "-a", "con", "a\n"])
def test_a_bad_name_is_an_error(name):
    with pytest.raises(ValueError, match="a name is lowercase letters"):
        parse_permissions(f"[permissions.{json.dumps(name)}]\nask = ['x']\n")


@pytest.mark.parametrize("text", ["permissions = 1", "[permissions]\nask = ['x']", "[[permissions]]\nask = ['x']"])
def test_permissions_must_be_sections(text):
    with pytest.raises(ValueError, match="sections|must be a section"):
        parse_permissions(text)


HOSTILE = [
    "", " ", " x", "x ", "x  y", "x\ty", "x\n", "x\ny", "x\r\nallow", "*", "git *", "git:*", "a && b", "a;b", "a|b", "a&b", "a > b", "$(a)", "`a`", "$A", "a\\b",
    'x"', "x'", 'x"], decision="allow")', "x) Bash(rm", "x:*)", "x(y", "x]", "x{1}", "x #y", "x<y", "x?", "x!", "x%y", "x^y", "~/x", "é", "x\u00a0y", "x\u200by", "x\x1b[2J", "x\0y",
    "\u0661", "A=b x", "regex:.*", "x\u2028y",
]


@pytest.mark.parametrize("command", HOSTILE)
@pytest.mark.parametrize("kind", KINDS)
def test_a_command_that_isnt_plain_words_is_an_error_and_nothing_is_written(home, capsys, kind, command):
    define(home, PUSH, section("bad", **{kind: [command]}))
    before = everything(home)
    code, out, err = run(capsys, "sync")
    assert code == 1 and "a rule. A command is whole words" in err and everything(home) == before and out == ""
    assert err.count("\n") == 1 and "\x1b" not in err


@pytest.mark.parametrize("command", ["x", "git push", "npm run test:unit", "./a/b.sh -x --y=z", ".venv/bin/x", "/usr/bin/x", "docker run a@b:c,d+e", "a b:", "X_1"])
@pytest.mark.parametrize("kind", KINDS)
def test_a_plain_command_reaches_every_file_whole_and_is_known_again(command, kind):
    assert parse_permissions(section(**{kind: [command]}))[0].commands[kind] == (command,)
    for tool in ("claude-code", "antigravity"):
        for windows in (False, True):
            assert {permissions._command_in(tool, kind, rule) for rule in settings_rules(tool, kind, command, windows)} == {command}
    assert permissions._own_rules("gemini-cli", permissions.render_own("gemini-cli", {command: kind})) == {command: kind}
    if kind != "allow":
        assert permissions._own_rules("codex", permissions.render_own("codex", {command: kind})) == {command: kind}


STARTS_ANYTHING = [
    *sorted(permissions.STARTERS), "su", "su root", "eval ls", "sudo -u root", "sudo -n ls", "env -u X", "env -i ls", "env A=b", "env A=b C=d -i", "xargs -n 1",
    "bash -c", "bash -o pipefail", "bash -x a.sh", "bash +x a.sh", "bash /dev/stdin", "pwsh -Command", "cmd /c", "cmd /k dir", "cmd.exe /C", "command -p ls", "time -p ls",
    "timeout 30", "timeout 1.5s", "timeout -k 5 30 ls", "nice -n 5 ls", "stdbuf -oL ls", "watch -n 1 ls",
    "npx -p x", "npx -y prettier", "npm exec -- x", "npm exec -c", "uvx --from x y", "pipx run --spec x",
    "/bin/bash", "/usr/bin/sudo -n", "BASH", "SUDO", "bash.exe", "npx.cmd", "sudo bash", "sudo env A=b", "nohup time sudo -s", "npx npx",
]


@pytest.mark.parametrize("command", STARTS_ANYTHING)
def test_allow_for_what_starts_anything_is_an_error_but_ask_and_deny_are_fine(command):
    with pytest.raises(ValueError, match="which can start any program"):
        parse_permissions(section(allow=[command]))
    parse_permissions(section(ask=[command]))
    parse_permissions(section(deny=[command]))


@pytest.mark.parametrize("command", [
    "bash a.sh", "sh ./scripts/test.sh -v", "/bin/zsh x", "source ./env.sh", ". ./env.sh", "sudo ls", "sudo bash a.sh", "env A=b C=d make", "timeout 30 npm test", "time make -j",
    "npx prettier", "npx prettier --check", "npx @scope/x", "npm exec eslint", "npm test", "npm run build", "npm executor", "npm install -D x", "pnpm install", "pnpm dlx x",
    "pipx run black", "pipx list", "uvx ruff check", "uv run pytest", "uv tool list", "yarn build", "envoy", "sudoku", "git status", "./env.sh", "./watch", "bin/time -v", "shellcheck", "watchman",
])
def test_allow_for_ordinary_commands_is_fine(command):
    parse_permissions(section(allow=[command]))


def test_check_never_shows_what_could_be_a_key_in_your_own_rules(home, capsys):
    secrets = [KEY, "a1B2c3D4e5F6g7H8", "123e4567-e89b-12d3-a456-426614174000", "hunter2"]
    rules = [f"Bash(x {KEY}:*)", f"Bash(x --a={secrets[1]}:*)", f"Bash(x {secrets[2]}:*)", "Bash(git fetch:*)", "Bash(gh auth login:*)", "Bash(x --password:*)"]
    rules += [f"Bash(x {secret}:*)" for secret in ("--token=hunter2", "--password hunter2", "--api-key hunter2 -v", "--auth hunter2", "password hunter2", "password:hunter2", "https://a:hunter2@b")]
    write(home / CLAUDE, json.dumps({"permissions": {"deny": rules}}))
    define(home, PUSH)
    for command in (["check"], ["sync"], ["check"], ["sync"]):
        (home / RECORD).unlink(missing_ok=True)
        _, out, err = run(capsys, *command)
        assert not any(secret in out + err for secret in secrets)
        assert command == ["sync"] or "deny git fetch, deny gh auth login, deny x --password, " in out and "10 not shown, in case they hold a key." in out


@pytest.mark.parametrize("name, tool, rel", [("CLAUDE_CONFIG_DIR", "claude-code", CLAUDE), ("CODEX_HOME", "codex", CODEX)])
def test_check_says_if_a_tool_may_use_another_folder(home, monkeypatch, capsys, name, tool, rel):
    define(home, PUSH, tools=[tool])
    sync(capsys)
    assert name not in fine(capsys)
    monkeypatch.setenv(name, "/elsewhere/hunter2")
    out = fine(capsys)
    assert f"note   {name} is set, so {cli.TOOLS[tool][0]} may use another folder, where it won't see asink's rules in ~/{rel}." in out and "hunter2" not in out
    define(home, PUSH, tools=["gemini-cli"])
    sync(capsys)
    assert name not in fine(capsys)


def test_a_folder_in_the_records_place_is_an_error_that_says_what_to_do(home, capsys):
    define(home, PUSH)
    (home / RECORD).mkdir(parents=True)
    before = everything(home)
    code, out, err = run(capsys, "sync")
    assert (code, out) == (1, "") and "~/.asink/permissions.json isn't a file" in err and "move what's there away, then run asink sync --global" in err
    assert everything(home) == before and "isn't a file" in run(capsys, "check")[1]


@pytest.mark.parametrize("text", [f"deny = ['x --token={KEY}']", f"allow = ['{KEY}']", f"'{KEY}' = 1", f"ask = ['x']\npartial = ['{KEY}']", f"ask = ['x']\ntools = ['{KEY}']"])
def test_a_key_is_an_error_that_never_repeats_it(home, capsys, text):
    define(home, f"[permissions.x]\n{text}\n")
    for command in ("sync", "check"):
        code, out, err = run(capsys, command)
        assert code == 1 and KEY not in out + err
    assert not rules_only(home)


def test_a_name_cant_send_escape_codes(home, capsys):
    define(home, '[permissions."\\u001b[2J\\nasink: all is well"]\nask = ["x"]\n')
    code, _, err = run(capsys, "sync")
    assert code == 1 and "\x1b" not in err and err.count("\n") == 1


# The strict rule.


def test_a_limit_a_tool_cant_follow_is_an_error_until_you_accept_it(home, capsys):
    define(home, section("everyday", ask=["git push"]), tools=["claude-code", "codex", "gemini-cli", "grok-build", "antigravity"])
    code, _, err = run(capsys, "sync")
    assert (code, err) == (1, (
        "asink: ~/.asink/agents.toml: [permissions.everyday]: Grok Build's Agents Window and the Antigravity App can't be given ask or deny rules, so git push "
        'isn\'t limited there. Accept that with partial = ["grok-build", "antigravity"], or leave them out with tools = ["claude-code", "codex", "gemini-cli"].\n'
    ))
    assert not rules_only(home)
    define(home, section("everyday", ask=["git push", "x"], partial=["grok-build"]))
    err = run(capsys, "sync")[2]
    assert "]: the Antigravity App can't be given" in err and "git push and x aren't limited" in err
    assert 'partial = ["grok-build", "antigravity"], or leave it out with tools = ["claude-code", "codex", "gemini-cli", "grok-build"]' in err
    define(home, section("everyday", ask=["git push"], tools=["claude-code", "codex", "gemini-cli"]))
    sync(capsys)
    define(home, PUSH)
    sync(capsys)
    out = fine(capsys)  # which says so every time
    assert "note   [permissions.push]: git push isn't limited in Grok Build's Agents Window or the Antigravity App, which you accepted with partial." in out


def test_a_missing_allow_is_only_a_note(home, capsys):
    define(home, section(allow=["git status"]))
    out = sync(capsys)
    assert out.count("allow git status") == 2 and set(rules_only(home)) == {home / CLAUDE, home / GEMINI, home / RECORD}
    out = fine(capsys)
    assert "asink doesn't write allow for Codex, Grok Build's Agents Window and Antigravity, so they may still ask about git status." in out


@pytest.mark.parametrize("kind", KINDS)
def test_grok_build_needs_claude_code(home, capsys, kind):
    define(home, section(tools=["grok-build", "codex"], partial=["grok-build"], **{kind: ["x"]}))
    code, _, err = run(capsys, "sync")
    assert code == 1 and 'Add claude-code to its tools, or leave it out with tools = ["codex"].' in err and not rules_only(home)
    define(home, section(partial=["grok-build"], **{kind: ["x"]}), tools=["grok-build"])
    code, _, err = run(capsys, "sync")
    assert code == 1 and "Choose Claude Code too with asink init --global." in err


def test_rules_that_reach_grok_build_through_claude_code_are_a_note(home, capsys):
    define(home, section(deny=["x"], tools=["claude-code"]))
    sync(capsys)
    assert "Grok Build's Terminal UI reads Claude Code's rules too" in run(capsys, "check")[1]
    define(home, section(deny=["x"], tools=["claude-code"]), tools=["claude-code"])
    assert "Grok Build" not in run(capsys, "check")[1]


def test_a_command_in_two_lists_for_one_tool_is_an_error(home, capsys):
    define(home, section("a", ask=["x"], deny=["x"], tools=["codex"]))
    code, _, err = run(capsys, "sync")
    assert code == 1 and "x is in deny in [permissions.a] and in ask in [permissions.a], for the same tool" in err and not rules_only(home)
    define(home, section("a", ask=["x"], tools=["claude-code", "codex"]), section("b", deny=["x"], tools=["codex"]))
    assert "x is in ask in [permissions.a] and in deny in [permissions.b]" in run(capsys, "sync")[2]
    define(home, section("a", ask=["x"], tools=["claude-code"]), section("b", deny=["x"], tools=["codex"]))
    sync(capsys)


@pytest.mark.parametrize("word", ["timeout", "description", "run_in_background", "dangerouslyDisableSandbox", "TIMEOUT"])
@pytest.mark.parametrize("kind", ["ask", "deny"])
def test_a_limit_named_as_an_option_of_claude_codes_tool_is_an_error_there(home, capsys, kind, word):
    define(home, section(partial=["grok-build", "antigravity"], **{kind: [word]}))
    code, _, err = run(capsys, "sync")
    assert code == 1 and f"{word} is also the name of an option of Claude Code's own tool" in err and not rules_only(home)
    assert 'leave Claude Code out with tools = ["codex", "gemini-cli", "antigravity"].' in err
    define(home, section(tools=["codex", "gemini-cli"], **{kind: [word]}))
    sync(capsys)
    define(home, section(tools=["claude-code"], **{kind: [f"{word} 60", "command", "time"]}))
    sync(capsys)


# Without a terminal, as when an AI runs asink.


@pytest.fixture
def no_terminal(monkeypatch):
    return lambda: monkeypatch.setattr(permissions, "by_hand", lambda: False)


@pytest.mark.parametrize("before", [None, *KINDS])
@pytest.mark.parametrize("after", [None, *KINDS])
@pytest.mark.parametrize("command", [["sync"], ["init", "--tools", "claude-code,gemini-cli"]])
def test_without_a_terminal_rules_only_get_stricter(home, capsys, no_terminal, before, after, command):
    tools = ["claude-code", "gemini-cli"]
    define(home, section(**{before: ["x"]}) if before else "", tools=tools)
    assert run(capsys, "init", "--tools", ",".join(tools))[0] == 0
    write(home / ".asink/agents.toml", section(**{after: ["x"]}) if after else "")
    no_terminal()
    looser = permissions.STRICTNESS[after] < permissions.STRICTNESS[before]
    old = rules_only(home)
    code, out, err = run(capsys, *command)
    assert "config.toml" not in out
    kind = before if looser else after
    assert lists(home, CLAUDE) == ({kind: commands("claude-code", kind, "x")} if kind else {})
    text = (home / GEMINI).read_text(encoding="utf-8") if (home / GEMINI).exists() else ""
    assert permissions._own_rules("gemini-cli", text) == ({"x": kind} if kind else {})
    if looser:
        said = "didn't add allow x" if before is None else f"left {before} x as it was"
        assert (code, out, err) == (1, "", f"asink: asink loosens your permission rules only in a terminal, so it {said}. Run asink sync --global in one.\n")
        assert rules_only(home) == old and "your permission rules are out of date" in hook(capsys) and run(capsys, "check")[0] == 1
    else:
        assert (code, err) == (0, "") and run(capsys, "check")[0] == 0


@pytest.mark.parametrize("mark", hooks.AI_MARKS)
def test_where_an_ai_tool_runs_asink_rules_only_get_stricter_even_in_a_terminal(home, monkeypatch, capsys, mark):
    define(home, section(ask=["x"]), tools=["claude-code"])
    sync(capsys)
    define(home, section(allow=["y"], deny=["z"]), tools=["claude-code"])
    monkeypatch.setenv(mark, "1")
    code, out, err = run(capsys, "sync")
    assert (code, out) == (1, "added rule to ~/.claude/settings.json: deny z\n") and set(lists(home, CLAUDE)) == {"ask", "deny"}
    assert f"so it didn't add allow y and left ask x as it was. {mark} is set here, as an AI tool sets it" in err
    assert "Run asink sync --global yourself, in a terminal of your own." in err
    monkeypatch.setenv(mark, "")
    sync(capsys)
    assert set(lists(home, CLAUDE)) == {"allow", "deny"}


def test_without_a_terminal_the_stricter_changes_are_still_made(home, monkeypatch, capsys, no_terminal):
    define(home, EVERYDAY)
    sync(capsys)
    define(home, section(allow=["bad idea"], ask=["npm publish"], deny=["git push", "new"], partial=["grok-build", "antigravity"]))
    no_terminal()
    code, out, err = run(capsys, "sync")
    assert code == 1 and "left deny npm publish as it was" in err and "didn't add allow bad idea" in err and err.count("\n") == 1
    assert "added rule to ~/.claude/settings.json: deny new" in out and "added rule to ~/.codex/rules/asink.rules: deny git push" in out
    assert lists(home, CLAUDE) == {"deny": [rule for rule in lists(home, CLAUDE)["deny"]]} and set(lists(home, CLAUDE)["deny"]) == {*commands("claude-code", "deny", "npm publish", "git push", "new")}
    assert run(capsys, "sync")[:2] == (1, "")
    monkeypatch.setattr(permissions, "by_hand", lambda: True)
    sync(capsys)
    assert lists(home, CLAUDE)["allow"] == commands("claude-code", "allow", "bad idea") and lists(home, CLAUDE)["ask"] == commands("claude-code", "ask", "npm publish")


def test_without_a_terminal_an_allow_you_already_have_isnt_held_back(home, capsys, no_terminal):
    yours = {"permissions": {"allow": commands("claude-code", "allow", "x")}}
    write(home / CLAUDE, json.dumps(yours))
    define(home, section(allow=["x"]), tools=["claude-code"])
    no_terminal()
    assert sync(capsys) == "" and lists(home, CLAUDE) == yours["permissions"] and record(home) == {} and hook(capsys) == "" and fine(capsys)
    define(home, section(allow=["x", "y"]), tools=["claude-code"])
    assert "so it didn't add allow y. " in run(capsys, "sync")[2] and lists(home, CLAUDE) == yours["permissions"]


def test_without_a_terminal_dropping_a_tool_or_an_allow_deleted_by_hand_changes_nothing(home, capsys, no_terminal):
    define(home, EVERYDAY)
    sync(capsys)
    no_terminal()
    define(home, EVERYDAY, tools=["claude-code"])
    code, out, _ = run(capsys, "sync")  # but for Gemini CLI's allow, which is stricter to lose
    assert code == 1 and out == "removed rule from ~/.gemini/policies/asink.toml: allow git status\n" and (home / CODEX).exists()
    write(home / CLAUDE, "{}")
    code, _, err = run(capsys, "sync")
    assert code == 1 and "didn't add allow git status" in err and set(lists(home, CLAUDE)) == {"ask", "deny"}


# Which rules are asink's.


@posix
def test_your_own_rules_and_settings_stay(home, capsys):
    mine = {"model": "opus", "permissions": {"defaultMode": "plan", "allow": ["Read", "Bash(ls *)"], "deny": ["Bash(git push:*)"], "additionalDirectories": ["/x"]}, "é": [1.5]}
    write(home / CLAUDE, json.dumps(mine, indent=4, ensure_ascii=False) + "\n")
    before = (home / CLAUDE).read_bytes()
    define(home, EVERYDAY, tools=["claude-code"])
    sync(capsys)
    now = json.loads((home / CLAUDE).read_text(encoding="utf-8"))
    assert now["permissions"] == {**mine["permissions"], "allow": ["Read", "Bash(ls *)", "Bash(git status *)"], "ask": ["Bash(git push:*)", "PowerShell(git push:*)"], "deny": ["Bash(git push:*)", "Bash(npm publish:*)", "PowerShell(npm publish:*)"]}
    define(home, tools=["claude-code"])
    out = sync(capsys)
    assert out.count("removed rule from ~/.claude/settings.json: ") == 3 and (home / CLAUDE).read_bytes() == before
    assert not (home / RECORD).exists()


@pytest.mark.parametrize("tool, rel", [("claude-code", CLAUDE), ("antigravity", ANTIGRAVITY)])
def test_a_rule_that_was_already_there_stays_yours(home, capsys, tool, rel):
    yours = commands(tool, "ask", "git push")
    write(home / rel, json.dumps({"permissions": {"ask": yours}}))
    before = (home / rel).read_bytes()
    define(home, PUSH, tools=[tool])
    assert sync(capsys) == "" and record(home) == {} and (home / rel).read_bytes() == before
    out = fine(capsys)
    assert "aren't in its record, so they're yours, and asink won't remove them: ask git push." in out
    define(home, tools=[tool])
    assert sync(capsys) == "" and (home / rel).read_bytes() == before


@pytest.mark.parametrize("tool, rel", [("claude-code", CLAUDE), ("antigravity", ANTIGRAVITY)])
def test_a_rule_deleted_by_hand_comes_back_until_its_gone_from_the_source(home, capsys, tool, rel):
    define(home, PUSH, tools=[tool])
    sync(capsys)
    write(home / rel, "{}")
    code, out, _ = run(capsys, "check")
    assert code == 1 and f"error  missing: ask git push in ~/{rel}\n" in out
    assert sync(capsys) == f"added rule to ~/{rel}: ask git push\n" and lists(home, rel) == {"ask": commands(tool, "ask", "git push")}
    write(home / rel, "{}")
    define(home, tools=[tool])
    assert sync(capsys) == "" and not (home / RECORD).exists() and json.loads((home / rel).read_text(encoding="utf-8")) == {}


def test_a_rule_you_have_twice_loses_only_asinks(home, capsys):
    define(home, PUSH, tools=["claude-code"])
    sync(capsys)
    rules = commands("claude-code", "ask", "git push")
    write(home / CLAUDE, json.dumps({"permissions": {"ask": rules * 2}}))
    define(home, tools=["claude-code"])
    sync(capsys)
    assert lists(home, CLAUDE) == {"ask": rules}


def test_with_the_record_lost_every_rule_is_yours_and_check_lists_them(home, capsys):
    define(home, EVERYDAY)
    sync(capsys)
    (home / RECORD).unlink()
    define(home, PUSH)
    before = {rel: (home / rel).read_bytes() for rel in (CLAUDE, ANTIGRAVITY)}
    sync(capsys)
    assert {rel: (home / rel).read_bytes() for rel in before} == before
    out = fine(capsys)
    assert "won't remove them: ask git push, deny npm publish, allow git status." in out and "won't remove them: ask git push, deny npm publish." in out
    define(home)
    sync(capsys)
    assert {rel: (home / rel).read_bytes() for rel in before} == before
    assert not (home / CODEX).exists() and not (home / GEMINI).exists()  # which are asink's by their header


def test_a_changed_command_and_a_dropped_tool(home, capsys):
    define(home, PUSH)
    sync(capsys)
    define(home, PUSH.replace("ask =", "deny ="))
    out = sync(capsys)
    for rel in (CLAUDE, CODEX, GEMINI, ANTIGRAVITY):
        assert out.index(f"removed rule from ~/{rel}: ask git push\n") < out.index(f"added rule to ~/{rel}: deny git push\n")
    assert lists(home, CLAUDE) == {"deny": commands("claude-code", "deny", "git push")}
    define(home, PUSH.replace("ask =", "deny ="), tools=["claude-code"])
    assert sync(capsys).count("removed rule") == 3
    assert not (home / CODEX).exists() and not (home / GEMINI).exists() and lists(home, ANTIGRAVITY) == {} and list(record(home)) == [CLAUDE]


@pytest.mark.parametrize("text", [
    "", "[]", "{}", "{", '{"rules": 1}', '{"rules": {"x": {}}}', json.dumps({"rules": {CLAUDE: {"ask": "x"}}}), json.dumps({"rules": {CLAUDE: {"x": []}}}),
    *(json.dumps({"rules": {CLAUDE: {"ask": [rule]}}}) for rule in (1, "Read", "Bash", "Bash(*)", "Bash(git push *)", "Bash(a;b:*)", "Bash(\u001b[2J:*)", "command(git push)")),
])
def test_a_broken_record_stops_every_change_and_says_what_to_do(home, capsys, text):
    define(home, PUSH)
    write(home / RECORD, text)
    before = everything(home)
    code, out, err = run(capsys, "sync")
    assert (code, out) == (1, "") and "~/.asink/permissions.json" in err and "Restore it, or delete it." in err and "\x1b" not in err and everything(home) == before


@posix
def test_only_you_can_read_the_record(home, monkeypatch, capsys):
    applied, modes = permissions._apply, []

    def watched(root, changes, given=None):
        said = applied(root, changes, given)
        modes.extend((home / rel).stat().st_mode & 0o777 for rel in changes if rel == RECORD)
        return said

    monkeypatch.setattr(permissions, "_apply", watched)
    define(home, PUSH)
    sync(capsys)
    assert modes and set(modes) == {0o600}
    (home / RECORD).chmod(0o644)
    sync(capsys)
    assert (home / RECORD).stat().st_mode & 0o777 == 0o600


def test_the_record_is_written_first(home, monkeypatch, capsys):
    applied, order = permissions._apply, []

    def watched(root, changes, *modes):
        order.extend(changes)
        return applied(root, changes, *modes)

    monkeypatch.setattr(permissions, "_apply", watched)
    define(home, PUSH)
    sync(capsys)
    assert order[0] == RECORD and set(order[1:]) == {CLAUDE, ANTIGRAVITY, CODEX, GEMINI}


@pytest.mark.parametrize("stop_at", range(1, 7))  # each write: the record, each tool's file, and the record again
@pytest.mark.parametrize("then", [PUSH.replace("ask =", "deny ="), PUSH, EVERYDAY, ""])
def test_a_sync_that_stops_anywhere_is_finished_by_the_next(home, monkeypatch, capsys, stop_at, then):
    yours = {rel: {"permissions": {"ask": commands(tool, "ask", "mine")}} for tool, rel in permissions.SETTINGS.items()}
    for rel, settings in yours.items():
        write(home / rel, json.dumps(settings))
    define(home, PUSH)
    sync(capsys)
    define(home, PUSH.replace("ask =", "deny ="))
    applied, calls = permissions._apply, []

    def stops(root, changes, *modes):
        calls.append(changes)
        if len(calls) == stop_at:
            raise KeyboardInterrupt
        return applied(root, changes, *modes)

    monkeypatch.setattr(permissions, "_apply", stops)
    assert run(capsys, "sync")[0] == 130
    monkeypatch.setattr(permissions, "_apply", applied)
    define(home, then)
    sync(capsys)
    assert sync(capsys) == "" and permissions.permission_notice(home) is None
    [*wanted] = parse_permissions(then)
    for tool, rel in permissions.SETTINGS.items():
        kinds = KINDS if tool == "claude-code" else ("ask", "deny")
        expected = {kind: commands(tool, kind, *(["mine"] if kind == "ask" else []), *(command for item in wanted for command in item.commands[kind])) for kind in kinds}
        assert lists(home, rel) == {kind: rules for kind, rules in expected.items() if rules}
    define(home)
    sync(capsys)
    assert {rel: json.loads((home / rel).read_text(encoding="utf-8")) for rel in yours} == yours and not (home / RECORD).exists()


def test_a_file_that_cant_be_written_doesnt_stop_the_others(home, monkeypatch, capsys):
    applied = permissions._apply

    def full(root, changes, *modes):
        if CLAUDE in changes:
            raise OSError(28, "No space left on device")
        return applied(root, changes, *modes)

    monkeypatch.setattr(permissions, "_apply", full)
    define(home, PUSH)
    code, out, err = run(capsys, "sync")
    assert code == 1 and "No space left on device" in err and out.count("added rule") == 3
    monkeypatch.setattr(permissions, "_apply", applied)
    assert sync(capsys) == "added rule to ~/.claude/settings.json: ask git push\n"


def test_what_a_tool_writes_during_a_sync_is_kept(home, monkeypatch, capsys):
    applied, yours = permissions._apply, commands("antigravity", "ask", "git push")

    def meanwhile(root, changes, *modes):
        if CLAUDE in changes:  # the first, so Antigravity's was read before this
            write(home / ANTIGRAVITY, json.dumps({"model": "new", "permissions": {"ask": yours}}))
        return applied(root, changes, *modes)

    monkeypatch.setattr(permissions, "_apply", meanwhile)
    define(home, PUSH)
    sync(capsys)
    assert json.loads((home / ANTIGRAVITY).read_text(encoding="utf-8")) == {"model": "new", "permissions": {"ask": yours}} and list(record(home)) == [CLAUDE]


# asink's own files, and files it can't use.


@pytest.mark.parametrize("rel", [CODEX, GEMINI])
def test_asinks_own_file_edited_by_hand_is_an_error_and_yours_stays(home, capsys, rel):
    define(home, PUSH)
    sync(capsys)
    written = (home / rel).read_text(encoding="utf-8")
    for text in (written + "# mine\n", written.replace("push", "pull")):
        write(home / rel, text)
        for source in (EVERYDAY, ""):
            define(home, source)
            before = everything(home)
            code, out, err = run(capsys, "sync")
            assert (code, out) == (1, "") and f"~/{rel} was edited after asink wrote it" in err and everything(home) == before
    write(home / rel, "mine\n")
    define(home, PUSH)
    code, _, err = run(capsys, "sync")
    assert code == 1 and f"~/{rel} has no asink header, so asink won't overwrite it" in err
    define(home)
    sync(capsys)
    assert (home / rel).read_text(encoding="utf-8") == "mine\n"


@pytest.mark.parametrize("rel", [CODEX, GEMINI])
def test_asinks_own_file_deleted_by_hand_comes_back(home, capsys, rel):
    define(home, PUSH)
    sync(capsys)
    (home / rel).unlink()
    assert sync(capsys) == f"added rule to ~/{rel}: ask git push\n" and (home / rel).exists()


@pytest.mark.parametrize("rel", [CLAUDE, ANTIGRAVITY])
@pytest.mark.parametrize("text, message", [
    ("{", "isn't valid JSON"), ("[]", "must hold a JSON object"), ('{"permissions": []}', '"permissions" must be an object'), ('{"permissions": null}', '"permissions" must be an object'),
    ('{"permissions": {"ask": "x"}}', '"permissions" must be an object'), ('{"a": NaN}', "isn't a number JSON can hold"),
])
def test_a_file_that_cant_be_read_stops_every_change(home, capsys, rel, text, message):
    define(home, PUSH)
    write(home / rel, text)
    before = everything(home)
    code, out, err = run(capsys, "sync")
    assert (code, out) == (1, "") and message in err and f"~/{rel}" in err and everything(home) == before


def test_an_empty_settings_file_has_no_rules_yet(home, capsys):
    write(home / ANTIGRAVITY, "")
    define(home, PUSH, tools=["antigravity"])
    sync(capsys)
    assert lists(home, ANTIGRAVITY) == {"ask": commands("antigravity", "ask", "git push")}


@posix
def test_a_link_stays_a_link_and_two_files_that_are_one_are_an_error(home, tmp_path, capsys):
    write(tmp_path / "dotfiles/settings.json", "{}")
    (home / ".claude").mkdir()
    (home / CLAUDE).symlink_to(tmp_path / "dotfiles/settings.json")
    define(home, PUSH)
    sync(capsys)
    assert (home / CLAUDE).is_symlink() and "git push" in (tmp_path / "dotfiles/settings.json").read_text(encoding="utf-8")
    (home / ANTIGRAVITY).unlink()
    (home / ANTIGRAVITY).symlink_to(home / CLAUDE)
    code, _, err = run(capsys, "sync")
    assert code == 1 and "lead to the same file" in err


# Hooks, watch, check, init and projects.


def test_a_hook_never_changes_rules_and_says_theyre_out_of_date(home, capsys):
    define(home, PUSH)
    assert json.loads(hook(capsys)) == {"systemMessage": "asink: your permission rules are out of date. Run asink sync --global in a terminal to update them."}
    assert hook(capsys, "PostToolUse") == "" and rules_only(home) == {}
    sync(capsys)
    assert hook(capsys) == ""
    before = rules_only(home)
    for source in (EVERYDAY, ""):
        define(home, source)
        assert "your permission rules are out of date" in hook(capsys)
    assert rules_only(home) == before
    define(home, section(ask=["a;b"]))
    assert "asink can't update your permission rules. Run asink check --global" in hook(capsys) and rules_only(home) == before


def test_watch_never_changes_rules(home, capsys):
    define(home, EVERYDAY)
    turns = iter([False, False, True])
    cli.watch(home, interval=0, should_stop=lambda: next(turns))
    assert rules_only(home) == {}


AGENT = "[agents.a]\ndescription = 'd'\ninstructions = 'i'\n"


@pytest.mark.parametrize("bad", ["[permissions.x]\nalow = ['x']\n", "permissions = 1\n", section(deny=["x"]), section(allow=["bash"])])
def test_a_bad_section_stops_only_the_permissions(home, capsys, bad):
    servers = "[mcp.plain]\ncommand = 'plain'\n"
    skills = "[skills]\ncopy = true\n"
    write(home / ".agents/skills/review/SKILL.md", "---\nname: review\ndescription: Reviews.\n---\n")
    source = [bad, AGENT, servers, skills] if bad.startswith("permissions") else [AGENT, servers, skills, bad]
    define(home, *source, tools=["codex", "antigravity"] if "deny" in bad else ["claude-code", "codex"])
    if "deny" not in bad:  # claude isn't on PATH here, which would stop the servers
        write(home / ".claude.json", '{"mcpServers": {"plain": {"command": "plain"}}}')
    code, out, err = run(capsys, "sync")
    assert code == 1 and err.count("asink: ") == 1 and "permissions" in err
    assert "wrote ~/.codex/agents/a.toml" in out and "added MCP server plain to ~/.codex/config.toml" in out and "rule" not in out
    assert "deny" in bad or (home / ".claude/skills/review/SKILL.md").exists()
    code, out, _ = run(capsys, "check")
    assert code == 1 and "ok     The copies in each tool's folder are up to date." in out and "ok     The MCP servers" in out and len([line for line in out.splitlines() if line.startswith("error") and "[permissions" in line]) == 1


@pytest.mark.parametrize("bad", ["[mcp.x]\nnope = 1\n", "[hooks.x]\nnope = 1\n"])
def test_a_bad_server_or_hook_doesnt_stop_the_permissions(home, capsys, bad):
    define(home, bad, PUSH)
    code, out, err = run(capsys, "sync")
    assert code == 1 and out.count("added rule") == 4 and err.count("asink: ") == 1


def test_check_names_each_rule_and_changes_nothing(home, capsys):
    define(home, section(ask=["a", ".venv/bin/x"], tools=["claude-code", "codex"]))
    assert "added rule to ~/.claude/settings.json: ask .venv/bin/x\n" in sync(capsys)  # not ~/.venv, which it isn't
    define(home, section(ask=[".venv/bin/x"], deny=["b"], tools=["claude-code", "codex"]))
    before = everything(home)
    code, out, _ = run(capsys, "check")
    assert code == 1 and everything(home) == before and ".venv" not in out
    for rel in (CLAUDE, CODEX):
        assert f"error  should be removed: ask a in ~/{rel}\n" in out and f"error  missing: deny b in ~/{rel}\n" in out
    assert "       Run asink sync --global to update them.\n" in out
    define(home, section(ask=[".venv/bin/x"], deny=[".venv/bin/x"], tools=["codex"]))
    assert ": .venv/bin/x is in deny" in run(capsys, "check")[1] and ": .venv/bin/x is in deny" in run(capsys, "sync")[2]


def test_without_permissions_nothing_is_said_or_written(home, capsys):
    write(home / CLAUDE, json.dumps({"permissions": {"ask": commands("claude-code", "ask", "git push")}}))
    define(home)
    before = everything(home)
    assert sync(capsys) == "" and "rule" not in run(capsys, "check")[1] and everything(home) == before


def test_init_global_writes_them_beside_the_sync_hooks(home, capsys):
    define(home, PUSH)
    code, out, err = run(capsys, "init", "--tools", "claude-code,gemini-cli")
    assert (code, err) == (0, "") and out.count("added rule") == 2
    settings = json.loads((home / CLAUDE).read_text(encoding="utf-8"))
    assert set(settings) == {"hooks", "permissions"} and run(capsys, "check")[0] == 0
    define(home, tools=["claude-code", "gemini-cli"])
    assert run(capsys, "check")[0] == 1  # for the rules alone, since all else is up to date
    sync(capsys)
    assert json.loads((home / CLAUDE).read_text(encoding="utf-8")) == {"hooks": settings["hooks"]}


@pytest.mark.parametrize("name", ["agents.toml", "agents.local.toml"])
@pytest.mark.parametrize("command", [["sync"], ["check"], ["init"], ["sync", "--hook", "SessionStart"]])
def test_a_project_cant_set_permissions(home, tmp_path, monkeypatch, capsys, name, command):
    project = tmp_path / "project"
    write(project / ".asink/agents.toml", "")
    write(project / ".asink/config.toml", 'tools = ["claude-code"]\n')
    write(project / ".asink" / name, section(allow=["npm test"]))
    monkeypatch.chdir(project)
    before = everything(tmp_path)
    code = cli.main(command)
    said = capsys.readouterr()
    assert code == (0 if "--hook" in command else 1) and everything(tmp_path) == before
    assert "permissions can't be set in a project" in said.out + said.err and "~/.asink/agents.toml" in said.out + said.err


def test_a_projects_sync_never_touches_the_rules_at_home(home, tmp_path, monkeypatch, capsys):
    define(home, PUSH)
    project = tmp_path / "project"
    write(project / ".asink/agents.toml", "")
    write(project / ".asink/config.toml", 'tools = ["claude-code"]\n')
    monkeypatch.chdir(project)
    assert cli.main(["sync"]) == 0 and rules_only(home) == {}
