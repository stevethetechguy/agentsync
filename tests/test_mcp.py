"""MCP servers: [mcp.<name>] in ~/.asink/agents.toml, and what asink sync --global does with them. Everything runs in a
throwaway home folder, with a fake claude."""

import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from asink import cli, mcp
from asink.mcp import parse_servers

GITHUB = "[mcp.github]\nurl = 'https://api.example.com/mcp/'\nbearer = 'GITHUB_TOKEN'\n"
SEARCH = "[mcp.search]\nurl = 'https://search.example.com/mcp'\nheaders = { X-Api-Key = 'SEARCH_KEY' }\n"
FILES = "[mcp.files]\ncommand = 'npx'\nargs = ['-y', 'server-files', '/srv/docs']\nenv = ['FILES_TOKEN']\n"
PLAIN = "[mcp.plain]\ncommand = 'plain'\n"
OPEN = "[mcp.open]\nurl = 'https://open.example.com/mcp'\n"
JSON_FILES = [".gemini/settings.json", ".cursor/mcp.json", ".gemini/config/mcp_config.json"]
NOT_ANTIGRAVITY = ("claude-code", "codex", "gemini-cli", "grok-build")
# Made up, and in two parts, so no scanner takes one for real.
KEYS = ["ghp_" + "a1B2c3D4e5F6g7H8i9J0", "github_" + "pat_11ABCDEFG0abcdefghij", "xoxb-" + "123456789012-abc", "AKIA" + "ABCDEFGH12345678",
        *(start + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4" for start in ("sk-", "sk-" + "proj-", "npm" + "_", "hf" + "_")),
        "sk-" + "ant-api03-DUMMYdummy0123456789DUMMY"]

# claude mcp, as 2.1.357 was seen to work: add-json refuses a name that's there, and keeps ${VAR} as written.
FAKE_CLAUDE = '''
import json, os, pathlib, sys
home = pathlib.Path.home()
with open(home / "claude-ran", "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
action, name = sys.argv[2], sys.argv[5]
assert sys.argv[1] == "mcp" and sys.argv[3:5] == ["--scope", "user"] and "CLAUDE_CONFIG_DIR" not in os.environ
if (home / "claude-fails").exists() and (home / "claude-fails").read_text(encoding="utf-8") in (action, f"{action} {name}"):
    sys.exit("SECRET-IN-OUTPUT")
file = home / ".claude.json"
settings = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
servers = settings.setdefault("mcpServers", {})
if action == "remove" and name in servers:
    del servers[name]
elif action == "add-json" and name not in servers:
    servers[name] = json.loads(sys.argv[6])
else:
    sys.exit(1)
file.write_text(json.dumps(settings))
'''


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    program = tmp_path / "bin" / ("claude.exe" if os.name == "nt" else "claude")
    write(program, "")
    program.chmod(0o755)
    write(tmp_path / "fake_claude.py", FAKE_CLAUDE)
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "elsewhere"))
    monkeypatch.chdir(tmp_path)
    real = subprocess.run

    def run(command, **options):  # Windows can't run a script as claude.exe
        assert isinstance(command, list) and not options.get("shell")
        if command[0] == str(program):
            assert options["timeout"] and options["cwd"] == home
            command = [sys.executable, str(tmp_path / "fake_claude.py"), *command[1:]]
        return real(command, **options)

    monkeypatch.setattr(mcp.subprocess, "run", run)
    return home


def define(home, *servers, tools=tuple(cli.TOOLS)):
    write(home / ".asink/agents.toml", "".join(servers))
    write(home / ".asink/config.toml", f"tools = {json.dumps(list(tools))}\n")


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


def servers_in(home, rel):
    text = (home / rel).read_text(encoding="utf-8")
    return tomllib.loads(text).get("mcp_servers", {}) if rel.endswith(".toml") else json.loads(text)["mcpServers"]


def everything(home):
    return {path: path.read_bytes() for path in home.rglob("*") if path.is_file()}


def claude_ran(home):
    log = home / "claude-ran"
    ran = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    log.unlink(missing_ok=True)
    return ran


# What each tool gets.


@pytest.mark.parametrize("server, tools, expected", [
    (GITHUB, NOT_ANTIGRAVITY, {
        ".claude.json": {"type": "http", "url": "https://api.example.com/mcp/", "headers": {"Authorization": "Bearer ${GITHUB_TOKEN}"}},
        ".codex/config.toml": {"url": "https://api.example.com/mcp/", "bearer_token_env_var": "GITHUB_TOKEN"},
        ".gemini/settings.json": {"type": "http", "url": "https://api.example.com/mcp/", "headers": {"Authorization": "Bearer ${GITHUB_TOKEN}"}},
        ".cursor/mcp.json": {"url": "https://api.example.com/mcp/", "headers": {"Authorization": "Bearer ${env:GITHUB_TOKEN}"}},
    }),
    (SEARCH, NOT_ANTIGRAVITY, {
        ".claude.json": {"type": "http", "url": "https://search.example.com/mcp", "headers": {"X-Api-Key": "${SEARCH_KEY}"}},
        ".codex/config.toml": {"url": "https://search.example.com/mcp", "env_http_headers": {"X-Api-Key": "SEARCH_KEY"}},
        ".gemini/settings.json": {"type": "http", "url": "https://search.example.com/mcp", "headers": {"X-Api-Key": "${SEARCH_KEY}"}},
        ".cursor/mcp.json": {"url": "https://search.example.com/mcp", "headers": {"X-Api-Key": "${env:SEARCH_KEY}"}},
    }),
    (FILES, tuple(cli.TOOLS), {
        ".claude.json": {"type": "stdio", "command": "npx", "args": ["-y", "server-files", "/srv/docs"], "env": {"FILES_TOKEN": "${FILES_TOKEN}"}},
        ".codex/config.toml": {"command": "npx", "args": ["-y", "server-files", "/srv/docs"], "env_vars": ["FILES_TOKEN"]},
        ".gemini/settings.json": {"command": "npx", "args": ["-y", "server-files", "/srv/docs"], "env": {"FILES_TOKEN": "${FILES_TOKEN}"}},
        ".cursor/mcp.json": {"command": "npx", "args": ["-y", "server-files", "/srv/docs"], "env": {"FILES_TOKEN": "${env:FILES_TOKEN}"}},
        # No env: the text would replace the value the server inherits.
        ".gemini/config/mcp_config.json": {"command": "npx", "args": ["-y", "server-files", "/srv/docs"]},
    }),
    (OPEN, tuple(cli.TOOLS), {
        ".claude.json": {"type": "http", "url": "https://open.example.com/mcp"},
        ".codex/config.toml": {"url": "https://open.example.com/mcp"},
        ".gemini/settings.json": {"type": "http", "url": "https://open.example.com/mcp"},
        ".cursor/mcp.json": {"url": "https://open.example.com/mcp"},
        ".gemini/config/mcp_config.json": {"serverUrl": "https://open.example.com/mcp"},
    }),
])
def test_each_tool_gets_a_server_its_own_way(home, capsys, server, tools, expected):
    define(home, server, tools=tools)
    out = sync(capsys)
    [name] = [parsed.name for parsed in parse_servers(server)]
    assert {rel: servers_in(home, rel) for rel in expected} == {rel: {name: entry} for rel, entry in expected.items()}
    assert [line.split(":")[0] for line in out.splitlines() if not line.startswith("note")] == [f"added MCP server {name} to ~/{rel}" for rel in expected]
    before = everything(home)
    claude_ran(home)
    before.pop(home / "claude-ran")
    assert sync(capsys) == "" and everything(home) == before  # a second sync changes nothing, and doesn't run claude
    code, out, _ = run(capsys, "check")
    assert "ok     The MCP servers in each tool's settings are up to date.\n" in out


