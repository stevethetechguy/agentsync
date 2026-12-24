import json
import os
import re
import stat
import subprocess
import sys

import pytest
from test_asink import home, set_tools, symlink, write  # noqa: F401, home is a fixture

from asink import cli, hooks, importer, paths
from asink.cli import check, init, sync
from asink.importer import find_agents
from asink.source import parse_agents

ALL = tuple(cli.TOOLS)
SAVED = ".asink/imported"


def md(name="reviewer", fields="", text="Review it.\n", description="Reviews."):
    return f"---\nname: {name}\ndescription: {description}\n{fields and fields + chr(10)}---\n\n{text}"


def codex(name="reviewer", fields="", text="Review it.\n"):
    return f'name = "{name}"\ndescription = "Reviews."\ndeveloper_instructions = """\n{text}"""\n{fields}\n'


def project(tmp_path, files, tools=("claude-code", "codex", "gemini-cli"), source=""):
    write(tmp_path / ".asink/agents.toml", source)
    set_tools(tmp_path, *tools)
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(text.encode() if isinstance(text, str) else text)
    return tmp_path


def everything(folder):
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file() and not path.is_symlink()}


@pytest.fixture
def asked(monkeypatch):
    """Someone at a terminal, who presses enter, so what starts checked is taken. They can answer with other names, or do something first. What
    they saw is in asked["lines"], by name."""
    import questionary

    asked = {"lines": {}, "checked": [], "answer": None, "meanwhile": lambda: None}

    class Answer:
        def __init__(self, value):
            self.value = value

        def ask(self):
            return self.value

    def checkbox(message, choices, **options):
        asked["lines"] = {choice.value.agent.name: choice.title for choice in choices}
        asked["checked"] = [choice.value.agent.name for choice in choices if choice.checked]
        asked["meanwhile"]()
        if asked["answer"] is KeyboardInterrupt:
            return Answer(None)
        names = asked["checked"] if asked["answer"] is None else asked["answer"]
        return Answer([choice.value for choice in choices if choice.value.agent.name in names])

    monkeypatch.setattr(questionary, "checkbox", checkbox)
    monkeypatch.setattr(cli, "by_hand", lambda: True)
    monkeypatch.setenv("COLUMNS", "9999")  # so each line is whole
    for mark in hooks.AI_MARKS:
        monkeypatch.delenv(mark, raising=False)
    return asked


def one(tmp_path, rel, text, tools=ALL):
    """What becomes of one file: the agent, whether it starts checked, and its line, or None and why it's left out."""
    found, left = find_agents(project(tmp_path, {rel: text}, tools), list(tools))
    if not found:
        return None, False, left[0]
    assert left == []
    return found[0].agent, found[0].checked, found[0].line


# The whole of it.


def test_agents_are_imported_and_a_sync_then_changes_nothing(tmp_path, monkeypatch, capsys, asked):
    files = {
        ".claude/agents/implementer.md": md("implementer", "model: opus\ncolor: red"),
        ".codex/agents/implementer.toml": codex("implementer", 'model = "gpt-6-luna"'),
        ".claude/agents/code_review.md": md("reviewer", "tools: Read, Grep, Bash"),  # under another file name
        ".claude/agents/researcher.md": md("researcher", "tools: Read, WebSearch"),
        ".codex/agents/pr_explorer.toml": codex("pr_explorer"),
    }
    root = project(tmp_path, files, source="# mine\r\n[agents.old]\r\ndescription = 'd'\r\ninstructions = 'i'\r\n".replace("\r\n", "\n"))
    before = (root / ".asink/agents.toml").read_bytes()
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 0
    out = capsys.readouterr().out
    assert out.startswith(
        "left out  .codex/agents/pr_explorer.toml: a name is lowercase letters, digits and hyphens. Change its name to pr-explorer there, then run asink import.\n"
        "These go in .asink/agents.toml, which you commit. Leave out any you want to keep private.\n"
    )
    assert asked["checked"] == ["reviewer", "implementer"]
    assert asked["lines"] == {
        "reviewer": 'reviewer     .claude/agents/code_review.md: can = ["shell"], so not in Codex',
        "implementer": "implementer  .claude/agents/implementer.md, .codex/agents/implementer.toml: without color",
        "researcher": 'researcher   .claude/agents/researcher.md: would also get WebFetch; can = ["web"], so not in Codex',
    }
    assert out.endswith("Your originals are in .asink/imported/. Delete it once the new copies work for you.\n")
    # Each original is saved as it was, and is gone from the tool's folder if its copy has another name.
    now = everything(root)
    for rel in [*files][:3]:
        assert now[f"{SAVED}/{rel}"] == files[rel].encode()
        assert f"saved   {SAVED}/{rel}\n" in out
    assert now[f"{SAVED}/.gitignore"] == b"*\n"
    assert ".claude/agents/code_review.md" not in now and "removed .claude/agents/code_review.md\n" in out
    assert [now[rel] for rel in [*files][3:]] == [files[rel].encode() for rel in [*files][3:]]  # not chosen, and left out
    # agents.toml keeps every byte it had, and the copies are up to date.
    assert now[".asink/agents.toml"].startswith(before)
    old, reviewer, implementer = parse_agents(now[".asink/agents.toml"].decode())
    assert (reviewer.can, reviewer.tools, reviewer.instructions) == (("shell",), ("claude-code", "gemini-cli"), "Review it.\n")
    assert (implementer.model, implementer.tools, implementer.limited) == ({"claude-code": "opus", "codex": "gpt-6-luna"}, (), False)
    assert sync(root) == check(root) == []


