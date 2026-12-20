import json
import os
import re
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

from agentsync import cli
from agentsync.cli import Project, copy_paths, find_root, parse_agent, render_codex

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


def make_project(tmp_path, *agents, git=False):
    (tmp_path / "agents").mkdir()
    for text in agents:
        name = text.split("name:", 1)[1].split("\n", 1)[0].strip()
        (tmp_path / "agents" / f"{name}.md").write_text(text, encoding="utf-8")
    if git:
        run_git(tmp_path, "init", "-q", "-b", "main")
    return Project(tmp_path)


def run_git(root, *args):
    env = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.com",
           "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.com"}
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True, env=env).stdout


def frontmatter_value(text, key):
    for line in text.split("---\n")[1].splitlines():
        if line.startswith(f"{key}:"):
            return line.split(":", 1)[1].strip()
    return None


# Rendering.


def test_sync_writes_a_copy_for_every_tool(tmp_path):
    project = make_project(tmp_path, QA, BUILDER)
    project.sync()
    for name in ("demo-qa", "demo-builder"):
        for rel in copy_paths(name):
            assert (tmp_path / rel).exists(), rel
    assert json.loads((tmp_path / ".agentsync.json").read_text())["files"] == sorted(
        copy_paths("demo-qa") + copy_paths("demo-builder")
    )


def test_readonly_maps_to_each_tools_restriction(tmp_path):
    make_project(tmp_path, QA).sync()
    assert frontmatter_value((tmp_path / ".claude/agents/demo-qa.md").read_text(), "tools") == "Read, Grep, Glob"
    assert frontmatter_value((tmp_path / ".cursor/agents/demo-qa.md").read_text(), "readonly") == "true"
    assert frontmatter_value((tmp_path / ".grok/agents/demo-qa.md").read_text(), "readonly") == "true"
    assert "  - read_file" in (tmp_path / ".gemini/agents/demo-qa.md").read_text()


def test_description_with_colon_and_quotes_stays_valid(tmp_path):
    text = QA.replace("Answers questions. Use when: you want answers, not edits.", 'Says "hi": always')
    make_project(tmp_path, text).sync()
    md = (tmp_path / ".claude/agents/demo-qa.md").read_text()
    assert json.loads(frontmatter_value(md, "description")) == 'Says "hi": always'
    codex = tomllib.loads((tmp_path / ".codex/agents/demo-qa.toml").read_text())
    assert codex["description"] == 'Says "hi": always'


def test_codex_instructions_round_trip_exactly(tmp_path):
    body = 'Use `code`, a backslash \\n, triple quotes """ and four """".\n'
    agent = parse_agent_text(tmp_path, f"---\nname: tricky\ndescription: d\n---\n\n{body}")
    parsed = tomllib.loads(render_codex(agent))
    assert parsed["developer_instructions"] == body
    assert parsed["name"] == "tricky"


def parse_agent_text(tmp_path, text, filename="tricky.md"):
    path = tmp_path / filename
    path.write_text(text, encoding="utf-8")
    return parse_agent(path)


# Parsing.


def test_crlf_and_quoted_values_parse(tmp_path):
    agent = parse_agent_text(tmp_path, '---\r\nname: "tricky"\r\ndescription: \'It\'\'s fine\'\r\n---\r\nBody\r\n')
    assert (agent.name, agent.description, agent.body) == ("tricky", "It's fine", "Body\n")


@pytest.mark.parametrize("text, message", [
    ("no frontmatter\n", "must start"),
    ("---\nname: tricky\n", "closing ---"),
    ("---\nname: tricky\n---\nbody\n", "needs description"),
    ("---\nname: other\ndescription: d\n---\nbody\n", "must match the filename"),
    ("---\nname: tricky\ndescription: d\n- a list item\n---\nbody\n", "has no ':'"),
])
def test_bad_agent_files_explain_the_problem(tmp_path, text, message):
    with pytest.raises(ValueError, match=message):
        parse_agent_text(tmp_path, text)


def test_names_must_be_lowercase_and_hyphens(tmp_path):
    with pytest.raises(ValueError, match="lowercase"):
        parse_agent_text(tmp_path, "---\nname: My Agent\ndescription: d\n---\nb\n", filename="My Agent.md")


def test_readme_in_agents_folder_is_ignored(tmp_path):
    project = make_project(tmp_path, BUILDER)
    (tmp_path / "agents" / "README.md").write_text("# About these agents\n")
    project.sync()
    assert not (tmp_path / ".claude/agents/README.md").exists()


# Deleting only what agentsync made.


