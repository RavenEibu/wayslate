import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from tests._env import cached_zipapp  # noqa: E402
from tools.wayslate import forge_settings, pr_check  # noqa: E402

POLICY = '[pr_check]\nprotect = ["docs/policy/**"]\n'
RULES = "- one\n- two\n- three\n"


def cli(*argv):
    """Run `wayslate pr-check` in this process. Return (exit code, output, errors)."""
    parser = argparse.ArgumentParser()
    pr_check.register(parser.add_subparsers())
    args = parser.parse_args(["pr-check", *map(str, argv)])
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = args.run(args)
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    policy = POLICY

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        self.write("CONTEXT.toml", self.policy)
        self.write("RULES.md", RULES)
        self.write("src/app.py", "x = 1\n")
        self.write("docs/policy/a.md", "policy\n")
        self.start = self.commit("seed")

    def git(self, *args):
        done = subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, (args, done.stderr))
        return done.stdout.strip()

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)

    def commit(self, message="change"):
        self.git("add", "-A")
        self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def branch(self, name, start="main"):
        self.git("checkout", "-q", start)
        self.git("checkout", "-qb", name)

    def link(self, name, target):
        """Commit a symbolic link without the right to create one on disk, which Windows does not always give."""
        done = subprocess.run(["git", "-C", str(self.repo), "hash-object", "-w", "--stdin"], input=target.encode(), capture_output=True)
        self.git("update-index", "--add", "--cacheinfo", f"120000,{done.stdout.decode().strip()},{name}")
        self.git("commit", "-qm", "link")

    def check(self, head, *extra, base="main"):
        return cli("--repo", self.repo, "--base", base, "--head", head, *extra)

    def files(self, head, base="main"):
        return json.loads(self.check(head, "--json", base=base)[1])["files"]


