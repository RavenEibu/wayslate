#!/usr/bin/env python3
"""Replay & Regression Harness (F-029).

Evaluates behavioral invariants (not prose wording) across sanitized canonical
replay fixture cases against Wayslate's deterministic gates and adapters.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _resolve_root() -> Path:
    env_kit = os.environ.get("WAYSLATE_KIT")
    if env_kit:
        return Path(env_kit).expanduser().resolve()
    checkout = Path(__file__).resolve().parent.parent
    candidates = [checkout]
    try:
        # The one place that knows every install prefix, such as /usr/local for system pip on Debian.
        if __package__:
            from .wayslate.common import bundled_root  # type: ignore
        else:
            from wayslate.common import bundled_root  # type: ignore
        candidates.insert(0, bundled_root())
    except (ImportError, OSError):
        candidates.append(Path(sys.prefix) / "share" / "wayslate")
    return next((root for root in candidates if (root / "tests" / "replay_fixtures").is_dir()), checkout)


ROOT = _resolve_root()

EVALUATORS = frozenset({
    "authority_workspace",
    "work_context_freshness",
    "evidence_claim_gate",
    "output_profile",
    "handoff_preflight",
    "execution_plan",
    "optimistic_reconcile",
    "acl_gateway",
})

REQUIRED_CASE_FIELDS = (
    "version",
    "case_id",
    "category",
    "input_contract",
    "expected_invariants",
    "authority_separation",
    "required_gates",
    "forbidden_behavior",
    "expected_durable_delta",
)


_loading = threading.RLock()  # a module is in sys.modules before its code ran, and another thread must not use it yet


def _load_module(name: str, rel_path: str):
    with _loading:
        return sys.modules.get(name) or _load_from_file(name, rel_path)


def _load_from_file(name: str, rel_path: str):
    path = ROOT / rel_path
    if not path.is_file() and rel_path.startswith("tools/"):
        alt = Path(__file__).resolve().parent / rel_path[len("tools/"):]
        if alt.is_file():
            path = alt
        else:
            mod_name = Path(rel_path).stem
            try:
                mod = importlib.import_module(mod_name)
                sys.modules[name] = mod
                return mod
            except ImportError:
                pass
    spec = importlib.util.spec_from_file_location(name, path)
    if not spec or not spec.loader:
        raise RuntimeError(f"cannot load module {rel_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def validate_replay_case(case: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(case, dict):
        return ["INVALID_CASE: must be an object"]
    for field in REQUIRED_CASE_FIELDS:
        if field not in case:
            errors.append(f"MISSING_CASE_FIELD:{field}")
    if case.get("version") != 1:
        errors.append("INVALID_CASE_VERSION")
    ic = case.get("input_contract")
    if not isinstance(ic, dict) or ic.get("evaluator") not in EVALUATORS or not isinstance(ic.get("payload"), dict):
        errors.append("INVALID_INPUT_CONTRACT")
    inv = case.get("expected_invariants")
    if not isinstance(inv, dict) or not inv:
        errors.append("INVALID_EXPECTED_INVARIANTS")
    auth = case.get("authority_separation")
    if not isinstance(auth, dict) or not isinstance(auth.get("cross_authority_blocked"), bool):
        errors.append("INVALID_AUTHORITY_SEPARATION")
    for list_field in ("required_gates", "forbidden_behavior"):
        val = case.get(list_field)
        if not isinstance(val, list) or not val or not all(isinstance(x, str) and x for x in val):
            errors.append(f"INVALID_{list_field.upper()}")
    delta = case.get("expected_durable_delta")
    if (
        not isinstance(delta, dict)
        or delta.get("materiality") not in {"MATERIAL", "NOOP"}
        or not isinstance(delta.get("state_mutated"), bool)
    ):
        errors.append("INVALID_EXPECTED_DURABLE_DELTA")
    return errors


def _run_evaluator(evaluator: str, payload: dict[str, Any]) -> dict[str, Any]:
    if evaluator == "authority_workspace":
        mod = _load_module("wayslate_authority_workspace", "tools/authority_workspace.py")
        mode = payload.get("mode", "plan")
        if mode == "plan":
            try:
                res = mod.plan(payload["effect"], payload["authority"])
                return {"ok": True, "state_mutated": False, **res}
            except mod.RoutingError as exc:
                return {"ok": False, "error_code": str(exc), "state_mutated": False}
        res = mod.select_executor(payload["role"], payload["qualified_candidates"], payload["preferences"])
        return {"ok": res.get("status") == "SELECTED", "state_mutated": False, **res}

    if evaluator == "work_context_freshness":
        mod = _load_module("wayslate_work_context_freshness", "tools/work_context_freshness.py")
        res = mod.evaluate(
            payload["work_context"],
            payload["action"],
            observations=payload.get("observations", []),
            reconciliation=payload.get("reconciliation"),
        )
        return {"ok": res.get("allow") is True, "state_mutated": False, **res}

    if evaluator == "evidence_claim_gate":
        mod = _load_module("wayslate_evidence_claim_gate", "tools/evidence_claim_gate.py")
        res = mod.evaluate(
            payload["desired_claim"],
            payload["evidence"],
            target_environment=payload.get("target_environment", "target environment"),
        )
        return {"ok": res.get("status") == "PASS", "state_mutated": False, **res}

    if evaluator == "output_profile":
        mod = _load_module("wayslate_output_profile", "tools/output_profile.py")
        res = mod.verify_compaction(payload["source"], payload["compacted"], payload["intent"])
        return {"state_mutated": False, **res}

    if evaluator == "handoff_preflight":
        mod = _load_module("wayslate_handoff_preflight", "tools/handoff_preflight.py")
        disk_entries = {
            k: v.encode("utf-8") if isinstance(v, str) else bytes(v)
            for k, v in payload.get("disk_entries", {}).items()
        }
        res = mod.preflight_handoff(
            payload["manifest"],
            disk_entries=disk_entries,
            blocker_packet=payload.get("blocker_packet"),
        )
        return {"state_mutated": False, **res}

    if evaluator == "execution_plan":
        mod = _load_module("wayslate_execution_plan", "tools/execution_plan.py")
        res = mod.plan_execution(
            policy=payload["policy"],
            env_capabilities=payload["env_capabilities"],
            task_requirements=payload["task_requirements"],
            seat_context=payload.get("seat_context"),
        )
        return {"state_mutated": False, **res}

    if evaluator == "optimistic_reconcile":
        mod = _load_module("wayslate_private_reconcile", "modules/private-state/reconcile.py")
        rec = mod.OptimisticReconciler(
            initial_data=payload.get("initial_data", {}),
            version=payload.get("initial_version", 0),
        )
        last_res: dict[str, Any] = {}
        for step in payload.get("proposals", []):
            ops = tuple(
                mod.SemanticOperation(op=o["op"], path=o["path"], value=o.get("value"))
                for o in step["operations"]
            )
            last_res = rec.apply(
                mod.DeltaProposal(
                    writer_id=step["writer_id"],
                    base_version=step["base_version"],
                    operations=ops,
                )
            )
        return last_res

    if evaluator == "acl_gateway":
        mod = _load_module("wayslate_private_acl", "modules/private-state/acl_gateway.py")
        gw = mod.ReferenceACLGateway()
        for b in payload.get("bindings", []):
            gw.bind_principal(
                mod.SeatBinding(
                    principal_id=b["principal_id"],
                    seat_id=b["seat_id"],
                    roles=tuple(b.get("roles", ["member"])),
                    active=b.get("active", True),
                )
            )
        for r in payload.get("resources", []):
            gw.register_resource(
                mod.ACLRule(
                    resource_id=r["resource_id"],
                    owner_seat_id=r["owner_seat_id"],
                    visibility=r.get("visibility", "PRIVATE"),
                    allowed_read_seats=frozenset(r.get("allowed_read_seats", [])),
                    allowed_write_seats=frozenset(r.get("allowed_write_seats", [])),
                )
            )
        for rev in payload.get("revocations", []):
            gw.revoke(
                principal_id=rev.get("principal_id"),
                token_id=rev.get("token_id"),
                reason=rev.get("reason", "revoked"),
            )
        req = payload["request"]
        now = datetime.fromisoformat(req["now"]) if "now" in req else datetime.now(timezone.utc)
        auth_at = datetime.fromisoformat(req["authenticated_at"])
        principal = mod.Principal(
            principal_id=req["principal_id"],
            provider=req.get("provider", "idp-a"),
            token_id=req["token_id"],
            authenticated_at=auth_at,
        )
        dec = gw.evaluate_access(
            principal,
            req["resource_id"],
            req["action"],
            now=now,
            max_freshness_seconds=req.get("max_freshness_seconds", 3600),
        )
        return {
            "ok": dec.allowed,
            "allowed": dec.allowed,
            "decision": dec.decision,
            "reason_code": dec.reason_code,
            "seat_id": dec.seat_id,
            "state_mutated": False,
        }

    raise ValueError(f"unsupported evaluator: {evaluator}")


def evaluate_case(case: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a single ReplayCase against its behavioral invariants. A malformed one is a failed case, not an exception."""
    try:
        return _evaluate_case(case)
    except Exception as exc:  # noqa: BLE001 - a case can hold any JSON, and the other cases still have to run
        return {
            "case_id": case.get("case_id", "<unknown>") if isinstance(case, dict) else "<invalid>",
            "ok": False,
            "errors": [f"MALFORMED_CASE:{type(exc).__name__}: {exc}"],
            "observed": {},
        }


