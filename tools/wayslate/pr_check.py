"""List changes to rule files between two commits, so that a person can approve those lines before they merge.

The list of rule files comes from the base commit, never from the change under review. Git is the only input: nothing
here uses a model or the network, and nothing from the reviewed change is run.
"""
from contextlib import contextmanager
from functools import lru_cache
import json
import os
from pathlib import Path
import posixpath
import re
import subprocess
import sys
import tempfile
import tomllib
import unicodedata

from ._version import __version__
from .agent_guard import _fold
from .common import clean_git_env, companion_for, git_alternate_object_dir, git_root, kit_root, require_working_companion
from .hook_clients import MARKERS

_SETTINGS = list(dict.fromkeys(name for marker in MARKERS.values() for name in marker.get("settings", ()) if name != ".git"))
# What tells an AI what to do, and what runs these checks. A project adds to this list and cannot shorten it.
FILES = tuple(dict.fromkeys(("AI_BOOTSTRAP.md", "RULES.md", "AGENTS.md", "AGENTS.override.md", "CLAUDE.md", "CLAUDE.local.md",
                             "GEMINI.md", "CONTEXT.toml", "/deployment.json", "CODEOWNERS", ".cursorrules", ".windsurfrules",
                             ".gitlab-ci.yml", *(name for name in _SETTINGS if posixpath.splitext(name)[1]))))
FOLDERS = tuple(dict.fromkeys(("/rules", "/skills", ".agents", "/.gitlab",
                               *(f"/.github/{name}" for name in ("workflows", "actions", "instructions", "prompts", "agents", "skills")),
                               *(name for name in _SETTINGS if not posixpath.splitext(name)[1]))))
FORGES = ("github", "gitlab")
MAX_LINKS = 40  # on the way to one file, as in Linux. More than that is a circle
MAX_FILES, MAX_LINES, MAX_WIDTH = 100, 400, 500
GITLAB_PATHS = 50  # in one `rules:changes`
# Characters that show nothing and are not in Unicode's control and format categories.
_BLANK = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2028\u2029\u2800\u3164\ufe00-\ufe0f\uffa0"
                    "\U000e0100-\U000e01ef]")
_SPACES = re.compile("[ \t\u00a0\u2000-\u200a\u202f\u205f\u3000]{40,}")


def _git(repo, *args, missing=False, env=None):
    result = subprocess.run(["git", "--literal-pathspecs", "-c", "core.quotePath=false", "-C", str(repo), *args],
                            capture_output=True, env={**clean_git_env(), "GIT_NO_REPLACE_OBJECTS": "1", **(env or {})})
    if result.returncode:
        if missing:
            return None
        raise ValueError(f"Git could not run `{args[0]}`. Fetch both commits with their full history first")
    return result.stdout


