"""One helper to run the same case in every cell of the matrix: size (lite or full) by distribution (installed or portable).

`installed` runs the command from a checkout, `portable` runs the single-file archive with `python -I`, an empty PATH and
no installation. A new feature adds one function to the battery and gets all four cells.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402

SIZES = ("lite", "full")
DISTRIBUTIONS = ("installed", "portable")
CELLS = tuple((size, distribution) for size in SIZES for distribution in DISTRIBUTIONS)

_ARCHIVE = {}


def archive():
    """Build wayslate.pyz once per test run."""
    if "path" not in _ARCHIVE:
        folder = tempfile.mkdtemp(prefix="wayslate-matrix-")
        _ARCHIVE["path"] = build_zipapp.build_zipapp(Path(folder) / "wayslate.pyz")
    return _ARCHIVE["path"]


class Cell:
    """A size and a distribution, with a private home and a workspace started at that size."""

    def __init__(self, size, distribution, base):
        self.size, self.distribution = size, distribution
        self.base = Path(base).resolve()
        self.home = self.base / "home"
        self.workspace = self.base / "ws"
        (self.home / "rules").mkdir(parents=True)
        keep = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT")
        self.env = {key: os.environ[key] for key in keep if key in os.environ}
        self.env.update(HOME=str(self.base), USERPROFILE=str(self.base), WAYSLATE_HOME=str(self.home),
                        XDG_CACHE_HOME=str(self.base / "cache"), TEMP=str(self.base), TMP=str(self.base),
                        TMPDIR=str(self.base), PYTHONUTF8="1", PYTHONNOUSERSITE="1",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        # Git is only needed by the cases that make a repository, and the portable cell has no installation either way.
        self.env["PATH"] = os.environ.get("PATH", "") if distribution == "installed" else self.git_only_path()
        self.command = ([sys.executable, str(ROOT / "tools/bin/wayslate")] if distribution == "installed"
                        else [sys.executable, "-I", str(archive())])

    @staticmethod
    def git_only_path():
        import shutil
        git = shutil.which("git")
        return str(Path(git).parent) if git else ""

    def run(self, *argv, stdin="", cwd=None):
        return subprocess.run([*self.command, *argv], input=stdin, text=True, capture_output=True, env=self.env,
                              cwd=cwd or self.base)

    def start(self):
        done = self.run("start", str(self.workspace), "--profile", self.size, "--yes", "--no-sync")
        if done.returncode != 0:
            raise RuntimeError(done.stderr[-600:])
        return self

    def write(self, relative, text):
        path = self.base / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def json(self, *argv, **kwargs):
        return json.loads(self.run(*argv, **kwargs).stdout)