def test_hand_made_agents_in_tool_folders_are_never_deleted(tmp_path):
    project = make_project(tmp_path, BUILDER)
    hand_made = tmp_path / ".claude/agents/made-with-slash-agents.md"
    hand_made.parent.mkdir(parents=True)
    hand_made.write_text("---\nname: made-with-slash-agents\ndescription: d\n---\nhi\n")
    project.sync()
    project.sync()
    assert hand_made.exists()


def test_removing_a_source_removes_only_its_copies(tmp_path):
    project = make_project(tmp_path, QA, BUILDER)
    project.sync()
    (tmp_path / "agents/demo-qa.md").unlink()
    changes = project.sync()
    assert all(not (tmp_path / rel).exists() for rel in copy_paths("demo-qa"))
    assert all((tmp_path / rel).exists() for rel in copy_paths("demo-builder"))
    assert sum(c.startswith("removed") for c in changes) == 5


def test_first_sync_without_a_manifest_deletes_nothing(tmp_path):
    project = make_project(tmp_path, BUILDER)
    old = tmp_path / ".claude/agents/old-agent.md"
    old.parent.mkdir(parents=True)
    old.write_text("old")
    project.sync()
    assert old.exists()


# Check.


def test_check_reports_drift_and_changes_nothing(tmp_path):
    project = make_project(tmp_path, BUILDER)
    assert project.check()
    assert not (tmp_path / ".claude").exists()
    project.sync()
    assert project.check() == []
    (tmp_path / "agents/demo-builder.md").write_text(BUILDER.replace("You build things.", "You build more."))
    assert "out of date: .claude/agents/demo-builder.md" in project.check()


# Watcher.


def test_watcher_survives_a_bad_file_and_recovers(tmp_path, capsys):
    project = make_project(tmp_path, BUILDER)
    steps = iter([
        lambda: None,
        lambda: (tmp_path / "agents/half-written.md").write_text("oops"),
        lambda: (tmp_path / "agents/half-written.md").write_text("---\nname: half-written\ndescription: d\n---\nok\n"),
    ])

    def should_stop():
        step = next(steps, None)
        if step is None:
            return True
        step()
        return False

    project.watch(interval=0, should_stop=should_stop)
    assert "sync failed, will retry" in capsys.readouterr().err
    assert (tmp_path / ".claude/agents/half-written.md").exists()
    assert not (tmp_path / ".agents-watch.pid").exists()


def test_start_and_stop_a_real_watcher(tmp_path):
    project = make_project(tmp_path, BUILDER)
    assert "started" in project.start()
    pid = json.loads((tmp_path / ".agents-watch.pid").read_text())["pid"]
    try:
        assert "already running" in project.start()
        for _ in range(100):
            if (tmp_path / ".claude/agents/demo-builder.md").exists():
                break
            time.sleep(0.05)
        assert (tmp_path / ".claude/agents/demo-builder.md").exists()
    finally:
        assert "stopped" in project.stop()
    assert not cli._is_agentsync_process(pid)


def test_an_old_watcher_is_replaced_by_the_new_version(tmp_path, monkeypatch):
    project = make_project(tmp_path, BUILDER)
    project.start()
    pid = json.loads((tmp_path / ".agents-watch.pid").read_text())["pid"]
    try:
        (tmp_path / ".agents-watch.pid").write_text(json.dumps({"pid": pid, "version": "0.0.1"}))
        assert "started" in project.start()
        assert not cli._is_agentsync_process(pid) or _wait_gone(pid)
    finally:
        project.stop()


def _wait_gone(pid):
    for _ in range(40):
        if not cli._is_agentsync_process(pid):
            return True
        time.sleep(0.05)
    return False


def test_unrelated_process_is_never_treated_as_the_watcher(tmp_path):
    sleeper = subprocess.Popen(["sleep", "5"])
    try:
        project = make_project(tmp_path, BUILDER)
        (tmp_path / ".agents-watch.pid").write_text(str(sleeper.pid))
        assert project.watcher() is None
        assert project.stop() == "no watcher running"
        assert sleeper.poll() is None
    finally:
        sleeper.kill()


# Project root.


def test_root_is_the_git_repo_even_from_a_subfolder(tmp_path):
    (tmp_path / ".git").mkdir()
    sub = tmp_path / "src" / "deep"
    sub.mkdir(parents=True)
    assert find_root(sub) == tmp_path.resolve()


# Install.


LEGACY_CLAUDE = {"hooks": {
    "SessionStart": [{"hooks": [{"type": "command", "command": "python3 agentsync/agentsync.py start"}]}],
    "PostToolUse": [{"matcher": "Write|Edit", "hooks": [{"type": "command", "command": "python3 agentsync/agentsync.py sync"}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "say done"}]}],
}}