def commit(repo, name):
    found = _git(repo, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{name}^{{commit}}", missing=True)
    if found is not None:
        return found.decode().strip()
    if _git(repo, "rev-parse", "--git-dir", missing=True) is None:
        raise ValueError(f"Not a Git repository: {repo}")
    if name == "origin/HEAD":
        raise ValueError("origin/HEAD is not set, so the default branch is unknown. Run `git remote set-head origin --auto`, "
                         "or name it: --base origin/main")
    raise ValueError(f"Commit not found here: {name}. Fetch it first")


# ---- Which files count ----

def _pattern(glob):
    """`*` stays inside a folder and `**` crosses them. A name with no slash matches at any depth, with all that it holds."""
    parts = re.split(r"(\*\*/|\*\*|\*|\?)", _fold(glob.strip("/")))
    body = "".join({"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(part, re.escape(part)) for part in parts)
    body = body.removesuffix("/.*")  # `docs/**` also covers a file or a link that takes the folder's place
    return re.compile(("" if "/" in glob.rstrip("/") else "(?:.*/)?") + body + "(?:/.*)?", re.S)


def project_globs(text):
    """The paths that a project's CONTEXT.toml adds. It raises ValueError when the table cannot be read."""
    table = tomllib.loads(text).get("pr_check", {})
    globs = table.get("protect", []) if isinstance(table, dict) and set(table) <= {"protect"} else None
    if not isinstance(globs, list) or len(globs) > 200 or not all(isinstance(g, str) and 0 < len(g) <= 256 for g in globs):
        raise ValueError("[pr_check] takes only `protect`, a list of paths")
    # Write them as Git does. A pattern that can never match would look like protection.
    globs = [re.sub(r"^(?:\./)+", "", glob.strip().replace("\\", "/")) for glob in globs]
    if any(glob.startswith("!") or not glob.strip("/") for glob in globs):
        raise ValueError("[pr_check] adds paths, and nothing takes one off the list")
    return globs


def _link_targets(repo, base, patterns, globs=()):
    """What a rule file reaches through links: that text is the rule. Every step on the way counts, whether a file, a folder,
    a submodule or one more link, because a change of any of them changes the rule. The same goes for a path in `globs` that
    leads through a link."""
    links, spelled = {}, {}  # path -> the object that holds its target, or None for a submodule. Folded path -> path
    for entry in _git(repo, "ls-tree", "-r", "-z", base).split(b"\0"):
        meta, _, raw = entry.partition(b"\t")
        if meta.startswith((b"120000 ", b"160000 ")):
            path = raw.decode("utf-8", "surrogateescape")
            links[path] = meta.split()[2].decode() if meta.startswith(b"12") else None
            spelled[_fold(path)] = path

    @lru_cache(maxsize=None)
    def target(path):
        return _git(repo, "cat-file", "blob", links[path]).decode("utf-8", "surrogateescape")

    def below(place):
        return re.compile(re.escape(_fold(place)) + "(?:/.*)?" if place else ".*", re.S)

    def walk(path, used=0):
        """Follow a path part by part, as a file system does. Return (step patterns, (end, hops) or None)."""
        done, left, steps, followed = [], path.split("/"), {}, used
        while left:
            part = left.pop(0)
            if part == ".." and done:
                steps["/".join(done)] = re.compile(re.escape(_fold("/".join(done))))  # what is there decides what is above it
                done.pop()
            elif part not in ("", "."):
                here = "/".join([*done, part])
                here = here if here in links else spelled.get(_fold(here), here)  # some file systems ignore letter case
                if here in links:
                    steps[here] = below(here)
                if part == ".." or here in links and (links[here] is None or target(here).startswith("/")):
                    return list(steps.values()), None  # it leaves the repository
                if here not in links:
                    done.append(part)
                    continue
                left, followed = target(here).split("/") + left, followed + 1
                if followed > MAX_LINKS:
                    return list(steps.values()), None  # it goes round in a circle
        return list(steps.values()), ("/".join(done), followed)

    @lru_cache(maxsize=None)
    def seg_re(segment):
        return re.compile("".join({"*": "[^/]*", "?": "[^/]"}.get(p, re.escape(p)) for p in re.split(r"(\*|\?)", segment)), re.S)

    def prefix_rests(glob, path):
        """Remaining suffix globs when `path` matches a strict directory prefix of `glob` (handles `*`, `?`, `**`)."""
        g_parts, p_parts = _fold(glob.strip("/")).split("/"), _fold(path).split("/")
        G, P = len(g_parts), len(p_parts)
        states, seen, rests = [(0, 0)], {(0, 0)}, []
        while states:
            gi, pi = states.pop()
            if pi == P:
                if gi < G:
                    rests.append("/".join(g_parts[gi:]))
                continue
            if gi >= G:
                continue
            nxt = ((gi + 1, pi), (gi, pi + 1)) if g_parts[gi] == "**" else (
                ((gi + 1, pi + 1),) if seg_re(g_parts[gi]).fullmatch(p_parts[pi]) else ())
            for state in nxt:
                if state not in seen:
                    seen.add(state)
                    states.append(state)
        return list(dict.fromkeys(rests))

    # `crossed` protects traversed links/submodules directly without seeding further walks (preserving the 40-hop cap).
    crossed, found = [], []
    active = [(p, 0) for p in patterns]  # (pattern, hops already spent reaching it)
    queue = [(glob, 0) for glob in globs if "/" in glob.rstrip("/")]
    seen_globs, best_hops = {}, {}  # folded glob / link path -> minimum hops already expanded with

    while True:
        progressed = False
        while queue:
            glob, used = queue.pop(0)
            gkey = _fold(glob.strip("/"))
            if used >= seen_globs.get(gkey, MAX_LINKS + 1):
                continue
            seen_globs[gkey] = used
            for path in sorted(links):
                rests = prefix_rests(glob, path)
                if not rests:
                    continue
                steps, landed = walk(path, used)
                crossed += steps
                if landed is None:
                    continue
                end, hops = landed
                for rest in rests:
                    new_glob = f"/{end}/{rest}" if end else f"/{rest}"
                    if _fold(new_glob.strip("/")) != gkey:
                        pat = _pattern(new_glob)
                        found.append(pat)
                        active.append((pat, hops))
                        queue.append((new_glob, hops))
                        progressed = True
        for path in sorted(links):
            folded = _fold(path)
            matching = [used for pat, used in active if pat.fullmatch(folded)]
            if not matching:
                continue
            used = min(matching)
            if used >= best_hops.get(path, MAX_LINKS + 1):
                continue
            best_hops[path] = used
            steps, landed = walk(path, used)
            crossed += steps
            if landed is not None:
                end, hops = landed
                pat = below(end)
                found.append(pat)
                active.append((pat, hops))
                progressed = True
        if not progressed:
            break
    return crossed + found


def _of_companion(repo):
    """The CONTEXT.toml of the companion folder that this computer has for a code repository, or None."""
    require_working_companion(repo)
    match = companion_for(repo)
    path = match[1] / "CONTEXT.toml" if match else None
    return path.read_bytes() if path and path.is_file() else None


def policy(repo, base):
    """Return (patterns, problem) for a base commit. A table with a mistake makes every file count, so it opens nothing.

    A companion folder only adds to the list, so the change under review still cannot shorten it.
    """
    extra, problem = [], ""
    for name, raw in (("CONTEXT.toml at the base", _git(repo, "show", f"{base}:CONTEXT.toml", missing=True)),
                      ("CONTEXT.toml of the companion folder", _of_companion(repo))):
        try:
            extra += project_globs(raw.decode("utf-8-sig")) if raw is not None else []
        except ValueError as error:  # also a TOML mistake or a text that is not UTF-8
            extra, problem = ["**"], f"Every file counts, because {name} has a mistake: {error}"
            break
    globs = (*FILES, *FOLDERS, *extra)
    patterns = [_pattern(glob) for glob in globs]
    return patterns + _link_targets(repo, base, patterns, globs), problem


# ---- What changed ----

def changed(repo, old, new, patterns):
    """Return (the rule files that differ, the number of all files that differ). A renamed file is one gone and one new."""
    fields = _git(repo, "diff-tree", "-r", "-z", "--no-renames", "--name-only", old, new).split(b"\0")[:-1]
    paths = [raw.decode("utf-8", "surrogateescape") for raw in fields]
    return {path for path in paths if any(p.fullmatch(_fold(path)) for p in patterns)}, len(paths)


def review(repo, base, head, patterns):
    """What `head` would change on `base`: ({commit where they parted: its rule files}, number of all changed files)."""
    starts = (_git(repo, "merge-base", "--all", base, head, missing=True) or b"").decode().split()
    if not starts:
        raise ValueError("These commits share no history here. Fetch them with their full history first")
    found, total = {}, 0
    for start in starts:
        files, count = changed(repo, start, head, patterns)
        found[start], total = files - set().union(*found.values()), max(total, count)
    return found, total


@contextmanager
def _expected(repo, before, reviewed):
    """Yield (a tree, the environment that can read it): what a clean merge of the reviewed commit gives.

    Two approved changes to one rule file meet in a version that neither review saw whole, and that is still right. On a
    conflict, or with a Git older than 2.38, it is the reviewed commit itself. New objects stay out of the repository.
    """
    objects = os.fsdecode(_git(repo, "rev-parse", "--git-path", "objects").rstrip(b"\r\n"))
    with tempfile.TemporaryDirectory(prefix="wayslate-") as folder:
        env = {"GIT_OBJECT_DIRECTORY": folder,
               "GIT_ALTERNATE_OBJECT_DIRECTORIES": git_alternate_object_dir(str((repo / objects).resolve()))}
        tree = _git(repo, "merge-tree", "--write-tree", "--no-messages", before, reviewed, missing=True, env=env)
        yield (tree.decode().split()[0], env) if tree else (reviewed, {})


def landed(repo, before, after, reviewed, patterns):
    """Rule files that are not on the branch as approved. It compares contents, so merge, squash and rebase agree."""
    paths = changed(repo, before, after, patterns)[0]
    if reviewed is None:
        return paths
    paths = paths.union(*review(repo, before, reviewed, patterns)[0].values())

    def state(tree, path, env=None):
        return _git(repo, "ls-tree", "-z", tree, "--", path, env=env).partition(b"\t")[0]

    with _expected(repo, before, reviewed) as (tree, env):
        return {path for path in paths if state(after, path) != state(tree, path, env)}


# ---- What a person reads ----

def visible(text):
    """Show what hides in a text by its number: control and format characters, blank ones, and long runs of spaces."""
    text = _SPACES.sub(lambda match: f"<{len(match[0])} spaces>", text)
    shown, before = [], "L"
    for char in text:
        kind = unicodedata.category(char)[0]
        style = char in "\ufe0e\ufe0f" and before in "SNP"  # it picks the style of the emoji before it
        shown.append(f"<U+{ord(char):04X}>" if _BLANK.match(char) and not style or char != "\t" and kind == "C" else char)
        before = kind
    return "".join(shown)


def _clip(line):
    more = len(line) - MAX_WIDTH
    return visible(line[:MAX_WIDTH]) + (f" <{more} more characters in this line>" if more > 0 else "")


def lines(repo, start, head, files):
    """The changed lines of these files only, safe to print in a log."""
    shown, text = [], []
    for path in sorted(files):
        entry = _git(repo, "ls-tree", "-z", head, "--", path).split()
        blob = _git(repo, "cat-file", "blob", entry[2].decode()) if entry[1:2] == [b"blob"] else b""
        if b"\0" in blob:
            shown.append(f"{visible(path)}: {len(blob)} bytes that are not text. Open the file itself")
        else:
            text.append(path)
    if text:
        # --text: an attribute in the change itself could mark a rule file as binary to hide its lines.
        diff = _git(repo, "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "--text", "-U0",
                    start, head, "--", *text).decode("utf-8", "surrogateescape")
        kept = [line for line in diff.split("\n")[:-1] if not line.startswith(("index ", "diff --git "))]
        shown += [_clip(line.removesuffix("\r")) for line in kept[:MAX_LINES + 1]]  # one more says that there are more
    return shown


def report(repo, title, problem, changes, head):
    """The text of a result. `changes` maps the commit to compare with to the files to show."""
    names = sorted(set().union(*changes.values()))
    body = [f"- {visible(name)}" for name in names[:MAX_FILES]]
    shown = [line for start, files in changes.items() for line in lines(repo, start, head, sorted(files)[:MAX_FILES])]
    if len(names) > MAX_FILES or len(shown) > MAX_LINES:
        shown = [*shown[:MAX_LINES], "", "There is more than fits here. Open the change itself"]
    return [title, *([problem] if problem else []), *([""] if body else []), *body, *([""] if shown else []), *shown]


def fenced(shown):
    """A code block that its own content cannot close."""
    fence = "`" * max(3, 1 + max((len(run) for line in shown for run in re.findall("`+", line)), default=0))
    return "\n".join([f"{fence}diff", *shown, fence, ""])


# ---- Example CI files ----

def workflow(forge, extra=()):
    """The example file of a forge, with this release and, for GitLab, the paths that show the button."""
    listed = [("" if "/" in name.rstrip("/") else "**/") + name.strip("/") for name in FILES]
    listed += [("" if "/" in name else "**/") + name.strip("/") + "/**/*" for name in FOLDERS]
    listed = list(dict.fromkeys(listed))
    own = len(listed)
    for glob in extra:
        # The forge gives these signs a meaning that they do not have here.
        place = ("" if "/" in glob.rstrip("/") else "**/") + re.sub(r"([\[\]{}])", r"\\\1", glob.strip("/"))
        folder = place.endswith("/**")
        listed += [place + "/*"] if folder else [place] if posixpath.splitext(place)[1] else [place, place + "/**/*"]
    listed = list(dict.fromkeys(listed))
    if forge == "gitlab" and len(listed) > GITLAB_PATHS:
        raise ValueError(f"GitLab takes at most {GITLAB_PATHS} paths, and this list has {len(listed)}: {own} of Wayslate and "
                         f"{len(listed) - own} for your [pr_check]. Name a whole folder once, as `docs/rules/**`, and not "
                         "each file in it")
    paths = "\n".join(f"  - {_yaml(path)}" for path in listed)
    text = (kit_root() / "templates" / "pr-check" / f"{forge}.yml").read_text(encoding="utf-8")
    return text.replace("{{VERSION}}", __version__).replace("{{PATHS}}", paths)


def _yaml(text):
    """A YAML string that holds exactly this text."""
    return '"' + "".join(f"\\{char}" if char in '"\\' else char if char.isprintable() else f"\\U{ord(char):08x}"
                         for char in text) + '"'


def run(args):
    try:
        repo = args.repo.expanduser().resolve()
        return _run(args, git_root(repo) or repo)  # from a subfolder, Git would list only what is in it
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


def _run(args, repo):
    if args.audit:
        from .forge_settings import audit
        return audit(repo, args.audit, args.json)
    if args.workflow:
        registry, companion = repo / "CONTEXT.toml", _of_companion(repo)
        extra = project_globs(registry.read_bytes().decode("utf-8-sig")) if registry.is_file() else []
        print(workflow(args.workflow, extra), end="")
        if only_here := [glob for glob in project_globs((companion or b"").decode("utf-8-sig")) if glob not in extra]:
            print("warning: the forge does not see the companion folder, so its [pr_check] does not count there: "
                  f"{', '.join(map(visible, only_here))}. Put that table into a CONTEXT.toml in this repository as well. With "
                  "only such a table, the repository stays connected to its companion", file=sys.stderr)
        return 0
    if args.reviewed and not args.merged:
        raise ValueError("--reviewed goes with --merged")
    base, head = commit(repo, args.base), commit(repo, args.head)
    patterns, problem = policy(repo, base)
    if args.merged:
        reviewed = commit(repo, args.reviewed) if args.reviewed else None
        files, total = landed(repo, base, head, reviewed, patterns), None
        changes = {reviewed or base: files}
        title = (f"{len(files)} rule file(s) on this branch differ from what was approved" if reviewed else
                 f"{len(files)} rule file(s) changed on this branch, and no approved commit was given")
    else:
        changes, total = review(repo, base, head, patterns)
        files = set().union(*changes.values())
        title = f"{len(files)} of {total} changed files are rule files. A person approves these lines"
    text = report(repo, title if files else "No rule file needs a person", problem, changes if files else {}, head)
    if args.json:
        print(json.dumps({"base": base, "head": head, "problem": problem, "files": [visible(path) for path in sorted(files)],
                          "changed_files": total}, indent=2, ensure_ascii=False))
    else:
        print("\n".join(text))
    if args.summary:
        with args.summary.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(f"### {text[0]}\n\n" + (fenced(text[1:]) if files else ""))
    return 1 if files else 0


def register(commands):
    parser = commands.add_parser(
        "pr-check", help="list the changed lines of rule files, for a person to approve before a merge",
        epilog="Commit first: it compares commits. Exits 0 when no rule file needs a person, 1 when one does, 2 on an error.")
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--base", default="origin/HEAD", help="commit that the change merges into. Its CONTEXT.toml adds paths")
    parser.add_argument("--head", default="HEAD", help="last commit of the change")
    parser.add_argument("--merged", action="store_true", help="after a merge: --base is the branch before it, --head after")
    parser.add_argument("--reviewed", metavar="SHA", help="with --merged, the commit that a person approved")
    parser.add_argument("--summary", type=Path, metavar="FILE", help="also append the result to this Markdown file")
    parser.add_argument("--json", action="store_true")
    forge = parser.add_mutually_exclusive_group()
    forge.add_argument("--workflow", choices=FORGES, help="print an example CI file for this forge and stop")
    forge.add_argument("--audit", choices=FORGES,
                       help="read the forge settings that this check needs, with gh or glab, and say which are missing")
    parser.set_defaults(run=run)
