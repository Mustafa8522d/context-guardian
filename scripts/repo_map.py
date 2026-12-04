#!/usr/bin/env python3
"""Compact, cross-platform repository map and symbol extractor.

Standard library only. Prints a high-signal project overview (~300-800 tokens)
while ignoring heavy, generated, lockfile, and binary paths across all stacks.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Pattern, Tuple

IGNORED_DIRS = {
    ".git",
    ".ai",
    "node_modules",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "out",
    "coverage",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".pio",
    "binaries",
    "intermediate",
    "saved",
    "deriveddatacache",
    "library",
    "temp",
    "obj",
    "target",
    "vendor",
    ".gradle",
    ".idea",
    ".vs",
}

IGNORED_FILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "cargo.lock",
    "poetry.lock",
    "uv.lock",
}

IGNORED_SUFFIXES = (
    ".min.js",
    ".min.css",
)

IGNORED_EXTS = {
    ".uasset",
    ".umap",
    ".blend",
    ".fbx",
    ".obj",
    ".png",
    ".jpg",
    ".jpeg",
    ".wav",
    ".mp4",
    ".exe",
    ".dll",
    ".so",
    ".o",
    ".bin",
    ".elf",
    ".pdf",
    ".zip",
    ".pyc",
    ".pyo",
    ".pdb",
    ".dylib",
    ".map",
    ".pak",
    ".dds",
    ".tga",
    ".glb",
    ".gltf",
    ".woff",
    ".woff2",
}

CONTROL_KEYWORDS = {
    "if",
    "else",
    "for",
    "while",
    "switch",
    "catch",
    "return",
    "sizeof",
    "typeof",
    "new",
    "delete",
    "throw",
    "using",
    "lock",
    "fixed",
    "foreach",
    "do",
    "case",
    "default",
    "try",
    "finally",
}

MAX_FILE_BYTES = 512 * 1024  # Skip huge/minified files for symbol scan
MAX_SYMBOLS_PER_FILE = 8

# Language regexes: list of (kind_prefix, compiled_pattern, group_index)
LANG_PATTERNS: Dict[str, List[Tuple[str, Pattern[str], int]]] = {
    "py": [
        ("cls", re.compile(r"^\s*class\s+([A-Za-z_]\w*)\b"), 1),
        ("fn", re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\("), 1),
    ],
    "js": [
        ("cls", re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)"), 1),
        ("iface", re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z_$][\w$]*)"), 1),
        ("type", re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z_$][\w$]*)\s*="), 1),
        ("enum", re.compile(r"^\s*(?:export\s+)?enum\s+([A-Za-z_$][\w$]*)"), 1),
        ("fn", re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*[<(]"), 1),
        (
            "fn",
            re.compile(
                r"^\s*(?:export\s+)?(?:const|let)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"
            ),
            1,
        ),
    ],
    "cpp": [
        ("cls", re.compile(r"^\s*(?:template\s*<[^>]*>\s*)?(?:class|struct)\s+(?:[A-Z_][A-Z0-9_]*\s+)*([A-Za-z_]\w*)\s*(?:final\s*)?(?::|\{|$)"), 1),
        ("enum", re.compile(r"^\s*enum\s+(?:class\s+)?([A-Za-z_]\w*)"), 1),
        ("ns", re.compile(r"^\s*namespace\s+([A-Za-z_]\w*)"), 1),
        (
            "fn",
            re.compile(
                r"^\s*(?:(?:virtual|static|inline|explicit|constexpr|friend|extern)\s+)*"
                r"(?:[A-Za-z_][\w:<>*&\s,~]*?\s+)?([A-Za-z_~]\w*(?:::[A-Za-z_~]\w*)?)\s*\([^;{}]*\)"
                r"\s*(?:const\s*)?(?:override\s*)?(?:final\s*)?(?:noexcept(?:\([^)]*\))?\s*)?(?::\s*[^{;]+)?(\{)?\s*$"
            ),
            1,
        ),
    ],
    "cs": [
        (
            "cls",
            re.compile(
                r"^\s*(?:public|private|protected|internal|static|abstract|sealed|partial|\s)+\s*(?:class|struct|interface|record|enum)\s+([A-Za-z_]\w*)"
            ),
            1,
        ),
        (
            "fn",
            re.compile(
                r"^\s*(?:public|private|protected|internal)\s+(?:(?:static|virtual|override|async|abstract|sealed|extern|new|unsafe|readonly)\s+)*(?:[\w<>?\[\],.\s]+?)\s+([A-Za-z_]\w*)\s*(?:<[^>]+>)?\s*\([^;]*\)\s*(?:where\b[^{]*)?(?:\{|=>)"
            ),
            1,
        ),
    ],
    "rs": [
        ("struct", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?struct\s+([A-Za-z_]\w*)"), 1),
        ("enum", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?enum\s+([A-Za-z_]\w*)"), 1),
        ("trait", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?trait\s+([A-Za-z_]\w*)"), 1),
        ("impl", re.compile(r"^\s*impl(?:<[^>]*>)?\s+(?:[A-Za-z_][\w:<>]*\s+for\s+)?([A-Za-z_]\w*)"), 1),
        ("fn", re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_]\w*)"), 1),
    ],
    "go": [
        ("type", re.compile(r"^\s*type\s+([A-Za-z_]\w*)\s+(?:struct|interface)\b"), 1),
        ("fn", re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)\s*\("), 1),
    ],
    "dart": [
        ("cls", re.compile(r"^\s*(?:abstract\s+|base\s+|final\s+|sealed\s+|interface\s+)?(?:class|mixin|enum|extension)\s+([A-Za-z_]\w*)"), 1),
        ("fn", re.compile(r"^(?:[\w<>?]+\s+)+([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:async\s*)?(?:\{|=>)"), 1),
    ],
    "gd": [
        ("cls", re.compile(r"^\s*class_name\s+([A-Za-z_]\w*)"), 1),
        ("cls", re.compile(r"^\s*class\s+([A-Za-z_]\w*)"), 1),
        ("sig", re.compile(r"^\s*signal\s+([A-Za-z_]\w*)"), 1),
        ("fn", re.compile(r"^\s*(?:static\s+)?func\s+([A-Za-z_]\w*)\s*\("), 1),
    ],
}

EXT_TO_LANG: Dict[str, str] = {
    ".py": "py",
    ".pyw": "py",
    ".js": "js",
    ".jsx": "js",
    ".ts": "js",
    ".tsx": "js",
    ".mjs": "js",
    ".cjs": "js",
    ".c": "cpp",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".cxx": "cpp",
    ".h": "cpp",
    ".hh": "cpp",
    ".hpp": "cpp",
    ".hxx": "cpp",
    ".ino": "cpp",
    ".cs": "cs",
    ".rs": "rs",
    ".go": "go",
    ".dart": "dart",
    ".gd": "gd",
}


def configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def is_ignored_dir(name: str) -> bool:
    return name.lower() in IGNORED_DIRS


def is_ignored_file(name: str) -> bool:
    low = name.lower()
    if low in IGNORED_FILES or low.endswith(IGNORED_SUFFIXES):
        return True
    _, ext = os.path.splitext(low)
    return ext in IGNORED_EXTS


def extract_symbols(path: Path, limit: int = MAX_SYMBOLS_PER_FILE) -> List[str]:
    lang = EXT_TO_LANG.get(path.suffix.lower())
    if not lang:
        return []
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return []
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    patterns = LANG_PATTERNS[lang]
    symbols: List[str] = []
    seen = set()

    file_lines = text.splitlines()
    for idx, line in enumerate(file_lines):
        lineno = idx + 1
        if len(line) > 300:
            continue
        for kind, pattern, grp in patterns:
            m = pattern.match(line)
            if not m:
                continue
            if lang == "cpp" and kind == "fn" and not m.group(2):
                # Allman-style: require next non-empty line to begin with '{'
                next_nonempty = ""
                for nxt in file_lines[idx + 1 : idx + 4]:
                    s = nxt.strip()
                    if s:
                        next_nonempty = s
                        break
                if not next_nonempty.startswith("{"):
                    continue
            name = m.group(grp)
            base_name = name.split("::")[-1].lstrip("~")
            if base_name in CONTROL_KEYWORDS:
                continue
            key = (kind, name)
            if key in seen:
                continue
            seen.add(key)
            symbols.append(f"{kind} {name}:{lineno}")
            break
        if len(symbols) >= limit:
            break
    return symbols


def walk_tree(
    root: Path, max_depth: int, max_files: int, include_symbols: bool
) -> Tuple[List[str], int, int, bool]:
    """Return (formatted_lines, shown_files, total_files_seen, truncated)."""
    lines: List[str] = [f"{root.name}/"]
    shown_files = 0
    total_files = 0
    truncated = False

    def _visit(current: Path, depth: int, prefix: str) -> None:
        nonlocal shown_files, total_files, truncated
        if depth > max_depth:
            return
        try:
            entries = sorted(
                current.iterdir(),
                key=lambda p: (not p.is_dir(), p.name.lower()),
            )
        except OSError:
            return

        dirs: List[Path] = []
        files: List[Path] = []
        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir():
                    if not is_ignored_dir(entry.name):
                        dirs.append(entry)
                elif entry.is_file():
                    if not is_ignored_file(entry.name):
                        files.append(entry)
            except OSError:
                continue

        total_files += len(files)

        for f in files:
            if shown_files >= max_files:
                truncated = True
                continue
            shown_files += 1
            entry_line = f"{prefix}{f.name}"
            if include_symbols:
                syms = extract_symbols(f)
                if syms:
                    entry_line += f"  [{', '.join(syms)}]"
            lines.append(entry_line)

        for d in dirs:
            if depth == max_depth or truncated or shown_files >= max_files:
                lines.append(f"{prefix}{d.name}/ ...")
                if shown_files >= max_files:
                    truncated = True
                continue
            lines.append(f"{prefix}{d.name}/")
            _visit(d, depth + 1, prefix + "  ")

    _visit(root, 1, "  ")
    return lines, shown_files, total_files, truncated


def run_git_cmd(root: Path, args: List[str], max_lines: int = 20) -> Optional[str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    out_lines = [ln.rstrip() for ln in proc.stdout.splitlines() if ln.strip()]
    if not out_lines:
        return ""
    if len(out_lines) > max_lines:
        omitted = len(out_lines) - max_lines
        out_lines = out_lines[:max_lines] + [f"... ({omitted} more lines)"]
    return "\n".join(out_lines)


def get_git_section(root: Path) -> List[str]:
    inside = run_git_cmd(root, ["rev-parse", "--is-inside-work-tree"], max_lines=1)
    if inside != "true":
        return []
    section: List[str] = []
    status = run_git_cmd(root, ["status", "--short"], max_lines=20)
    diff_stat = run_git_cmd(root, ["diff", "--stat"], max_lines=15)
    if status:
        section.append("\n[git status --short]")
        section.append(status)
    if diff_stat:
        section.append("\n[git diff --stat]")
        section.append(diff_stat)
    if not section:
        section.append("\n[git] clean working tree")
    return section


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Print a compact, high-signal project map."
    )
    parser.add_argument(
        "--path",
        default=".",
        help="Target project directory (default: current directory).",
    )
    parser.add_argument(
        "--depth",
        type=int,
        default=3,
        help="Maximum directory traversal depth (default: 3).",
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=80,
        help="Maximum number of files to display (default: 80).",
    )
    parser.add_argument(
        "--symbols",
        action="store_true",
        help="Extract key classes/structs/functions/components with line numbers.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    configure_stdio()
    args = parse_args(argv)
    root = Path(args.path).resolve()
    if not root.exists() or not root.is_dir():
        print(f"Error: directory not found: {root}", file=sys.stderr)
        return 1

    depth = max(1, args.depth)
    max_files = max(1, args.max_files)
    tree_lines, shown, total, truncated = walk_tree(root, depth, max_files, args.symbols)

    print(f"# Repo Map: {root}")
    print("\n".join(tree_lines))
    if total > shown:
        print(f"... ({total - shown} additional files omitted; max-files={max_files})")
    elif truncated:
        print(f"... (additional directories omitted; max-files={max_files})")

    git_lines = get_git_section(root)
    if git_lines:
        print("\n".join(git_lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
