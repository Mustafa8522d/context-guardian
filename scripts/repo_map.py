#!/usr/bin/env python3
"""Compact, cross-platform repository map and symbol extractor.

Standard library only. Prints a high-signal project overview (~300-800 tokens)
while ignoring heavy, generated, lockfile, binary, and .gitignore/.cgignore paths.
Supports --changed to map only modified/untracked files in git repositories.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Pattern, Set, Tuple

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
MULTILINE_SIG_EXTS = {
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".cc",
    ".cxx",
    ".hh",
    ".hxx",
    ".ino",
    ".cs",
    ".java",
}
MULTILINE_SKIP_STARTERS = CONTROL_KEYWORDS | {"await", "yield"}
MULTILINE_CALL_BEFORE_PAREN_RE = re.compile(r"(?:\.|->)\s*[A-Za-z_]\w*\s*\(")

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
                r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:<[^>]+>\s*)?(?:\(.*\)|[A-Za-z_$][\w$]*)\s*(?::[^=]+?)?=>"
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
                r"\s*(?:const\s*)?(?:override\s*)?(?:final\s*)?(?:noexcept(?:\([^)]*\))?\s*)?(?::\s*[^{;]+)?(?:(\{).*|\s*)$"
            ),
            1,
        ),
    ],
    "cs": [
        (
            "cls",
            re.compile(
                r"^\s*(?:(?:public|private|protected|internal|static|abstract|sealed|partial|readonly|ref)\s+)*(?:class|struct|interface|record|enum)\s+([A-Za-z_]\w*)"
            ),
            1,
        ),
        (
            "fn",
            re.compile(
                r"^\s*(?:(?:public|private|protected|internal|static|virtual|override|async|abstract|sealed|extern|new|unsafe|partial)\s+)*"
                r"(?:[A-Za-z_][\w<>?\[\],.\s]*?)\s+([A-Za-z_]\w*)\s*(?:<[^>]+>)?\s*\([^;{}]*\)\s*(?:where\b[^{;]*)?(?:(\{|=>).*|\s*)$"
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
    "java": [
        ("cls", re.compile(r"^\s*(?:(?:public|private|protected|static|final|abstract|sealed|non-sealed)\s+)*(?:class|interface|enum|record)\s+([A-Za-z_]\w*)"), 1),
        ("fn", re.compile(r"^\s*(?:(?:public|private|protected|static|final|synchronized|abstract|default|native)\s+)+(?:<[^>]+>\s+)?(?:[\w<>\[\],.?]+\s+)+([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:throws\s+[^{;]+)?(?:(\{).*|\s*)$"), 1),
    ],
    "kt": [
        ("cls", re.compile(r"^\s*(?:(?:public|private|protected|internal|open|abstract|sealed|data|value|enum|inner|annotation)\s+)*(?:class|interface|object)\s+([A-Za-z_]\w*)"), 1),
        ("fn", re.compile(r"^\s*(?:(?:public|private|protected|internal|open|override|suspend|inline|tailrec|operator|infix)\s+)*fun\s+(?:<[^>]+>\s+)?(?:[A-Za-z_][\w<>?.*]*\.)?([A-Za-z_]\w*)\s*\("), 1),
    ],
    "swift": [
        ("cls", re.compile(r"^\s*(?:(?:public|private|internal|fileprivate|open|final|indirect)\s+)*(?:class|struct|enum|protocol|actor|extension)\s+([A-Za-z_]\w*)"), 1),
        ("fn", re.compile(r"^\s*(?:(?:public|private|internal|fileprivate|open|static|class|override|mutating|nonmutating)\s+)*func\s+([A-Za-z_]\w*)\s*[<(]"), 1),
    ],
    "php": [
        ("cls", re.compile(r"^\s*(?:(?:abstract|final|readonly)\s+)*(?:class|interface|trait|enum)\s+([A-Za-z_]\w*)"), 1),
        ("fn", re.compile(r"^\s*(?:(?:public|private|protected|static|abstract|final)\s+)*function\s+&?\s*([A-Za-z_]\w*)\s*\("), 1),
    ],
    "sql": [
        ("tbl", re.compile(r"^\s*CREATE\s+(?:OR\s+REPLACE\s+)?(?:TEMP(?:ORARY)?\s+)?(?:TABLE|VIEW|MATERIALIZED\s+VIEW)\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z_][\w.]*)", re.IGNORECASE), 1),
        ("fn", re.compile(r"^\s*CREATE\s+(?:OR\s+REPLACE\s+)?(?:FUNCTION|PROCEDURE|TRIGGER)\s+([A-Za-z_][\w.]*)", re.IGNORECASE), 1),
    ],
    "proto": [
        ("msg", re.compile(r"^\s*(?:message|service|enum)\s+([A-Za-z_]\w*)"), 1),
        ("rpc", re.compile(r"^\s*rpc\s+([A-Za-z_]\w*)\s*\("), 1),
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
    ".hlsl": "cpp",
    ".glsl": "cpp",
    ".vert": "cpp",
    ".frag": "cpp",
    ".comp": "cpp",
    ".cs": "cs",
    ".rs": "rs",
    ".go": "go",
    ".dart": "dart",
    ".gd": "gd",
    ".java": "java",
    ".kt": "kt",
    ".kts": "kt",
    ".swift": "swift",
    ".php": "php",
    ".sql": "sql",
    ".proto": "proto",
}


class IgnoreRule:
    """Single parsed .gitignore / .cgignore rule bound to its defining directory."""

    __slots__ = ("pattern", "negated", "dir_only", "anchored", "base_dir")

    def __init__(
        self,
        pattern: str,
        negated: bool,
        dir_only: bool,
        anchored: bool,
        base_dir: Path,
    ) -> None:
        self.pattern = pattern
        self.negated = negated
        self.dir_only = dir_only
        self.anchored = anchored
        self.base_dir = base_dir

    def matches(self, rel_posix: str, name: str, is_dir: bool) -> bool:
        if self.dir_only and not is_dir:
            return False
        if self.anchored:
            if fnmatch.fnmatchcase(rel_posix, self.pattern):
                return True
            if self.pattern.startswith("**/") and fnmatch.fnmatchcase(
                rel_posix, self.pattern[3:]
            ):
                return True
            return False
        return fnmatch.fnmatchcase(name, self.pattern) or fnmatch.fnmatchcase(
            rel_posix, f"*/{self.pattern}"
        )


class IgnoreMatcher:
    """Lightweight stdlib matcher for .gitignore and .cgignore files."""

    def __init__(self, root: Path, extra_roots: Optional[List[Path]] = None) -> None:
        self.root = root.resolve()
        self.rules: List[IgnoreRule] = []
        search_dirs: List[Path] = []
        if extra_roots:
            for r in extra_roots:
                resolved_r = r.resolve()
                if resolved_r not in search_dirs and resolved_r != self.root:
                    search_dirs.append(resolved_r)
        search_dirs.append(self.root)
        for d in search_dirs:
            for fname in (".gitignore", ".cgignore"):
                self._load_file(d / fname)

    def _load_file(self, path: Path) -> None:
        if path.is_symlink() or not path.is_file():
            return
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        base_dir = path.parent.resolve()
        for raw in content.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            negated = line.startswith("!")
            if negated:
                line = line[1:].strip()
            if not line:
                continue
            dir_only = line.endswith("/")
            if dir_only:
                line = line.rstrip("/")
            anchored = "/" in line
            if line.startswith("/"):
                line = line.lstrip("/")
            if line:
                self.rules.append(
                    IgnoreRule(line, negated, dir_only, anchored, base_dir)
                )

    def is_ignored(self, path: Path, is_dir: bool) -> bool:
        if not self.rules:
            return False
        resolved_path = path.resolve()
        matched = False
        name = resolved_path.name
        for rule in self.rules:
            try:
                rel_posix = resolved_path.relative_to(rule.base_dir).as_posix()
            except ValueError:
                continue
            if rule.matches(rel_posix, name, is_dir):
                matched = not rule.negated
        return matched


def configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError, AttributeError):
            pass


def is_ignored_dir(name: str) -> bool:
    return name.lower() in IGNORED_DIRS


def is_ignored_file(name: str) -> bool:
    low = name.lower()
    if low in IGNORED_FILES or low.endswith(IGNORED_SUFFIXES):
        return True
    _, ext = os.path.splitext(low)
    return ext in IGNORED_EXTS


def _strip_inline_line_comment(line: str) -> str:
    """Strip trailing `//...` comment outside quotes."""
    quote: Optional[str] = None
    i = 0
    length = len(line)
    while i < length:
        ch = line[i]
        if quote is not None:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
            i += 1
            continue
        if ch == "/" and i + 1 < length and line[i + 1] == "/":
            return line[:i]
        i += 1
    return line


def _try_join_multiline_sig(
    file_lines: List[str], start_idx: int
) -> Optional[Tuple[str, int]]:
    """Join up to 7 continuation lines for a wrapped C/C++/C#/Java signature.

    Strips inline trailing `//...` comments on each joined line and returns
    (normalized_line, end_idx) if a balanced ')' is found and the line does not
    look like a comment, control statement, or function call.
    """
    first = _strip_inline_line_comment(file_lines[start_idx])
    stripped = first.lstrip()
    if not stripped or stripped.startswith(("/*", "*", "#")):
        return None
    if "(" not in stripped or first.count("(") <= first.count(")"):
        return None
    tok = re.match(r"([A-Za-z_]\w*)", stripped)
    if tok and tok.group(1) in MULTILINE_SKIP_STARTERS:
        return None
    before_paren = stripped.split("(", 1)[0]
    if "=" in before_paren and "operator" not in before_paren:
        return None
    if MULTILINE_CALL_BEFORE_PAREN_RE.search(stripped):
        return None

    parts = [stripped]
    open_count = first.count("(")
    close_count = first.count(")")
    end_idx = start_idx

    for offset in range(1, 8):
        nxt_idx = start_idx + offset
        if nxt_idx >= len(file_lines):
            break
        nxt_raw = file_lines[nxt_idx]
        if len(nxt_raw) > 300:
            return None
        nxt_s = _strip_inline_line_comment(nxt_raw).strip()
        if not nxt_s:
            continue
        parts.append(nxt_s)
        open_count += nxt_s.count("(")
        close_count += nxt_s.count(")")
        end_idx = nxt_idx
        if close_count >= open_count:
            break

    if close_count < open_count:
        return None

    joined = re.sub(r"\s+", " ", " ".join(parts)).strip()
    if len(joined) > 600:
        return None
    # Reject bare multi-line calls or statements ending in ';' (unless C# '=> expr;')
    if joined.endswith(";") and "=>" not in joined:
        return None
    return joined, end_idx


def extract_symbols(path: Path, limit: int = MAX_SYMBOLS_PER_FILE) -> List[str]:
    suffix = path.suffix.lower()
    lang = EXT_TO_LANG.get(suffix)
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
    seen_classes: Set[str] = set()
    allow_multiline = suffix in MULTILINE_SIG_EXTS

    file_lines = text.splitlines()
    n = len(file_lines)
    idx = 0
    while idx < n:
        line = file_lines[idx]
        lineno = idx + 1
        if len(line) > 300:
            idx += 1
            continue

        candidate_line = line
        end_idx = idx
        is_multiline = False
        if allow_multiline:
            joined_res = _try_join_multiline_sig(file_lines, idx)
            if joined_res is not None:
                candidate_line, end_idx = joined_res
                is_multiline = end_idx > idx

        matched_multiline = False
        for kind, pattern, grp in patterns:
            m = pattern.match(candidate_line)
            if not m:
                continue
            if lang in ("cpp", "cs", "java") and kind == "fn" and not m.group(2):
                # Allman-style: require next non-empty line after signature to begin with '{' or '=>'
                # (skipping optional C# `where ...` or C++ initializer `:` lines)
                found_body = False
                for nxt in file_lines[end_idx + 1 : end_idx + 5]:
                    s = nxt.strip()
                    if not s:
                        continue
                    if s.startswith(("{", "=>")):
                        found_body = True
                        break
                    if s.startswith(("where ", ":")):
                        continue
                    break
                if not found_body:
                    continue
            name = m.group(grp)
            base_name = name.split("::")[-1].lstrip("~")
            if base_name in CONTROL_KEYWORDS:
                continue
            if is_multiline and kind == "fn" and lang == "cpp":
                # Filter out multi-line bare function calls lacking a return type / scope / class ctor
                prefix_before_name = candidate_line[: m.start(grp)].strip()
                if not prefix_before_name and "::" not in name and not name.startswith("~") and base_name not in seen_classes:
                    continue
            if kind == "cls":
                seen_classes.add(base_name)
            key = (kind, name)
            if key in seen:
                if is_multiline:
                    matched_multiline = True
                break
            seen.add(key)
            symbols.append(f"{kind} {name}:{lineno}")
            if is_multiline:
                matched_multiline = True
            break

        if len(symbols) >= limit:
            break
        idx = (end_idx + 1) if matched_multiline else (idx + 1)
    return symbols


def walk_tree(
    root: Path,
    max_depth: int,
    max_files: int,
    include_symbols: bool,
    matcher: Optional[IgnoreMatcher] = None,
) -> Tuple[List[str], int, int, bool]:
    """Return (formatted_lines, shown_files, total_files_seen, truncated)."""
    root = root.resolve()
    if matcher is None:
        matcher = IgnoreMatcher(root)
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
                    if not is_ignored_dir(entry.name) and not matcher.is_ignored(
                        entry, True
                    ):
                        dirs.append(entry)
                elif entry.is_file():
                    if not is_ignored_file(entry.name) and not matcher.is_ignored(
                        entry, False
                    ):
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


def run_git_cmd(root: Path, args: List[str], max_lines: Optional[int] = 20) -> Optional[str]:
    try:
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=false", *args],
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
    if max_lines is not None and len(out_lines) > max_lines:
        omitted = len(out_lines) - max_lines
        out_lines = out_lines[:max_lines] + [f"... ({omitted} more lines)"]
    return "\n".join(out_lines)


def get_git_root(root: Path) -> Optional[Path]:
    inside = run_git_cmd(root, ["rev-parse", "--is-inside-work-tree"], max_lines=1)
    if inside != "true":
        return None
    toplevel_str = run_git_cmd(root, ["rev-parse", "--show-toplevel"], max_lines=1)
    return Path(toplevel_str).resolve() if toplevel_str else None


def collect_changed_files(
    root: Path,
    max_files: int,
    include_symbols: bool,
    matcher: Optional[IgnoreMatcher] = None,
) -> Optional[Tuple[List[str], int, int]]:
    """Collect modified, staged, and untracked files under root via git.

    Returns None if not inside a git work tree, else (lines, shown, total).
    """
    root = root.resolve()
    repo_top = get_git_root(root)
    if repo_top is None:
        return None
    if matcher is None:
        matcher = IgnoreMatcher(root, extra_roots=[repo_top])

    rel_candidates: Set[str] = set()
    for git_args in (
        ["diff", "--name-only", "--relative", "--", "."],
        ["diff", "--name-only", "--cached", "--relative", "--", "."],
        ["ls-files", "--others", "--exclude-standard", "--", "."],
    ):
        out = run_git_cmd(root, git_args, max_lines=None)
        if out:
            rel_candidates.update(out.splitlines())

    valid_files: List[Tuple[str, Path]] = []
    for rel in sorted(rel_candidates, key=str.lower):
        candidate = (root / rel).resolve()
        if not candidate.is_file():
            continue
        try:
            sub_rel = candidate.relative_to(root)
        except ValueError:
            continue
        if any(is_ignored_dir(part) for part in sub_rel.parts[:-1]):
            continue
        # Check directory ignore rules (.gitignore / .cgignore) on all ancestor dirs under root
        parent_ignored = False
        cur_parent = root
        for part in sub_rel.parts[:-1]:
            cur_parent = cur_parent / part
            if matcher.is_ignored(cur_parent, True):
                parent_ignored = True
                break
        if parent_ignored:
            continue
        if is_ignored_file(candidate.name) or matcher.is_ignored(candidate, False):
            continue
        valid_files.append((sub_rel.as_posix(), candidate))

    total = len(valid_files)
    lines: List[str] = [f"{root.name}/ (changed files)"]
    if total == 0:
        lines.append("  (no modified or untracked files)")
        return lines, 0, 0

    shown = 0
    for rel_posix, fpath in valid_files:
        if shown >= max_files:
            break
        shown += 1
        entry_line = f"  {rel_posix}"
        if include_symbols:
            syms = extract_symbols(fpath)
            if syms:
                entry_line += f"  [{', '.join(syms)}]"
        lines.append(entry_line)
    return lines, shown, total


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
    parser.add_argument(
        "--changed",
        action="store_true",
        help="Only map modified, staged, and untracked files in git (falls back to full map outside git).",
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
    repo_top = get_git_root(root)
    matcher = IgnoreMatcher(root, extra_roots=[repo_top] if repo_top else None)

    if args.changed:
        changed_result = collect_changed_files(
            root, max_files, args.symbols, matcher
        )
        if changed_result is not None:
            tree_lines, shown, total = changed_result
            print(f"# Repo Map (changed): {root}")
            print("\n".join(tree_lines))
            if total > shown:
                print(
                    f"... ({total - shown} additional changed files omitted; max-files={max_files})"
                )
            git_lines = get_git_section(root)
            if git_lines:
                print("\n".join(git_lines))
            return 0

    tree_lines, shown, total, truncated = walk_tree(
        root, depth, max_files, args.symbols, matcher
    )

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