def test_a_sync_prints_what_each_server_runs_as_it_was_written(home, capsys):
    define(home, "[mcp.x]\ncommand = 'my prog'\nargs = ['.config', '--all']\n", OPEN, tools=["codex"])
    assert sync(capsys) == (
        'added MCP server x to ~/.codex/config.toml: ["my prog", ".config", "--all"]\n'
        "added MCP server open to ~/.codex/config.toml: https://open.example.com/mcp\n"
    )


def test_a_server_goes_only_to_its_tools_that_are_in_config_toml(home, capsys):
    define(home, PLAIN + "tools = ['codex', 'gemini-cli']\n", tools=["claude-code", "codex"])
    sync(capsys)
    assert "plain" in servers_in(home, ".codex/config.toml")
    assert not (home / ".claude.json").exists() and not (home / ".gemini/settings.json").exists()


@pytest.mark.parametrize("server", [GITHUB, SEARCH])
def test_antigravity_refuses_bearer_and_headers(home, capsys, server):
    define(home, server)
    before = everything(home)
    code, out, err = run(capsys, "sync")
    assert (code, out) == (1, "") and everything(home) == before
    assert "Antigravity would send a variable's name, not its value, so it can't take a server with bearer or headers." in err
    assert 'Leave it out with tools = ["claude-code", "codex", "gemini-cli", "grok-build"].' in err


def test_a_server_with_env_in_antigravity_gets_a_note(home, capsys):
    note = "Antigravity passes on only the variables it was started with, so files works there only if FILES_TOKEN is set where you start it."
    define(home, FILES, PLAIN, tools=["antigravity"])
    assert sync(capsys).splitlines()[2:] == [f"note: {note}"]
    code, out, _ = run(capsys, "check")
    assert f"note   {note}\n" in out and "plain works there" not in out


def test_grok_build_reading_claude_codes_servers_is_a_note(home, capsys):
    define(home, PLAIN + "tools = ['claude-code']\n", OPEN)
    sync(capsys)
    _, out, _ = run(capsys, "check")
    assert "note   Grok Build's Terminal UI reads Claude Code's MCP servers too, so plain reaches it" in out and "so open" not in out


@pytest.mark.parametrize("name, tools, message", [
    ("my_server", ["codex", "gemini-cli"], "Gemini CLI misreads a server's name with _ in it. Leave it out with tools = [\"codex\"], or rename the server."),
    ("my_server", ["gemini-cli"], "Gemini CLI misreads a server's name with _ in it. Rename the server."),
    ("workspace", ["claude-code", "codex"], "Claude Code keeps the name workspace for itself."),
])
def test_a_name_a_tool_cant_take_is_an_error(home, capsys, name, tools, message):
    define(home, f"[mcp.{name}]\ncommand = 'x'\n", tools=tools)
    assert message in run(capsys, "sync")[2]
    define(home, f"[mcp.{name}]\ncommand = 'x'\ntools = ['codex']\n", tools=tools)
    assert run(capsys, "sync")[0] == 0


# Checking what you write.


@pytest.mark.parametrize("fields, message", [
    ("", "needs one of command, for a program on your machine, or url, for a remote server"),
    ("command = 'x'\nurl = 'https://x.example.com'", "not both"),
    ("comand = 'x'", "unknown field 'comand'. The fields are command, args, env, url, bearer, headers, tools."),
    ("command = 'x'\ntrust = true", "unknown field 'trust'"),
    ("command = ''", "command must be a program's name or path"),
    ("command = ['x']", "command must be a program's name or path"),
    ("command = \"x\\ny\"", "command must be a program's name or path"),
    ("command = 'x'\nargs = 'y'", "args must be a list of text"),
    ("command = 'x'\nargs = [1]", "args must be a list of text"),
    ("command = 'x'\nargs = ['$HOME']", "args has a $"),
    ("command = '${X}'", "command has a $"),
    ("command = 'x'\nbearer = 'T'", "bearer can't go with command"),
    ("command = 'x'\nheaders = {}", "headers can't go with command"),
    ("url = 'https://x.example.com'\nargs = []", "args can't go with url"),
    ("url = 'https://x.example.com'\nenv = ['T']", "env can't go with url"),
    ("url = 'https://x.example.com/${T}'", "url has a $"),
    ("url = 'http://x.example.com/mcp'", "url must start with https://"),
    ("url = 'http://localhost.example.com/mcp'", "url must start with https://"),
    ("url = 'ftp://x.example.com'", "url must start with https://"),
    ("url = 'https:///mcp'", "url must start with https://"),
    ("url = 'https://x.example.com/a b'", "url must be an address"),
    ("url = 'https://good.example.com\\@evil.example.com'", "url must be an address"),
    ("url = 5", "url must be an address"),
    ("command = 'x'\nenv = 'T'", "env must be a list"),
    ("command = 'x'\nenv = ['MY-VAR']", "env takes the names of variables"),
    ("url = 'https://x.example.com'\nbearer = ''", "bearer takes the names of variables"),
    ("url = 'https://x.example.com'\nheaders = ['T']", "headers must be a table"),
    ("url = 'https://x.example.com'\nheaders = { 'X Key' = 'T' }", "headers has a header name asink can't use"),
    ("url = 'https://x.example.com'\nheaders = { X-Key = 'T', x-key = 'U' }", "sends one header twice"),
    ("url = 'https://x.example.com'\nbearer = 'T'\nheaders = { authorization = 'U' }", "sends one header twice"),
    ("command = 'x'\ntools = ['vim']", "unknown tool 'vim'"),
    ("command = 'x'\ntools = []", "choose at least one tool"),
])
def test_a_bad_definition_is_an_error(fields, message):
    with pytest.raises(ValueError) as error:
        parse_servers(f"[mcp.x]\n{fields}\n")
    assert str(error.value).startswith(".asink/agents.toml: [mcp.x]: ") and message in str(error.value)


@pytest.mark.parametrize("name", ["1st", "a__b", "_a", "a_", "a.b", "a b", "é", ""])
def test_a_bad_name_is_an_error(name):
    with pytest.raises(ValueError, match="a server's name is letters"):
        parse_servers(f"[mcp.{json.dumps(name)}]\ncommand = 'x'\n")


@pytest.mark.parametrize("text", ["mcp = 1", "[mcp]\nx = 1", "[[mcp]]\ncommand = 'x'"])
def test_mcp_must_be_sections(text):
    with pytest.raises(ValueError, match="must be"):
        parse_servers(text)


@pytest.mark.parametrize("url", ["http://localhost:8000/mcp", "http://127.0.0.1/mcp", "http://[::1]:80/mcp", "https://x.example.com/mcp?team=blue",
                                 "https://a1b2c3d4e5f6a7b8c9d0e1.example.com/mcp", "https://x.example.com/v1/projects/my-long-project-name-2026/mcp",
                                 "https://x.example.com/2026-12-23/v1.24.3/internationalizationsettings2/mcp", "https://x.example.com/getUserProfileInformationV2",
                                 "https://x.example.com/12345678901234567890/mcp", "https://x.example.com/how-to-connect-20-tools-in-10-minutes?page=2#section-3"])
def test_a_plain_url_is_fine(url):
    [server] = parse_servers(f"[mcp.x]\nurl = '{url}'\n")
    assert server.url == url


