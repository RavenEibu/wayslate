"""Rules that reach an AI by a file, by a file that the person names, or by a text that they paste, and rules that retire."""
import json
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

from tests.test_closed_loop_rules import BEGIN, Base

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / "tools")]
from wayslate import hook_clients, mcp_policy, mcp_tools, rule_blocks, standing_rules  # noqa: E402

GOOSE = "AppData/Roaming/Block/goose/config" if os.name == "nt" else ".config/goose"
# client -> (a folder that shows it is installed, its rules file), both below the account
FILES = {
    "amp": (".config/amp", ".config/amp/AGENTS.md"), "cline": (".cline", ".agents/AGENTS.md"),
    "continue": (".continue", ".continue/rules/wayslate.md"), "crush": (".config/crush", ".config/crush/CRUSH.md"),
    "devin": (".devin", ".devin/global_rules.md"), "factory": (".factory", ".factory/AGENTS.md"),
    "goose": (GOOSE, f"{GOOSE}/AGENTS.md"), "junie": (".junie", ".junie/AGENTS.md"),
    "kilo": (".config/kilo", ".config/kilo/AGENTS.md"), "kiro": (".kiro", ".kiro/steering/AGENTS.md"),
    "pi": (".pi/agent", ".pi/agent/AGENTS.md"), "qwen": (".qwen", ".qwen/QWEN.md"), "roo": (".roo", ".roo/rules/wayslate.md"),
    "warp": (".warp", ".agents/AGENTS.md"),
}


class Copies(Base):
    def text(self, path):
        return (self.account / path).read_text(encoding="utf-8")

    def user_file(self):
        return self.home / "rules/user.md"


class ClientsThatOnlyGetRules(Copies):
    def test_each_one_gets_the_rules_in_its_own_file_and_no_skills(self):
        for folder, _ in FILES.values():
            (self.account / folder).mkdir(parents=True)
        self.user_rule("Use metric units")
        out = self.cli("sync", "--rules").stdout
        for name, (_, file) in FILES.items():
            self.assertEqual(self.text(file).count(BEGIN), 1, name)
            self.assertIn("- Use metric units", self.text(file), name)
        self.assertIn("cline, warp: rules wrote", out)  # one file, one copy
        self.assertEqual([path for path in self.account.rglob("skills")], [])
        self.cli("sync", "--rules", "--unsync", "--only", "cline")
        self.assertIn(BEGIN, self.text(".agents/AGENTS.md"))  # Warp still reads it
        self.cli("sync", "--rules", "--unsync")
        self.assertFalse((self.account / ".agents/AGENTS.md").exists())
        self.assertEqual(self.receipt(), {})

    def test_the_folder_that_a_variable_names(self):
        (self.account / "elsewhere").mkdir()
        self.env["PI_CODING_AGENT_DIR"] = str(self.account / "elsewhere")
        self.cli("sync", "--rules")
        self.assertIn(BEGIN, self.text("elsewhere/AGENTS.md"))

    def test_zed_has_a_folder_of_its_own_on_windows(self):
        (self.account / ".config/zed").mkdir(parents=True)
        self.cli("sync", "--rules")
        self.assertIn(BEGIN, self.text("AppData/Roaming/Zed/AGENTS.md" if os.name == "nt" else ".config/zed/AGENTS.md"))

    def test_goose_has_a_folder_of_its_own_on_windows(self):
        with mock.patch.dict(os.environ, self.env, clear=True), mock.patch.object(hook_clients, "os", mock.Mock(wraps=os, name="nt")) as system:
            system.name, system.environ = "nt", os.environ
            self.assertEqual(hook_clients.goose_folder().parts[-3:], ("Block", "goose", "config"))

    def test_without_rules_the_command_says_what_is_missing(self):
        (self.account / ".qwen").mkdir()
        self.assertIn("Add --rules", self.cli("sync", "--only", "qwen").stdout)
        self.assertNotIn("Add --rules", self.cli("sync").stdout)

    def test_a_client_of_your_own_needs_a_rules_file_or_a_skills_folder(self):
        self.configure(f"[providers.mine]\nrules_file = {json.dumps(str(self.account / 'mine/RULES.md'))}\n")
        self.cli("sync", "--rules")
        self.assertIn(BEGIN, self.text("mine/RULES.md"))
        self.configure("[providers.mine]\nsession_log_dirs = []\n")
        self.assertIn("requires a skills_dir or a rules_file", self.cli("sync", code=1).stderr)

    def test_devin_warns_before_it_hides_the_older_file(self):
        (self.account / ".devin").mkdir()
        self.put(self.account / ".windsurf/global_rules.md", "Mine\n")
        self.assertIn("stops reading ~/.windsurf/global_rules.md", self.cli("sync", "--rules").stderr)
        self.assertNotIn("stops reading", self.cli("sync", "--rules").stderr)


