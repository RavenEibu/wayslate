"""The Wayslate command-line tools."""
import sys


def _ensure_runtime_paths() -> None:
    """Expose Wayslate's bundled runtime tools/modules without polluting site-packages."""
    from .common import bundled_root, tools_dir  # not above: a guard with a missing file still has to reach main() and refuse
    for candidate in (bundled_root(), tools_dir()):
        if candidate.is_dir():
            text = str(candidate)
            if text not in sys.path:
                sys.path.insert(0, text)