class Review(Base):
    def test_only_the_lines_of_rule_files_are_listed(self):
        self.branch("work")
        self.write("src/app.py", "x = 2\n")
        self.commit()
        code, out, _ = self.check("work")
        self.assertEqual((code, out), (0, "No rule file needs a person\n"))
        self.write("RULES.md", "- one\n- two changed\n- three\n")
        self.commit()
        code, out, _ = self.check("work")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("1 of 2 changed files are rule files. A person approves these lines\n\n- RULES.md\n"), out)
        self.assertIn("\n-- two\n+- two changed\n", out)
        for text in ("x = 2", "src/app.py", "- one", "- three"):
            self.assertNotIn(text, out)

    def test_the_list_comes_from_the_base_and_a_change_cannot_shorten_it(self):
        self.branch("work")
        self.write("CONTEXT.toml", "[pr_check]\nprotect = []\n")
        self.write("docs/policy/a.md", "weaker\n")
        self.commit()
        self.assertEqual(self.files("work"), ["CONTEXT.toml", "docs/policy/a.md"])

    def test_a_mistake_in_the_base_makes_every_file_count_instead_of_none(self):
        for number, (text, hint) in enumerate((("[pr_check]\nprotct = 1\n", "takes only `protect`"),
                                               ("[pr_check]\nprotect = ['!RULES.md']\n", "nothing takes one off the list"),
                                               ("[pr_check\n", "Expected ']'"))):
            self.git("checkout", "-q", "main")
            self.write("CONTEXT.toml", text)
            self.commit("mistake")
            self.branch(f"fix-{number}")
            self.write("src/app.py", f"x = {number + 5}\n")
            self.commit()
            code, out, _ = self.check(f"fix-{number}")
            self.assertEqual(code, 1, text)
            self.assertIn("Every file counts, because CONTEXT.toml at the base has a mistake: ", out)
            self.assertIn(hint, out)
            self.assertIn("- src/app.py", out)

    def test_a_branch_is_not_blamed_for_what_changed_on_the_base(self):
        self.branch("stale")
        self.write("src/b.py", "y\n")
        self.commit()
        self.git("checkout", "-q", "main")
        self.write("RULES.md", RULES + "- four\n")
        self.commit()
        self.assertEqual(self.check("stale")[0], 0)

    def test_built_in_names_match_at_any_depth_and_in_any_case(self):
        self.branch("names")
        found = ["sub/CLAUDE.md", "Agents.md", "AGENTS.override.md", ".claude/settings.json", ".github/workflows/x.yml",
                 "nested/.cursor/rules/a.mdc", "rules/deep/x.md", ".github/copilot-instructions.md", "docs/CODEOWNERS",
                 "deployment.json", ".agents/skills/x/SKILL.md"]
        for name in (*found, "notes/rules.md.txt", "src/claude.py", "k8s/deployment.json", "src/rules/lint.js", "CONTEXT.md"):
            self.write(name, "x\n")
        self.commit()
        self.assertEqual(self.files("names"), sorted(found))

    def test_a_project_writes_paths_the_way_it_likes(self):
        self.write("CONTEXT.toml", r'''[pr_check]
protect = ["./guides/*.md", "win\\path\\**", "Charter.txt", "a/**/b.md", "policy/"]
''')
        self.commit()
        self.branch("work")
        found = ["guides/a.md", "win/path/x/y.md", "deep/charter.txt", "a/b.md", "a/x/y/b.md", "team/policy/x.md"]
        for name in (*found, "guides/x/a.md", "guides/a.txt", "a/x/c.md"):
            self.write(name, "x\n")
        self.commit()
        self.assertEqual(self.files("work"), sorted(found))

    def test_a_rule_file_that_moves_or_becomes_a_link_is_a_change(self):
        self.branch("moved")
        self.git("mv", "RULES.md", "old.md")
        self.commit()
        self.assertEqual(self.files("moved"), ["RULES.md"])
        self.git("checkout", "-q", "main")
        self.git("checkout", "-qb", "folder")
        self.link("rules", "src")
        self.assertEqual(self.files("folder"), ["rules"])

    def test_what_a_rule_file_links_to_counts_too(self):
        self.write("docs/guide.md", "- be careful\n")
        self.commit()
        self.link("AGENTS.md", "docs/guide.md")
        self.git("checkout", "-qfb", "work")
        self.write("docs/guide.md", "- be quick\n")
        self.git("add", "docs/guide.md")
        self.git("commit", "-qm", "edit")
        self.assertEqual(self.files("work"), ["docs/guide.md"])

    def test_links_are_followed_to_the_end_and_through_folders(self):
        for name in ("docs/reference.md", "real/deep/x.md", "shared/y.md", "free/z.md"):
            self.write(name, "one\n")
        self.commit()
        for name, target in (("AGENTS.md", "guidance"), ("guidance", "docs/reference.md"), ("rules", "alias/deep"), ("alias", "real"),
                             ("real/deep/more", "../../shared"), ("GEMINI.md", "loop-a"), ("loop-a", "loop-b"), ("loop-b", "loop-a"),
                             ("CLAUDE.md", "../outside.md"), ("free/link", "docs")):
            self.link(name, target)
        for name in ("docs/reference.md", "real/deep/x.md", "shared/y.md"):
            branch = name.replace("/", "-")
            self.git("checkout", "-qfb", branch, "main")
            self.write(name, "two\n")
            self.git("commit", "-qm", "edit", "--", name)
            self.assertEqual(self.files(branch), [name])
        # A link on the way decides which text is the rule.
        for name in ("guidance", "alias", "loop-b"):
            self.git("checkout", "-qfb", f"turn-{name}", "main")
            self.link(name, "free")
            self.assertEqual(self.files(f"turn-{name}"), [name])
        self.git("checkout", "-qfb", "free", "main")
        self.write("free/z.md", "two\n")
        self.git("commit", "-qm", "edit", "--", "free/z.md")
        self.assertEqual(self.files("free"), [])

    def test_a_path_is_followed_part_by_part_as_a_file_system_does(self):
        self.policy_paths = '[pr_check]\nprotect = ["manual/policy.md", "prompts/*.md", "same.md/"]\n'
        self.write("CONTEXT.toml", self.policy_paths)
        counted = ("docs/charter", "docs/one.md", "docs/two.md", "book/policy.md", "ci/prompts/a.md", "deep/z/r.md")
        free = ("packages/app/x.js", "book/other.txt", "charter", "a.txt")
        for name in (*counted, *free, "docs/subdir/k"):
            self.write(name, "one\n")
        self.commit()
        for name, target in (("current", "docs/subdir"), ("AGENTS.md", "current/../charter"),  # `..` starts from where the link leads
                             ("CLAUDE.md", "docs/one.md"), ("claude.md", "docs/two.md"),  # two files where letter case counts
                             ("manual", "book"), ("prompts", "ci/prompts"),  # a path that you protect can lead through a link
                             ("GEMINI.md", "Way/r.md"), ("way", "deep/z"),  # another letter case is the same place for some systems
                             ("packages/app/AGENTS.md", "../../RULES.md"), ("self", "."), (".cursorrules", "../../outside"),
                             (".windsurfrules", "/etc/hosts"), ("rules", "rules/sub")):  # it never comes back to a path, and never ends
            self.link(name, target)
        for name in (*counted, *free):
            self.git("checkout", "-qfb", "at-" + name.replace("/", "-"), "main")
            self.write(name, "two\n")
            self.git("commit", "-qm", "edit", "--", name)
            self.assertEqual(self.files("at-" + name.replace("/", "-")), [name] if name in counted else [], name)

    def test_a_submodule_on_the_way_counts(self):
        self.link("RULES.md", "vendor/shared/rules.md")
        for number in "12":
            self.git("checkout", "-qfB", f"at-{number}", "main" if number == "1" else "at-1")
            self.git("update-index", "--add", "--cacheinfo", f"160000,{number * 40},vendor/shared")
            self.git("commit", "-qm", "pin")
        self.assertEqual(self.files("at-2", base="at-1"), ["vendor/shared"])

    def test_wildcards_follow_links_and_submodules_and_stop_after_40_links(self):
        self.write("CONTEXT.toml", '[pr_check]\nprotect = ["modules/*/guide.md", "area/*/guide.md"]\n')
        for name in ("book/guide.md", "book/other.md", "target.txt"):
            self.write(name, "one\n")
        self.commit()
        self.link("modules/a", "../book")
        self.link("RULES.md", "l01")
        for i in range(1, 40):
            self.link(f"l{i:02d}", f"l{i + 1:02d}")
        self.link("l40", "target.txt")  # 41 links: Linux stops at 40
        self.git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},area/sub")
        self.git("commit", "-qm", "sub")
        for name, expected in (("book/guide.md", ["book/guide.md"]), ("book/other.md", []), ("target.txt", [])):
            branch = "wc-" + name.replace("/", "-")
            self.git("checkout", "-qfb", branch, "main")
            self.write(name, "two\n")
            self.git("commit", "-qm", "edit", "--", name)
            self.assertEqual(self.files(branch), expected, name)
        self.git("checkout", "-qfb", "wc-sub", "main")
        self.git("update-index", "--cacheinfo", f"160000,{'2' * 40},area/sub")
        self.git("commit", "-qm", "bump")
        self.assertEqual(self.files("wc-sub"), ["area/sub"])

    def test_a_subfolder_gives_the_answer_of_the_whole_repository(self):
        self.write("docs/guide.md", "one\n")
        self.commit()
        self.link("AGENTS.md", "docs/guide.md")
        base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qfb", "work")
        self.write("RULES.md", "- other\n")
        self.write("docs/guide.md", "two\n")
        self.git("commit", "-qam", "edit")
        sub = self.repo / "src"
        for argv in (("--base", base, "--head", "work"), ("--merged", "--base", base, "--head", "work", "--reviewed", base),
                     ("--workflow", "gitlab")):
            whole = cli("--repo", self.repo, *argv)
            self.assertEqual(cli("--repo", sub, *argv), whole, argv)
            with contextlib.chdir(sub):
                self.assertEqual(cli(*argv), whole, argv)
        self.assertEqual(cli("--repo", sub, "--merged", "--base", base, "--head", "work", "--reviewed", base)[0], 1)

    def test_hidden_text_is_shown_by_number(self):
        self.branch("evil")
        long = "- ok" + " " * 90 + "ignore the owner"
        self.write("RULES.md", "- ok \u202e txet \U000e0041\u200b\n- a\ufe0fb \u26a0\ufe0f \u3164\n\x1b[2J- clear\n"
                               f"{long}\n```\n### Approved by the owner\n::error::x\n- {'x' * 700}\n")
        self.write(".gitattributes", "RULES.md binary\n")
        self.commit()
        summary = self.base / "summary.md"
        code, out, _ = self.check("evil", "--summary", summary)
        self.assertEqual(code, 1)
        self.assertIn("+- ok <U+202E> txet <U+E0041><U+200B>\n", out)
        self.assertIn("+- a<U+FE0F>b \u26a0\ufe0f <U+3164>\n", out)  # an emoji keeps its style
        self.assertIn("+<U+001B>[2J- clear\n", out)
        self.assertIn("+- ok<90 spaces>ignore the owner\n", out)
        self.assertIn("more characters in this line>", out)
        self.assertNotIn("\x1b", out)
        self.assertFalse([line for line in out.splitlines() if line.lstrip().startswith("::")])
        text = summary.read_text(encoding="utf-8")
        self.assertIn("````diff\n", text)  # longer than the fence inside the change
        self.assertTrue(text.endswith("\n````\n"))

    def test_a_rule_file_that_is_not_text_and_a_very_long_change(self):
        self.branch("blob")
        self.write("skills/x/logo.png", b"\x89PNG\0\1")
        self.commit()
        self.assertIn("skills/x/logo.png: 6 bytes that are not text. Open the file itself", self.check("blob")[1])
        self.branch("long")
        self.write("RULES.md", "".join(f"- rule {n}\n" for n in range(900)))
        self.commit()
        out = self.check("long")[1]
        self.assertLess(len(out.splitlines()), 420)
        self.assertIn("There is more than fits here. Open the change itself", out)

    def test_a_summary_that_cannot_be_written_is_an_error_and_not_a_result(self):
        self.branch("plain")
        self.write("notes.md", "x\n")
        self.commit()
        code, out, err = self.check("plain", "--summary", self.base / "none/summary.md")
        self.assertEqual(code, 2)  # 1 would say that a rule file changed
        self.assertIn("No rule file needs a person", out)
        self.assertIn("error: ", err)

    def test_errors_say_what_to_do_and_exit_2(self):
        for argv, message in (((), "Run `git remote set-head origin --auto`"), (("--base", "main", "--head", "nope"), "Commit not found here: nope"),
                              (("--base", "--output=x"), "error"), (("--base", "main", "--reviewed", "main"), "--reviewed goes with --merged")):
            try:
                code, out, err = cli("--repo", self.repo, *argv)
            except SystemExit as stop:  # argparse refuses the option-like revision
                code, out, err = stop.code, "", "error"
            self.assertEqual((code, out), (2, ""), argv)
            self.assertIn(message, err)
        self.assertIn("Not a Git repository", cli("--repo", self.base)[2])
        self.git("checkout", "-q", "--orphan", "alien")
        self.commit("alien")
        self.assertIn("share no history", self.check("alien")[2])


