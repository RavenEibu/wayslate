"""Unified wayslate-user-receipt/v1 codec, validator, and legacy reader.

Standalone stdlib-only helper bundled into installed cooperative hook snapshots
so pre-push checks and team_receipt execute cleanly without external imports.
"""
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import re
from typing import Any

SCHEMA = "wayslate-user-receipt/v1"
REQUIRED_FIELDS = frozenset({
    "schema",
    "user_id",
    "epoch",
    "updated_at",
    "active_task",
    "branch",
    "content_sha256",
    "no_self_referential_commit_hash",
})
OPTIONAL_FIELDS = frozenset({
    "learning_scopes",
    "tasks",
    "blockers",
    "next_action",
})
ALLOWED_FIELDS = REQUIRED_FIELDS | OPTIONAL_FIELDS
LEGACY_ACTIVITY_FIELDS = frozenset({
    "schema",
    "login",
    "branch",
    "revision",
    "tasks",
    "blockers",
    "next_action",
})

USER_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
TIMESTAMP_RE = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt](?:[01][0-9]|2[0-3]):[0-5][0-9]:"
    r"(?:[0-5][0-9]|60)(?:\.[0-9]+)?(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])$"
)


def content_sha256(receipt: dict[str, Any]) -> str:
    payload = {key: value for key, value in receipt.items() if key != "content_sha256"}
    canonical_str = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()