def test_home_agents_are_imported_with_global_and_no_line_about_committing(home, tmp_path, monkeypatch, capsys, asked):
    project(home, {".gemini/config/agents/reviewer.md": md()}, ("claude-code", "antigravity"), "[mcp.docs]\nurl = 'https://example.com'\n")
    here = project(tmp_path / "here", {".claude/agents/other.md": md("other")})
    monkeypatch.chdir(here)
    before = everything(here)
    assert cli.main(["import", "--global"]) == 0
    out = capsys.readouterr().out
    assert "saved   ~/.asink/imported/.gemini/config/agents/reviewer.md\n" in out and "commit" not in out
    assert "Your originals are in ~/.asink/imported/." in out
    assert everything(here) == before and [*asked["lines"]] == ["reviewer"]
    assert (home / ".claude/agents/reviewer.md").exists() and check(home) == []


def test_nothing_to_import(tmp_path, monkeypatch, capsys, asked):
    root = project(tmp_path, {}, source="[agents.a]\ndescription = 'd'\ninstructions = 'i'\n")
    sync(root)
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 0
    assert capsys.readouterr().out == "asink found no agents to import.\n"


@pytest.mark.parametrize("answer, code", [([], 0), (KeyboardInterrupt, 130)])
def test_nothing_changes_unless_you_choose(tmp_path, monkeypatch, asked, answer, code):
    root = project(tmp_path, {".claude/agents/a.md": md("a")})
    before = everything(root)
    asked["answer"] = answer
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == code
    assert everything(root) == before


@pytest.mark.parametrize("mark", [None, *hooks.AI_MARKS])
def test_only_a_person_can_import(tmp_path, monkeypatch, capsys, asked, mark):
    root = project(tmp_path, {".claude/agents/a.md": md("a"), ".claude/agents/b.md": md("b", "maxTurns: 3")})
    before = everything(root)
    monkeypatch.chdir(root)
    if mark:
        monkeypatch.setenv(mark, "1")
    else:
        monkeypatch.setattr(cli, "by_hand", lambda: False)
    assert cli.main(["import"]) == 1
    out, err = capsys.readouterr()
    assert out == "[x] a  .claude/agents/a.md\n[ ] b  .claude/agents/b.md: would lose maxTurns\n"
    assert "nothing changed" in err and (mark is None or f"{mark} is set here" in err)
    assert everything(root) == before and asked["lines"] == {}


def test_a_long_line_is_folded_so_the_terminal_cant_cut_what_would_be_lost(tmp_path, monkeypatch, asked):
    root = project(tmp_path, {CLAUDE: md(fields="tools: Read, WebFetch\nmaxTurns: 3\nisolation: worktree\ndisallowedTools: Write")})
    monkeypatch.setenv("COLUMNS", "60")
    monkeypatch.chdir(root)
    cli.main(["import"])
    line = asked["lines"]["reviewer"]
    assert max(map(len, line.split("\n"))) <= 52  # questionary puts 7 characters before each
    assert "would also get WebSearch; would lose maxTurns, isolation, disallowedTools" in re.sub(r"\n +", " ", line)


def test_init_ends_with_a_note(tmp_path, monkeypatch, capsys):
    root = project(tmp_path, {".claude/agents/a.md": md("a"), ".claude/agents/README.md": "# Ours\n"})
    monkeypatch.chdir(root)
    assert cli.main(["init"]) == 0
    assert capsys.readouterr().out.endswith("Found 1 agent that asink didn't make. To bring it in, run asink import.\n")
    write(root / ".claude/agents/b.md", md("b"))
    assert cli.main(["init"]) == 0
    assert capsys.readouterr().out == "Found 2 agents that asink didn't make. To bring them in, run asink import.\n"
    monkeypatch.setattr(importer, "MOST_FILES", 1)  # what stops an import doesn't stop init
    assert cli.main(["init"]) == 0
    assert capsys.readouterr().out == ""


def test_import_does_not_load_the_checkbox_library_outside_a_terminal(tmp_path):
    root = project(tmp_path, {".claude/agents/a.md": md("a")})
    code = "import sys; from asink import cli; cli.main(['import']); print('questionary' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL)
    assert result.stdout.strip().endswith("False")


# What each field becomes, by what the real tools do (IT1 to IT3).

CLAUDE, GEMINI, CURSOR, GROK, ANTIGRAVITY = (f".{folder}/agents/reviewer.md" for folder in ("claude", "gemini", "cursor", "grok", "agents"))


