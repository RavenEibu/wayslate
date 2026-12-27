"""Read the settings of a forge that `pr-check` needs to stop a merge, and say which are missing. It only reads.

The forge's own command line makes the requests, with the login it has. So this shows what that login may see, and a
setting that it may not see counts as missing.
"""
import json
import posixpath
import re
import subprocess
from urllib.parse import quote, unquote, urlsplit

from .common import clean_git_env

WORKFLOW, ENVIRONMENT, JOBS = "Wayslate rules", "rules", ("Scan rule files", "Approve rule changes")  # as in templates/pr-check
GUIDE = "https://github.com/RavenEibu/wayslate/blob/main/docs/cli.md#make-it-a-check-on-the-forge"


def read(repo, program, path):
    """One GET request. None when the forge has no such thing, or when this login or its plan does not include it."""
    try:
        done = subprocess.run([program, "api", path], cwd=repo, env=clean_git_env(), capture_output=True, encoding="utf-8",
                              errors="replace")
    except FileNotFoundError:
        raise ValueError(f"`{program}` is not installed. The settings are read through the forge's own command line") from None
    if done.returncode == 0:
        return json.loads(done.stdout)
    if re.search(r"\b40[34]\b", done.stderr):
        return None
    reason = (done.stderr.strip().splitlines() or ["no reason given"])[0]
    raise ValueError(f"`{program}` could not read the settings ({reason}). Run this inside the repository, after "
                     f"`{program} auth login`")


def _project(repo, program, path):
    project = read(repo, program, path)
    if not project:
        raise ValueError(f"the login of `{program}` cannot see this repository on the forge")
    if not project.get("default_branch"):
        raise ValueError("this repository has no default branch on the forge yet. Push a first commit, and then run this again")
    return project, quote(project["default_branch"], safe="")


def github(repo):
    """Yield (whether it is in place, what to say when it is, what to say when it is not) for each setting."""
    base = "repos/{owner}/{repo}"  # gh fills in the repository of the folder
    project, branch = _project(repo, "gh", base)
    name = project["default_branch"]
    flows = (read(repo, "gh", f"{base}/actions/workflows?per_page=100") or {}).get("workflows", [])
    yield (any(flow["name"] == WORKFLOW and flow["state"] == "active" for flow in flows),
           f"The workflow `{WORKFLOW}` is active", f"No active workflow has the name `{WORKFLOW}`")
    environment = read(repo, "gh", f"{base}/environments/{ENVIRONMENT}") or {}
    asks = [rule for rule in environment.get("protection_rules", []) if rule["type"] == "required_reviewers"]
    yield (any(rule.get("reviewers") for rule in asks), f"The environment `{ENVIRONMENT}` waits for a reviewer",
           f"The environment `{ENVIRONMENT}` has no required reviewers, so nobody is asked")
    yield (environment.get("can_admins_bypass") is False, "Administrators cannot skip that reviewer",
           "Administrators can skip that reviewer")

    # The required checks of each ruleset, and the rulesets that require a pull request. None is the older branch protection.
    checks, pulls = {}, set()
    for rule in read(repo, "gh", f"{base}/rules/branches/{branch}") or []:
        if rule["type"] == "required_status_checks":
            checks[rule["ruleset_id"]] = {check["context"] for check in rule["parameters"]["required_status_checks"]}
        elif rule["type"] == "pull_request":
            pulls.add(rule["ruleset_id"])
    older = (read(repo, "gh", f"{base}/branches/{branch}") or {}).get("protection") or {}
    older = older.get("required_status_checks") or {"enforcement_level": "off"}
    if older["enforcement_level"] != "off":
        checks[None] = set(older["contexts"])
    classic = read(repo, "gh", f"{base}/branches/{branch}/protection") or {}  # both kinds of rule can hold at once
    if classic.get("required_pull_request_reviews") is not None:
        pulls.add(None)
    yield (bool(pulls), f"A change of {name} needs a pull request",
           f"No rule requires a pull request for {name}, so somebody can push to it directly")
    for job in JOBS:
        yield (job in set().union(*checks.values()), f"`{job}` is a required check on {name}",
               f"`{job}` is not a required check on {name}")

    firm_cache = {}

    def firm(ruleset):
        if ruleset not in firm_cache:
            if ruleset is None:
                firm_cache[ruleset] = (older["enforcement_level"] == "everyone"
                                       or (classic.get("enforce_admins") or {}).get("enabled") is True)
            else:
                firm_cache[ruleset] = (read(repo, "gh", f"{base}/rulesets/{ruleset}") or {}).get("current_user_can_bypass") == "never"
        return firm_cache[ruleset]

    # Each required check needs at least one rule that this login may not skip, even when they live in separate rules.
    firm_checks = set().union(*(found for ruleset, found in checks.items() if firm(ruleset)))
    yield (firm_checks.issuperset(JOBS) and (not pulls or any(map(firm, pulls))),
           "This login cannot skip those rules", "This login may skip those rules, and so may an AI that uses it")


