from pathlib import Path
import importlib.util
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("route_context", ROOT / "tools" / "route_context.py")
assert SPEC and SPEC.loader
route_context = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(route_context)


class RouteContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.workspace = Path(temp.name)
        (cls.workspace / "routing.md").touch()
        (cls.workspace / "route.py").touch()
        (cls.workspace / "CONTEXT.toml").write_text(
            """
routing = "routing.md"
route_helper = "route.py"

[[sources]]
project = "inventory"
repository = "example/stock-service"

[projects.inventory]
aliases = ["stock ledger"]

[projects.menu-service]
aliases = ["café-menu"]
""",
            encoding="utf-8",
        )
        cls.registry = route_context.load_registry(cls.workspace)

    def test_current_registry_routing_metadata_is_valid(self):
        self.assertEqual([], route_context.check_registry(self.registry, root=self.workspace))

    def test_unregistered_project_does_not_resolve_by_ticket(self):
        with self.assertRaises(LookupError):
            route_context.resolve_project(self.registry, "continue task 10001 unknown-work")

    def test_date_like_number_does_not_become_a_task_when_no_task_route_exists(self):
        meta = {'startup': ['projects/example/context.md']}
        self.assertEqual([], route_context.task_matches(meta, 'task 10001 evidence 2026'))

    def test_repository_name_routes_to_owning_project(self):
        project, _, _ = route_context.resolve_project(
            self.registry,
            "review example/stock-service",
        )
        self.assertEqual("inventory", project)

    def test_alias_normalization_handles_accents_and_separators(self):
        project, _, _ = route_context.resolve_project(
            self.registry,
            "review cafe menu",
        )
        self.assertEqual("menu-service", project)

    def test_two_project_aliases_are_not_guessed(self):
        with self.assertRaisesRegex(LookupError, "AMBIGUOUS"):
            route_context.resolve_project(self.registry, "stock ledger and cafe menu")

    def test_unknown_query_is_not_guessed(self):
        with self.assertRaises(LookupError):
            route_context.resolve_project(self.registry, "an entirely unrelated topic")

    def test_routes_alphanumeric_task_slug_and_folder_capsule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "routing.md").touch()
            (root / "route.py").touch()
            (root / "projects" / "ops" / "tasks" / "dns-migration").mkdir(parents=True)
            (root / "projects" / "ops" / "tasks" / "10042").mkdir(parents=True)
            (root / "projects" / "ops" / "tasks" / "dns-migration" / "current.md").write_text(
                "---\ntask: dns-migration\ntitle: Migrate internal DNS\nstatus: active\nsnapshot: 2026-12-17\n---\n",
                encoding="utf-8",
            )
            (root / "projects" / "ops" / "tasks" / "10042" / "current.md").write_text(
                "---\ntask: 10042\ntitle: Fix alert rule\nstatus: active\nsnapshot: 2026-12-17\n---\n",
                encoding="utf-8",
            )
            (root / "CONTEXT.toml").write_text(
                """
routing = "routing.md"
route_helper = "route.py"

[projects.ops]
aliases = ["platform ops"]
task_glob = "projects/ops/tasks/*/current.md"
""",
                encoding="utf-8",
            )
            reg = route_context.load_registry(root)

            project, meta, _ = route_context.resolve_project(reg, "continue dns-migration cutover", root=root)
            self.assertEqual("ops", project)
            self.assertEqual(
                ["projects/ops/tasks/dns-migration/current.md"],
                route_context.task_matches(meta, "continue dns-migration cutover", root=root),
            )

            project_num, meta_num, _ = route_context.resolve_project(reg, "check ticket #10042", root=root)
            self.assertEqual("ops", project_num)
            self.assertEqual(
                ["projects/ops/tasks/10042/current.md"],
                route_context.task_matches(meta_num, "check ticket #10042", root=root),
            )

            # Unrelated task query must not match dns-migration
            self.assertEqual([], route_context.task_matches(meta, "dns only", root=root))

    def test_ambiguous_task_slug_across_two_projects_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "routing.md").touch()
            (root / "route.py").touch()
            for proj in ("alpha", "beta"):
                tdir = root / "projects" / proj / "tasks"
                tdir.mkdir(parents=True)
                (tdir / "q3-audit.md").write_text(
                    "---\ntask: q3-audit\ntitle: Q3 Audit\nstatus: active\nsnapshot: 2026-12-17\n---\n",
                    encoding="utf-8",
                )
            (root / "CONTEXT.toml").write_text(
                """
routing = "routing.md"
route_helper = "route.py"

[projects.alpha]
aliases = ["alpha team"]
task_glob = "projects/alpha/tasks/*.md"

[projects.beta]
aliases = ["beta team"]
task_glob = "projects/beta/tasks/*.md"
""",
                encoding="utf-8",
            )
            reg = route_context.load_registry(root)
            with self.assertRaisesRegex(LookupError, "AMBIGUOUS"):
                route_context.resolve_project(reg, "resume q3-audit", root=root)


if __name__ == "__main__":
    unittest.main()
