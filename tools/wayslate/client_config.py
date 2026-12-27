"""Edit just the Wayslate server entry and validate the resulting configuration."""
import functools
import json
import re
import tomllib
from urllib.parse import urlsplit

from .common import json_layout, json_text

BOM = "\ufeff"  # some Windows editors start a file with it, and neither parser accepts it

# How a client reaches a server: it starts a program (local) or calls an address (remote). An entry with keys of both is
# invalid in some clients, and others pick one of them without a word.
LOCAL_KEYS = frozenset({"command", "args", "env", "cwd", "envFile", "env_vars", "environment"})
ADDRESS_KEYS = frozenset({"url", "httpUrl", "serverUrl"})
REMOTE_KEYS = ADDRESS_KEYS | {"headers", "headersHelper", "oauth", "auth", "bearer_token_env_var", "http_headers", "env_http_headers"}
LOCAL_TYPES = ("stdio", "local")
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")  # the name of an environment variable
# A header or a setting that only names a variable, in the form of one of the clients. Anything else may be the secret itself.
_REFERENCE = re.compile(r"(?:Bearer )?(?:\$\{(?:env:)?NAME\}|\{env:NAME\}|\$NAME)".replace("NAME", VARIABLE.pattern))


def outdated_keys(existing, entry):
    """The keys of an existing entry that must go before it gets ``entry``.

    A local entry keeps its `env` and so on when only the command changes. A remote one keeps nothing about the connection:
    a header with a token for the old address must never reach a new one. Other settings, such as `timeout`, always stay.
    """
    if not ADDRESS_KEYS.isdisjoint(entry):
        return (LOCAL_KEYS | REMOTE_KEYS | {"type"}) & existing.keys()
    return (REMOTE_KEYS | (set() if existing.get("type") in LOCAL_TYPES else {"type"})) & existing.keys()


def _keep_bom(edit):
    """Edit the text behind a byte order mark, and leave the mark where it was."""
    @functools.wraps(edit)
    def wrapper(raw, *args, **options):
        text = raw.removeprefix(BOM)
        return raw[:len(raw) - len(text)] + edit(text, *args, **options)
    return wrapper


def _complete(text):
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return False
    return True


_TOML_KEY = re.compile(r"""\s*(?:"([^"\\]+)"|'([^']+)'|([A-Za-z0-9_-]+))\s*[.=]""")  # the first part of a dotted key


def _servers(data, key):
    if not isinstance(data, dict) or not isinstance(data.get(key, {}), dict):
        raise ValueError(f"expected a configuration object with an optional {key} object")
    return data.get(key, {})


@_keep_bom
def edit_toml(raw, command, uninstall, args=("mcp",), *, entry=None):
    """``entry`` holds the keys of a remote server, and takes the place of ``command`` and ``args``."""
    entry = {"command": command, "args": list(args)} if entry is None else entry
    data = tomllib.loads(raw)
    servers = _servers(data, "mcp_servers")
    if uninstall and "wayslate" not in servers:
        return raw
    if not uninstall and not isinstance(servers.setdefault("wayslate", {}), dict):
        raise ValueError("expected a Wayslate server table")
    dropped = set() if uninstall else outdated_keys(servers["wayslate"], entry) | entry.keys()
    newline = "\r\n" if "\r\n" in raw else "\n"
    kept = []
    in_server = False
    in_parent = False
    in_dropped = False  # below the header of a table such as [mcp_servers.wayslate.env]
    inserted = False
    replaced = ""  # a value being dropped, possibly an array over several lines
    settings = "".join(f"{key} = {json.dumps(value, ensure_ascii=False)}{newline}" for key, value in entry.items())
    for line in raw.splitlines(keepends=True):
        if replaced:
            replaced += line
            if _complete(replaced):
                replaced = ""
            continue
        if line.lstrip().startswith("["):
            try:
                header = tomllib.loads(line)
            except tomllib.TOMLDecodeError:
                pass
            else:
                table = header.get("mcp_servers", {})
                in_server = isinstance(table, dict) and "wayslate" in table
                in_parent = in_server and table["wayslate"] == {}
                in_dropped = in_server and isinstance(table["wayslate"], dict) and not dropped.isdisjoint(table["wayslate"])
                if in_parent and not uninstall:
                    kept.append(line.rstrip("\r\n") + newline + settings)
                    inserted = True
                    continue
        if in_server and uninstall or in_dropped:
            continue
        if in_parent and (key := _TOML_KEY.match(line)) and (key[1] or key[2] or key[3]) in dropped:
            replaced = "" if _complete(line) else line
            continue
        kept.append(line)
    updated = "".join(kept)
    if uninstall:
        servers.pop("wayslate")
        if not servers:
            data.pop("mcp_servers")
    else:
        servers["wayslate"] = {**{key: value for key, value in servers["wayslate"].items() if key not in dropped}, **entry}
        data["mcp_servers"] = servers
        if not inserted:
            if updated and not updated.endswith("\n"):
                updated += newline
            updated += "[mcp_servers.wayslate]" + newline + settings
    parsed = tomllib.loads(updated)
    if uninstall and parsed.get("mcp_servers") == {}:
        parsed.pop("mcp_servers")
    if parsed != data:
        raise ValueError("cannot safely edit this TOML layout")
    return updated


# Mask comments and trailing commas without shifting the offsets of any values.
_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\r\n]*|/\*.*?\*/', re.S)


def _mask(raw):
    text = _TOKEN.sub(lambda m: m[0] if m[0].startswith('"') else " " * len(m[0]), raw)
    return re.sub(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])', lambda m: " " if m[0] == "," else m[0], text)


