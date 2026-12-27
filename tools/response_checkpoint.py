"""Deterministic response checkpoint, independent of provider/topology.

Trusted host resolves identity and work/seat resources; AuthorizedStore authenticates
all operations and enforces grants, branch protections and CAS. No host integration
is claimed by importing this module.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
from typing import Protocol

SHA = re.compile(r"[a-f0-9]{40}\Z")
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
OP_ID = re.compile(r"[A-Za-z0-9_-]{8,80}\Z")
WORK_EVENTS = frozenset({"operator_instruction", "work", "evidence", "decision", "authorization",
                         "task_state", "dependency", "blocker", "next_action", "source_revision"})
SEAT_EVENTS = frozenset({"selected_work", "personal_blocker", "operator_preference", "environment_choice"})


class CheckpointError(ValueError):
    pass


@dataclass(frozen=True)
class Resource:
    authority: str
    scope: str
    key: str


@dataclass(frozen=True)
class Snapshot:
    resource: Resource
    revision: str
    content: bytes


@dataclass(frozen=True)
class TaskBinding:
    task: str
    operator: str
    accepted: Resource
    working: Resource
    seat: Resource | None = None


@dataclass(frozen=True)
class Session:
    binding: TaskBinding
    accepted: Snapshot
    working: Snapshot
    seat: Snapshot | None


class AuthorizedStore(Protocol):
    def authenticate(self, binding: TaskBinding) -> bool: ...
    def read(self, resource: Resource) -> Snapshot: ...
    def authorize(self, resource: Resource, operator: str, operation_id: str) -> bool: ...
    def write_cas(self, snapshot: Snapshot, content: bytes, operation_id: str, operator: str) -> str: ...
    def read_at(self, resource: Resource, revision: str) -> bytes: ...


def _valid(snapshot: Snapshot, resource: Resource) -> bool:
    return (isinstance(snapshot, Snapshot) and snapshot.resource == resource
            and isinstance(snapshot.revision, str) and SHA.fullmatch(snapshot.revision) is not None
            and isinstance(snapshot.content, bytes) and len(snapshot.content) <= 1_048_576)


def _status(value: str, **kw) -> dict:
    return {"contract": "TASK_RESPONSE_CHECKPOINT_REQUIRED", "status": value, **kw}


class ResponseFinalizer:
    def __init__(self, store: AuthorizedStore):
        self.store = store

    def begin(self, binding: TaskBinding, *, private_needed: bool = False) -> Session:
        if (not isinstance(binding, TaskBinding) or
                not isinstance(binding.task, str) or not IDENT.fullmatch(binding.task) or
                not isinstance(binding.operator, str) or not IDENT.fullmatch(binding.operator) or
                not isinstance(binding.accepted, Resource) or
                not isinstance(binding.working, Resource) or
                binding.accepted.authority != "work" or binding.working.authority != "work" or
                (binding.seat is not None and
                 (not isinstance(binding.seat, Resource) or binding.seat.authority != "seat")) or
                (private_needed and binding.seat is None)):
            raise CheckpointError("INVALID_TRUSTED_BINDING")
        if self.store.authenticate(binding) is not True:
            raise CheckpointError("UNAUTHORIZED_BINDING")
        accepted = self.store.read(binding.accepted)
        working = self.store.read(binding.working)
        if not _valid(accepted, binding.accepted) or not _valid(working, binding.working):
            raise CheckpointError("UNVERIFIED_WORK_CONTEXT")
        seat = self.store.read(binding.seat) if private_needed else None
        if private_needed and not _valid(seat, binding.seat):
            raise CheckpointError("UNVERIFIED_PRIVATE_SEAT")
        return Session(binding, accepted, working, seat)

    def close(self, session: Session, *, operation_id: str, events: list[str],
              proposed_work: bytes | None = None, proposed_seat: bytes | None = None) -> dict:
        receipts: list[dict] = []
        if not isinstance(operation_id, str) or not OP_ID.fullmatch(operation_id):
            return _status("TASK_CHECKPOINT_BLOCKED", reason="INVALID_OPERATION_ID", receipts=[])
        if not isinstance(session, Session) or not isinstance(events, list) or any(
                not isinstance(e, str) or e not in WORK_EVENTS | SEAT_EVENTS for e in events):
            return _status("TASK_CHECKPOINT_BLOCKED", reason="INVALID_SESSION_OR_EVENTS", receipts=[])
        work_events, seat_events = bool(set(events) & WORK_EVENTS), bool(set(events) & SEAT_EVENTS)
        if any(p is not None and (not isinstance(p, bytes) or len(p) > 1_048_576)
               for p in (proposed_work, proposed_seat)):
            return _status("TASK_CHECKPOINT_BLOCKED", reason="INVALID_PAYLOAD", receipts=[])
        if (work_events and proposed_work is None) or (seat_events and proposed_seat is None):
            return _status("TASK_CHECKPOINT_BLOCKED", reason="MISSING_MATERIAL_PAYLOAD", receipts=[])
        if (proposed_work is not None and not work_events and proposed_work != session.working.content) or (
                proposed_seat is not None and not seat_events):
            return _status("TASK_CHECKPOINT_BLOCKED", reason="UNDECLARED_DELTA", receipts=[])
        if seat_events and session.seat is None:
            return _status("TASK_CHECKPOINT_BLOCKED", reason="PRIVATE_SEAT_NOT_SELECTED", receipts=[])
        try:
            if self.store.authenticate(session.binding) is not True:
                raise CheckpointError("AUTHENTICATION_CHANGED")
            for baseline in (session.accepted, session.working, session.seat):
                if baseline is None:
                    continue
                observed = self.store.read(baseline.resource)
                if not _valid(observed, baseline.resource) or observed != baseline:
                    raise CheckpointError("STALE_OR_UNVERIFIED_CONTEXT")
        except Exception:
            return _status("TASK_CONTEXT_FRESHNESS_UNVERIFIED", reason="FRESHNESS_CHECK_FAILED", receipts=[])
        writes = []
        if work_events and proposed_work != session.working.content:
            writes.append((session.working, proposed_work))
        if seat_events and proposed_seat != session.seat.content:
            writes.append((session.seat, proposed_seat))
        if not writes:
            return _status("TASK_CONTINUITY_UNCHANGED", commits=0, receipts=[],
                           work_revision=session.working.revision)
        for snapshot, content in writes:
            try:
                if self.store.authorize(snapshot.resource, session.binding.operator, operation_id) is not True:
                    raise CheckpointError("WRITE_AUTHORIZATION_REQUIRED")
                new_revision = self.store.write_cas(snapshot, content, operation_id, session.binding.operator)
                if (not isinstance(new_revision, str) or not SHA.fullmatch(new_revision)
                        or new_revision == snapshot.revision):
                    raise CheckpointError("UNVERIFIED_REMOTE_REVISION")
                observed = self.store.read(snapshot.resource)
                pinned = self.store.read_at(snapshot.resource, new_revision)
                if (not _valid(observed, snapshot.resource) or observed.revision != new_revision
                        or observed.content != content or pinned != content):
                    raise CheckpointError("REMOTE_READBACK_MISMATCH")
                receipts.append({"authority": snapshot.resource.authority,
                                 "scope": snapshot.resource.scope,
                                 "key": snapshot.resource.key, "revision": new_revision,
                                 "sha256": hashlib.sha256(content).hexdigest()})
            except Exception:
                done = {r["authority"] for r in receipts}
                pending = [s.resource.authority for s, _ in writes if s.resource.authority not in done]
                return _status("TASK_CHECKPOINT_BLOCKED", reason="WRITE_OR_READBACK_FAILED",
                               receipts=receipts, pending=pending)
        return _status("TASK_CHECKPOINT_PERSISTED", receipts=receipts, commits=len(receipts))


@dataclass(frozen=True)
class ResponseWork:
    text: str
    proposed_work: bytes | None = None
    proposed_seat: bytes | None = None


def execute_task_response(*, store: AuthorizedStore, binding: TaskBinding, operation_id: str,
                          work, trusted_events, private_needed: bool = False) -> dict:
    """Host-owned execution boundary; events MUST come from trusted user/tool capture.

    A client not routed through this boundary remains NOT_ENFORCED.
    """
    engine = ResponseFinalizer(store)
    try:
        session = engine.begin(binding, private_needed=private_needed)
        result = work(session)
        if not isinstance(result, ResponseWork) or not isinstance(result.text, str):
            raise CheckpointError("INVALID_RESPONSE_OBJECT")
        events = trusted_events()
        checkpoint = engine.close(session, operation_id=operation_id, events=events,
                                  proposed_work=result.proposed_work,
                                  proposed_seat=result.proposed_seat)
        if checkpoint["status"] not in {"TASK_CHECKPOINT_PERSISTED", "TASK_CONTINUITY_UNCHANGED"}:
            return {"text": None, "checkpoint": checkpoint}
        return {"text": result.text, "checkpoint": checkpoint}
    except Exception:
        return {"text": None, "checkpoint": _status("TASK_CHECKPOINT_BLOCKED",
                reason="HOST_BOUNDARY_FAILED", receipts=[])}
