"""Check a controller-side evaluation bundle against an independent holdout pin."""
import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path


def _schema_path():
    env_kit = os.environ.get("WAYSLATE_KIT")
    candidates = []
    if env_kit:
        candidates.append(Path(env_kit).expanduser().resolve())
    candidates.append(Path(__file__).resolve().parents[1])
    try:
        # The one place that knows every install prefix, such as /usr/local for system pip on Debian.
        if __package__:
            from .wayslate.common import bundled_root
        else:
            from wayslate.common import bundled_root
        candidates.append(bundled_root())
    except ImportError:
        candidates.append(Path(sys.prefix) / "share" / "wayslate")
    for root in candidates:
        candidate = root / "contracts" / "benchmark-evaluation.schema.json"
        if candidate.is_file():
            return candidate
    return Path(__file__).resolve().parents[1] / "contracts" / "benchmark-evaluation.schema.json"


SCHEMA = json.loads(_schema_path().read_text(encoding="utf-8"))


def holdout_digest(bundle):
    frozen = {k: bundle[k] for k in ("benchmark_revision", "cases", "expectations")}
    data = json.dumps(frozen, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(data.encode("ascii")).hexdigest()


def validate(bundle, pinned_digest):
    """Enforce the closed artifact vocabulary, then the cross-artifact invariants."""
    if not isinstance(bundle, dict) or set(bundle) != set(SCHEMA["required"]):
        raise ValueError("invalid evaluation bundle")
    revision = bundle["benchmark_revision"]
    if not isinstance(revision, str) or not revision.strip():
        raise ValueError("missing benchmark revision")
    for name in ("cases", "expectations", "outputs", "report", "decision"):
        artifact = bundle[name]
        spec = SCHEMA["properties"][name]
        if not isinstance(artifact, dict) or set(artifact) != set(spec["required"]):
            raise ValueError(f"invalid {name} fields")
        for field, rule in spec["properties"].items():
            value = artifact[field]
            if field == "items":
                if not isinstance(value, dict) or not value or not all(
                        isinstance(k, str) and k.strip() and isinstance(v, str) for k, v in value.items()):
                    raise ValueError(f"invalid {name} items")
            elif "const" in rule:
                if type(value) is not type(rule["const"]) or value != rule["const"]:
                    raise ValueError(f"invalid {name}.{field}")
            elif value not in rule["enum"]:
                raise ValueError(f"invalid {name}.{field}")
    for name in ("expectations", "outputs"):
        if bundle[name]["items"].keys() != bundle["cases"]["items"].keys():
            raise ValueError("case identities do not match")
    if (not isinstance(pinned_digest, str) or not re.fullmatch("[a-f0-9]{64}", pinned_digest)
            or bundle["holdout_sha256"] != pinned_digest or holdout_digest(bundle) != pinned_digest):
        raise ValueError("holdout changed")
    if bundle["decision"]["claim"] != bundle["report"]["result"]:
        raise ValueError("decision does not match report")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--holdout-sha256", required=True)
    args = parser.parse_args()
    try:
        validate(json.loads(args.bundle.read_text(encoding="utf-8")), args.holdout_sha256)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print("OK: evaluation integrity checked")
