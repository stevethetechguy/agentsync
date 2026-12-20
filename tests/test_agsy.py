import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from agsy import cli
from agsy.cli import check, find_root, install, parse_agent, render_codex, sync, watch

QA = """---
name: demo-qa
description: Answers questions. Use when: you want answers, not edits.
readonly: true
---

You answer questions about `docs/`. Never edit.
"""

BUILDER = """---
name: demo-builder
description: Builds things.
---

You build things.
"""


def make_project(tmp_path, *agents):
    (tmp_path / "agents").mkdir()
    for text in agents:
        name = text.split("name:", 1)[1].split("\n", 1)[0].strip()
        (tmp_path / "agents" / f"{name}.md").write_text(text, encoding="utf-8")
    return tmp_path


def copies(name):
    return [f"{folder}/{name}.md" for folder in cli.MARKDOWN_FOLDERS.values()] + [f".codex/agents/{name}.toml"]


def frontmatter_value(text, key):
    for line in text.split("---\n")[1].splitlines():
        if line.startswith(f"{key}:"):
            return line.split(":", 1)[1].strip()
    return None


def parse_text(tmp_path, text, filename="tricky.md"):
    path = tmp_path / filename
    path.write_bytes(text.encode())  # exact bytes: write_text turns \n into \r\n on Windows
    return parse_agent(path)


# Writing each tool's format.


def test_sync_writes_a_marked_copy_for_every_tool(tmp_path):
    root = make_project(tmp_path, QA, BUILDER)
    assert len(sync(root)) == 10
    for rel in copies("demo-qa") + copies("demo-builder"):
        assert cli.MARKER in (root / rel).read_text(), rel
    assert sync(root) == []


def test_readonly_maps_to_each_tools_restriction(tmp_path):
    root = make_project(tmp_path, QA)
    sync(root)
    assert frontmatter_value((root / ".claude/agents/demo-qa.md").read_text(), "tools") == "Read, Grep, Glob"
    assert frontmatter_value((root / ".cursor/agents/demo-qa.md").read_text(), "readonly") == "true"
    assert frontmatter_value((root / ".grok/agents/demo-qa.md").read_text(), "readonly") == "true"
    assert "  - read_file" in (root / ".gemini/agents/demo-qa.md").read_text()


def test_description_with_colon_and_quotes_stays_valid(tmp_path):
    root = make_project(tmp_path, QA.replace("Answers questions. Use when: you want answers, not edits.", 'Says "hi": always'))
    sync(root)
    assert json.loads(frontmatter_value((root / ".claude/agents/demo-qa.md").read_text(), "description")) == 'Says "hi": always'
    assert tomllib.loads((root / ".codex/agents/demo-qa.toml").read_text())["description"] == 'Says "hi": always'


def test_codex_instructions_round_trip_exactly(tmp_path):
    body = 'Use `code`, a backslash \\n, triple quotes """ and four """".\n'
    parsed = tomllib.loads(render_codex(parse_text(tmp_path, f"---\nname: tricky\ndescription: d\n---\n\n{body}")))
    assert parsed["developer_instructions"] == body
    assert parsed["name"] == "tricky"


# Reading agents/.


def test_crlf_and_quoted_values_parse(tmp_path):
    agent = parse_text(tmp_path, "---\r\nname: \"tricky\"\r\ndescription: 'It''s fine'\r\n---\r\nBody\r\n")
    assert (agent.name, agent.description, agent.body) == ("tricky", "It's fine", "Body\n")


@pytest.mark.parametrize("text, message", [
    ("no frontmatter\n", "must start"),
    ("---\nname: tricky\n", "closing ---"),
    ("---\nname: tricky\n---\nbody\n", "needs description"),
    ("---\nname: other\ndescription: d\n---\nbody\n", "must match the filename"),
    ("---\nname: tricky\ndescription: d\n- a list item\n---\nbody\n", "has no ':'"),
    ("---\nname: tricky\ndescription: d\n---\n<<<<<<< HEAD\nmine\n=======\ntheirs\n>>>>>>> main\n", "merge conflict markers"),
    ("---\nname: tricky\n<<<<<<< HEAD\ndescription: mine\n=======\ndescription: theirs\n>>>>>>> main\n---\nb\n", "merge conflict markers"),
])
def test_bad_agent_files_explain_the_problem(tmp_path, text, message):
    with pytest.raises(ValueError, match=message):
        parse_text(tmp_path, text)


def test_a_markdown_heading_is_not_a_conflict_marker(tmp_path):
    agent = parse_text(tmp_path, "---\nname: tricky\ndescription: d\n---\nSteps\n=======\n\nFirst, read.\n")
    assert agent.body == "Steps\n=======\n\nFirst, read.\n"


