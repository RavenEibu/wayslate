#!/usr/bin/env python3
"""Optional Private-State Adapter: Optimistic Multi-Writer Reconciliation (F-021).

OPTIONAL ADAPTER ONLY — NOT required for default INDIVIDUAL_WORK or
GIT_REVIEWED_TEAM mode.

Workflow:
  1. Check base_version against current state version.
  2. On STALE_BASE (base_version < current_version):
     - Re-read current state and intermediate deltas since base_version.
     - Attempt disjoint semantic delta reconciliation (non-overlapping paths).
     - If any semantic path overlaps or conflicts, surface an explicit CONFLICT
       and never silently overwrite.
"""
from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any


def _state_hash(data: dict[str, Any]) -> str:
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class SemanticOperation:
    op: str  # "set", "remove", "append_unique"
    path: str
    value: Any = None


@dataclass(frozen=True)
class DeltaProposal:
    writer_id: str
    base_version: int
    operations: tuple[SemanticOperation, ...]


@dataclass
class ReconciledState:
    version: int
    data: dict[str, Any]
    history: list[dict[str, Any]] = field(default_factory=list)

    @property
    def state_hash(self) -> str:
        return _state_hash(self.data)


def _paths_overlap(path_a: str, path_b: str) -> bool:
    if path_a == path_b:
        return True
    return path_a.startswith(path_b + ".") or path_b.startswith(path_a + ".")


def _apply_operations(data: dict[str, Any], operations: tuple[SemanticOperation, ...]) -> dict[str, Any]:
    updated = copy.deepcopy(data)
    for operation in operations:
        parts = operation.path.split(".")
        if not parts or any(not p for p in parts):
            raise ValueError(f"invalid semantic path: {operation.path!r}")
        cursor = updated
        for segment in parts[:-1]:
            if segment not in cursor or not isinstance(cursor[segment], dict):
                cursor[segment] = {}
            cursor = cursor[segment]
        leaf = parts[-1]
        if operation.op == "set":
            cursor[leaf] = copy.deepcopy(operation.value)
        elif operation.op == "remove":
            cursor.pop(leaf, None)
        elif operation.op == "append_unique":
            existing = cursor.get(leaf)
            if existing is None:
                cursor[leaf] = [copy.deepcopy(operation.value)]
            elif isinstance(existing, list):
                if operation.value not in existing:
                    existing.append(copy.deepcopy(operation.value))
            else:
                raise ValueError(f"append_unique target is not a list: {operation.path}")
        else:
            raise ValueError(f"unsupported semantic operation: {operation.op!r}")
    return updated


class OptimisticReconciler:
    """In-memory / pure optimistic multi-writer reconciler with explicit conflict surfacing."""

    def __init__(self, initial_data: dict[str, Any] | None = None, version: int = 0) -> None:
        self.state = ReconciledState(version=version, data=copy.deepcopy(initial_data or {}), history=[])

    def apply(self, proposal: DeltaProposal) -> dict[str, Any]:
        current = self.state
        if proposal.base_version > current.version:
            return {
                "ok": False,
                "status": "REJECTED",
                "code": "INVALID_BASE_VERSION",
                "stale_base_detected": False,
                "current_version": current.version,
                "state_mutated": False,
                "conflicts": [],
            }

        if not proposal.operations:
            return {
                "ok": True,
                "status": "NOOP",
                "code": "NO_OPERATIONS",
                "stale_base_detected": False,
                "new_version": current.version,
                "state_mutated": False,
                "state_hash": current.state_hash,
                "conflicts": [],
            }

        stale_base = proposal.base_version < current.version
        if stale_base:
            # Re-read intermediate deltas since proposal.base_version
            intermediate = [h for h in current.history if h["version"] > proposal.base_version]
            intermediate_paths: list[tuple[int, str, str]] = []
            for entry in intermediate:
                for p in entry["touched_paths"]:
                    intermediate_paths.append((entry["version"], entry["writer_id"], p))

            conflicts: list[dict[str, Any]] = []
            # Without the delta of every version in between, an overlap could go unseen.
            covered = {h["version"] for h in intermediate if h["version"] <= current.version}
            missing = current.version - proposal.base_version - len(covered)
            if missing:
                conflicts.extend({
                    "path": path,
                    "missing_versions": missing,
                    "reason": "INCOMPLETE_HISTORY",
                } for path in sorted({op.path for op in proposal.operations}))
            for op in proposal.operations:
                for ver, other_writer, other_path in intermediate_paths:
                    if _paths_overlap(op.path, other_path):
                        conflicts.append({
                            "path": op.path,
                            "conflicting_path": other_path,
                            "conflicting_version": ver,
                            "conflicting_writer": other_writer,
                            "reason": "OVERLAPPING_SEMANTIC_DELTA",
                        })

            if conflicts:
                return {
                    "ok": False,
                    "status": "CONFLICT",
                    "code": "STALE_BASE_CONFLICT",
                    "stale_base_detected": True,
                    "current_version": current.version,
                    "state_mutated": False,
                    "conflicts": conflicts,
                }

        new_data = _apply_operations(current.data, proposal.operations)
        new_version = current.version + 1
        touched = sorted({op.path for op in proposal.operations})
        current.data = new_data
        current.version = new_version
        current.history.append({
            "version": new_version,
            "writer_id": proposal.writer_id,
            "base_version": proposal.base_version,
            "touched_paths": touched,
        })

        return {
            "ok": True,
            "status": "RECONCILED" if stale_base else "APPLIED",
            "code": "DISJOINT_RECONCILED" if stale_base else "APPLIED",
            "stale_base_detected": stale_base,
            "new_version": new_version,
            "state_mutated": True,
            "state_hash": current.state_hash,
            "conflicts": [],
        }