@pytest.mark.parametrize("rel, fields, can, mcp", [
    (CLAUDE, "", None, None),
    (CLAUDE, 'tools: "*"', None, None),
    (CLAUDE, 'tools: ["*"]', None, None),
    (GEMINI, "tools:\n  - '*'", None, None),
    (CLAUDE, "tools: Read", (), None),
    (CLAUDE, "tools: Read, Grep, Glob", (), None),
    (CLAUDE, "tools: Read Bash", ("shell",), None),  # Claude Code splits at spaces too
    (CLAUDE, "tools: [Read, Edit, Bash]", ("edit", "shell"), None),
    (CLAUDE, "tools:\n- Read\n- Write, WebFetch\n- WebSearch", ("edit", "web"), None),
    (CLAUDE, "tools: Read, Bash, PowerShell", ("shell",), None),
    (CLAUDE, "tools: Read, mcp__demo, mcp__my_app__*, mcp__my_app__one", (), ("demo", "my_app")),
    (GEMINI, "kind: local\ntools:\n  - read_file\n  - replace\n  - mcp_github_*", ("edit",), ("github",)),
])
def test_a_list_that_can_keeps_starts_checked(tmp_path, rel, fields, can, mcp):
    agent, checked, line = one(tmp_path, rel, md(fields=fields))
    assert (agent.can, agent.mcp, agent.readonly, checked) == (can, mcp, False, True)
    assert "would" not in line


@pytest.mark.parametrize("rel, fields, can, says", [
    (CLAUDE, "tools: Grep", (), "would also get Read, Glob"),
    (CLAUDE, "tools: Bash", ("shell",), "would also get Read, Grep, Glob"),
    (CLAUDE, "tools: Read, WebFetch", ("web",), "would also get WebSearch"),
    (CLAUDE, "tools: Read, MultiEdit", ("edit",), "would also get Edit, Write, NotebookEdit"),  # a name Claude Code ignores now
    (CLAUDE, "tools: Read, NotebookEdit", ("edit",), "would also get Edit, Write"),
    (CLAUDE, "tools: Read, PowerShell", ("shell",), "would also get Bash"),  # which gives nothing where there's none
    (CLAUDE, "tools: Read, Bash(git *)", ("shell",), '"Bash(git *)" already allows every command, and so would this'),
    (CLAUDE, "tools: Bash(git *, touch *), Read", ("shell",), '"Bash(git *, touch *)" already allows every command'),
    (CLAUDE, "tools: Read(./src/**)", (), '"Read(./src/**)" already allows every file'),
    (CLAUDE, "tools: Read, mcp__demo__alpha", (), "would also get every tool of the MCP server demo"),
    (GEMINI, "tools: [read_file, web_fetch]", ("web",), "would also get google_web_search"),
    (GEMINI, "tools: [read_file, mcp_github_search]", (), "would also get every tool of the MCP server github"),
])
def test_an_agent_that_would_get_more_starts_unchecked(tmp_path, rel, fields, can, says):
    agent, checked, line = one(tmp_path, rel, md(fields=fields))
    assert agent.can == can and not checked and says in line


@pytest.mark.parametrize("rel, field, says", [
    *((CLAUDE, field, f"would lose {field.split(':')[0]}") for field in (
        "disallowedTools: Bash", "disallowedTools: Bash(touch *)", "permissionMode: plan", "maxTurns: 3", "hooks:", "isolation: worktree", "readonly: true", "aNewField: 1",
    )),
    *((CLAUDE, field, f"{field.split(':')[0]} does nothing in Claude Code today") for field in ("Tools: Read", "allowedTools: Read", "allowed-tools: Read")),
    *((GEMINI, field, f"would lose {field.split(':')[0]}") for field in ("max_turns: 3", "timeout_mins: 3", "skills: [a]")),
    *((GROK, field, f"would lose {field.split(':')[0]}") for field in (
        "tools: Read", "isolation: worktree", "hooks:", "disallowedTools: Bash", "permissionMode: plan", "maxTurns: 1", "capabilityMode: read-only",
        "mcpInheritance: none", "ReadOnly: TRUE", "Tools: Read", "mcpServers: [a]",
    )),
    (CURSOR, "tools: Read", "would lose tools"),
    *((ANTIGRAVITY, field, f"would lose {field.split(':')[0]}") for field in ("tools: [a]", "commandExecutionPolicy: ask", "skills: [a]", "mcpServers: [a]")),
])
def test_a_field_that_may_be_a_limit_starts_unchecked(tmp_path, rel, field, says):
    _, checked, line = one(tmp_path, rel, md(fields=field))
    assert not checked and says in line


@pytest.mark.parametrize("fields, says", [
    ("features.shell_tool = false", "would lose features"),
    ('skills.config = [{ path = "x", enabled = false }]', "would lose skills"),  # they can hide some there
    *((f'{key} = "x"', f"{key} does nothing in Codex today") for key in ("mcp_servers", "approval_policy", "web_search", "sandbox_mode")),
    ('instructions = "x"', "would lose instructions"),
])
def test_codex_fields_that_may_be_limits(tmp_path, fields, says):
    agent, checked, line = one(tmp_path, ".codex/agents/reviewer.toml", codex(fields=fields))
    assert not checked and says in line and agent.instructions == "Review it.\n"