class AnyOtherFile(Copies):
    def test_it_is_kept_up_to_date_like_the_others(self):
        target = self.put(self.account / "notes/agent.md", "My own line\r\n")
        self.user_rule("Use metric units")
        self.assertIn("would write", self.cli("sync", "--rules", "--to", target, "--dry-run").stdout)
        self.assertEqual(target.read_bytes(), b"My own line\r\n")
        self.cli("sync", "--rules", "--to", target)
        self.user_rule("Cite sources")
        self.assertIn("- Cite sources\r\n", target.read_bytes().decode())
        (self.account / ".qwen").mkdir()
        self.cli("sync", "--rules")
        self.cli("sync", "--rules", "--unsync", "--to", target)
        self.assertEqual(target.read_bytes(), b"My own line\r\n")
        self.assertIn(BEGIN, self.text(".qwen/QWEN.md"))

    def test_a_file_that_a_client_reads_too_keeps_the_copy_of_that_client(self):
        (self.account / ".qwen").mkdir()
        self.cli("sync", "--rules")
        target = self.account / ".qwen/QWEN.md"
        self.cli("sync", "--rules", "--to", target)
        self.assertIn("still used by qwen", self.cli("sync", "--rules", "--unsync", "--to", target).stdout)
        self.assertIn(BEGIN, target.read_text(encoding="utf-8"))

    def test_what_it_refuses(self):
        target = self.account / "agent.md"
        for words, problem in ((("--to", target), "--to goes with --rules"),
                               (("--rules", "--to", target, "--only", "claude"), "does not go with --only"),
                               (("--rules", "--to", self.account / "none/agent.md"), "does not exist"),
                               (("--rules", "--unsync", "--to", target), "has no copy")):
            self.assertIn(problem, self.cli("sync", *words, code=1).stderr)
        self.assertFalse(target.exists())

    def test_the_source_of_the_rules_and_settings_are_no_place_for_a_copy(self):
        settings = self.put(self.account / "app/settings.JSON", "{}\n")
        self.user_rule("Use metric units")
        source = self.user_file().read_bytes()
        for target, problem in ((self.user_file(), "inside your Wayslate home"), (self.home / "notes.md", "inside your Wayslate home"),
                                (self.home / "config/providers.toml", "inside your Wayslate home"), (settings, "holds settings"),
                                (self.account / ".aider.conf.yml", "holds settings")):
            self.assertIn(problem, self.cli("sync", "--rules", "--to", target, code=1).stderr)
        self.assertEqual((self.user_file().read_bytes(), settings.read_bytes()), (source, b"{}\n"))
        self.assertFalse((self.home / "notes.md").exists())
        link = self.account / "link.md"
        try:
            link.symlink_to(self.user_file())
        except OSError:
            self.skipTest("this account cannot make symbolic links")
        self.assertIn("inside your Wayslate home", self.cli("sync", "--rules", "--to", link, "--follow-links", code=1).stderr)
        self.assertEqual(self.user_file().read_bytes(), source)

    def test_a_plain_sync_brings_it_up_to_date_too(self):
        target = self.put(self.account / "notes/agent.md", "Mine\n")
        self.cli("sync", "--rules", "--to", target)
        self.put(self.user_file(), "- Edited by hand\n")
        self.assertIn("outdated", self.cli("rules", "copies", code=1).stdout)
        self.cli("sync", "--rules")
        self.assertIn("- Edited by hand", target.read_text(encoding="utf-8"))
        self.cli("rules", "copies")
        target.write_text("Mine\n", encoding="utf-8")
        self.cli("sync", "--rules")
        self.assertIn("- Edited by hand", target.read_text(encoding="utf-8"))
        target.unlink()
        target.parent.rmdir()
        self.assertIn(f"--unsync --to {target}", self.cli("sync", "--rules", code=1).stderr)
        self.assertFalse(target.parent.exists())
        self.cli("sync", "--rules", "--unsync", "--to", target)
        self.assertEqual(self.receipt(), {})