def test_a_conflicted_agent_fails_sync_and_check(tmp_path, monkeypatch, capsys):
    root = make_project(tmp_path, BUILDER.replace("You build things.", "<<<<<<< HEAD\nA\n=======\nB\n>>>>>>> main"))
    monkeypatch.chdir(root)
    assert cli.main(["sync"]) == 1
    assert cli.main(["check"]) == 1
    assert "demo-builder.md: has merge conflict markers" in capsys.readouterr().err
    assert not (root / ".claude").exists()


def test_names_must_be_lowercase_and_hyphens(tmp_path):
    with pytest.raises(ValueError, match="lowercase"):
        parse_text(tmp_path, "---\nname: My Agent\ndescription: d\n---\nb\n", filename="My Agent.md")


def test_readme_in_agents_folder_is_ignored(tmp_path):
    root = make_project(tmp_path, BUILDER)
    (root / "agents/README.md").write_text("# About these agents\n")
    sync(root)
    assert not (root / ".claude/agents/README.md").exists()


# Removing only what agsy made.


def test_agents_you_made_in_a_tool_folder_are_never_removed(tmp_path):
    root = make_project(tmp_path, BUILDER)
    mine = root / ".claude/agents/made-with-slash-agents.md"
    mine.parent.mkdir(parents=True)
    mine.write_text("---\nname: made-with-slash-agents\ndescription: d\n---\nhi\n")
    sync(root)
    assert mine.exists()
    assert check(root) == []


def test_removing_a_source_removes_only_its_copies(tmp_path):
    root = make_project(tmp_path, QA, BUILDER)
    sync(root)
    (root / "agents/demo-qa.md").unlink()
    assert sum(change.startswith("removed") for change in sync(root)) == 5
    assert not any((root / rel).exists() for rel in copies("demo-qa"))
    assert all((root / rel).exists() for rel in copies("demo-builder"))


def test_check_reports_drift_and_changes_nothing(tmp_path):
    root = make_project(tmp_path, BUILDER)
    assert len(check(root)) == 5
    assert not (root / ".claude").exists()
    sync(root)
    assert check(root) == []
    (root / "agents/demo-builder.md").write_text(BUILDER.replace("You build things.", "You build more."))
    assert "out of date: .claude/agents/demo-builder.md" in check(root)


def test_root_is_the_git_repo_even_from_a_subfolder(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "src/deep").mkdir(parents=True)
    assert find_root(tmp_path / "src/deep") == tmp_path.resolve()


# Watching.


def run_watch(root, *edits):
    """Run watch, making one edit between each check, then stop."""
    steps = iter([lambda: None, *edits])

    def should_stop():
        step = next(steps, None)
        if step:
            step()
        return step is None

    watch(root, interval=0, should_stop=should_stop)


def test_watch_survives_a_bad_file_and_recovers(tmp_path, capsys):
    root = make_project(tmp_path, BUILDER)
    run_watch(
        root,
        lambda: (root / "agents/half-written.md").write_text("oops"),
        lambda: (root / "agents/half-written.md").write_text("---\nname: half-written\ndescription: d\n---\nok\n"),
    )
    assert "must start with a --- frontmatter block" in capsys.readouterr().err
    assert (root / ".claude/agents/half-written.md").exists()


def test_watch_sees_a_save_that_keeps_the_same_timestamp(tmp_path):
    # Windows updates timestamps coarsely, so two quick saves can share one.
    root = make_project(tmp_path, BUILDER)
    source = root / "agents/demo-builder.md"
    before = source.stat()

    def save_with_same_timestamp():
        source.write_text(BUILDER.replace("You build things.", "You build more."))
        os.utime(source, ns=(before.st_atime_ns, before.st_mtime_ns))

    run_watch(root, save_with_same_timestamp)
    assert "You build more." in (root / ".claude/agents/demo-builder.md").read_text()


# Local agents.


NOTES = """---
name: my-notes
description: Keeps my notes.
---

You keep my notes.
"""


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True).stdout


def visible_to_git(root):
    return git(root, "status", "--porcelain", "--untracked-files=all")


def test_a_local_agent_is_synced_but_never_committed(tmp_path):
    root = make_project(tmp_path, BUILDER)
    (root / "agents/my-notes.local.md").write_text(NOTES)
    git(root, "init", "-q")

    assert sync(root)[0] == "updated .git/info/exclude"
    for rel in copies("my-notes"):
        assert "from agents/my-notes.local.md." in (root / rel).read_text()
    assert "demo-builder" in visible_to_git(root)
    assert "my-notes" not in visible_to_git(root)
    assert sync(root) == []

    (root / "agents/my-notes.local.md").unlink()
    assert sync(root)[0] == "updated .git/info/exclude"
    assert not (root / ".claude/agents/my-notes.md").exists()
    assert "agsy" not in (root / ".git/info/exclude").read_text()


