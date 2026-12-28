# How Wayslate versions are chosen and published

The program version has three numbers, written as `MAJOR.MINOR.PATCH`. Pick the largest scope of change included since the last published release. Commit count and diff size do not decide the version.

| Type | When it applies | Example |
| --- | --- | --- |
| MINOR | There is a visible feature, or the CLI or file contract grows in a compatible way. The third number resets to zero. | `0.21.0` added the Lite profile and topic help. Existing projects kept working without converting to a new format. |
| PATCH | A bug is fixed, or documentation, tests or implementation improve without adding features or changing contracts. | Fixing a broken link or making a command honor a documented option again moves `0.21.0` to `0.21.1`. |
| MAJOR | `1.0.0` stability is declared, or an incompatible change requires migration. The migration guide is published before the format changes. | Replacing a required key and stopping support for the old one requires explaining how to convert the file and how to roll back. |

A feature is **visible** if a user can request a new operation, pass a new option or use a new field with a documented effect. Adding an optional field while preserving defaults is compatible. A change is **incompatible** if a valid invocation stops working, a response breaks a supported consumer, or a valid file requires conversion to keep its meaning.

The format version is declared inside each contract. It only changes when that format evolves. Upgrading the program does not imply rewriting project schema numbers.

## Notices and continuity

Before removing a command, option or format, announce its retirement and document the replacement. Keep supporting it for one full minor series. If a removal is announced in `0.22.0`, it stays supported across the entire `0.22.x` series. If the removal breaks compatibility, it also requires a major bump and a migration guide.

Every publication has a single `vX.Y.Z` tag on a `main` commit with green CI. Never move or recycle tags. Explain any version gap in the changelog. Entries `0.14.1`, `0.15.0`, `0.16.0`, `0.20.0` and `0.22.0` in the [changelog](../CHANGELOG.md) are unpublished versions. No retroactive tags are created. `0.19.0` was skipped and that gap is documented under `0.20.0`. The first published release after `0.18.0` was `0.21.0`.

## Reversible preparation

1. Review what landed on `main`. Add a `## X.Y.Z` section at the top of the changelog, one line with `Type: MINOR`, `Type: PATCH` or `Type: MAJOR`, and the change and upgrade notes. The audit verifies the increment against the preceding entry. A person checks that the type matches what was delivered.
2. Update `pyproject.toml`, `tools/wayslate/_version.py`, `README.md`, `START_WITH_AI.md`, the skills index and the site. Regenerate the site with `python3 tools/site/build.py`.
3. Run the test suite and verify version parity offline from the portable executable with `python3 -I wayslate.pyz rollout --audit-release .`. The directory must contain the source tree being audited.
4. In a build environment, run `python3 tools/dev/release_audit.py --strict-dist --require-jsonschema`. Build the wheel, sdist and portable archive. Verify the wheel and sdist with `python3 -m twine check dist/*.whl dist/*.tar.gz`. Smoke-test the portable archive with isolated Python.
5. Merge the PR, repeat the checks on the final `main` SHA, confirm CI is green (for a major release, also run the manual `macos-15-intel` CI workflow dispatch) and the version does not already exist. Present the full SHA, tag, release notes and build artifacts to the owner.

## Publishing with explicit approval

The owner must explicitly approve the tag, the GitHub Release and the PyPI upload for that version and SHA. All three actions may be approved together. Stop if the commit changes or if approval is missing.

1. Create the tag on the approved SHA and verify its remote target.
2. Publish the GitHub Release for that tag and attach the verified portable archive.
3. Run the manual PyPI workflow from the tag, confirming its exact name. Upload only the wheel and sdist. A version already uploaded to PyPI cannot be reused.
4. Verify the published release and downloaded files. Only then update the [adoption registry](rollout.md) and consumers. A branch, declared version or draft release does not authorize a rollout.