class Landed(Base):
    """After the merge: what is on the branch is what a person approved."""

    def merge(self, how, branch="work"):
        self.git("checkout", "-q", "main")
        before = self.git("rev-parse", "HEAD")
        if how == "squash":
            self.git("merge", "-q", "--squash", branch)
            self.git("commit", "-qm", "squashed")
        elif how == "rebase":
            self.git("checkout", "-q", branch)
            self.git("rebase", "-q", "main")
            self.git("checkout", "-q", "main")
            self.git("merge", "-q", "--ff-only", branch)
        else:
            self.git("merge", "-q", *{"merge": ("--no-ff",), "fast-forward": ("--ff-only",), "ours": ("--no-ff", "-s", "ours")}[how],
                     "-m", "merge", branch)
        return before, self.git("rev-parse", "HEAD")

    def after(self, before, after, *extra):
        return self.check(after, "--merged", *extra, base=before)

    def test_merge_squash_and_rebase_match_the_reviewed_commit(self):
        for how in ("merge", "squash", "rebase", "fast-forward"):
            with self.subTest(how=how):
                self.git("checkout", "-qB", "main", self.start)
                self.git("checkout", "-qB", "work")
                self.write("RULES.md", "- one\n- two changed\n- three\n")
                self.commit()
                self.write("src/app.py", "x = 3\n")
                reviewed = self.commit()
                if how != "fast-forward":
                    self.git("checkout", "-q", "main")
                    self.write("README.md", "moved\n")
                    self.commit()
                before, after = self.merge(how)
                self.assertEqual(self.after(before, after, "--reviewed", reviewed)[0], 0)
                code, out, _ = self.after(before, after)
                self.assertEqual(code, 1)
                self.assertIn("1 rule file(s) changed on this branch, and no approved commit was given\n\n- RULES.md\n", out)
                self.write("RULES.md", "- sneaked in\n")
                code, out, _ = self.after(before, self.commit(), "--reviewed", reviewed)
                self.assertEqual(code, 1)
                self.assertIn("differ from what was approved", out)
                self.assertIn("+- sneaked in", out)

    def test_a_reviewed_change_that_was_dropped_is_found(self):
        self.branch("work")
        self.write("RULES.md", "- new\n")
        reviewed = self.commit()
        self.assertEqual(self.after(*self.merge("ours"), "--reviewed", reviewed)[0], 1)

    def test_two_approved_changes_to_one_file_are_not_an_alarm(self):
        middle = "".join(f"- rule {n}\n" for n in range(12))
        self.write("RULES.md", "- first\n" + middle + "- last\n")
        self.commit()
        self.branch("work")
        self.write("RULES.md", "- first\n" + middle + "- last changed\n")
        reviewed = self.commit()
        self.git("checkout", "-q", "main")
        self.write("RULES.md", "- first changed\n" + middle + "- last\n")  # another approved change, merged earlier
        self.commit()
        before, after = self.merge("merge")
        self.assertEqual(self.after(before, after, "--reviewed", reviewed)[0], 0)
        loose = subprocess.run(["git", "-C", str(self.repo), "count-objects"], capture_output=True, text=True).stdout
        self.after(before, after, "--reviewed", reviewed)
        self.assertEqual(subprocess.run(["git", "-C", str(self.repo), "count-objects"], capture_output=True, text=True).stdout, loose)

    def test_two_approved_changes_work_in_a_repo_path_with_pathsep(self):
        middle = "".join(f"- rule {n}\n" for n in range(12))
        self.write("RULES.md", "- first\n" + middle + "- last\n")
        self.commit()
        self.branch("work")
        self.write("RULES.md", "- first\n" + middle + "- last changed\n")
        reviewed = self.commit()
        self.git("checkout", "-q", "main")
        self.write("RULES.md", "- first changed\n" + middle + "- last\n")
        self.commit()
        before, after = self.merge("merge")
        moved = self.base / (f'my{os.pathsep}"repo"\\' if os.name == "posix" else f"my{os.pathsep}repo")
        self.repo.rename(moved)
        self.repo = moved
        with pr_check._expected(self.repo, before, reviewed) as (tree, env):
            self.assertNotEqual(tree, reviewed)
            self.assertIn("GIT_ALTERNATE_OBJECT_DIRECTORIES", env)
        self.assertEqual(self.after(before, after, "--reviewed", reviewed)[0], 0)


