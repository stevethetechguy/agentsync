"""MCP servers: [mcp.<name>] in ~/.asink/agents.toml, and what asink sync --global does with them."""

import json

import pytest

from asink.mcp import parse_servers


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


@pytest.mark.parametrize("url", ["http://localhost:8000/mcp", "http://127.0.0.1/mcp", "http://[::1]:80/mcp", "https://x.example.com/mcp?team=blue"])
def test_a_plain_url_is_fine(url):
    [server] = parse_servers(f"[mcp.x]\nurl = '{url}'\n")
    assert server.url == url


@pytest.mark.parametrize("args", [
    ["-y", "@scope/server-files", "/srv/docs"], ["run", "--rm", "-i", "-e", "GITHUB_TOKEN", "ghcr.io/x/auth-token:latest"], ["--max-tokens", "4096"],
    ["--sort-key", "name"], ["--from", "git+ssh://git@github.com/x/y"], ["--token", "--verbose"], ["C:\\tools\\x"], ["disk-usage-report-tool"],
])
def test_ordinary_arguments_arent_taken_for_secrets(args):
    [server] = parse_servers(f"[mcp.x]\ncommand = 'x'\nargs = {json.dumps(args)}\nenv = ['GITHUB_TOKEN', 'npm_config_registry']\n")
    assert list(server.args) == args
