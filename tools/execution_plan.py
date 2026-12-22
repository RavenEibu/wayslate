#!/usr/bin/env python3
"""Execution Plan & Policy composer without mandatory SeatContext (#12).

Composes:
  invariants + topology + user_policy + env_capabilities + task_requirements
to select the lowest sufficient execution layer and emit a deterministic
worker provenance record:
  {worker_id, execution_backend, provider, cost_class, input_contract_hash, output_hash}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

EXECUTION_LAYERS = (
    "DIRECT_TOOL",
    "LOCAL_SCRIPT",
    "NATIVE_SUBAGENT",
    "DELEGATED_WORKER",
    "REMOTE_ENVIRONMENT",
)
LAYER_RANK = {name: idx for idx, name in enumerate(EXECUTION_LAYERS)}

COST_CLASSES = ("FREE", "LOW", "MEDIUM", "HIGH", "SCARCE")
COST_RANK = {name: idx for idx, name in enumerate(COST_CLASSES)}

DEFAULT_INVARIANTS = {
    "seat_context_required": False,
    "require_provenance": True,
    "silent_expensive_fallback": False,
    "strict_native_subagent_attribution": True,
}


class ExecutionPlanError(ValueError):
    pass


def canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def validate_policy(policy: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(policy, dict):
        return ["INVALID_POLICY: must be an object"]
    for field in (
        "version",
        "policy_id",
        "scope",
        "preferred_backends",
        "max_cost_class",
        "allowed_fallbacks",
        "silent_expensive_fallback",
        "max_fan_out",
    ):
        if field not in policy:
            errors.append(f"MISSING_POLICY_FIELD:{field}")
    if policy.get("version") != 1:
        errors.append("INVALID_POLICY_VERSION")
    if policy.get("scope") not in {"USER", "WORKSPACE", "SESSION"}:
        errors.append("INVALID_POLICY_SCOPE")
    if policy.get("max_cost_class") not in COST_RANK:
        errors.append("INVALID_MAX_COST_CLASS")
    if policy.get("silent_expensive_fallback") is not False:
        errors.append("SILENT_EXPENSIVE_FALLBACK_MUST_BE_FALSE")
    max_fan_out = policy.get("max_fan_out")
    if not isinstance(max_fan_out, int) or isinstance(max_fan_out, bool) or max_fan_out < 1:
        errors.append("INVALID_MAX_FAN_OUT")
    preferred = policy.get("preferred_backends")
    if not isinstance(preferred, list) or not preferred or not all(isinstance(b, str) and b for b in preferred):
        errors.append("INVALID_PREFERRED_BACKENDS")
    fallbacks = policy.get("allowed_fallbacks")
    if not isinstance(fallbacks, list):
        errors.append("INVALID_ALLOWED_FALLBACKS")
    return errors


def _check_native_subagent_attribution(
    candidate: dict[str, Any],
    host_provider: str | None,
) -> str | None:
    """Block misattributed native subagents (e.g., external provider masquerading as native)."""
    layer = candidate.get("layer")
    backend = candidate.get("backend", "")
    is_native_claim = layer == "NATIVE_SUBAGENT" or backend == "native_subagent"
    if not is_native_claim:
        return None
    if candidate.get("delegated_as_native") is True:
        return "MISATTRIBUTED_NATIVE_SUBAGENT_BLOCKED: delegated worker cannot claim native subagent attribution"
    if candidate.get("attribution_verified") is False:
        return "MISATTRIBUTED_NATIVE_SUBAGENT_BLOCKED: native subagent attribution not verified"
    if host_provider and candidate.get("provider") != host_provider:
        return (
            f"MISATTRIBUTED_NATIVE_SUBAGENT_BLOCKED: provider {candidate.get('provider')!r} "
            f"does not match host provider {host_provider!r}"
        )
    return None


def normalize_env_capabilities(env_capabilities: list[dict[str, Any]] | dict[str, Any]) -> list[dict[str, Any]]:
    """Accept either a backend capability list or an ExecutionEnvironment object with `backends`."""
    if isinstance(env_capabilities, list):
        return env_capabilities
    if isinstance(env_capabilities, dict):
        backends = env_capabilities.get("backends")
        if not isinstance(backends, list):
            return []
        env_status = env_capabilities.get("status")
        if env_status in {"UNAVAILABLE", "RETIRED"}:
            return [
                {**item, "available": False}
                for item in backends
                if isinstance(item, dict)
            ]
        return [item for item in backends if isinstance(item, dict)]
    return []


def plan_execution(
    *,
    policy: dict[str, Any],
    env_capabilities: list[dict[str, Any]] | dict[str, Any],
    task_requirements: dict[str, Any],
    topology: list[str] | None = None,
    invariants: dict[str, Any] | None = None,
    seat_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compose execution plan selecting the lowest sufficient layer and emitting provenance.

    Note: `seat_context` is explicitly optional and defaults to None.
    """
    active_invariants = {**DEFAULT_INVARIANTS, **(invariants or {})}
    active_topology = topology if topology is not None else list(EXECUTION_LAYERS)
    topo_rank = {layer: idx for idx, layer in enumerate(active_topology)}

    policy_errors = validate_policy(policy)
    if policy_errors:
        return {"status": "BLOCKED", "ok": False, "error_code": policy_errors[0], "errors": policy_errors}

    if not isinstance(task_requirements, dict):
        return {"status": "BLOCKED", "ok": False, "error_code": "INVALID_TASK_REQUIREMENTS", "errors": ["INVALID_TASK_REQUIREMENTS"]}

    fan_out = task_requirements.get("fan_out", 1)
    if not isinstance(fan_out, int) or isinstance(fan_out, bool) or fan_out < 1:
        return {"status": "BLOCKED", "ok": False, "error_code": "INVALID_FAN_OUT", "errors": ["INVALID_FAN_OUT"]}
    if fan_out > policy["max_fan_out"]:
        return {
            "status": "BLOCKED",
            "ok": False,
            "error_code": "MAX_FAN_OUT_EXCEEDED",
            "errors": [f"requested fan_out {fan_out} exceeds policy max_fan_out {policy['max_fan_out']}"],
        }

    req_caps = set(task_requirements.get("required_capabilities", []))
    min_layer = task_requirements.get("min_layer", active_topology[0])
    if min_layer not in topo_rank:
        return {"status": "BLOCKED", "ok": False, "error_code": "UNKNOWN_MIN_LAYER", "errors": [f"unknown layer {min_layer!r}"]}
    min_rank = topo_rank[min_layer]
    max_cost_rank = COST_RANK[policy["max_cost_class"]]
    host_provider = task_requirements.get("host_provider")
    confirmed_expensive = task_requirements.get("allow_expensive_fallback_confirmed") is True

    normalized_caps = normalize_env_capabilities(env_capabilities)
    by_backend = {c.get("backend"): c for c in normalized_caps if isinstance(c, dict) and c.get("backend")}
    preferred_order = policy["preferred_backends"]
    fallback_map = {
        (fb["from_backend"], fb["to_backend"]): fb
        for fb in policy["allowed_fallbacks"]
        if isinstance(fb, dict) and "from_backend" in fb and "to_backend" in fb
    }

    # Determine baseline preferred cost class (from first preferred backend declared, or LOW)
    baseline_cost_rank = COST_RANK["LOW"]
    for pref in preferred_order:
        if pref in by_backend and by_backend[pref].get("cost_class") in COST_RANK:
            baseline_cost_rank = COST_RANK[by_backend[pref]["cost_class"]]
            break

    # Evaluate preferred backends first, then allowed fallbacks, picking lowest sufficient layer
    eligible: list[tuple[int, int, dict[str, Any], str]] = []
    block_reasons: list[str] = []

    for pref_idx, backend_name in enumerate(preferred_order):
        cand = by_backend.get(backend_name)
        if not cand or cand.get("available") is not True:
            continue
        layer = cand.get("layer")
        cost = cand.get("cost_class")
        if layer not in topo_rank or cost not in COST_RANK:
            continue
        if topo_rank[layer] < min_rank:
            continue
        if not req_caps.issubset(set(cand.get("capabilities", []))):
            continue
        if active_invariants.get("strict_native_subagent_attribution", True):
            attr_err = _check_native_subagent_attribution(cand, host_provider)
            if attr_err:
                block_reasons.append(attr_err)
                continue
        if COST_RANK[cost] > max_cost_rank:
            block_reasons.append(f"COST_CLASS_EXCEEDED:{backend_name}:{cost}")
            continue
        eligible.append((topo_rank[layer], pref_idx, cand, "PREFERRED"))

    # If no preferred backend was eligible, evaluate declared fallbacks
    if not eligible:
        for pref_name in preferred_order:
            pref_cand = by_backend.get(pref_name)
            pref_cost_rank = (
                COST_RANK[pref_cand["cost_class"]]
                if pref_cand and pref_cand.get("cost_class") in COST_RANK
                else baseline_cost_rank
            )
            for (src, dst), fb in fallback_map.items():
                if src != pref_name:
                    continue
                cand = by_backend.get(dst)
                if not cand or cand.get("available") is not True:
                    continue
                layer = cand.get("layer")
                cost = cand.get("cost_class")
                if layer not in topo_rank or cost not in COST_RANK:
                    continue
                if topo_rank[layer] < min_rank or not req_caps.issubset(set(cand.get("capabilities", []))):
                    continue
                if active_invariants.get("strict_native_subagent_attribution", True):
                    attr_err = _check_native_subagent_attribution(cand, host_provider)
                    if attr_err:
                        block_reasons.append(attr_err)
                        continue
                dst_cost_rank = COST_RANK[cost]
                is_more_expensive = dst_cost_rank > pref_cost_rank
                if is_more_expensive and (
                    active_invariants.get("silent_expensive_fallback", False) is False
                    and not (fb.get("requires_confirmation") is False and confirmed_expensive)
                    and not confirmed_expensive
                ):
                    block_reasons.append(
                        f"SILENT_EXPENSIVE_FALLBACK_BLOCKED:{src}->{dst} ({cost} > {COST_CLASSES[pref_cost_rank]})"
                    )
                    continue
                if dst_cost_rank > max_cost_rank and not confirmed_expensive:
                    block_reasons.append(f"COST_CLASS_EXCEEDED:{dst}:{cost}")
                    continue
                eligible.append((topo_rank[layer], 100, cand, "FALLBACK"))

    if not eligible:
        if any(r.startswith("MISATTRIBUTED_NATIVE_SUBAGENT_BLOCKED") for r in block_reasons):
            code = "MISATTRIBUTED_NATIVE_SUBAGENT_BLOCKED"
        elif any(r.startswith("SILENT_EXPENSIVE_FALLBACK_BLOCKED") for r in block_reasons):
            code = "SILENT_EXPENSIVE_FALLBACK_BLOCKED"
        else:
            code = "NO_SUFFICIENT_EXECUTION_BACKEND"
        return {
            "status": "BLOCKED",
            "ok": False,
            "error_code": code,
            "errors": block_reasons or ["no available backend satisfies task requirements and policy"],
            "seat_context_used": seat_context is not None,
        }

    # Lowest sufficient execution layer first, then preference order
    eligible.sort(key=lambda item: (item[0], item[1]))
    _, _, selected, selection_mode = eligible[0]

    task_id = str(task_requirements.get("task_id", "task"))
    input_contract = task_requirements.get("input_contract", task_requirements)
    input_contract_hash = canonical_hash(input_contract)

    plan_core = {
        "task_id": task_id,
        "selected_layer": selected["layer"],
        "execution_backend": selected["backend"],
        "provider": selected.get("provider", "local"),
        "cost_class": selected["cost_class"],
        "selection_mode": selection_mode,
        "fan_out": fan_out,
        "seat_context_used": seat_context is not None,
        "input_contract_hash": input_contract_hash,
    }
    output_hash = canonical_hash(plan_core)

    provenance = {
        "worker_id": selected.get("worker_id") or f"{selected['backend']}:{task_id}",
        "execution_backend": selected["backend"],
        "provider": selected.get("provider", "local"),
        "cost_class": selected["cost_class"],
        "input_contract_hash": input_contract_hash,
        "output_hash": output_hash,
    }

    return {
        "status": "PLANNED",
        "ok": True,
        "selected_layer": selected["layer"],
        "selection_mode": selection_mode,
        "seat_context_used": seat_context is not None,
        "provenance": provenance,
        "plan": plan_core,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compute lowest sufficient execution plan and worker provenance.")
    parser.add_argument("--policy", type=Path, required=True, help="ExecutionPolicy JSON path")
    parser.add_argument("--env", type=Path, required=True, help="Environment capabilities JSON list path")
    parser.add_argument("--task", type=Path, required=True, help="Task requirements JSON path")
    parser.add_argument("--seat-context", type=Path, default=None, help="Optional SeatContext JSON path")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(argv)

    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    env_caps = json.loads(args.env.read_text(encoding="utf-8"))
    task_req = json.loads(args.task.read_text(encoding="utf-8"))
    seat_ctx = json.loads(args.seat_context.read_text(encoding="utf-8")) if args.seat_context else None

    result = plan_execution(policy=policy, env_capabilities=env_caps, task_requirements=task_req, seat_context=seat_ctx)
    if args.as_json:
        print(json.dumps(result, indent=2))
    else:
        if result["ok"]:
            prov = result["provenance"]
            print(
                f"PLANNED: {result['selected_layer']} via {prov['execution_backend']} "
                f"({prov['provider']}, {prov['cost_class']}) worker={prov['worker_id']}"
            )
        else:
            print(f"BLOCKED ({result['error_code']}): {'; '.join(result['errors'])}", file=sys.stderr)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