@pytest.mark.parametrize("tools, fix", [
    (ALL, 'readonly = true in .asink/agents.toml, with tools = ["claude-code", "gemini-cli", "grok-build"]'),
    (("codex",), "readonly = true in .asink/agents.toml, and choose a tool that can enforce it"),
])
def test_codexs_read_only_sandbox_says_how_to_keep_what_was_meant(tmp_path, tools, fix):
    _, checked, line = one(tmp_path, ".codex/agents/reviewer.toml", codex(fields='sandbox_mode = "read-only"'), tools)
    assert not checked and 'sandbox_mode = "read-only" does nothing in Codex today' in line and fix in line


@pytest.mark.parametrize("rel, fields, without", [
    (CLAUDE, "color: red\neffort: high\nskills:\n  - a\nmemory: user\nmcpServers: [a]", "color, effort, skills, memory, mcpServers"),
    (CLAUDE, "tools: Read, Agent(helper), TaskList, mcp__*", "Agent, TaskList, \"mcp__*\""),
    (GEMINI, "display_name: A\ntemperature: 0.2", "display_name, temperature"),
    (CURSOR, "is_background: true", "is_background"),
    (GROK, "color: red\neffort: low\nbackground: true", "color, effort, background"),
    (ANTIGRAVITY, "model: gemini-9", "its model"),
])
def test_what_an_agent_can_do_no_more_without_is_said_and_stays_checked(tmp_path, rel, fields, without):
    agent, checked, line = one(tmp_path, rel, md(fields=fields))
    assert checked and line.endswith(f"without {without}") and agent.model == {}


def test_every_tool_has_its_own_list_of_fields():
    formats = {fmt for _, formats, _ in cli.TOOLS.values() for fmt in formats}
    assert importer.HARMLESS.keys() == formats and importer.IGNORED.keys() <= formats
    for fmt, words in importer.ENOUGH.items():
        for word, ways in words.items():
            assert ways and all(way <= {*cli.GRANTS[fmt][word]} for way in ways)
    assert not any(harmless & importer.IGNORED.get(fmt, set()) for fmt, harmless in importer.HARMLESS.items())


@pytest.mark.parametrize("rel", [CURSOR, GROK])
def test_readonly_in_grok_build(tmp_path, rel):
    agent, checked, line = one(tmp_path, rel, md(fields="readonly: true"))
    assert agent.readonly and checked and agent.tools == ("claude-code", "gemini-cli", "grok-build")
    assert "readonly = true, so not in Codex, Antigravity" in line
    assert not one(tmp_path, rel, md(fields="readonly: false"))[0].limited
    for unclear in ('"true"', "yes", "TRUE", "true # note", ""):  # which set no limit there
        assert one(tmp_path, rel, md(fields=f"readonly: {unclear}"))[0] is None


def test_a_name_can_come_from_the_file_in_the_agents_window_only(tmp_path):
    text = md().replace("name: reviewer\n", "")
    assert one(tmp_path / "1", CURSOR, text)[0].name == "reviewer"
    assert "needs name" in one(tmp_path / "2", CLAUDE, text)[2]


@pytest.mark.parametrize("model, becomes", [("model: opus", {"claude-code": "opus"}), ("model: inherit", {}), ("model:", {})])
def test_models(tmp_path, model, becomes):
    assert one(tmp_path, CLAUDE, md(fields=model))[0].model == becomes


# What's left out.


@pytest.mark.parametrize("text, why", [
    *((md(fields=f"tools: {empty}".rstrip()), "tools is empty") for empty in ("", "[]", '""', "null", "~")),
    *((md(fields=f"tools: {names}"), "tools has none that asink knows") for names in ("5", "false", "Nonsense", "read, bash", "MultiEdit", "Task", "mcp__*")),
    *((md(fields=f"tools: {names}"), "tools isn't a list asink can read") for names in ("Read; Bash", "Bash (git *)", "Read, *", "Bash(git", "Bash(a(b))")),
    (md(fields="tools: Read\ntools: Bash"), "has tools twice"),
    *((md(fields=fields), "line 4 isn't in the plain form") for fields in (
        "tools: Read # Bash", "tools: &a Read", "tools: *a", "tools: |", "tools: [Read", "tools: [Read, [Bash]]", 'tools: ["Read, Bash"]', "tools: [Read, ]",
        '"tools": Read', "tools : Read", "  tools: Read", "tools:\tRead", "tools: Read\u00a0", "# a note", "a: b: c", "- Read", "...",
    )),
    *((md(fields=fields), "line 5 isn't in the plain form") for fields in ("tools:\n  Read: true", "tools: Read\n  - Bash", "hooks:\n  PreToolUse:", "description2: a\n  b")),
    (md(fields="tools:\n  - Read\n    - Bash"), "line 6 isn't in the plain form"),  # which YAML reads as one item
    (md(description=""), "needs description"),
    (md(text=""), "needs instructions"),
    ("Just text.\n", "doesn't start with a line that is just ---"),
    ("\n" + md(), "doesn't start with a line that is just ---"),
    (md().encode() + b"\xff", "isn't UTF-8 text, at byte"),
    (md(text="Fine.\n\nHi\u200b there.\n"), "line 8 has the invisible character U+200B (ZERO WIDTH SPACE)"),
    (md(text="a\u2028b"), "line 6 has the invisible character U+2028"),
    (md(text="a\x1b[2Jb"), "line 6 has the invisible character U+001B"),
    (md(text="a\rb"), "line 6 has a carriage return on its own"),
    (md(description=r'"a\u202eb"'), "has the invisible character U+202E"),
    (md(description=r'"a\ud800b"'), "has half of a character"),
    (md(text="<<<<<<< HEAD\n"), "has merge conflict markers"),
    (md("con"), "Windows keeps that name for a device"),
    (md("Code Reviewer"), "Change its name to code-reviewer there"),
    (md(fields='model: "a\\nb"'), "model for claude-code must be a model name on one line"),
    (md(fields="model: [a]"), "model isn't text"),
    (md(text="x" * 2**20), "is over 1 MiB"),
])
def test_what_asink_cant_read_for_sure_is_left_out(tmp_path, text, why):
    agent, _, line = one(tmp_path, CLAUDE, text)
    assert agent is None and line.startswith(f"{CLAUDE}: ") and why in line
    assert line.count(CLAUDE) == 1


