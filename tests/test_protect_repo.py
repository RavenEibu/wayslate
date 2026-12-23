import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402
from tools.wayslate import receipts  # noqa: E402
from tools.wayslate.agent_guard import Repo, decide  # noqa: E402


def git(path, *args):
    subprocess.run(["git", "-C", str(path), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args],
                   check=True, capture_output=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.product, self.state, self.scratch = self.base / "product", self.base / "state", self.base / "scratch"
        for path in (self.product, self.state, self.scratch):
            path.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.product)], check=True)
        (self.product / "a.txt").write_text("a\n", encoding="utf-8")
        git(self.product, "remote", "add", "origin", "https://forge.example/team/product.git")
        git(self.product, "add", ".")
        git(self.product, "commit", "-qm", "seed")
        self.clone = self.base / "clone"
        subprocess.run(["git", "clone", "-q", str(self.product), str(self.clone)], check=True, capture_output=True)

    def mint(self, operation, files=(), command=None, ttl=120):
        refs = receipts.command_scope(command) if command else b"destination\0updates"
        request = receipts.intent(self.product, operation, list(files), refs)
        receipts.receipt(self.state, request).write_text(
            json.dumps({"request": request, "expires": time.time() + ttl}), encoding="utf-8")
        return request

    def call(self, tool, required=receipts.OPERATIONS, repos=None, **tool_input):
        event = {"tool_name": tool, "tool_input": tool_input, "cwd": str(self.scratch)}
        repos = [Repo(self.product)] if repos is None else repos
        return decide(event, self.scratch, self.state, (), None, repos, required)

    def shell(self, command, **options):
        return self.call("Bash", command=command, **options)


class Files(Base):
    def test_edit_tools_need_an_exact_receipt_which_is_spent(self):
        target = str(self.product / "a.txt")
        self.assertIn("edit receipt", self.call("Write", file_path=target))
        self.mint("edit", ["a.txt"])
        self.assertIsNone(self.call("Write", file_path=target))
        self.assertIn("edit receipt", self.call("Write", file_path=target))  # single use

    def test_a_receipt_for_another_file_or_an_expired_one_does_not_help(self):
        self.mint("edit", ["a.txt"])
        self.assertIn("edit receipt", self.call("Write", file_path=str(self.product / "b.txt")))
        self.state.joinpath(*[]).mkdir(exist_ok=True)
        for old in self.state.glob("*.json"):
            old.unlink()
        self.mint("edit", ["a.txt"], ttl=-5)
        self.assertIn("edit receipt", self.call("Write", file_path=str(self.product / "a.txt")))

    def test_scratch_other_clones_and_reads_are_not_blocked(self):
        for path in (self.scratch / "x.txt", self.clone / "a.txt", self.base / "elsewhere.txt"):
            self.assertIsNone(self.call("Write", file_path=str(path)), path)
        self.assertIsNone(self.call("Read", file_path=str(self.product / "a.txt")))
        self.assertIsNone(self.call("Grep", path=str(self.product), pattern="a"))

    def test_operations_a_person_does_not_require_are_left_alone(self):
        self.assertIsNone(self.call("Write", required=("commit", "push"), file_path=str(self.product / "a.txt")))


