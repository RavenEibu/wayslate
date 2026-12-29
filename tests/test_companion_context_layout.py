import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from wayslate import setup_cases, start as start_cmd  # noqa: E402


class TestCompanionContextLayout(unittest.TestCase):
    def test_detect_code_repository_distinguishes_code_from_personal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code_dir = root / "my-service"
            code_dir.mkdir()
            (code_dir / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
            self.assertEqual(setup_cases.project_files(code_dir), ["pyproject.toml"])
            (code_dir / "pyproject.toml").rename(code_dir / "README.md")
            (code_dir / "src").mkdir()
            (code_dir / "src/main.py").write_text("print('hi')\n", encoding="utf-8")
            self.assertEqual(setup_cases.project_files(code_dir), ["src/"])

            # Repo with .git + main.py + requirements.txt is detected as code
            py_repo = root / "py-script-repo"
            py_repo.mkdir()
            (py_repo / ".git").mkdir()
            (py_repo / "main.py").write_text("print('hi')\n", encoding="utf-8")
            (py_repo / "requirements.txt").write_text("requests\n", encoding="utf-8")
            self.assertTrue(setup_cases.project_files(py_repo))

            # Notes folder with only an ambiguous lib/ folder (no .git or code markers) stays personal
            notes_with_lib = root / "reading-notes"
            notes_with_lib.mkdir()
            (notes_with_lib / "lib").mkdir()
            (notes_with_lib / "notes.md").write_text("# Notes\n", encoding="utf-8")
            self.assertEqual(setup_cases.project_files(notes_with_lib), [])

    def test_companion_context_path_rejects_root_and_avoids_double_suffix(self):
        p1 = Path("/tmp/demo-app")
        self.assertEqual(start_cmd.companion_context_path(p1).name, "demo-app-context")
        p2 = Path("/tmp/demo-app-context")
        self.assertEqual(start_cmd.companion_context_path(p2).name, "demo-app-context")
        with self.assertRaises(ValueError):
            start_cmd.companion_context_path(Path("/"))

    def test_companion_layout_rejects_same_or_nested_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code_repo = root / "app-context"
            code_repo.mkdir()
            (code_repo / "package.json").write_text('{"name":"app"}\n', encoding="utf-8")

            env = isolated_env(root)
            env["PYTHONPATH"] = str(ROOT / "tools")

            # --layout companion on a folder ending in -context must fail instead of writing inside it
            p1 = subprocess.run(
                [sys.executable, "-m", "wayslate", "start", str(code_repo), "--layout", "companion", "--yes", "--no-sync"],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(p1.returncode, 0)
            self.assertFalse((code_repo / "AI_BOOTSTRAP.md").exists())

            # --context-repo inside code_repo must fail instead of polluting code_repo
            p2 = subprocess.run(
                [sys.executable, "-m", "wayslate", "start", str(code_repo), "--context-repo", str(code_repo / "nested"), "--yes", "--no-sync"],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(p2.returncode, 0)
            self.assertFalse((code_repo / "nested" / "AI_BOOTSTRAP.md").exists())

    def test_link_code_source_preserves_inline_sources_and_deduplicates_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ctx = root / "shared-context"
            ctx.mkdir()
            code1 = root / "org1" / "app"
            code2 = root / "org2" / "app"
            code1.mkdir(parents=True)
            code2.mkdir(parents=True)

            # Inline `sources = []` must never be corrupted into invalid TOML
            toml_path = ctx / "CONTEXT.toml"
            toml_path.write_text('version = 1\nsources = []\n\n[[projects]]\nid = "demo"\nlabel = "Demo"\n', encoding="utf-8")
            self.assertEqual(start_cmd._link_code_source(ctx, "demo", code1), "error")
            tomllib.loads(toml_path.read_text(encoding="utf-8"))

            # Standard CONTEXT.toml links two same-basename repos with unique IDs and distinct paths
            toml_path.write_text('version = 1\n\n[[projects]]\nid = "demo"\nlabel = "Demo"\n', encoding="utf-8")
            self.assertEqual(start_cmd._link_code_source(ctx, "other-slug", code1), "created")
            self.assertEqual(start_cmd._link_code_source(ctx, "other-slug", code2), "created")
            self.assertEqual(start_cmd._link_code_source(ctx, "other-slug", code1), "unchanged")
            parsed = tomllib.loads(toml_path.read_text(encoding="utf-8"))
            self.assertEqual(len(parsed["sources"]), 2)
            self.assertEqual({s["id"] for s in parsed["sources"]}, {"demo-code", "demo-code-2"})
            self.assertTrue(all(s["project"] == "demo" for s in parsed["sources"]))

    def test_start_auto_creates_companion_context_for_code_repo_and_keeps_code_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code_repo = root / "my-app"
            code_repo.mkdir()
            (code_repo / "package.json").write_text('{"name":"my-app"}\n', encoding="utf-8")
            (code_repo / "src").mkdir()

            env = isolated_env(root)
            env["PYTHONPATH"] = str(ROOT / "tools")
            proc = subprocess.run(
                [
                    sys.executable, "-m", "wayslate", "start", str(code_repo),
                    "--owner", "Sam", "--name", "My App", "--language", "auto",
                    "--mode", "solo", "--yes", "--no-sync",
                ],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertFalse((code_repo / "AI_BOOTSTRAP.md").exists())
            self.assertFalse((code_repo / "CONTEXT.toml").exists())

            companion = root / "my-app-context"
            self.assertTrue((companion / "AI_BOOTSTRAP.md").is_file())
            cfg = tomllib.loads((companion / "CONTEXT.toml").read_text(encoding="utf-8"))
            sources = cfg.get("sources", [])
            self.assertTrue(any(s.get("repository") == "my-app" and s.get("path") == "../my-app" for s in sources))

            # Explicit --layout inline overrides auto detection on a code repo
            code_inline = root / "inline-app"
            code_inline.mkdir()
            (code_inline / "package.json").write_text('{"name":"inline-app"}\n', encoding="utf-8")
            p_inline = subprocess.run(
                [
                    sys.executable, "-m", "wayslate", "start", str(code_inline),
                    "--layout", "inline", "--owner", "Sam", "--name", "Inline App",
                    "--language", "auto", "--mode", "solo", "--yes", "--no-sync",
                ],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(p_inline.returncode, 0, p_inline.stdout + p_inline.stderr)
            self.assertTrue((code_inline / "AI_BOOTSTRAP.md").is_file())
            self.assertFalse((root / "inline-app-context").exists())

    def test_start_auto_stays_inline_for_personal_non_code_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            personal = root / "my-notes"
            personal.mkdir()
            (personal / "ideas.md").write_text("# Ideas\n", encoding="utf-8")

            env = isolated_env(root)
            env["PYTHONPATH"] = str(ROOT / "tools")
            proc = subprocess.run(
                [
                    sys.executable, "-m", "wayslate", "start", str(personal),
                    "--owner", "Sam", "--name", "My Notes", "--language", "auto",
                    "--mode", "solo", "--yes", "--no-sync",
                ],
                env=env, capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertTrue((personal / "AI_BOOTSTRAP.md").is_file())
            self.assertFalse((root / "my-notes-context").exists())


if __name__ == "__main__":
    unittest.main()