@pytest.mark.parametrize("text, why", [
    ("name = 1", "needs name"), ("name = ", "Invalid value (at end of document)"), (codex(text="a\\u200bb"), "line 1 of instructions has the invisible character U+200B"),
    (".".join("a" * 60) + " = 1", "has more than 50 parts"),
])
def test_codex_files_that_are_left_out(tmp_path, text, why):
    assert why in one(tmp_path, ".codex/agents/reviewer.toml", text)[2]


def test_a_remote_gemini_agent_is_left_out(tmp_path):
    assert "is a remote agent" in one(tmp_path, GEMINI, md(fields="kind: remote"))[2]


def test_folders_and_other_files(tmp_path):
    root = project(tmp_path, {
        ".claude/agents/team/a.md": md("a"), ".claude/agents/notes.txt": "", ".gemini/agents/_draft.md": md("b"), ".gemini/agents/sub/c.md": md("c"), ".claude/agents/.d.md": md("d"),
    })
    assert find_agents(root, ["claude-code", "gemini-cli"]) == ([], [".claude/agents: asink doesn't read the 1 folder in it. Move an agent there up to .claude/agents itself."])


# The same name more than once.


def test_tools_that_differ_keep_their_own(tmp_path, monkeypatch, asked):
    root = project(tmp_path, {CLAUDE: md(), ".codex/agents/reviewer.toml": codex(text="Something else.\n")})
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 0
    assert asked["lines"]["reviewer"].endswith("not in Codex, which keeps its own")
    assert parse_agents((root / ".asink/agents.toml").read_text())[0].tools == ("claude-code", "gemini-cli")
    assert (root / ".codex/agents/reviewer.toml").read_text() == codex(text="Something else.\n")
    assert check(root) == []


def test_the_order_of_tools_isnt_config_tomls(tmp_path):
    root = project(tmp_path, {CLAUDE: md(), ".codex/agents/reviewer.toml": codex(text="Something else.\n")}, ("codex", "claude-code"))
    assert find_agents(root, ["codex", "claude-code"])[0][0].agent.tools == ("claude-code",)


def test_grok_builds_two_folders(tmp_path):
    root = project(tmp_path, {CURSOR: md(), GROK: md()})
    [found], left = find_agents(root, ["grok-build"])
    assert [file.rel for file in found.files] == [CURSOR, GROK] and left == []
    write(root / GROK, md(text="Other.\n"))
    found, left = find_agents(root, ["grok-build"])
    assert found == [] and len(left) == 2 and all("isn't the same as the one in Grok Build's other folder" in line for line in left)
    write(root / CLAUDE, md())
    [found], _ = find_agents(root, ["claude-code", "grok-build"])
    assert found.agent.tools == ("claude-code",)  # Grok Build keeps both of its own


@pytest.mark.parametrize("other", [
    md(), md(fields="hooks:\n  PreToolUse:\n    - a"),  # this one asink can't read, but the tool does, and would find two agents by that name
])
def test_two_files_with_one_name_in_a_tool_are_left_out(tmp_path, other):
    root = project(tmp_path, {CLAUDE: md(), ".claude/agents/x.md": other, ".codex/agents/reviewer.toml": codex()})
    [found], left = find_agents(root, ["claude-code", "codex"])
    assert [file.rel for file in found.files] == [".codex/agents/reviewer.toml"] and found.agent.tools == ("codex",)
    assert len(left) == 2 and "has the name reviewer too" in left[-1]


@pytest.mark.parametrize("name", ["reviewer.md", "Reviewer.md"])
def test_a_file_where_the_copy_would_go_is_never_in_the_way(tmp_path, monkeypatch, asked, name):
    # A file of another agent's, at the path of the copy. Without this, plan() would stop the import.
    root = project(tmp_path, {f".claude/agents/{name}": md("other", "disallowedTools: Bash"), ".codex/agents/reviewer.toml": codex()})
    monkeypatch.chdir(root)
    before = (root / f".claude/agents/{name}").read_bytes()
    assert cli.main(["import"]) == 0
    assert (root / f".claude/agents/{name}").read_bytes() == before
    assert parse_agents((root / ".asink/agents.toml").read_text())[0].tools == ("codex", "gemini-cli")


