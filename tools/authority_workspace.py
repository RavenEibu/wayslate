"""Authority-first routing and operator-selected executors.

Only a trusted host/registry may supply the operation's authority. This pure
module never authenticates, performs writes or grants execution permissions.
"""
from __future__ import annotations

import re
from typing import Any

ROLES = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
AUTHORITIES = frozenset({"work", "seat", "framework", "product", "runtime", "external"})
EFFECTS = frozenset({"read", "propose", "update", "accept", "execute"})

class RoutingError(ValueError):
    pass


def plan(effect: str, authority: str) -> dict[str, Any]:
    """Classify a trusted, normalized operation without introducing global gates."""
    if (not isinstance(effect, str) or not isinstance(authority, str)
            or effect not in EFFECTS or authority not in AUTHORITIES):
        raise RoutingError("INVALID_OPERATION_OR_AUTHORITY")
    read = effect == "read"
    if read and authority not in {"runtime", "external"}:
        risk, controls = "READ", ["RESOURCE_READ_ACL"]
    elif authority == "work" and effect == "propose":
        risk, controls = "BOUNDED_WRITE", ["SCOPED_WRITE_INTENT", "EXPECTED_REVISION", "REMOTE_READBACK"]
    elif authority == "seat" and effect == "update":
        risk, controls = "BOUNDED_WRITE", ["OWNER_ACL", "CAS_VERSION", "REMOTE_READBACK"]
    elif authority == "framework" and effect == "propose":
        risk, controls = "PROPOSAL", ["SCOPED_WRITE_INTENT", "EXPECTED_REVISION", "REMOTE_READBACK"]
    elif authority in {"work", "framework"} and effect == "accept":
        risk, controls = "PROTECTED", ["EXACT_REVIEWED_REVISION", "HUMAN_GATE", "REMOTE_READBACK"]
    elif authority == "product" and effect in {"update", "execute"}:
        risk, controls = "PROTECTED", ["PRODUCT_MAINTAINER_AUTHORIZATION"]
    elif authority == "runtime" and effect == "execute":
        risk, controls = "PROTECTED", ["TARGET_SCOPED_RUNTIME_GRANT"]
    elif authority == "external" and effect in {"execute", "update"}:
        risk, controls = "PROTECTED", ["EXTERNAL_SYSTEM_AUTHORIZATION"]
    else:
        raise RoutingError("INVALID_EFFECT_AUTHORITY_PAIR")
    return {"authority": authority, "risk": risk, "dependencies": [authority],
            "write": not read, "required_controls": controls,
            "private_checkpoint": authority == "seat" and effect == "update"}


def select_executor(role: str, qualified_candidates: list[dict], preferences: dict) -> dict:
    """Select, never authorize, a host-qualified executor for an abstract role.

    The host MUST obtain authenticated qualification and availability independently;
    model-provided flags cannot be used as authority evidence.
    """
    if not isinstance(role, str) or not ROLES.fullmatch(role):
        raise RoutingError("INVALID_ROLE")
    if not isinstance(qualified_candidates, list) or not isinstance(preferences, dict):
        raise RoutingError("INVALID_EXECUTOR_INPUT")
    if set(preferences) - {"roles", "required_capabilities", "fallback"}:
        raise RoutingError("UNKNOWN_PREFERENCE_FIELDS")
    mode = preferences.get("fallback", "disabled")
    roles, requirements = preferences.get("roles", {}), preferences.get("required_capabilities", {})
    if (mode not in ("disabled", "confirm", "automatic") or not isinstance(mode, str)
            or not isinstance(roles, dict) or not isinstance(requirements, dict)):
        raise RoutingError("INVALID_PREFERENCES")
    if len(roles) > 32 or len(requirements) > 32:
        raise RoutingError("INVALID_PREFERENCE_SCOPE")
    for role_name, choices in roles.items():
        if (not isinstance(role_name, str) or not ROLES.fullmatch(role_name)
                or not isinstance(choices, list) or len(choices) > 16
                or any(not isinstance(x, str) or not x for x in choices)
                or len(set(choices)) != len(choices)):
            raise RoutingError("INVALID_ROLE_PREFERENCES")
    for role_name, caps in requirements.items():
        if (not isinstance(caps, list) or len(caps) > 32
                or any(not isinstance(x, str) or not x for x in caps)
                or len(set(caps)) != len(caps)):
            raise RoutingError("INVALID_ROLE_CAPABILITIES")
    selected, required = roles.get(role, []), requirements.get(role, [])
    if (not isinstance(selected, list) or not isinstance(required, list)
            or len(selected) > 16 or len(required) > 32
            or any(not isinstance(x, str) or not x for x in selected + required)
            or len(set(selected)) != len(selected) or len(set(required)) != len(required)):
        raise RoutingError("INVALID_ROLE_REQUIREMENTS")
    eligible = {}
    for item in qualified_candidates:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            raise RoutingError("INVALID_CANDIDATE")
        ident = item["id"]
        if ident in eligible:
            raise RoutingError("DUPLICATE_CANDIDATE")
        caps = item.get("capabilities")
        if not isinstance(caps, list) or any(not isinstance(v, str) for v in caps):
            raise RoutingError("INVALID_CAPABILITY_EVIDENCE")
        eligible[ident] = (item.get("qualified") is True and
                           item.get("authorized") is True and
                           item.get("available") is True and
                           set(required).issubset(set(caps)))
    for ident in selected:
        if eligible.get(ident):
            return {"status": "SELECTED", "executor": ident, "source": "OPERATOR_PREFERENCE"}
    candidates = sorted(x for x, ok in eligible.items() if ok and x not in selected)
    if not candidates or mode == "disabled":
        return {"status": "NO_ELIGIBLE_PREFERRED", "executor": None}
    if mode == "confirm":
        return {"status": "CONFIRMATION_REQUIRED", "executor": candidates[0]}
    return {"status": "SELECTED", "executor": candidates[0], "source": "VERIFIED_FALLBACK"}


def seat_pointers(seat: dict) -> dict:
    """Read-only bounded projection of personal agenda; never task truth."""
    if (not isinstance(seat, dict) or not isinstance(seat.get("seat_id"), str)
            or type(seat.get("state_version")) is not int or seat["state_version"] < 0):
        raise RoutingError("INVALID_SEAT")
    topics, environments = seat.get("active_topics"), seat.get("environment_refs")
    if (not isinstance(topics, list) or len(topics) > 16
            or not isinstance(environments, list) or len(environments) > 16):
        raise RoutingError("UNBOUNDED_SEAT")
    items, seen = [], set()
    for topic in topics:
        if not isinstance(topic, dict):
            raise RoutingError("INVALID_SEAT_TOPIC")
        task, ref = topic.get("task"), topic.get("work_context_ref")
        if not isinstance(ref, str) or not ref or ref.startswith("/") or ".." in ref.split("/"):
            raise RoutingError("INVALID_WORK_POINTER")
        if task is not None and (not isinstance(task, str) or len(task) > 128):
            raise RoutingError("INVALID_TASK_POINTER")
        if ref in seen:
            raise RoutingError("DUPLICATE_WORK_POINTER")
        seen.add(ref)
        items.append({"task": task, "work_context_ref": ref})
    if any(not isinstance(x, str) or not x for x in environments):
        raise RoutingError("INVALID_ENVIRONMENT_POINTER")
    return {"seat_id": seat["seat_id"], "state_version": seat["state_version"],
            "active_work": items, "environment_refs": list(environments)}
