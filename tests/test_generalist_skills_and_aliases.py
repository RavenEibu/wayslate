import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import route_context  # noqa: E402


class TestGeneralistSkillsAndAliases(unittest.TestCase):
    def test_new_generalist_skills_exist_indexed_and_valid_yaml(self):
        skills_index = (ROOT / "SKILLS_INDEX.md").read_text(encoding="utf-8")
        try:
            import yaml  # type: ignore
        except ImportError:
            yaml = None

        for skill in ("audit", "explain-simply", "client-questionnaire", "one-by-one-triage"):
            md = ROOT / "modules" / "skills-learning" / "skills" / skill / "SKILL.md"
            self.assertTrue(md.is_file(), f"missing skill {skill}")
            text = md.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"), f"{skill} missing YAML frontmatter")
            self.assertIn(f"name: {skill}", text)
            self.assertIn(f"`{skill}`", skills_index)
            end = text.index("\n---\n", 4)
            frontmatter_raw = text[4:end]
            if yaml is not None:
                parsed = yaml.safe_load(frontmatter_raw)
                self.assertIsInstance(parsed, dict)
                self.assertEqual(parsed.get("name"), skill)
                self.assertTrue(isinstance(parsed.get("description"), str) and parsed["description"].strip())

        audit_refs = ROOT / "modules" / "skills-learning" / "skills" / "audit" / "references"
        for ref in ("software.md", "documents.md", "finance.md", "agent-instructions.md"):
            self.assertTrue((audit_refs / ref).is_file(), f"missing audit reference {ref}")

        ops_skill = ROOT / "modules" / "skills-learning" / "catalog" / "wayslate" / "linux-ops-safety" / "SKILL.md"
        self.assertTrue(ops_skill.is_file(), "missing first-party wayslate/linux-ops-safety catalog skill")
        self.assertIn("license: Apache-2.0", ops_skill.read_text(encoding="utf-8"))
        catalog = (ROOT / "modules/skills-learning/catalog/README.md").read_text(encoding="utf-8")
        self.assertIn("| Apache-2.0 (Wayslate first-party) |", catalog)
        self.assertIn("| `wayslate/linux-ops-safety` |", catalog)

    def test_plain_language_default_in_core_rules_and_proactive_loop(self):
        core_rules = (ROOT / "core" / "CORE_RULES.md").read_text(encoding="utf-8")
        proactive = (ROOT / "core" / "PROACTIVE_LOOP.md").read_text(encoding="utf-8")
        self.assertIn("explain-simply", core_rules)
        self.assertIn("Plain language by default", core_rules)
        self.assertIn("explain-simply", proactive)
        self.assertIn("one-by-one-triage", proactive)

    def test_context_toml_aliases_expand_for_projects_and_specialists(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            (root / "context.md").write_text("# Context\n", encoding="utf-8")
            (root / "CONTEXT.toml").write_text(
                """version = 1

[aliases]
shhref = "xref"
bandeja = "cable tray"

[[projects]]
id = "cad-floorplan"
label = "Floorplan XREF"
readme = "README.md"
context = "context.md"

[[specialists]]
id = "routing-expert"
role = "Cable tray routing specialist"
domains = ["cable tray"]
intents = ["routing"]
""",
                encoding="utf-8",
            )
            reg = route_context.load_registry(root)
            self.assertEqual(route_context.check_registry(reg, root=root), [])
            pid, _, _ = route_context.resolve_project(reg, "check the floorplan shhref alignment", root=root)
            self.assertEqual(pid, "cad-floorplan")
            specs = route_context.specialist_hints(reg, "revisar la bandeja principal")
            self.assertEqual([s["id"] for s in specs], ["routing-expert"])

    def test_aliases_do_not_invent_cross_variant_adjacency(self):
        reg = {
            "version": 1,
            "aliases": {"foo": "bar"},
            "topics": [
                {
                    "id": "foo-bar",
                    "label": "Foo Bar",
                    "card": "card.md",
                    "truth": "local:card.md",
                    "entry": "card.md",
                }
            ],
            "specialists": [
                {
                    "id": "pair-spec",
                    "role": "Combined specialist",
                    "domains": ["foo bar"],
                    "intents": ["pair"],
                }
            ],
        }
        self.assertEqual(route_context.specialist_hints(reg, "foo"), [])
        with self.assertRaises(LookupError):
            route_context.resolve_project(reg, "foo")

    def test_aliases_single_pass_handles_chains_cycles_and_repeats(self):
        reg = {"aliases": {"a": "b", "b": "c", "x": "y", "y": "x", "foo": "bar"}}
        # Single pass: a -> b (does not chain to c), b -> c
        self.assertEqual(route_context.expand_aliases("a b", reg), "b c")
        # Cycle: x -> y, y -> x cleanly in one pass without cancelling
        self.assertEqual(route_context.expand_aliases("x y", reg), "y x")
        # Repeated occurrences all replaced
        self.assertEqual(route_context.expand_aliases("foo foo", reg), "bar bar")

    def test_result_for_uses_same_alias_variants_for_task_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            (root / "context.md").write_text("# Context\n", encoding="utf-8")
            tasks_dir = root / "tasks"
            tasks_dir.mkdir()
            (tasks_dir / "1234.md").write_text("---\ntask: 1234\ntitle: Wire Check\nstatus: active\nsnapshot: 2026-12-18\n---\n", encoding="utf-8")
            (root / "CONTEXT.toml").write_text(
                """version = 1

[aliases]
cableado = "1234"

[[projects]]
id = "alpha"
label = "Alpha"
readme = "README.md"
context = "context.md"
task_glob = "tasks/*.md"
""",
                encoding="utf-8",
            )
            reg = route_context.load_registry(root)
            pid, meta, matches = route_context.resolve_project(reg, "cableado", root=root)
            self.assertEqual(pid, "alpha")
            res = route_context.result_for(reg, pid, meta, matches, "cableado", root=root)
            self.assertEqual(res["task_matches"], ["tasks/1234.md"])

    def test_invalid_empty_and_colliding_aliases_rejected(self):
        reg = {
            "version": 1,
            "aliases": {
                "": "target",
                "ok": "",
                "東京": "tokyo",
                "café": "coffee",
                "cafe": "tea",
            },
        }
        errors = route_context.extension_errors(reg)
        self.assertEqual(len(errors), 3)
        self.assertNotIn("東京", " ".join(errors))  # an alias in any script is valid

    def test_release_version_consistent_with_changelog(self):
        pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        version = pyproject["project"]["version"]
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## {version}", changelog)


if __name__ == "__main__":
    unittest.main()
