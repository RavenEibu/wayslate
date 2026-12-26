# Cross-Platform Tooling Baseline (F-037)

All Wayslate core tools, schemas, contracts, and tests follow a strict cross-platform baseline targeting Linux, macOS, and Windows with Python 3.11+ standard library only.

## Mandatory Rules

1. **Python 3.11+ Standard Library Only:**
   - Core tools and framework tests must not require third-party runtime packages (`pip` installs, external schema validators, or vendor SDKs).
   - Exceptions: `tools/init/`, `modules/private-state/seat_state.py` and the framework tests that compare data with a schema need `jsonschema`. No `wayslate` command needs it, except `selfcheck --suite`, which runs those tests.
   - Use `tomllib`, `json`, `pathlib`, `sqlite3`, `subprocess`, `hashlib`, `dataclasses`, and `unittest` from the standard library.

2. **Explicit UTF-8 Encoding:**
   - Every text file read or write (`Path.read_text`, `Path.write_text`, `open`) must pass `encoding="utf-8"` explicitly. Never rely on locale-dependent system encodings (such as `cp1252` on Windows).
   - Binary/hashed content is read and compared as raw `bytes`; text payloads are decoded strictly (`errors="strict"`).

3. **LF Line Endings Enforced:**
   - `.gitattributes` enforces `eol=lf` for all text, source code, scripts, JSON/TOML/YAML, and Markdown documentation across platforms so content hashes and diffs remain deterministic.

4. **Cross-Platform Path Handling (`pathlib`):**
   - Use `pathlib.Path` for filesystem operations and `pathlib.PurePosixPath` for canonical Git/contract relative paths.
   - Reject Windows backslashes, path traversal (`..`), NUL bytes, absolute escapes, and symlink escapes in untrusted or contract-bound relative paths.
   - Invoke subprocesses (`git`, `python3`) with argument lists (`shell=False`) and explicit environment overrides (`LC_ALL=C`, `GIT_TERMINAL_PROMPT=0`), never POSIX shell string parsing. Exception: `wayslate goal` uses a shell on purpose, to run the check command that a person registered.

5. **OS Qualification Policy:**
   - Writing portable code is necessary, but portability is not native-runtime qualification:

```text
PORTABLE_IMPLEMENTATION != LINUX_NATIVE_QUALIFIED
PORTABLE_IMPLEMENTATION != MACOS_NATIVE_QUALIFIED
PORTABLE_IMPLEMENTATION != WINDOWS_NATIVE_QUALIFIED
```

   - An environment may claim native qualification only after running the deterministic test suite and exact tool paths on that operating system and recording the verification receipt.