def test_a_local_agent_stays_out_of_git_in_a_worktree(tmp_path):
    main = tmp_path / "main"
    main.mkdir()
    git(main, "init", "-q")
    git(main, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "start")
    git(main, "worktree", "add", "-q", str(tmp_path / "worktree"))
    worktree = tmp_path / "worktree"
    (worktree / "agents").mkdir()
    (worktree / "agents/my-notes.local.md").write_text(NOTES)

    sync(worktree)
    assert (worktree / ".claude/agents/my-notes.md").exists()
    assert visible_to_git(worktree) == ""


def test_a_local_agent_cannot_share_a_name_with_a_shared_one(tmp_path):
    root = make_project(tmp_path, BUILDER)
    (root / "agents/demo-builder.local.md").write_text(BUILDER)
    with pytest.raises(ValueError, match="can't both exist"):
        sync(root)


def test_a_project_without_local_agents_leaves_git_alone(tmp_path):
    root = make_project(tmp_path, BUILDER)
    git(root, "init", "-q")
    exclude = root / ".git/info/exclude"
    exclude.write_text("# mine, with no final newline")
    sync(root)
    assert exclude.read_text() == "# mine, with no final newline"


# Installing hooks.


def hook_commands(root):
    found = {}
    for rel in cli.HOOK_FILES:
        for event, entries in json.loads((root / rel).read_text())["hooks"].items():
            for entry in entries:
                for hook in entry.get("hooks", [entry]):
                    found.setdefault(f"{rel} {event}", []).append(hook["command"])
    return found


def test_install_adds_one_sync_hook_per_event_and_keeps_yours(tmp_path):
    root = make_project(tmp_path, BUILDER)
    (root / ".claude").mkdir()
    yours = {"permissions": {"allow": ["Bash(ls)"]},
             "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "say done"}]}],
                       "SessionStart": [{"hooks": [{"type": "command", "command": "agsy sync"}]}]}}
    (root / ".claude/settings.json").write_text(json.dumps(yours))

    install(root)
    first = {rel: (root / rel).read_text() for rel in cli.HOOK_FILES}
    assert install(root) == []
    assert first == {rel: (root / rel).read_text() for rel in cli.HOOK_FILES}

    claude = json.loads(first[".claude/settings.json"])
    assert claude["permissions"] == yours["permissions"]
    assert claude["hooks"]["Stop"] == yours["hooks"]["Stop"]
    commands = hook_commands(root)
    commands.pop(".claude/settings.json Stop")
    assert len(commands) == 7
    assert all(found == [cli.HOOK_COMMAND] for found in commands.values()), commands
    assert all((root / rel).exists() for rel in copies("demo-builder"))


def test_hook_command_works_in_every_shell():
    # sh, bash, cmd and PowerShell all run a plain command the same way.
    assert re.fullmatch(r"[a-z]+ [a-z]+", cli.HOOK_COMMAND)


def test_install_explains_a_broken_settings_file(tmp_path):
    root = make_project(tmp_path, BUILDER)
    (root / ".codex").mkdir()
    (root / ".codex/hooks.json").write_text("{not json")
    with pytest.raises(ValueError, match=r"\.codex/hooks\.json isn't valid JSON"):
        install(root)


# Command line.


def test_cli_version_check_and_sync(tmp_path, monkeypatch, capsys):
    make_project(tmp_path, BUILDER)
    monkeypatch.chdir(tmp_path)
    result = subprocess.run([sys.executable, "-m", "agsy", "--version"], capture_output=True, text=True)
    assert result.stdout.strip() == f"agsy {cli.__version__}"
    assert cli.main(["check"]) == 1
    assert cli.main(["sync"]) == 0
    capsys.readouterr()
    assert cli.main(["sync"]) == 0
    assert cli.main(["check"]) == 0
    assert capsys.readouterr().out == ""


def test_cli_reports_errors_without_a_traceback(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["sync"]) == 1
    assert capsys.readouterr().err.startswith("agsy: no agents/ folder")


# Release files agree on the version.

REPO_ROOT = Path(__file__).resolve().parent.parent


def project_version():
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())["project"]["version"]


def test_the_version_comes_from_pyproject():
    assert cli.__version__ == project_version()


def test_changelog_has_an_entry_for_this_version():
    assert f"\n## [{project_version()}]" in (REPO_ROOT / "CHANGELOG.md").read_text()


def test_readme_uses_this_version():
    pinned = re.findall(r"(?:agsy\.git@|rev: )v(\d+\.\d+\.\d+)", (REPO_ROOT / "README.md").read_text())
    assert pinned and set(pinned) == {project_version()}
