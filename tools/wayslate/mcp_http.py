"""The HTTP side of the MCP server: which requests it lets in, and one answer for each POST.

Every request runs in a thread of its own. This file knows nothing about tools: ``answer`` turns a message into its reply.
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import os
import re
import socket
import socketserver
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import urlparse

from ._version import __version__
from .mcp_policy import operator_log, operator_stream

HTTP_TIMEOUT = 30  # seconds a client may stay silent before its connection closes
MAX_BODY_BYTES = 2_000_000
LOOPBACK = ("127.0.0.1", "localhost", "::1")
_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def encode_json(payload: dict[str, Any] | list[dict[str, Any]]) -> bytes:
    """Escape every non-ASCII character: a lone surrogate has no UTF-8 encoding."""
    return json.dumps(payload).encode("ascii")


def parse_json(raw: bytes) -> Any:
    try:
        return json.loads(raw.decode("utf-8"))
    except RecursionError:
        raise ValueError("JSON is nested too deeply") from None


# ---- Hosts ----

def normalize_host_header(raw_host: str) -> str:
    match = re.fullmatch(r"(?:\[([0-9a-f:]+)\]|([a-z0-9.-]+))(?::([0-9]{1,5}))?", raw_host.strip().lower())
    if not match or (match[3] and not 1 <= int(match[3]) <= 65535):
        return ""
    return canonical_host(match[1]) if match[1] else match[2]


def canonical_host(host: str) -> str:
    """Give each IPv6 address one spelling, and return "" for a malformed one."""
    if ":" not in host:
        return host.lower()
    try:
        return ipaddress.IPv6Address(host).compressed
    except ValueError:
        return ""


def parse_bind(bind: str) -> tuple[str, int]:
    match = re.fullmatch(r"(?:(?:\[([^\[\]]+)\]|([^:\[\]]*)):)?([0-9]{1,5})", bind.strip())
    if not match or int(match[3]) > 65535:
        raise ValueError(f"invalid HTTP address {bind!r}; use HOST:PORT, or [ADDRESS]:PORT for IPv6")
    if match[1]:
        host = canonical_host(match[1]) if ":" in match[1] else ""
        if not host:
            raise ValueError(f"invalid IPv6 address in {bind!r}")
        return host, int(match[3])
    return match[2] if match[2] is not None else "127.0.0.1", int(match[3])


def _is_domain(name: str) -> bool:
    """Whether every label is a valid ASCII one and the last is not a number, as it is in an IPv4 address."""
    labels = name.split(".")
    return len(name) <= 253 and all(map(_LABEL.fullmatch, labels)) and not labels[-1].isdigit()


class HostRules:
    """The Host headers that a server accepts: whole names, and with ``*.a.b`` every name below a domain."""

    def __init__(self, bind_host: str, allowed: list[str] | None = None):
        self.names = {*LOOPBACK, bind_host.lower()}
        self.suffixes: list[str] = []
        for given in allowed or []:
            if "*" in given:
                domain = given.strip().lower().removeprefix("*.")
                if not given.isascii() or "*" in domain or "." not in domain or not _is_domain(domain):
                    raise ValueError(f"invalid --allow-host value: {given!r}. A wildcard stands for the names below one domain of "
                                     'two labels or more, such as "*.ts.net" or "*.home.arpa"')
                self.suffixes.append("." + domain)
                continue
            name = normalize_host_header(given)
            if not name:
                raise ValueError(f"invalid --allow-host value: {given!r}")
            self.names.add(name)
        self.names.discard("")  # what a malformed Host header normalizes to

    def accepts(self, host: str) -> bool:
        """``host`` is a normalized name, or "" for a malformed header."""
        return host in self.names or host.endswith(tuple(self.suffixes)) and _is_domain(host)


def host_diagnostic(raw_host: str) -> str:
    """What the operator reads about a refused request. A client chose the header, so nothing of a malformed one is printed raw."""
    host = normalize_host_header(raw_host)
    if not host:
        return f"mcp: rejected Host={ascii(raw_host[:200])}: missing, repeated or malformed"
    shown = f"[{host}]" if ":" in host else host
    return f'mcp: rejected Host={shown}; pass --allow-host {shown} or --allow-host "*.ts.net"'


# ---- The server ----

def serve_http(
    bind: str,
    token_env: str | None,
    allow_unauthenticated: bool,
    allow_origins: list[str] | None = None,
    allow_hosts: list[str] | None = None,
    *,
    answer: Callable[[Any], Any],
    timeout: float = HTTP_TIMEOUT,
    server_class: type = ThreadingHTTPServer,
) -> int:
    host, port = parse_bind(bind)
    is_loopback = host.lower() in LOOPBACK
    hosts = HostRules(host, allow_hosts)
    explicit_origins = {o.strip().rstrip("/").lower() for o in (allow_origins or []) if o.strip()}
    expected_token = os.environ.get(token_env, "").strip() if token_env else ""
    if token_env and not expected_token:
        raise ValueError(f"environment variable {token_env} is unset or empty")
    if not is_loopback and not expected_token and not allow_unauthenticated:
        raise ValueError(
            "refusing to bind MCP HTTP server on non-loopback address without --token-env "
            "(or explicit --allow-unauthenticated)"
        )
    operator = sys.stderr  # as it is now, whatever happens to it while requests run
    silence = timeout

    class Handler(BaseHTTPRequestHandler):
        timeout = silence

        def log_message(self, format, *args):  # noqa: A002
            return

        def _check_host(self) -> bool:
            given = self.headers.get_all("Host", [])
            if len(given) == 1 and hosts.accepts(normalize_host_header(given[0])):
                return True
            operator_log(host_diagnostic(given[0] if len(given) == 1 else ""), operator)
            self._send_json(403, {"error": "forbidden host"})  # without the hint: it is for the operator
            return False

        def _check_origin(self) -> bool:
            if len(self.headers.get_all("Origin", [])) > 1:
                return False
            origin = self.headers.get("Origin", "").strip()
            if not origin:
                return True
            try:
                parsed = urlparse(origin)
                if (parsed.scheme not in ("http", "https") or not normalize_host_header(parsed.netloc)
                        or parsed.path not in ("", "/") or parsed.query or parsed.fragment or parsed.params):
                    return False
                return origin.rstrip("/").lower() in explicit_origins or parsed.hostname in LOOPBACK
            except ValueError:
                return False

        def _check_content_type(self) -> bool:
            ctype = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            return len(self.headers.get_all("Content-Type", [])) == 1 and ctype == "application/json"

        def _check_auth(self) -> bool:
            if not expected_token:
                return True
            auth = self.headers.get("Authorization", "")
            prefix = "Bearer "
            if not auth.startswith(prefix):
                return False
            return hmac.compare_digest(auth[len(prefix):].strip().encode(), expected_token.encode())

        def _send_json(self, status: int, body: dict[str, Any] | list[dict[str, Any]], **headers: str) -> None:
            data = encode_json(body)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            if not self._check_host():
                return
            if self.path.rstrip("/") == "/health":
                self._send_json(200, {"status": "ok", "server": "wayslate", "version": __version__})
                return
            if self.path.rstrip("/") in ("", "/mcp"):
                if not self._check_origin():
                    self._send_json(403, {"error": "forbidden origin"})
                    return
                # The transport lets a server without an event stream say so. Clients then keep to POST.
                self._send_json(405, {"error": "this server has no event stream; use POST"}, Allow="POST")
                return
            self._send_json(404, {"error": "not found"})

        def do_POST(self):  # noqa: N802
            if not self._check_host():
                return
            if not self._check_origin():
                self._send_json(403, {"error": "forbidden origin"})
                return
            if not self._check_auth():
                self._send_json(401, {"error": "unauthorized"})
                return
            if not self._check_content_type():
                self._send_json(415, {"error": "Content-Type must be application/json"})
                return
            if self.path.rstrip("/") not in ("", "/mcp"):
                self._send_json(404, {"error": "not found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"error": "invalid Content-Length"})
                return
            if length <= 0 or length > MAX_BODY_BYTES:
                self._send_json(400, {"error": "invalid body size"})
                return
            raw = self.rfile.read(length)
            try:
                msg = parse_json(raw)
            except ValueError as exc:
                self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}})
                return
            resp = answer(msg)
            if resp is None:
                self.send_response(202)
                self.end_headers()
                return
            self._send_json(200, resp)

    class _FastHTTPServer(server_class):
        allow_reuse_address = True
        address_family = socket.AF_INET6 if ":" in host else socket.AF_INET
        request_queue_size = 64  # clients that connect in the same moment. The default of 5 would turn some away

        def server_bind(self):
            # Skip slow reverse-DNS socket.getfqdn() lookups on macOS loopback binds.
            socketserver.TCPServer.server_bind(self)
            host_addr, port_num = self.server_address[:2]
            self.server_name = str(host_addr)
            self.server_port = int(port_num)

    with operator_stream():
        server = _FastHTTPServer((host, port), Handler)
        actual_host, actual_port = server.server_address[:2]
        shown_host = f"[{actual_host}]" if ":" in actual_host else actual_host
        operator_log(f"wayslate mcp listening on http://{shown_host}:{actual_port}/mcp", operator)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    return 0