def _members(text, start):
    decoder = json.JSONDecoder()
    pos = start + 1
    while True:
        pos = re.compile(r"\s*").match(text, pos).end()
        if text[pos] == "}":
            return
        key, end = decoder.raw_decode(text, pos)
        value = re.compile(r"\s*:\s*").match(text, end).end()
        _, end = decoder.raw_decode(text, value)
        yield key, pos, value, end
        comma = re.compile(r"\s*,").match(text, end)
        if not comma:
            return
        pos = comma.end()


def _in_its_layout(raw, data):
    """The file with its new data in the layout that it has, or None when that layout is not a standard one.

    One client keeps its hooks in the same file, and those are never written into a file that would lose its layout.
    """
    plain = raw.replace("\r\n", "\n")
    try:
        style = json_layout(plain) if plain.strip() not in ("", "{}") else (2, True)
    except ValueError:  # comments
        return None
    if style is None or "\r\n" in raw and raw.count("\r\n") != raw.count("\n"):
        return None
    text = json_text(data, style)
    return text.replace("\n", "\r\n") if "\r\n" in raw else text


@_keep_bom
def edit_json(raw, section, entry, *, jsonc):
    raw = raw if raw.strip() else "{}"
    text = _mask(raw) if jsonc else raw
    data = json.loads(text)
    servers = _servers(data, section)
    if entry is None and "wayslate" not in servers:
        return raw
    start = len(text) - len(text.lstrip())
    key = section
    if section in data:
        start = next(v for k, _, v, _ in _members(text, start) if k == section)
        key = "wayslate"
    members = list(_members(text, start))
    if entry is None:
        del servers["wayslate"]
        if standard := _in_its_layout(raw, data):
            return standard
        index = next(i for i, member in enumerate(members) if member[0] == key)
        _, left, _, right = members[index]
        if index + 1 < len(members):
            right = text.index(",", right) + 1
        elif index:
            left = text.index(",", members[index - 1][3])
        else:
            # A trailing comma is masked in text. Remove it if present.
            right = text.index("}", right)
        updated = raw[:left] + raw[right:]
    else:
        if isinstance(servers.get("wayslate"), dict):
            existing_entry = servers["wayslate"]
            outdated = outdated_keys(existing_entry, entry)
            merged = {**{name: value for name, value in existing_entry.items() if name not in outdated}, **entry}
            if isinstance(existing_entry.get("command"), dict) and isinstance(entry.get("command"), dict):
                merged["command"] = {**existing_entry["command"], **entry["command"]}
            entry = merged
        servers["wayslate"] = entry
        data[section] = servers
        if standard := _in_its_layout(raw, data):
            return standard
        encoded = json.dumps(entry if key == "wayslate" else servers, ensure_ascii=False)
        for name, _, left, right in members:
            if name == key:
                updated = raw[:left] + encoded + raw[right:]
                break
        else:
            insert = json.dumps(key) + ": " + encoded + ("," if members else "")
            updated = raw[:start + 1] + insert + raw[start + 1:]
    if json.loads(_mask(updated) if jsonc else updated) != data:
        raise ValueError("cannot safely edit this JSON layout")
    return updated


HIDDEN = "<not shown>"


def _redact_command(value):
    if isinstance(value, dict):
        return {k: v if k in ("path", "args") else HIDDEN for k, v in value.items()}
    return value


def names_variable(value):
    """Whether a text is the name of an environment variable, and not a token that somebody put in its place."""
    from modules.knowledge.secrets import has_secret

    random = len(value) >= 32 and any(c.islower() for c in value) and any(c.isupper() for c in value) and any(
        c.isdigit() for c in value)
    return bool(VARIABLE.fullmatch(value)) and not random and not has_secret(value)


def _shown_address(value):
    """An address without what could be a credential in it."""
    from modules.knowledge.secrets import has_secret

    try:
        parts = urlsplit(value)
    except (ValueError, AttributeError):
        return HIDDEN
    place = parts._replace(netloc=parts.netloc.rpartition("@")[2], query="", fragment="").geturl()
    if has_secret(place):
        return HIDDEN
    return place if place == value else f"{place} (the rest is not shown)"


def _shown(key, value):
    if key in ("type", "args"):
        return value
    if key == "command":
        return _redact_command(value)
    if key in ADDRESS_KEYS:
        return _shown_address(value)
    if key == "bearer_token_env_var" and isinstance(value, str) and names_variable(value):
        return value
    if key in ("headers", "http_headers", "env", "environment") and isinstance(value, dict):
        return {name: text if isinstance(text, str) and _REFERENCE.fullmatch(text) else HIDDEN for name, text in value.items()}
    return HIDDEN


def read_entry(raw, section, *, fmt, jsonc=False):
    """The Wayslate entry of a file as it stands there, or None. It can hold secrets, so nothing prints it."""
    raw = raw.removeprefix(BOM)
    if fmt == "toml":
        data = tomllib.loads(raw)
    else:
        data = json.loads(_mask(raw) if jsonc else raw) if raw.strip() else {}
    return _servers(data, section).get("wayslate")


def address(entry):
    """The address that an entry calls, without what could be a credential in it, or an empty text for a local server."""
    value = next((entry[key] for key in sorted(ADDRESS_KEYS) if key in entry), None) if isinstance(entry, dict) else None
    return "" if value is None else _shown_address(value)


def entry_view(raw, section, *, fmt, jsonc=False):
    """Show only the Wayslate entry: how the client reaches the server, and the variables that it names.

    Everything else is named and never printed, because it may be a secret.
    """
    entry = read_entry(raw, section, fmt=fmt, jsonc=jsonc)
    if entry is None:
        return ""
    entry = {key: _shown(key, value) for key, value in entry.items()} if isinstance(entry, dict) else HIDDEN
    return json.dumps({section: {"wayslate": entry}}, indent=2, ensure_ascii=False) + "\n"
