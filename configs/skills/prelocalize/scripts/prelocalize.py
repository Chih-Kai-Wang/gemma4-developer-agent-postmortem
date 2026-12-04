#!/usr/bin/env python3
"""Deterministic fast pre-localization script for SWE tasks (stdlib only)."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

MAX_CANDIDATES = 5
MAX_TESTS = 3
MAX_LINE_CHARS = 160
MAX_OUTPUT_LINES = 60
GREP_TIMEOUT_SEC = 5.0
SKIP_DIRS = {".git", ".hg", ".svn", ".tox", ".venv", "venv", "__pycache__", "node_modules", "build", "dist"}


def _parse_args(argv: list[str]) -> tuple[Path, list[str]]:
    # run_skill_script materialises the skill into a temp dir and chdirs there (google/adk/tools/skill_toolset.py
    # _build_wrapper_code), so the cwd is NOT the task repo; the harness keeps the repo at /workspace.
    repo_root = Path("/workspace") if Path("/workspace").is_dir() else Path.cwd()
    raw_terms: list[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("--repo", "--path", "-C", "--root") and i + 1 < len(argv):
            repo_root = Path(argv[i + 1])
            i += 2
        elif arg.startswith(("--repo=", "--path=", "--root=")):
            repo_root = Path(arg.split("=", 1)[1])
            i += 1
        elif arg in ("--terms", "--args", "--query"):
            i += 1
        elif arg.startswith("--") and "=" in arg:
            raw_terms.append(arg.split("=", 1)[1])
            i += 1
        elif arg.startswith("-"):
            i += 1
        else:
            raw_terms.append(arg)
            i += 1

    if raw_terms:
        first = Path(raw_terms[0])
        if first.is_dir() and (
            first.is_absolute() or raw_terms[0] in (".", "..") or "/" in raw_terms[0] or os.sep in raw_terms[0] or len(raw_terms) > 1
        ):
            repo_root, raw_terms = first, raw_terms[1:]

    terms: list[str] = []
    for t in raw_terms:
        s = t.strip()
        if s and s not in terms:
            terms.append(s)
    return repo_root.resolve(), terms


def _classify_path(rel_posix: str) -> str | None:
    parts = [p for p in rel_posix.split("/") if p and p != "."]
    if not parts or not parts[-1].endswith(".py"):
        return None
    if any(p.startswith(".") or p in SKIP_DIRS for p in parts) or "docs" in parts:
        return None
    return "test" if "tests" in parts else "source"


def _collect_via_git_grep(repo_root: Path, terms: list[str]) -> list[tuple[str, int, str]] | None:
    cmd = ["git", "grep", "-n", "-F", "-I"]
    for t in terms:
        cmd.extend(["-e", t])
    try:
        proc = subprocess.run(
            cmd, cwd=str(repo_root), capture_output=True, text=True, errors="replace", timeout=GREP_TIMEOUT_SEC, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode not in (0, 1):
        return None
    hits: list[tuple[str, int, str]] = []
    for raw in proc.stdout.splitlines():
        parts = raw.split(":", 2)
        if len(parts) == 3 and parts[1].isdigit():
            hits.append((parts[0].replace("\\", "/").lstrip("./"), int(parts[1]), parts[2]))
    return hits


def _walk_py_files(repo_root: Path) -> list[tuple[str, Path]]:
    results: list[tuple[str, Path]] = []
    for dirpath, dirnames, filenames in os.walk(repo_root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS and d != "docs")
        for fname in sorted(filenames):
            if fname.endswith(".py") and not fname.startswith("."):
                fpath = Path(dirpath) / fname
                try:
                    results.append((fpath.relative_to(repo_root).as_posix(), fpath))
                except ValueError:
                    continue
    return results


def _collect_via_walk(repo_root: Path, terms: list[str]) -> list[tuple[str, int, str]]:
    hits: list[tuple[str, int, str]] = []
    for rel, fpath in _walk_py_files(repo_root):
        try:
            text = fpath.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for idx, line in enumerate(text.splitlines(), start=1):
            if any(t in line for t in terms):
                hits.append((rel, idx, line))
    return hits


def run_prelocalize(repo_root: Path, terms: list[str], max_output_lines: int = MAX_OUTPUT_LINES) -> list[str]:
    if not terms or not repo_root.is_dir():
        return ["prelocalize: no match"]

    raw_hits = _collect_via_git_grep(repo_root, terms)
    if raw_hits is None:
        raw_hits = _collect_via_walk(repo_root, terms)

    src_terms: dict[str, set[str]] = {}
    src_hits: dict[str, int] = {}
    src_lines: dict[str, list[tuple[int, int, str]]] = {}
    test_terms: dict[str, set[str]] = {}
    test_hits: dict[str, int] = {}

    for rel, fpath in _walk_py_files(repo_root):
        if _classify_path(rel) == "test":
            matched_name = {t for t in terms if t in rel or t.lower() in fpath.name.lower()}
            if matched_name:
                test_terms[rel] = matched_name
                test_hits[rel] = len(matched_name)

    for rel, lineno, content in raw_hits:
        kind = _classify_path(rel)
        matched = [t for t in terms if t in content] if kind else []
        if not matched:
            continue
        occ = sum(content.count(t) for t in matched)
        if kind == "source":
            src_terms.setdefault(rel, set()).update(matched)
            src_hits[rel] = src_hits.get(rel, 0) + occ
            src_lines.setdefault(rel, []).append((len(matched), lineno, content))
        elif kind == "test":
            test_terms.setdefault(rel, set()).update(matched)
            test_hits[rel] = test_hits.get(rel, 0) + occ

    if not src_terms:
        return ["prelocalize: no match"]

    ranked_src = sorted(src_terms, key=lambda r: (-len(src_terms[r]), -src_hits[r], r))
    out: list[str] = []
    for rel in ranked_src[:MAX_CANDIDATES]:
        best = sorted(src_lines[rel], key=lambda x: (-x[0], x[1]))[0]
        out.append(f"{rel}:{best[1]}: {best[2].strip()}"[:MAX_LINE_CHARS])

    ranked_tests = sorted(test_terms, key=lambda r: (-len(test_terms[r]), -test_hits[r], r))
    out.extend(ranked_tests[:MAX_TESTS])
    out.append("next: read_file the top candidate around that line")
    return out[:max_output_lines]


def main(argv: list[str] | None = None) -> int:
    try:
        repo_root, terms = _parse_args(sys.argv[1:] if argv is None else argv)
        print("\n".join(run_prelocalize(repo_root, terms)[:MAX_OUTPUT_LINES]))
    except Exception:
        print("prelocalize: no match")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
