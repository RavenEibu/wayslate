# Audit playbook: Software, CLIs, APIs & Packages

Load when auditing a codebase, CLI, library, service, or release artifact under `MODE = READ_ONLY`.

## Promise inventory

- Check README, quickstart, CLI `--help`, examples, schemas, config defaults, error messages, and "next step" hints.
- Include packaging promises: clean checkout vs. wheel/sdist/binary/container installs, OS portability, and offline/read-only flags.

## Cold-start walkthrough (isolated/synthetic)

1. Run from a fresh temporary home/environment with zero pre-existing config, caches, or personal credentials.
2. Exercise four lifecycles: **first run**, **idempotent repeat run**, **upgrade/migration from prior state**, and **failure + recovery**.
3. Test the documented examples verbatim; record exact exit codes, stdout/stderr, and any unexpected filesystem side effects.

## Cross-surface join checks

- Does Command A's printed output, path, schema, or exit code feed Command B verbatim?
- Do JSON/TOML schemas match the runtime parser, serializer, and CLI flags?
- Do docs, examples, and tests agree on default values, required flags, and version numbers?

## Disconfirmation pass

- Run negative controls (invalid input, missing files, conflicting names, symlinks, non-ASCII/spaces, permission failures, non-closing stdin).
- Check whether "read-only" or "dry-run" flags actually write zero files, indexes, or caches.
- Check packaging contents for leaked dev tools, private paths, or missing data assets.