@pytest.mark.parametrize("fields, secret", [
    *((fields.replace("KEY", key), key) for key in KEYS for fields in (
        "command = 'x'\nargs = ['KEY']", "command = 'x'\nargs = ['--with=KEY']", "command = 'x'\nenv = ['KEY']", "command = 'KEY'",
        "url = 'https://x.example.com/KEY/mcp'", "url = 'https://x.example.com'\nbearer = 'KEY'",
        "url = 'https://x.example.com'\nheaders = { X-Api-Key = 'KEY' }", "url = 'https://x.example.com'\nheaders = { 'KEY' = 'T' }",
    )),
    *((f"command = 'x'\nargs = {args}", "hunter2") for args in (
        "['--api-key', 'hunter2']", "['--token=hunter2']", "['--accessToken', 'hunter2']", "['-e', 'GITHUB_TOKEN=hunter2']", "['--env=MY_SECRET=hunter2']",
        "['--header', 'Authorization: Bearer hunter2']", "['-H', 'Authorization:Basic hunter2']", "['--header=X-Api-Key: hunter2']", "['X-Auth-Token:hunter2']", "['X-Auth-Token:12345']",
        "['--header', 'Api-Key:hunter2']", "['-H', 'Api-Key:hunter2']", "['--header=Api-Key:hunter2']", "['-HApi-Key:hunter2']", "['proxy-authorization:hunter2']",
        "['Api-Key: hunter2']",
        "['postgres://sam:hunter2@db.example.com/x']", "['https://hunter2@x.example.com']", "['https://x.example.com/?api_key=hunter2']",
    )),
    *((f"url = '{url}'", "hunter2") for url in (
        "https://sam:hunter2@x.example.com", "https://hunter2@x.example.com", "https://x.example.com/?token=hunter2", "https://x.example.com/?a=b&api_key=hunter2", "https://x.example.com/?key=hunter2",
        "https://x.example.com/?api%5Fkey=hunter2", "https://x.example.com:hunter2/mcp", "https://[hunter2/mcp",
    )),
    # A long random-looking part, which no name or start gives away.
    *((f"url = 'https://x.example.com/{part}'", secret) for secret in ("d3b07384d113edec49eaa6238ad5ff00", "Zk9qXw7LmP2vRt5YbN8c") for part in (
        f"{secret}/mcp", f"s/{secret}", f"mcp?k={secret}", f"mcp?{secret}", f"mcp#{secret}", f"mcp?a=b&k=x-{secret}",
        "".join(f"%{ord(char):x}" for char in secret),
    )),
    ("url = 'https://x.example.com'\nbearer = 'Bearer hunter2'", "hunter2"),
    ("command = 'x'\nenv = { GITHUB_TOKEN = 'hunter2' }", "hunter2"),
    ("url = 'https://x.example.com'\nheaders = { d3b07384d113edec49eaa6238ad5ff00 = 'T' }", "d3b07384d113edec49eaa6238ad5ff00"),
    ("url = 'https://x.example.com'\nbearer = 'd3b07384d113edec49eaa6238ad5ff00'", "d3b07384d113edec49eaa6238ad5ff00"),
])
def test_a_secret_is_an_error_that_never_repeats_it(home, capsys, fields, secret):
    define(home, f"[mcp.x]\n{fields}\n", tools=NOT_ANTIGRAVITY)  # which all take bearer, so nothing else is wrong
    for command in ("sync", "check", "init"):
        code, out, err = run(capsys, command)
        assert code == 1 and "[mcp.x]" in out + err and "isn't shown, in case it's a secret." in out + err and secret not in out + err
    assert secret not in hook(capsys)
    written = {path.relative_to(home).as_posix(): text for path, text in everything(home).items()}
    assert [rel for rel, text in written.items() if secret.encode() in text and rel != ".asink/agents.toml"] == []
    assert not {".claude.json", ".codex/config.toml", ".cursor/mcp.json", ".asink/mcp.json"} & set(written)


UUID = "0dadd00d-1234-4abc-8def-0dadd00d0dad"


@pytest.mark.parametrize("key", [*KEYS, UUID, "d00dfeed01234567", "DUMMYsec/ret+DUMMY0123456789abcdefXYZ0=="])
@pytest.mark.parametrize("text", [
    "[mcp.'KEY']\ncommand = 'x'\n", "[mcp.x]\ncommand = 'x'\n'KEY' = 'v'\n", "[mcp.x]\ncommand = 'x'\ntools = ['KEY']\n", "[mcp]\n'KEY' = 'v'\n",
    "['KEY']\nx = 1\n", "[agents.'KEY']\n", "[agents.x]\n'KEY' = 'v'\n", "[agents.x]\ntools = ['KEY']\n", "[agents.x]\ncan = ['KEY']\n",
    "[agents.x]\nmcp = ['KEY!']\n", "[agents.x]\nmodel = { 'KEY' = 'v' }\n", "[mcp.x]\ncommand = 'x'\n[mcp.x.'KEY']\n[mcp.x.'KEY']\n",
])
def test_a_key_where_a_name_goes_is_never_repeated_or_accepted(home, capsys, text, key):
    if key not in KEYS and text.startswith("[mcp.'KEY']"):
        pytest.skip("not known to be a key, so it's refused, if it is, for its characters")
    define(home, text.replace("KEY", key), tools=NOT_ANTIGRAVITY)
    for command in ("sync", "check", "init"):
        code, out, err = run(capsys, command)
        assert code == 1 and key not in out + err and "shown, in case it's a" in out + err
    assert key not in hook(capsys)
    assert not any(key.encode() in text for path, text in everything(home).items() if path.name != "agents.toml")


def test_a_key_in_config_toml_isnt_repeated(home, capsys):
    define(home)
    for text in (f"tools = ['{KEYS[0]}']\n", f"'{KEYS[0]}' = 1\n"):
        write(home / ".asink/config.toml", text)
        code, out, err = run(capsys, "sync")
        assert code == 1 and KEYS[0] not in out + err


@pytest.mark.parametrize("args", [
    ["-y", "@scope/server-files", "/srv/docs"], ["run", "--rm", "-i", "-e", "GITHUB_TOKEN", "ghcr.io/x/auth-token:latest"], ["--max-tokens", "4096"],
    ["--sort-key", "name"], ["--from", "git+ssh://git@github.com/x/y"], ["--token", "--verbose"], ["C:\\tools\\x"], ["disk-usage-report-tool"],
    ["--header", "Accept: text/plain"], ["localhost:8080"], ["token:8080"], ["my-secret:443/path"], ["https://x.example.com:8443/mcp"], ["pass://vault/item"],
    ["-v", "credentials:/root/.aws"], ["auth-token:latest"], ["--scope=token:read"], ["--filter=key:value"], ["token:/data"], ["--filter", "key: value"],
    ["--note", "auth: oauth"], ["C:\\token"], ["{\"apiKey\": \"x\"}"], ["pypi-query-mcp-server"], ["hf_transfer"], ["xai-grok-mcp"], ["@x/npm-registry"], ["sk-learn-tools"], ["sk-learn-tools-for-python-3"],
    ["--auth", "oauth"], ["--auth=none"], ["--credentials", "/srv/creds.json"], ["--key", "id"], ["ASIAPACIFICREGIONS2026"],
])
def test_ordinary_arguments_arent_taken_for_secrets(args):
    [server] = parse_servers(f"[mcp.x]\ncommand = 'x'\nargs = {json.dumps(args)}\nenv = ['GITHUB_TOKEN', 'npm_config_registry', 'OAUTH2CLIENTCREDENTIALS']\n")
    assert list(server.args) == args
    if not args[0].startswith("-"):
        assert parse_servers(f"[mcp.x]\ncommand = {json.dumps(args[0])}\n")


def test_a_project_cant_define_a_server(home, tmp_path, monkeypatch, capsys):
    project = tmp_path / "project"
    (project / ".git").mkdir(parents=True)
    monkeypatch.chdir(project)
    write(project / ".asink/config.toml", 'tools = ["codex"]\n')
    for name in ("agents.toml", "agents.local.toml"):
        write(project / ".asink/agents.toml", "")
        write(project / ".asink" / name, PLAIN)
        for command in ("sync", "check"):
            assert cli.main([command]) == 1
            said = capsys.readouterr()
            assert f".asink/{name}: MCP servers can't be defined in a project" in said.out + said.err
            assert "[mcp.<name>] sections in ~/.asink/agents.toml" in said.out + said.err
    assert not (home / ".codex").exists() and not (project / ".codex").exists()


# Which servers are asink's.