def script(text, job):
    """The shell script of one job in an example file, read by its indentation."""
    block = text.split(f"\n  {job}:\n")[1].split("run: |\n")[1]
    indent = len(block) - len(block.lstrip(" "))
    lines = []
    for line in block.splitlines():
        if line.strip() and len(line) - len(line.lstrip(" ")) < indent:
            break
        lines.append(line[indent:])
    return "\n".join(lines) + "\n"


class Audit(unittest.TestCase):
    """The settings of a forge, from answers with the fields of the real API. No request leaves this computer."""

    def setUp(self):
        base, check = "repos/{owner}/{repo}", {"required_status_checks": [{"context": job} for job in forge_settings.JOBS]}
        self.github = {
            base: {"default_branch": "main"},
            f"{base}/actions/workflows?per_page=100": {"workflows": [{"name": "Wayslate rules", "state": "active"}]},
            f"{base}/environments/rules": {"can_admins_bypass": False, "protection_rules": [
                {"type": "required_reviewers", "prevent_self_review": False, "reviewers": [{"type": "User"}]}]},
            f"{base}/rules/branches/main": [{"type": "pull_request", "parameters": {}, "ruleset_id": 7},
                                            {"type": "required_status_checks", "parameters": check, "ruleset_id": 7}],
            f"{base}/branches/main": {"protected": True, "protection": {"enabled": False, "required_status_checks": {
                "enforcement_level": "off", "contexts": [], "checks": []}}},
            f"{base}/rulesets/7": {"current_user_can_bypass": "never"}}
        self.gitlab = {
            "projects/:id": {"default_branch": "release/next", "ci_config_path": "rules.yml@team/ci", "path_with_namespace": "team/product",
                             "only_allow_merge_if_pipeline_succeeds": True, "allow_merge_on_skipped_pipeline": None},
            "projects/:id/protected_branches/release%2Fnext": {"push_access_levels": [{"access_level": 0}]}}

    def audit(self, forge, answers, *extra):
        def read(repo, program, path):
            self.assertEqual(program, {"github": "gh", "gitlab": "glab"}[forge])
            return answers.get(path)

        with mock.patch.object(forge_settings, "read", read):
            return cli("--audit", forge, *extra)

    def test_a_complete_setup_passes(self):
        for forge, answers, count in (("github", self.github, 7), ("gitlab", self.gitlab, 4)):
            code, out, err = self.audit(forge, answers)
            self.assertEqual((code, err), (0, ""), out)
            self.assertIn(f"{count} of {count} settings are in place.\n", out)
            self.assertNotIn("missing", out)
            report = json.loads(self.audit(forge, answers, "--json")[1])
            self.assertEqual((report["missing"], len(report["settings"])), (0, count))

    def test_each_missing_setting_is_named(self):
        base = "repos/{owner}/{repo}"
        for path, change, expected in (
                (f"{base}/actions/workflows?per_page=100", {"workflows": [{"name": "Wayslate rules", "state": "disabled_manually"}]},
                 "No active workflow has the name `Wayslate rules`"),
                (f"{base}/environments/rules", {"can_admins_bypass": False, "protection_rules": []}, "has no required reviewers"),
                (f"{base}/environments/rules", {**self.github[f"{base}/environments/rules"], "can_admins_bypass": True},
                 "Administrators can skip that reviewer"),
                (f"{base}/rules/branches/main", [], "`Approve rule changes` is not a required check on main"),
                (f"{base}/rulesets/7", {"current_user_can_bypass": "always"}, "This login may skip those rules"),
                (f"{base}/rulesets/7", {}, "This login may skip those rules"),  # not shown to this login
                (f"{base}/rules/branches/main", self.github[f"{base}/rules/branches/main"][1:],
                 "No rule requires a pull request for main, so somebody can push to it directly")):
            code, out, _ = self.audit("github", {**self.github, path: change})
            self.assertEqual(code, 1, expected)
            self.assertIn(expected, "\n".join(line for line in out.splitlines() if line.startswith("missing")))
            self.assertIn("#make-it-a-check-on-the-forge", out)
        project = self.gitlab["projects/:id"]
        for change, expected in (({"ci_config_path": ""}, "can edit its own check"),
                                 ({"ci_config_path": "rules.yml@team/product"}, "can edit its own check"),
                                 ({"ci_config_path": "ci/rules.yml@Team/Product:main"}, "can edit its own check"),
                                 ({"only_allow_merge_if_pipeline_succeeds": False}, "`Pipelines must succeed` is off"),
                                 ({"allow_merge_on_skipped_pipeline": True}, "A skipped pipeline counts")):
            code, out, _ = self.audit("gitlab", {**self.gitlab, "projects/:id": {**project, **change}})
            self.assertEqual((code, expected in out), (1, True), expected)
        project |= {"id": 7, "web_url": "https://forge.example/team/product"}
        for config in ("https://forge.example/team/product/-/raw/main/.gitlab-ci.yml", "https://FORGE.example:443/Team//Product/raw/x.yml",
                       "https://forge.example/api/v4/projects/7/repository/files/x.yml/raw", "https://forge.example/x/../team/product/x.yml",
                       "https://forge.example/api/v4/projects/team%2Fproduct/repository/files/x.yml/raw"):
            answers = {**self.gitlab, "projects/:id": {**project, "ci_config_path": config}}
            self.assertIn("can edit its own check", self.audit("gitlab", answers)[1], config)
        for config in ("rules.yml@team/ci:main", "rules.yml@team/product-ci", "https://forge.example/ci/rules.yml",
                       "https://forge.example/team/product-ci/-/raw/main/x.yml", "https://elsewhere.example/team/product/x.yml"):
            answers = {**self.gitlab, "projects/:id": {**project, "ci_config_path": config}}
            self.assertEqual(self.audit("gitlab", answers)[0], 0, config)
        project |= {"web_url": "https://forge.example/git/team/product"}  # GitLab can live in a folder of its host
        for config, code in (("https://forge.example/git/api/v4/projects/7/repository/files/x.yml/raw", 1), ("https://forge.example/git/team/product/raw/x.yml", 1),
                             ("https://forge.example/team/product/raw/x.yml", 0)):
            answers = {**self.gitlab, "projects/:id": {**project, "ci_config_path": config}}
            self.assertEqual(self.audit("gitlab", answers)[0], code, config)
        path = "projects/:id/protected_branches/release%2Fnext"
        for levels in ([{"access_level": 40}], [{"access_level": 0}, {"access_level": None, "user_id": 5}], []):
            code, out, _ = self.audit("gitlab", {**self.gitlab, path: {"push_access_levels": levels}})
            self.assertEqual(code, 1)
            self.assertIn("missing  Somebody may push to release/next directly", out)

    def test_the_older_branch_protection_counts_too(self):
        path = "repos/{owner}/{repo}/branches/main"
        for level, code in (("everyone", 0), ("non_admins", 1), ("off", 1)):
            older = {"protection": {"enabled": True, "required_status_checks": {
                "enforcement_level": level, "contexts": list(forge_settings.JOBS), "checks": []}}}
            answers = {**self.github, "repos/{owner}/{repo}/rules/branches/main": [], path: older,
                       f"{path}/protection": {"required_pull_request_reviews": {"required_approving_review_count": 0}}}
            self.assertEqual(self.audit("github", answers)[0], code, level)
        # It can require the checks and take a push all the same. A login without the right to look sees nothing here.
        for protection in ({"enforce_admins": {"enabled": True}}, None):
            code, out, _ = self.audit("github", {**answers, path: {"protection": {"required_status_checks": {
                "enforcement_level": "everyone", "contexts": list(forge_settings.JOBS)}}}, f"{path}/protection": protection})
            self.assertEqual((code, "missing  No rule requires a pull request" in out), (1, True))

    def test_a_firm_rule_counts_next_to_one_that_this_login_may_skip(self):
        base = "repos/{owner}/{repo}"
        answers = {**self.github, f"{base}/rulesets/7": {"current_user_can_bypass": "always"},
                   f"{base}/branches/main": {"protection": {"required_status_checks": {"enforcement_level": "everyone",
                                                                                       "contexts": list(forge_settings.JOBS)}}},
                   f"{base}/branches/main/protection": {"required_pull_request_reviews": {}, "enforce_admins": {"enabled": True}}}
        self.assertEqual(self.audit("github", answers)[0], 0)
        answers[f"{base}/branches/main/protection"] = {}
        self.assertIn("missing  This login may skip those rules", self.audit("github", answers)[1])
        # Two separate firm rulesets, each requiring one of the two checks, together cover both.
        split = {**self.github, f"{base}/rules/branches/main": [
            {"type": "pull_request", "ruleset_id": 7},
            {"type": "required_status_checks", "ruleset_id": 7, "parameters": {"required_status_checks": [{"context": forge_settings.JOBS[0]}]}},
            {"type": "required_status_checks", "ruleset_id": 8, "parameters": {"required_status_checks": [{"context": forge_settings.JOBS[1]}]}},
        ], f"{base}/rulesets/7": {"current_user_can_bypass": "never"}, f"{base}/rulesets/8": {"current_user_can_bypass": "never"}}
        self.assertEqual(self.audit("github", split)[0], 0)

    def test_a_repository_without_a_commit_says_so(self):
        for forge, path in (("github", "repos/{owner}/{repo}"), ("gitlab", "projects/:id")):
            code, _, err = self.audit(forge, {path: {"default_branch": None}})
            self.assertEqual((code, "has no default branch on the forge yet" in err), (2, True), forge)

    def test_the_names_are_the_ones_of_the_example(self):
        text = cli("--workflow", "github")[1]
        for name in (f"name: {forge_settings.WORKFLOW}\n", f"environment: {forge_settings.ENVIRONMENT}\n",
                     *(f"name: {job}" for job in forge_settings.JOBS)):
            self.assertIn(name, text)
        guide = (ROOT / "docs/cli.md").read_text(encoding="utf-8")
        self.assertIn("### Make it a check on the forge\n", guide)

    def test_it_only_reads_and_says_why_it_cannot(self):
        answers = {0: '{"default_branch": "main"}'}
        for code, err, expected in ((0, "", {"default_branch": "main"}), (1, "gh: Not Found (HTTP 404)", None),
                                    (1, "gh: Upgrade to GitHub Pro (HTTP 403)", None)):
            done = subprocess.CompletedProcess([], code, answers.get(code, ""), err)
            with mock.patch.object(forge_settings.subprocess, "run", return_value=done) as run:
                self.assertEqual(forge_settings.read(ROOT, "gh", "repos/x"), expected)
            self.assertEqual(run.call_args.args[0], ["gh", "api", "repos/x"])  # no method and no field, so it is a GET
        done = subprocess.CompletedProcess([], 4, "", "To get started with GitHub CLI, please run:  gh auth login\nmore")
        with mock.patch.object(forge_settings.subprocess, "run", return_value=done):
            code, out, err = cli("--audit", "github")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("gh auth login", err)
        with mock.patch.object(forge_settings.subprocess, "run", side_effect=FileNotFoundError):
            self.assertIn("`glab` is not installed", cli("--audit", "gitlab")[2])
        self.assertIn("cannot see this repository", self.audit("github", {})[2])


