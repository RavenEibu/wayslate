# tools

Engines behind the `wayslate` commands, and some libraries. `wayslate/` is the command-line package, and `dev/` and `site/` build and check a release. The status of each script is in [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md#enforced-guidance-or-library).

Run `python3 tools/manifest_check.py` before every commit. It validates `MANIFEST.toml` and fails if a private marker (personal hosts, work domains, private paths) appears anywhere in the tree.
