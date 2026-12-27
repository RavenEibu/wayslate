"""Stdlib-only MCP (Model Context Protocol) server for Wayslate.

Exposes Wayslate's deterministic tools and canonical resources over:
  - stdio (default): newline-delimited JSON-RPC 2.0 and Content-Length framing
    for Claude, Codex, Gemini CLI, Antigravity, Cursor, Windsurf, VS Code, OpenCode, Zed and others.
  - Streamable HTTP (--http host:port): JSON-RPC 2.0 POST endpoint for remote
    MCP clients, Open WebUI, or self-hosted servers (requires --token-env for
    non-loopback binds unless --allow-unauthenticated is explicitly passed).

``--read-only`` refuses every write. ``--shared-only`` serves only the kit and roots
configured as shared, never the private home, private roots, host details or repository diagnostics.
``--profile lite`` offers the five everyday tools only.

This file has the protocol, stdio and the command. The rest is in mcp_policy.py (limits and paths), mcp_tools.py (tools and
resources), mcp_http.py (HTTP) and mcp_install.py (client files), and their public names can also be imported from here.
"""
from __future__ import annotations

import json
import re
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

from . import hook_clients, mcp_http, mcp_install
from ._version import __version__
from .mcp_http import HTTP_TIMEOUT, encode_json, parse_json
from .mcp_http import normalize_host_header as _normalize_host_header  # noqa: F401
from .mcp_http import parse_bind as _parse_bind  # noqa: F401
from .mcp_install import MCP_CLIENTS, default_launcher, install_mcp_client  # noqa: F401
from .mcp_install import client_config_spec as _client_config_spec  # noqa: F401
from .mcp_policy import LITE_TOOLS, PROFILES, ServerPolicy, failure_text, operator_stream, policy, set_policy  # noqa: F401
from .mcp_policy import allowed_path_roots as _allowed_path_roots  # noqa: F401
from .mcp_policy import is_shared as _is_shared  # noqa: F401
from .mcp_tools import (INSTRUCTIONS, TOOLS, USER_RULES_URI, available_tools, call_tool, list_resources,  # noqa: F401
                        list_rules, read_resource, server_instructions)

PROTOCOL_VERSION = "2025-03-26"
SERVER_NAME = "wayslate"
SERVER_VERSION = __version__

MAX_FRAME_BYTES = 10_000_000
MAX_HEADER_LINE = 8_192
MAX_BATCH_SIZE = 100


def handle_message(msg: Any) -> dict[str, Any] | list[dict[str, Any]] | None:
    """Answer one JSON-RPC message or a batch. None means that nothing in it expects an answer."""
    if not isinstance(msg, list):
        return handle_rpc(msg)
    if not msg:
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request: empty batch"}}
    if len(msg) > MAX_BATCH_SIZE:
        return {"jsonrpc": "2.0", "id": None,
                "error": {"code": -32600, "message": f"Invalid Request: batch exceeds {MAX_BATCH_SIZE} items"}}
    return [reply for reply in map(handle_rpc, msg) if reply is not None] or None


def handle_rpc(msg: Any) -> dict[str, Any] | None:
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}

    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}
    is_notification = "id" not in msg

    if method == "notifications/initialized" or (is_notification and str(method).startswith("notifications/")):
        return None

    try:
        if method == "initialize":
            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "instructions": server_instructions(),
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": available_tools()}
        elif method == "tools/call":
            result = call_tool(params.get("name", ""), params.get("arguments"))
        elif method == "resources/list":
            result = {"resources": list_resources()}
        elif method == "resources/read":
            result = read_resource(params.get("uri", ""))
        else:
            if is_notification:
                return None
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
    except Exception as exc:
        if is_notification:
            return None
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32602, "message": failure_text(exc, policy().shared_only)},
        }

    if is_notification:
        return None
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


class _FrameError(ValueError):
    """Malformed Content-Length frame."""


def _read_line(stream, limit: int) -> tuple[bytes, bool]:
    """Return one line and whether it fits. Drop the rest of a longer one without storing it."""
    line = stream.readline(limit + 1)
    if len(line) <= limit:
        return line, True
    tail = line
    while tail and not tail.endswith(b"\n"):
        tail = stream.readline(65_536)
    return line[:limit], False


def _discard(stream, size: int) -> None:
    while size > 0:
        chunk = stream.read(min(size, 65_536))
        if not chunk:
            return
        size -= len(chunk)


