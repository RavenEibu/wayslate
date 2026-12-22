"""Validate contributor receipts and classify the drift between local branches."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import tempfile
import warnings
from datetime import datetime
from pathlib import Path, PurePosixPath

from fleet_dashboard import local_git

SCHEMA = "wayslate-user-receipt/v1"
REQUIRED = {
    "schema", "user_id", "epoch", "updated_at", "active_task", "branch",
    "content_sha256", "no_self_referential_commit_hash",
}
OPTIONAL = {"learning_scopes", "tasks", "blockers", "next_action"}
LEGACY_ACTIVITY_FIELDS = {"schema", "login", "branch", "revision", "tasks", "blockers", "next_action"}
TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt](?:[01][0-9]|2[0-3]):[0-5][0-9]:"
    r"(?:[0-5][0-9]|60)(?:\.[0-9]+)?(?:[Zz]|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


def content_sha256(receipt):
    payload = {key: value for key, value in receipt.items() if key != "content_sha256"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _validate_scopes(scopes):
    if not isinstance(scopes, dict) or scopes.keys() - {"domain", "framework"}:
        raise ValueError("learning_scopes must contain only domain and framework scopes")
    for name, scope in scopes.items():
        if (not isinstance(scope, dict) or scope.keys() - {"auto_accept", "candidate_refs"}
                or scope.get("auto_accept") is not False):
            raise ValueError(f"learning_scopes.{name} must set auto_accept to false")
        refs = scope.get("candidate_refs", [])
        if (not isinstance(refs, list) or len(refs) > 16
                or any(not isinstance(ref, str) or not 1 <= len(ref) <= 512 for ref in refs)
                or len(set(refs)) != len(refs)):
            raise ValueError(f"learning_scopes.{name}.candidate_refs must be at most 16 unique pointers")


def learning_checkpoint(*, domain=(), framework=()):
    if isinstance(domain, (str, bytes)) or isinstance(framework, (str, bytes)):
        raise ValueError("learning candidates must be supplied as collections of pointers")
    scopes = {name: {"auto_accept": False, "candidate_refs": list(refs)}
              for name, refs in (("domain", domain), ("framework", framework))}
    _validate_scopes(scopes)
    return scopes


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _validate_string_list(items, field):
    if (not isinstance(items, list) or len(items) > 30
            or any(not isinstance(item, str) or not item.strip() or len(item) > 250 for item in items)
            or len(set(items)) != len(items)):
        raise ValueError(f"invalid receipt {field}")


def _legacy_canonical(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8")


def parse_historical_receipt(record, *, expected_branch: str | None = None, containing_commit: str | None = None):
    """Validate a unified v1 receipt or historical legacy activity receipt.

    Returns (normalized_receipt, is_legacy).
    """
    if isinstance(record, dict) and set(record) == {"activity", "sha256"}:
        state = record.get("activity")
        if (not isinstance(state, dict) or set(state) != LEGACY_ACTIVITY_FIELDS
                or type(state["schema"]) is not int or state["schema"] != 1
                or not isinstance(state["login"], str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", state["login"])
                or not isinstance(state["branch"], str) or not 1 <= len(state["branch"]) <= 255
                or type(state["revision"]) is not int or state["revision"] < 1
                or not isinstance(state["next_action"], str) or len(state["next_action"]) > 500):
            raise ValueError("invalid legacy activity receipt")
        _validate_string_list(state["tasks"], "tasks")
        _validate_string_list(state["blockers"], "blockers")
        expected_sha = hashlib.sha256(_legacy_canonical(state)).hexdigest()
        if record.get("sha256") != expected_sha:
            raise ValueError("legacy activity receipt checksum does not match")
        if expected_branch is not None and state["branch"] != expected_branch:
            raise ValueError(f"receipt branch {state['branch']!r} does not match {expected_branch!r}")
        tasks = list(state["tasks"])
        normalized = {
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
        return normalized, True
    if expected_branch is not None and isinstance(record, dict) and record.get("branch") != expected_branch:
        raise ValueError(f"receipt branch {record.get('branch')!r} does not match {expected_branch!r}")
    validate_receipt(record, containing_commit=containing_commit)
    return record, False


def validate_receipt(receipt, *, previous=None, containing_commit: str | None = None):
    if (not isinstance(receipt, dict) or REQUIRED - receipt.keys()
            or receipt.keys() - (REQUIRED | OPTIONAL)):
        raise ValueError("receipt has missing or unexpected fields")
    if receipt["schema"] != SCHEMA:
        raise ValueError(f"receipt requires schema {SCHEMA}")
    user = receipt["user_id"]
    if not isinstance(user, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", user):
        raise ValueError("invalid receipt user_id")
    if type(receipt["epoch"]) is not int or receipt["epoch"] < 0:
        raise ValueError("receipt epoch must be a non-negative integer")
    timestamp = receipt["updated_at"]
    if not isinstance(timestamp, str) or not TIMESTAMP.fullmatch(timestamp):
        raise ValueError("receipt updated_at must be an RFC 3339 timestamp")
    datetime.fromisoformat(timestamp[:10])
    for key, low, high in (("active_task", 0, 128), ("branch", 1, 255)):
        if not isinstance(receipt[key], str) or not low <= len(receipt[key]) <= high:
            raise ValueError(f"invalid receipt {key}")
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
        if isinstance(previous, dict) and set(previous) == {"activity", "sha256"}:
            previous, _ = parse_historical_receipt(previous)
        elif not (isinstance(previous, dict) and previous.get("updated_at") == "" and previous.get("schema") == SCHEMA):
            validate_receipt(previous)
        if user != previous["user_id"]:
            raise ValueError("receipt owner differs from previous receipt")
        if receipt != previous and receipt["epoch"] <= previous["epoch"]:
            raise ValueError("changed receipt requires a higher epoch")


def make_receipt(*, user_id, epoch, updated_at, active_task, branch, learning_scopes=None,
                 tasks=None, blockers=None, next_action=None,
                 previous=None, containing_commit=None):
    receipt = {"schema": SCHEMA, "user_id": user_id, "epoch": epoch, "updated_at": updated_at,
               "active_task": active_task, "branch": branch, "no_self_referential_commit_hash": True}
    if learning_scopes is not None:
        receipt["learning_scopes"] = learning_scopes
    if tasks is not None:
        receipt["tasks"] = list(tasks)
    if blockers is not None:
        receipt["blockers"] = list(blockers)
    if next_action is not None:
        receipt["next_action"] = next_action
    receipt["content_sha256"] = content_sha256(receipt)
    validate_receipt(receipt, previous=previous, containing_commit=containing_commit)
    return receipt


def _require(result, action):
    if result.returncode:
        raise ValueError(f"cannot {action}: {os.fsdecode(result.stderr).strip()}")
    return result.stdout


def _branch_head(repo, branch):
    for ref in (f"refs/heads/{branch}^{{commit}}", f"refs/remotes/{branch}^{{commit}}"):
        res = local_git(repo, "rev-parse", "--verify", ref)
        if res.returncode == 0:
            return res.stdout.decode("ascii").strip()
    return _require(local_git(repo, "rev-parse", "--verify", f"refs/heads/{branch}^{{commit}}"),
                    f"resolve branch {branch!r}").decode("ascii").strip()


def _changed_paths(repo, base, tip):
    output = _require(local_git(repo, "diff", "--name-only", "--no-renames", "--no-ext-diff",
                                "-z", base, tip, "--"), "read changed paths")
    return {os.fsdecode(path) for path in output.split(b"\0") if path}


def _merge_conflicts(repo, left, right):
    # A disposable repository confines merged objects and uses built-in merge drivers.
    # The current repo supplies existing objects through a read-only alternate.
    objects = _require(local_git(repo, "rev-parse", "--path-format=absolute", "--git-path", "objects"),
                       "locate Git objects").removesuffix(b"\n")
    object_format = _require(local_git(repo, "rev-parse", "--show-object-format"),
                             "identify Git object format").decode("ascii").strip()
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ATTR_NOSYSTEM="1",
               GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="")
    with tempfile.TemporaryDirectory() as directory:
        prefix = ["git", "--no-optional-locks", "-C", directory]
        created = subprocess.run(
            [*prefix, "init", "--bare", "--template=", f"--object-format={object_format}", "-q"],
            env=env, capture_output=True, check=False,
        )
        _require(created, "initialize temporary Git object store")
        (Path(directory) / "objects" / "info" / "alternates").write_bytes(objects + b"\n")
        result = subprocess.run([*prefix, "merge-tree", "--write-tree", left, right],
                                env=env, capture_output=True, check=False)
        if result.returncode == 1:
            return True
        _require(result, "compare branch trees")
        return False


def classify_drift(repo: Path, user_branch: str, *, main: str = "main"):
    logical = user_branch.split("/", 1)[1] if "/" in user_branch and not user_branch.startswith("user/") else user_branch
    if not logical.startswith("user/") or logical == "user/":
        raise ValueError("user branch must be under user/")
    left, right = _branch_head(repo, main), _branch_head(repo, user_branch)
    base_result = local_git(repo, "merge-base", left, right)
    overlap = []
    if base_result.returncode == 1:
        base = None
        classification = "CONFLICT"
    else:
        base = _require(base_result, "find merge base").decode("ascii").strip()
        if base in (left, right):
            classification = "CLEAN"
        else:
            overlap = sorted(_changed_paths(repo, base, left) & _changed_paths(repo, base, right))
            if _merge_conflicts(repo, left, right):
                classification = "CONFLICT"
            else:
                classification = "MATERIAL_OVERLAP" if overlap else "COMPATIBLE_PARALLEL"
    return {"main": main, "branch": user_branch, "main_head": left, "user_head": right,
            "merge_base": base, "classification": classification, "overlap": overlap}


def user_branches(repo: Path, *, include_remote: bool = False, remote: str = "origin"):
    output = _require(local_git(repo, "for-each-ref", "--format=%(refname:strip=2)",
                                "refs/heads/user/"), "list user branches")
    local = set(os.fsdecode(output).splitlines())
    if include_remote:
        output = _require(local_git(repo, "for-each-ref", "--format=%(refname:strip=2)",
                                    f"refs/remotes/{remote}/user/"), "list remote user branches")
        for ref in os.fsdecode(output).splitlines():
            short = ref.removeprefix(f"{remote}/")
            if short not in local or _branch_head(repo, short) != _branch_head(repo, ref):
                local.add(ref)
    return sorted(local)


def max_history_receipt(
    repo: Path,
    head: str,
    path: str,
    *,
    skip_commits: set[str] | None = None,
    warnings_out: list[str] | None = None,
):
    """Scan first-parent Git history for the highest-epoch valid receipt at `path`.

    Skips unparseable historical commits with a warning instead of permanently blocking
    a contributor, does not enforce expected_branch on historical commits, and distinguishes
    absent paths from real Git command errors.
    """
    relative = PurePosixPath(path)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("receipt path must be relative to the Git worktree")
    ref = str(relative)
    shallow = local_git(repo, "rev-parse", "--is-shallow-repository")
    if shallow.returncode != 0:
        raise ValueError(f"cannot inspect repository depth: {os.fsdecode(shallow.stderr).strip()}")
    if shallow.stdout.decode("ascii", errors="replace").strip() == "true":
        raise ValueError("cannot verify monotonic receipt epoch in a shallow repository")
    head_check = local_git(repo, "rev-parse", "--verify", f"{head}^{{commit}}")
    if head_check.returncode != 0:
        return None
    hist_out = _require(
        local_git(repo, "--literal-pathspecs", "log", "--first-parent", "--format=%H", head, "--", ref),
        "read receipt history",
    )
    max_previous = None
    skip = skip_commits or set()
    for prior_commit in hist_out.decode("ascii").splitlines():
        commit_id = prior_commit.strip()
        if not commit_id or commit_id in skip:
            continue
        tree_out = _require(
            local_git(repo, "--literal-pathspecs", "ls-tree", "-z", commit_id, "--", ref),
            f"inspect historical receipt tree at {commit_id[:12]}",
        )
        if not tree_out:
            continue
        if not tree_out.startswith((b"100644 blob ", b"100755 blob ")):
            msg = f"skipped non-file historical receipt at {commit_id[:12]}"
            if warnings_out is not None:
                warnings_out.append(msg)
            else:
                warnings.warn(msg, UserWarning, stacklevel=2)
            continue
        prior_blob = _require(
            local_git(repo, "show", f"{commit_id}:{ref}"),
            f"read historical receipt at {commit_id[:12]}",
        )
        try:
            prior_raw = json.loads(prior_blob)
            if not isinstance(prior_raw, dict):
                raise ValueError("previous receipt must be an object")
            prior_data, _ = parse_historical_receipt(
                prior_raw,
                expected_branch=None,
                containing_commit=commit_id,
            )
        except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            msg = f"skipped unparseable historical receipt at {commit_id[:12]}: {exc}"
            if warnings_out is not None:
                warnings_out.append(msg)
            else:
                warnings.warn(msg, UserWarning, stacklevel=2)
            continue
        prior_epoch = prior_data.get("epoch")
        if isinstance(prior_epoch, int) and not isinstance(prior_epoch, bool):
            if max_previous is None or prior_epoch > max_previous["epoch"]:
                max_previous = prior_data
    return max_previous


def branch_receipt(repo: Path, head: str, path: str, *, expected_branch: str | None = None):
    relative = PurePosixPath(path)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError("receipt path must be relative to the Git worktree")
    ref = str(relative)
    history = _require(local_git(repo, "--literal-pathspecs", "log", "--first-parent",
                                 "--format=%H", head, "--", ref),
                       "find receipt history").decode("ascii").splitlines()
    if not history:
        raise ValueError(f"receipt {ref!r} is missing")
    containing = history[0].strip()
    tree_out = _require(
        local_git(repo, "--literal-pathspecs", "ls-tree", "-z", head, "--", ref),
        f"inspect receipt tree at {head}",
    )
    if not tree_out:
        raise ValueError(f"receipt {ref!r} is missing at {head}")
    blob_bytes = _require(local_git(repo, "show", f"{head}:{ref}"), f"read receipt at {head}")
    raw_receipt = json.loads(blob_bytes)
    receipt, is_legacy = parse_historical_receipt(raw_receipt, expected_branch=expected_branch, containing_commit=containing)
    history_warnings: list[str] = []
    max_previous = max_history_receipt(repo, head, ref, skip_commits={containing}, warnings_out=history_warnings)
    if not is_legacy:
        validate_receipt(receipt, previous=max_previous, containing_commit=containing)
    elif max_previous is not None:
        if receipt["user_id"] != max_previous["user_id"]:
            raise ValueError("receipt owner differs from previous receipt")
        if receipt != max_previous and receipt["epoch"] <= max_previous["epoch"]:
            raise ValueError("changed receipt requires a higher epoch")
    result = {"containing_commit": containing, "receipt": receipt}
    if history_warnings:
        result["receipt_warnings"] = history_warnings
    return result
