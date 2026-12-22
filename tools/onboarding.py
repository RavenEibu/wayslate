"""Resumable first run and deterministic project blueprint."""
import hashlib
import json
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from wayslate.common import atomic_write, git, home, kit_root, locked
from wayslate.contracts import encoded, validate
from wayslate.init_project import ADAPTER, CONTEXT_MD, RULES_MD, registry_text, surfaces

if __package__:
    from . import upstream_lock
else:
    import upstream_lock

STAGES = {
    "UNINITIALIZED": (),
    "WORK_PROFILE_PENDING": ("project", "user_id", "language"),
    "ENVIRONMENT_SETUP": ("mode",),
    "SOURCE_REGISTRY_SETUP": ("source",),
    "METHODOLOGY_SETUP": ("methodology", "verification"),
    "AI_COLLABORATION_SETUP": ("collaboration", "specialist"),
    "CALIBRATION": ("calibration",),
    "READY": (),
}


def deployment(values, state="context.md"):
    project = values["project"]
    data = dict(version=2, deployment_id=project, mode=values["mode"],
                context_registry="CONTEXT.toml", framework_root="wayslate:kit",
                users=[dict(user_id=values["user_id"], language=values["language"])],
                repositories=[dict(repository_id=project, role="PROJECT_CONTEXT",
                                   location=".", authority=True)],
                work_contexts=[dict(context_id=project, repository_id=project, scope="PROJECT",
                                    context_ref=state, format="TASK_CAPSULE_MARKDOWN")],
                runtime=dict(discovery="AT_EXECUTION"),
                secrets=dict(storage="EXTERNAL_OWNER_SCOPED_STORE", plaintext_git=False))
    if data["mode"] == "GIT_REVIEWED_TEAM":
        data["coordination"] = dict(provider=values.get("provider", "github"),
                                    project_repository_id=project, integration_branch="main",
                                    user_branch_prefix="user/", human_review_required=True,
                                    agent_merge_allowed=False)
    return validate("deployment-v2", data)


def blueprint(values, root=None):
    state, routes = surfaces(root) if root else ("context.md", {"rules": "RULES.md"})
    rules = routes["rules"]
    tasks = routes.get("tasks", "tasks/")
    routes["tasks"] = tasks
    data = deployment(values, state)
    project = data["deployment_id"]
    owner = values["user_id"]
    registry = registry_text(project, owner, values["language"], project, state, routes)
    files = {
        "AGENTS.md": ADAPTER.encode(),
        "AI_BOOTSTRAP.md": (
            f"# AI bootstrap for {project}\n\n"
            f"Read `CONTEXT.toml`, `README.md`, `{rules}`, and `{state}` first. Consult `sources.md` on demand.\n\n"
            "Default safety: start in `MODE = READ_ONLY` (`EVIDENCE != AUTHORIZATION`).\n"
        ).encode("utf-8"),
        "README.md": f"# {project}\n\nUse {state} for current work.\n".encode(),
        state: CONTEXT_MD.format(slug=project, goal="").encode(),
        rules: RULES_MD.encode(),
        "CONTEXT.toml": registry.encode(),
        "deployment.json": encoded(data),
        f"{tasks}task-context.md": (kit_root() / "templates/task-context.md").read_bytes(),
        "sources.md": f"# Sources\n\n{values['source']}\n".encode(),
        "history/index.md": b"# History\n\nConsult on demand.\n",
    }
    profiles = {
        "methodology-profile": dict(methodology=values["methodology"], verification=values["verification"]),
        "ai-collaboration-profile": dict(collaboration=values["collaboration"],
                                         calibration=values["calibration"], human_approval=True),
        "expert-profile": dict(l3_specialist_binding=values["specialist"], l4_authority="NONE",
                               binding_grants_authority=False),
    }
    for name, profile in profiles.items():
        files[f"{name}.json"] = encoded(validate(name, dict(version=1, **profile)))
    blobs = [dict(
        path=f"{tasks}task-context.md",
        source="templates/task-context.md",
        sha256=hashlib.sha256(files[f"{tasks}task-context.md"]).hexdigest(),
        editable=True,
    )]
    lock = dict(version=1, generation=values.get("generation", "local"), blobs=blobs)
    files[upstream_lock.CANONICAL_LOCK_PATH] = encoded(validate("upstream-lock", lock))
    return files


