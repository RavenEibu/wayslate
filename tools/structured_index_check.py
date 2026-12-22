#!/usr/bin/env python3
"""Check declared structured-index row counts in CONTEXT.toml."""
from __future__ import annotations

import argparse
import csv
import json
import re
import tomllib
from pathlib import Path

FORMATS = {".csv": "csv", ".tsv": "tsv", ".jsonl": "jsonl", ".md": "markdown", ".markdown": "markdown"}
SEPARATOR = re.compile(r":?-+:?")
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})(.*)$")
PIPE = re.compile(r"(?<!\\)(?:\\\\)*\|")


def _markdown_cells(line):
    line = line.strip()
    delimiters = list(PIPE.finditer(line))
    if not delimiters:
        return []
    positions = [match.end() - 1 for match in delimiters]
    cells = [line[start + 1:end].strip() for start, end in zip([-1, *positions], [*positions, len(line)])]
    return cells[int(positions[0] == 0):len(cells) - int(positions[-1] == len(line) - 1)]


def _markdown_count(stream):
    previous = []
    width = 0
    count = 0
    fence = ""
    for line in stream:
        marker = FENCE.match(line.rstrip())
        if marker:
            prefix, trailing = marker.groups()
            if not fence:
                fence = prefix
            elif prefix[0] == fence[0] and len(prefix) >= len(fence) and not trailing.strip():
                fence = ""
            previous, width = [], 0
            continue
        if fence:
            continue
        cells = _markdown_cells(line)
        if width and cells:
            if len(cells) != width:
                raise ValueError("Markdown table row has a different width from its header")
            count += 1
        elif previous and len(cells) == len(previous) and all(SEPARATOR.fullmatch(cell) for cell in cells):
            width = len(cells)
        else:
            width = 0
        previous = cells
    return count


def count_rows(path: Path, fmt: str) -> int:
    with path.open(encoding="utf-8", newline="") as raw_stream:
        first = raw_stream.read(1)
        if first != "\ufeff":
            raw_stream.seek(0)
        stream = raw_stream
        if fmt in ("csv", "tsv"):
            reader = csv.reader(stream, delimiter="," if fmt == "csv" else "\t", strict=True)
            header = next(reader, [])
            if not header or not all(header):
                raise ValueError("a non-empty header is required")
            count = 0
            for row in reader:
                if row:
                    if len(row) != len(header):
                        raise ValueError(f"line {reader.line_num} differs in width from the header")
                    count += 1
            return count
        if fmt == "jsonl":
            count = 0
            for line in stream:
                if line.strip():
                    json.loads(line)
                    count += 1
            return count
        if fmt in ("markdown", "md"):
            return _markdown_count(stream)
    raise ValueError(f"unsupported index format: {fmt!r}")


def check_indexes(root: Path, registry=None):
    """Return row-count findings for structured_indexes or existing structured_files entries."""
    if registry is None:
        registry = tomllib.loads((root / "CONTEXT.toml").read_text(encoding="utf-8-sig"))
    root = root.resolve()
    findings = []
    seen = set()
    for table in ("structured_indexes", "structured_index", "structured_files"):
        specs = registry.get(table, [])
        if not isinstance(specs, list):
            findings.append({"path": "CONTEXT.toml", "error": f"[[{table}]] must be an array of tables"})
            continue
        for index, spec in enumerate(specs):
            location = f"{table}[{index}]"
            if table == "structured_files" and (
                not isinstance(spec, dict) or not ({"row_count", "expected_rows"} & spec.keys())
            ):
                continue
            try:
                if not isinstance(spec, dict):
                    raise ValueError("expected a table")
                relative = spec.get("path")
                if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
                    raise ValueError("expected a repository-relative path")
                location = relative
                file = (root / relative).resolve()
                if not file.is_relative_to(root):
                    raise ValueError("index path escapes the workspace")
                if file in seen:
                    raise ValueError("duplicate index path")
                seen.add(file)
                expected = spec.get("row_count", spec.get("expected_rows"))
                if (type(expected) is not int or expected < 0
                        or ("expected_rows" in spec and spec["expected_rows"] != expected)):
                    raise ValueError("row_count must be a non-negative integer")
                fmt = spec.get("format", FORMATS.get(file.suffix.lower()))
                actual = count_rows(file, fmt)
                error = None if actual == expected else f"expected {expected} rows, found {actual}"
                findings.append({"path": location, "expected": expected, "actual": actual, "error": error})
            except (OSError, ValueError, csv.Error) as exc:
                findings.append({"path": location, "error": str(exc)})
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        findings = check_indexes(args.root)
    except (OSError, ValueError) as exc:
        findings = [{"path": "CONTEXT.toml", "error": str(exc)}]
    ok = not any(item["error"] for item in findings)
    if args.json:
        print(json.dumps({"ok": ok, "indexes": findings}, indent=2))
    else:
        print(f"STRUCTURED_INDEX_CHECK={'PASS' if ok else 'FAIL'} ({len(findings)} entries)")
        for item in findings:
            if item["error"]:
                print(f"{item['path']}: {item['error']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
