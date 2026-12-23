"""Real-process tests for the genx host CLI (deterministic fake agent; GENX_REAL_MODEL=1 adds the real model).

The agent is configured through GENX_AGENT_ARGV (host configuration) and still runs only inside the
PreDisplayController. Covers THIS CLI only.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

from tests._env import TemporaryWorkspace

if os.name != "posix":
    raise unittest.SkipTest("GenX host storage requires POSIX fcntl, pwd and owner permissions")

ROOT = Path(__file__).resolve().parents[2] / "clients/genx"
GENX = ROOT / "genx"
CLI = ROOT / "genx_core" / "cli.py"
TOOLS = str(ROOT.parents[1] / "tools")
ECHO = json.dumps([sys.executable, "-I", "-c",
                   "import sys,time;time.sleep(float(sys.argv[2]));print(sys.argv[1])", "{prompt}", "0"])


class GenxHost(unittest.TestCase):
    def setUp(self):
        t = TemporaryWorkspace()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name) / "home"
        self.canary = "CANARY-" + uuid.uuid4().hex
        self.genx("init", "--scope", "sandbox-t")

    def genx(self, *args, agent=ECHO, home=None, check=False):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home.parent), "GENX_HOME": str(home or self.home),
               "GENX_AGENT_ARGV": agent}
        return subprocess.run([sys.executable, str(GENX), *args], env=env, capture_output=True, text=True,
                              timeout=60, stdin=subprocess.DEVNULL)

    def ledger(self):
        repo = self.home / "store.git"
        rev = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "refs/genx/work/sandbox-t/working"]).decode().strip()
        return json.loads(subprocess.check_output(["git", "-C", str(repo), "cat-file", "blob", rev + ":content"]))["entries"]

    def assertWithheld(self, p, code=3):
        self.assertEqual(code, p.returncode, p.stderr)
        self.assertEqual("", p.stdout)
        self.assertNotIn(self.canary, p.stdout + p.stderr)

    # -- required demonstrations ---------------------------------------------------------------
    def test_successful_turn_persists_then_publishes(self):
        p = self.genx("ask", "--decision", "usar sandbox", self.canary)
        self.assertEqual(0, p.returncode, p.stderr)
        self.assertIn(self.canary, p.stdout)
        self.assertIn("persisted", p.stderr)
        self.assertEqual(["usar sandbox"], [e["text"] for e in self.ledger()])
        self.assertEqual(1, len(self.ledger()[0]["answer_sha256"]) // 64)

    def test_turn_without_changes_writes_nothing(self):
        before = self.genx("status").stdout
        p = self.genx("ask", "just a question")
        self.assertEqual(0, p.returncode, p.stderr)
        self.assertIn("unchanged", p.stderr)
        self.assertEqual(before, self.genx("status").stdout)

    def test_concurrent_conflict_withholds_and_preserves_rival(self):
        started = self.home.parent / "agent-started"
        release = self.home.parent / "agent-release"
        script = (
            "from pathlib import Path\n"
            "import sys, time\n"
            "Path(sys.argv[2]).write_text('1', encoding='utf-8')\n"
            "deadline = time.monotonic() + 30\n"
            "while not Path(sys.argv[3]).exists() and time.monotonic() < deadline:\n"
            "    time.sleep(0.05)\n"
            "print(sys.argv[1])\n"
        )
        gated = json.dumps([sys.executable, "-I", "-c", script, "{prompt}", str(started), str(release)])
        slow = subprocess.Popen([sys.executable, str(GENX), "ask", "--note", "turno A", self.canary],
                                env={"PATH": os.environ["PATH"], "HOME": str(self.home.parent), "GENX_HOME": str(self.home),
                                     "GENX_AGENT_ARGV": gated}, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, stdin=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 30
            while not started.exists() and slow.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(started.exists(), "slow agent did not start before deadline")
            rival = self.genx("note", "--decision", "rival")
            self.assertEqual(0, rival.returncode, rival.stderr)
        finally:
            release.write_text("1", encoding="utf-8")
        out, err = slow.communicate(timeout=60)
        self.assertEqual(3, slow.returncode, err)
        self.assertEqual("", out)
        self.assertNotIn(self.canary, out + err)
        self.assertIn("CONFLICT", err)
        self.assertEqual(["rival"], [e["text"] for e in self.ledger()])  # turn A wrote nothing

    def test_partial_write_is_withheld_journaled_and_reconciled(self):
        self.assertEqual(0, self.genx("grant", "seat", "off").returncode)
        p = self.genx("ask", "--decision", "P1", "--prefer", "one line", self.canary)
        self.assertWithheld(p)
        self.assertIn("PARTIAL WRITE", p.stderr)
        self.assertEqual(["P1"], [e["text"] for e in self.ledger()])  # work verified-persisted
        self.assertIn("pending_reconcile=yes", self.genx("status").stdout)
        still = self.genx("reconcile")
        self.assertEqual(3, still.returncode)
        self.assertIn("pending_reconcile=yes", self.genx("status").stdout)  # not lost
        self.genx("grant", "seat", "on")
        done = self.genx("reconcile")
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertIn("pending_reconcile=no", self.genx("status").stdout)
        self.assertIn("nothing pending", self.genx("reconcile").stdout)
        self.assertEqual(["P1"], [e["text"] for e in self.ledger()])  # no duplicate work entry
        self.assertIn("one line", self.genx("ask", "x").stdout)  # preference visible in a fresh process

    def test_context_is_recovered_in_a_new_process(self):
        self.genx("note", "--decision", "D-one", "--next", "N-two")
        p = self.genx("ask", "question")
        self.assertEqual(0, p.returncode, p.stderr)
        self.assertIn("[decision] D-one", p.stdout)
        self.assertIn("[next_action] N-two", p.stdout)

    # -- authority guards ----------------------------------------------------------------------
    def test_agent_failure_message_points_at_the_agent_without_leaking(self):
        bad = json.dumps([sys.executable, "-I", "-c", "import sys; print(sys.argv[1]); raise SystemExit(5)", "{prompt}"])
        p = self.genx("ask", self.canary, agent=bad)
        self.assertWithheld(p)
        self.assertIn("unavailable agent", p.stderr)

    def test_scope_guard_rejects_real_task_ids(self):
        for bad in ("11208", "task-11208", "sandbox-", "Sandbox-x", "sandbox-../x"):
            p = self.genx("init", "--scope", bad, home=self.home.parent / ("h-" + str(abs(hash(bad)))))
            self.assertEqual(2, p.returncode, bad)
        p = self.genx("ask", "--scope", "sandbox-other", "q")
        self.assertEqual(2, p.returncode)

    def test_state_directory_must_be_private(self):
        os.chmod(self.home, 0o755)
        p = self.genx("ask", "q")
        self.assertEqual(2, p.returncode)
        self.assertNotIn("q\n", p.stdout)

    def test_refusal_hints_match_the_cause(self):
        os.chmod(self.home, 0o755)
        p = self.genx("status")
        self.assertIn("chmod 700", p.stderr)
        self.assertNotIn("genx init --scope", p.stderr)  # init would only fail with "already initialised"
        os.chmod(self.home, 0o700)
        g = json.loads((self.home / "grants.json").read_text())
        g["operator"] = "someone-else"
        (self.home / "grants.json").write_text(json.dumps(g))
        p = self.genx("status")
        self.assertIn("another account", p.stderr)
        p = self.genx("status", home=self.home.parent / "never-initialised")
        self.assertIn("genx init --scope", p.stderr)

    def test_operator_identity_mismatch_is_refused(self):
        g = json.loads((self.home / "grants.json").read_text())
        g["uid"] += 1
        (self.home / "grants.json").write_text(json.dumps(g))
        p = self.genx("ask", "q")
        self.assertEqual(2, p.returncode)
        self.assertEqual("", p.stdout)

    def test_accepted_baseline_is_never_writable(self):
        sys.path.insert(0, str(ROOT))
        sys.path.insert(0, TOOLS)
        from genx_core import host_store
        import response_checkpoint as rc
        st = host_store.HostStore(self.home, rc)
        acc, wrk, seat = st.resources("sandbox-t")
        name = st.operator
        self.assertFalse(st.authorize(acc, name, "op-xxxxxxxx"))
        self.assertTrue(st.authorize(wrk, name, "op-xxxxxxxx"))
        self.assertFalse(st.authorize(wrk, "someone-else", "op-xxxxxxxx"))
        self.assertFalse(st.authorize(rc.Resource("work", "sandbox-zzz", "working"), name, "op-xxxxxxxx"))

    def test_answer_built_on_stale_context_is_withheld(self):
        """The prompt was built from revision R; if the verified baseline at checkpoint differs, withhold."""
        import io, contextlib
        os.environ["GENX_HOME"] = str(self.home)
        os.environ["GENX_AGENT_ARGV"] = ECHO
        sys.path.insert(0, str(ROOT))
        from genx_core import cli as mod
        ctx = mod.Ctx("sandbox-t")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            res = mod.controlled_turn(ctx, agent_argv=mod.model_argv(self.canary), work_texts={"decision": ["x"]},
                                      seat_texts=[], prompt_revision="0" * 40)
        self.assertFalse(res["published"])
        self.assertEqual("", out.getvalue())
        self.assertNotIn(self.canary, out.getvalue() + err.getvalue() + json.dumps(res))
        self.assertEqual([], self.ledger())

    def test_partial_publication_has_its_own_exit_code_and_keeps_the_checkpoint(self):
        big = json.dumps([sys.executable, "-I", "-c", "print('x'*300000)", "{prompt}"])
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home.parent), "GENX_HOME": str(self.home),
               "GENX_AGENT_ARGV": big}
        p = subprocess.Popen([sys.executable, str(GENX), "ask", "--decision", "PP", "q"], env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL)
        p.stdout.read(5)
        p.stdout.close()  # the reader goes away mid-publication
        err = p.stderr.read()
        p.stderr.close()
        self.assertEqual(4, p.wait(timeout=60), err)
        self.assertIn("checkpoint was persisted", err)
        self.assertEqual(["PP"], [e["text"] for e in self.ledger()])

    def test_reconcile_after_partial_publication_does_not_duplicate_the_seat_write(self):
        self.genx("grant", "seat", "off")
        self.assertWithheld(self.genx("ask", "--decision", "R1", "--prefer", "pref-1", self.canary))
        self.genx("grant", "seat", "on")
        big = json.dumps([sys.executable, "-I", "-c", "print('x'*300000)", "{prompt}"])
        # reconcile's own message is tiny, so force the sink failure through a closed stdout instead
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home.parent), "GENX_HOME": str(self.home)}
        p = subprocess.Popen([sys.executable, str(GENX), "reconcile"], env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL)
        p.stdout.close()
        p.communicate(timeout=60)
        self.assertEqual(4, p.returncode)  # sink failed after the checkpoint; never 120
        self.assertIn("pending_reconcile=no", self.genx("status").stdout)
        again = self.genx("ask", "preferencias")
        self.assertEqual(1, again.stdout.count("pref-1"))

    def test_unknown_adapter_is_refused(self):
        env = {"PATH": os.environ["PATH"], "HOME": str(self.home.parent), "GENX_HOME": str(self.home),
               "GENX_ADAPTER": "nope"}
        p = subprocess.run([sys.executable, str(GENX), "ask", "q"], env=env, capture_output=True, text=True, timeout=60,
                           stdin=subprocess.DEVNULL)
        self.assertEqual(2, p.returncode)
        self.assertEqual("", p.stdout)

    def test_claude_adapter_builds_a_toolless_settings_free_argv(self):
        sys.path.insert(0, str(ROOT))
        from adapters import claude_code
        a = claude_code.argv("GenX prompt")
        self.assertEqual(["claude", "-p", "GenX prompt"], a[:3])  # prompt before any variadic flag
        for flag in ("--tools", "--setting-sources", "--disable-slash-commands", "--no-session-persistence"):
            self.assertIn(flag, a)
        self.assertEqual("", a[a.index("--tools") + 1])
        self.assertEqual("", a[a.index("--setting-sources") + 1])

    def test_only_one_code_path_reaches_the_user_and_it_is_the_controller(self):
        src = CLI.read_text()
        self.assertEqual(1, len(re.findall(r"\.run_turn\(", src)))
        self.assertNotIn("run_agent_process", src)          # agent only via the controller
        self.assertNotIn("subprocess.run([\"claude\"", src)

    @unittest.skipUnless(os.environ.get("GENX_REAL_MODEL") == "1", "real model run is opt-in")
    def test_real_model_turn(self):
        env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "GENX_HOME": str(self.home)}
        p = subprocess.run([sys.executable, str(GENX), "ask", "--note", f"code {self.canary}",
                            "Reply with only the session code."], env=env, capture_output=True, text=True,
                           timeout=200, stdin=subprocess.DEVNULL)
        self.assertEqual(0, p.returncode, p.stderr)
        self.assertIn(self.canary, p.stdout)


if __name__ == "__main__":
    unittest.main()
