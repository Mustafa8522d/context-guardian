#!/usr/bin/env python3
"""Health check, stale memory detector, workspace initializer, and token savings estimator.

Standard library only. Inspects `.ai/STATE.md` and `.ai/HANDOFF.md` for line-count
bloat, missing/renamed file references, stale symbol references, and `.ai/` git-ignore
hygiene, and estimates token savings from `repo_map.py` and `trim_log.py`.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import read_symbol  # noqa: E402
import repo_map  # noqa: E402
import trim_log  # noqa: E402

STATE_LINE_WARN_THRESHOLD = 80

KNOWN_FILE_EXTS: Set[str] = {
    ".py",
    ".pyw",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".mts",
    ".cts",
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hh",
    ".hpp",
    ".hxx",
    ".ino",
    ".hlsl",
    ".glsl",
    ".wgsl",
    ".vert",
    ".frag",
    ".comp",
    ".cs",
    ".rs",
    ".go",
    ".dart",
    ".gd",
    ".java",
    ".kt",
    ".kts",
    ".swift",
    ".php",
    ".rb",
    ".lua",
    ".zig",
    ".ex",
    ".exs",
    ".sql",
    ".proto",
    ".graphql",
    ".gql",
    ".sh",
    ".bash",
    ".zsh",
    ".ps1",
    ".bat",
    ".cmd",
    ".md",
    ".mdx",
    ".txt",
    ".rst",
    ".json",
    ".jsonc",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".conf",
    ".xml",
    ".html",
    ".htm",
    ".css",
    ".scss",
    ".sass",
    ".less",
    ".vue",
    ".svelte",
    ".astro",
    ".cmake",
    ".gradle",
    ".mk",
    ".tf",
    ".tfvars",
    ".csv",
    ".tsv",
    ".svg",
    ".env",
    ".lock",
}

KNOWN_EXTENSIONLESS_FILES: Set[str] = {
    "makefile",
    "dockerfile",
    "license",
    "procfile",
    "justfile",
    "gemfile",
    "rakefile",
    "vagrantfile",
    "jenkinsfile",
    "readme",
    "changelog",
}

KNOWN_DOTFILES: Set[str] = {
    ".gitignore",
    ".cgignore",
    ".gitattributes",
    ".editorconfig",
    ".env",
    ".npmrc",
    ".nvmrc",
    ".prettierrc",
    ".eslintrc",
    ".dockerignore",
}

BRACE_SYMBOL_EXTS: Set[str] = {
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".mts",
    ".cts",
    ".c",
    ".cc",
    ".cpp",
    ".cxx",
    ".h",
    ".hh",
    ".hpp",
    ".hxx",
    ".ino",
    ".hlsl",
    ".glsl",
    ".wgsl",
    ".vert",
    ".frag",
    ".comp",
    ".cs",
    ".rs",
    ".go",
    ".dart",
    ".java",
    ".kt",
    ".kts",
    ".swift",
    ".php",
    ".proto",
}

SYMBOL_SUPPORTED_EXTS: Set[str] = {".py", ".pyw", ".gd"} | BRACE_SYMBOL_EXTS

NON_SYMBOL_WORDS: Set[str] = {
    "true",
    "false",
    "null",
    "none",
    "nil",
    "nan",
    "stdin",
    "stdout",
    "stderr",
    "eof",
    "lf",
    "crlf",
    "utf8",
    "ascii",
    "json",
    "yaml",
    "toml",
    "xml",
    "html",
    "css",
    "http",
    "https",
    "regex",
    "posix",
    "macos",
    "linux",
    "windows",
    "github",
    "claude",
    "gemini",
    "strict",
    "async",
    "await",
    "const",
    "static",
    "class",
    "struct",
    "return",
    "import",
    "node_modules",
    "__pycache__",
    "deriveddatacache",
}

SHORT_ACRONYM_RE = re.compile(r"^[A-Z][A-Z0-9]{1,3}$")

AI_IGNORE_PATTERNS: Set[str] = {
    ".ai",
    ".ai/",
    "/.ai",
    "/.ai/",
    "**/.ai",
    "**/.ai/",
}

INLINE_CODE_RE = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
LINE_SUFFIX_RE = re.compile(r"(?::\d+(?:-\d+)?|#L\d+(?:-L?\d+)?)$")
DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:[/\\]")
SLASH_EXT_RE = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,9}$")
SYMBOL_TOKEN_RE = re.compile(
    r"^~?[A-Za-z_$][\w$]*(?:(?:::|\.)~?[A-Za-z_$][\w$]*)*$"
)
LINE_REF_ONLY_RE = re.compile(r"^L\d+(?:-L?\d+)?$")
HTML_COMMENT_INLINE_RE = re.compile(r"<!--.*?-->")


def configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError, AttributeError):
            pass
    if hasattr(sys.stderr, "reconfigure"):
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError, AttributeError):
            pass


def _run_git(root: Path, args: List[str]) -> Optional[subprocess.CompletedProcess]:
    try:
        return subprocess.run(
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


def _file_has_ai_ignore(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line in AI_IGNORE_PATTERNS:
            return True
    return False


def _get_git_exclude_path(root: Path) -> Optional[Path]:
    proc = _run_git(root, ["rev-parse", "--git-path", "info/exclude"])
    if proc is None or proc.returncode != 0:
        return None
    raw_path = proc.stdout.strip()
    if not raw_path:
        return None
    return (root / raw_path).resolve()


def check_ai_git_ignored(root: Path) -> Tuple[bool, Optional[bool]]:
    """Return (in_git_repo, is_ai_ignored). is_ai_ignored is None outside git."""
    root = root.resolve()
    inside_proc = _run_git(root, ["rev-parse", "--is-inside-work-tree"])
    if inside_proc is None or inside_proc.returncode != 0 or inside_proc.stdout.strip() != "true":
        return False, None

    # Check both `.ai/` (matches directory-only rules even before `.ai/` exists) and `.ai`.
    saw_clean_no = False
    for target in (".ai/", ".ai"):
        proc = _run_git(root, ["check-ignore", "-q", target])
        if proc is None:
            continue
        if proc.returncode == 0:
            return True, True
        if proc.returncode == 1:
            saw_clean_no = True

    if saw_clean_no:
        return True, False

    # Fallback: inspect .gitignore and info/exclude directly if check-ignore failed.
    candidates: List[Path] = [root / ".gitignore"]
    top = repo_map.get_git_root(root)
    if top is not None and top != root:
        candidates.append(top / ".gitignore")
    exclude_path = _get_git_exclude_path(root)
    if exclude_path is not None:
        candidates.append(exclude_path)
    return True, any(_file_has_ai_ignore(p) for p in candidates)


def init_workspace(root: Path) -> Dict[str, Any]:
    """Create `<root>/.ai/` and idempotently append `.ai/` to git `info/exclude`."""
    root = root.resolve()
    ai_dir = root / ".ai"
    ai_dir_existed = ai_dir.is_dir()
    ai_dir.mkdir(parents=True, exist_ok=True)

    in_git_repo = False
    exclude_path: Optional[Path] = None
    exclude_updated = False
    exclude_already_present = False

    inside_proc = _run_git(root, ["rev-parse", "--is-inside-work-tree"])
    if inside_proc is not None and inside_proc.returncode == 0 and inside_proc.stdout.strip() == "true":
        in_git_repo = True
        exclude_path = _get_git_exclude_path(root)
        if exclude_path is not None:
            exclude_path.parent.mkdir(parents=True, exist_ok=True)
            if _file_has_ai_ignore(exclude_path):
                exclude_already_present = True
            else:
                existing = ""
                if exclude_path.is_file():
                    existing = exclude_path.read_text(encoding="utf-8", errors="replace")
                prefix = ""
                if existing and not existing.endswith("\n"):
                    prefix = "\n"
                with exclude_path.open("a", encoding="utf-8", newline="\n") as fh:
                    fh.write(f"{prefix}.ai/\n")
                exclude_updated = True

    return {
        "action": "init",
        "root": str(root),
        "ai_dir": str(ai_dir),
        "ai_dir_created": not ai_dir_existed,
        "in_git_repo": in_git_repo,
        "exclude_file": str(exclude_path) if exclude_path is not None else None,
        "exclude_updated": exclude_updated,
        "exclude_already_present": exclude_already_present,
    }


def _normalize_file_candidate(token: str) -> Optional[str]:
    """Return normalized repo-relative POSIX path if `token` looks like a local file path."""
    s = token.strip()
    if not s or any(ch.isspace() for ch in s):
        return None
    low = s.lower()
    if low.startswith(("http://", "https://", "ftp://", "file://", "mailto:")) or "://" in s:
        return None
    if any(ch in s for ch in ("<", ">", "*", "?", "[", "]", "{", "}", "|", '"', "'", "(", ")", "=", ",", ";")):
        return None
    if "::" in s:
        return None
    if DRIVE_PREFIX_RE.match(s):
        return None

    # Strip optional line/range suffix like `:10-45`, `:42`, `#L10-L45`
    s = LINE_SUFFIX_RE.sub("", s)
    if not s:
        return None

    # Normalize separators
    s = s.replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]

    if not s or s.startswith("/") or s.endswith("/") or s.startswith("-"):
        return None
    if s == ".ai" or s.startswith(".ai/"):
        return None

    parts = [p for p in s.split("/") if p]
    if not parts or any(p == ".." for p in parts):
        return None

    base = parts[-1]
    base_low = base.lower()
    _, ext = os.path.splitext(base_low)

    if "/" in s:
        if ext in KNOWN_FILE_EXTS or bool(SLASH_EXT_RE.search(base)):
            return s
        if base_low in KNOWN_EXTENSIONLESS_FILES or base_low in KNOWN_DOTFILES:
            return s
        return None

    # Bare filename (no slash): require known file extension, dotfile, or extensionless filename
    # so dotted symbols like `IgnoreMatcher.is_ignored` are never misclassified as files.
    if base_low in KNOWN_DOTFILES or base_low in KNOWN_EXTENSIONLESS_FILES:
        return s
    if ext in KNOWN_FILE_EXTS and base != ext:
        return s
    return None


def _normalize_symbol_candidate(token: str) -> Optional[str]:
    """Return normalized symbol query if `token` looks like a code symbol."""
    s = token.strip()
    if not s or any(ch.isspace() for ch in s):
        return None
    if s.endswith("()"):
        s = s[:-2]
    if len(s) < 2:
        return None
    if LINE_REF_ONLY_RE.match(s):
        return None
    if not SYMBOL_TOKEN_RE.match(s):
        return None
    if s.lower() in NON_SYMBOL_WORDS:
        return None
    # Skip short prose acronyms like CLI, API, AST, URL, JSON, SDK (keep SCREAMING_SNAKE_CASE constants)
    if SHORT_ACRONYM_RE.match(s):
        return None
    return s


def extract_line_references(line: str) -> Tuple[List[str], List[str]]:
    """Extract (file_paths, symbol_candidates) from inline backtick spans on a markdown line."""
    files: List[str] = []
    symbols: List[str] = []
    seen_files: Set[str] = set()
    seen_symbols: Set[str] = set()

    for match in INLINE_CODE_RE.finditer(line):
        raw = match.group(1).strip()
        if not raw:
            continue
        file_cand = _normalize_file_candidate(raw)
        if file_cand is not None:
            if file_cand not in seen_files:
                seen_files.add(file_cand)
                files.append(file_cand)
            continue
        sym_cand = _normalize_symbol_candidate(raw)
        if sym_cand is not None and sym_cand not in seen_symbols:
            seen_symbols.add(sym_cand)
            symbols.append(sym_cand)

    return files, symbols


def _load_source_cached(
    path: Path, file_cache: Optional[Dict[Path, Tuple[str, List[str]]]]
) -> Tuple[str, List[str]]:
    if file_cache is not None and path in file_cache:
        return file_cache[path]
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    if file_cache is not None:
        file_cache[path] = (text, lines)
    return text, lines


def _python_constant_exists(text: str, symbol: str) -> bool:
    """Check top-level or class-level variable/constant assignments in Python AST."""
    owner_q, base_q = read_symbol.normalize_query(symbol)
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return False

    def _targets_match(stmt: ast.AST) -> bool:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id == base_q:
                    return True
        elif isinstance(stmt, ast.AnnAssign):
            if isinstance(stmt.target, ast.Name) and stmt.target.id == base_q:
                return True
        return False

    if owner_q is None:
        for node in tree.body:
            if _targets_match(node):
                return True
        return False

    def _visit_classes(body: List[ast.stmt], scope: List[str]) -> bool:
        for node in body:
            if isinstance(node, ast.ClassDef):
                qual_parts = [*scope, node.name]
                if ".".join(qual_parts) == owner_q or node.name == owner_q:
                    for stmt in node.body:
                        if _targets_match(stmt):
                            return True
                if _visit_classes(node.body, qual_parts):
                    return True
        return False

    return _visit_classes(tree.body, [])


def _brace_const_or_macro_exists(lines: List[str], symbol: str) -> bool:
    """Check `#define` macros or const/var/static declarations for brace-delimited languages."""
    if "::" in symbol or "." in symbol:
        return False
    esc = re.escape(symbol)
    decl_re = re.compile(
        rf"^\s*(?:"
        rf"#\s*define\s+{esc}\b"
        rf"|(?:export\s+)?(?:const|let|var)\s+{esc}\b"
        rf"|(?:pub(?:\([^)]*\))?\s+)?(?:const|static)\s+{esc}\b"
        rf"|(?:(?:public|private|protected|internal|static|final|readonly|constexpr|const)\s+)+(?:[\w:<>*&\[\],.?]+\s+)*{esc}\b\s*[=;]"
        rf")"
    )
    return any(decl_re.match(ln) for ln in lines)


def symbol_exists_in_file(
    path: Path,
    symbol: str,
    file_cache: Optional[Dict[Path, Tuple[str, List[str]]]] = None,
) -> bool:
    """Verify whether `symbol` is defined in `path` via `read_symbol` (with constant fallback)."""
    ext = path.suffix.lower()
    if ext not in SYMBOL_SUPPORTED_EXTS:
        return True
    try:
        text, lines = _load_source_cached(path, file_cache)
    except OSError:
        return False

    if ext in (".py", ".pyw"):
        matches, _ = read_symbol.find_python_symbols(text, lines, symbol)
        if matches:
            return True
        return _python_constant_exists(text, symbol)

    if ext == ".gd":
        matches, _ = read_symbol.find_indent_symbols(lines, symbol, is_gd=True)
        if matches:
            return True
        _, base_q = read_symbol.normalize_query(symbol)
        gd_decl = re.compile(
            rf"^\s*(?:@export\s+)?(?:signal|const|var|enum)\s+{re.escape(base_q)}\b"
        )
        return any(gd_decl.match(ln) for ln in lines)

    matches, _ = read_symbol.find_brace_symbols(lines, symbol, ext=ext)
    if matches:
        return True
    return _brace_const_or_macro_exists(lines, symbol)


def _build_basename_index(root: Path) -> Dict[str, List[Path]]:
    """Map lowercased basenames of non-ignored repo files to their resolved paths."""
    index: Dict[str, List[Path]] = {}
    repo_top = repo_map.get_git_root(root)
    matcher = repo_map.IgnoreMatcher(root, extra_roots=[repo_top] if repo_top else None)
    for dirpath, dirnames, filenames in os.walk(root):
        cur = Path(dirpath)
        dirnames[:] = [
            d
            for d in dirnames
            if not repo_map.is_ignored_dir(d) and not matcher.is_ignored(cur / d, True)
        ]
        for fname in filenames:
            fpath = cur / fname
            if repo_map.is_ignored_file(fname) or matcher.is_ignored(fpath, False):
                continue
            index.setdefault(fname.lower(), []).append(fpath.resolve())
    return index


def inspect_memory_file(
    root: Path,
    rel_path: str,
    file_cache: Optional[Dict[Path, Tuple[str, List[str]]]] = None,
) -> Dict[str, Any]:
    """Inspect a single memory file (e.g. `.ai/STATE.md`) for line count and stale refs."""
    root = root.resolve()
    full_path = root / rel_path
    if not full_path.is_file():
        return {
            "exists": False,
            "path": rel_path,
            "line_count": 0,
            "files_checked": 0,
            "symbols_checked": 0,
            "stale_files": [],
            "stale_symbols": [],
        }

    text = full_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    stale_files: List[Dict[str, Any]] = []
    stale_symbols: List[Dict[str, Any]] = []
    files_checked = 0
    symbols_checked = 0
    basename_index: Optional[Dict[str, List[Path]]] = None

    in_fence = False
    in_html_comment = False

    for lineno, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue

        line = raw_line
        if in_html_comment:
            if "-->" in line:
                line = line.split("-->", 1)[1]
                in_html_comment = False
            else:
                continue
        line = HTML_COMMENT_INLINE_RE.sub("", line)
        if "<!--" in line:
            line = line.split("<!--", 1)[0]
            in_html_comment = True

        file_refs, sym_refs = extract_line_references(line)
        if not file_refs:
            continue

        existing_code_files: List[Tuple[str, Path]] = []
        for fref in file_refs:
            files_checked += 1
            candidate = (root / fref).resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                stale_files.append(
                    {"source": rel_path, "line": lineno, "path": fref}
                )
                continue
            if candidate.exists():
                if candidate.is_file() and candidate.suffix.lower() in SYMBOL_SUPPORTED_EXTS:
                    existing_code_files.append((fref, candidate))
                continue

            # For bare filenames (no '/'), resolve against existing non-ignored files in subdirectories
            if "/" not in fref:
                if basename_index is None:
                    basename_index = _build_basename_index(root)
                resolved_matches = basename_index.get(fref.lower(), [])
                if resolved_matches:
                    for match_path in resolved_matches:
                        if match_path.suffix.lower() in SYMBOL_SUPPORTED_EXTS:
                            existing_code_files.append((fref, match_path))
                    continue

            stale_files.append(
                {"source": rel_path, "line": lineno, "path": fref}
            )

        if existing_code_files and sym_refs:
            for sym in sym_refs:
                symbols_checked += 1
                found = any(
                    symbol_exists_in_file(fpath, sym, file_cache=file_cache)
                    for _, fpath in existing_code_files
                )
                if not found:
                    primary_ref = existing_code_files[0][0]
                    stale_symbols.append(
                        {
                            "source": rel_path,
                            "line": lineno,
                            "path": primary_ref,
                            "symbol": sym,
                        }
                    )

    return {
        "exists": True,
        "path": rel_path,
        "line_count": len(lines),
        "files_checked": files_checked,
        "symbols_checked": symbols_checked,
        "stale_files": stale_files,
        "stale_symbols": stale_symbols,
    }


def estimate_log_savings(root: Path, max_lines: int = 120) -> Optional[Dict[str, Any]]:
    """Compare `<root>/.ai/last_run.log` raw vs trimmed via `trim_log` (~chars/4 tokens)."""
    log_path = root.resolve() / ".ai" / "last_run.log"
    if not log_path.is_file():
        return None
    try:
        raw_text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None

    raw_lines = raw_text.splitlines()
    raw_chars = len(raw_text)
    if raw_lines:
        processed, collapsed_count = trim_log.preprocess_lines(raw_lines)
        grouped, trace_omitted, trace_indices = trim_log.group_trace_blocks(processed)
        collapsed_count += trace_omitted
        kept_indices, critical_indices = trim_log.select_indices(
            grouped, max_lines, trace_indices=trace_indices
        )
        trimmed_lines = trim_log.render_output(
            grouped,
            kept_indices,
            critical_indices,
            collapsed_count,
            max_lines,
            display_cap=max_lines,
        )
    else:
        trimmed_lines = []

    trimmed_text = "\n".join(trimmed_lines)
    trimmed_chars = len(trimmed_text)
    raw_tokens = raw_chars // 4
    trimmed_tokens = trimmed_chars // 4
    saved_tokens = max(0, raw_tokens - trimmed_tokens)
    reduction_pct = (
        max(0.0, round((1.0 - (trimmed_chars / raw_chars)) * 100.0, 1))
        if raw_chars > 0
        else 0.0
    )

    return {
        "log_file": ".ai/last_run.log",
        "raw_lines": len(raw_lines),
        "trimmed_lines": len(trimmed_lines),
        "raw_chars": raw_chars,
        "trimmed_chars": trimmed_chars,
        "raw_tokens_est": raw_tokens,
        "trimmed_tokens_est": trimmed_tokens,
        "saved_tokens_est": saved_tokens,
        "reduction_pct": reduction_pct,
    }


def _collect_non_ignored_source_stats(
    root: Path, matcher: repo_map.IgnoreMatcher
) -> Tuple[int, int]:
    """Return (file_count, total_bytes) across all non-ignored files under `root`."""
    file_count = 0
    total_bytes = 0

    def _scan(current: Path) -> None:
        nonlocal file_count, total_bytes
        try:
            entries = list(current.iterdir())
        except OSError:
            return
        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir():
                    if not repo_map.is_ignored_dir(entry.name) and not matcher.is_ignored(
                        entry, True
                    ):
                        _scan(entry)
                elif entry.is_file():
                    if not repo_map.is_ignored_file(entry.name) and not matcher.is_ignored(
                        entry, False
                    ):
                        file_count += 1
                        total_bytes += entry.stat().st_size
            except OSError:
                continue

    _scan(root)
    return file_count, total_bytes


def estimate_recon_savings(
    root: Path, max_depth: int = 3, max_files: int = 80
) -> Dict[str, Any]:
    """Compare non-ignored source file bytes vs `repo_map.walk_tree(..., include_symbols=True)`."""
    root = root.resolve()
    repo_top = repo_map.get_git_root(root)
    extra_roots = [repo_top] if repo_top is not None else None
    matcher = repo_map.IgnoreMatcher(root, extra_roots=extra_roots)

    source_files, source_bytes = _collect_non_ignored_source_stats(root, matcher)
    map_lines, shown_files, _, _ = repo_map.walk_tree(
        root,
        max_depth=max_depth,
        max_files=max_files,
        include_symbols=True,
        matcher=matcher,
    )
    map_text = "\n".join(map_lines)
    map_bytes = len(map_text.encode("utf-8"))

    source_tokens = source_bytes // 4
    map_tokens = map_bytes // 4
    saved_tokens = max(0, source_tokens - map_tokens)
    reduction_pct = (
        max(0.0, round((1.0 - (map_bytes / source_bytes)) * 100.0, 1))
        if source_bytes > 0
        else 0.0
    )

    return {
        "source_files": source_files,
        "source_bytes": source_bytes,
        "map_bytes": map_bytes,
        "map_shown_files": shown_files,
        "source_tokens_est": source_tokens,
        "map_tokens_est": map_tokens,
        "saved_tokens_est": saved_tokens,
        "reduction_pct": reduction_pct,
    }


def run_doctor(root: Path) -> Dict[str, Any]:
    """Run all memory health, stale reference, git-ignore, and token-savings checks."""
    root = root.resolve()
    ai_dir_exists = (root / ".ai").is_dir()
    in_git_repo, ai_git_ignored = check_ai_git_ignored(root)

    file_cache: Dict[Path, Tuple[str, List[str]]] = {}
    state_info = inspect_memory_file(root, ".ai/STATE.md", file_cache=file_cache)
    handoff_info = inspect_memory_file(root, ".ai/HANDOFF.md", file_cache=file_cache)

    stale_files = [*state_info["stale_files"], *handoff_info["stale_files"]]
    stale_symbols = [*state_info["stale_symbols"], *handoff_info["stale_symbols"]]
    warnings: List[str] = []

    state_over_limit = state_info["exists"] and state_info["line_count"] >= STATE_LINE_WARN_THRESHOLD
    if state_over_limit:
        warnings.append(
            f".ai/STATE.md has {state_info['line_count']} lines "
            f"(recommended < {STATE_LINE_WARN_THRESHOLD})"
        )

    if in_git_repo and ai_dir_exists and ai_git_ignored is False:
        warnings.append(
            ".ai/ is not git-ignored; run cg_doctor.py --init to add .ai/ to local .git/info/exclude"
        )

    recon_savings = estimate_recon_savings(root)
    log_savings = estimate_log_savings(root)

    healthy = not (stale_files or stale_symbols or warnings)

    return {
        "root": str(root),
        "in_git_repo": in_git_repo,
        "ai_dir_exists": ai_dir_exists,
        "ai_git_ignored": ai_git_ignored,
        "memory_files": {
            "STATE.md": {
                "exists": state_info["exists"],
                "path": state_info["path"],
                "line_count": state_info["line_count"],
                "over_limit": state_over_limit,
                "files_checked": state_info["files_checked"],
                "symbols_checked": state_info["symbols_checked"],
            },
            "HANDOFF.md": {
                "exists": handoff_info["exists"],
                "path": handoff_info["path"],
                "line_count": handoff_info["line_count"],
                "files_checked": handoff_info["files_checked"],
                "symbols_checked": handoff_info["symbols_checked"],
            },
        },
        "stale_files": stale_files,
        "stale_symbols": stale_symbols,
        "warnings": warnings,
        "token_savings": {
            "recon": recon_savings,
            "last_run_log": log_savings,
        },
        "healthy": healthy,
    }


def _fmt_bytes(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.1f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


def format_init_result(result: Dict[str, Any]) -> str:
    lines: List[str] = [f"[context-guardian init] {Path(result['root']).name}"]
    if result["ai_dir_created"]:
        lines.append(f"  Created: {result['ai_dir']}")
    else:
        lines.append(f"  Exists:  {result['ai_dir']}")

    if not result["in_git_repo"]:
        lines.append("  Git exclude: skipped (not a git repository)")
    elif result["exclude_updated"]:
        lines.append(f"  Git exclude: added `.ai/` to {result['exclude_file']}")
    elif result["exclude_already_present"]:
        lines.append(f"  Git exclude: `.ai/` already present in {result['exclude_file']}")
    else:
        lines.append("  Git exclude: could not locate git info/exclude")
    return "\n".join(lines)


def format_report(report: Dict[str, Any]) -> str:
    root_name = Path(report["root"]).name
    lines: List[str] = [f"[context-guardian doctor] {root_name}"]

    state = report["memory_files"]["STATE.md"]
    handoff = report["memory_files"]["HANDOFF.md"]

    lines.append("Memory:")
    if not state["exists"] and not handoff["exists"]:
        lines.append("  No .ai/STATE.md or .ai/HANDOFF.md found yet.")
    else:
        if state["exists"]:
            flag = f" [WARN >= {STATE_LINE_WARN_THRESHOLD}]" if state["over_limit"] else ""
            lines.append(
                f"  .ai/STATE.md: {state['line_count']} lines{flag} "
                f"(checked {state['files_checked']} files, {state['symbols_checked']} symbols)"
            )
        else:
            lines.append("  .ai/STATE.md: not found")
        if handoff["exists"]:
            lines.append(
                f"  .ai/HANDOFF.md: {handoff['line_count']} lines "
                f"(checked {handoff['files_checked']} files, {handoff['symbols_checked']} symbols)"
            )
        else:
            lines.append("  .ai/HANDOFF.md: not found")

    if not report["in_git_repo"]:
        lines.append("Git ignore (.ai/): n/a (not a git repo)")
    elif report["ai_git_ignored"]:
        lines.append("Git ignore (.ai/): ignored")
    elif report["ai_dir_exists"]:
        lines.append("Git ignore (.ai/): NOT IGNORED [WARN]")
    else:
        lines.append("Git ignore (.ai/): not configured (run --init when ready)")

    warnings = report["warnings"]
    stale_files = report["stale_files"]
    stale_symbols = report["stale_symbols"]
    if warnings or stale_files or stale_symbols:
        lines.append("Issues:")
        for w in warnings:
            lines.append(f"  [WARN] {w}")
        for sf in stale_files:
            lines.append(
                f"  [STALE FILE] {sf['source']}:{sf['line']} -> `{sf['path']}` (not found)"
            )
        for ss in stale_symbols:
            lines.append(
                f"  [STALE SYMBOL] {ss['source']}:{ss['line']} -> "
                f"`{ss['symbol']}` not found in `{ss['path']}`"
            )

    recon = report["token_savings"]["recon"]
    log_s = report["token_savings"]["last_run_log"]
    lines.append("Token savings (est.):")
    lines.append(
        f"  Recon map: {recon['source_files']} files, "
        f"{_fmt_bytes(recon['source_bytes'])} -> {_fmt_bytes(recon['map_bytes'])} "
        f"(~{recon['saved_tokens_est']:,} tokens saved, {recon['reduction_pct']:.1f}%)"
    )
    if log_s is not None:
        lines.append(
            f"  Last run log: {log_s['raw_lines']} -> {log_s['trimmed_lines']} lines "
            f"(~{log_s['saved_tokens_est']:,} tokens saved, {log_s['reduction_pct']:.1f}%)"
        )
    else:
        lines.append("  Last run log: none (.ai/last_run.log not found)")

    if report["healthy"]:
        lines.append("Status: OK")
    else:
        parts: List[str] = []
        if stale_files:
            parts.append(f"{len(stale_files)} stale file(s)")
        if stale_symbols:
            parts.append(f"{len(stale_symbols)} stale symbol(s)")
        if warnings:
            parts.append(f"{len(warnings)} warning(s)")
        lines.append(f"Status: ISSUES FOUND ({', '.join(parts)})")

    return "\n".join(lines)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Context Guardian health check, stale memory detector, workspace initializer, and token savings estimator."
    )
    parser.add_argument(
        "--path",
        default=".",
        help="Target project directory (default: current directory).",
    )
    parser.add_argument(
        "--init",
        action="store_true",
        help="Create <path>/.ai/ and idempotently add .ai/ to git info/exclude.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if stale memory references or memory health issues are detected.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Print structured JSON output instead of plain text.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    configure_stdio()
    args = parse_args(argv)
    root = Path(args.path).resolve()
    if not root.exists() or not root.is_dir():
        print(f"Error: directory not found: {root}", file=sys.stderr)
        return 1

    if args.init:
        try:
            result = init_workspace(root)
        except OSError as exc:
            print(f"Error initializing workspace: {exc}", file=sys.stderr)
            return 1
        if args.json_output:
            print(json.dumps(result, indent=2))
        else:
            print(format_init_result(result))
        return 0

    report = run_doctor(root)
    if args.json_output:
        print(json.dumps(report, indent=2))
    else:
        print(format_report(report))

    if args.strict and not report["healthy"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
