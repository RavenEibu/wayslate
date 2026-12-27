# AI bootstrap: working on Wayslate itself

Read this first when you work **on** this repository (not when you use Wayslate in another repo).

1. **Language:** everything here is English (code, docs, schemas, commit messages), except the release checklist (`docs/releasing.md`), which is in Spanish. Talk to the human in their own language.
2. **Source of truth:** This repository is self-contained and owns generic framework development. `MANIFEST.toml` records the disposition of the surfaces of the first cut, not of every later one. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) describes the code as built. Maintain current implementations here.
3. **Planning:** the repository owner decides priority. Work from an owner request or an issue in this repository; do not invent scope.
4. **Nothing private:** no personal data, hostnames, work systems, customer or employer names. Examples are synthetic. Run `python3 tools/manifest_check.py` before committing.
5. **Changes:** branch and pull request; the owner merges. No AI attribution: no `Co-Authored-By` trailers in commits and no "Generated with" footers in pull requests. Agents never change the repository's visibility, and never change the license.