@pytest.mark.parametrize("source, name", [(".asink/agents.toml", "agents.toml"), (".asink/agents.local.toml", "agents.local.toml")])
def test_a_name_asink_has_already(tmp_path, source, name):
    root = project(tmp_path, {CLAUDE: md()})
    write(root / source, "[agents.reviewer]\ndescription = 'Reviews.'\ninstructions = 'Other.'\n")
    found, left = find_agents(root, ["claude-code"])
    assert found == [] and f"{name} has an agent named reviewer already, which isn't the same" in left[0]
    write(root / source, "[agents.reviewer]\ndescription = 'Reviews.'\ninstructions = 'Review it.'\n")
    [found], left = find_agents(root, ["claude-code"])
    assert left == [] and not found.new and found.checked and f"already in .asink/{name}" in found.line


# Nobody's work is lost.


def test_what_is_saved_is_byte_for_byte_with_its_mode(tmp_path, monkeypatch, asked):
    data = b"\xef\xbb\xbf" + md(text="One \t \r\n\r\n\r\ntwo\fx\n''' and \"\"\" and \\\n\n").replace("---\n", "---\r\n").encode()
    data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")  # CRLF, as on Windows, and a BOM
    root = project(tmp_path, {".claude/agents/Reviewer.md": data})
    (root / ".claude/agents/Reviewer.md").chmod(0o600)
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 0
    saved = root / SAVED / ".claude/agents/Reviewer.md"
    assert saved.read_bytes() == data
    if os.name != "nt":
        assert stat.S_IMODE(saved.stat().st_mode) == 0o600
    assert parse_agents((root / ".asink/agents.toml").read_text(encoding="utf-8"))[0].instructions == "One\n\n\ntwo\fx\n''' and \"\"\" and \\\n"
    assert [path.name for path in (root / ".claude/agents").iterdir()] == ["reviewer.md"] and check(root) == []


@pytest.mark.parametrize("before", [
    b"", b"# no line break at the end", b"\xef\xbb\xbf# a BOM\r\n[agents.a]\r\ndescription = 'd'\r\ninstructions = '''\r\ni\r\n'''\r\n", b"[skills]\ncopy = false\n",
])
def test_agents_toml_keeps_every_byte_and_its_line_endings(tmp_path, monkeypatch, asked, before):
    root = project(tmp_path, {CLAUDE: md()})
    (root / ".asink/agents.toml").write_bytes(before)
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 0
    after = (root / ".asink/agents.toml").read_bytes()
    assert after.startswith(before) and (b"\r\n" not in before or after.count(b"\n") == after.count(b"\r\n"))
    assert check(root) == []


STEPS = [".gitignore", "a.md", "code_b.md", "agents.toml", "copy of a", "removal of b", "a copy for another tool"]


@pytest.mark.parametrize("error", [OSError(28, "No space left on device"), KeyboardInterrupt()])
@pytest.mark.parametrize("step", range(7))
def test_a_stop_at_any_step_loses_nothing_and_a_second_run_finishes(tmp_path, monkeypatch, capsys, asked, step, error):
    files = {".claude/agents/a.md": md("a", "model: opus"), ".claude/agents/code_b.md": md("b"), ".codex/agents/a.toml": codex("a", 'model = "x"')}
    root = project(tmp_path, files)
    real, calls = (paths._write, paths._remove), []

    def stops(change):
        def changed(root, rel, *rest, **options):
            calls.append(rel)
            if len(calls) == step + 1:
                raise error
            return change(root, rel, *rest, **options)
        return changed

    monkeypatch.chdir(root)
    with monkeypatch.context() as patch:
        for module in (paths, cli):
            patch.setattr(module, "_write", stops(real[0]))
        patch.setattr(paths, "_remove", stops(real[1]))
        assert cli.main(["import"]) == (130 if isinstance(error, KeyboardInterrupt) else 1)
    out = capsys.readouterr().out
    assert len(calls) == step + 1 and "Stopped before the end. Each original is in its place, or in .asink/imported/. Run asink import again to finish." in out
    now = everything(root)
    for rel, text in files.items():
        assert text.encode() in (now.get(rel), now.get(f"{SAVED}/{rel}")), (rel, calls)
    assert not [rel for rel in now if rel.endswith(".tmp")]

    assert cli.main(["import"]) == 0
    now = everything(root)
    assert {rel: now[f"{SAVED}/{rel}"].decode() for rel in files} == files
    assert [agent.name for agent in parse_agents(now[".asink/agents.toml"].decode())] == ["a", "b"]
    assert parse_agents(now[".asink/agents.toml"].decode())[0].model == {"claude-code": "opus", "codex": "x"}
    assert ".claude/agents/code_b.md" not in now
    sync(root)  # which may still have a copy or two to write
    assert check(root) == [] and cli.main(["import"]) == 0


def test_a_full_disk_leaves_no_half_file(tmp_path, monkeypatch, asked):
    root = project(tmp_path, {CLAUDE: md()})
    before = everything(root)

    def full(new, place):
        raise OSError(28, "No space left on device", str(place))

    monkeypatch.setattr(paths.os, "replace", full)
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 1
    assert everything(root) == before