class OneText(Copies):
    def test_it_has_the_core_rules_and_then_yours(self):
        self.user_rule("Use metric units")
        done = self.cli("rules", "export")
        self.assertEqual(done.stderr, "")
        self.assertLess(done.stdout.index("## Core rules"), done.stdout.index("## My rules\n- Use metric units"))
        self.assertNotIn("Personal standing rules approved by you", done.stdout)
        self.assertIn(rule_blocks.stamp(self.home), done.stdout)
        self.assertFalse((self.home / ".wayslate-state/pasted-rules.json").exists())

    def test_a_limit_holds_for_bytes_and_keeps_the_newest_rules(self):
        for number in range(30):
            self.user_rule(f"Regla número {number}: usá siempre el año completo en las fechas")
        done = self.cli("rules", "export", "--limit", "1900")
        self.assertLessEqual(len(done.stdout.encode("utf-8")), 1900)
        self.assertIn("Regla número 29", done.stdout)
        self.assertNotIn("Regla número 0:", done.stdout)
        self.assertIn("Not all my rules fit here", done.stdout)
        self.assertRegex(done.stderr, r"warning: \d+ of your older rules did not fit in 1900 characters")
        self.assertIn("the core rules alone need", self.cli("rules", "export", "--limit", "300", code=1).stderr)

    def test_the_rules_of_a_project_go_along(self):
        work = self.base / "atlas"
        self.cli("start", work, "--yes", "--no-sync")
        self.cli("rules", "add", "Keep the atlas in one volume", "--workspace", work, "--yes")
        done = self.cli("rules", "export", "--workspace", work)
        self.assertIn("## Project rules", done.stdout)
        self.assertIn("- Keep the atlas in one volume", done.stdout)
        self.assertRegex(done.stdout, r"stamp rules-[0-9a-f]{8} \+ project-[0-9a-f]{8}\)")
        self.assertNotIn("atlas", self.cli("rules", "export").stdout)
        self.cli("rules", "export", "--workspace", work, "--for", "a chat")
        self.cli("rules", "copies")
        self.cli("rules", "add", "Print the atlas on Friday", "--workspace", work, "--yes")
        self.assertIn("old: a chat", self.cli("rules", "copies", code=1).stdout)

    def test_a_suspected_secret_stops_it(self):
        self.put(self.user_file(), "- The key is AKIA" + "IOSFODNN7EXAMPLE\n")
        done = self.cli("rules", "export", "--for", "a chat", code=1)
        self.assertEqual(done.stdout, "")
        self.assertIn("may contain a secret", done.stderr)
        self.assertIn("No file has a copy", self.cli("rules", "copies").stdout)

    def test_a_file_to_attach_is_not_replaced_by_surprise(self):
        target = self.base / "rules.txt"
        self.assertEqual(self.cli("rules", "export", "--output", target).stdout, "")
        self.assertIn("## Core rules", target.read_text(encoding="utf-8"))
        self.assertIn("exists already", self.cli("rules", "export", "--output", target, code=1).stderr)
        self.cli("rules", "export", "--output", target, "--force")


