#!/usr/bin/env python3
"""Validate bounded evidence contracts; execute only built-in read-only local probes.

Python 3.11+ standard library only. No shell, SQL, remote transport, test launch,
worker launch, or source writes. The capability registry does not grant executable
permission.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tomllib
from typing import Any

PROVENANCE = [
    "target_identity",
    "observed_at",
    "probe_identity",
    "command_or_tool",
    "artifact_hash",
    "cardinality",
]

IDENTITY_DOMAINS = ("origin", "local_head", "local_index", "local_worktree", "runtime")
FRESHNESS_VALUES = {"STABLE", "REVISION_BOUND", "RUNTIME_SNAPSHOT", "VOLATILE", "UNKNOWN"}
REQUEST_MODES = {"AUDIT", "READ_ONLY", "VERIFY", "INSPECT"}
DEFAULT_MODES = {"AUDIT", "READ_ONLY"}
TARGET_KINDS = {"local", "remote", "database", "dataset"}
EXECUTORS = {"deterministic", "fallback"}
RESULT_STATUSES = {"complete", "partial", "failed"}
OBSERVATION_TYPES = {"identity", "artifact", "count", "exit_code", "exists"}
RESUME_STATUSES = {
    "IN_PROGRESS",
    "WAITING_EVIDENCE",
    "WAITING_HUMAN",
    "EXECUTION_ENVIRONMENT_REQUIRED",
    "VERIFYING",
    "BLOCKED",
    "DONE",
}

HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
ISO_TS_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)$")

PARAMS: dict[str, set[str]] = {
    "local.identity": set(),
    "local.read": {"path", "start", "end"},
    "local.search": {"path", "literal"},
    "local.hash": {"path"},
    "local.diff": {"layer", "path"},
    "test.run": {"profile"},
    "sql.select": {"query", "connection_profile"},
    "remote.read": {"path", "start", "end"},
    "remote.search": {"path", "literal"},
    "remote.hash": {"path"},
    "remote.process-status": {"unit"},
    "remote.copy-to-local-temp": {"path"},
    "dataset.filter": {"artifact", "field", "equals"},
    "dataset.count": {"artifact"},
    "dataset.join": {"left", "right", "key"},
}
REQUIRED_PARAMS: dict[str, set[str]] = {
    **{k: set(v) for k, v in PARAMS.items()},
    "local.read": {"path"},
    "remote.read": {"path"},
    "local.diff": {"layer"},
}

_BUILTIN_PROBES: tuple[tuple[str, bool, str], ...] = (
    ("local.identity", False, "local-helper"),
    ("local.read", True, "local-helper"),
    ("local.search", True, "local-helper"),
    ("local.hash", False, "local-helper"),
    ("local.diff", False, "local-helper"),
    ("test.run", True, "contract-only"),
    ("remote.read", True, "contract-only"),
    ("remote.search", True, "contract-only"),
    ("remote.hash", True, "contract-only"),
    ("remote.process-status", True, "contract-only"),
    ("remote.copy-to-local-temp", True, "contract-only"),
    ("sql.select", True, "contract-only"),
    ("dataset.filter", False, "contract-only"),
    ("dataset.count", False, "contract-only"),
    ("dataset.join", False, "contract-only"),
)

DEFAULT_REGISTRY: dict[str, Any] = {
    "version": 1,
    "status": "ACTIVE",
    "default_mode": "AUDIT",
    "accepted_default_modes": ["AUDIT", "READ_ONLY"],
    "policy": {
        "source_mutation": False,
        "remote_mutation": False,
        "runtime_mutation": False,
        "database_mutation": False,
        "git_mutation": False,
        "worker_analysis": False,
        "prefer_deterministic": True,
        "pointer_first": True,
    },
    "probes": [
        {
            "id": pid,
            "preferred_executor": "deterministic",
            "fallback_allowed": fb,
            "mutates_source": False,
            "remote_mutation": False,
            "runtime_mutation": False,
            "database_mutation": False,
            "git_mutation": False,
            "implementation": impl,
            "provenance": list(PROVENANCE),
        }
        for pid, fb, impl in _BUILTIN_PROBES
    ],
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def encoded(data: Any) -> bytes:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _require_nonempty_str(value: Any, label: str, max_len: int = 4096) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_len:
        raise ValueError(f"invalid {label}")
    return value


def _require_int(value: Any, label: str, minimum: int = 0, maximum: int | None = None) -> int:
    if type(value) is not int or value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f"invalid {label}")
    return value


def _require_timestamp(value: Any, label: str) -> str:
    if not isinstance(value, str) or not ISO_TS_RE.fullmatch(value):
        raise ValueError(f"{label}: timestamp requires ISO date/time and timezone")
    datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value


def _require_exact_keys(obj: Any, expected: set[str], label: str, optional: set[str] | None = None) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise ValueError(f"{label} must be an object")
    opt = optional or set()
    keys = set(obj)
    missing = expected - keys
    extra = keys - (expected | opt)
    if missing or extra:
        raise ValueError(f"{label} schema mismatch (missing={sorted(missing)}, extra={sorted(extra)})")
    return obj


def _validate_identities(identities: Any) -> None:
    _require_exact_keys(identities, set(IDENTITY_DOMAINS), "identities")
    for domain in IDENTITY_DOMAINS:
        slot = identities[domain]
        if slot is None:
            continue
        _require_exact_keys(slot, {"domain", "reference", "observed_at", "freshness"}, f"identities.{domain}")
        if slot["domain"] != domain:
            raise ValueError(f"identity domain mismatch for {domain}")
        _require_nonempty_str(slot["reference"], f"identities.{domain}.reference", 1024)
        _require_timestamp(slot["observed_at"], f"identities.{domain}.observed_at")
        if slot["freshness"] not in FRESHNESS_VALUES:
            raise ValueError(f"invalid freshness for {domain}")


def catalog(registry_path: Path | None = None) -> dict[str, dict[str, Any]]:
    data = tomllib.loads(registry_path.read_text(encoding="utf-8")) if registry_path else DEFAULT_REGISTRY
    default_mode = data.get("default_mode", "AUDIT")
    if default_mode not in DEFAULT_MODES:
        raise ValueError("registry default_mode must be AUDIT or READ_ONLY")
    ids = [p["id"] for p in data["probes"]]
    if len(ids) != len(set(ids)) or set(ids) != set(PARAMS):
        raise ValueError("probe registry closure/uniqueness")
    for item in [data["policy"], *data["probes"]]:
        for field in ("remote_mutation", "runtime_mutation", "database_mutation", "git_mutation"):
            if item.get(field) is not False:
                raise ValueError("registry mutation permission")
    for probe in data["probes"]:
        if (
            probe["mutates_source"] is not False
            or probe["preferred_executor"] != "deterministic"
            or probe["provenance"] != PROVENANCE
        ):
            raise ValueError("registry execution/provenance policy")
    if data["policy"]["source_mutation"] is not False or data["policy"]["worker_analysis"] is not False:
        raise ValueError("registry worker policy")
    return {p["id"]: p for p in data["probes"]}


def _validate_request(data: Any, registry_path: Path | None = None) -> None:
    _require_exact_keys(
        data,
        {
            "version",
            "request_id",
            "project",
            "mode",
            "target",
            "identities",
            "executor",
            "routing",
            "provenance_required",
            "probes",
            "constraints",
        },
        "evidence-request",
    )
    if data["version"] != 1:
        raise ValueError("unsupported evidence-request version")
    _require_nonempty_str(data["request_id"], "request_id", 128)
    _require_nonempty_str(data["project"], "project", 128)
    if data["mode"] not in REQUEST_MODES:
        raise ValueError("invalid request mode")

    target = _require_exact_keys(data["target"], {"kind", "identity", "evidence_root"}, "target")
    if target["kind"] not in TARGET_KINDS:
        raise ValueError("invalid target kind")
    _require_nonempty_str(target["identity"], "target.identity", 1024)
    _require_nonempty_str(target["evidence_root"], "target.evidence_root", 1024)
    if target["kind"] == "local" and not Path(target["identity"]).is_absolute():
        raise ValueError("local identity must be absolute")
    if not Path(target["evidence_root"]).is_absolute():
        raise ValueError("evidence root must be absolute")

    _validate_identities(data["identities"])

    if data["executor"] not in EXECUTORS:
        raise ValueError("invalid executor")
    routing = _require_exact_keys(
        data["routing"],
        {"direct_source_sufficient", "deterministic_unavailable_reason"},
        "routing",
    )
    if type(routing["direct_source_sufficient"]) is not bool:
        raise ValueError("direct_source_sufficient must be boolean")
    reason = routing["deterministic_unavailable_reason"]
    if reason is not None:
        _require_nonempty_str(reason, "deterministic_unavailable_reason", 512)
    if data["executor"] == "deterministic" and reason is not None:
        raise ValueError("deterministic executor does not need fallback")

    if data["provenance_required"] != PROVENANCE:
        raise ValueError("provenance_required must match required provenance fields")

    constraints = _require_exact_keys(
        data["constraints"],
        {
            "timeout_seconds",
            "max_output_bytes",
            "max_artifact_bytes",
            "max_rows",
            "source_mutation",
            "remote_mutation",
            "runtime_mutation",
            "database_mutation",
            "git_mutation",
            "worker_analysis",
        },
        "constraints",
    )
    _require_int(constraints["timeout_seconds"], "timeout_seconds", 1, 300)
    _require_int(constraints["max_output_bytes"], "max_output_bytes", 1, 10_000_000)
    _require_int(constraints["max_artifact_bytes"], "max_artifact_bytes", 1, 100_000_000)
    _require_int(constraints["max_rows"], "max_rows", 1, 1_000_000)
    for flag in (
        "source_mutation",
        "remote_mutation",
        "runtime_mutation",
        "database_mutation",
        "git_mutation",
        "worker_analysis",
    ):
        if constraints[flag] is not False:
            raise ValueError(f"constraint {flag} must be false")

    if not isinstance(data["probes"], list) or not 1 <= len(data["probes"]) <= 64:
        raise ValueError("probes must be a non-empty bounded list")
    registry = catalog(registry_path)
    seen: set[str] = set()
    for probe in data["probes"]:
        _require_exact_keys(probe, {"id", "type", "params"}, "probe")
        pid = _require_nonempty_str(probe["id"], "probe.id", 128)
        typ = _require_nonempty_str(probe["type"], "probe.type", 128)
        params = probe["params"]
        if not isinstance(params, dict):
            raise ValueError("probe.params must be an object")
        if pid in seen or typ not in registry:
            raise ValueError("duplicate ID or unknown probe")
        seen.add(pid)
        if not REQUIRED_PARAMS[typ] <= set(params) or set(params) - PARAMS[typ]:
            raise ValueError("unknown/missing probe parameters")
        for key in set(params) - {"start", "end", "equals"}:
            if not isinstance(params[key], str) or not params[key] or len(params[key]) > 4096:
                raise ValueError("invalid bounded string parameter")
        for key in ("start", "end"):
            if key in params and (type(params[key]) is not int or not 1 <= params[key] <= 100000):
                raise ValueError("invalid line range")
        if "start" in params and "end" in params and params["start"] > params["end"]:
            raise ValueError("reversed line range")
        if "path" in params:
            raw_path = params["path"]
            path = Path(raw_path)
            if (raw_path.startswith(("/", "\\")) or path.is_absolute()
                    or ".." in path.parts or not path.parts or path.parts[0] == ".git"):
                raise ValueError("path escape or Git internals")
        if typ == "local.diff" and params["layer"] not in ("index", "worktree"):
            raise ValueError("unknown diff layer")
        if typ == "sql.select":
            query = params["query"]
            if not re.match(r"^SELECT\b", query, re.I) or re.search(
                r"[;'\"`]|--|/\*|\*/|\b(INSERT|UPDATE|DELETE|MERGE|REPLACE|CREATE|ALTER|DROP|TRUNCATE|"
                r"GRANT|REVOKE|CALL|EXEC|INTO|OUTFILE|DUMPFILE|FOR|LOCK|SLEEP|BENCHMARK|LOAD_FILE|"
                r"NEXTVAL|SET|USE|PRAGMA|COPY)\b",
                query,
                re.I,
            ):
                raise ValueError("SQL outside fail-closed SELECT subset")
        if data["executor"] == "fallback":
            if not registry[typ]["fallback_allowed"] or not reason:
                raise ValueError("fallback executor requires justified deterministic fallback")


def _validate_result(data: Any) -> None:
    _require_exact_keys(
        data,
        {
            "version",
            "request_id",
            "status",
            "target_identity",
            "observed_at",
            "identities",
            "probes",
            "artifacts",
            "errors",
        },
        "evidence-result",
    )
    if data["version"] != 1:
        raise ValueError("unsupported evidence-result version")
    _require_nonempty_str(data["request_id"], "request_id", 128)
    if data["status"] not in RESULT_STATUSES:
        raise ValueError("invalid result status")
    _require_nonempty_str(data["target_identity"], "target_identity", 1024)
    _require_timestamp(data["observed_at"], "observed_at")
    _validate_identities(data["identities"])

    if not isinstance(data["probes"], list) or not isinstance(data["artifacts"], list) or not isinstance(data["errors"], list):
        raise ValueError("probes, artifacts, and errors must be lists")

    aids: list[str] = []
    for artifact in data["artifacts"]:
        _require_exact_keys(artifact, {"id", "reference", "sha256", "bytes"}, "artifact", optional={"rows"})
        aids.append(_require_nonempty_str(artifact["id"], "artifact.id", 128))
        _require_nonempty_str(artifact["reference"], "artifact.reference", 1024)
        if not isinstance(artifact["sha256"], str) or not HEX64_RE.fullmatch(artifact["sha256"]):
            raise ValueError("invalid artifact sha256")
        _require_int(artifact["bytes"], "artifact.bytes", 0)
        if "rows" in artifact and artifact["rows"] is not None:
            _require_int(artifact["rows"], "artifact.rows", 0)

    pids: list[str] = []
    for probe in data["probes"]:
        _require_exact_keys(
            probe,
            {"probe_id", "status", "observation_type", "value", "artifact_refs", "tool_identity", "command_fingerprint"},
            "result.probe",
        )
        pids.append(_require_nonempty_str(probe["probe_id"], "probe.probe_id", 128))
        if probe["status"] not in RESULT_STATUSES:
            raise ValueError("invalid probe status")
        otype = probe["observation_type"]
        if otype not in OBSERVATION_TYPES:
            raise ValueError("invalid observation_type")
        if not isinstance(probe["artifact_refs"], list) or not all(isinstance(r, str) for r in probe["artifact_refs"]):
            raise ValueError("invalid artifact_refs")
        _require_nonempty_str(probe["tool_identity"], "probe.tool_identity", 256)
        if not isinstance(probe["command_fingerprint"], str) or not HEX64_RE.fullmatch(probe["command_fingerprint"]):
            raise ValueError("invalid command_fingerprint")
        val = probe["value"]
        if val is not None and not isinstance(val, (int, bool)):
            raise ValueError("free-form probe values are forbidden")

    if len(set(pids)) != len(pids) or len(set(aids)) != len(aids):
        raise ValueError("duplicate result identity")
    aid_set = set(aids)
    for probe in data["probes"]:
        if set(probe["artifact_refs"]) - aid_set:
            raise ValueError("missing artifact pointer")
        if probe["observation_type"] in ("artifact", "identity") and (
            probe["value"] is not None or not probe["artifact_refs"]
        ):
            raise ValueError("pointer-first observation required")
        if probe["observation_type"] in ("count", "exit_code") and (
            type(probe["value"]) is not int or (probe["observation_type"] == "count" and probe["value"] < 0)
        ):
            raise ValueError("numeric observation required")
        if probe["observation_type"] == "exists" and type(probe["value"]) is not bool:
            raise ValueError("boolean observation required")

    for err in data["errors"]:
        _require_exact_keys(err, {"probe_id", "code"}, "error")
        if err["probe_id"] is not None:
            _require_nonempty_str(err["probe_id"], "error.probe_id", 128)
            if err["probe_id"] not in pids:
                raise ValueError("unknown error probe")
        _require_nonempty_str(err["code"], "error.code", 128)

    if data["status"] == "complete" and (data["errors"] or any(p["status"] != "complete" for p in data["probes"])):
        raise ValueError("inconsistent complete result")
    if data["status"] != "complete" and not data["errors"]:
        raise ValueError("incomplete result needs typed error")


def _validate_resume_state(data: Any) -> None:
    _require_exact_keys(
        data,
        {
            "version",
            "project",
            "status",
            "updated_at",
            "focus",
            "confirmed",
            "pending",
            "last_transition",
            "do_not_repeat",
            "next_action",
            "identities",
            "evidence_refs",
            "authority",
        },
        "resume-state",
    )
    if data["version"] != 1:
        raise ValueError("unsupported resume-state version")
    _require_nonempty_str(data["project"], "project", 128)
    if data["status"] not in RESUME_STATUSES:
        raise ValueError("invalid resume-state status")
    _require_timestamp(data["updated_at"], "updated_at")
    for field in ("focus", "last_transition", "next_action", "authority"):
        _require_nonempty_str(data[field], field, 512)
    for field in ("confirmed", "pending", "do_not_repeat", "evidence_refs"):
        items = data[field]
        if not isinstance(items, list) or len(items) > 16:
            raise ValueError(f"invalid {field}")
        for item in items:
            _require_nonempty_str(item, f"{field}[]", 512)
    _validate_identities(data["identities"])
    if len(encoded(data)) > 8192:
        raise ValueError("resume byte budget exceeded")


def validate(kind: str, data: Any, *, registry_path: Path | None = None) -> Any:
    if kind == "evidence-request":
        _validate_request(data, registry_path=registry_path)
    elif kind == "evidence-result":
        _validate_result(data)
    elif kind == "resume-state":
        _validate_resume_state(data)
    else:
        raise ValueError(f"unknown contract kind: {kind}")
    return data


def validate_pair(request: dict[str, Any], result: dict[str, Any], *, registry_path: Path | None = None) -> dict[str, Any]:
    validate("evidence-request", request, registry_path=registry_path)
    validate("evidence-result", result)
    if request["request_id"] != result["request_id"] or request["target"]["identity"] != result["target_identity"]:
        raise ValueError("request/target binding")
    if {p["id"] for p in request["probes"]} != {p["probe_id"] for p in result["probes"]}:
        raise ValueError("result coverage differs from request")
    for domain, expected in request["identities"].items():
        if expected is not None and (
            result["identities"][domain] is None or expected["reference"] != result["identities"][domain]["reference"]
        ):
            raise ValueError("baseline identity mismatch")
    limits = request["constraints"]
    if len(encoded(result)) > limits["max_output_bytes"] or sum(a["bytes"] for a in result["artifacts"]) > limits["max_artifact_bytes"]:
        raise ValueError("result byte budget exceeded")
    if any(a.get("rows", 0) is not None and a.get("rows", 0) > limits["max_rows"] for a in result["artifacts"]):
        raise ValueError("result cardinality budget exceeded")
    return result


def git(root: Path, args: list[str], cap: int, timeout: int) -> bytes:
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", LC_ALL="C")
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        run = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false", "-C", str(root), *args],
            stdout=out,
            stderr=err,
            env=env,
            timeout=timeout,
            check=False,
        )
        if run.returncode:
            raise ValueError("Git observation unavailable")
        out.seek(0)
        raw = out.read(cap + 1)
        if len(raw) > cap:
            raise ValueError("Git observation budget exceeded")
        return raw


def source_path(root: Path, relative: str) -> Path:
    p = root / relative
    if any(part.is_symlink() for part in [p, *p.parents] if part != root.parent):
        raise ValueError("symlink sources are not supported")
    p = p.resolve()
    if not p.is_relative_to(root) or p.is_relative_to(root / ".git"):
        raise ValueError("source path escape")
    return p


def read_bytes(path: Path, cap: int) -> bytes:
    with path.open("rb") as handle:
        raw = handle.read(cap + 1)
    if len(raw) > cap:
        raise ValueError("file byte budget exceeded")
    return raw


def local_identity(root: Path, cap: int, timeout: int) -> dict[str, Any]:
    g = lambda args: git(root, args, cap, timeout)
    head = g(["rev-parse", "HEAD"]).decode("utf-8").strip()
    index = g(["ls-files", "--stage", "-z"])
    diff = g(["diff", "--binary", "--no-ext-diff", "--no-textconv", "HEAD", "--"])
    status = g(["status", "--porcelain=v1", "-z", "--untracked-files=all"])
    others = g(["ls-files", "--others", "--exclude-standard", "-z"]).split(b"\0")
    untracked = []
    remaining = cap
    for raw in others:
        if raw:
            relative = os.fsdecode(raw)
            data = read_bytes(source_path(root, relative), remaining)
            remaining -= len(data)
            untracked.append([relative, digest(data)])
    now = datetime.now(timezone.utc).isoformat()

    def slot(domain: str, ref: str) -> dict[str, str]:
        return {"domain": domain, "reference": ref, "observed_at": now, "freshness": "REVISION_BOUND"}

    # origin is deliberately None: this function does not contact any remote.
    return {
        "origin": None,
        "local_head": slot("local_head", head),
        "local_index": slot("local_index", "sha256:" + digest(index)),
        "local_worktree": slot("local_worktree", "sha256:" + digest(encoded([digest(diff), digest(status), untracked]))),
        "runtime": None,
    }


def run_local(request: dict[str, Any], *, registry_path: Path | None = None) -> dict[str, Any]:
    validate("evidence-request", request, registry_path=registry_path)
    registry = catalog(registry_path)
    if (
        request["executor"] != "deterministic"
        or request["target"]["kind"] != "local"
        or any(registry[p["type"]]["implementation"] != "local-helper" for p in request["probes"])
    ):
        raise ValueError("only built-in deterministic local probes can execute")
    root = Path(request["target"]["identity"]).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("target is not a directory")
    cap = request["constraints"]["max_artifact_bytes"]
    timeout = request["constraints"]["timeout_seconds"]
    top = Path(git(root, ["rev-parse", "--show-toplevel"], cap, timeout).decode("utf-8").strip()).resolve()
    if root != top:
        raise ValueError("target must be exact repository root")
    store = Path(request["target"]["evidence_root"]).resolve()
    if store.is_relative_to(root) or not store.is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise ValueError("evidence store must be in local temporary storage outside source")
    before = local_identity(root, cap, timeout)
    for domain, expected in request["identities"].items():
        if expected is not None and (before[domain] is None or expected["reference"] != before[domain]["reference"]):
            raise ValueError("requested baseline not current")
    result: dict[str, Any] = {
        "version": 1,
        "request_id": request["request_id"],
        "status": "complete",
        "target_identity": request["target"]["identity"],
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "identities": before,
        "probes": [],
        "artifacts": [],
        "errors": [],
    }
    store.mkdir(parents=True, exist_ok=True)
    output = Path(tempfile.mkdtemp(prefix="evidence-", dir=store))
    remaining = cap
    for i, probe in enumerate(request["probes"]):
        params = probe["params"]
        typ = probe["type"]
        rows = None
        if typ == "local.identity":
            raw = encoded(before)
        elif typ == "local.diff":
            args = ["diff", "--binary", "--no-ext-diff", "--no-textconv"]
            if params["layer"] == "index":
                args += ["--cached"]
            args += ["--"]
            if "path" in params:
                source_path(root, params["path"])
                args += [params["path"]]
            raw = git(root, args, remaining, timeout)
        else:
            content = read_bytes(source_path(root, params["path"]), remaining)
            if typ == "local.hash":
                raw = encoded({"sha256": digest(content), "bytes": len(content)})
            else:
                lines = content.decode("utf-8").splitlines(keepends=True)
                if typ == "local.read":
                    lines = lines[params.get("start", 1) - 1 : params.get("end", len(lines))]
                elif typ == "local.search":
                    lines = [f"{j + 1}:{line}" for j, line in enumerate(lines) if params["literal"] in line]
                rows = len(lines)
                raw = "".join(lines).encode("utf-8")
        if len(raw) > remaining or (rows is not None and rows > request["constraints"]["max_rows"]):
            raise ValueError("artifact budget exceeded")
        remaining -= len(raw)
        aid = f"probe-{i}"
        path = output / (aid + ".bin")
        path.write_bytes(raw)
        artifact: dict[str, Any] = {"id": aid, "reference": str(path), "sha256": digest(raw), "bytes": len(raw)}
        if rows is not None:
            artifact["rows"] = rows
        result["artifacts"].append(artifact)
        result["probes"].append(
            {
                "probe_id": probe["id"],
                "status": "complete",
                "observation_type": "identity" if typ == "local.identity" else "artifact",
                "value": None,
                "artifact_refs": [aid],
                "tool_identity": "tools/evidence_contracts.py:v1",
                "command_fingerprint": digest(encoded(probe)),
            }
        )
    after = local_identity(root, cap, timeout)
    if any((before[k] or {}).get("reference") != (after[k] or {}).get("reference") for k in before):
        result["status"] = "partial"
        result["errors"] = [{"probe_id": None, "code": "INPUT_CHANGED"}]
    validate_pair(request, result, registry_path=registry_path)
    (output / "manifest.json").write_bytes(encoded(result) + b"\n")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["validate", "run-local"])
    parser.add_argument("input", type=Path)
    parser.add_argument(
        "--kind",
        choices=["evidence-request", "evidence-result", "resume-state"],
        default="evidence-request",
    )
    parser.add_argument("--request", type=Path, help="bind a result to its request")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.input.read_text(encoding="utf-8"))
        if args.operation == "run-local":
            print(json.dumps(run_local(data), indent=2))
        elif args.request:
            validate_pair(json.loads(args.request.read_text(encoding="utf-8")), data)
            print("VALID request/result binding")
        else:
            validate(args.kind, data)
            print("VALID " + args.kind)
        return 0
    except Exception as exc:
        parser.exit(2, "Evidence contract rejected: " + str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
