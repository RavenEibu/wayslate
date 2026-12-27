#!/usr/bin/env python3
"""Deterministic, literal Markdown capsule slicer for bounded-context models.

Reads a Markdown file and returns either a compact heading outline or exact,
unmodified literal sections/line ranges with verified line bounds and SHA-256
digests. Never summarizes and never silently truncates.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tomllib
import unicodedata
from pathlib import Path
from typing import Any

HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+[ \t]*)?$")
FENCE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")


class SliceError(ValueError):
    """Raised when a section query is unresolved, ambiguous, or invalid."""

    def __init__(self, message: str, *, code: str = "SLICE_ERROR", details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.details = details or {}


class BudgetExceededError(SliceError):
    """Raised when a requested literal slice exceeds --max-bytes (no silent truncation)."""

    def __init__(self, message: str, *, details: dict[str, Any]):
        super().__init__(message, code="SLICE_BUDGET_EXCEEDED", details=details)


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    norm = norm.casefold()
    return re.sub(r"[^a-z0-9]+", "-", norm).strip("-")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_sections(text: str) -> list[dict[str, Any]]:
    """Parse ATX Markdown headings while ignoring YAML frontmatter and fenced code blocks."""
    raw_lines = text.splitlines(keepends=True)
    total_lines = len(raw_lines)
    if total_lines == 0:
        return []

    start_idx = 0
    if raw_lines[0].strip() == "---":
        for idx in range(1, total_lines):
            if raw_lines[idx].strip() == "---":
                start_idx = idx + 1
                break

    headings: list[dict[str, Any]] = []
    fence_char = ""
    fence_len = 0
    stack: list[tuple[int, str]] = []

    for idx in range(start_idx, total_lines):
        line_no = idx + 1
        stripped = raw_lines[idx].rstrip("\r\n")
        fence_match = FENCE_RE.match(stripped)
        if fence_match:
            token = fence_match.group(1)
            if not fence_char:
                fence_char = token[0]
                fence_len = len(token)
                continue
            if token[0] == fence_char and len(token) >= fence_len and stripped.strip() == token:
                fence_char = ""
                fence_len = 0
                continue
        if fence_char:
            continue

        heading_match = HEADING_RE.match(stripped)
        if not heading_match:
            continue
        level = len(heading_match.group(1))
        title = heading_match.group(2).strip()
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        path = " > ".join(item[1] for item in stack)
        headings.append({
            "index": len(headings) + 1,
            "level": level,
            "title": title,
            "slug": slugify(title),
            "path": path,
            "start_line": line_no,
        })

    for i, item in enumerate(headings):
        shallow_end = headings[i + 1]["start_line"] - 1 if i + 1 < len(headings) else total_lines
        end_line = total_lines
        for j in range(i + 1, len(headings)):
            if headings[j]["level"] <= item["level"]:
                end_line = headings[j]["start_line"] - 1
                break
        while end_line > item["start_line"] and not raw_lines[end_line - 1].strip():
            end_line -= 1
        while shallow_end > item["start_line"] and not raw_lines[shallow_end - 1].strip():
            shallow_end -= 1
        item["end_line"] = end_line
        item["shallow_end_line"] = shallow_end
        content = "".join(raw_lines[item["start_line"] - 1:end_line])
        shallow_content = "".join(raw_lines[item["start_line"] - 1:shallow_end])
        item["lines"] = end_line - item["start_line"] + 1
        item["bytes"] = len(content.encode("utf-8"))
        item["sha256"] = _sha256_text(content)
        item["shallow_lines"] = shallow_end - item["start_line"] + 1
        item["shallow_bytes"] = len(shallow_content.encode("utf-8"))
        item["shallow_sha256"] = _sha256_text(shallow_content)

    return headings


def _outline_entry(item: dict[str, Any], *, shallow: bool = False) -> dict[str, Any]:
    return {
        "index": item["index"],
        "level": item["level"],
        "title": item["title"],
        "slug": item["slug"],
        "path": item["path"],
        "start_line": item["start_line"],
        "end_line": item["shallow_end_line"] if shallow else item["end_line"],
        "lines": item["shallow_lines"] if shallow else item["lines"],
        "bytes": item["shallow_bytes"] if shallow else item["bytes"],
        "sha256": item["shallow_sha256"] if shallow else item["sha256"],
    }


def outline_file(path: Path, *, shallow: bool = False) -> dict[str, Any]:
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise SliceError(f"file not found: {path}", code="FILE_NOT_FOUND")
    text = resolved.read_text(encoding="utf-8")
    sections = parse_sections(text)
    return {
        "file": str(path),
        "file_sha256": _sha256_text(text),
        "total_lines": len(text.splitlines()),
        "total_bytes": len(text.encode("utf-8")),
        "mode": "outline",
        "outline": [_outline_entry(s, shallow=shallow) for s in sections],
    }


def _resolve_section(sections: list[dict[str, Any]], query: str) -> dict[str, Any]:
    raw = query.strip()
    if not raw:
        raise SliceError("empty section query", code="EMPTY_QUERY")

    index_match = re.fullmatch(r"#(\d+)", raw)
    if index_match:
        idx = int(index_match.group(1))
        for item in sections:
            if item["index"] == idx:
                return item
        raise SliceError(
            f"section index #{idx} out of range (1..{len(sections)})",
            code="SECTION_NOT_FOUND",
            details={"available": [s["slug"] for s in sections]},
        )

    folded = raw.casefold()
    norm_query = slugify(raw)
    matchers = (
        lambda s: s["path"].casefold() == folded,
        lambda s: s["title"].casefold() == folded,
        lambda s: bool(norm_query) and s["slug"] == norm_query,
    )
    for predicate in matchers:
        hits = [s for s in sections if predicate(s)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            paths = [f"#{h['index']} {h['path']}" for h in hits]
            raise SliceError(
                f"ambiguous section {query!r}; specify full path or index: {', '.join(paths)}",
                code="SECTION_AMBIGUOUS",
                details={"matches": paths},
            )

    available = [f"#{s['index']} {s['slug']} ({s['path']})" for s in sections]
    raise SliceError(
        f"section {query!r} not found; available: {', '.join(available) or 'none'}",
        code="SECTION_NOT_FOUND",
        details={"available": available},
    )


def slice_sections(
    path: Path,
    queries: list[str],
    *,
    shallow: bool = False,
    max_bytes: int | None = None,
) -> dict[str, Any]:
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise SliceError(f"file not found: {path}", code="FILE_NOT_FOUND")
    text = resolved.read_text(encoding="utf-8")
    raw_lines = text.splitlines(keepends=True)
    sections = parse_sections(text)

    selected: list[dict[str, Any]] = []
    total_slice_bytes = 0
    for query in queries:
        item = _resolve_section(sections, query)
        end_line = item["shallow_end_line"] if shallow else item["end_line"]
        content = "".join(raw_lines[item["start_line"] - 1:end_line])
        size = len(content.encode("utf-8"))
        total_slice_bytes += size
        selected.append({
            "index": item["index"],
            "level": item["level"],
            "title": item["title"],
            "slug": item["slug"],
            "path": item["path"],
            "start_line": item["start_line"],
            "end_line": end_line,
            "lines": end_line - item["start_line"] + 1,
            "bytes": size,
            "sha256": _sha256_text(content),
            "content": content,
        })

    if max_bytes is not None and total_slice_bytes > max_bytes:
        child_outline = []
        for entry in selected:
            children = [
                _outline_entry(s, shallow=True)
                for s in sections
                if entry["start_line"] <= s["start_line"] <= entry["end_line"]
            ]
            child_outline.extend(children)
        raise BudgetExceededError(
            f"requested slice is {total_slice_bytes} bytes, exceeding --max-bytes {max_bytes}; "
            "refusing silent truncation (select a narrower subsection or use --shallow)",
            details={
                "requested_bytes": total_slice_bytes,
                "max_bytes": max_bytes,
                "sub_outline": child_outline,
            },
        )

    return {
        "file": str(path),
        "file_sha256": _sha256_text(text),
        "total_lines": len(raw_lines),
        "total_bytes": len(text.encode("utf-8")),
        "mode": "sections",
        "shallow": shallow,
        "sections": selected,
    }


def slice_lines(path: Path, line_spec: str, *, max_bytes: int | None = None) -> dict[str, Any]:
    match = re.fullmatch(r"(\d+):(\d+)", line_spec.strip())
    if not match:
        raise SliceError(f"invalid --lines range {line_spec!r}; expected START:END (1-based)", code="INVALID_RANGE")
    start, end = int(match.group(1)), int(match.group(2))
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise SliceError(f"file not found: {path}", code="FILE_NOT_FOUND")
    text = resolved.read_text(encoding="utf-8")
    raw_lines = text.splitlines(keepends=True)
    total_lines = len(raw_lines)
    if start < 1 or end < start or end > total_lines:
        raise SliceError(
            f"line range {start}:{end} out of bounds for file with {total_lines} lines",
            code="RANGE_OUT_OF_BOUNDS",
        )
    content = "".join(raw_lines[start - 1:end])
    size = len(content.encode("utf-8"))
    if max_bytes is not None and size > max_bytes:
        raise BudgetExceededError(
            f"requested line range {start}:{end} is {size} bytes, exceeding --max-bytes {max_bytes}; "
            "refusing silent truncation",
            details={"requested_bytes": size, "max_bytes": max_bytes},
        )
    return {
        "file": str(path),
        "file_sha256": _sha256_text(text),
        "total_lines": total_lines,
        "total_bytes": len(text.encode("utf-8")),
        "mode": "lines",
        "start_line": start,
        "end_line": end,
        "lines": end - start + 1,
        "bytes": size,
        "sha256": _sha256_text(content),
        "content": content,
    }


def _git(root: Path, *args: str) -> str:
    try:
        return subprocess.check_output(["git", "-C", str(root), "--no-optional-locks", *args], text=True,
                                       stderr=subprocess.DEVNULL, encoding="utf-8").strip()
    except (OSError, subprocess.CalledProcessError):
        raise SliceError("Git could not answer for this repository", code="SLICE_REPO_MISMATCH") from None


def verify_source(file: Path, source_id: str, workspace: Path, commit: str | None) -> dict[str, Any]:
    """Prove the file belongs to the repository the workspace declares, at the commit asked for."""
    try:
        data = tomllib.loads((workspace / "CONTEXT.toml").read_bytes().decode("utf-8-sig"))
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError):
        raise SliceError("Cannot read the workspace's CONTEXT.toml", code="SLICE_REPO_MISMATCH") from None
    declared = [s for s in data.get("sources", []) if isinstance(s, dict) and s.get("id") == source_id]
    if len(declared) != 1 or not isinstance(declared[0].get("path"), str):
        raise SliceError(f"Source {source_id!r} is not declared with a path", code="SLICE_REPO_MISMATCH")
    root = (workspace / declared[0]["path"]).resolve()
    if not root.is_dir() or Path(_git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise SliceError(f"Source {source_id!r} is not the root of a Git repository", code="SLICE_REPO_MISMATCH")
    target = file.resolve()
    if root not in target.parents:
        raise SliceError(f"The file is not inside source {source_id!r}", code="SLICE_REPO_MISMATCH",
                         details={"source": source_id})
    relative = target.relative_to(root).as_posix()
    head = _git(root, "rev-parse", "--verify", "HEAD")
    report: dict[str, Any] = {"source": source_id, "root": str(root), "head": head, "path": relative}
    if commit:
        resolved = _git(root, "rev-parse", "--verify", commit + "^{commit}")
        try:
            blob = subprocess.check_output(["git", "-C", str(root), "show", f"{resolved}:{relative}"],
                                           stderr=subprocess.DEVNULL)
        except (OSError, subprocess.CalledProcessError):
            raise SliceError("The file does not exist at that commit", code="SLICE_COMMIT_MISMATCH") from None
        # A repository that converts line endings stores LF while the disk file may hold CRLF.
        if blob.replace(b"\r\n", b"\n") != target.read_bytes().replace(b"\r\n", b"\n"):
            raise SliceError("The file on disk differs from that commit", code="SLICE_COMMIT_MISMATCH",
                             details={"commit": resolved})
        report["commit"] = resolved
    else:
        report["clean"] = not _git(root, "status", "--porcelain", "--", relative)
    return report


def _positive_int(value: str) -> int:
    num = int(value)
    if num <= 0:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return num


def configure(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("file", type=Path, help="Markdown capsule or document to inspect")
    parser.add_argument("--outline", action="store_true",
                        help="list headings with line ranges and byte sizes (default if no selector is given)")
    parser.add_argument("--section", action="append", default=[], metavar="QUERY",
                        help="extract exact literal section by title, slug, 'Parent > Child' path, or #index (repeatable)")
    parser.add_argument("--lines", metavar="START:END",
                        help="extract exact 1-based inclusive line range")
    parser.add_argument("--shallow", action="store_true",
                        help="stop section slices before child subheadings")
    parser.add_argument("--max-bytes", type=_positive_int, default=None,
                        help="fail closed if literal output exceeds N bytes (never truncates silently)")
    parser.add_argument("--json", action="store_true", help="emit JSON output")
    parser.add_argument("--source", metavar="ID",
                        help="verify the file belongs to this [[sources]] repository declared in CONTEXT.toml")
    parser.add_argument("--workspace", type=Path, default=None, help="workspace whose CONTEXT.toml declares --source")
    parser.add_argument("--commit", metavar="REV", help="with --source: require the file to match this commit exactly")
    parser.set_defaults(run=run)


def evaluate(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Return the exit code and the report of one request, and print nothing."""
    if args.section and args.lines:
        return 2, {"ok": False, "error": "SLICE_USAGE", "message": "use either --section or --lines, not both"}
    try:
        repo = None
        if args.commit and not args.source:
            raise SliceError("--commit needs --source", code="SLICE_ERROR")
        if args.source:
            repo = verify_source(args.file, args.source, (args.workspace or Path.cwd()).resolve(), args.commit)
        if args.section:
            result = slice_sections(args.file, args.section, shallow=args.shallow, max_bytes=args.max_bytes)
        elif args.lines:
            result = slice_lines(args.file, args.lines, max_bytes=args.max_bytes)
        else:
            result = outline_file(args.file, shallow=args.shallow)
        if repo:
            result["repo"] = repo
    except SliceError as exc:
        return (3 if isinstance(exc, BudgetExceededError) else 2), {
            "ok": False, "error": exc.code, "message": str(exc), **exc.details}
    return 0, result