class WhichCopiesAreOld(Copies):
    def test_a_pasted_copy_is_old_once_a_rule_changes(self):
        self.user_rule("Use metric units")
        self.cli("rules", "export", "--for", "Chat on my phone", "--limit", "5000")
        self.assertIn("current: Chat on my phone", self.cli("rules", "copies").stdout)
        said = self.cli("rules", "add", "Cite sources", "--global", "--yes").stdout
        self.assertIn('wayslate rules export --for "Chat on my phone"', said)
        self.assertIn("old: Chat on my phone", self.cli("rules", "copies", code=1).stdout)
        self.cli("rules", "export", "--for", "Chat on my phone")
        record = json.loads((self.home / ".wayslate-state/pasted-rules.json").read_text(encoding="utf-8"))
        self.assertEqual(record["places"]["Chat on my phone"]["limit"], 5000)  # it remembers the place
        self.cli("rules", "copies")
        self.cli("rules", "copies", "--forget", "Chat on my phone")
        self.assertNotIn("Pasted by you", self.cli("rules", "copies").stdout)
        self.assertIn("no pasted copy", self.cli("rules", "copies", "--forget", "Chat on my phone", code=1).stderr)
        self.assertIn("short name", self.cli("rules", "export", "--for", "two\nlines", code=1).stderr)

    def test_a_file_that_nobody_updated_or_that_somebody_edited(self):
        for folder in (".qwen", ".junie", ".roo"):
            (self.account / folder).mkdir()
        self.user_rule("Use metric units")
        self.cli("sync", "--rules")
        self.assertEqual({item["state"] for item in json.loads(self.cli("rules", "copies", "--json").stdout)["files"]}, {"current"})
        self.put(self.user_file(), self.user_file().read_bytes() + b"- Typed by hand\n")
        edited = self.account / ".junie/AGENTS.md"
        self.put(edited, edited.read_bytes().replace(b"metric", b"imperial"))
        (self.account / ".roo/rules/wayslate.md").unlink()
        found = json.loads(self.cli("rules", "copies", "--json", code=1).stdout)["files"]
        self.assertEqual({Path(item["file"]).parts[-2:][0]: item["state"] for item in found},
                         {".qwen": "outdated", ".junie": "changed outside Wayslate", "rules": "removed"})
        doctor = self.cli("doctor", "--home").stdout
        self.assertEqual(doctor.count("RULE_COPY_BEHIND"), 3, doctor)
        self.assertIn("3 copies of the person's rules for other AI clients are behind", self.cli("rules", "reload", "--limit", "6000").stdout)
        self.assertNotIn("behind", self.cli("rules", "reload", "--event", "compact", "--limit", "6000").stdout)

    def test_an_edit_that_changes_no_rule_makes_no_copy_old(self):
        self.user_rule("Use metric units")
        before = rule_blocks.stamp(self.home)
        self.put(self.user_file(), b"\xef\xbb\xbf" + self.user_file().read_bytes().replace(b"\n", b"\r\n") + b"\r\n\r\n")
        self.assertEqual(rule_blocks.stamp(self.home), before)

    def test_a_damaged_record_is_named_and_kept(self):
        path = self.put(self.home / ".wayslate-state/pasted-rules.json", "{}")
        self.assertIn("invalid record of pasted rules", self.cli("rules", "copies", code=1).stderr)
        self.assertIn("RULE_COPIES_UNVERIFIED", self.cli("doctor", "--home").stdout)
        self.assertIn("saved:", self.cli("rules", "add", "Cite sources", "--global", "--yes").stdout)
        self.assertEqual(path.read_text(encoding="utf-8"), "{}")

    def test_the_server_gives_the_same_stamp_except_to_a_shared_client(self):
        with mock.patch.dict(os.environ, self.env, clear=True):
            answer = json.loads(mcp_tools.call_tool("wayslate_rules_list", {})["content"][0]["text"])
            self.assertEqual(answer["stamp"], rule_blocks.stamp(self.home))
            self.addCleanup(mcp_policy.set_policy)
            mcp_policy.set_policy(shared_only=True)
            self.assertNotIn("stamp", json.loads(mcp_tools.call_tool("wayslate_rules_list", {})["content"][0]["text"]))