def test_install_replaces_old_hook_commands_and_keeps_yours(tmp_path, monkeypatch):
    monkeypatch.setattr(Project, "start", lambda self: "start skipped")
    project = make_project(tmp_path, BUILDER, git=True)
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude/settings.json").write_text(json.dumps(LEGACY_CLAUDE))

    project.install()
    project.install()

    text = "".join(p.read_text() for p in tmp_path.glob(".*/*.json"))
    assert "agentsync/agentsync.py" not in text
    claude = json.loads((tmp_path / ".claude/settings.json").read_text())["hooks"]
    assert [h["command"] for e in claude["SessionStart"] for h in e["hooks"]] == ["agentsync start"]
    assert [h["command"] for e in claude["PostToolUse"] for h in e["hooks"]] == ["agentsync sync"]
    assert claude["Stop"] == LEGACY_CLAUDE["hooks"]["Stop"]
    cursor = json.loads((tmp_path / ".cursor/hooks.json").read_text())["hooks"]
    assert cursor["afterFileEdit"] == [{"command": "agentsync sync"}]


def test_install_sets_up_git_hooks_and_gitignore(tmp_path, monkeypatch):
    monkeypatch.setattr(Project, "start", lambda self: "start skipped")
    project = make_project(tmp_path, BUILDER, git=True)
    (tmp_path / ".gitignore").write_text(".env")
    project.install()
    project.install()

    assert run_git(tmp_path, "config", "--get", "core.hooksPath").strip() == ".githooks"
    for name in ("pre-commit", "post-checkout", "post-merge"):
        hook = tmp_path / ".githooks" / name
        assert os.access(hook, os.X_OK)
        assert cli.GIT_HOOK_MARKER in hook.read_text()
    assert (tmp_path / ".gitignore").read_text() == ".env\n.agents-watch.pid\n.agents-watch.log\n"


def test_install_leaves_your_own_git_hooks_and_hooks_path_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(Project, "start", lambda self: "start skipped")
    project = make_project(tmp_path, BUILDER, git=True)
    run_git(tmp_path, "config", "core.hooksPath", ".husky")
    mine = tmp_path / ".githooks/pre-commit"
    mine.parent.mkdir()
    mine.write_text("#!/bin/sh\nnpm test\n")
    notes = project.install()
    assert mine.read_text() == "#!/bin/sh\nnpm test\n"
    assert run_git(tmp_path, "config", "--get", "core.hooksPath").strip() == ".husky"
    assert any("left your own" in n for n in notes)
    assert any("won't run" in n for n in notes)


# Pre-commit.


def committed_project(tmp_path):
    project = make_project(tmp_path, BUILDER, git=True)
    project.sync()
    run_git(tmp_path, "add", "-A")
    run_git(tmp_path, "commit", "-q", "-m", "start")
    return project


def test_precommit_blocks_an_agent_change_without_its_copies(tmp_path, capsys):
    project = committed_project(tmp_path)
    (tmp_path / "agents/demo-builder.md").write_text(BUILDER.replace("You build things.", "You build more."))
    run_git(tmp_path, "add", "agents/demo-builder.md")

    assert project.precommit() == 1
    assert ".claude/agents/demo-builder.md" in capsys.readouterr().err

    run_git(tmp_path, "add", "-A")
    assert project.precommit() == 0


def test_precommit_allows_unrelated_commits(tmp_path):
    project = committed_project(tmp_path)
    (tmp_path / "agents/demo-builder.md").write_text(BUILDER.replace("You build things.", "Work in progress."))
    (tmp_path / "notes.md").write_text("notes")
    run_git(tmp_path, "add", "notes.md")
    assert project.precommit() == 0


# Updates follow releases.

REPO = "ssh://git@github.com/owner/agentsync.git"
RECEIPT = '[tool]\nrequirements = [{{ name = "agentsync", {source} }}]\nentrypoints = []\n'


@pytest.mark.parametrize("git, expected", [
    (REPO, (REPO, None)),
    (f"{REPO}?rev=v0.2.0", (REPO, "v0.2.0")),
    ("https://github.com/owner/agentsync.git?tag=v1.0.0#subdirectory=x", ("https://github.com/owner/agentsync.git", "v1.0.0")),
])
def test_install_source_reads_uvs_receipt(tmp_path, git, expected):
    (tmp_path / "uv-receipt.toml").write_text(RECEIPT.format(source=f'git = "{git}"'))
    assert cli.install_source(tmp_path) == expected


def test_no_install_source_outside_a_git_uv_tool_install(tmp_path):
    assert cli.install_source(tmp_path) is None
    (tmp_path / "uv-receipt.toml").write_text(RECEIPT.format(source='directory = "/src/agentsync"'))
    assert cli.install_source(tmp_path) is None