def test_changing_a_server_updates_it_and_keeps_settings_you_added(home, capsys):
    define(home, FILES)
    sync(capsys)
    for rel in [".claude.json", *JSON_FILES]:
        settings = json.loads((home / rel).read_text(encoding="utf-8"))
        settings["mcpServers"]["files"]["timeout"] = 5
        write(home / rel, json.dumps({"yours": [1, {"é": None}], **settings}))
    codex = home / ".codex/config.toml"
    write(codex, codex.read_text(encoding="utf-8") + "enabled = false\n\n[mcp_servers.files.tools.read]\napproval_mode = \"approve\"\n")
    assert sync(capsys) == ""
    define(home, FILES.replace("/srv/docs", "/srv/new"))
    out = sync(capsys)
    assert out.count("updated MCP server files in ~/") == 5
    for rel in [".claude.json", *JSON_FILES]:
        assert json.loads((home / rel).read_text(encoding="utf-8"))["yours"] == [1, {"é": None}]
        entry = servers_in(home, rel)["files"]
        assert entry["timeout"] == 5 and entry["args"][-1] == "/srv/new"
    entry = servers_in(home, ".codex/config.toml")["files"]
    assert entry["args"][-1] == "/srv/new" and entry["enabled"] is False and entry["tools"] == {"read": {"approval_mode": "approve"}}
    assert sync(capsys) == ""


def test_settings_taken_out_are_named_when_claude_code_then_fails(home, capsys):
    define(home, OPEN, tools=["claude-code"])
    sync(capsys)
    with_oauth(home, {"clientId": "abc"})
    define(home, "[mcp.open]\ncommand = 'x'\n", tools=["claude-code"])
    write(home / "claude-fails", "remove")
    assert "takes out" not in run(capsys, "sync")[1]  # they're still there
    write(home / "claude-fails", "add-json")
    assert run(capsys, "sync")[1].count("so asink takes out oauth.") == 1


@pytest.mark.parametrize("source, name", [({"command": "local", "url": "remote"}[kind], name) for kind, names in mcp.CODEX_REFUSES.items() for name in names])
@pytest.mark.parametrize("recorded", ["the same kind", "the other kind"])
def test_check_catches_settings_codex_wont_start_with(home, capsys, source, name, recorded):
    now, other = (REMOTE_ONE, LOCAL_ONE) if source == "remote" else (LOCAL_ONE, REMOTE_ONE)
    define(home, now if recorded == "the same kind" else other, tools=["codex"])
    sync(capsys)
    define(home, now, tools=["codex"])
    line = "url = 'https://x.example.com/mcp'" if source == "remote" else "command = 'npx'"
    write(home / ".codex/config.toml", f"[mcp_servers.x]\n{line}\nunknown = 1\n{name} = \"hunter2\"\n")
    code, out, _ = run(capsys, "check")
    assert code == 1 and "hunter2" not in out
    assert f"error  out of date: MCP server x in ~/.codex/config.toml. It's a {source} server now, so asink takes out {name}, which" in out
    assert f"is a {source} server now, so asink takes out {name}. Add back" in sync(capsys)
    entry = servers_in(home, ".codex/config.toml")["x"]
    assert name not in entry and entry["unknown"] == 1 and sync(capsys) == ""


def test_your_own_identical_server_keeps_even_settings_codex_wont_start_with(home, capsys):
    text = '[mcp_servers.x]\nurl = "https://x.example.com/mcp"\nenv = { MODE = "fast" }\n'
    write(home / ".codex/config.toml", text)
    define(home, REMOTE_ONE, tools=["codex"])
    assert sync(capsys) == "" and (home / ".codex/config.toml").read_text(encoding="utf-8") == text
    assert "out of date" not in run(capsys, "check")[1] and not (home / ".asink/mcp.json").exists()


LOCAL_ONE, REMOTE_ONE = "[mcp.x]\ncommand = 'npx'\n", "[mcp.x]\nurl = 'https://x.example.com/mcp'\n"


@pytest.mark.parametrize("before, after, misfits", [
    # What Codex 0.180.0 refuses for the other kind, where it then doesn't start at all.
    (LOCAL_ONE, REMOTE_ONE, 'env = { MODE = "hunter2" }\ncwd = "/tmp"\n'),
    (REMOTE_ONE, LOCAL_ONE, 'http_headers = { X-Mode = "hunter2" }\noauth_resource = "hunter2"\nauth = "oauth"\n'),
])
def test_a_server_that_turns_local_or_remote_keeps_only_codex_settings_that_fit(home, capsys, before, after, misfits):
    define(home, before, tools=["codex"])
    sync(capsys)
    path = home / ".codex/config.toml"
    fits = 'enabled = false # off\ntool_timeout_sec = 5\n'
    misfits += 'default_tools_approval_mode = "approve"\n'  # it's a new server, so Codex asks again
    write(path, path.read_text(encoding="utf-8") + fits + misfits + 'unknown = 1\n[mcp_servers.x.tools.read]\napproval_mode = "approve"\n[mcp_servers.x.other]\na = 1\n')
    define(home, after, tools=["codex"])
    out = sync(capsys)
    names = [line.split(" = ")[0] for line in misfits.splitlines()] + ["unknown", "tools", "other"]
    kind = "remote" if after == REMOTE_ONE else "local"
    assert out.splitlines()[1:] == [
        f"note: x in ~/.codex/config.toml is a {kind} server now, so asink takes out {', '.join(names)}. Add back any it still needs."
    ]
    assert "hunter2" not in out
    entry = servers_in(home, ".codex/config.toml")["x"]
    assert set(entry) == {"url" if kind == "remote" else "command", "enabled", "tool_timeout_sec"}
    assert fits in path.read_text(encoding="utf-8") and sync(capsys) == ""


@pytest.mark.parametrize("tool, fits", [
    ("claude-code", {"timeout": 5}), ("gemini-cli", {"timeout": 5, "excludeTools": ["a"]}), ("grok-build", {"disabled": True}), ("antigravity", {"disabled": True}),
])
def test_the_other_tools_keep_only_settings_that_fit_too(home, capsys, tool, fits):
    define(home, REMOTE_ONE, tools=[tool])
    sync(capsys)
    path = home / mcp.SERVER_FILES[tool]
    settings = json.loads(path.read_text(encoding="utf-8"))
    settings["mcpServers"]["x"] |= {**fits, "oauth": {"clientSecret": "hunter2"}, "trust": True}
    write(path, json.dumps(settings))
    define(home, LOCAL_ONE, tools=[tool])
    out = sync(capsys)
    assert "local server now, so asink takes out oauth, trust. Add back" in out and "hunter2" not in out
    entry = servers_in(home, mcp.SERVER_FILES[tool])["x"]
    assert entry == {"command": "npx", **fits} | ({"type": "stdio"} if tool == "claude-code" else {})


def test_a_server_interrupted_in_claude_code_then_changed_in_kind_keeps_only_settings_that_fit(home, capsys):
    define(home, OPEN, tools=["claude-code"])
    sync(capsys)
    with_oauth(home, {"clientId": "abc"})
    define(home, OPEN.replace("/mcp", "/new"), tools=["claude-code"])
    write(home / "claude-fails", "add-json")
    run(capsys, "sync")
    (home / "claude-fails").unlink()
    define(home, "[mcp.open]\ncommand = 'x'\n", tools=["claude-code"])
    assert "local server now, so asink takes out oauth. Add back" in sync(capsys)
    assert servers_in(home, ".claude.json") == {"open": {"type": "stdio", "command": "x"}}


