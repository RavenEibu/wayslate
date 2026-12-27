"""Write or remove the Wayslate server in the configuration of an MCP client: one that it starts, or one that answers over HTTP.

The files, keys and forms of each client are data in hook_clients.py, and client_config.py edits the text. No token is ever
written, only the name of the environment variable that holds it.
"""
from __future__ import annotations

import contextlib
import difflib
import ipaddress
import re
import shutil
import stat
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from . import _ensure_runtime_paths, common, hook_clients

MCP_CLIENTS = tuple(map(hook_clients.mcp_name, hook_clients.MCP))
EVERY_CLIENT = hook_clients.EVERY_CLIENT


def client_target(client: str) -> dict[str, Any]:
    """The file and entry format of an MCP client, by any of its names."""
    try:
        return hook_clients.mcp_target(client.strip().lower())
    except KeyError:
        raise ValueError(f"unsupported MCP client: {client!r}. Choose from: {', '.join(MCP_CLIENTS)}") from None


def client_config_spec(client: str, override: Path | None = None) -> tuple[Path, str, str]:
    """Return (config_path, format 'json'|'toml', top_level_key) for an MCP client."""
    row = client_target(client)
    return (override.expanduser().resolve() if override else row["path"]), row["format"], row["key"]


def default_launcher() -> tuple[str, list[str]]:
    """Command and arguments that start this same installation from any directory."""
    archive = common._archive()
    if archive is not None:
        return sys.executable, [str(archive.resolve()), "mcp"]
    return "wayslate", ["mcp"]


# ---- A server on another machine ----

def check_remote(url: str, token_env: str | None = None) -> str:
    """Return a clean address, or say what is wrong with it. No message repeats a value that could be a secret."""
    from .client_config import names_variable

    _ensure_runtime_paths()
    from modules.knowledge.secrets import has_secret

    address = url.strip()
    try:
        if re.search(r"""[\s\x00-\x1f\x7f\\"'`<>{}|^$]""", address):  # urlsplit would drop some of these without a word
            raise ValueError
        parts = urlsplit(address)
        valid = parts.scheme in ("http", "https") and parts.hostname and parts.port != 0
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("--url needs the full address of the server, such as https://notes-pc.your-tailnet.ts.net/mcp")
    if "@" in parts.netloc:
        raise ValueError("--url must not hold a user name or a password. Use --token-env VAR, and keep the token in that variable")
    if parts.query or parts.fragment or "?" in address or "#" in address:
        raise ValueError("--url takes no ?query and no #fragment, because a token there would end up in the client's file. "
                         "Use --token-env VAR")
    # Only the path, because in `https://token:8443` a check for secrets would take the port for a value.
    if has_secret(parts.path) or has_secret(unquote(parts.path)):
        raise ValueError("--url must not hold a token or another secret in its path, because it would end up in the client's file. "
                         "Use --token-env VAR, and keep the token in that variable")
    if token_env is not None and not names_variable(token_env):
        raise ValueError("--token-env takes the name of an environment variable, such as WAYSLATE_MCP_TOKEN, never the token itself")
    return address


def is_plain_text(url: str) -> bool:
    """Whether this address sends the token and the answers without encryption beyond this machine."""
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname == "localhost":
        return False
    try:
        return not ipaddress.ip_address(parts.hostname).is_loopback
    except ValueError:
        return True


def remote_notes(url: str, token_env: str | None = None) -> list[str]:
    """What the person should know before clients use this address."""
    notes = []
    if is_plain_text(url):
        notes.append("warning: http:// is not encrypted. Unless a private network such as Tailscale or ZeroTier does it, others on "
                     "the way can read the token and the answers. HTTPS is safer, for example with `tailscale serve`")
    if token_env:
        notes.append(f"note: the client reads the token from {token_env}, so set it where the client starts")
    return notes


def remote_problem(client: str, token_env: str | None = None) -> str:
    """Why a client cannot use a server over HTTP from its file, or an empty text."""
    remote = client_target(client)["remote"]
    if remote is None:
        return ("this client only starts local servers from its file. Add the address in the client's own settings, or install "
                "without --url")
    if token_env and not {"variable", "variable_key"} & remote.keys():
        return ("this client does not read environment variables in a header, so the token would have to stand in its file. "
                "Without --token-env, only the address is written, and you add the token in the client yourself")
    return ""


def remote_entry(client: str, url: str, token_env: str | None = None) -> dict[str, Any]:
    """The keys with which this client calls a server over HTTP. Stops when it cannot."""
    if problem := remote_problem(client, token_env):
        raise ValueError(f"{hook_clients.mcp_name(client.strip().lower())}: {problem}")
    remote = client_target(client)["remote"]
    entry = {**remote.get("fixed", {}), remote["address"]: url}
    if token_env and "variable_key" in remote:
        entry[remote["variable_key"]] = token_env
    elif token_env:
        entry["headers"] = {"Authorization": "Bearer " + remote["variable"] % token_env}
    return entry


# ---- The file of one client ----

def _note_former_entry(client: str, row: dict[str, Any]) -> None:
    """Name the entry that an older release left where the client does not look. Only the person can say if it may go."""
    from .client_config import entry_view
    former = row["former"]()
    if former is None or former == row["path"] or not former.is_file():
        return
    with contextlib.suppress(OSError, ValueError):
        if entry_view(former.read_bytes().decode("utf-8"), row["key"], fmt=row["format"], jsonc=row["comments"]):
            print(f"note: {former} still has a Wayslate entry from an older release, and {client} does not read that file here. "
                  f'Remove it with: wayslate mcp --uninstall {client} --config-path "{former}"', file=sys.stderr)


