"""Collect kit assets into share/wayslate for non-editable wheel, pipx, and uv tool installs."""
import importlib.util
from pathlib import Path
from setuptools import setup

ROOT = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("wayslate_packaging", ROOT / "tools" / "packaging.py")
packaging = importlib.util.module_from_spec(_spec)  # by its path, because setuptools has a library with this name
_spec.loader.exec_module(packaging)

# Runtime tools and modules go under share/wayslate too, so that site-packages gets only the `wayslate` package.
setup(data_files=packaging.wheel_data(ROOT))
