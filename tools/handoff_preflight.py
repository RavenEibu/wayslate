#!/usr/bin/env python3
"""Active Blocker Protocol & Handoff Preflight verifier (F-036).

Validates BlockerPacket and ExecutionHandoff manifests:
1. Separates failure classes:
   - QUERY_SHAPE_TOO_BROAD (narrow query/scope; not an execution capability gap)
   - EXECUTION_ENVIRONMENT_REQUIRED (handoffable)
   - HUMAN_EVIDENCE_REQUIRED (handoffable)
   - SAFETY_STOP (terminal; permission denial finality — never bypassed or handed off)
2. Verifies all 4 required handoff parts:
   - manifest metadata
   - payload files (verbatim filename match against disk entries, optional sha256)
   - copy-ready runner prompt (non-empty)
   - expected return contract (format + required_fields)
3. Verifies shared-safe logical environment IDs (no raw hostnames, IPs, or private paths).
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

FAILURE_CLASSES = frozenset({
    "QUERY_SHAPE_TOO_BROAD",
    "EXECUTION_ENVIRONMENT_REQUIRED",
    "HUMAN_EVIDENCE_REQUIRED",
    "SAFETY_STOP",
})

HANDOFFABLE_CLASSES = frozenset({
    "EXECUTION_ENVIRONMENT_REQUIRED",
    "HUMAN_EVIDENCE_REQUIRED",
})

LOGICAL_ENV_RE = re.compile(r"^[a-z][a-z0-9_.-]{0,127}$")
ID_RE = re.compile(r"^[a-zA-Z0-9_.:-]{1,128}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
RETURN_FORMATS = frozenset({"json", "markdown", "text"})

# Reject host-like FQDNs (.local, .corp, .lan, .internal, .home) or path-like markers.
_UNSAFE_ENV_TOKENS = (".local", ".corp", ".lan", ".internal", ".home", ".arpa", "localhost")


class HandoffPreflightError(ValueError):
    pass


def validate_logical_environment_id(env_id: Any) -> list[str]:
    """Validate that an environment ID is a shared-safe logical identifier."""
    errors: list[str] = []
    if not isinstance(env_id, str) or not env_id:
        return ["INVALID_LOGICAL_ENV_ID: must be a non-empty string"]
    if any(sep in env_id for sep in ("/", "\\", "~", ":", "@", " ")):
        errors.append(f"UNSAFE_LOGICAL_ENV_ID: path or host characters in {env_id!r}")
        return errors
    if not LOGICAL_ENV_RE.fullmatch(env_id):
        errors.append(f"INVALID_LOGICAL_ENV_ID: {env_id!r} does not match ^[a-z][a-z0-9_.-]{{0,127}}$")
        return errors
    try:
        ipaddress.ip_address(env_id)
        errors.append(f"UNSAFE_LOGICAL_ENV_ID: IP address not allowed ({env_id!r})")
    except ValueError:
        pass
    lower = env_id.lower()
    if any(token in lower for token in _UNSAFE_ENV_TOKENS):
        errors.append(f"UNSAFE_LOGICAL_ENV_ID: host-specific domain marker in {env_id!r}")
    return errors


def validate_blocker_packet(packet: Any) -> dict[str, Any]:
    """Validate a BlockerPacket and classify its failure semantics."""
    errors: list[str] = []
    if not isinstance(packet, dict):
        return {"ok": False, "errors": ["blocker packet must be an object"], "terminal": True}

    required = ("version", "blocker_id", "failure_class", "summary", "reason", "permission_denial_final", "observed_at")
    for field in required:
        if field not in packet:
            errors.append(f"MISSING_FIELD:{field}")

    if packet.get("version") != 1:
        errors.append("INVALID_VERSION: version must be 1")
    blocker_id = packet.get("blocker_id")
    if not isinstance(blocker_id, str) or not ID_RE.fullmatch(blocker_id):
        errors.append("INVALID_BLOCKER_ID")

    failure_class = packet.get("failure_class")
    if not isinstance(failure_class, str) or failure_class not in FAILURE_CLASSES:
        errors.append(f"INVALID_FAILURE_CLASS:{failure_class!r}")

    for text_field in ("summary", "reason", "observed_at"):
        val = packet.get(text_field)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"INVALID_{text_field.upper()}")

    denial_final = packet.get("permission_denial_final")
    if not isinstance(denial_final, bool):
        errors.append("INVALID_PERMISSION_DENIAL_FINAL: must be boolean")

    env_id = packet.get("target_environment_id")
    if env_id is not None:
        errors.extend(validate_logical_environment_id(env_id))

    # Failure-class separation checks
    if failure_class == "SAFETY_STOP":
        if denial_final is not True:
            errors.append("SAFETY_STOP_MUST_BE_FINAL: permission_denial_final must be true for SAFETY_STOP")
        if packet.get("handoff_ref"):
            errors.append("SAFETY_STOP_NO_HANDOFF: SAFETY_STOP cannot be packaged as a handoff")
    elif denial_final is True:
        errors.append("PERMISSION_DENIAL_FINAL_REQUIRES_SAFETY_STOP")

    if failure_class == "QUERY_SHAPE_TOO_BROAD":
        narrowing = packet.get("suggested_narrowing")
        if not isinstance(narrowing, str) or not narrowing.strip():
            errors.append("QUERY_SHAPE_MISSING_NARROWING: suggested_narrowing is required")
        if packet.get("handoff_ref"):
            errors.append("QUERY_SHAPE_NOT_CAPABILITY_GAP: QUERY_SHAPE_TOO_BROAD must narrow query rather than hand off")

    if failure_class == "EXECUTION_ENVIRONMENT_REQUIRED" and not env_id:
        errors.append("EXECUTION_ENV_REQUIRED_MISSING_ID: target_environment_id is required")

    return {
        "ok": len(errors) == 0,
        "failure_class": failure_class,
        "terminal": failure_class == "SAFETY_STOP" or denial_final is True,
        "handoff_allowed": isinstance(failure_class, str) and failure_class in HANDOFFABLE_CLASSES and denial_final is False,
        "errors": errors,
    }


def _safe_relative_parts(filename: str) -> list[str] | None:
    if not isinstance(filename, str) or not filename or "\\" in filename:
        return None
    if filename.startswith("/") or filename.startswith("~"):
        return None
    parts = filename.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return None
    return parts


def _verify_verbatim_disk(
    handoff_dir: Path,
    rel_parts: list[str],
    expected_sha256: str | None,
) -> tuple[bool, str | None]:
    """Verify exact verbatim directory entry names along rel_parts and optional sha256."""
    current = handoff_dir
    for part in rel_parts:
        if not current.is_dir():
            return False, f"PAYLOAD_DIR_MISSING:{'/'.join(rel_parts)}"
        entries = os.listdir(current)
        if part not in entries:
            return False, f"FILENAME_MISMATCH_OR_MISSING:{'/'.join(rel_parts)}"
        current = current / part
    if not current.is_file():
        return False, f"PAYLOAD_NOT_A_FILE:{'/'.join(rel_parts)}"
    if expected_sha256 is not None:
        actual = hashlib.sha256(current.read_bytes()).hexdigest()
        if actual != expected_sha256:
            return False, f"PAYLOAD_SHA256_MISMATCH:{'/'.join(rel_parts)}"
    return True, None


def preflight_handoff(
    manifest: Path | dict[str, Any],
    handoff_dir: Path | None = None,
    *,
    disk_entries: dict[str, bytes] | None = None,
    blocker_packet: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run 4-part handoff preflight verification.

    Args:
        manifest: Path to manifest JSON file (or directory containing handoff.json) or parsed dict.
        handoff_dir: Directory containing payload files. Defaults to manifest.parent if manifest is a Path.
        disk_entries: Optional in-memory map of relative filename -> bytes for pure/deterministic testing.
        blocker_packet: Optional originating BlockerPacket dict to cross-check failure class consistency.
    """
    errors: list[str] = []
    checked_files: list[str] = []

    if isinstance(manifest, Path):
        target = manifest / "handoff.json" if manifest.is_dir() else manifest
        if handoff_dir is None:
            handoff_dir = target.parent
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return {
                "ok": False,
                "failure_class": None,
                "errors": [f"MANIFEST_UNREADABLE: {exc}"],
                "checked_files": [],
                "logical_environment_id": None,
            }
    elif isinstance(manifest, dict):
        data = manifest
    else:
        return {
            "ok": False,
            "failure_class": None,
            "errors": ["MANIFEST_INVALID_TYPE"],
            "checked_files": [],
            "logical_environment_id": None,
        }

    if not isinstance(data, dict):
        return {
            "ok": False,
            "failure_class": None,
            "errors": ["MANIFEST_MUST_BE_OBJECT"],
            "checked_files": [],
            "logical_environment_id": None,
        }

    # Part 1: Manifest metadata & failure class separation
    if data.get("version") != 1:
        errors.append("INVALID_VERSION: version must be 1")
    handoff_id = data.get("handoff_id")
    if not isinstance(handoff_id, str) or not ID_RE.fullmatch(handoff_id):
        errors.append("INVALID_HANDOFF_ID")

    failure_class = data.get("failure_class")
    if not isinstance(failure_class, str) or failure_class not in FAILURE_CLASSES:
        errors.append(f"INVALID_FAILURE_CLASS:{failure_class!r}")
    elif failure_class == "SAFETY_STOP":
        errors.append("PERMISSION_DENIAL_FINAL_OR_SAFETY_STOP: SAFETY_STOP cannot be handed off")
    elif failure_class == "QUERY_SHAPE_TOO_BROAD":
        errors.append("QUERY_SHAPE_NOT_HANDOFFABLE: narrow query shape instead of creating an execution handoff")

    env_id = data.get("logical_environment_id")
    errors.extend(validate_logical_environment_id(env_id))

    if blocker_packet is not None:
        bp_res = validate_blocker_packet(blocker_packet)
        if not bp_res["ok"]:
            errors.extend(f"BLOCKER:{e}" for e in bp_res["errors"])
        if bp_res.get("terminal"):
            errors.append("BLOCKER_TERMINAL: cannot hand off a terminal safety/permission stop")
        if not isinstance(blocker_packet, dict) or blocker_packet.get("failure_class") != failure_class:
            errors.append("BLOCKER_FAILURE_CLASS_MISMATCH")

    # Part 2: Payload files (verbatim filename match)
    payload_files = data.get("payload_files")
    if not isinstance(payload_files, list) or not payload_files:
        errors.append("MISSING_PAYLOAD_FILES: at least one payload file is required")
    else:
        seen_names: set[str] = set()
        for idx, entry in enumerate(payload_files):
            if not isinstance(entry, dict):
                errors.append(f"INVALID_PAYLOAD_ENTRY:{idx}")
                continue
            filename = entry.get("filename")
            parts = _safe_relative_parts(filename) if isinstance(filename, str) else None
            if parts is None:
                errors.append(f"INVALID_PAYLOAD_FILENAME:{filename!r}")
                continue
            if filename in seen_names:
                errors.append(f"DUPLICATE_PAYLOAD_FILENAME:{filename}")
                continue
            seen_names.add(filename)

            expected_sha = entry.get("sha256")
            if expected_sha is not None and (not isinstance(expected_sha, str) or not SHA256_RE.fullmatch(expected_sha)):
                errors.append(f"INVALID_PAYLOAD_SHA256:{filename}")
                continue

            if disk_entries is not None:
                if filename not in disk_entries:
                    errors.append(f"FILENAME_MISMATCH_OR_MISSING:{filename}")
                else:
                    if expected_sha is not None:
                        actual = hashlib.sha256(disk_entries[filename]).hexdigest()
                        if actual != expected_sha:
                            errors.append(f"PAYLOAD_SHA256_MISMATCH:{filename}")
                    checked_files.append(filename)
            elif handoff_dir is not None:
                ok_file, err = _verify_verbatim_disk(handoff_dir, parts, expected_sha)
                if not ok_file and err:
                    errors.append(err)
                else:
                    checked_files.append(filename)
            else:
                errors.append("MISSING_HANDOFF_DIR_FOR_DISK_CHECK")

    # Part 3: Copy-ready runner prompt
    runner_prompt = data.get("runner_prompt")
    if not isinstance(runner_prompt, str) or not runner_prompt.strip():
        errors.append("MISSING_RUNNER_PROMPT: copy-ready runner_prompt is required")

    # Part 4: Expected return contract
    ret_contract = data.get("expected_return_contract")
    if not isinstance(ret_contract, dict):
        errors.append("MISSING_EXPECTED_RETURN_CONTRACT")
    else:
        fmt = ret_contract.get("format")
        if not isinstance(fmt, str) or fmt not in RETURN_FORMATS:
            errors.append(f"INVALID_RETURN_FORMAT:{fmt!r}")
        req_fields = ret_contract.get("required_fields")
        if (
            not isinstance(req_fields, list)
            or not req_fields
            or not all(isinstance(f, str) and f.strip() for f in req_fields)
        ):
            errors.append("INVALID_RETURN_REQUIRED_FIELDS: must be non-empty list of strings")

    return {
        "ok": len(errors) == 0,
        "handoff_id": handoff_id if isinstance(handoff_id, str) else None,
        "failure_class": failure_class,
        "logical_environment_id": env_id if isinstance(env_id, str) else None,
        "checked_files": checked_files,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Preflight-check an ExecutionHandoff manifest.")
    parser.add_argument("manifest", type=Path, help="Path to handoff manifest JSON or directory containing handoff.json")
    parser.add_argument("--blocker", type=Path, default=None, help="Optional BlockerPacket JSON path")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(argv)

    blocker_data = None
    if args.blocker is not None:
        try:
            blocker_data = json.loads(args.blocker.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            result = {"ok": False, "errors": [f"BLOCKER_UNREADABLE: {exc}"]}
            print(json.dumps(result, indent=2) if args.as_json else f"FAIL: {result['errors'][0]}")
            return 1

    result = preflight_handoff(args.manifest, blocker_packet=blocker_data)
    if args.as_json:
        print(json.dumps(result, indent=2))
    else:
        if result["ok"]:
            print(
                f"OK: handoff {result['handoff_id']} ({result['failure_class']}) "
                f"-> {result['logical_environment_id']} ({len(result['checked_files'])} payload files)"
            )
        else:
            print(f"FAIL: {len(result['errors'])} error(s):")
            for err in result["errors"]:
                print(f"  - {err}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