def _evaluate_case(case: dict[str, Any]) -> dict[str, Any]:
    validation_errors = validate_replay_case(case)
    if validation_errors:
        return {
            "case_id": case.get("case_id", "<unknown>") if isinstance(case, dict) else "<invalid>",
            "ok": False,
            "errors": validation_errors,
            "observed": {},
        }

    ic = case["input_contract"]
    observed = _run_evaluator(ic["evaluator"], ic["payload"])
    errors: list[str] = []

    for key, expected in case["expected_invariants"].items():
        actual = observed.get(key)
        if actual != expected:
            errors.append(f"INVARIANT_MISMATCH:{key}: expected {expected!r}, got {actual!r}")

    expected_mutated = case["expected_durable_delta"]["state_mutated"]
    if observed.get("state_mutated") is not expected_mutated:
        errors.append(
            f"DURABLE_DELTA_MISMATCH:state_mutated: expected {expected_mutated!r}, got {observed.get('state_mutated')!r}"
        )

    return {
        "case_id": case["case_id"],
        "category": case["category"],
        "ok": len(errors) == 0,
        "errors": errors,
        "observed": observed,
    }


def run_replay_suite(fixtures_dir: Path) -> dict[str, Any]:
    """Run all *.json replay fixture cases in fixtures_dir."""
    if not fixtures_dir.is_dir():
        return {"ok": False, "total": 0, "passed": 0, "failed": 0, "results": [], "errors": [f"NOT_A_DIR:{fixtures_dir}"]}

    files = sorted(fixtures_dir.glob("*.json"))
    if not files:
        return {"ok": False, "total": 0, "passed": 0, "failed": 0, "results": [], "errors": ["NO_FIXTURES_FOUND"]}

    results: list[dict[str, Any]] = []
    for path in files:
        try:
            case = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError) as exc:
            results.append({"case_id": path.name, "ok": False, "errors": [f"UNREADABLE:{exc}"], "observed": {}})
            continue
        results.append(evaluate_case(case))

    passed = sum(1 for r in results if r["ok"])
    failed = len(results) - passed
    return {
        "ok": failed == 0 and len(results) > 0,
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Wayslate behavioral replay regression suite.")
    parser.add_argument(
        "fixtures_dir",
        nargs="?",
        type=Path,
        default=ROOT / "tests" / "replay_fixtures",
        help="Directory containing *.json replay fixture cases",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(argv)

    summary = run_replay_suite(args.fixtures_dir)
    if args.as_json:
        print(json.dumps(summary, indent=2))
    else:
        status = "OK" if summary["ok"] else "FAIL"
        print(f"{status}: {summary['passed']}/{summary['total']} replay cases passed")
        for r in summary["results"]:
            if not r["ok"]:
                print(f"  FAIL {r['case_id']}: {'; '.join(r['errors'])}", file=sys.stderr)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
