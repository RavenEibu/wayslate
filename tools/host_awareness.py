"""Report configured local observations and peer reachability."""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tomllib
from pathlib import Path

SCHEMA = "wayslate-hosts/v1"


def _table(value, keys, label):
    if not isinstance(value, dict) or value.keys() - keys:
        raise ValueError(f"{label} must be a table with only {', '.join(sorted(keys))}")


def _strings(value, limit, valid, label):
    if (not isinstance(value, list) or len(value) > limit
            or any(not isinstance(item, str) or not valid(item) for item in value)
            or len(value) != len(set(value))):
        raise ValueError(f"{label} must contain at most {limit} unique valid strings")


def validate_config(config):
    _table(config, {"schema", "local_probes", "peers"}, "host configuration")
    if config.get("schema") != SCHEMA:
        raise ValueError(f"host configuration requires schema {SCHEMA}")
    probes = config.get("local_probes", {})
    _table(probes, {"hostname", "os", "gpu", "vpn_interfaces"}, "local_probes")
    for key in ("hostname", "os", "gpu"):
        if key in probes and not isinstance(probes[key], bool):
            raise ValueError(f"local_probes.{key} must be a boolean")
    _strings(probes.get("vpn_interfaces", []), 16,
             re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._:-]{0,63}").fullmatch, "vpn_interfaces")

    peers = config.get("peers", [])
    if not isinstance(peers, list) or len(peers) > 64:
        raise ValueError("peers must be an array of at most 64 entries")
    names = set()
    for index, peer in enumerate(peers):
        label = f"peers[{index}]"
        _table(peer, {"name", "reachability", "capabilities"}, label)
        name = peer.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", name):
            raise ValueError(f"{label}.name is invalid")
        if name in names:
            raise ValueError(f"duplicate peer name: {name}")
        names.add(name)
        _strings(peer.get("capabilities", []), 32, lambda s: 1 <= len(s) <= 128,
                 f"{label}.capabilities")
        probe = peer.get("reachability")
        _table(probe, {"method", "address", "port", "timeout_ms"}, f"{label}.reachability")
        method, address = probe.get("method"), probe.get("address")
        if method not in ("tcp", "icmp"):
            raise ValueError(f"{label}.reachability.method must be tcp or icmp")
        if not isinstance(address, str) or not re.fullmatch(r"[A-Za-z0-9:][A-Za-z0-9._:%-]{0,252}", address):
            raise ValueError(f"{label}.reachability.address is invalid")
        if method == "tcp" or "port" in probe:
            port = probe.get("port")
            if type(port) is not int or not 1 <= port <= 65535:
                raise ValueError(f"{label}.reachability.port must be an integer from 1 to 65535")
        timeout = probe.get("timeout_ms", 1000)
        if type(timeout) is not int or not 100 <= timeout <= 10000:
            raise ValueError(f"{label}.reachability.timeout_ms must be an integer from 100 to 10000")


def load_config(path: Path, *, optional: bool = False):
    try:
        with path.open("rb") as stream:
            config = json.load(stream) if path.suffix.lower() == ".json" else tomllib.load(stream)
    except FileNotFoundError:
        if optional:
            return {"schema": SCHEMA}
        raise
    validate_config(config)
    return config


def detect_gpu():
    """Detect compute-capable GPUs rather than generic display DRM cards."""
    if any(Path("/dev").glob("nvidia[0-9]*")):
        return True
    if executable := shutil.which("nvidia-smi"):
        try:
            result = subprocess.run([executable, "-L"], capture_output=True, timeout=3)
            if result.returncode == 0 and any(line.startswith(b"GPU ") for line in result.stdout.splitlines()):
                return True
        except (OSError, subprocess.TimeoutExpired):
            pass
    if Path("/dev/kfd").exists():
        return True
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        return True
    return False


def interface_names():
    try:
        return {name for _, name in socket.if_nameindex()}
    except (AttributeError, OSError):
        directory = Path("/sys/class/net")
        return {path.name for path in directory.iterdir()} if directory.is_dir() else None


def peer_reachable(probe):
    timeout = probe.get("timeout_ms", 1000) / 1000
    address = probe["address"]
    if probe["method"] == "tcp":
        try:
            with socket.create_connection((address, probe["port"]), timeout=timeout):
                return True
        except (OSError, UnicodeError):
            return False

    ping = shutil.which("ping")
    if ping is None:
        return None
    flags = ["-n", "1", "-w", str(probe.get("timeout_ms", 1000))] if os.name == "nt" else ["-c", "1"]
    try:
        result = subprocess.run([ping, *flags, address], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return False
    except OSError:
        return None
    if result.returncode == 0:
        return True
    # Some ping implementations use a separate exit status for probe errors.
    return False if result.returncode == 1 else None


def observe(config, *, no_network: bool = False):
    validate_config(config)
    local = {}
    probes = config.get("local_probes", {})
    for name, detector in (("hostname", socket.gethostname), ("os", platform.system), ("gpu", detect_gpu)):
        if probes.get(name):
            local[name] = detector()
    if probes.get("vpn_interfaces"):
        names = interface_names()
        local["vpn_interfaces"] = {
            name: None if names is None else name in names for name in probes["vpn_interfaces"]
        }
    peers = []
    for peer in config.get("peers", []):
        reachable = None if no_network else peer_reachable(peer["reachability"])
        status = "SKIPPED" if no_network else {True: "REACHABLE", False: "UNREACHABLE", None: "UNKNOWN"}[reachable]
        peers.append({"name": peer["name"], "capabilities": peer.get("capabilities", []),
                      "reachable": reachable, "status": status})
    return {"schema": SCHEMA, "local": local, "peers": peers}


def print_human(report, out=None):
    if not report["local"] and not report["peers"]:
        print("No host probes configured.", file=out)
    for name, value in report["local"].items():
        print(f"{name}: {json.dumps(value) if isinstance(value, (dict, bool)) else value}", file=out)
    for peer in report["peers"]:
        capabilities = ", ".join(peer["capabilities"])
        suffix = f" ({capabilities})" if capabilities else ""
        print(f"{peer['name']}: {peer['status']}{suffix}", file=out)


def run(config_path, *, default_path, no_network=False, as_json=False, out=None, err=None):
    try:
        config = load_config((config_path or default_path).expanduser(), optional=config_path is None)
        report = observe(config, no_network=no_network)
    except (OSError, ValueError) as exc:
        print(f"where: {exc}", file=sys.stderr if err is None else err)
        return 1
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2), file=out)
    else:
        print_human(report, out)
    return 0