def installed_entry(client: str) -> Any:
    """The Wayslate entry in the file that a client reads, or None. It can hold secrets, so nothing prints it."""
    from .client_config import read_entry

    target, fmt, key = client_config_spec(client)
    raw = target.read_bytes().decode("utf-8") if target.is_file() else ""
    return read_entry(raw, key, fmt=fmt, jsonc=client_target(client)["comments"])


def _entry_words(entry: Any) -> list[str]:
    """The command line of a server that the client starts. Each client writes it in its own form."""
    command = entry.get("command") if isinstance(entry, dict) else None
    if isinstance(command, list):
        words = command
    else:
        program, place = (command.get("path"), command) if isinstance(command, dict) else (command, entry)
        args = place.get("args") if program else None
        # Somebody can have written anything there, such as a number. A client cannot start that either.
        words = [program, *(args or ())] if program and (args is None or isinstance(args, list)) else []
    return words if all(isinstance(word, str) for word in words) else []


def entry_starts(entry: Any) -> bool:
    """Whether the programs that a local entry names are there. It only looks, and runs nothing."""
    words = _entry_words(entry)
    head = words[:words.index("mcp")] if "mcp" in words else words
    return bool(head) and shutil.which(head[0]) is not None and all(
        Path(word).is_file() for word in head[1:] if word.lower().endswith(".pyz"))


def entry_limits(entry: Any) -> list[str]:
    """What stands behind `mcp` in a local entry, such as --read-only. Somebody chose these limits, so a new entry keeps them."""
    words = _entry_words(entry)
    return words[words.index("mcp") + 1:] if "mcp" in words else []


def _edited(client: str, *, uninstall: bool = False, config_path: Path | None = None, command: str | None = None,
            args: list[str] | None = None, url: str | None = None, token_env: str | None = None) -> tuple[Path, str, str]:
    """Work out the new text of a client's file. Nothing is written. Return (file, its text, the new text)."""
    from .client_config import edit_json, edit_toml

    _ensure_runtime_paths()
    launcher, launcher_args = default_launcher() if command is None else (command, ["mcp"])
    args = list(launcher_args if args is None else args)
    target, fmt, section_key = client_config_spec(client, override=config_path)
    row = client_target(client)
    remote = None if url is None or uninstall else remote_entry(client, check_remote(url, token_env), token_env)
    raw = target.read_bytes().decode("utf-8") if target.is_file() else ""
    if uninstall and not raw.strip():
        return target, raw, raw
    if fmt == "toml":
        return target, raw, edit_toml(raw, launcher, uninstall, args, entry=remote)
    return target, raw, edit_json(raw, section_key, None if uninstall else remote or row["entry"](launcher, args),
                                  jsonc=row["comments"])


def preview_mcp_client(client: str, **options) -> tuple[Path, bool]:
    """Return (the client's file, whether `install_mcp_client` with these options would change it). Nothing is written."""
    from .client_config import read_entry

    target, raw, rendered = _edited(client, **options)
    row = client_target(client)
    before, after = (read_entry(text, row["key"], fmt=row["format"], jsonc=row["comments"]) for text in (raw, rendered))
    return target, before != after


def install_mcp_client(
    client: str,
    *,
    uninstall: bool = False,
    config_path: Path | None = None,
    command: str | None = None,
    args: list[str] | None = None,
    dry_run: bool = False,
    url: str | None = None,
    token_env: str | None = None,
) -> Path:
    """Install or remove Wayslate's MCP server entry in a client's config file.

    ``args`` is the complete argument list. Without a command, the entry starts the
    running installation, including a single-file zipapp. With ``url``, the entry calls
    a server that already runs there, and ``token_env`` names the variable with its token.
    """
    from .client_config import entry_view

    row = client_target(client)
    target, raw, rendered = _edited(client, uninstall=uninstall, config_path=config_path, command=command, args=args, url=url,
                                    token_env=token_env)
    if config_path is None:
        _note_former_entry(client, row)
    if uninstall and not raw.strip():
        return target
    if dry_run:
        # Other entries may hold credentials, so the preview never includes them.
        before, after = (entry_view(text, row["key"], fmt=row["format"], jsonc=row["comments"]).splitlines()
                         for text in (raw, rendered))
        diff = "\n".join(difflib.unified_diff(before, after, "current", "proposed", lineterm="", n=99))
        print(f"[dry-run] {target} (Wayslate entry only)\n{diff or 'no change'}")
        return target
    # Dotfile managers link these files. Write through the link and keep the file's mode.
    destination = target.resolve()
    mode = stat.S_IMODE(destination.stat().st_mode) if destination.exists() else None
    common.atomic_write(destination, rendered.encode("utf-8"), mode=mode)
    action = "removed Wayslate from" if uninstall else "installed Wayslate in"
    print(f"mcp: {action} {target} ({client})")
    return target


def install_every_client(*, url: str | None = None, token_env: str | None = None, **options) -> int:
    """Install the same server in every MCP client on this machine. One that cannot take it is named, and the others go on."""
    found = hook_clients.mcp_installed()
    if not found:
        raise ValueError(f"no MCP client was found on this machine. Name one with --install: {', '.join(MCP_CLIENTS)}")
    installed, failed = 0, 0
    for key in found:
        client = hook_clients.mcp_name(key)
        reason = ("turned off in config/providers.toml" if common.provider_disabled(key) else
                  remote_problem(client, token_env) if url else "")
        if reason:
            print(f"mcp: skipped {client}: {reason}")
            continue
        try:
            install_mcp_client(client, url=url, token_env=token_env, **options)
            installed += 1
        except (OSError, ValueError) as error:
            print(f"mcp: {client} was not changed: {error}", file=sys.stderr)
            failed += 1
    print(f"mcp: {installed} of {len(found)} clients {'would get' if options.get('dry_run') else 'have'} the entry")
    return 1 if failed or not installed else 0