def _elsewhere(project, config):
    """Whether the CI file of a project lies in another one. In doubt it does not, so that the audit says so."""
    own = (project.get("path_with_namespace") or "").casefold()
    if not config.startswith(("https://", "http://")):
        place = config.partition("@")[2].partition(":")[0].strip("/")
        return bool(place and own) and place.casefold() != own
    address, home = urlsplit(config), urlsplit(project.get("web_url") or f"//{urlsplit(config).netloc}/{own}")
    path = posixpath.normpath("/" + unquote(address.path).strip("/")).casefold() + "/"  # the API writes a / in a name as %2F
    root = home.path.casefold().strip("/").removesuffix(own).strip("/")  # GitLab can live in a folder of its host
    inside = tuple(posixpath.join("/", root, place, "") for place in (
        own, f"api/v4/projects/{own}", f"api/v4/projects/{project.get('id')}"))
    return bool(own) and (address.hostname != home.hostname or not path.startswith(inside))


def gitlab(repo):
    """The same for GitLab. Who can press the button is not in here: in a Free project, every developer can."""
    project, branch = _project(repo, "glab", "projects/:id")  # glab fills in the project of the folder
    name = project["default_branch"]
    config = project.get("ci_config_path") or ""  # FILE, FILE@GROUP/PROJECT, FILE@GROUP/PROJECT:REF or an address
    yield (_elsewhere(project, config), "The CI file is outside this project",
           "The CI file is in this project, so a merge request can edit its own check")
    yield (project.get("only_allow_merge_if_pipeline_succeeds") is True, "A merge waits for a pipeline that succeeded",
           "`Pipelines must succeed` is off, so a merge does not wait for the button")
    yield (project.get("allow_merge_on_skipped_pipeline") is not True, "A skipped pipeline does not count as a success",
           "A skipped pipeline counts as a success")
    levels = (read(repo, "glab", f"projects/:id/protected_branches/{branch}") or {}).get("push_access_levels", [])
    yield (bool(levels) and all(level.get("access_level") == 0 for level in levels), f"Nobody pushes to {name} directly",
           f"Somebody may push to {name} directly, without a merge request")


def audit(repo, forge, as_json=False):
    found = [(bool(ok), good if ok else bad) for ok, good, bad in {"github": github, "gitlab": gitlab}[forge](repo)]
    missing = sum(not ok for ok, _ in found)
    if as_json:
        settings = [{"ok": ok, "text": text} for ok, text in found]
        print(json.dumps({"forge": forge, "missing": missing, "settings": settings}, indent=2))
    else:
        print("\n".join(f"{'ok     ' if ok else 'missing'}  {text}" for ok, text in found))
        print(f"\n{len(found) - missing} of {len(found)} settings are in place." + (f" The steps: {GUIDE}" if missing else ""))
    return int(missing > 0)
