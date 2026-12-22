#!/usr/bin/env python3
"""Observe and classify the semantic framework evolution channel.

The channel is an observation surface, not an adoption mechanism. This tool is
read-only with respect to the observed remote and never changes downstream
baselines. Live observation is performed in a temporary bare repository so the
consumer checkout and its refs remain untouched.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any

DEFAULT_MANIFEST = "framework/evolution.json"
DEFAULT_TRANSPORT_REF = "framework-evolution"
# Channels published before the project was renamed keep the suffix under an older name.
CHANNEL_ID_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*-framework-evolution")
# Inherited from hooks, these would point the temporary observer at the consumer repository.
GIT_LOCATION_VARS = {"GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                     "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
                     "GIT_PREFIX", "GIT_QUARANTINE_PATH", "GIT_SUPER_PREFIX"}
FRESHNESS_STATES = {"LIVE_VERIFIED", "UNVERIFIED"}


class EvolutionError(RuntimeError):
    pass


def _features(manifest: dict[str, Any]) -> list[str]:
    features = manifest.get("features", [])
    if not isinstance(features, list) or any(not isinstance(item, str) or not item.strip() for item in features):
        raise EvolutionError("evolution features must be a list of non-empty strings")
    return features


def validate_manifest(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise EvolutionError("evolution manifest root must be an object")
    channel_id = value.get("channel_id")
    if not isinstance(channel_id, str) or not CHANNEL_ID_RE.fullmatch(channel_id):
        raise EvolutionError("unexpected evolution channel_id")
    generation = value.get("generation")
    if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
        raise EvolutionError("invalid evolution generation")
    if "previous_generation" in value and value["previous_generation"] is not None:
        previous_generation = value["previous_generation"]
        if isinstance(previous_generation, bool) or not isinstance(previous_generation, int) or previous_generation < 0:
            raise EvolutionError("invalid evolution previous_generation")
    source = value.get("source")
    if not isinstance(source, dict) or source.get("transport_ref") != DEFAULT_TRANSPORT_REF:
        raise EvolutionError("unexpected evolution transport_ref")
    _features(value)
    return value


def read_manifest(root: Path, ref: str = DEFAULT_MANIFEST) -> dict[str, Any]:
    path = (root.resolve() / ref).resolve()
    try:
        path.relative_to(root.resolve())
    except ValueError as exc:
        raise EvolutionError("evolution manifest escapes repository root") from exc
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvolutionError(f"cannot read evolution manifest: {exc}") from exc
    return validate_manifest(value)


def _git(args: list[str], *, cwd: Path, timeout: int) -> str:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=cwd,
            env={key: value for key, value in os.environ.items() if key not in GIT_LOCATION_VARS},
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise EvolutionError(f"git transport unavailable: {exc}") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip().replace("\n", " ")
        raise EvolutionError(f"git {' '.join(args[:2])} failed rc={proc.returncode}: {detail[:300]}")
    return proc.stdout.strip()


def observe_live(
    remote_url: str,
    *,
    transport_ref: str = DEFAULT_TRANSPORT_REF,
    manifest_path: str = DEFAULT_MANIFEST,
    timeout: int = 30,
) -> dict[str, Any]:
    """Read one published evolution ref without mutating the consumer checkout.

    The operation creates a temporary bare repository, fetches exactly the named
    branch with depth 1 and no tags, reads the manifest from FETCH_HEAD, then
    destroys the temporary repository. No consumer remote-tracking ref is created
    or updated.
    """
    if not remote_url or not remote_url.strip():
        raise EvolutionError("remote_url is required")
    if transport_ref != DEFAULT_TRANSPORT_REF:
        raise EvolutionError(f"unexpected transport_ref: {transport_ref}")
    if manifest_path != DEFAULT_MANIFEST:
        raise EvolutionError(f"unexpected manifest_path: {manifest_path}")
    if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout < 1:
        raise EvolutionError("timeout must be >= 1")

    with tempfile.TemporaryDirectory(prefix="wayslate-evolution-") as tmp:
        bare = Path(tmp) / "observer.git"
        bare.mkdir()
        _git(["init", "--bare", "--quiet", "."], cwd=bare, timeout=timeout)
        _git(
            [
                "fetch",
                "--quiet",
                "--depth=1",
                "--no-tags",
                remote_url,
                f"refs/heads/{transport_ref}",
            ],
            cwd=bare,
            timeout=timeout,
        )
        ref_sha = _git(["rev-parse", "FETCH_HEAD"], cwd=bare, timeout=timeout)
        raw = _git(["show", f"FETCH_HEAD:{manifest_path}"], cwd=bare, timeout=timeout)

    try:
        manifest = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise EvolutionError(f"live evolution manifest is invalid JSON: {exc}") from exc
    manifest = validate_manifest(manifest)
    return {
        "status": "PASS",
        "freshness_state": "LIVE_VERIFIED",
        "transport_ref": transport_ref,
        "ref_sha": ref_sha,
        "manifest": manifest,
    }


def classify(
    manifest: dict[str, Any],
    adopted_generation: int,
    candidate_feature: str | None,
    *,
    freshness_state: str = "UNVERIFIED",
) -> dict[str, Any]:
    observed = manifest.get("generation")
    if isinstance(observed, bool) or not isinstance(observed, int) or observed < 1:
        raise EvolutionError("invalid evolution generation")
    if isinstance(adopted_generation, bool) or not isinstance(adopted_generation, int) or adopted_generation < 0:
        raise EvolutionError("adopted_generation must be >= 0")
    if freshness_state not in FRESHNESS_STATES:
        raise EvolutionError(f"invalid freshness_state: {freshness_state}")
    if adopted_generation > observed:
        return {
            "status": "FAIL_CLOSED",
            "reason": "ADOPTED_GENERATION_AHEAD_OF_OBSERVED_CHANNEL",
            "observed_generation": observed,
            "adopted_generation": adopted_generation,
            "freshness_state": freshness_state,
        }

    features = set(_features(manifest))
    if candidate_feature and candidate_feature in features:
        classification = "ALREADY_SOLVED_UPSTREAM"
        status = "PASS"
        reason = None
    elif freshness_state != "LIVE_VERIFIED":
        classification = "NOVELTY_UNRESOLVED"
        status = "BLOCK"
        reason = "BLOCK_NEW_FRAMEWORK_REGRESSION"
    elif adopted_generation < observed:
        classification = "UPSTREAM_EVOLUTION_AVAILABLE"
        status = "PASS"
        reason = None
    else:
        classification = "NO_KNOWN_UPSTREAM_RESOLUTION"
        status = "PASS"
        reason = None

    return {
        "status": status,
        "classification": classification,
        "reason": reason,
        "observed_generation": observed,
        "adopted_generation": adopted_generation,
        "adoption_required": adopted_generation < observed,
        "candidate_feature": candidate_feature,
        "freshness_state": freshness_state,
    }


def classify_live(
    remote_url: str,
    adopted_generation: int,
    candidate_feature: str | None,
    *,
    timeout: int = 30,
) -> dict[str, Any]:
    observation = observe_live(remote_url, timeout=timeout)
    result = classify(
        observation["manifest"],
        adopted_generation,
        candidate_feature,
        freshness_state="LIVE_VERIFIED",
    )
    result["observed_ref_sha"] = observation["ref_sha"]
    result["transport_ref"] = observation["transport_ref"]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("inspect")

    check = sub.add_parser("classify")
    check.add_argument("--adopted-generation", type=int, required=True)
    check.add_argument("--candidate-feature")

    observe = sub.add_parser("observe-live")
    observe.add_argument("--remote-url", required=True)
    observe.add_argument("--timeout", type=int, default=30)

    live = sub.add_parser("classify-live")
    live.add_argument("--remote-url", required=True)
    live.add_argument("--adopted-generation", type=int, required=True)
    live.add_argument("--candidate-feature")
    live.add_argument("--timeout", type=int, default=30)

    args = parser.parse_args()

    try:
        if args.command == "inspect":
            manifest = read_manifest(args.root, args.manifest)
            result = {
                "status": "PASS",
                "channel_id": manifest["channel_id"],
                "generation": manifest["generation"],
                "features": manifest.get("features", []),
                "freshness_state": "UNVERIFIED",
            }
        elif args.command == "classify":
            manifest = read_manifest(args.root, args.manifest)
            # Local/persisted snapshots are deliberately never allowed to assert
            # LIVE_VERIFIED. Use classify-live for novelty decisions.
            result = classify(
                manifest,
                args.adopted_generation,
                args.candidate_feature,
                freshness_state="UNVERIFIED",
            )
        elif args.command == "observe-live":
            observation = observe_live(args.remote_url, timeout=args.timeout)
            manifest = observation.pop("manifest")
            result = {
                **observation,
                "channel_id": manifest["channel_id"],
                "generation": manifest["generation"],
                "features": manifest.get("features", []),
            }
        else:
            result = classify_live(
                args.remote_url,
                args.adopted_generation,
                args.candidate_feature,
                timeout=args.timeout,
            )
    except EvolutionError as exc:
        result = {"status": "FAIL_CLOSED", "reason": str(exc)}

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