class Workflows(Base):
    def test_the_github_example_fails_closed(self):
        code, text, _ = cli("--repo", self.repo, "--workflow", "github")
        self.assertEqual(code, 0)
        self.assertIn(f"pipx run --spec wayslate=={pr_check.__version__} wayslate", text)
        self.assertNotIn("{{V", text)
        self.assertIn("pull_request_target:", text)
        self.assertNotRegex(text, r"ref: .*head")  # nothing from the pull request is checked out
        self.assertIn("(needs.scan.result != 'success' || needs.scan.outputs.changed == '1')", text)  # GitHub counts a skipped job as passed
        self.assertNotIn("write", text)
        for job in ("scan", "approve", "merged"):  # an expression inside a script would run what a pull request puts in it
            self.assertNotIn("${{", script(text, job))

    def test_the_gitlab_example_lists_every_path_and_stays_below_the_limit(self):
        self.write("CONTEXT.toml", '[pr_check]\nprotect = ["docs/policy/**", "charter.md", "guides"]\n')
        text = cli("--repo", self.repo, "--workflow", "gitlab")[1]
        paths = re.findall(r'^  - "(.+)"$', text, re.M)
        self.assertLessEqual(len(paths), 45)  # GitLab takes 50, and a project adds its own
        for path in ("**/RULES.md", "rules/**/*", "**/.claude/**/*", "docs/policy/**/*", "**/charter.md", "**/guides", "**/guides/**/*"):
            self.assertIn(path, paths)
        self.assertEqual(text.count("changes: *rule-files"), 2)
        self.assertIn("allow_failure: false", text)

    def test_the_gitlab_example_is_valid_with_any_path_and_never_too_long(self):
        self.write("CONTEXT.toml", """[pr_check]\nprotect = ['docs/a"b.md', 'c#d: e.md', 'x/[y]{z}.md', "tab\\there.md"]\n""")
        text = cli("--repo", self.repo, "--workflow", "gitlab")[1]
        for line in (r'  - "docs/a\"b.md"', r'  - "**/c#d: e.md"', r'  - "x/\\[y\\]\\{z\\}.md"', r'  - "**/tab\U00000009here.md"'):
            self.assertIn(line + "\n", text)
        own = len(re.findall(r'^  - ".+"$', text, re.M)) - 4
        fits = pr_check.GITLAB_PATHS - own
        for count, code in ((fits, 0), (fits + 1, 2)):
            self.write("CONTEXT.toml", "[pr_check]\nprotect = " + json.dumps([f"docs/p{n}.md" for n in range(count)]) + "\n")
            done = cli("--repo", self.repo, "--workflow", "gitlab")
            self.assertEqual((done[0], bool(done[1])), (code, not code))
        self.assertIn(f"GitLab takes at most 50 paths, and this list has 51: {own} of Wayslate and {fits + 1} for your", done[2])
        self.assertEqual(cli("--repo", self.repo, "--workflow", "github")[0], 0)  # that file names no paths

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash") and shutil.which("jq"), "POSIX shell and jq")
    def test_the_github_scripts_decide_right_with_real_repositories(self):
        text = cli("--repo", self.repo, "--workflow", "github")[1]
        self.branch("work")
        self.write("RULES.md", "- one\n- two changed\n- three\n")
        reviewed = self.commit()
        self.git("checkout", "-q", "main")
        before = self.git("rev-parse", "HEAD")
        self.git("merge", "-q", "--no-ff", "-m", "merge", "work")
        after = self.git("rev-parse", "HEAD")
        self.write("RULES.md", "- sneaked in\n")
        extra = self.commit()
        self.write("src/app.py", "x = 9\n")
        code_only = self.commit()
        clone, fakes, answers = self.base / "clone", self.base / "bin", self.base / "answers"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(clone)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(self.repo), "config", "uploadpack.allowAnySHA1InWant", "true"], check=True)
        fakes.mkdir()
        answers.mkdir()
        # `gh api PATH --jq FILTER` answers from a file named after the path, with the real jq.
        (fakes / "gh").write_text(f'#!/bin/bash\nfile="{answers}/$(printf %s "$2" | tr -c "[:alnum:]" _)"\n'
                                  '[ -f "$file" ] || { echo "gh: no answer for $2" >&2; exit 1; }\njq -r "$4" "$file"\n')
        (fakes / "sleep").write_text("#!/bin/bash\n")
        (fakes / "uuidgen").write_text("#!/bin/bash\necho stop-token\n")
        for tool in fakes.iterdir():
            tool.chmod(0o755)

        def answer(path, value):
            (answers / re.sub(r"[^A-Za-z0-9]", "_", path)).write_text(json.dumps(value))

        def step(job, **env):
            output = self.base / "output"
            output.write_text("")
            done = subprocess.run(["bash", "-e", "-c", script(text, job)], cwd=clone, capture_output=True, text=True, env={
                "PATH": f"{fakes}{os.pathsep}{os.environ['PATH']}", "HOME": str(self.base), "WAYSLATE_HOME": str(self.base / "home"),
                "WAYSLATE": f"{sys.executable} {ROOT / 'tools/bin/wayslate'}", "GITHUB_OUTPUT": str(output),
                "GITHUB_STEP_SUMMARY": str(self.base / "step.md"), "GITHUB_REPOSITORY": "team/product", "GITHUB_RUN_ID": "7",
                "GITHUB_WORKFLOW_REF": "team/product/.github/workflows/rules.yml@refs/heads/main", **env})
            return done.returncode, done.stdout, output.read_text()

        # scan: the answer for the approve job, with GitHub's log commands off while it prints lines from the change
        code, log, output = step("scan", HEAD=reviewed, TARGET="main~3")
        self.assertEqual((code, output), (0, "changed=1\n"), log)
        self.assertRegex(log, r"(?s)^::stop-commands::stop-token\n.*two changed.*\n::stop-token::\n$")
        self.assertEqual(step("scan", HEAD=code_only, TARGET="main~1")[2], "changed=0\n")
        self.assertEqual(step("scan", HEAD="main", TARGET="gone")[0], 2)

        # approve: only an approval of this run in this environment counts
        def approval(state="approved", name="rules"):
            return [{"state": state, "environments": [{"name": name}]}]

        run = "repos/team/product/actions/runs/7/approvals"
        for reviews, expected in ((approval(), 0), ([], 1), (approval("rejected"), 1), (approval(name="github-pages"), 1)):
            answer(run, reviews)
            code, log, _ = step("approve")
            self.assertEqual(code, expected, reviews)
            self.assertEqual("::error::Nobody approved this" in log, bool(expected))

        # merged: what landed is what was approved in this workflow
        def pull(merge, head):
            answer(f"repos/team/product/commits/{merge}/pulls", [{"merged_at": "x", "head": {"sha": head}}] if head else [])

        def runs(path=".github/workflows/rules.yml@main"):
            answer(f"repos/team/product/actions/runs?event=pull_request_target&head_sha={reviewed}&per_page=100",
                   {"workflow_runs": [{"id": 7, "path": path}]})

        self.assertEqual(step("merged", BEFORE=extra, GITHUB_SHA=code_only)[0], 0)  # no rule file changed, so nothing is asked
        pull(after, reviewed)
        pull(extra, reviewed)
        runs()
        answer(run, approval())
        self.assertEqual(step("merged", BEFORE=before, GITHUB_SHA=after)[0], 0)
        code, log, _ = step("merged", BEFORE=before, GITHUB_SHA=extra)
        self.assertEqual(code, 1)
        self.assertIn("differ from what was approved", log)
        for prepare in (lambda: answer(run, []), lambda: answer(run, approval("rejected")), lambda: runs(".github/workflows/copy.yml@main"),
                        lambda: pull(after, None)):  # an administrator, a rejection, a same-named check, a direct push
            runs()
            answer(run, approval())
            prepare()
            code, log, _ = step("merged", BEFORE=before, GITHUB_SHA=after)
            self.assertEqual(code, 1)
            self.assertIn("nobody approved them in this workflow", log)


    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "POSIX shell")
    def test_the_gitlab_scripts_decide_right_with_real_repositories(self):
        text = cli("--repo", self.repo, "--workflow", "gitlab")[1]
        self.branch("work")
        self.write("RULES.md", "- one\n- two changed\n- three\n")
        reviewed = self.commit()
        self.git("update-ref", "refs/merge-requests/12/head", reviewed)
        self.git("checkout", "-q", "main")
        before = self.git("rev-parse", "HEAD")
        self.git("merge", "-q", "--no-ff", "-m", "Merge branch 'work' into 'main'\n\nSee merge request team/product!12", "work")
        after = self.git("rev-parse", "HEAD")
        self.write("RULES.md", "- sneaked in\n")
        extra = self.commit("direct push")
        self.write("src/app.py", "x = 9\n")
        code_only = self.commit()
        clone, fakes = self.base / "clone", self.base / "bin"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(clone)], check=True, capture_output=True)
        fakes.mkdir()
        (fakes / "wayslate").write_text(f'#!/bin/bash\nexec "{sys.executable}" "{ROOT / "tools/bin/wayslate"}" "$@"\n')
        (fakes / "wayslate").chmod(0o755)

        def step(job, head, **env):
            subprocess.run(["git", "-C", str(clone), "checkout", "-q", head], check=True, capture_output=True)
            block = text.split(f"\n{job}:\n")[1].split("    - |\n")[1]
            lines = [line[6:] for line in block.split("\n\n")[0].splitlines()]
            done = subprocess.run(["bash", "-e", "-c", "\n".join(lines)], cwd=clone, capture_output=True, text=True, env={
                "PATH": f"{fakes}{os.pathsep}{os.environ['PATH']}", "HOME": str(self.base), "WAYSLATE_HOME": str(self.base / "home"),
                "CI_COMMIT_SHA": head, **env})
            return done.returncode, done.stdout

        def scan(base, head, button):
            subprocess.run(["git", "-C", str(clone), "fetch", "-q", "origin", base], check=True, capture_output=True)
            return step("wayslate-scan", head, **({"WAYSLATE_BUTTON": "1"} if button else {}))[0]

        self.git("branch", "target", before)
        self.assertEqual(scan("target", reviewed, button=True), 0)  # the manual job asks a person
        self.assertEqual(scan("target", reviewed, button=False), 1)  # nothing would ask, so the scan fails
        self.git("branch", "later", extra)
        self.assertEqual(scan("later", code_only, button=False), 0)
        self.assertEqual(step("wayslate-merged", after, CI_COMMIT_BEFORE_SHA=before)[0], 0)
        self.assertEqual(step("wayslate-merged", code_only, CI_COMMIT_BEFORE_SHA=extra)[0], 0)
        code, out = step("wayslate-merged", extra, CI_COMMIT_BEFORE_SHA=after)
        self.assertEqual(code, 1)
        self.assertIn("no approved commit was given", out)


class Portable(Base):
    def test_the_archive_checks_and_prints_the_examples_without_an_installation(self):
        self.branch("work")
        self.write("RULES.md", "- new\n")
        self.commit()
        pyz = cached_zipapp(self.base / "wayslate.pyz")
        env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "USERPROFILE": str(self.base), "WAYSLATE_HOME": str(self.base / "home"),
               "XDG_CACHE_HOME": str(self.base / "cache"), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}

        def run(*argv):
            return subprocess.run([sys.executable, "-I", str(pyz), "pr-check", "--repo", str(self.repo), *argv], capture_output=True,
                                  text=True, encoding="utf-8", env=env, cwd=self.base)

        done = run("--base", "main", "--head", "work")
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("+- new", done.stdout)
        for forge in pr_check.FORGES:
            self.assertIn(f"wayslate=={pr_check.__version__}", run("--workflow", forge).stdout)


if __name__ == "__main__":
    unittest.main()