class RetiredRules(Copies):
    def test_it_leaves_the_file_every_copy_and_a_commit(self):
        (self.account / ".qwen").mkdir()
        self.cli("sync", "--rules")
        kept = self.user_file().read_bytes()
        self.user_rule("Use metric units")
        self.assertIn("metric", self.text(".qwen/QWEN.md"))
        self.cli("rules", "remove", "use  METRIC units.", "--global", "--yes")
        self.assertEqual(self.user_file().read_bytes().rstrip(), kept.rstrip())
        self.assertNotIn("metric", self.text(".qwen/QWEN.md"))
        self.assertEqual(self.git("log", "-1", "--format=%s"), "rules: remove a user rule")
        self.assertEqual(self.git("status", "--porcelain", "rules"), "")
        self.user_rule("Use metric units")  # and back
        self.assertIn("- Use metric units", self.text(".qwen/QWEN.md"))

    def test_a_rule_goes_whole_and_the_rest_keeps_its_bytes(self):
        before, rule, after = b"\xef\xbb\xbf# Mine\r\n\r\n- First\r\n", b"- Second\r\n  goes on\r\n\r\n  - with a part\r\n", b"- Third\r\n\r\nA paragraph\r\n"
        for asked in ("Second", "- Second goes on - with a part"):
            self.put(self.user_file(), before + rule + after)
            self.assertIn("goes on", self.cli("rules", "remove", asked, "--global", "--yes").stdout)  # the person sees all of it
            self.assertEqual(self.user_file().read_bytes(), before + after)

    def test_a_line_below_without_an_indent_goes_with_its_rule(self):
        (self.account / ".qwen").mkdir()
        self.put(self.user_file(), "- Always answer in\nmetric units\n- Second\n")
        self.cli("sync", "--rules")
        self.assertIn("metric units", self.text(".qwen/QWEN.md"))
        self.assertIn("metric units", self.cli("rules", "remove", "Always answer in", "--global", "--yes").stdout)
        self.assertEqual(self.user_file().read_text(encoding="utf-8"), "- Second\n")
        self.assertNotIn("metric units", self.text(".qwen/QWEN.md"))

    def test_a_paragraph_is_a_rule_too(self):
        self.put(self.user_file(), "# Mine\n\nCite the source\nof every figure.\n\n- Second\n")
        self.cli("rules", "remove", "Cite the source of every figure", "--global", "--yes")
        self.assertEqual(self.user_file().read_text(encoding="utf-8"), "# Mine\n\n\n- Second\n")

    def test_what_goes_is_one_rule_of_the_copies_and_nothing_else(self):
        text = ("# Mine\n\n- One\ngoes on\n\n  and on\n- Two\n\nA paragraph\n- Three\n\n```\n- An example\n```\nafter it\n\n## More\n1. Four\n"
                "   - with a part\n\nLast words\n")
        rules = rule_blocks.split_rules(text)
        self.assertEqual(len(rules), 7)
        for ending in ("\n", "\r\n"):
            path = self.put(self.base / "rules.md", text.replace("\n", ending).encode())
            for position, (_, rule) in enumerate(rules):
                left = standing_rules._without(path, " ".join(rule.split()))[1].decode()
                self.assertEqual(rule_blocks.split_rules(left), rules[:position] + rules[position + 1:], rule)

    def test_a_copy_that_somebody_edited_says_how_to_get_out(self):
        (self.account / ".qwen").mkdir()
        self.user_rule("Use metric units")
        self.cli("sync", "--rules")
        path = self.account / ".qwen/QWEN.md"
        path.write_text("Mine\n\n" + self.text(".qwen/QWEN.md").replace("metric units", "metric units, always"), encoding="utf-8")
        edited = path.read_bytes()
        self.assertIn("still hold a rule that you retired", self.cli("rules", "remove", "Use metric units", "--global", "--yes").stderr)
        for words in (("sync", "--rules"), ("sync", "--rules", "--unsync")):
            message = self.cli(*words, code=1).stderr
            self.assertIn(f"delete everything from `{BEGIN}`", message)
            self.assertEqual(path.read_bytes(), edited)
        path.write_text(edited.decode().split(BEGIN)[0], encoding="utf-8")  # what the message says
        self.cli("sync", "--rules")
        self.assertIn("Mine\n", self.text(".qwen/QWEN.md"))
        self.assertNotIn("metric", self.text(".qwen/QWEN.md"))
        self.cli("rules", "copies")

    def test_what_it_refuses(self):
        text = "- Twice\n- Twice\n\nA paragraph\n\n```\n- An example\n```\n- One\n  - inside\n"
        self.put(self.user_file(), text)
        for asked, problem in (("Twice", "2 times"), ("inside", "not a rule of its own"), ("An example", "not a rule of its own"),
                               ("Unknown", "not a rule of its own"), ("- ", "name the rule")):
            self.assertIn(problem, self.cli("rules", "remove", asked, "--global", "--yes", code=1).stderr)
        self.assertIn("pass --yes once they agree", self.cli("rules", "remove", "One", "--global", code=1).stderr)
        self.assertEqual(self.user_file().read_text(encoding="utf-8"), text)

    def test_a_project_and_a_team(self):
        work = self.base / "atlas"
        self.cli("start", work, "--yes", "--no-sync")
        self.cli("rules", "add", "Keep one volume", "--workspace", work, "--yes")
        self.assertIn("(not committed)", self.cli("rules", "remove", "Keep one volume", "--workspace", work, "--yes").stdout)
        self.assertNotIn("Keep one volume", (work / "RULES.md").read_text(encoding="utf-8"))
        self.put(work / "RULES.md", "# Rules\n\n- Shared\n")
        self.put(work / "deployment.json", '{"mode": "GIT_REVIEWED_TEAM"}\n')
        self.assertIn("only after a review", self.cli("rules", "remove", "Shared", "--workspace", work, "--yes", code=1).stderr)
        self.assertIn("- Shared", (work / "RULES.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