def _read_framed_body(stream, header: bytes, fits: bool) -> bytes:
    """Consume the whole frame before reporting an error, so the next message stays readable."""
    lengths = []
    line_fits = fits
    while header.strip():
        name, _, value = header.partition(b":")
        if name.strip().lower() == b"content-length":
            lengths.append((value.strip(), line_fits))
        header, line_fits = _read_line(stream, MAX_HEADER_LINE)
        fits = fits and line_fits
    if not fits:
        if len(lengths) == 1 and lengths[0][1] and re.fullmatch(rb"[0-9]{1,18}", lengths[0][0]):
            _discard(stream, int(lengths[0][0]))
        raise ValueError(f"header line exceeds {MAX_HEADER_LINE} bytes")
    if len(lengths) != 1 or not re.fullmatch(rb"[0-9]{1,18}", lengths[0][0]):
        raise ValueError("invalid Content-Length")
    length = int(lengths[0][0])
    if length > MAX_FRAME_BYTES:
        _discard(stream, length)
        raise ValueError(f"frame exceeds {MAX_FRAME_BYTES} bytes")
    body = stream.read(length)
    if len(body) != length:
        raise ValueError("truncated Content-Length frame")
    return body


def _read_stdio_message(stream) -> tuple[Any, str]:
    """Read either a Content-Length framed or newline-delimited JSON-RPC message."""
    while True:
        raw_line, fits = _read_line(stream, MAX_FRAME_BYTES)
        if not raw_line:
            return None, "eof"
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped[:16].lower().startswith((b"content-length:", b"content-type:")):
            try:
                body = _read_framed_body(stream, stripped, fits and len(raw_line) <= MAX_HEADER_LINE)
                return parse_json(body), "lsp"
            except ValueError as exc:
                raise _FrameError(str(exc)) from exc
        if not fits:
            raise ValueError(f"message exceeds {MAX_FRAME_BYTES} bytes")
        return parse_json(stripped), "jsonl"


def _write_stdio_message(stream, payload: dict[str, Any] | list[dict[str, Any]], framing: str) -> None:
    encoded = encode_json(payload)
    if framing == "lsp":
        header = f"Content-Length: {len(encoded)}\r\n\r\n".encode("ascii")
        stream.write(header + encoded)
    else:
        stream.write(encoded + b"\n")
    stream.flush()


def serve_stdio() -> int:
    with operator_stream():
        return _answer_stdio(sys.stdin.buffer, sys.stdout.buffer)


def _answer_stdio(in_buf, out_buf) -> int:
    while True:
        try:
            msg, framing = _read_stdio_message(in_buf)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            _write_stdio_message(
                out_buf,
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}},
                "lsp" if isinstance(exc, _FrameError) else "jsonl",
            )
            continue
        if framing == "eof":
            return 0
        resp = handle_message(msg)
        if resp is not None:
            _write_stdio_message(out_buf, resp, framing)


def serve_http(
    bind: str,
    token_env: str | None,
    allow_unauthenticated: bool,
    allow_origins: list[str] | None = None,
    allow_hosts: list[str] | None = None,
) -> int:
    return mcp_http.serve_http(bind, token_env, allow_unauthenticated, allow_origins, allow_hosts, answer=handle_message,
                               timeout=HTTP_TIMEOUT, server_class=ThreadingHTTPServer)


def register(commands):
    parser = commands.add_parser(
        "mcp",
        help="run Wayslate's stdlib MCP server or install it into a client (Claude, Codex, Gemini CLI, Antigravity, Cursor, Windsurf, VS Code, OpenCode, Zed)",
    )
    mode = parser.add_mutually_exclusive_group()
    access = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--http",
        metavar="HOST:PORT",
        help="serve MCP over Streamable HTTP instead of stdio (e.g. 127.0.0.1:8765 or [::1]:8765)",
    )
    access.add_argument(
        "--token-env",
        metavar="ENV_VAR",
        help="require Authorization: Bearer $<ENV_VAR> on HTTP requests. With --install --url, the variable from which the client "
             "reads the token",
    )
    access.add_argument(
        "--allow-unauthenticated",
        action="store_true",
        help="explicitly allow non-loopback HTTP bind without a bearer token",
    )
    parser.add_argument(
        "--allow-origin",
        action="append",
        default=[],
        help="allow an explicit Origin header on HTTP requests (repeatable)",
    )
    parser.add_argument(
        "--allow-host",
        action="append",
        default=[],
        metavar="HOST",
        help="accept this Host header on HTTP requests, such as the server's LAN name, or every name below a domain with "
             '"*.ts.net" (repeatable)',
    )
    parser.add_argument(
        "--read-only",
        action="store_true",
        help="refuse every write: no lessons, no pack receipts, and never create or rebuild the index",
    )
    parser.add_argument(
        "--shared-only",
        action="store_true",
        help="serve only the kit and shared roots: no personal rules, private roots, inbox, host details or "
             "repository tools (route, check, doctor, team-status)",
    )
    parser.add_argument(
        "--no-auto-update",
        action="store_true",
        help="answer from the index as it is; run `wayslate index update` yourself",
    )
    parser.add_argument(
        "--profile",
        choices=PROFILES,
        help="lite: offer only the 5 everyday tools, for a model with a small window (default: full)",
    )
    mode.add_argument(
        "--install",
        metavar="CLIENT",
        type=hook_clients.mcp_name,
        choices=(*MCP_CLIENTS, mcp_install.EVERY_CLIENT),
        help=f"install Wayslate MCP config into client ({', '.join(MCP_CLIENTS)}), or into all that are on this machine",
    )
    mode.add_argument(
        "--uninstall",
        metavar="CLIENT",
        type=hook_clients.mcp_name,
        choices=MCP_CLIENTS,
        help="remove Wayslate MCP config from client",
    )
    parser.add_argument(
        "--url",
        help="with --install, connect the client to a server that already runs at this http(s) address, instead of a local one",
    )
    parser.add_argument(
        "--config-path",
        type=Path,
        help="override target config file path for --install / --uninstall",
    )
    parser.add_argument(
        "--command",
        help="executable written into MCP client config (default: wayslate, or this Python and zipapp when run from wayslate.pyz)",
    )
    parser.add_argument(
        "--command-arg",
        action="append",
        default=[],
        metavar="ARG",
        help="argument placed before 'mcp' in MCP client config, with --command (repeatable; use --command-arg=-m for flags)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="preview --install / --uninstall without writing files",
    )
    parser.set_defaults(run=lambda args: run(args, parser))


