"""The invariant floor, automatic triggers with opt-out, and the surfaces that carry them."""
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
import unittest
from contextlib import redirect_stderr
from io import StringIO
from itertools import combinations
from pathlib import Path
from unittest.mock import patch

from tests._env import TemporaryWorkspace, isolated_env

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
SKILLS = ROOT / "modules/skills-learning/skills"
sys.path.insert(0, str(ROOT / "tools"))

import build_skills_index  # noqa: E402
from context_doctor import diagnose, diagnose_home  # noqa: E402
from wayslate import floor, review, rule_blocks, sync  # noqa: E402
from wayslate.skills import description, session_events  # noqa: E402

EXPECTED_TRIGGERS = {
    "epistemic-reconcile", "learn", "skill-forge", "improve", "agent-retro", "plan-change", "review-change",
    "privacy-gate", "diagnose", "unblock-handoff", "handoff", "audit"}


def full_description(name):
    text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
    return re.search(r"^description: (.+)$", text, re.M)[1]


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryWorkspace())).resolve()
        self.env = isolated_env(self.base)
        self.home = Path(self.env["WAYSLATE_HOME"])
        self.account = Path(self.env["HOME"])
        (self.home / "config/providers.toml").write_text("", encoding="utf-8")

    def cli(self, *args, code=0, cwd=None):
        result = subprocess.run([sys.executable, str(BIN), *map(str, args)], input="", cwd=cwd or self.base,
                                env=self.env, text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.home), *args], env=self.env, check=True, text=True,
                              encoding="utf-8", capture_output=True).stdout

    def put(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
        return path

    def link(self, path, target):
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            path.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        return path


class Floor(Base):
    def test_floor_is_complete_compact_and_repeatable(self):
        text = floor.render(root=self.home)
        self.assertEqual(text, floor.render(root=self.home))
        self.assertLessEqual(len(text.encode()), 1_200)
        self.assertLessEqual(len(text.encode()) / 4, 300)
        headings = re.findall(r"^## (\d+)\.", (ROOT / "core/CORE_RULES.md").read_text(encoding="utf-8"), re.M)
        self.assertEqual(re.findall(r"^(\d+)\. ", text, re.M), headings)
        self.assertEqual(set(floor.SKILLS), EXPECTED_TRIGGERS)
        for skill in EXPECTED_TRIGGERS:
            self.assertIn(f"`{skill}`", text)
            self.assertTrue((SKILLS / skill / "SKILL.md").is_file(), skill)
            frontmatter = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8").split("\n---\n")[0]
            self.assertNotIn("disable-model-invocation", frontmatter, skill)
        self.assertIn("## Automatic triggers", text)
        self.assertIn("Seen once:", text)
        self.assertIn("needs a human yes", text)

    def test_every_opt_out_combination_keeps_the_rules_and_the_limit(self):
        rules = floor.render(disabled=()).split(floor.TRIGGERS_HEADING)[0]
        for count in range(len(floor.SKILLS) + 1):
            for disabled in combinations(floor.SKILLS, count):
                text = floor.render(disabled=set(disabled))
                self.assertLessEqual(len(text.encode()), floor.MAX_BYTES, disabled)
                self.assertTrue(text.startswith(rules))
                self.assertIn(floor.BOUNDARY, text)
                for skill in disabled:
                    self.assertNotIn(f": `{skill}`", text)

    def test_opt_out_sources_add_up(self):
        workspace = self.base / "ws"
        self.assertEqual(floor.disabled_triggers(workspace, self.home), frozenset())
        config = self.home / floor.CONFIG_FILE
        self.put(config, '[autonomy]\ndisabled_triggers = ["agent-retro", "`Audit`"]\n')
        self.put(workspace / "CONTEXT.toml", '[autonomy]\ndisabled_triggers = ["skill-forge"]\n')
        self.assertEqual(floor.disabled_triggers(root=self.home), {"agent-retro", "audit"})
        self.assertEqual(floor.disabled_triggers(workspace, self.home), {"agent-retro", "audit", "skill-forge"})
        text = floor.render(workspace, root=self.home)
        self.assertIn("off, run only on request: skill-forge, agent-retro, audit", text)
        self.assertNotIn("Seen once:", text)
        self.assertIn("`epistemic-reconcile`, `learn`", text)
        for contents, expected in (
            ('disabled_triggers = ["improve"]\n', {"improve"}),
            ("[learning]\nauto_triggers = false\n", floor.LEARNING),
            ("[learning]\nauto_triggers = true\n", set()),
            ('[learning]\nauto_triggers = ["learn"]\n', floor.LEARNING - {"learn"}),
        ):
            self.put(config, contents)
            self.assertEqual(floor.disabled_triggers(root=self.home), expected, contents)

    def test_mistakes_never_turn_anything_off_silently(self):
        config = self.home / floor.CONFIG_FILE
        for contents in ("broken = [", '[autonomy]\ndisabled_triggers = "audit"\n', "autonomy = 3\n",
                         '[learning]\nauto_triggers = "no"\n', "learning = 1\n",
                         '[autonomy]\ndisabled_triggers = ["CORE_RULES", "#7", "user-rules"]\n'):
            self.put(config, contents)
            with redirect_stderr(StringIO()) as errors:
                self.assertEqual(floor.disabled_triggers(root=self.home), frozenset(), contents)
            self.assertIn("warning:", errors.getvalue(), contents)

    def test_rules_list_shows_the_triggers_in_effect(self):
        self.cli("init-home", "--no-seed")
        workspace = self.put(self.base / "ws/CONTEXT.toml", '[autonomy]\ndisabled_triggers = ["audit"]\n').parent
        output = self.cli("rules", "list", "--workspace", workspace).stdout
        self.assertIn("=== Automatic triggers", output)
        self.assertIn("off, run only on request: audit", output)
        self.assertNotIn("off, run only", self.cli("rules", "list", "--global").stdout)


class Bootstrap(Base):
    def test_template_carries_the_shared_section_and_the_rules_route(self):
        template = (ROOT / "core/AI_BOOTSTRAP.template.md").read_text(encoding="utf-8")
        self.assertIn(floor.bootstrap_section(), template)
        self.assertLess(len(template.encode()), 5_500)
        for text in ("wayslate rules list", "$WAYSLATE_HOME/rules/core.md", "$WAYSLATE_HOME/rules/user.md",
                     "After context compaction"):
            self.assertIn(text, template)

    def test_new_project_survives_compaction_and_holds_no_machine_paths(self):
        project = self.base / "garden"
        self.cli("start", project, "--yes", "--no-sync")
        claude = (project / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("@AI_BOOTSTRAP.md", claude.splitlines())
        text = (project / "AI_BOOTSTRAP.md").read_text(encoding="utf-8")
        self.assertIn("## Automatic triggers", text)
        self.assertIn("Seen once:", text)
        for name in ("AI_BOOTSTRAP.md", "CLAUDE.md", "AGENTS.md", "GEMINI.md", "RULES.md"):
            self.assertNotIn(str(self.base), (project / name).read_text(encoding="utf-8"))
        # The opt-out tables are valid in the routing registry.
        with (project / "CONTEXT.toml").open("a", encoding="utf-8") as stream:
            stream.write('\n[autonomy]\ndisabled_triggers = ["audit"]\n')
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", project).stdout)
        self.assertIn("0 findings", self.cli("doctor", project).stdout)
        self.assertIn("ROUTING_CHECK=PASS", self.cli("route", "--check", cwd=project).stdout)

    def test_adopting_an_older_bootstrap_adds_the_triggers_once(self):
        old = "# Older bootstrap\n\nStart in `MODE = AUDIT`. EVIDENCE != AUTHORIZATION\n"
        project = self.put(self.base / "old/AI_BOOTSTRAP.md", old).parent
        self.put(project / "CONTEXT.md", "# State\n")
        self.cli("start", project, "--yes", "--no-sync")
        text = (project / "AI_BOOTSTRAP.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith(old))
        self.assertEqual(text.count("## Automatic triggers"), 1)
        self.assertIn(floor.bootstrap_section("CONTEXT.md"), text)
        self.assertIn("wayslate rules list", text)
        (project / "CONTEXT.toml").unlink()
        self.cli("start", project, "--yes", "--no-sync")
        self.assertEqual((project / "AI_BOOTSTRAP.md").read_text(encoding="utf-8"), text)

    def test_home_gets_the_loop_and_an_inactive_opt_out_example(self):
        self.cli("init-home")
        self.assertEqual((self.home / "rules/proactive-loop.md").read_bytes(),
                         (ROOT / "core/PROACTIVE_LOOP.md").read_bytes())
        self.assertEqual(tomllib.loads((self.home / floor.CONFIG_FILE).read_text(encoding="utf-8")), {})
        self.assertIn(floor.CONFIG_FILE, self.git("ls-files"))
        self.assertIn("rules/proactive-loop.md", self.git("ls-files"))

    def test_core_docs_name_the_learning_skills_and_the_counter(self):
        for name in ("CORE_RULES", "PROACTIVE_LOOP"):
            text = (ROOT / f"core/{name}.md").read_text(encoding="utf-8")
            for token in ("Seen once:", "disabled_triggers", *(f"`{skill}`" for skill in floor.LEARNING)):
                self.assertIn(token, text, name)

    def test_start_explains_the_companion_and_the_rule_copies(self):
        code = self.put(self.base / "app/package.json", '{"name":"app"}\n').parent
        subprocess.run(["git", "init", "-q", str(code)], env=self.env, check=True)
        output = self.cli("start", code, "--yes", "--no-sync").stdout
        context = self.base / "app-context"
        self.assertIn(f"Open them in {context}", output)
        self.assertIn(f'wayslate start "{code}" --link-code-pointer', output)
        self.assertIn("wayslate sync --rules", output)
        self.cli("start", code, "--yes", "--no-sync", "--link-code-pointer")
        (self.account / ".claude").mkdir()
        self.cli("sync", "--rules")
        output = self.cli("start", code, "--yes", "--no-sync").stdout
        self.assertNotIn("--link-code-pointer", output)
        self.assertNotIn("sync --rules", output)

    def test_start_does_not_suggest_a_pointer_it_would_refuse(self):
        code = self.put(self.base / "app/package.json", '{"name":"app"}\n').parent
        subprocess.run(["git", "init", "-q", str(code)], env=self.env, check=True)
        self.put(code / "AGENTS.md", "# Mine\n")
        output = self.cli("start", code, "--yes", "--no-sync").stdout
        self.assertIn(f"Open them in {self.base / 'app-context'}.", output)
        self.assertNotIn("--link-code-pointer", output)


class SkillTriggers(Base):
    def test_index_keeps_every_description_whole(self):
        index = (ROOT / "SKILLS_INDEX.md").read_text(encoding="utf-8")
        self.assertEqual(index, build_skills_index.build_index())
        names = [path.parent.name for path in SKILLS.glob("*/SKILL.md")]
        self.assertGreaterEqual(len(names), 35)
        for name in names:
            expected = full_description(name).replace("\u2014", ":").replace("|", "/")
            if expected[0] == expected[-1] == '"':
                expected = expected[1:-1]
            self.assertIn(f"| `{name}` | {expected} |", index)
        # One pattern per section, the team skill that lives elsewhere, and the link to the optional catalog.
        self.assertEqual(index.count("https://raw.githubusercontent.com/"), 4)
        pattern = re.search(r"Raw URL pattern: `.*?/v[\d.]+/(\S+<skill>\S+)`", index)[1]
        self.assertTrue((ROOT / pattern.replace("<skill>", "learn")).is_file())
        exception = re.search(r"Exception: `cooperative-sync` is at `.*?/v[\d.]+/(\S+)`", index)[1]
        self.assertTrue((ROOT / exception).is_file())

    def test_optional_catalog_has_its_own_page_outside_the_first_read(self):
        index = (ROOT / "SKILLS_INDEX.md").read_text(encoding="utf-8")
        catalog = (ROOT / build_skills_index.CATALOG_BASE / "README.md").read_text(encoding="utf-8")
        self.assertEqual(catalog, build_skills_index.build_catalog_readme())
        self.assertIn(f"{build_skills_index.RAW_BASE}/{build_skills_index.CATALOG_BASE}/README.md", index)
        for only_in_catalog in ("| `wayslate/linux-ops-safety` |", "| `mattpocock/` | 39 |", "| `pstack/` | 60 |"):
            self.assertIn(only_in_catalog, catalog)
            self.assertNotIn(only_in_catalog, index)
        pattern = re.search(r"Raw URL pattern: `.*?/v[\d.]+/(\S+<catalog-id>\S+)`", catalog)[1]
        self.assertTrue((ROOT / pattern.replace("<catalog-id>", "wayslate/linux-ops-safety")).is_file())

    def test_skills_list_prints_whole_descriptions(self):
        self.cli("init-home")
        output = self.cli("skills", "list").stdout
        for name in ("skill-forge", "improve", "rollout-upgrade"):
            self.assertIn(full_description(name), output)
        quoted = self.put(self.base / "s/SKILL.md", '---\ndescription: Use for "review this" or "audit"\n---\n')
        self.assertEqual(description(quoted), 'Use for "review this" or "audit"')

    def test_skill_texts_state_reachable_triggers(self):
        improve = (SKILLS / "improve/SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("disable-model-invocation", improve)
        self.assertIn("Fire automatically", full_description("improve"))
        handoff = (SKILLS / "handoff/SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("500 messages", handoff)
        self.assertIn("context is being compacted, the agent changes, or work ends unfinished", handoff)
        providers = (SKILLS / "providers/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("wayslate skills list", providers)
        self.assertNotIn("`benchmark-checklist`", providers)
        learn = (SKILLS / "learn/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("--global --yes", learn)
        self.assertIn("Sensitive personal facts", learn)

    def test_module_readme_lists_exactly_the_active_skills(self):
        readme = (ROOT / "modules/skills-learning/README.md").read_text(encoding="utf-8")
        listed = re.findall(r"^\| `([\w-]+)` \|", readme.split("## Active generic skills")[1], re.M)
        self.assertEqual(sorted(listed), sorted(path.parent.name for path in SKILLS.glob("*/SKILL.md")))

    def test_skill_forge_commands_save_new_and_edited_skills(self):
        self.cli("init-home")
        forge = (SKILLS / "skill-forge/SKILL.md").read_text(encoding="utf-8")
        for command in ("wayslate skills install <draft-folder>", "wayslate apply <proposal>.patch --yes",
                        'git clone -q "$WAYSLATE_HOME"', "diff --output="):
            self.assertIn(command, forge)
        draft = self.put(self.base / "draft/SKILL.md", "---\nname: draft\ndescription: Water beds.\n---\n").parent
        proposal = re.search(r"proposal: (.+)", self.cli("skills", "install", draft, "--name", "water-beds").stdout)[1]
        self.cli("apply", Path(proposal).name, "--yes")
        self.assertIn("name: water-beds", (self.home / "skills/water-beds/SKILL.md").read_text(encoding="utf-8"))

        clone = self.base / "clone/work"
        subprocess.run(["git", "clone", "-q", str(self.home), str(clone)], env=self.env, check=True, capture_output=True)
        with (clone / "skills/water-beds/SKILL.md").open("a", encoding="utf-8", newline="\n") as stream:
            stream.write("Check the rain gauge first.\n")
        output = self.home / "learning/proposals/rain-gauge.patch"
        subprocess.run(["git", "--no-pager", "-C", str(clone), "diff", f"--output={output}"],
                       env=self.env, check=True, capture_output=True)
        self.cli("apply", "rain-gauge.patch", "--yes")
        self.assertIn("rain gauge", (self.home / "skills/water-beds/SKILL.md").read_text(encoding="utf-8"))
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), "")

    def test_usage_separates_invocations_from_mentions(self):
        def events(record):
            return list(session_events(record))

        path = "/x/skills/learn/SKILL.md"
        for record in (
            {"message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "learn"}}]}},
            {"message": {"content": "<command-message>learn</command-message>\n<command-name>/learn</command-name>"}},
            {"type": "tool_use", "name": "Read", "input": {"file_path": path}},
            {"type": "function_call", "name": "shell", "arguments": json.dumps({"cmd": f"cd /x && cat {path}"})},
            {"type": "custom_tool_call", "name": "exec", "input": f"sed -n 1,80p {path}"},
            {"action": {"type": "exec", "command": ["bash", "-lc", f"cat {path}"]}},
            {"name": "shell", "arguments": json.dumps({"cmd": r"type C:\x\skills\learn\SKILL.md"})},
        ):
            self.assertEqual(events(record), [("learn", True)], record)
        for record in (
            {"message": {"content": f"The rule is in {path}"}},
            {"message": {"content": "Type <command-name>/learn</command-name> to run it"}},
            {"type": "tool_result", "content": f"- learn: Record lessons (file: {path})"},
            {"type": "tool_use", "name": "Edit", "input": {"file_path": path, "new_string": "x"}},
            {"type": "tool_use", "name": "Bash", "input": {"command": f"git diff -- {path}"}},
            {"type": "tool_use", "name": "Bash", "input": {"command": f"cat notes.md; ls {path}"}},
        ):
            self.assertEqual(events(record), [("learn", False)], record)

        self.put(self.home / "skills/learn/SKILL.md", "---\nname: learn\n---\n")
        self.put(self.base / "logs/a.jsonl", json.dumps({"input": {"skill": "learn"}}) + "\n"
                 + json.dumps({"text": f"See {path}"}) + "\n" + '{"input": {"skill": "learn"\n')
        self.put(self.home / "config/providers.toml",
                 f"[providers.claude]\nsession_log_dirs = [{json.dumps(str(self.base / 'logs'))}]\n")
        self.assertRegex(self.cli("skills", "usage").stdout, r"learn +1  \(1 mentions, not counted\)")


class RuleCopies(Base):
    def setUp(self):
        super().setUp()
        self.cli("init-home", "--no-seed")
        self.rules = self.home / "rules/user.md"

    def render(self, cap=16_000):
        with redirect_stderr(StringIO()) as errors:
            return rule_blocks.render(self.home, cap).decode("utf-8"), errors.getvalue()

    def test_newest_rules_survive_the_cap_with_an_exact_count(self):
        with self.rules.open("a", encoding="utf-8") as stream:
            stream.writelines(f"- Rule number {number} about the garden\n" for number in range(1, 901))
        text, warning = self.render()
        kept = [int(number) for number in re.findall(r"^- Rule number (\d+)", text, re.M)]
        self.assertEqual(kept, list(range(901 - len(kept), 901)))
        self.assertGreater(len(kept), 300)
        self.assertIn(f"Showing {len(kept)} of 900 user rules (newest kept)", text)
        self.assertIn(f"Showing {len(kept)} of 900 user rules (newest kept)", warning)
        self.assertIn(floor.render(root=self.home), text)
        self.assertLess(len(text.encode()), 17_000)

    def test_short_rules_are_copied_whole_with_the_floor(self):
        original = "# Mine\n\n- One\n\n```text\n# not a heading\n```\n"
        self.put(self.rules, original)
        text, warning = self.render()
        self.assertIn(original.strip(), text)
        self.assertNotIn("Showing", text)
        self.assertEqual(warning, "")
        self.put(self.home / floor.CONFIG_FILE, '[autonomy]\ndisabled_triggers = ["audit"]\n')
        self.assertIn("off, run only on request: audit", self.render()[0])

    def test_rules_stay_whole_and_under_their_heading(self):
        text = ("# User rules\n\nAdd only short, durable preferences.\nAlways cite sources.\n\n"
                "## Garden\n- First\n  continued\n\n  ```text\n  - not a rule\n\n  # not a heading\n  ```\n- Second\n\n"
                "## Kitchen\n\nA paragraph rule\nover two lines.\n\n1. Numbered\n")
        rules = rule_blocks.split_rules(text)
        self.assertEqual([(heading, rule.splitlines()[0]) for heading, rule in rules], [
            ("# User rules", "Always cite sources."), ("## Garden", "- First"), ("## Garden", "- Second"),
            ("## Kitchen", "A paragraph rule"), ("## Kitchen", "1. Numbered")])
        self.assertTrue(rules[1][1].endswith("```"))
        self.assertEqual(rule_blocks.newest_rules(rules, 75), (
            "## Kitchen\n\n\nA paragraph rule\nover two lines.\n\n1. Numbered", 2))
        # A rule too long for any copy is counted as missing and does not hide the older ones.
        kept, count = rule_blocks.newest_rules([("", "- old"), ("", "- " + "x" * 500), ("", "- new")], 100)
        self.assertEqual((kept, count), ("- old\n- new", 2))

    def test_limit_holds_for_every_size(self):
        rules = [(f"## H{number // 3}", f"- rule {number} é" if number % 4 else f"Paragraph {number}")
                 for number in range(40)]
        for limit in range(0, 900, 7):
            text, count = rule_blocks.newest_rules(rules, limit)
            self.assertLessEqual(len(text.encode()), limit)
            self.assertEqual(len(re.findall(r"^(?:- rule|Paragraph) ", text, re.M)), count)


class BrokenLinks(Base):
    def test_broken_links_are_replaced_and_working_ones_kept(self):
        for name in ("alpha", "beta", "gamma"):
            self.put(self.home / f"skills/{name}/SKILL.md", f"---\nname: {name}\n---\n")
        skills = self.account / ".claude/skills"
        self.link(skills / "alpha", self.base / "moved-home/skills/alpha")
        mine = self.put(self.base / "mine/SKILL.md", "mine\n").parent
        self.link(skills / "beta", mine)
        self.link(skills / "gamma", skills / "gamma")
        self.link(skills / "personal", self.base / "unplugged/personal")
        preview = self.cli("sync", "--dry-run", code=1).stdout
        self.assertIn("alpha: would link, replacing a broken link", preview)
        self.assertFalse((skills / "alpha").exists())
        result = self.cli("sync", code=1)
        self.assertIn("beta: destination already exists", result.stderr)
        self.assertNotIn("alpha", result.stderr)
        for name in ("alpha", "gamma"):
            self.assertTrue((skills / name / "SKILL.md").is_file(), name)
        self.assertTrue((skills / "beta").is_symlink())
        self.assertEqual((skills / "beta").resolve(), mine.resolve())
        self.assertTrue((skills / "personal").is_symlink())
        (skills / "beta").unlink()
        self.cli("sync")

    def test_unreadable_target_is_not_treated_as_broken(self):
        link = self.link(self.base / "link", self.base / "target")
        with patch.object(Path, "is_symlink", return_value=True), \
                patch.object(Path, "stat", side_effect=PermissionError(13, "denied")):
            self.assertFalse(sync.dangling(link))
        self.assertTrue(sync.dangling(link))


class ReviewConfirmation(Base):
    def setUp(self):
        super().setUp()
        self.cli("init-home", "--no-seed")
        lesson = Path(self.cli("learn", "beds", "-m", "Verified finding").stdout.strip())
        self.key = json.loads(self.cli(
            "review", "nominate", lesson.name, "--origin", "AI_DETECTED", "--ownership-level", "PROJECT",
            "--severity", "LOW").stdout)["candidate_id"]
        self.decide = ("review", "decide", self.key, "KEEP_LOCAL", "--reason", "Useful here")

    def decisions(self):
        return json.loads(self.cli("review", "history", self.key).stdout)["decisions"]

    def test_agents_need_an_explicit_yes(self):
        result = self.cli(*self.decide, code=1)
        self.assertIn("pass --yes once they agree", result.stderr)
        self.assertEqual((result.stdout, self.decisions()), ("", []))
        saved = json.loads(self.cli(*self.decide, "--yes").stdout)
        self.assertEqual(self.decisions(), [saved])

    def test_terminal_answer_decides(self):
        import argparse
        parser = argparse.ArgumentParser()
        review.register(parser.add_subparsers())
        args = parser.parse_args(self.decide)
        for answer, code, total in (("", 2, 0), ("n", 2, 0), ("y", 0, 1)):
            with patch.dict(os.environ, self.env), patch("sys.stdin.isatty", return_value=True, create=True), \
                    patch("sys.stdout", new_callable=StringIO) as out, patch("builtins.input", return_value=answer), \
                    redirect_stderr(StringIO()) as errors:
                out.isatty = lambda: True
                self.assertEqual(args.run(args), code)
            self.assertIn("Useful here", errors.getvalue())
            self.assertEqual(len(self.decisions()), total)


class Doctor(Base):
    def ids(self, findings):
        return {item["id"]: item for item in findings}

    def test_home_reports_pending_lessons_and_uncommitted_edits(self):
        self.cli("init-home", "--no-seed")
        clean = self.ids(diagnose_home(self.home))
        self.assertFalse({"HOME_PENDING_LESSONS", "HOME_UNCOMMITTED_EDITS"} & clean.keys())
        self.cli("learn", "one", "-m", "First finding")
        self.cli("learn", "two", "-m", "Second finding")
        with (self.home / "rules/user.md").open("a", encoding="utf-8") as stream:
            stream.write("- Direct edit\n")
        self.put(self.home / "skills/new one/SKILL.md", "draft\n")
        self.put(self.home / "notes.md", "unrelated\n")
        found = self.ids(diagnose_home(self.home))
        self.assertEqual(found["HOME_PENDING_LESSONS"]["severity"], "INFO")
        self.assertIn("2 pending", found["HOME_PENDING_LESSONS"]["message"])
        self.assertEqual(found["HOME_UNCOMMITTED_EDITS"]["severity"], "WARN")
        self.assertEqual(found["HOME_UNCOMMITTED_EDITS"]["evidence"], "rules/user.md, skills/")
        self.put(self.home / floor.CONFIG_FILE, "broken = [")
        self.assertIn("HOME_CONFIG_INVALID", self.ids(diagnose_home(self.home)))

    def test_home_inside_another_repository_is_not_blamed(self):
        outer = self.base / "dotfiles"
        self.put(outer / "wayslate/rules/user.md", "- Edited\n")
        subprocess.run(["git", "init", "-q", str(outer)], env=self.env, check=True)
        self.assertNotIn("HOME_UNCOMMITTED_EDITS", self.ids(diagnose_home(outer / "wayslate")))

    def test_project_without_the_trigger_section_gets_a_note(self):
        project = self.base / "project"
        project.mkdir()
        self.assertEqual(diagnose(project), [])
        self.put(project / "AI_BOOTSTRAP.md", "# Older\n")
        self.assertEqual(diagnose(project), [], "a portable workspace gets the section when it is adopted")
        self.put(project / "CONTEXT.toml", "version = 1\n")
        self.assertEqual([(item["id"], item["severity"]) for item in diagnose(project)],
                         [("BOOTSTRAP_TRIGGERS_MISSING", "INFO")])
        self.put(project / "AI_BOOTSTRAP.md", floor.bootstrap_section())
        self.assertEqual(diagnose(project), [])


if __name__ == "__main__":
    unittest.main()