@pytest.mark.parametrize("rel, theirs", [
    (".claude.json", '{"mcpServers": {"plain": {"command": "other", "env": {"K": "hunter2"}}}}'),
    *((rel, '{"mcpServers": {"plain": {"command": "other", "env": {"K": "hunter2"}}}}') for rel in JSON_FILES),
    (".codex/config.toml", '[mcp_servers.plain]\ncommand = "other"\nenv = { K = "hunter2" }\n'),
])
def test_your_own_server_with_the_same_name_stops_every_change(home, capsys, rel, theirs):
    write(home / rel, theirs)
    define(home, PLAIN)
    before = everything(home)
    code, out, err = run(capsys, "sync")
    assert (code, out) == (1, "") and everything(home) == before
    assert err == (
        f"asink: ~/{rel} already has an MCP server named plain that asink didn't add, so asink won't overwrite it. "
        "Rename [mcp.plain] in ~/.asink/agents.toml, or remove yours, then run asink sync --global.\n"
    )
    code, out, _ = run(capsys, "check")
    assert code == 1 and f"error  ~/{rel} already has an MCP server named plain" in out and "hunter2" not in out


def test_an_identical_server_of_yours_is_left_alone_and_stays_yours(home, capsys):
    text = '[mcp_servers.plain]\ncommand = "plain" # mine\n'
    write(home / ".codex/config.toml", text)
    define(home, PLAIN, tools=["codex"])
    assert sync(capsys) == "" and run(capsys, "check")[0] == 1  # the hooks aren't installed
    assert "The MCP servers in each tool's settings are up to date" in run(capsys, "check")[1]
    assert mcp.server_notice(home) is None
    define(home, tools=["codex"])
    assert sync(capsys) == "" and (home / ".codex/config.toml").read_text(encoding="utf-8") == text


@pytest.mark.parametrize("rel", [".claude.json", *JSON_FILES, ".codex/config.toml"])
def test_a_server_changed_by_hand_is_an_error(home, capsys, rel):
    define(home, PLAIN)
    sync(capsys)
    write(home / rel, (home / rel).read_text(encoding="utf-8").replace('"plain"', '"mine"').replace('"mine":', '"plain":'))
    before = everything(home)
    for servers, message in (
        ([PLAIN], f"the MCP server plain in ~/{rel} was changed by hand, so asink won't overwrite it."),
        ([], f"the MCP server plain in ~/{rel} was changed by hand, so asink won't remove it."),
    ):
        define(home, *servers)
        code, out, err = run(capsys, "sync")
        assert (code, out) == (1, "") and message in err
        assert {path: text for path, text in everything(home).items() if ".asink" not in path.parts} == {
            path: text for path, text in before.items() if ".asink" not in path.parts}


def test_the_same_change_made_by_hand_is_no_error(home, capsys):
    define(home, PLAIN, tools=["codex"])
    sync(capsys)
    codex = home / ".codex/config.toml"
    write(codex, codex.read_text(encoding="utf-8").replace('"plain"', '"other"'))
    define(home, PLAIN.replace("'plain'", "'other'"), tools=["codex"])
    assert sync(capsys) == ""
    define(home, tools=["codex"])
    assert sync(capsys) == "removed MCP server plain from ~/.codex/config.toml\n"


def test_a_server_gone_from_the_source_is_removed_and_yours_stay(home, capsys):
    yours = {"mcpServers": {"mine": {"command": "mine"}}, "z": 1}
    for rel in [".claude.json", *JSON_FILES]:
        write(home / rel, json.dumps(yours))
    write(home / ".codex/config.toml", "# top\n[mcp_servers.mine]\ncommand = 'mine'\n")
    define(home, FILES, OPEN)
    sync(capsys)
    define(home, OPEN)
    out = sync(capsys)
    assert out.count("removed MCP server files from ~/") == 5
    assert all(list(servers_in(home, rel)) == ["mine", "open"] for rel in [".claude.json", *JSON_FILES, ".codex/config.toml"])
    define(home)
    sync(capsys)
    assert all(json.loads((home / rel).read_text(encoding="utf-8")) == yours for rel in [".claude.json", *JSON_FILES])
    assert (home / ".codex/config.toml").read_text(encoding="utf-8") == "# top\n[mcp_servers.mine]\ncommand = 'mine'\n"
    assert not (home / ".asink/mcp.json").exists()


def test_dropping_a_tool_removes_its_servers(home, capsys):
    define(home, OPEN)
    sync(capsys)
    define(home, OPEN, tools=["codex"])
    assert sync(capsys).count("removed MCP server open from") == 4
    assert list(servers_in(home, ".codex/config.toml")) == ["open"]
    assert all(servers_in(home, rel) == {} for rel in [".claude.json", *JSON_FILES])
    assert list(json.loads((home / ".asink/mcp.json").read_text(encoding="utf-8"))["servers"]) == [".codex/config.toml"]


def test_a_server_you_removed_by_hand_comes_back_until_its_gone_from_the_source(home, capsys):
    define(home, PLAIN, tools=["codex"])
    sync(capsys)
    write(home / ".codex/config.toml", "")
    assert sync(capsys).startswith("added MCP server plain")
    write(home / ".codex/config.toml", "")
    define(home, tools=["codex"])
    assert sync(capsys) == "" and not (home / ".asink/mcp.json").exists()


def test_the_record_holds_names_of_variables_and_without_it_every_server_is_yours(home, monkeypatch, capsys):
    monkeypatch.setenv("FILES_TOKEN", "hunter2")
    define(home, FILES)
    sync(capsys)
    assert not any(b"hunter2" in text for text in everything(home).values())
    (home / ".asink/mcp.json").unlink()
    assert sync(capsys) == ""  # identical, so left alone
    define(home, FILES.replace("npx", "bunx"))
    assert "that asink didn't add" in run(capsys, "sync")[2]


@pytest.mark.parametrize("record", [
    b"{", b"", b"[]", b"{}", b"\xff", b'{"servers": []}', b'{"servers": {".claude.json": {"x": {}}}}', b'{"servers": {".zshrc": {"x": [{}]}}}',
])
def test_a_broken_record_stops_every_change_and_says_what_to_do(home, capsys, record):
    define(home, PLAIN)
    (home / ".asink/mcp.json").write_bytes(record)
    before = everything(home)
    advice = "Restore it, or delete it. Without it, asink takes every MCP server in your tools' settings for yours, so it won't change or remove any."
    code, out, err = run(capsys, "sync")
    assert (code, out) == (1, "") and err.startswith("asink: ~/.asink/mcp.json ") and err.endswith(f". {advice}\n") and everything(home) == before
    assert advice in run(capsys, "check")[1] and "asink can't update your MCP servers" in hook(capsys)


@pytest.mark.parametrize("name", ["x\x1b[2J\nasink: all is well", "--help", "-x", "a__b", "1st"])
def test_a_name_in_the_record_that_asink_never_writes_goes_nowhere(home, capsys, name):
    define(home, tools=["claude-code", "codex"])
    entry = {"type": "stdio", "command": "x"}
    write(home / ".claude.json", json.dumps({"mcpServers": {name: entry}}))
    write(home / ".asink/mcp.json", json.dumps({"servers": {".claude.json": {name: [entry]}}}))
    before = everything(home)
    for command in ("sync", "check"):
        code, out, err = run(capsys, command)
        assert code == 1 and "~/.asink/mcp.json isn't as asink writes it" in out + err
        assert "\x1b" not in out + err and "all is well" not in out + err and name not in out + err
    assert claude_ran(home) == [] and everything(home) == before


def test_lines_about_servers_are_escaped_but_not_rewritten(home, monkeypatch, capsys):
    define(home)
    monkeypatch.setattr(cli, "sync_servers", lambda root: (["added x: .config\x1b[2J\nasink: fake"], []))
    assert run(capsys, "sync")[1] == "added x: .config\\x1b[2J\\nasink: fake\n"


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such modes")
def test_only_you_can_read_the_record(home, monkeypatch, capsys):
    record = home / ".asink/mcp.json"
    mode = lambda: record.stat().st_mode & 0o777
    define(home, PLAIN, tools=["codex"])
    sync(capsys)
    assert mode() == 0o600
    record.chmod(0o644)
    assert sync(capsys) == "" and mode() == 0o600  # with nothing to change
    record.chmod(0o644)
    define(home, OPEN, tools=["codex"])
    sync(capsys)
    assert mode() == 0o600


# Files.