def _limits(args) -> dict[str, Any]:
    """The flags that restrict a server. They go to the one that starts here, or into the entry that starts it."""
    return {"--read-only": args.read_only, "--shared-only": args.shared_only, "--no-auto-update": args.no_auto_update,
            "--profile": args.profile}


def _reject_unused_flags(args, reject) -> None:
    """Refuse a flag that the selected mode would silently ignore."""
    installing, removing = bool(args.install), bool(args.uninstall)
    url = args.url is not None
    problems = (
        (not args.http and not (installing and url), "--http, or --install with --url", {"--token-env": args.token_env}),
        (not args.http, "--http", {"--allow-unauthenticated": args.allow_unauthenticated,
                                   "--allow-origin": args.allow_origin, "--allow-host": args.allow_host}),
        (not (installing or removing), "--install or --uninstall",
         {"--dry-run": args.dry_run, "--config-path": args.config_path}),
        (not installing, "--install", {"--command": args.command, "--command-arg": args.command_arg, "--url": url}),
        (url, "a server that starts here. With --url, set it where that server runs",
         {"--command": args.command, "--command-arg": args.command_arg, **_limits(args)}),
        (not args.command, "--command", {"--command-arg": args.command_arg}),
        (removing, "a running or installed server", _limits(args)),
        (args.install == mcp_install.EVERY_CLIENT, "one client by its name", {"--config-path": args.config_path}),
    )
    for misplaced, needed, flags in problems:
        for flag, value in flags.items():
            if misplaced and value:
                reject(f"{flag} requires {needed}")


def _install(args, parser) -> int:
    options: dict[str, Any] = {"dry_run": args.dry_run}
    if args.url is not None:
        try:
            options |= {"url": mcp_install.check_remote(args.url, args.token_env), "token_env": args.token_env}
        except ValueError as error:
            parser.error(str(error))
        if mcp_install.is_plain_text(options["url"]):
            print("warning: http:// is not encrypted. Unless a private network such as Tailscale or ZeroTier does it, others on "
                  "the way can read the token and the answers. HTTPS is safer, for example with `tailscale serve`", file=sys.stderr)
        if args.token_env:
            print(f"note: the client reads the token from {args.token_env}, so set it where the client starts", file=sys.stderr)
    else:
        launcher, launcher_args = (args.command, [*args.command_arg, "mcp"]) if args.command else default_launcher()
        limits = [part for flag, value in _limits(args).items() if value for part in ([flag] if value is True else [flag, value])]
        options |= {"command": launcher, "args": [*launcher_args, *limits]}
    if args.install == mcp_install.EVERY_CLIENT:
        return mcp_install.install_every_client(**options)
    install_mcp_client(args.install, config_path=args.config_path, **options)
    return 0


def run(args, parser):
    _reject_unused_flags(args, parser.error)
    if args.install:
        return _install(args, parser)
    if args.uninstall:
        install_mcp_client(args.uninstall, uninstall=True, config_path=args.config_path, dry_run=args.dry_run)
        return 0
    set_policy(read_only=args.read_only, shared_only=args.shared_only, auto_update=not args.no_auto_update,
               profile=args.profile or "full")
    if args.http:
        return serve_http(args.http, args.token_env, args.allow_unauthenticated, args.allow_origin,
                          args.allow_host)
    return serve_stdio()