def _legacy_canonical(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8")


def _strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _validate_scopes(scopes: Any) -> None:
    if not isinstance(scopes, dict) or scopes.keys() - {"domain", "framework"}:
        raise ValueError("learning_scopes must contain only domain and framework scopes")
    for name, scope in scopes.items():
        if (
            not isinstance(scope, dict)
            or scope.keys() - {"auto_accept", "candidate_refs"}
            or scope.get("auto_accept") is not False
        ):
            raise ValueError(f"learning_scopes.{name} must set auto_accept to false")
        refs = scope.get("candidate_refs", [])
        if (
            not isinstance(refs, list)
            or len(refs) > 16
            or any(not isinstance(ref, str) or not 1 <= len(ref) <= 512 for ref in refs)
            or len(set(refs)) != len(refs)
        ):
            raise ValueError(f"learning_scopes.{name}.candidate_refs must be at most 16 unique pointers")


def _validate_string_list(items: Any, field: str) -> None:
    if (
        not isinstance(items, list)
        or len(items) > 30
        or any(not isinstance(item, str) or not item.strip() or len(item) > 250 for item in items)
        or len(set(items)) != len(items)
    ):
        raise ValueError(f"invalid receipt {field}")


def is_legacy_activity_envelope(record: Any) -> bool:
    return isinstance(record, dict) and set(record) == {"activity", "sha256"}


def validate_legacy_activity(
    record: Any,
    *,
    expected_user: str | None = None,
    expected_branch: str | None = None,
) -> dict[str, Any]:
    """Validate a historical v1 activity envelope and project it to the unified receipt view."""
    if not is_legacy_activity_envelope(record):
        raise ValueError("not a legacy activity receipt envelope")
    state = record.get("activity")
    if (
        not isinstance(state, dict)
        or set(state) != LEGACY_ACTIVITY_FIELDS
        or type(state["schema"]) is not int
        or state["schema"] != 1
        or not isinstance(state["login"], str)
        or not USER_ID_RE.fullmatch(state["login"])
        or not isinstance(state["branch"], str)
        or not 1 <= len(state["branch"]) <= 255
        or type(state["revision"]) is not int
        or state["revision"] < 1
        or not isinstance(state["next_action"], str)
        or len(state["next_action"]) > 500
    ):
        raise ValueError("invalid legacy activity receipt")
    _validate_string_list(state["tasks"], "tasks")
    _validate_string_list(state["blockers"], "blockers")
    expected_sha = hashlib.sha256(_legacy_canonical(state)).hexdigest()
    if record.get("sha256") != expected_sha:
        raise ValueError("legacy activity receipt checksum does not match")
    if expected_user is not None and state["login"] != expected_user:
        raise ValueError("legacy receipt owner mismatch")
    if expected_branch is not None and state["branch"] != expected_branch:
        raise ValueError("legacy receipt branch mismatch")
    tasks = list(state["tasks"])
    return {
        "schema": SCHEMA,
        "user_id": state["login"],
        "epoch": state["revision"],
        "updated_at": "",
        "active_task": tasks[0][:128] if tasks else "",
        "branch": state["branch"],
        "tasks": tasks,
        "blockers": list(state["blockers"]),
        "next_action": state["next_action"],
        "no_self_referential_commit_hash": True,
        "content_sha256": expected_sha,
    }


def validate_unified_receipt(
    receipt: Any,
    *,
    expected_user: str | None = None,
    expected_branch: str | None = None,
    previous: dict[str, Any] | None = None,
    containing_commit: str | None = None,
) -> dict[str, Any]:
    if not isinstance(receipt, dict) or REQUIRED_FIELDS - receipt.keys() or receipt.keys() - ALLOWED_FIELDS:
        raise ValueError("receipt has missing or unexpected fields")
    if receipt["schema"] != SCHEMA:
        raise ValueError(f"receipt requires schema {SCHEMA}")
    user = receipt["user_id"]
    if not isinstance(user, str) or not USER_ID_RE.fullmatch(user):
        raise ValueError("invalid receipt user_id")
    if expected_user is not None and user != expected_user:
        raise ValueError("receipt owner mismatch")
    if type(receipt["epoch"]) is not int or receipt["epoch"] < 0:
        raise ValueError("receipt epoch must be a non-negative integer")
    timestamp = receipt["updated_at"]
    if not isinstance(timestamp, str) or not TIMESTAMP_RE.fullmatch(timestamp):
        raise ValueError("receipt updated_at must be an RFC 3339 timestamp")
    datetime.fromisoformat(timestamp[:10])
    for key, low, high in (("active_task", 0, 128), ("branch", 1, 255)):
        if not isinstance(receipt[key], str) or not low <= len(receipt[key]) <= high:
            raise ValueError(f"invalid receipt {key}")
    if expected_branch is not None and receipt["branch"] != expected_branch:
        raise ValueError("receipt branch mismatch")
    if receipt["no_self_referential_commit_hash"] is not True:
        raise ValueError("no_self_referential_commit_hash must be true")
    if "learning_scopes" in receipt:
        _validate_scopes(receipt["learning_scopes"])
    if "tasks" in receipt:
        _validate_string_list(receipt["tasks"], "tasks")
    if "blockers" in receipt:
        _validate_string_list(receipt["blockers"], "blockers")
    if "next_action" in receipt:
        if not isinstance(receipt["next_action"], str) or len(receipt["next_action"]) > 500:
            raise ValueError("invalid receipt next_action")
    if receipt["content_sha256"] != content_sha256(receipt):
        raise ValueError("receipt content_sha256 does not match its canonical content")
    if containing_commit:
        unsigned = {key: value for key, value in receipt.items() if key != "content_sha256"}
        if any(containing_commit.lower() in value.lower() for value in _strings(unsigned)):
            raise ValueError("receipt embeds its containing commit hash")
    if previous is not None:
        if user != previous["user_id"]:
            raise ValueError("receipt owner differs from previous receipt")
        if receipt != previous and receipt["epoch"] <= previous["epoch"]:
            raise ValueError("changed receipt requires a higher epoch")
    return receipt


def parse_receipt_record(
    record: Any,
    *,
    expected_user: str | None = None,
    expected_branch: str | None = None,
    previous: dict[str, Any] | None = None,
    containing_commit: str | None = None,
) -> tuple[dict[str, Any], bool]:
    """Validate a unified v1 receipt or historical legacy activity receipt.

    Returns (normalized_receipt, is_legacy).
    """
    if is_legacy_activity_envelope(record):
        normalized = validate_legacy_activity(
            record,
            expected_user=expected_user,
            expected_branch=expected_branch,
        )
        if previous is not None:
            if normalized["user_id"] != previous["user_id"]:
                raise ValueError("receipt owner differs from previous receipt")
            if normalized != previous and normalized["epoch"] <= previous["epoch"]:
                raise ValueError("changed receipt requires a higher epoch")
        return normalized, True
    validated = validate_unified_receipt(
        record,
        expected_user=expected_user,
        expected_branch=expected_branch,
        previous=previous,
        containing_commit=containing_commit,
    )
    return validated, False


def make_unified_receipt(
    *,
    user_id: str,
    epoch: int,
    updated_at: str,
    active_task: str,
    branch: str,
    learning_scopes: dict[str, Any] | None = None,
    tasks: list[str] | None = None,
    blockers: list[str] | None = None,
    next_action: str | None = None,
    previous: dict[str, Any] | None = None,
    containing_commit: str | None = None,
) -> dict[str, Any]:
    receipt: dict[str, Any] = {
        "schema": SCHEMA,
        "user_id": user_id,
        "epoch": epoch,
        "updated_at": updated_at,
        "active_task": active_task,
        "branch": branch,
        "no_self_referential_commit_hash": True,
    }
    if learning_scopes is not None:
        receipt["learning_scopes"] = learning_scopes
    if tasks is not None:
        receipt["tasks"] = list(tasks)
    if blockers is not None:
        receipt["blockers"] = list(blockers)
    if next_action is not None:
        receipt["next_action"] = next_action
    receipt["content_sha256"] = content_sha256(receipt)
    validate_unified_receipt(receipt, previous=previous, containing_commit=containing_commit)
    return receipt
