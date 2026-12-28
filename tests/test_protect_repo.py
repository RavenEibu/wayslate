import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from tests._env import cached_zipapp  # noqa: E402
from tools.wayslate import agent_guard, receipts  # noqa: E402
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

    def sh(self, path):
        """Spell a path for a POSIX shell: forward slashes on Windows, quoted when needed."""
        return shlex.quote(Path(path).as_posix())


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
        p, s = self.sh(self.product), self.sh(self.scratch)
        for command in (f"echo x > {p}/a.txt", f"cp {s}/s {p}/b.txt",
                        f"sed -i s/a/b/ {p}/a.txt", f"cd {p} && touch c.txt",
                        f"rm {p}/a.txt", f"curl -o {p}/dl https://example.invalid/x",
                        f"dd if=/dev/zero of={p}/blob count=1", f"cp -t {p} {s}/s",
                        f"mv {p}/a.txt {s}/", f"find {p} -name '*.txt' -delete",
                        f"tee {p}/log < /dev/null"):
            self.assertIn("Protected repository", self.shell(command) or "", command)

    def test_reads_and_other_places_pass(self):
        p, s, c = self.sh(self.product), self.sh(self.scratch), self.sh(self.clone)
        for command in (f"cat {p}/a.txt", f"ls -la {p}", f"grep -r a {p}",
                        f"git -C {p} status", f"git -C {p} log --oneline",
                        f"git -C {p} diff", f"sed s/a/b/ {p}/a.txt",
                        f"cat {p}/a.txt > {s}/copy.txt",
                        f"cp {p}/a.txt {s}/copy.txt",
                        f"echo x > {c}/a.txt", f"cd {c} && git commit -am x",
                        f"echo hi > /dev/null", f"curl -o {s}/dl https://example.invalid/x",
                        f"python3 {p}/tool.py", "ls"):
            self.assertIsNone(self.shell(command), command)

    def named(self, command, tool="Bash", folder=None):
        """The files that the refusal of this command asks an edit receipt for. The command runs in the repository."""
        event = {"tool_name": tool, "tool_input": {"command": command}, "cwd": str(folder or self.product)}
        reason = decide(event, self.scratch, self.state, (), None, [Repo(self.product)], receipts.OPERATIONS)
        return reason and (reason.partition("receipt for exactly ")[2] or reason)

    def test_only_the_files_are_named_and_never_an_option_or_a_script(self):
        for command, files in (
                ("rm -rf build", "build"), ("rm -- -rf", "-rf"), ("mkdir -p -m 755 out", "out"), ("mkdir --mode=755 out", "out"),
                ("touch -d yesterday a.txt", "a.txt"), ("truncate -s 0 a.txt", "a.txt"), ("mv -tsub /tmp/x", "sub"),
                ("mv --target-directory=sub /tmp/x", "sub"), ("cp -ft sub /tmp/x", "sub"), ("install -m 644 /tmp/x a.txt", "a.txt"),
                ("chmod -R u+w a.txt", "a.txt"), ("chmod -x a.txt", "a.txt"), ("chown --reference=/tmp/x a.txt", "a.txt"),
                ("sed -i s/a/b/ a.txt", "a.txt"), ("sed -i -e s/a/b/ -e s/c/d/ a.txt b.txt", "a.txt, b.txt"),
                ("sed -i -ep a.txt", "a.txt"), ("sed -i --expression=p a.txt", "a.txt"), ("sed -i '' s/a/b/ a.txt", "a.txt"),
                ("sed -i.bak s/a/b/ a.txt", "a.txt"), ("perl -0777 -pi -e s/a/b/ a.txt", "a.txt"), ("ed -s a.txt < /tmp/x", "a.txt"),
                ("gawk -i inplace '{print}' a.txt", "a.txt"), ("patch a.txt /tmp/x.diff", "a.txt"), ("curl -fsSLo a.txt URL", "a.txt"),
                ("echo x 2>/dev/null >a.txt", "a.txt"), ("git show HEAD:a.txt > b.txt", "b.txt"), ("(echo x)>b.txt", "b.txt"),
                ("find sub -name '*.txt' -delete", "sub"), ("find /tmp/x -exec cp {} sub ';'", "sub"),
                ("echo x > \"$PWD/b.txt\"", "b.txt"),
                # For sed, -E is only another kind of pattern.
                ("sed -Ei s/a/b/g a.txt", "a.txt"), ("sed -i -E s/a/b/g a.txt", "a.txt"), ("sed -ni 1p a.txt", "a.txt"),
                ("sed -Ei -e s/a/b/ a.txt", "a.txt"), ("perl -i -E s/a/b/ a.txt", "a.txt")):
            self.assertEqual(self.named(command), files, command)

    def test_a_file_can_have_a_number_for_a_name(self):
        for command, files in (
                ("git show HEAD:a.txt > 2026", "2026"), ("echo x >> 2026", "2026"), ("echo x >| 7", "7"), ("echo x>2026", "2026"),
                ("echo x &> 2026", "2026"), ("echo x 2>2026", "2026"), ("rm 2026 > /dev/null", "2026"), ("rm 7 2>/dev/null", "7"),
                ("(( a > 1 )) && echo x > 2026", "2026"), ("[[ a > 5 ]] > 2026", "2026"), ("echo [[ x > 5 ]]", "5"),
                ("((echo a; echo b) > 2026)", "2026")):
            self.assertEqual(self.named(command), files, command)
        # Copies of a stream, comparisons and a quoted sign write nothing.
        for command in ("ls 2>&1", "ls >&2", "ls 1>&2 2>&-", "ls 3>&1 1>&2 2>&3", "echo 2 > /dev/null", "cat < 2026", "echo $((3 > 2))",
                        "if (( n > 10 )); then ls; fi", "[[ $a > 5 ]] && ls", 'if [[ "$a" > "5" ]]; then ls; fi', "[ a \\> 5 ]",
                        "expr 3 \\> 2", 'grep ">" a.txt', "git log --format='%h > %s'", "bash -c '(( n > 5 ))'"):
            self.assertIsNone(self.named(command), command)
        for command in ("sh -c '((echo x > 5))'", "dash -c '[[ a > 5 ]]'"):  # a plain shell knows no comparison like that
            self.assertEqual(self.named(command), "5", command)

    def test_only_a_real_redirection_asks_for_a_file(self):
        # Checked against bash, dash and zsh. A sign that compares is glued to the ones around it as often as not.
        for command, files in (
                ("echo $((n+1))>b.txt", "b.txt"), ("echo $((n+1))>>b.txt", "b.txt"), ("echo $((1+1))2>b.txt", "b.txt"),
                ("((n > 1))>b.txt", "b.txt"), ("[[ $a > 5 ]]>b.txt", "b.txt"), ("(( $(ls | wc -l) > 9 )) && echo x > b.txt", "b.txt"),
                ("if (( $(ls 2>b.txt | wc -l) > 9 )); then ls; fi", "b.txt"), ("echo $( (echo x > b.txt) )", "b.txt"),
                ("cat >((cat > b.txt))", "b.txt"), ("pwsh -c '((echo x > b.txt))'", "b.txt"), ("bash -c '>b.txt'", "b.txt"),
                ("sh -c 'echo>b.txt'", "b.txt"), ("bash<<<'>b.txt'", "b.txt"), ("bash -c \"eval '>b.txt'\"", "b.txt"),
                ("{ cd /; echo x; } > b.txt", "b.txt"), ("echo $((3>2)) # it's fine > c.txt\necho x > b.txt", "b.txt")):
            self.assertEqual(self.named(command), files, command)
        for command in ("if (( $(ls | wc -l) > 10 )); then ls; fi", "sh -c 'echo $((1 > 0))'", "echo $(( (a+b) > 3 ))",
                        "dash -c 'echo $(( $(ls|wc -l) > 0 ))'", "bash -c 'if (( $(ls|wc -l) > 10 )); then ls; fi'",
                        'echo "$((1 > 0))"', "[[ $(ls 2>/dev/null) > b ]]", "! (( 2 > 1 ))", "echo 'a > b' \"c > d\" e\\>f"):
            self.assertIsNone(self.named(command), command)
        event = {"tool_name": "PowerShell", "tool_input": {"command": "((echo x > b.txt))"}, "cwd": str(self.product)}
        self.assertIn("exactly b.txt", decide(event, self.scratch, self.state, (), None, [Repo(self.product)]))

    def test_a_command_inside_quotes_runs_where_it_stands(self):
        p, s = self.sh(self.product), self.sh(self.scratch)
        for command, answer in ((f'cd {p} && echo "$(touch b.txt)"', "exactly b.txt"),
                                (f"cd {p} && echo `touch b.txt`", "exactly b.txt"),
                                (f'cd {p} && x="$(git push origin main)"', "push receipt"),
                                (f'cd {p}; echo "$(rm "a b" $(date +c))"', "does not name"),
                                (f'cd {p}; echo "$((1 + $(git reset --hard)))"', "refused to agents")):
            self.assertIn(answer, self.shell(command) or "", command)
        for command in (f'cd {p} && cd {s} && echo "$(touch b.txt)"', f"cd {p} && echo '$(touch b.txt)'",
                        f'cd {p} && git log --format="%h > %s" | head -1', f'cd {p} && echo "$(git log --format="%h > %s")"'):
            self.assertIsNone(self.shell(command), command)

    def test_what_runs_in_a_document_or_behind_a_comment_is_seen(self):
        p = self.sh(self.product)
        for command, answer in (("cat > /tmp/x <<EOF\nRun `npm publish` to release\nEOF", "for this exact command"),
                                ('cat > /tmp/x <<EOF\n"It\'s" $(git push origin "a b")\nEOF', "push receipt"),
                                ("setsid bash <<'EOF'\ngit push\nEOF", "push receipt"), ("cat <<'EOF' | nohup sh\ntouch b.txt\nEOF", "exactly b.txt"),
                                ("cat > /tmp/x <<'EOF'; bash /tmp/x\ntouch b.txt\nEOF", "exactly b.txt"),
                                ("# Don't forget\nls; touch b.txt", "exactly b.txt"), ("bash <<'EOF'\ntouch b.txt\nEOF", "exactly b.txt")):
            self.assertIn(answer, self.shell(f"cd {p}\n{command}") or "", command)
        for command in ("cat > /tmp/x <<'EOF'\nRun `npm publish` and $(git push)\nEOF", "ls # touch b.txt > c.txt", "ls a#b",
                        "echo 'Explain `rm a.txt` and $(git push)'"):
            self.assertIsNone(self.shell(f"cd {p}\n{command}"), command)
        self.mint("commit")  # how agents write a message of several lines
        self.assertIsNone(self.shell(f"cd {p}\ngit commit -m \"$(cat <<'EOF'\nFix `rm a.txt` (it's \"odd\") > b\n\nBody\nEOF\n)\""))

    def test_every_patch_of_codex_names_its_files(self):
        # Codex 0.179.0 sends its own tool the patch as `command`. It also takes one out of its shell tool, applies it by itself
        # and asks no hook again. test_live_clients.py tries both inside Codex.
        p = self.sh(self.product)
        patch = "*** Begin Patch\n*** Update File: a.txt\n@@\n-a\n+rm z.txt\n*** Add File: app/$id.tsx\n+x\n*** Update File: b.txt\n*** Move to: c.txt\n*** End Patch"
        for tool, command in (("apply_patch", patch), ("apply_patch", f"<<'EOF'\n{patch}\nEOF"), ("shell", ["apply_patch", patch]),
                              ("apply_patch", patch.replace("\n***", "\n\u00a0***")),
                              ("Bash", f"apply_patch <<'EOF'\n{patch}\nEOF"), ("Bash", f"cat <<EOF | applypatch\n{patch}\nEOF"),
                              ("Bash", f"cd {p} && apply_patch <<'EOF'\n{patch}\nEOF")):
            self.assertEqual(self.named(command, tool), "a.txt, app/$id.tsx, b.txt, c.txt", command)
            if "cd " not in command:
                self.assertIsNone(self.named(command, tool, self.scratch), command)
        # Deleted/added lines starting with `--- ` or `+++ ` inside a Codex patch body (e.g. SQL/Lua comments) are not file headers.
        comment_patch = "*** Begin Patch\n*** Update File: q.sql\n@@\n--- old comment\n+-- new comment\n+++ new title\n*** End Patch"
        self.assertEqual(self.named(comment_patch, "apply_patch"), "q.sql")
        self.assertIn("does not name", self.named("apply_patch < /tmp/x.diff"))
        self.assertIsNone(self.named(f"cat > /tmp/x <<'EOF'\n{patch}\nEOF"))
        self.mint("edit", ["a.txt", "app/$id.tsx", "b.txt", "c.txt"])
        self.assertIsNone(self.named(patch, "apply_patch"))
        self.assertIn("a.txt", self.named(patch, "apply_patch"))  # spent

    def test_a_step_of_an_editing_tool_is_no_shell_command(self):
        target = str(self.product / "a.txt")
        for step in ("create", "str_replace", "insert", "undo_edit"):
            self.assertIn("exactly a.txt", self.call("str_replace_based_edit_tool", command=step, path=target, file_text="x") or "", step)
        self.assertIsNone(self.call("str_replace_based_edit_tool", command="view", path=target))
        self.assertIsNone(self.call("terminal", command="ls", path=str(self.product)))
        self.assertIn("exactly b.txt", self.call("run", command=f"touch {self.sh(self.product)}/b.txt", path=str(self.scratch)))

    def test_a_part_that_the_shell_fills_in_does_not_hide_the_rest(self):
        p = self.sh(self.product)
        (self.product / "app/$id").mkdir(parents=True)  # some web frameworks name a folder like this
        for command, answer in (("git -C $(git rev-parse --show-toplevel) push", "push receipt"), ("git -C `pwd` commit -m x", "commit receipt"),
                                ("cp <(echo x) b.txt", "exactly b.txt"), ("touch b$(date +%s).txt", "does not name"), ("rm $(ls)", "does not name"),
                                ("echo x > $FILE", "does not name"), ("touch 'app/$id.tsx' app/\\$x", "exactly app/$id.tsx, app/$x"),
                                ("touch '$null'", "exactly $null"), ("touch '$HOME'", "exactly $HOME"),
                                ("cd $DIR && touch b.txt", "does not name"), ("cd 'app/$id' && touch b.txt", "exactly app/$id/b.txt"),
                                ("bash -c $'touch b.txt'", "exactly b.txt")):
            self.assertIn(answer, self.shell(f"cd {p}\n{command}") or "", command)
        for command in ("git commit --dry-run -m $'It\\'s a > b'", "echo ${x:-a > b}", "tee >(cat) < a.txt", "ssh host bash <<'EOF'\ngit push\nEOF"):
            self.assertIsNone(self.shell(f"cd {p}\n{command}"), command)

    def test_a_step_counts_only_where_it_happens(self):
        # What the shells do with each of these was tried in bash, dash and zsh. See RealShells in test_shell_reader.py.
        s = self.sh(self.scratch)
        for command in ("cd {S} && npm start &\ntouch b.txt", "ls | cd {S}; touch b.txt", "[ -d x ] && cd {S}; touch b.txt", "f() { cd {S}; }; touch b.txt",
                        "if [ -d x ]; then cd {S}; fi; touch b.txt", "case x in y) cd {S};; esac\ntouch b.txt", "cd {S}/none || echo no\ntouch b.txt",
                        "cd {S}; builtin cd -; touch b.txt", "alias cd=true\ncd {S}; touch b.txt", "exit() { :; }; exit; touch b.txt", "command exit; touch b.txt",
                        "exit 1 2; touch b.txt", "mkdir {S}/n0/n; cd {S}/n0/n; touch b.txt", "[ -d x ] && mkdir {S}/n1; cd {S}/n1; touch b.txt", "if false; then mkdir {S}/n2; fi; cd {S}/n2; touch b.txt", "true || mkdir {S}/n3; cd {S}/n3; touch b.txt", "! cd {S}/none && touch b.txt", "ls ||\ncd {S}; touch b.txt",
                        "git diff --quiet && cd {S}; touch b.txt", "command cd {S}; touch b.txt"):
            self.assertEqual(self.named(command.replace("{S}", s)), "b.txt", command)
        for command in ("mkdir -p {S}/new/n && cd {S}/new/n && touch b.txt", "mkdir {S}/new2; cd {S}/new2\ntouch b.txt", "cd {S} || exit 1\ntouch b.txt",
                        "cd {S}/none || { echo no; exit 1; }\ntouch b.txt", "exit 0; touch b.txt"):
            self.assertIsNone(self.named(command.replace("{S}", s)), command)
        # Multi-round loops and nested loops with `cd ..` follow every folder without blowing up time.
        sub = self.product / "module" / "src"
        sub.mkdir(parents=True)
        self.assertEqual(self.named("for d in 1 2 3; do touch report; cd ..; done", folder=sub), "module/report, module/src/report, report")
        t0 = time.process_time()
        self.assertIn("module/x, x", self.named("for a in 1 2; do for b in 1 2; do for c in 1 2; do for d in 1 2; do cd ..; touch x; done; done; done; done", folder=sub) or "")
        self.assertLess(time.process_time() - t0, 2.0)
        if os.name == "posix":
            inner = self.scratch / "inner"
            inner.mkdir()
            (self.product / "via").symlink_to(inner)
            self.assertEqual(self.named("cd via; cd ..; touch result"), "result")

    def test_each_step_back_is_followed(self):
        p, s = self.sh(self.product), self.sh(self.scratch)
        back = f"cd {p}"
        for command in ("pushd {S} && popd && touch b.txt", "cd {S} && cd - && touch b.txt", 'cd {S}; cd "$OLDPWD"; touch b.txt',
                        "pushd {S}; pushd /; popd; popd; touch b.txt", "(cd {S}); touch b.txt", "cd {S} | cat; touch b.txt",
                        "pushd {S}; pushd /; popd +1; touch b.txt", "ls || cd {S}; touch b.txt"):
            self.assertIn("exactly b.txt", self.shell(f"{back}\n{command}".replace("{S}", s)) or "", command)
        for command in ("pushd {P} && popd && touch b.txt", "cd {P} && git status && cd - && touch b.txt", "(cd {P} && ls); touch b.txt"):
            self.assertIsNone(self.shell(command.replace("{P}", p)), command)

    def test_git_reads_its_own_options_like_git_does(self):
        p, s = self.sh(self.product), self.sh(self.scratch)
        for command, answer in ((f"git --namespace x -C {p} push", "push receipt"), ("git commit -m --dry-run", "commit receipt"),
                                (f"git --config-env a.b=HOME -C {p} push", "push receipt"),
                                ("git commit -m x -- --dry-run", "commit receipt"), ("git commit --dry-run --no-dry-run", "commit receipt"),
                                ("git diff --output b.txt HEAD", "exactly b.txt"), ("git log -p --output=b.txt", "exactly b.txt"),
                                ("git grep -O'rm -f' x", "does not name")):
            self.assertIn(answer, self.shell(command if "-C" in command else f"cd {p}; {command}") or "", command)
        for command in ("git commit --dry-run -m x", "git diff --output-indicator-new=x", "git log --grep x", "git grep -e -O",
                        f"git diff --output={s}/b.txt"):
            self.assertIsNone(self.shell(f"cd {p}; {command}"), command)
        # Arithmetic/test headers followed directly by `do`/`then` without `;`, and unbalanced quotes without ReDoS.
        for command, answer in (("for ((i=0;i<2;i++)) do git push; done", "push receipt"),
                                ("if (( 1 )) then gh pr merge 5 --admin; fi", "for a person on the forge"),
                                ("while (( i++ < 1 )) do rm a.txt; done", "exactly a.txt"),
                                ("if [[ -f a.txt ]] then git push; fi", "push receipt"),
                                ("git commit -nm 'it", "Protected command")):
            self.assertIn(answer, self.shell(f"cd {p}; {command}") or "", command)
        t0 = time.process_time()
        self.assertIn("push receipt", self.shell(f"cd {p}\ngit push\n: 'it " + "git commit " * 800) or "")
        self.assertLess(time.process_time() - t0, 2.0)

    def test_powershell_names_its_files_in_any_order(self):
        for command, files in (("Set-Content -Path b.txt -Value sample", "b.txt"), ("Set-Content b.txt sample", "b.txt"),
                               ("Add-Content -LiteralPath:b.txt -Value:x -Encoding utf8", "b.txt"), ("ls | Out-File b.txt -Width 9", "b.txt"),
                               ("Copy-Item -Destination b.txt -Path /tmp/x", "b.txt"), ("Move-Item -Path a.txt -Destination b.txt", "a.txt, b.txt"),
                               ("New-Item -Path sub -Name b.txt -ItemType File -Value x", "sub/b.txt"), ("Remove-Item -Recurse -Force b", "b"),
                               ("Remove-Item a.txt, b.txt -ea 0", "a.txt, b.txt"), ("Remove-Item -Force:$false -Path a.txt,b.txt", "a.txt, b.txt"),
                               ("Rename-Item sub/a.txt b.txt", "sub/a.txt, sub/b.txt"), ("Copy-Item /tmp/x.txt", "x.txt"), ("Clear-Content -lp b.txt", "b.txt"),
                               ("Invoke-WebRequest https://example.invalid/x -OutFile b.txt", "b.txt")):
            self.assertEqual(self.named(command), files, command)
        self.assertIn("does not name", self.named("Get-ChildItem *.txt | Remove-Item"))

    def test_powershell_is_read_as_powershell(self):
        # Compared with PowerShell 7.4 on thousands of generated commands.
        for command, files in (("rm -Path b.txt -Force", "b.txt"), ("rm -rf b.txt", "b.txt"), ("cp -Path a.txt -Destination b.txt", "b.txt"), ("mv a.txt b.txt", "a.txt, b.txt"),
                               ("Set-Content `\n  -Path b.txt `\n  -Value 'it''s'", "b.txt"), ("if ($x) { Remove-Item b.txt }", "b.txt"), ("@'\nit's > c.txt\n'@ | Set-Content b.txt", "b.txt"),
                               ('echo "say `"hi`" > c.txt" > b.txt', "b.txt"), ("New-Item 'app/$id.tsx'", "app/$id.tsx"), ("(Set-Location /); rm b.txt", "b.txt"),
                               ("Set-Content -Path 'notes,2026.txt' -Value x", "notes,2026.txt"), ("Set-Content -Path 'O''Brien.txt' -Value x", "O'Brien.txt"),
                               ("$null = Remove-Item a.txt", "a.txt")):
            self.assertEqual(self.named(command, "PowerShell"), files, command)
        for command, answer in (("<# note #> git push", "push receipt"), ("$out = git push 2>&1", "push receipt"),
                                ("$r = gh pr merge 5 --admin", "for a person on the forge"),
                                ("Set-Content -Path (Join-Path . 'b.txt') -Value x", "does not name")):
            self.assertIn(answer, self.named(command, "PowerShell") or "", command)
        self.assertEqual(self.named(f"cd '{self.product.as_posix()}' | Out-Null; rm b.txt", "PowerShell", self.scratch), "b.txt")
        self.assertIsNone(self.named(f"New-Item -ItemType Directory '{self.scratch.as_posix()}/n'; cd '{self.scratch.as_posix()}/n'; rm b.txt", "PowerShell"))
        for command in ("Get-Content a.txt 2>$null", "ls *> $null", "Write-Output x > $NULL"):
            self.assertIsNone(self.named(command, "PowerShell"), command)

    def test_cmd_runs_one_step_after_the_other(self):
        for command, files in ((f"cd {self.product} & del a.txt", "a.txt"), (f"cd /d {self.product} && ren a.txt b.txt", "a.txt, b.txt"), (f"cd {self.product} & rd /s /q sub 2>nul", "sub")):
            self.assertEqual(self.named(f'cmd /c "{command}"', folder=self.scratch), files, command)

    def test_a_shell_that_gets_loose_words_is_followed(self):
        for command, files in (("eval rm a.txt", "a.txt"), ("eval 'rm a.txt' b.txt", "a.txt, b.txt"), ("eval 'rm a.txt'", "a.txt"),
                               ("cmd /c del /Q a.txt", "a.txt"), ("cmd /d /C del /Q a.txt", "a.txt"),
                               ("cmd /cdel a.txt", "a.txt"), ("pwsh -NoProfile -Command Remove-Item a.txt", "a.txt"),
                               ("powershell -c rm a.txt", "a.txt"), ('cmd /c "del /Q a.txt"', "a.txt")):
            self.assertEqual(self.named(command), files, command)
        for command in ("eval ls", "cmd /c dir", "pwsh -c ls", "bash -c ls"):
            self.assertIsNone(self.named(command), command)

    def test_a_windows_path_is_asked_for_once(self):
        # Elsewhere, a stand-in for the module lets the guard think that it runs there.
        there = types.ModuleType("os")
        there.__dict__.update(os.__dict__, name="nt")
        path = Path("data\\a.txt").as_posix()
        for tool, command, files in (("PowerShell", r"del /Q data\a.txt", path), ("shell", r"cmd /c del /Q data\a.txt", path),
                                     ("run_shell_command", "del /Q a.txt", "a.txt"), ("Bash", r"rm data/a\ b.txt", "data/a b.txt")):
            event = {"tool_name": tool, "tool_input": {"command": command}, "cwd": str(self.product)}
            with mock.patch.object(agent_guard, "os", there):
                reason = decide(event, self.scratch, self.state, (), None, [Repo(self.product)], receipts.OPERATIONS)
            self.assertEqual((reason or "").partition("receipt for exactly ")[2], files, command)

    def test_a_command_behind_a_wrapper_is_read_like_any_other(self):
        p = self.sh(self.product)
        for command, answer in (
                ("sudo rm -f a.txt", "exactly a.txt"), ("sudo -iu me git reset --hard", "refused to agents"),
                ("env -u HOME X=1 git commit -m x", "commit receipt"), ("env -S 'git push origin main'", "push receipt"),
                ("timeout -k 5 -s KILL 60 git push", "push receipt"), ("timeout --signal KILL 60 git push", "push receipt"),
                ("setsid git push", "push receipt"), ("stdbuf -oL git push", "push receipt"),
                ("< /dev/null git push", "push receipt"), ("< /dev/null bash -c 'git push'", "push receipt"),
                ("xargs -i git push origin {}", "push receipt"), ("timeout > a.txt 5 ls", "exactly a.txt"),
                ("if true; then sudo -n nice -n 5 tee a.txt; fi", "exactly a.txt"), ("function f { git push; }; f", "push receipt")):
            self.assertIn(answer, self.shell(f"cd {p}\n{command}") or "", command)
        for command in ("sudo -u git ls -la", "timeout 60 grep -rn rm src", "env LC_ALL=C git status", "command -v patch",
                        "timeout 30 git log --oneline", "git --version", "xargs -a list.txt cat"):
            self.assertIsNone(self.shell(f"cd {p}\n{command}"), command)

    def test_files_that_a_command_changes_without_naming_them_cannot_be_approved(self):
        p = self.sh(self.product)
        for command in ("patch -p1 < /tmp/x.diff", "patch -p1 -i /tmp/x.diff", "find -delete", "git ls-files | xargs rm -f",
                        "ls | xargs -I% cp /tmp/x %", "find . \\( -name a -o -name b \\) -delete", "curl -O URL", "wget URL",
                        "find . -name a -exec cat {} \\; -exec rm {} \\;", "find . -exec sh -c 'date' \\;", "cp /tmp/x ."):
            self.assertIn("does not name", self.shell(f"cd {p}\n{command}") or "", command)
        self.assertIn("does not name", self.shell(f"grep -rl a {p} | xargs sed -i s/a/b/"))  # run from elsewhere
        for command in ("patch -p1 --dry-run < /tmp/x.diff", "find . -type f -exec grep -l a {} +", "wget -qO- URL",
                        "find /tmp/x -name '*.log' -delete", "find . -exec sed -n 1p {} +", "rsync -an /tmp/x/ ."):
            self.assertIsNone(self.shell(f"cd {p}\n{command}"), command)
        self.assertIsNone(self.shell("ls | xargs rm -f"))  # the folder it runs in is not protected
        # Escaped parens in a filtered `find -delete` stay a filtered search, even from a parent of the gate state.
        self.assertIsNone(self.shell(f"cd {self.sh(self.base)} && find . \\( -name a -o -name b \\) -delete"))

    def test_a_client_can_split_the_command_by_itself(self):
        p = self.sh(self.product)
        for given in ({"command": f"cd {p} && git", "args": ["push"]}, {"command": f"cd {p}; x=$(git push); echo", "args": ["a"]},
                      {"command": "git", "args": ["-C", str(self.product), "push"]}, {"command": ["bash", "-lc", f"cd {p} && git push"]},
                      {"command": ["cd", str(self.product), "&&", "git", "push"]}):
            self.assertIn("push receipt", self.call("shell", **given) or "", given)
        self.assertIn("push receipt", self.named(["push"], "shell") if False else decide(
            {"tool_name": "shell", "tool_input": {"command": r"C:\Git\cmd\git.exe", "args": ["push"]}, "cwd": str(self.product)},
            self.scratch, self.state, (), None, [Repo(self.product)], receipts.OPERATIONS) or "")
        self.assertIsNone(self.call("shell", command=["find", str(self.scratch), "(", "-name", "a", ")", "-exec", "rm", "{}", ";"]))

    def test_commit_and_push_need_their_receipts_and_hooks_spend_them(self):
        p = self.sh(self.product)
        commit = f"git -C {p} commit -m 'feat: x'"
        self.assertIn("commit receipt", self.shell(commit))
        self.assertIn("push receipt", self.shell(f"cd {p} && git push origin main"))
        self.mint("commit")
        self.mint("push")
        self.assertIsNone(self.shell(commit))
        self.assertIsNone(self.shell(commit))  # checking never spends it: the Git hook does
        self.assertIsNone(self.shell(f"cd {p} && git push origin main"))

    def test_history_and_working_tree_changing_git_is_refused_even_with_receipts(self):
        p = self.sh(self.product)
        for sub in ("reset --hard", "checkout -b topic", "rebase main", "merge other", "clean -fd", "stash"):
            self.mint("commit")
            self.assertIn("refused to agents", self.shell(f"git -C {p} {sub}"), sub)

    def test_merge_requests_need_a_receipt_for_the_exact_command(self):
        p, c = self.sh(self.product), self.sh(self.clone)
        words = ["gh", "pr", "create", "--title", "x"]
        command = f"cd {p} && gh pr create --title x"
        self.assertIn("merge-request receipt", self.shell(command))
        self.assertIsNone(self.shell(f"cd {p} && gh pr view 3"))
        self.mint("merge-request", command=["gh", "pr", "create", "--title", "other"])
        self.assertIn("merge-request receipt", self.shell(command))
        self.mint("merge-request", command=words[0:1] + words[1:])
        self.assertIsNone(self.shell(command))
        self.assertIn("merge-request receipt", self.shell(command))  # spent
        self.assertIn("merge-request receipt", self.shell(f"glab mr merge 5 -R team/product"))
        self.assertIsNone(self.shell(f"cd {c} && gh pr create --title x"))  # a clone elsewhere
        self.assertIsNone(self.shell("gh pr create --repo someone/else --title x"))

    def test_other_machines_are_not_this_repository(self):
        p, s = self.sh(self.product), self.sh(self.scratch)
        self.assertIsNone(self.shell(f"ssh host 'cd {self.product.as_posix()} && git commit -am x && touch {self.product.as_posix()}/z'"))
        self.assertIsNone(self.shell(f"scp host:{p}/a.txt {s}/a.txt"))
        self.assertIsNone(self.shell(f"rsync -a host:{p}/ {s}/mirror/"))

    def test_each_repository_keeps_its_own_operations(self):
        inner = self.product / "inner"
        subprocess.run(["git", "clone", "-q", str(self.clone), str(inner)], check=True, capture_output=True)
        repos = [Repo(self.product, required={"edit", "push"}), Repo(self.clone, required={"push"}), Repo(inner, required={"push"})]
        self.assertIn("edit receipt", self.call("Write", repos=repos, file_path=str(self.product / "a.txt")))
        self.assertIsNone(self.call("Write", repos=repos, file_path=str(self.clone / "a.txt")))
        self.assertIn("Protected repository clone: it needs a push", self.shell(f"git -C {self.sh(self.clone)} push", repos=repos))
        self.assertIn("Protected repository inner: it needs a push", self.shell(f"git -C {self.sh(inner)} push", repos=repos))

    def test_a_repository_that_cannot_be_checked_stays_closed(self):
        p = self.sh(self.product)
        broken = self.product / ".git"
        broken.rename(self.base / "moved-git")
        self.assertIn("Protected repository", self.shell(f"cat {p}/a.txt > {p}/b") or "")
        self.assertIn("Protected repository", self.shell(f"git -C {p} commit -m x") or "")
        self.assertIsNone(self.shell(f"cat {p}/../scratch/none"))  # reads are never held hostage
        self.assertIn("Protected repository", self.call("Write", file_path=str(self.product / "a.txt")) or "")

    def test_a_repository_whose_remote_changed_is_closed(self):
        guarded = [Repo(self.product, remote="team/other")]
        self.assertIn("identity changed", self.call("Write", repos=guarded, file_path=str(self.product / "a.txt")))
        guarded = [Repo(self.product, remote="team/product")]
        self.assertIn("edit receipt", self.call("Write", repos=guarded, file_path=str(self.product / "a.txt")))

    def test_no_repositories_means_no_change(self):
        self.assertIsNone(self.shell(f"rm {self.product}/a.txt", repos=[]))