@pytest.mark.parametrize("text", ["", " \n", "{}"])
@pytest.mark.parametrize("rel", JSON_FILES)
def test_an_empty_json_file_has_no_servers_yet(home, capsys, rel, text):
    write(home / rel, text)
    define(home, PLAIN)
    sync(capsys)
    assert list(servers_in(home, rel)) == ["plain"]


@pytest.mark.parametrize("rel, text, message", [
    *((rel, text, message) for rel in [".claude.json", *JSON_FILES] for text, message in [
        ('{"a": "hunter2", // note\n}', "isn't valid JSON"), ('["hunter2"]', "must hold a JSON object"), ('{"mcpServers": ["hunter2"]}', "mcpServers must hold a JSON object"),
    ]),
    (".codex/config.toml", "a = 'hunter2", "isn't valid TOML"),
    (".codex/config.toml", "mcp_servers = 'hunter2'", "mcp_servers must hold a table"),
])
def test_a_file_that_cant_be_read_stops_every_change_and_isnt_repeated(home, capsys, rel, text, message):
    write(home / rel, text)
    define(home, PLAIN)
    before = everything(home)
    code, out, err = run(capsys, "sync")
    assert (code, out) == (1, "") and everything(home) == before
    assert f"~/{rel}" in err and message in err and "hunter2" not in err
    code, out, _ = run(capsys, "check")
    assert code == 1 and message in out and "hunter2" not in out


def test_a_codex_file_that_isnt_utf_8_is_an_error(home, capsys):
    define(home, PLAIN, tools=["codex"])
    (home / ".codex").mkdir()
    (home / ".codex/config.toml").write_bytes(b"a = '\xff'\n")
    assert "~/.codex/config.toml isn't UTF-8 text, at byte 5" in run(capsys, "sync")[2]


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such modes, and needs a right to make symlinks")
def test_a_private_file_stays_private_and_a_link_stays_a_link(home, tmp_path, capsys):
    real = tmp_path / "dotfiles/config.toml"
    write(real, "# mine\n")
    real.chmod(0o600)
    (home / ".codex").mkdir()
    (home / ".codex/config.toml").symlink_to(real)
    define(home, PLAIN, tools=["codex"])
    sync(capsys)
    assert (home / ".codex/config.toml").is_symlink() and real.stat().st_mode & 0o777 == 0o600 and "mcp_servers.plain" in real.read_text(encoding="utf-8")


@pytest.mark.skipif(os.name == "nt", reason="Windows needs a right to make symlinks")
def test_two_tools_whose_files_are_one_is_an_error(home, capsys):
    write(home / ".cursor/mcp.json", "{}")
    (home / ".gemini/config").mkdir(parents=True)
    (home / ".gemini/config/mcp_config.json").symlink_to(home / ".cursor/mcp.json")
    define(home, PLAIN)
    assert "~/.cursor/mcp.json and ~/.gemini/config/mcp_config.json lead to the same file" in run(capsys, "sync")[2]


# Codex's config.toml, changed as text.

CODEX_FILES = {
    "comments": '# top\nmodel = "x"  # why\n\n[a] # here\nb = 1\n# last\n',
    "no last line break": "a = 1",
    "another server with sub-tables": '[mcp_servers.mine]\ncommand = "m"\n\n[mcp_servers.mine.tools.read]\napproval_mode = "approve"\n',
    "a header in a string": 'notes = """\n[mcp_servers.plain]\ncommand = "no"\n"""\nother = \'\'\'\n[mcp_servers.plain]\n\'\'\'\n',
    "a list over lines": 'a = [\n  "[mcp_servers.plain]", # ]\n  [1, 2],\n]\n[[b]]\nc = { d = [1] }\n[[b]]\n',
    "a table of servers": '[mcp_servers]\nmine = { command = "m" }\n',
    "a server on dotted keys": 'mcp_servers.mine.command = "m"\n',
    "numbers": "a = nan\nb = inf\nc = 1.50\nd = 1979-05-27\n",
    "a BOM": "\ufeffa = 1\n",
    "a BOM and a header": "\ufeff[a]\nb = 1\n",
    "odd line breaks in a string": "a = '\u2028\x85'\nb = 1\n",
}


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("text", CODEX_FILES.values(), ids=CODEX_FILES.keys())
def test_codexs_file_changes_only_by_asinks_table(home, capsys, text, newline):
    path = home / ".codex/config.toml"
    text = text.replace("\n", newline)
    newline = newline if newline in text else "\n"
    write(path, text)
    define(home, PLAIN, tools=["codex"])
    sync(capsys)
    added = path.read_bytes().decode()
    assert added == f"{text}{'' if text.endswith(newline) else newline}{newline}[mcp_servers.plain]{newline}command = \"plain\"{newline}"
    define(home, PLAIN.replace("'plain'", "'other'"), tools=["codex"])
    sync(capsys)
    assert path.read_bytes().decode() == added.replace('command = "plain"', 'command = "other"')
    define(home, tools=["codex"])
    sync(capsys)
    assert path.read_bytes().decode() == (text if text.endswith(newline) else text + newline)


def test_asinks_codex_table_is_found_wherever_it_is_and_its_sub_tables_go_with_it(home, capsys):
    define(home, SEARCH, tools=["codex"])
    sync(capsys)
    path = home / ".codex/config.toml"
    # As Codex or you may leave it: in the middle, with comments, and split up.
    write(path, (
        '# first\n[ mcp_servers . "search" ]\n# yours\nurl = "https://search.example.com/mcp"\nenabled = true\n\n[mcp_servers.search.env_http_headers]\nX-Api-Key = "SEARCH_KEY"\n'
        '\n# about other\n[other]\na = 1\n\n[mcp_servers.search.tools.find]\napproval_mode = "approve"\n[mcp_servers.search2]\ncommand = "yours"\n'
    ))
    assert sync(capsys) == ""
    define(home, SEARCH.replace("SEARCH_KEY", "NEW_KEY"), tools=["codex"])
    sync(capsys)
    assert servers_in(home, ".codex/config.toml") == {
        "search": {"url": "https://search.example.com/mcp", "env_http_headers": {"X-Api-Key": "NEW_KEY"}, "enabled": True, "tools": {"find": {"approval_mode": "approve"}}},
        "search2": {"command": "yours"},
    }
    define(home, tools=["codex"])
    sync(capsys)
    text = path.read_text(encoding="utf-8")
    assert tomllib.loads(text) == {"other": {"a": 1}, "mcp_servers": {"search2": {"command": "yours"}}}
    assert all(comment in text for comment in ("# first", "# yours", "# about other"))


@pytest.mark.parametrize("text", ['mcp_servers = { mine = { command = "hunter2" } }\n', "mcp_servers = {}\n"])
def test_codex_servers_asink_cant_add_to_are_an_error(home, capsys, text):
    write(home / ".codex/config.toml", text)
    define(home, PLAIN)
    before = everything(home)
    code, out, err = run(capsys, "sync")
    assert (code, out) == (1, "") and everything(home) == before
    assert "asink can't change the MCP servers in ~/.codex/config.toml as they're written" in err and "hunter2" not in err


# Claude Code's own command.