def test_release_tags_reads_a_real_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git(repo, "init", "-q", "-b", "main")
    run_git(repo, "commit", "-q", "--allow-empty", "-m", "one")
    for tag in ("v0.2.0", "v0.10.0", "v0.4.0-rc1", "latest"):
        run_git(repo, "tag", tag)
    run_git(repo, "tag", "-a", "v0.3.0", "-m", "an annotated tag")
    assert sorted(cli.release_tags(repo.as_uri())) == ["v0.10.0", "v0.2.0", "v0.3.0"]


def test_newest_release_compares_numbers_not_text():
    assert cli.newest_release(["v0.9.0", "v0.10.0", "v0.2.1"]) == "v0.10.0"
    assert cli.newest_release([]) is None


@pytest.fixture
def releases(monkeypatch):
    installs = []

    def setup(installed, ref, tags):
        monkeypatch.setattr(cli, "__version__", installed)
        monkeypatch.setattr(cli, "install_source", lambda: (REPO, ref))
        monkeypatch.setattr(cli, "release_tags", lambda url: tags)
        monkeypatch.setattr(cli.shutil, "which", lambda name: "/bin/uv")
        monkeypatch.setattr(cli.subprocess, "run", lambda args, **kw: installs.append(args))
        return installs

    return setup


def test_update_installs_the_newest_release(releases):
    installs = releases("0.2.0", "v0.2.0", ["v0.2.0", "v0.3.1", "v0.3.0"])
    assert cli.update() == "updated agentsync from 0.2.0 to 0.3.1"
    assert installs == [["/bin/uv", "tool", "install", "--force", f"git+{REPO}@v0.3.1"]]


def test_update_does_nothing_on_the_newest_release(releases):
    installs = releases("0.3.0", "v0.3.0", ["v0.2.0", "v0.3.0"])
    assert "is up to date" in cli.update()
    assert installs == []


def test_update_never_moves_to_an_older_version(releases):
    installs = releases("0.4.0", None, ["v0.3.0"])
    assert "is up to date" in cli.update()
    assert installs == []


def test_update_moves_an_install_from_main_onto_releases(releases):
    installs = releases("0.3.0", None, ["v0.3.0"])
    assert cli.update() == "agentsync now follows releases, on v0.3.0"
    assert installs[0][-1] == f"git+{REPO}@v0.3.0"


def test_update_with_no_releases_or_no_git_install(releases, monkeypatch):
    releases("0.3.0", None, [])
    assert cli.update().startswith("no releases found")
    monkeypatch.setattr(cli, "install_source", lambda: None)
    assert "doesn't update itself" in cli.update()


def test_auto_update_runs_at_most_once_a_day(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.delenv("AGENTSYNC_AUTO_UPDATE", raising=False)
    monkeypatch.setattr(cli, "install_source", lambda: (REPO, "v0.2.0"))
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/bin/uv")
    monkeypatch.setattr(cli.subprocess, "Popen", lambda args, **kw: calls.append(args))

    now = time.time()
    assert cli.maybe_auto_update(now) is True
    assert cli.maybe_auto_update(now + 60) is False
    assert cli.maybe_auto_update(now + 25 * 3600) is True
    assert calls == [[sys.executable, "-m", "agentsync", "update"]] * 2


def test_auto_update_is_off_by_choice_and_for_development_copies(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setattr(cli.subprocess, "Popen", lambda *a, **k: pytest.fail("should not run"))
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/bin/uv")
    monkeypatch.setattr(cli, "install_source", lambda: (REPO, None))
    monkeypatch.setenv("AGENTSYNC_AUTO_UPDATE", "0")
    assert cli.maybe_auto_update() is False
    monkeypatch.delenv("AGENTSYNC_AUTO_UPDATE")
    monkeypatch.setattr(cli, "install_source", lambda: None)
    assert cli.maybe_auto_update() is False


# Release files agree on the version.

REPO_ROOT = Path(__file__).resolve().parent.parent


def project_version():
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())["project"]["version"]


def test_the_version_comes_from_pyproject():
    assert cli.__version__ == project_version()


def test_changelog_has_an_entry_for_this_version():
    assert f"\n## [{project_version()}]" in (REPO_ROOT / "CHANGELOG.md").read_text()


def test_readme_installs_this_version():
    pinned = re.findall(r"agentsync\.git@v(\d+\.\d+\.\d+)", (REPO_ROOT / "README.md").read_text())
    assert pinned and set(pinned) == {project_version()}


# Command line.


def test_cli_version_and_check_exit_codes(tmp_path, monkeypatch):
    make_project(tmp_path, BUILDER)
    monkeypatch.chdir(tmp_path)
    result = subprocess.run([sys.executable, "-m", "agentsync", "--version"], capture_output=True, text=True)
    assert result.stdout.strip() == f"agentsync {cli.__version__}"
    assert cli.main(["check"]) == 1
    assert cli.main(["sync"]) == 0
    assert cli.main(["check"]) == 0