def _heading(item: dict[str, Any]) -> str:
    return (f"{'  ' * (item['level'] - 1)}#{item['index']} [{item['slug']}] {item['title']} "
            f"(L{item['start_line']}-L{item['end_line']}, {item['bytes']} B)")


def _literal(content: str, out) -> None:
    out.write(content)
    if content and not content.endswith("\n"):
        out.write("\n")


def show(code: int, result: dict[str, Any], *, as_json: bool = False, out=None, err=None) -> None:
    """Print what evaluate() returned: the text to ``out`` and what went wrong to ``err``."""
    out = sys.stdout if out is None else out
    err = sys.stderr if err is None else err
    if code and result["error"] == "SLICE_USAGE":
        print(f"wayslate slice: {result['message']}", file=err)
    elif as_json:
        print(json.dumps(result, indent=2, ensure_ascii=bool(code)), file=out)
    elif code:
        print(f"ERROR {result['error']}: {result['message']}", file=err)
        for item in result.get("sub_outline", []):
            print(_heading(item), file=err)
    elif result["mode"] == "outline":
        print(f"FILE={result['file']} ({result['total_lines']} lines, {result['total_bytes']} B, sha256:{result['file_sha256'][:12]})", file=out)
        if not result["outline"]:
            print("(no Markdown headings found)", file=out)
        for item in result["outline"]:
            print(_heading(item), file=out)
    elif result["mode"] == "lines":
        print(f"# {result['file']}:L{result['start_line']}-L{result['end_line']} ({result['bytes']} B, sha256:{result['sha256'][:12]})", file=out)
        _literal(result["content"], out)
    else:
        for idx, section in enumerate(result["sections"]):
            if idx > 0:
                print(file=out)
            print(f"# {result['file']}:L{section['start_line']}-L{section['end_line']} "
                  f"[{section['path']}] ({section['bytes']} B, sha256:{section['sha256'][:12]})", file=out)
            _literal(section["content"], out)


def run(args: argparse.Namespace) -> int:
    code, result = evaluate(args)
    show(code, result, as_json=args.json)
    return code


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    configure(ap)
    raise SystemExit(run(ap.parse_args()))