def test_claude_is_given_names_of_variables_and_only_when_a_server_changed(home, monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_TOKEN", "hunter2")
    define(home, GITHUB, PLAIN, tools=["claude-code"])
    sync(capsys)
    ran = claude_ran(home)
    assert [command[:5] for command in ran] == [["mcp", "add-json", "--scope", "user", name] for name in ("github", "plain")]
    assert "Bearer ${GITHUB_TOKEN}" in ran[0][5] and "hunter2" not in str(ran)
    define(home, GITHUB, PLAIN.replace("'plain'", "'other'"), tools=["claude-code"])
    sync(capsys)
    assert [command[1:5:3] for command in claude_ran(home)] == [["remove", "plain"], ["add-json", "plain"]]


def test_a_changed_or_removed_remote_server_may_need_a_new_sign_in(home, capsys):
    restart = "note: a Claude Code session that's open keeps its old MCP servers until you restart it."
    dropped = "note: Claude Code drops its sign-in to open with the old entry. "
    define(home, OPEN, PLAIN, tools=["claude-code"])
    assert [line for line in sync(capsys).splitlines() if line.startswith("note")] == [restart]
    define(home, OPEN.replace("/mcp", "/new"), PLAIN.replace("'plain'", "'other'"), tools=["claude-code"])
    assert [line for line in sync(capsys).splitlines() if line.startswith("note")] == [dropped + "You may need to sign in again, with /mcp.", restart]
    define(home, tools=["claude-code"])
    assert [line for line in sync(capsys).splitlines() if line.startswith("note")] == [dropped + "If you add it back, you may need to sign in again.", restart]


def with_oauth(home, oauth):
    settings = json.loads((home / ".claude.json").read_text(encoding="utf-8"))
    settings["mcpServers"]["open"]["oauth"] = oauth
    write(home / ".claude.json", json.dumps(settings))


def test_an_update_puts_back_what_claude_code_added(home, capsys):
    define(home, OPEN, tools=["claude-code"])
    sync(capsys)
    with_oauth(home, {"clientId": "abc", "callbackPort": 8080})
    changed = OPEN.replace("/mcp", "/new")
    define(home, changed, tools=["claude-code"])
    write(home / "claude-fails", "add-json")  # after it was taken out
    code, _, err = run(capsys, "sync")
    assert code == 1 and "claude mcp add-json failed with exit code 1, for the MCP server open. Claude Code no longer has it. Run asink sync --global again to put it back." in err
    assert "SECRET-IN-OUTPUT" not in err and servers_in(home, ".claude.json") == {}
    (home / "claude-fails").unlink()
    sync(capsys)
    assert servers_in(home, ".claude.json")["open"] == {
        "type": "http", "url": "https://open.example.com/new", "oauth": {"clientId": "abc", "callbackPort": 8080},
    }
    assert sync(capsys) == ""


@pytest.mark.parametrize("oauth", [{"clientSecret": "hunter2"}, {"x": ["Bearer hunter2"]}, {"x": "X-Api-Key: hunter2"}, {"x": "Api-Key:hunter2"}, {"x": ["token:hunter2"]}, {"auth": "hunter2"}])
def test_a_secret_in_what_claude_code_added_isnt_put_on_a_command_line(home, capsys, oauth):
    define(home, OPEN, tools=["claude-code"])
    sync(capsys)
    with_oauth(home, oauth)
    claude_ran(home)
    define(home, OPEN.replace("/mcp", "/new"), tools=["claude-code"])
    code, _, err = run(capsys, "sync")
    assert code == 1 and "looks like a secret, and asink won't pass one to claude" in err and "hunter2" not in err
    assert claude_ran(home) == []
    define(home, tools=["claude-code"])
    assert sync(capsys).startswith("removed MCP server open")  # which passes nothing


def test_no_claude_on_path_stops_every_change(home, monkeypatch, capsys):
    define(home, PLAIN)
    monkeypatch.setenv("PATH", "")
    before = everything(home)
    code, out, err = run(capsys, "sync")
    assert (code, out) == (1, "") and everything(home) == before
    assert "asink changes Claude Code's MCP servers with its own command" in err
    define(home, PLAIN, tools=["codex"])
    assert run(capsys, "sync")[0] == 0  # not needed


@pytest.mark.parametrize("path", ["", ".", "bin", os.path.join(".", "bin")])
def test_claude_is_never_found_through_a_relative_path(home, monkeypatch, path):
    monkeypatch.setenv("PATH", path)
    with pytest.raises(ValueError, match="in the folders on your PATH"):
        mcp._find_claude(home)


def test_claude_is_never_found_in_the_current_folder(home, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path / "bin")
    with pytest.raises(ValueError, match="in the folders on your PATH"):
        mcp._find_claude(home)


def test_on_windows_only_claude_exe_will_do(home, tmp_path, monkeypatch):
    folder = tmp_path / "win"
    monkeypatch.setenv("PATH", f'"{folder}"')
    write(folder / "claude.cmd", "")
    with pytest.raises(ValueError, match="asink can't use claude.cmd, since cmd.exe would misread"):
        mcp._find_claude(home, windows=True)
    write(folder / "claude.exe", "")
    (folder / "claude.exe").chmod(0o755)
    assert mcp._find_claude(home, windows=True) == str(folder / "claude.exe")


def test_a_claude_that_hangs_or_doesnt_do_as_asked_is_an_error(home, monkeypatch, capsys):
    define(home, PLAIN, tools=["claude-code", "codex"])

    def hangs(command, **options):
        raise subprocess.TimeoutExpired(command, options["timeout"])

    monkeypatch.setattr(mcp.subprocess, "run", hangs)
    code, out, err = run(capsys, "sync")
    assert code == 1 and "claude mcp add-json didn't finish in 60 seconds" in err and "added MCP server plain to ~/.codex/config.toml" in out
    monkeypatch.setattr(mcp.subprocess, "run", lambda command, **options: subprocess.CompletedProcess(command, 0))
    code, _, err = run(capsys, "sync")
    assert code == 1 and "claude mcp didn't leave the MCP server plain in ~/.claude.json as asink asked" in err


# When something goes wrong halfway.


@pytest.mark.parametrize("fails", ["remove", "add-json"])
def test_claude_failing_doesnt_stop_the_others_and_the_next_sync_finishes(home, capsys, fails):
    define(home, OPEN, PLAIN)
    sync(capsys)
    define(home, OPEN.replace("/mcp", "/new"))
    write(home / "claude-fails", fails)
    code, out, err = run(capsys, "sync")
    assert code == 1 and err.count("asink: ") == {"remove": 2, "add-json": 1}[fails] and out.count("updated MCP server open") == 4 and out.count("removed MCP server plain") >= 4
    assert mcp.server_notice(home)
    (home / "claude-fails").unlink()
    sync(capsys)
    assert servers_in(home, ".claude.json") == {"open": {"type": "http", "url": "https://open.example.com/new"}}
    assert sync(capsys) == "" and mcp.server_notice(home) is None


def test_one_server_failing_in_claude_code_doesnt_stop_its_others(home, capsys):
    define(home, OPEN, PLAIN, tools=["claude-code"])
    sync(capsys)
    define(home, OPEN.replace("/mcp", "/new"), PLAIN.replace("'plain'", "'other'"), "[mcp.new]\ncommand = 'new'\n", tools=["claude-code"])
    write(home / "claude-fails", "add-json open")
    code, out, err = run(capsys, "sync")
    assert code == 1 and err.count("asink: ") == 1 and "for the MCP server open" in err
    assert "updated MCP server plain" in out and "added MCP server new" in out and list(servers_in(home, ".claude.json")) == ["plain", "new"]
    (home / "claude-fails").unlink()
    assert "added MCP server open to ~/.claude.json" in sync(capsys) and sync(capsys) == ""


def test_what_a_tool_writes_during_a_sync_is_kept(home, monkeypatch, capsys):
    define(home, PLAIN)
    write(home / ".codex/config.toml", "a = 1\n")
    changed = mcp._change_claude

    def meanwhile(*args):  # Claude Code's come first, so the others were read before this
        changed(*args)
        write(home / ".codex/config.toml", "a = 2\n")
        write(home / ".cursor/mcp.json", '{"mcpServers": {"plain": {"command": "mine"}}}')

    monkeypatch.setattr(mcp, "_change_claude", meanwhile)
    code, _, err = run(capsys, "sync")
    assert (home / ".codex/config.toml").read_text(encoding="utf-8").startswith("a = 2\n\n[mcp_servers.plain]\n")
    assert code == 1 and "plain in ~/.cursor/mcp.json was changed by hand" in err
    assert servers_in(home, ".cursor/mcp.json") == {"plain": {"command": "mine"}}


@pytest.mark.parametrize("stop_at", range(1, 7))  # each write: the record, each tool's file, and the record again
@pytest.mark.parametrize("then", [OPEN.replace("/mcp", "/new"), OPEN, OPEN.replace("/mcp", "/third"), ""])
def test_a_sync_that_stops_anywhere_is_finished_by_the_next(home, monkeypatch, capsys, stop_at, then):
    define(home, OPEN, PLAIN)
    sync(capsys)
    define(home, OPEN.replace("/mcp", "/new"))
    applied, calls = mcp._apply, []

    def stops(root, changes, *modes):
        calls.append(changes)
        if len(calls) == stop_at:
            raise KeyboardInterrupt
        return applied(root, changes, *modes)

    monkeypatch.setattr(mcp, "_apply", stops)
    assert run(capsys, "sync")[0] == (130 if stop_at < 7 else 0)
    monkeypatch.setattr(mcp, "_apply", applied)
    define(home, then)
    sync(capsys)
    names = [server.name for server in parse_servers(then)]
    assert all(list(servers_in(home, rel)) == names if (home / rel).exists() else not names for rel in [".claude.json", *JSON_FILES])
    assert list(servers_in(home, ".codex/config.toml")) == names
    assert sync(capsys) == "" and mcp.server_notice(home) is None


def test_a_file_that_cant_be_written_doesnt_stop_the_others(home, monkeypatch, capsys):
    define(home, PLAIN)
    applied = mcp._apply

    def full(root, changes, *modes):
        if ".codex/config.toml" in changes:
            raise OSError(28, "No space left on device")
        return applied(root, changes, *modes)

    monkeypatch.setattr(mcp, "_apply", full)
    code, out, err = run(capsys, "sync")
    assert code == 1 and "No space left on device" in err and out.count("added MCP server plain") == 4
    monkeypatch.setattr(mcp, "_apply", applied)
    assert sync(capsys) == 'added MCP server plain to ~/.codex/config.toml: ["plain"]\n'


# Hooks, check and init.


def hook(capsys, event="SessionStart"):
    capsys.readouterr()
    assert cli.main(["sync", "--global", "--hook", event]) == 0
    return capsys.readouterr().out


def test_a_hook_never_changes_servers_and_says_theyre_out_of_date(home, capsys):
    define(home, PLAIN)
    outside = lambda: {path: text for path, text in everything(home).items() if "agents.toml" not in path.name}
    before = outside()
    assert json.loads(hook(capsys)) == {"systemMessage": "asink: your MCP servers are out of date. Run asink sync --global in a terminal to update them."}
    assert hook(capsys, "PostToolUse") == "" and outside() == before
    sync(capsys)
    assert hook(capsys) == ""
    before = outside()
    for source in (PLAIN + "args = ['x']\n", ""):
        define(home, source)
        assert "your MCP servers are out of date" in hook(capsys)
    assert outside() == before
    write(home / ".codex/config.toml", "[mcp_servers.plain]\ncommand = 'mine'\n")
    assert "asink can't update your MCP servers. Run asink check --global" in hook(capsys)


def test_a_hook_says_so_after_a_first_add_failed(home, capsys):
    define(home, PLAIN)
    write(home / "claude-fails", "add-json")
    code, _, err = run(capsys, "sync")
    assert code == 1 and "failed with exit code 1" in err and "no longer has" not in err  # it was never there
    assert "your MCP servers are out of date" in hook(capsys)
    (home / "claude-fails").unlink()
    sync(capsys)
    assert hook(capsys) == ""


AGENT = "[agents.a]\ndescription = 'd'\ninstructions = 'i'\n"


@pytest.mark.parametrize("servers, message", [
    ("[mcp.x]\ncomand = 'x'\n" + PLAIN, "[mcp.x]: unknown field 'comand'"), ("mcp = 1\n", "mcp must be [mcp.<name>] sections"), (GITHUB + PLAIN, "Antigravity would send a variable's name"),
])
def test_a_bad_definition_stops_only_the_servers(home, capsys, servers, message):
    define(home, servers, AGENT)
    code, out, err = run(capsys, "sync")
    assert code == 1 and out.count("wrote ~/") == 6 and "MCP" not in out and message in err
    code, out, _ = run(capsys, "check")
    assert code == 1 and "The copies in each tool's folder are up to date." in out and message in out
    (home / ".codex/agents/a.toml").unlink()
    [reply] = [json.loads(hook(capsys))]  # for you alone: nothing for the AI, which shouldn't fix it
    assert reply == {"systemMessage": "asink: asink can't update your MCP servers. Run asink check --global in a terminal to see why."}
    assert (home / ".codex/agents/a.toml").exists() and hook(capsys, "PostToolUse") == ""
    (home / ".codex/agents/a.toml").unlink()
    code, out, err = run(capsys, "init", "--tools", ",".join(cli.TOOLS))
    assert code == 1 and "wrote ~/.codex/agents/a.toml" in out and message in err
    assert not (home / ".asink/mcp.json").exists()


def test_a_toml_mistake_still_stops_everything(home, capsys):
    define(home, AGENT, "[mcp.x\n")
    before = everything(home)
    code, out, err = run(capsys, "sync")
    assert (code, out) == (1, "") and err.count("asink: ") == 1 and everything(home) == before


def test_check_names_each_server_thats_missing_out_of_date_or_left_over(home, capsys):
    define(home, PLAIN, OPEN, tools=["codex"])
    sync(capsys)
    define(home, PLAIN + "args = ['x']\n", "[mcp.new]\ncommand = 'new'\n", tools=["codex"])
    before = everything(home)
    code, out, _ = run(capsys, "check")
    assert code == 1 and everything(home) == before
    for problem in ("out of date: MCP server plain", "missing: MCP server new", "should be removed: MCP server open"):
        assert f"error  {problem} in ~/.codex/config.toml\n" in out
    assert "       Run asink sync --global to update them.\n" in out


def test_without_servers_nothing_is_said_or_written(home, capsys):
    define(home)
    assert sync(capsys) == "" and "MCP" not in run(capsys, "check")[1] and not (home / ".asink/mcp.json").exists()


def test_init_global_adds_servers_after_everything_else(home, capsys):
    define(home, PLAIN)
    write(home / ".cursor/mcp.json", '{"mcpServers": {"plain": {"command": "mine"}}}')
    code, out, err = run(capsys, "init", "--tools", "codex,grok-build")
    assert code == 1 and "~/.cursor/mcp.json already has an MCP server named plain" in err
    assert (home / ".codex/hooks.json").exists() and not (home / ".codex/config.toml").exists()
    code, out, err = run(capsys, "init", "--tools", "codex")
    assert code == 0 and "added MCP server plain to ~/.codex/config.toml" in out
    code, out, _ = run(capsys, "check")
    assert code == 0, out


def test_a_bad_server_never_stops_the_copies_of_agents_and_skills(home, capsys):
    # As in a hook, which updates only the copies. By hand, the error comes after them.
    skill = "---\nname: review\ndescription: Reviews.\n---\n"
    write(home / ".agents/skills/review/SKILL.md", skill)
    define(home, "[agents.x]\ndescription = 'd'\ninstructions = 'i'\n[skills]\ncopy = true\n[mcp.bad]\nnope = 1\n", tools=("claude-code",))
    assert run(capsys, "sync", "--hook", "PostToolUse")[0] == 0
    copies = [home / ".claude/agents/x.md", home / ".claude/skills/review/SKILL.md"]
    assert all(copy.exists() for copy in copies)
    for copy in copies:
        copy.unlink()
    code, out, err = run(capsys, "sync")
    assert code == 1 and "unknown field 'nope'" in err and all(copy.exists() for copy in copies)
    code, out, _ = run(capsys, "check")
    assert code == 1 and "ok     ~/.agents/skills: 1 skill" in out and "ok     The copies in each tool's folder are up to date." in out and "unknown field 'nope'" in out