def _equivalent_lock(root, existing_path, expected_bytes):
    """Return True when an existing legacy lockfile has semantically equivalent lock content."""
    try:
        existing = json.loads(existing_path.read_text(encoding="utf-8"))
        expected = json.loads(expected_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False
    if not isinstance(existing, dict) or not isinstance(expected, dict):
        return False
    if existing.get("version") != expected.get("version"):
        return False
    if existing.get("generation") != expected.get("generation"):
        return False

    def _norm_blobs(doc):
        blobs = doc.get("blobs")
        if not isinstance(blobs, list):
            return None
        out = set()
        for item in blobs:
            resolved, err = upstream_lock.resolve_blob(root, item)
            if err is not None or resolved is None:
                return None
            out.add((resolved.dest_rel, resolved.source_rel, resolved.expected_sha))
        return out

    existing_blobs = _norm_blobs(existing)
    expected_blobs = _norm_blobs(expected)
    return existing_blobs is not None and existing_blobs == expected_blobs


def scaffold(root, values):
    files = blueprint(values, root)
    pending = []
    for name in files:
        path = root / name
        if path.is_symlink() or path.parent.is_symlink() or (
                path.parent.exists() and not path.parent.is_dir()):
            raise ValueError(f"unsafe path: {name}")
    satisfied_by_legacy_lock = False
    for legacy_lock in upstream_lock.LOCK_CANDIDATES:
        if legacy_lock == upstream_lock.CANONICAL_LOCK_PATH:
            continue
        legacy_path = root / legacy_lock
        if legacy_path.is_symlink():
            raise ValueError(f"unsafe path: {legacy_lock}")
        if legacy_path.exists():
            if legacy_path.is_file() and _equivalent_lock(
                    root, legacy_path, files[upstream_lock.CANONICAL_LOCK_PATH]):
                satisfied_by_legacy_lock = True
                continue
            raise ValueError(f"refusing overwrite: {legacy_lock}")
    for name, content in files.items():
        if name == upstream_lock.CANONICAL_LOCK_PATH and satisfied_by_legacy_lock and not (root / name).exists():
            continue
        path = root / name
        if path.exists():
            if path.is_file() and name.casefold() in {"context.md", "rules.md"}:
                continue
            if not path.is_file() or path.read_bytes() != content:
                raise ValueError(f"refusing overwrite: {name}")
        else:
            pending.append(path)
    for path in pending:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(files[path.relative_to(root).as_posix()])
    return len(pending)


def seed_private_state(folder, profile):
    path = folder / "seat-context.json"
    if path.is_symlink():
        raise ValueError("unsafe private state path")
    if path.exists():
        current = json.loads(path.read_bytes())
        if (current.get("deployment_id"), current.get("seat_id")) != (profile["project"], profile["user_id"]):
            raise ValueError("private state binding mismatch")
        return
    snapshot = dict(version=1, deployment_id=profile["project"], seat_id=profile["user_id"],
                    state_version=0, updated_at=datetime.now(timezone.utc).isoformat(),
                    active_topics=[], recent_material_changes=[], environment_refs=[],
                    capability_refs=[], promotion_candidate_refs=[], next_action="Review project context.")
    atomic_write(path, encoded(snapshot))


def onboard(root, updates, stop_at=None):
    root = root.resolve()
    folder = home() / ".wayslate-state/onboarding" / hashlib.sha256(bytes(root)).hexdigest()
    if home().is_relative_to(root) or folder.resolve() != folder:
        raise ValueError("private onboarding state must be outside the project")
    state = folder / "state.json"
    with locked(folder / "state.lock"):
        saved = json.loads(state.read_bytes()) if state.exists() else dict(stage="UNINITIALIZED", values={})
        values = saved["values"] | {k: v for k, v in updates.items() if v is not None}
        if saved["stage"] == "READY":
            if values != saved["values"]:
                raise ValueError("cannot reconfigure a completed deployment")
            return "READY"
        stages = list(STAGES)
        for stage in stages[stages.index(saved["stage"]):]:
            fields = STAGES[stage]
            if stage == "READY":
                profile = {k: values[k] for k in ("project", "user_id", "language", "mode")}
                profile.update(version=1, private_state=values.get("private_state", False))
                validate("work-profile", profile)
                scaffold(root, values)
                if profile["private_state"]:
                    seed_private_state(folder, profile)
                atomic_write(folder / "work-profile.json", encoded(profile))
            atomic_write(state, encoded(dict(stage=stage, values=values)))
            if stage == stop_at or any(not values.get(k, "").strip() for k in fields):
                return stage
        return "READY"


def preflight(path, user, branch):
    data = validate("deployment-v2", json.loads(path.read_bytes()))
    users = {u["user_id"]: u for u in data.get("users", [])}
    if len(users) != len(data.get("users", [])) or not users.get(user, {}).get("language"):
        raise ValueError("missing user language or duplicate user")
    repos = {r["repository_id"]: r for r in data["repositories"]}
    contexts = data["work_contexts"]
    if len(repos) != len(data["repositories"]) or len({c["context_id"] for c in contexts}) != len(contexts):
        raise ValueError("duplicate repository or context")
    root = path.resolve().parent
    registry = (root / data["context_registry"]).resolve()
    framework = kit_root() if data["framework_root"] == "wayslate:kit" else root / data["framework_root"]
    if not registry.is_relative_to(root) or not (framework / "contracts/deployment-v2.schema.json").is_file():
        raise ValueError("invalid registry or framework boundary")
    config = tomllib.loads(registry.read_text(encoding="utf-8-sig"))
    routes = config.get("projects")
    if not isinstance(routes, list) or not routes or not all(isinstance(r, dict) for r in routes):
        raise ValueError("missing project routes")
    for route in routes:
        for field in ("readme", "context"):
            value = route.get(field)
            if not isinstance(value, str) or not value:
                raise ValueError("invalid project route")
            target = (root / value).resolve()
            if not target.is_relative_to(root) or not target.is_file():
                raise ValueError("unsafe project route")
    projects = set()
    for context in contexts:
        repo = repos.get(context["repository_id"])
        if not repo:
            raise ValueError("unknown repository")
        base = (root / repo["location"]).resolve()
        ref = (base / context["context_ref"]).resolve()
        if not ref.is_relative_to(base) or not ref.is_file():
            raise ValueError("invalid context boundary")
        if context["scope"] == "PROJECT":
            if repo["role"] != "PROJECT_CONTEXT" or not repo["authority"] or not base.is_relative_to(root):
                raise ValueError("project authority required")
            projects.add(repo["repository_id"])
    if not projects or config.get("version") != 1:
        raise ValueError("missing project or registry")
    if "coordination" in data:
        if branch is None:
            branch = git(root, "branch", "--show-current", check=False).stdout.decode().strip()
        team = data["coordination"]
        prefix = team["user_branch_prefix"] + user
        if git(root, "check-ref-format", "--branch", branch, check=False).returncode:
            raise ValueError("invalid team branch")
        if team["project_repository_id"] not in projects or not (
                branch == prefix or branch.startswith(prefix + "/")):
            raise ValueError("team repository or user branch mismatch")
    return data["mode"]
