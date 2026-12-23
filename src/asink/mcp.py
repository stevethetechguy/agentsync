"""MCP servers, which you define once, in [mcp.<name>] sections in ~/.asink/agents.toml: reading and checking them, and
adding them to each tool's settings in your home folder. Never in a project, since a definition starts a program."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .paths import TOOLS, _named, _short
from .source import SERVER, SOURCE, _read_source, check_tools, parse_sections

# Where each tool in config.toml keeps your MCP servers, in your home folder. Both of Grok Build's forms read .cursor/mcp.json.
SERVER_FILES = {
    "claude-code": ".claude.json",
    "codex": ".codex/config.toml",
    "gemini-cli": ".gemini/settings.json",
    "grok-build": ".cursor/mcp.json",
    "antigravity": ".gemini/config/mcp_config.json",
}
# How each tool's settings name a variable. Codex has fields that hold only names. None: the tool reads none, and would send the
# text as it is, so a server with bearer or headers is an error there. One with env still goes, without it, since a program
# Antigravity starts gets the variables Antigravity was started with. Tested in its CLI 1.6.3. If that changes, change this line.
VARIABLES = {"claude-code": "${{{}}}", "codex": "{}", "gemini-cli": "${{{}}}", "grok-build": "${{env:{}}}", "antigravity": None}
# Names Claude Code keeps for its own servers, and refuses.
CLAUDE_RESERVED = ("workspace", "claude-in-chrome", "computer-use")

SERVER_FIELDS = ("command", "args", "env", "url", "bearer", "headers", "tools")
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
HEADER_NAME = re.compile(r"[A-Za-z0-9._-]+")
NOT_SHOWN = "What's there isn't shown, in case it's a secret."
# How keys that services give out start. No list can be complete.
KEY = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"(?:gh[opusr]|npm|hf|gsk|tvly|figd|ntn|glsa|dop_v1|shp(?:at|ca|pa|ss)|lin_api|[srp]k_(?:live|test)|whsec)[_-][A-Za-z0-9]{8}"
    r"|github_pat_\w{8}|(?:sk|glpat|xai|pypi|xapp|xox[a-z])-[\w-]{8}|(?:AKIA|ASIA)[A-Z0-9]{12}|AIza[\w-]{8}|ya29\.|SG\.[\w-]{8}|eyJ[\w-]{8}"
    r")|-----BEGIN"
)
# A long run of letters and digits, as a key with no known start is, and a variable's name hardly ever.
RANDOM = re.compile(r"(?=[A-Za-z]*\d)[A-Za-z0-9]{20}")
# The end of a name whose value is a secret, once only its letters are left: api_key, X-Api-Key and apiKey are all apikey.
SECRET_NAME = re.compile(
    r"(?:token|secret|password|passwd|passphrase|pwd|credentials?|signature|jwt|bearer|authorization"
    r"|(?:api|access|secret|private|auth|client|subscription|account)key)$|^(?:key|auth|sig|pass|pat)$"
)
# A name with a value after it: NAME=value, as in a query, or at the start, or in quotes, Name: value, as a header is.
ASSIGNED = re.compile(r"""([\w.-]+)["']?(?=\s*=\s*["']?[^\s"'=])|(?:^|["'])([\w.-]+)["']?(?=\s*:\s*["']?[^\s"'/])""")


# Reading [mcp.<name>].


@dataclass(frozen=True)
class Server:
    name: str
    command: str = ""  # or url, never both
    args: tuple[str, ...] = ()
    env: tuple[str, ...] = ()  # names of variables, as in bearer and headers, never their values
    url: str = ""
    bearer: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    tools: tuple[str, ...] = ()  # empty: every tool in config.toml


def load_servers(root: Path) -> list[Server]:
    """The servers in ~/.asink/agents.toml. None if there's no file, which load_agents reports."""
    text = _read_source(root, SOURCE)
    return [] if text is None else parse_servers(text)


def parse_servers(text: str) -> list[Server]:
    """The servers in an agents file, checked. No error repeats a value, in case it's a key pasted where a name belongs."""
    sections = parse_sections(text, SOURCE).get("mcp", {})
    if not isinstance(sections, dict):
        raise ValueError(f"{SOURCE}: mcp must be [mcp.<name>] sections")
    servers = []
    for name, fields in sections.items():
        where = f"{SOURCE}: [mcp.{_named(_short(name))}]"
        if not SERVER.fullmatch(name) or not name[0].isalpha():
            raise ValueError(f"{where}: a server's name is letters, digits, hyphens and single underscores between them, and starts with a letter")
        if not isinstance(fields, dict):
            raise ValueError(f"{where}: must be a section, with fields on the lines below it")
        for key in fields:
            if key not in SERVER_FIELDS:
                raise ValueError(f"{where}: unknown field {_named(key, "'")}. The fields are {', '.join(SERVER_FIELDS)}.")
        if ("command" in fields) == ("url" in fields):
            raise ValueError(f"{where}: needs one of command, for a program on your machine, or url, for a remote server{', not both' if 'url' in fields else ''}")
        kind, others = ("command", ("bearer", "headers")) if "command" in fields else ("url", ("args", "env"))
        for key in others:
            if key in fields:
                raise ValueError(f"{where}: {key} can't go with {kind}. {'Use env for the variables a program gets.' if kind == 'command' else 'It is for a server with command.'}")
        if "command" in fields:
            _check_command(fields["command"], fields.get("args", []), where)
        else:
            _check_url(fields["url"], where)
        _check_variables(fields, where)
        if "tools" in fields:
            check_tools(fields["tools"], where)
        servers.append(Server(
            name, fields.get("command", ""), tuple(fields.get("args", ())), tuple(dict.fromkeys(fields.get("env", ()))),
            fields.get("url", ""), fields.get("bearer", ""), fields.get("headers", {}), tuple(fields.get("tools", ())),
        ))
    return servers


def _check_command(command: object, args: object, where: str) -> None:
    if not isinstance(command, str) or not command.strip() or not command.isprintable():
        raise ValueError(f"{where}: command must be a program's name or path, on one line")
    if not isinstance(args, list) or not all(isinstance(arg, str) and arg.isprintable() for arg in args):
        raise ValueError(f'{where}: args must be a list of text, each on one line, such as ["-y", "some-package"]')
    for key, values in (("command", [command]), ("args", args)):
        if any("$" in value for value in values):
            raise ValueError(f"{where}: {key} has a $, which the tools read differently. List a variable the program needs in env, by name.")
        after_flag = any(  # --api-key, then the key
            re.fullmatch(r"--?[\w.-]+", flag) and _secret_name(flag) and value and not value.startswith("-") for flag, value in zip(values, values[1:])
        )
        if after_flag or any(map(_has_secret, values)):
            raise ValueError(f"{where}: {key} has what looks like a secret. Keep it in a variable the program reads, and list that variable's name in env. {NOT_SHOWN}")


def _check_url(url: object, where: str) -> None:
    if not isinstance(url, str) or not re.fullmatch(r"[!-~]+", url) or "\\" in url:
        raise ValueError(f"{where}: url must be an address such as https://example.com/mcp, with no spaces. {NOT_SHOWN}")
    if "$" in url:
        raise ValueError(f"{where}: url has a $, which the tools read differently. Name a variable in bearer or headers instead.")
    try:
        parts = urlsplit(url)
        host, _ = parts.hostname, parts.port  # an error for a port that isn't a number
    except ValueError:  # whose text can repeat part of the address
        raise ValueError(f"{where}: url isn't an address asink can read. {NOT_SHOWN}") from None
    if "@" in parts.netloc or _has_secret(url):
        raise ValueError(f"{where}: url has what looks like a secret. Keep it in a variable, and name that variable in bearer or headers. {NOT_SHOWN}")
    local = host == "localhost" or host == "::1" or re.fullmatch(r"127(?:\.\d{1,3}){3}", host or "")
    if not host or not (parts.scheme == "https" or parts.scheme == "http" and local):
        raise ValueError(f"{where}: url must start with https://, or with http:// for a server on your own machine, such as http://localhost:8000/mcp")


def _check_variables(fields: dict, where: str) -> None:
    env, headers = fields.get("env", []), fields.get("headers", {})
    if not isinstance(env, list):
        raise ValueError(f'{where}: env must be a list of variables\' names, such as ["GITHUB_TOKEN"], not their values. {NOT_SHOWN}')
    if not isinstance(headers, dict):
        raise ValueError(f'{where}: headers must be a table of headers and variables\' names, such as {{ X-Api-Key = "SEARCH_KEY" }}. {NOT_SHOWN}')
    for key, names in (("env", env), ("bearer", [fields["bearer"]] if "bearer" in fields else []), ("headers", headers.values())):
        if not all(isinstance(name, str) and VARIABLE.fullmatch(name) and not KEY.search(name) and not RANDOM.search(name) for name in names):
            raise ValueError(
                f"{where}: {key} takes the names of variables, such as GITHUB_TOKEN, never their values. "
                f"A name is letters, digits and underscores, and can't look like a key. {NOT_SHOWN}"
            )
    if not all(HEADER_NAME.fullmatch(name) and not KEY.search(name) for name in headers):
        raise ValueError(f"{where}: headers has a header name asink can't use. Names are letters, digits, hyphens, dots and underscores. {NOT_SHOWN}")
    folded = [name.lower() for name in headers] + ["authorization"] * ("bearer" in fields)  # which bearer sends
    if len(set(folded)) < len(folded):
        raise ValueError(f"{where}: sends one header twice. A header's name is the same in any case, and bearer sends Authorization.")


def _secret_name(name: str) -> bool:
    return bool(SECRET_NAME.search(re.sub(r"[^a-z]", "", name.lower())))


def _has_secret(value: str) -> bool:
    """Whether text holds what looks like a secret: a known kind of key, a password in an address, or a value given
    to a name such as token or api_key. Escapes such as %5F are read too."""
    for text in {value, unquote(value)}:
        if KEY.search(text) or re.search(r"\bbearer\s+\S", text, re.IGNORECASE):
            return True
        if re.search(r"://[^/\s?#@]*:[^/\s?#]*@|https?://[^/\s?#]*@", text, re.IGNORECASE):  # ssh://git@host has no secret
            return True
        if any(_secret_name(query or header) for query, header in ASSIGNED.findall(text)):
            return True
    return False


def check_servers(servers: list[Server], tools: list[str]) -> None:
    """An error if a server goes to a tool that can't take it, naming each and how to fix it, before any file is changed."""
    problems = []
    for server in servers:
        gaps = {tool: gap for tool in _tools_of(server, tools) if (gap := _gap(tool, server))}
        if not gaps:
            continue
        rest = [tool for tool in dict.fromkeys(server.tools or tools) if not _gap(tool, server)]
        fix = f"Leave {'it' if len(gaps) == 1 else 'them'} out with tools = {json.dumps(rest)}" if rest else ""
        if any(VARIABLES[tool] is not None for tool in gaps):  # a name is what's wrong
            fix += ", or rename the server" if fix else "Rename the server"
        problems.append(f"{SOURCE}: [mcp.{server.name}]: {', and '.join(gaps.values())}. {fix or 'Give it another tool, or remove it'}.")
    if problems:
        raise ValueError(" ".join(problems))


def _tools_of(server: Server, tools: list[str]) -> list[str]:
    """The tools in config.toml that a server goes to."""
    return [tool for tool in dict.fromkeys(tools) if not server.tools or tool in server.tools]


def _gap(tool: str, server: Server) -> str | None:
    """Why a tool can't take a server, if it can't."""
    if (server.bearer or server.headers) and VARIABLES[tool] is None:
        return f"{TOOLS[tool][0]} would send a variable's name, not its value, so it can't take a server with bearer or headers"
    if tool == "gemini-cli" and "_" in server.name:
        return "Gemini CLI misreads a server's name with _ in it"
    if tool == "claude-code" and server.name in CLAUDE_RESERVED:
        return f"Claude Code keeps the name {server.name} for itself"
    return None


def render_server(tool: str, server: Server) -> dict:
    """A server as a tool's settings hold it, with variables by name only."""
    if tool == "codex":
        entry = {
            "command": server.command, "args": list(server.args), "env_vars": list(server.env),
            "url": server.url, "bearer_token_env_var": server.bearer, "env_http_headers": dict(server.headers),
        }
        return {key: value for key, value in entry.items() if value}
    variable = (VARIABLES[tool] or "").format
    if server.command:
        entry = {
            "type": "stdio" if tool == "claude-code" else "", "command": server.command,
            "args": list(server.args), "env": {name: variable(name) for name in server.env if VARIABLES[tool]},
        }
    else:
        headers = {"Authorization": f"Bearer {variable(server.bearer)}"} if server.bearer else {}
        entry = {
            "type": "http" if tool in ("claude-code", "gemini-cli") else "", "serverUrl" if tool == "antigravity" else "url": server.url,
            "headers": headers | {header: variable(name) for header, name in server.headers.items()},
        }
    return {key: value for key, value in entry.items() if value}