class Forge(Base):
    """Merging, approving and publishing. `product` is protected, and `other` is a different repository on the same forge."""

    SHA, MERGE, EXACT, PERSON = "a" * 40, "for one reviewed commit", "for this exact command", "are for a person on the forge"

    def setUp(self):
        super().setUp()
        self.other = self.base / "other"
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.other)], check=True)
        git(self.other, "remote", "add", "origin", "git@forge.example:someone/else.git")

    def ask(self, folder, command, required=receipts.OPERATIONS, repos=None):
        event = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(folder)}
        return decide(event, self.scratch, self.state, (), None, [Repo(self.product)] if repos is None else repos, required)

    def refused(self, answer, folder, *commands):
        for command in commands:
            self.assertIn(answer, self.ask(folder, command) or "", command)

    def test_every_route_to_a_merge_needs_the_reviewed_commit(self):
        self.refused(self.MERGE, self.product, "gh pr merge 5", "glab mr accept 5", "gh pr merge 5 --match-head-commit abc1234",
                     f"gh pr merge 5 -b sha={self.SHA}", f"gh pr merge 5 --body --match-head-commit={self.SHA}",
                     f"gh pr merge 5 --match-head-commit {self.SHA} --match-head-commit {'b' * 40}", "bash -c 'gh pr merge 5'",
                     "gh api -X PUT repos/{owner}/{repo}/pulls/5/merge", "glab api -X PUT projects/:id/merge_requests/5/merge",
                     "gh api repos/team/product/merges -f base=main -f head=x", "sudo -n gh pr merge 5")
        self.refused(self.MERGE, self.other, "gh pr merge 5 -R team/product", "gh pr merge 5 -Rteam/product",
                     "gh pr -R team/product merge 5", "GH_REPO=team/product gh pr merge 5", "timeout 5 glab -R team/product mr merge 5",
                     "gh pr merge https://forge.example/team/product/pull/5", "gh api -X PUT repos/team/product/pulls/5/merge",
                     "glab api -X PUT projects/team%2Fproduct/merge_requests/5/merge", "glab api -X PUT projects/7/merge_requests/5/merge",
                     f"curl -sXPUT https://api.forge.example/repos/team/product/pulls/5/merge?sha={self.SHA}",
                     "wget --method=PUT --body-data=x https://api.forge.example/repos/team/product/pulls/5/merge",
                     "gh api graphql -f query='mutation{enablePullRequestAutoMerge(input:{pullRequestId:\"x\"}){clientMutationId}}'")

    def test_a_pinned_merge_passes_once_with_its_own_receipt(self):
        command = f"gh pr merge 5 --squash --match-head-commit {self.SHA}"
        self.refused(self.EXACT, self.product, command, f"glab mr merge 5 --sha {self.SHA}",
                     f"gh api -X PUT repos/team/product/pulls/5/merge -f sha={self.SHA}")
        self.mint("merge-request", command=command.split())
        self.refused(self.EXACT, self.product, command.replace(self.SHA, "b" * 40))
        self.assertIsNone(self.ask(self.product, f"timeout 60 {command}"))
        self.refused(self.EXACT, self.product, command)  # spent

    def test_what_belongs_to_a_person_stays_closed_even_with_a_receipt(self):
        pinned = f"gh pr merge 5 --match-head-commit {self.SHA}"
        commands = (f"{pinned} --admin", f"{pinned} --auto=1", "gh pr review 5 --approve", "gh pr review 5 -ab fine",
                    "glab mr approve 5", "glab ci trigger deploy", "glab api -X POST projects/:id/jobs/9/play",
                    "gh api repos/team/product/pulls/5/reviews -f event=APPROVE", "gh api repos/team/product/pulls/5/reviews --input r.json",
                    "gh api -X POST repos/team/product/actions/runs/9/pending_deployments --input r.json",
                    "gh api graphql -f query='mutation{approveDeployments(input:{}){clientMutationId}}'")
        for command in commands:
            self.mint("merge-request", command=shlex.split(command))
        self.refused(self.PERSON, self.product, *commands)
        self.assertIn(self.PERSON, self.ask(self.product, commands[0], required=("commit",)))
        self.assertIsNone(self.ask(self.product, "gh pr merge 5", required=("commit",)))  # this person asked for less
        self.refused(self.EXACT, self.product, f"{pinned} --admin=false", "gh pr merge 5 --disable-auto",
                     "gh api repos/team/product/pulls/5/reviews -f event=COMMENT -F body=@notes.md")
        self.refused("changes history or the working tree", self.product, "gh pr checkout 5", "glab mr checkout 5")

    def test_a_push_can_ask_gitlab_for_a_merge_request(self):
        self.mint("push")
        self.refused(self.MERGE, self.product, "git push -o merge_request.create -o merge_request.auto_merge origin x",
                     "git push --push-option=merge_request.merge_when_pipeline_succeeds",
                     "git -c push.pushOption=merge_request.auto_merge push")
        self.refused(self.EXACT, self.product, "git push -o merge_request.create origin x")
        for command in ("git push -o ci.skip origin x", "git -c push.pushOption=ci.skip push", "git -c user.name=x push"):
            self.assertIsNone(self.ask(self.product, command), command)

    def test_a_flag_that_is_off_does_not_hide_the_ones_that_are_on(self):
        self.refused(self.PERSON, self.product, "gh pr merge 5 --admin --disable-auto=false", "gh pr merge 5 --admin --disable-auto",
                     f"gh pr merge 5 --match-head-commit {self.SHA} --admin=false --admin")
        self.refused(self.MERGE, self.product, "gh pr merge 5 --disable-auto=false", "gh pr merge 5 --disable-auto --disable-auto=0",
                     "glab mr create --fill --auto-merge")
        # glab turns auto-merge on by itself, and GitLab drops it when somebody pushes. So these three are one request.
        self.refused(self.EXACT, self.product, *(f"glab mr merge 5 --sha {self.SHA}{more}" for more in
                                                 ("", " --auto-merge", " --when-pipeline-succeeds", " --auto-merge=false")))
        self.refused(self.MERGE, self.product, "glab mr merge 5", "glab mr merge 5 --auto-merge=false")

    def test_the_repository_can_be_named_in_other_ways(self):
        self.refused(self.MERGE, self.other, "glab api -R team/product -X PUT projects/:id/merge_requests/5/merge",
                     "glab -R team/product api -X PUT projects/:id/merge_requests/5/merge", "GITLAB_REPO=team/product glab mr merge 5")
        self.refused(self.PERSON, self.other, "export GH_REPO=team/product; gh pr merge 5 --admin",
                     '$env:GH_REPO = "team/product"; gh pr merge 5 --admin', "GH_REPO=team/product bash -c 'gh pr merge 5 --admin'")
        self.refused(self.EXACT, self.scratch, "npm --prefix=../product publish", "npm -C../product publish",
                     "cargo publish --manifest-path=../product/Cargo.toml", "poetry --directory=../product publish")
        for command in ("export GH_REPO=someone/else; gh pr merge 5 --admin", "npm --prefix=../other publish"):
            self.assertIsNone(self.ask(self.other, command), command)

    def test_what_a_person_does_not_require_passes_in_every_form(self):
        for command in ("for i in 1 2; do gh pr comment 5 -b x; done", "echo 5 | xargs gh pr close", "gh pr merge 5", "npm publish"):
            self.assertIsNone(self.ask(self.product, command, required=("commit", "push")), command)
        given = {"owner": "team", "repo": "product"}
        self.assertIsNone(self.call("mcp__github__create_release", required=("commit", "push"), **given))
        self.assertIn(self.PERSON, self.call("mcp__github__approve_pull_request", required=("commit", "push"), **given))

    def test_what_starts_or_stops_a_run_or_opens_the_repository_needs_the_exact_command(self):
        self.refused(self.EXACT, self.product, "gh run rerun 13", "gh run cancel 13", "gh run delete 13", "glab ci retry 13",
                     "glab ci cancel pipeline 13", "glab ci delete 13", "glab schedule run 3", "gh secret set TOKEN -b x",
                     "glab variable set KEY x", "gh repo deploy-key add key.pub --allow-write", "gh cache delete --all", "gh pr lock 5",
                     "glab token create x --scope api", "glab deploy-token create x", "glab packages upload x.tgz --name x --version 1",
                     "glab mr for 5", "glab mr open 5", "gh pr some-verb-of-a-later-version 5")
        self.refused("changes history or the working tree", self.product, "gh co 5", "gh pr co 5")
        for command in ("gh run watch 13", "gh run download 13", "gh run ls", "glab ci lint", "glab ci trace 13", "glab pipe ls", "gh pr ls",
                        "glab mr show 5", "glab mr diff 5", "glab repo remote add a/b", "gh secret list", "gh variable get X", "gh repo deploy-key list", "gh repo clone a/b",
                        "gh repo create x/y", "gh repo fork", "gh release verify v1", "gh issue create --title x", "gh pr", "glab variable export",
                        "gh run rerun --help", "gh pr merge 5 --help", "gh pr create --title=x --help"):
            self.assertIsNone(self.ask(self.product, command), command)
        self.refused(self.EXACT, self.product, "gh pr comment 5 --body --help", "glab mr create --some-option --help", "gh pr create -b --help",
                     "gh release create -- v1 --help")

    def test_a_trial_run_is_one_only_when_the_program_reads_it_so(self):
        self.refused(self.EXACT, self.product, "npm publish --tag --dry-run", "npm publish --dry-run=false", "npm publish --dry-run false",
                     "npm publish --dry-run --no-dry-run", "npm publish -- --dry-run", "npx changeset publish --dry-run",
                     "npx changeset publish --help")  # version 2 of it publishes all the same
        for command in ("npm publish --dry-run", "npm --dry-run publish --tag next", "cargo publish --allow-dirty --dry-run",
                        "yarn npm publish --dry-run", "uv publish --dry-run", "poetry publish --build --dry-run", "npm publish --help"):
            self.assertIsNone(self.ask(self.product, command), command)

    def test_releases_workflows_api_writes_and_publishing_need_the_exact_command(self):
        self.refused(self.EXACT, self.product, "gh release create v1", "gh workflow run release.yml", "gh workflow disable rules.yml",
                     "glab release create v1", "glab pipeline run -b main", "gh pr new --title x", "gh api repos/team/product/pulls -f title=x",
                     "gh api -X DELETE repos/team/product/rulesets/9", "gh api graphql -F query=@q.graphql", "npm publish",
                     "npm --prefix sub publish", "yarn npm publish", "uv publish", "poetry publish", "cargo publish", "twine upload dist/*",
                     "python3 -m twine upload dist/*", "uv run python -m twine upload dist/*", "uvx twine upload dist/*",
                     "gh repo edit --visibility public --accept-visibility-change-consequences", "glab project transfer --yes")
        self.refused(self.EXACT, self.other, f"twine upload {self.sh(self.product)}/dist/*", "gh release create v1 --repo team/product",
                     "gh repo edit --visibility public team/product", "gh repo delete https://forge.example/team/product --yes",
                     "curl -X PATCH https://api.forge.example/repos/team/product/git/refs/heads/main -d '{}'")
        self.mint("merge-request", command=["python3", "-m", "twine", "upload", "dist/*"])
        self.assertIsNone(self.ask(self.product, "python3 -m twine upload dist/*"))

    def test_options_before_the_verb_do_not_hide_a_publication(self):
        self.refused(self.EXACT, self.product, "npm --loglevel info publish", "npm --userconfig .npmrc publish", "npm pub",
                     "uv --config-file uv.toml publish", "cargo +nightly publish", "pnpm -r --filter x publish",
                     "yarn workspace pkg publish", "yarn workspace pkg npm publish", "npx -y npm@latest publish",
                     "npx @changesets/cli publish", "uv run --with a --with b --with c twine upload dist/*")
        for command in ("npm --loglevel info install", "npm install publish", "npm view publish", "npm run publish-docs",
                        "uv --config-file uv.toml sync", "npm --loglevel info publish --dry-run", "cargo +nightly build"):
            self.assertIsNone(self.ask(self.product, command), command)

    def test_a_receipt_opens_one_run(self):
        run, again = "gh workflow run deploy.yml", "a receipt covers one run"
        for command in (f"{run}; {run}", f"{run} && {run}", f'echo "$({run})"; {run}', f"echo $({run}) $({run})",
                        f"for i in 1 2; do {run}; done", f"while true; do {run}; done", "echo x | xargs gh workflow run deploy.yml",
                        f"for i in 1 2; do bash -c '{run}'; done", f'for i in 1 2; do echo "$({run})"; done',
                        f"seq 2 | xargs -n1 bash -c '{run}'", f"bash -c 'for i in 1 2; do {run}; done'",
                        f"if true; then for i in 1 2; do {run}; done; fi", f"{{ for i in 1 2; do {run}; done; }}",
                        f"time for i in 1 2; do {run}; done", f"for i in 1 2; do for j in 1; do ls; done; {run}; done",
                        f"cd {self.sh(self.product)} && echo \"$({run})\"; {run}"):
            self.mint("merge-request", command=run.split())
            self.assertIn(again, self.ask(self.product, command) or "", command)
        for command in (f"1..3 | % {{ {run} }}", f"foreach ($i in 1..3) {{ {run} }}", f"while ($true) {{ {run} }}"):
            self.assertIn(again, self.call("PowerShell", command=f"cd '{self.product.as_posix()}'; {command}") or "", command)
        # A loop that is over does not count, so the receipt that is still there opens this one run.
        self.assertIsNone(self.call("PowerShell", command=f"cd '{self.product.as_posix()}'; for ($i = 0; $i -lt 3; $i++) {{ ls }}; {run}"))
        for command in (run, f'echo "$({run})"', f"echo $({run})", f"echo `{run}`", f"for i in 1 2; do ls; done; {run}",
                        f"bash -c '{run}'", f"if true; then {run} 2>&1 | tail -1; fi",
                        f"if true; then for i in 1 2; do ls; done; fi; {run}", f"echo done; {run}"):
            self.mint("merge-request", command=run.split())
            self.assertIsNone(self.ask(self.product, command), command)
            self.assertIn(self.EXACT, self.ask(self.product, command), command)  # spent
        for given in ({"command": run, "args": []}, {"command": "gh", "args": run.split()[1:]}, {"command": ["bash", "-lc", run]}):
            self.mint("merge-request", command=run.split())
            event = {"tool_name": "shell", "tool_input": given, "cwd": str(self.product)}
            self.assertIsNone(decide(event, self.scratch, self.state, (), None, [Repo(self.product)], receipts.OPERATIONS), given)

    def test_reads_other_services_and_other_repositories_pass(self):
        for command in ("gh pr view 5 --json state", "gh pr checks 5", "gh pr diff 5", "gh run list", "gh release view v1", "glab ci status",
                        "gh repo view", "glab repo archive team/product",
                        "gh api repos/team/product/pulls/5", "gh api -X GET repos/team/product/issues -f state=all",
                        "gh api graphql -f query='query{viewer{login}}'", "curl -fsSL https://api.forge.example/repos/team/product/pulls/5/merge",
                        "curl -G https://api.forge.example/repos/team/product/pulls -d state=all", "curl -X POST -d '{}' https://example.invalid/hook",
                        "npm run build", "npm publish --dry-run", "uv run pytest", "python3 -m pytest -k publish", "echo gh pr merge 5"):
            self.assertIsNone(self.ask(self.product, command), command)
        for command in ("gh pr merge 5 --admin", "gh api -X PUT repos/someone/else/pulls/5/merge", "gh pr merge 5 -R my-team/product",
                        "npm publish", "gh release create v1", "gh pr merge https://forge.example/someone/else/pull/5",
                        "gh repo edit --visibility public", "gh repo delete someone/else",
                        "curl -d 'see /repos/team/product/pulls/5/merge' https://example.invalid/x"):
            self.assertIsNone(self.ask(self.other, command), command)
        for command in ("gh pr merge 5 --admin", "npm publish", "glab ci trigger 1", "rm -rf ./build"):
            self.assertIsNone(self.ask(self.product, command, repos=[]), command)

    def test_connector_tools_are_read_by_name_and_input(self):
        here = {"owner": "team", "repo": "product"}
        for answer, tool, given in (
                (self.MERGE, "mcp__x__merge_pull_request", here), (self.MERGE, "mergePullRequest", here),
                (self.MERGE, "mcp__x__pull_request_merge", {"repository": "team/product", "expectedHeadSha": self.SHA}),
                (self.MERGE, "mcp__x__accept_merge_request", {"project_id": 77, "sha": self.SHA}),  # a number does not say which one
                (self.MERGE, "mcp__x__accept_merge_request", {"url": "https://forge.example/team/product/-/merge_requests/5"}),
                (self.PERSON, "mcp__x__approve_merge_request", {"project_id": "team/product"}),
                (self.PERSON, "mcp__x__save_merge_request_review", {"project_id": "team/product", "method": "approve"}),
                (self.PERSON, "mcp__x__pull_request_review_write", {**here, "event": "APPROVE"}),
                (self.PERSON, "mcp__x__save_pipeline_job", {"project_id": "77", "job_id": 3}),
                # Names that do not say "pull request", some of them in words that a client put together.
                (self.PERSON, "mcp__codex_apps__github_enable_auto_merge", {"repository_full_name": "team/product", "pr_number": 5}),
                (self.PERSON, "mcp__github__enableAutoMerge", {"id": "x"}), (self.PERSON, "enable_pr_auto_merge", {"id": "x"}),
                (self.PERSON, "mcp__github__approve_workflow_run", here), (self.PERSON, "mcp__x__dismiss_pull_request_review", here),
                (self.MERGE, "mcp__github__merge_branch", here), (self.MERGE, "mcp__github__mergeBranch", here),
                (self.MERGE, "mcp__gitlab__add_to_merge_train", {"project_id": 77}), (self.MERGE, "mcp__x__enqueue_pull_request", here),
                ("Use `gh release`", "mcp__github__create_release", here), ("Use `gh release`", "mcp__gitlab__delete_release", {}),
                ("Use `gh release`", "mcp__github__uploadReleaseAsset", here)):
            self.assertIn(answer, self.call(tool, **given) or "", (tool, given))
        for tool, given in (("mcp__x__get_merge_request", {"project_id": "team/product"}), ("mcp__x__create_pull_request", here),
                            ("mcp__x__save_merge_request_review", {"project_id": "team/product", "method": "create_note", "body": "approve"}),
                            ("mcp__x__merge_pull_request", {"owner": "my-team", "repo": "product"}),
                            ("mcp__x__pull_request_merge", {"url": "https://forge.example/someone/else/pull/5"}),
                            ("mcp__x__get_pr_merge_status", here), ("mcp__x__list_pipeline_jobs", {"project_id": "77"}),
                            ("mcp__github__get_latest_release", here), ("mcp__github__list_releases", here),
                            ("mcp__github__disable_auto_merge", here), ("mcp__sheets__merge_cells", {"range": "A1:B2"}),
                            ("mcp__pdf__merge_files", {"files": []}), ("mcp__tracker__create_release", {"name": "v1"}),
                            ("mcp__github__enable_auto_merge", {"owner": "someone", "repo": "else"})):
            self.assertIsNone(self.call(tool, **given), (tool, given))
        self.assertIsNone(self.call("mcp__x__merge_pull_request", repos=[], **here))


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