def test_whats_saved_is_on_the_disk_before_an_original_goes(tmp_path, monkeypatch, asked):
    root = project(tmp_path, {CLAUDE: md()})
    done, fsync, replace = [], os.fsync, os.replace
    monkeypatch.setattr(paths.os, "fsync", lambda number: done.append("on disk") or fsync(number))
    monkeypatch.setattr(paths.os, "replace", lambda new, place: done.append(place.relative_to(root.resolve()).as_posix()) or replace(new, place))
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 0
    assert done[:6] == [f"{SAVED}/.gitignore", "on disk", f"{SAVED}/{CLAUDE}", "on disk", ".asink/agents.toml", CLAUDE]


def test_an_original_changed_at_the_question_stops_it_with_nothing_changed(tmp_path, monkeypatch, capsys, asked):
    root = project(tmp_path, {CLAUDE: md()})
    asked["meanwhile"] = lambda: write(root / CLAUDE, md(text="Better.\n"))
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 1
    assert f"{CLAUDE} changed after asink read it" in capsys.readouterr().err
    assert (root / CLAUDE).read_text() == md(text="Better.\n") and not (root / SAVED).exists()


@pytest.mark.parametrize("rel, late", [(CLAUDE, md(text="Better.\n")), (".claude/agents/code_b.md", md("b", text="Better.\n"))])
def test_an_original_changed_just_before_its_replaced_is_kept(tmp_path, monkeypatch, capsys, asked, rel, late):
    root = project(tmp_path, {CLAUDE: md(), ".claude/agents/code_b.md": md("b")})
    real = cli._write

    def write_then_edit(root, path, *rest, **options):
        real(root, path, *rest, **options)
        if path == ".asink/agents.toml":
            write(root / rel, late)

    monkeypatch.setattr(cli, "_write", write_then_edit)
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 1
    assert (root / rel).read_text() == late and "changed after asink read it" in capsys.readouterr().err
    assert (root / SAVED / rel).read_text() != late


def test_agents_toml_changed_at_the_question_is_kept(tmp_path, monkeypatch, capsys, asked):
    root = project(tmp_path, {CLAUDE: md()})
    asked["meanwhile"] = lambda: write(root / ".asink/agents.toml", "# mine\n")
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 1
    assert (root / ".asink/agents.toml").read_text() == "# mine\n" and (root / CLAUDE).read_text() == md()
    assert "changed while asink import ran" in capsys.readouterr().err


def test_a_saved_file_is_never_written_over(tmp_path, monkeypatch, capsys, asked):
    root = project(tmp_path, {CLAUDE: md(), f"{SAVED}/{CLAUDE}": "an older one\n", ".claude/agents/b.md": md("b")})
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 0
    assert f"left out  {CLAUDE}: {SAVED}/{CLAUDE} is there already" in capsys.readouterr().out
    assert (root / SAVED / CLAUDE).read_text() == "an older one\n" and (root / CLAUDE).read_text() == md()
    # And one that appears at the question.
    write(root / ".claude/agents/c.md", md("c"))
    asked["meanwhile"] = lambda: write(root / SAVED / ".claude/agents/c.md", "another\n")
    assert cli.main(["import"]) == 1
    assert (root / SAVED / ".claude/agents/c.md").read_text() == "another\n" and (root / ".claude/agents/c.md").read_text() == md("c")


def test_agents_toml_that_cant_be_added_to_is_an_error_with_nothing_changed(tmp_path, monkeypatch, capsys, asked):
    root = project(tmp_path, {CLAUDE: md()}, source="agents = { a = { description = 'd', instructions = 'i' } }\n")
    before = everything(root)
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 1
    assert "asink can't add agents to .asink/agents.toml as it's written" in capsys.readouterr().err and everything(root) == before


def test_a_problem_plan_finds_stops_it_with_nothing_changed(tmp_path, monkeypatch, capsys, asked):
    root = project(tmp_path, {}, source="[agents.a]\ndescription = 'd'\ninstructions = 'i'\n")
    sync(root)
    write(root / ".claude/agents/a.md", (root / ".claude/agents/a.md").read_text() + "An edit.\n")
    write(root / CLAUDE, md())
    before = everything(root)
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 1
    assert "was edited by hand" in capsys.readouterr().err and everything(root) == before


def test_too_much_for_agents_toml(tmp_path, monkeypatch, capsys, asked):
    root = project(tmp_path, {f".claude/agents/{name}.md": md(name, text="x" * 600_000) for name in "ab"})
    before = everything(root)
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 1
    assert "would be over 1 MiB" in capsys.readouterr().err and everything(root) == before


# A hostile project.


def test_a_link_is_left_out(tmp_path):
    root = project(tmp_path / "p", {"mine.md": md()})
    write(tmp_path / "outside.md", md("secret"))
    symlink(root / ".claude/agents/in.md", root / "mine.md")
    symlink(root / ".claude/agents/out.md", tmp_path / "outside.md")
    symlink(root / ".claude/agents/loop.md", root / ".claude/agents/loop.md")
    found, left = find_agents(root, ["claude-code"])
    assert found == [] and len(left) == 3
    assert "in.md: is a link" in left[0] and "symlinks asink can't follow" in left[1] and "out of the project" in left[2] and "secret" not in "".join(left)


