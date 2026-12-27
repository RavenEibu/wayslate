# tools

Engines behind the `wayslate` commands, and some libraries. `wayslate/` is the command-line package, `dev/` and `site/` build and check a release, and `init/` is legacy, cannot run and is removed in `0.27.0`. The status of each script is in [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md#enforced-guidance-or-library).

Run `python3 tools/manifest_check.py` before every commit. It validates `MANIFEST.toml` and fails if a private marker (personal hosts, work domains, private paths) appears anywhere in the tree.