class Shell(Base):
    def test_writes_by_shell_need_a_receipt(self):
        for command in (f"echo x > {self.product}/a.txt", f"cp {self.scratch}/s {self.product}/b.txt",
                        f"sed -i s/a/b/ {self.product}/a.txt", f"cd {self.product} && touch c.txt",
                        f"rm {self.product}/a.txt", f"curl -o {self.product}/dl https://example.invalid/x",
                        f"dd if=/dev/zero of={self.product}/blob count=1", f"cp -t {self.product} {self.scratch}/s",
                        f"mv {self.product}/a.txt {self.scratch}/", f"find {self.product} -name '*.txt' -delete",
                        f"tee {self.product}/log < /dev/null"):
            self.assertIn("Protected repository", self.shell(command) or "", command)

    def test_reads_and_other_places_pass(self):
        for command in (f"cat {self.product}/a.txt", f"ls -la {self.product}", f"grep -r a {self.product}",
                        f"git -C {self.product} status", f"git -C {self.product} log --oneline",
                        f"git -C {self.product} diff", f"sed s/a/b/ {self.product}/a.txt",
                        f"cat {self.product}/a.txt > {self.scratch}/copy.txt",
                        f"cp {self.product}/a.txt {self.scratch}/copy.txt",
                        f"echo x > {self.clone}/a.txt", f"cd {self.clone} && git commit -am x",
                        f"echo hi > /dev/null", f"curl -o {self.scratch}/dl https://example.invalid/x",
                        f"python3 {self.product}/tool.py", "ls"):
            self.assertIsNone(self.shell(command), command)

    def test_commit_and_push_need_their_receipts_and_hooks_spend_them(self):
        commit = f"git -C {self.product} commit -m 'feat: x'"
        self.assertIn("commit receipt", self.shell(commit))
        self.assertIn("push receipt", self.shell(f"cd {self.product} && git push origin main"))
        self.mint("commit")
        self.mint("push")
        self.assertIsNone(self.shell(commit))
        self.assertIsNone(self.shell(commit))  # checking never spends it: the Git hook does
        self.assertIsNone(self.shell(f"cd {self.product} && git push origin main"))

    def test_history_and_working_tree_changing_git_is_refused_even_with_receipts(self):
        for sub in ("reset --hard", "checkout -b topic", "rebase main", "merge other", "clean -fd", "stash"):
            self.mint("commit")
            self.assertIn("refused to agents", self.shell(f"git -C {self.product} {sub}"), sub)

    def test_merge_requests_need_a_receipt_for_the_exact_command(self):
        words = ["gh", "pr", "create", "--title", "x"]
        command = f"cd {self.product} && gh pr create --title x"
        self.assertIn("merge-request receipt", self.shell(command))
        self.assertIsNone(self.shell(f"cd {self.product} && gh pr view 3"))
        self.mint("merge-request", command=["gh", "pr", "create", "--title", "other"])
        self.assertIn("merge-request receipt", self.shell(command))
        self.mint("merge-request", command=words[0:1] + words[1:])
        self.assertIsNone(self.shell(command))
        self.assertIn("merge-request receipt", self.shell(command))  # spent
        self.assertIn("merge-request receipt", self.shell(f"glab mr merge 5 -R team/product"))
        self.assertIsNone(self.shell(f"cd {self.clone} && gh pr create --title x"))  # a clone elsewhere
        self.assertIsNone(self.shell("gh pr create --repo someone/else --title x"))

    def test_other_machines_are_not_this_repository(self):
        self.assertIsNone(self.shell(f"ssh host 'cd {self.product} && git commit -am x && touch {self.product}/z'"))
        self.assertIsNone(self.shell(f"scp host:{self.product}/a.txt {self.scratch}/a.txt"))
        self.assertIsNone(self.shell(f"rsync -a host:{self.product}/ {self.scratch}/mirror/"))

    def test_a_repository_that_cannot_be_checked_stays_closed(self):
        broken = self.product / ".git"
        broken.rename(self.base / "moved-git")
        self.assertIn("Protected repository", self.shell(f"cat {self.product}/a.txt > {self.product}/b") or "")
        self.assertIn("Protected repository", self.shell(f"git -C {self.product} commit -m x") or "")
        self.assertIsNone(self.shell(f"cat {self.product}/../scratch/none"))  # reads are never held hostage
        self.assertIn("Protected repository", self.call("Write", file_path=str(self.product / "a.txt")) or "")

    def test_a_repository_whose_remote_changed_is_closed(self):
        guarded = [Repo(self.product, remote="team/other")]
        self.assertIn("identity changed", self.call("Write", repos=guarded, file_path=str(self.product / "a.txt")))
        guarded = [Repo(self.product, remote="team/product")]
        self.assertIn("edit receipt", self.call("Write", repos=guarded, file_path=str(self.product / "a.txt")))

    def test_no_repositories_means_no_change(self):
        self.assertIsNone(self.shell(f"rm {self.product}/a.txt", repos=[]))


class Broker(Base):
    def test_merge_request_receipts_are_consumed_by_the_exact_command(self):
        from argparse import Namespace
        from tools.wayslate import write_gate
        self.mint("merge-request", command=["gh", "pr", "create", "--title", "x y"])
        args = Namespace(action="consume", root=self.product, state=self.state, operation="merge-request",
                         files=[], destination=None, updates=None, command="gh pr create --title 'x y'")
        self.assertEqual(write_gate.run(args), 0)
        with self.assertRaises(FileNotFoundError):
            write_gate.run(args)
        args.command = None
        with self.assertRaises(ValueError):
            write_gate.run(args)


class Portable(Base):
    def test_the_archive_enforces_receipts_without_an_installation(self):
        pyz = build_zipapp.build_zipapp(self.base / "wayslate.pyz")
        env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "USERPROFILE": str(self.base), "XDG_CACHE_HOME": str(self.base / "cache"),
               "WAYSLATE_HOME": str(self.base / "home"), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}

        def guard(path):
            payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(path)}})
            return subprocess.run([sys.executable, "-I", str(pyz), "gate", "guard", "--root", str(self.scratch),
                                   "--state", str(self.state), "--protect-repo", str(self.product)],
                                  input=payload, text=True, capture_output=True, cwd=self.scratch, env=env)

        denied = guard(self.product / "a.txt")
        self.assertEqual(denied.returncode, 2, denied.stderr)
        self.assertIn("edit receipt", denied.stderr)
        self.assertEqual(guard(self.scratch / "note.txt").returncode, 0)
        self.mint("edit", ["a.txt"])
        self.assertEqual(guard(self.product / "a.txt").returncode, 0)
        self.assertEqual(guard(self.product / "a.txt").returncode, 2)


if __name__ == "__main__":
    unittest.main()