class Approval(Base):
    """What the operator sees and must give before a merge gets its receipt."""

    def setUp(self):
        super().setUp()
        git(self.product, "checkout", "-qb", "work")
        (self.product / "RULES.md").write_text("- new\n", encoding="utf-8")
        git(self.product, "add", ".")
        git(self.product, "commit", "-qm", "work")
        self.reviewed = receipts.git(self.product, "rev-parse", "HEAD").decode().strip()
        git(self.product, "checkout", "-q", "main")
        git(self.product, "update-ref", "refs/remotes/origin/main", "main")
        git(self.product, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")

    def approve(self, command):
        """Return what the operator reads when they approve this command, after typing both confirmations."""
        import contextlib
        import io
        from argparse import Namespace
        from unittest import mock
        from tools.wayslate import write_gate
        args = Namespace(action="approve", root=self.product, state=self.state, operation="merge-request", files=[],
                         destination=None, updates=None, command=command)
        shown = io.StringIO()
        with mock.patch.dict(os.environ, {"PATH": os.environ["PATH"]}, clear=True), contextlib.redirect_stdout(shown), \
                mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: True)), \
                mock.patch("builtins.input", side_effect=["main", "merge-request"]):
            self.assertEqual(write_gate.run(args), 0)
        return shown.getvalue()

    def test_the_diff_is_shown_and_the_receipt_fits_what_the_agent_runs(self):
        command = f"gh pr merge 5 --match-head-commit {self.reviewed}"
        shown = self.approve(f"timeout 60 {command}")  # as the agent typed it
        self.assertIn(f"What {self.reviewed[:12]} adds to origin/main, as you last fetched it:", shown)
        self.assertIn("RULES.md", shown)
        self.assertIsNone(self.shell(f"cd {self.sh(self.product)} && {command}"))
        self.assertNotIn("adds to", self.approve("gh pr create --title x"))
        git(self.product, "update-ref", "refs/remotes/origin/main", "work")
        self.assertIn("nothing: it is already there", self.approve(command))

    def test_a_merge_that_cannot_be_reviewed_gets_no_receipt(self):
        for command, message in (("gh pr merge 5", "not tied to a commit. Name the reviewed commit"),
                                 (f"glab mr merge 5 --sha {'c' * 40}", "is not in this clone. Fetch it"),
                                 (f"gh pr merge 5 --admin --match-head-commit {self.reviewed}", "run it yourself"),
                                 ("gh pr review 5 --approve", "run it yourself")):
            with self.assertRaisesRegex(ValueError, message):
                self.approve(command)
        git(self.product, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
        with self.assertRaisesRegex(ValueError, "Run `git remote set-head origin --auto`"):
            self.approve(f"gh pr merge 5 --match-head-commit {self.reviewed}")
        self.assertEqual(list(self.state.glob("*.json")), [])


class Portable(Base):
    def test_the_archive_enforces_receipts_without_an_installation(self):
        pyz = cached_zipapp(self.base / "wayslate.pyz")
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