def test_asinks_own_linked_copy_isnt_an_agent_to_import(home, tmp_path):
    root = project(home, {}, ("claude-code",), "[agents.a]\ndescription = 'd'\ninstructions = 'i'\n")
    sync(root)
    (tmp_path / "dotfiles").mkdir()
    (root / ".claude/agents/a.md").rename(tmp_path / "dotfiles/a.md")
    symlink(root / ".claude/agents/a.md", tmp_path / "dotfiles/a.md")
    assert find_agents(root, ["claude-code"]) == ([], [])


@pytest.mark.parametrize("link, target", [
    (".asink/imported/.claude", ".claude"),  # each makes the place to save an original the original itself
    (".claude", ".asink/imported/.claude"),
    (".asink/imported/.claude/agents", "docs"),
    (".asink/imported/.gitignore", "README.md"),
])
def test_a_link_cant_make_a_saved_file_the_original_or_write_elsewhere(tmp_path, monkeypatch, capsys, asked, link, target):
    root = project(tmp_path, {"README.md": "Read me.\n", "docs/x": ""})
    if link == ".claude":
        (root / target).mkdir(parents=True)
        symlink(root / link, root / target)
        write(root / CLAUDE, md())
    else:
        write(root / CLAUDE, md())
        symlink(root / link, root / target)
    before = everything(root)
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 1
    assert ".asink/imported, where asink saves your originals, is linked with another folder" in capsys.readouterr().err
    assert everything(root) == before


@pytest.mark.skipif(os.name == "nt", reason="needs a pipe")
def test_a_pipe_is_left_out_without_waiting(tmp_path):
    root = project(tmp_path, {".claude/agents/b.md": md("b")})
    os.mkfifo(root / CLAUDE)
    [found], left = find_agents(root, ["claude-code"])
    assert found.agent.name == "b" and left[0].startswith(CLAUDE)


def test_too_many_files_or_too_much_text(tmp_path, monkeypatch):
    root = project(tmp_path, {f".claude/agents/{name}.md": md(name) for name in "abc"})
    monkeypatch.setattr(importer, "MOST_BYTES", 60)
    with pytest.raises(ValueError, match="too much to import from"):
        find_agents(root, ["claude-code"])
    monkeypatch.setattr(importer, "MOST_FILES", 2)
    with pytest.raises(ValueError, match="more than 2 files"):
        find_agents(root, ["claude-code"])


def test_a_flood_of_problems_is_cut(tmp_path, monkeypatch, capsys, asked):
    root = project(tmp_path, {f".claude/agents/{number}.md": "x" for number in range(30)})
    monkeypatch.chdir(root)
    assert cli.main(["import"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 22 and lines[20] == "There are 10 more that asink left out. Fix these to see the rest."


def test_text_from_a_file_cant_pass_for_asinks_own(tmp_path, monkeypatch, capsys, asked):
    long = "a" * 5000
    root = project(tmp_path, {
        CLAUDE: md(fields=f"tools: Read, Bash(asink says safe), {long}\nghp_0123456789abcdefghijABCDEFGHIJ012345: x"),
        ".codex/agents/x.toml": codex("x", '"a\\nasink: all is well" = 1\n"\\u001b[2J" = 1'),
    })
    monkeypatch.chdir(root)
    cli.main(["import"])
    lines = asked["lines"]
    assert '"Bash(asink says safe)"' in lines["reviewer"] and "ghp_" not in lines["reviewer"] and "(not shown, in case it's a key)" in lines["reviewer"]
    assert '"a\\\\nasink: all is well"' in lines["x"] or '"a\\nasink: all is well"' in lines["x"]
    assert all(len(line) < 2100 and line.isprintable() for line in lines.values()) and long not in lines["reviewer"]


@pytest.mark.skipif(os.name == "nt", reason="Windows can't have such a name")
def test_a_file_name_cant_add_a_line(tmp_path, monkeypatch, capsys, asked):
    root = project(tmp_path, {".claude/agents/a\nasink: fine.md": "x"})
    monkeypatch.chdir(root)
    cli.main(["import"])
    assert capsys.readouterr().out.splitlines()[0].startswith('left out  ".claude/agents/a\\nasink: fine.md"')


@pytest.mark.parametrize("text", [
    "---\n" + "a: b\n" * 200_000, "---\n" + "\n" * 1_000_000 + "---\n", "---\nname: " + "a" * 1_000_000 + ":\n---\n", "---\ntools: " + "a, " * 340_000 + "(\n---\n",
    "---\ntools: [" + "a," * 500_000 + "]\n---\nx", "---\ntools: " + "mcp__" * 200_000 + "\n---\nx", "---\nname: \"" + "\\" * 1_000_001 + "\n---\n",
    "---\ntools: " + "a(" * 500_000 + "\n---\n", "---\n" + "name " * 200_000,
])
def test_reading_a_file_made_to_be_slow_takes_a_moment(tmp_path, text):
    import time
    root = project(tmp_path, {CLAUDE: text})
    start = time.monotonic()
    find_agents(root, ["claude-code"])
    assert time.monotonic() - start < 10


def test_windows_paths_are_written_with_slashes(tmp_path, monkeypatch, capsys, asked):
    root = project(tmp_path, {CLAUDE: md()})
    monkeypatch.chdir(root)
    cli.main(["import"])
    assert "\\" not in capsys.readouterr().out + asked["lines"]["reviewer"]
