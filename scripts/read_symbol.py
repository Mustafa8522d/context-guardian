#!/usr/bin/env python3
"""Symbol extractor for complete function, class, struct, and method definitions.

Standard library only. Given a file path and a symbol name (e.g., `Tick`,
`GameActor::Tick`, `~GameActor`, or `IgnoreMatcher.is_ignored`), extracts the
complete enclosing definition with leading doc-comments/decorators and line numbers.
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path
from typing import List, Optional, Tuple

SINGLE_QUOTE_STRING_EXTS = {
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".mjs",
    ".cjs",
    ".php",
    ".dart",
    ".sql",
}

CONTROL_NAMES = {
    "if",
    "else",
    "for",
    "while",
    "switch",
    "catch",
    "foreach",
    "synchronized",
    "lock",
    "using",
    "fixed",
    "return",
    "sizeof",
    "typeof",
    "delete",
    "new",
    "throw",
    "await",
    "yield",
}


def configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError, AttributeError):
            pass


def normalize_query(symbol: str) -> Tuple[Optional[str], str]:
    """Split 'Owner::member' or 'Owner.member' into (owner, base_name)."""
    if "::" in symbol:
        parts = symbol.split("::")
        return "::".join(parts[:-1]), parts[-1]
    if "." in symbol:
        parts = symbol.split(".")
        return ".".join(parts[:-1]), parts[-1]
    return None, symbol


def include_leading_comments(
    lines: List[str], start_lineno: int, comment_prefixes: Tuple[str, ...]
) -> int:
    """Walk upward from start_lineno (1-based) to capture contiguous decorators/attributes/docblocks."""
    idx = start_lineno - 2
    in_block_comment = False
    captured = 0
    while idx >= 0 and captured < 20:
        stripped = lines[idx].strip()
        if not stripped:
            break
        if in_block_comment:
            start_lineno = idx + 1
            captured += 1
            if "/*" in stripped:
                in_block_comment = False
            idx -= 1
            continue
        if stripped.endswith("*/"):
            start_lineno = idx + 1
            captured += 1
            if "/*" not in stripped:
                in_block_comment = True
            idx -= 1
            continue
        if stripped.startswith(comment_prefixes):
            start_lineno = idx + 1
            captured += 1
            idx -= 1
            continue
        break
    return start_lineno


def find_python_symbols(
    text: str, lines: List[str], symbol: Optional[str]
) -> Tuple[List[Tuple[str, int, int]], List[str]]:
    """Return spans for one symbol, or all definitions when symbol is None."""
    owner_q, base_q = normalize_query(symbol or "")
    matches: List[Tuple[str, int, int]] = []
    available: List[str] = []

    try:
        tree = ast.parse(text)
    except SyntaxError:
        return find_indent_symbols(lines, symbol, is_gd=False)

    def _visit(node: ast.AST, scope: List[str]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                qual_parts = [*scope, child.name]
                qual = ".".join(qual_parts)
                available.append(f"{qual}:{child.lineno}")
                deco_lines = [d.lineno for d in getattr(child, "decorator_list", [])]
                start = min([child.lineno, *deco_lines])
                start = include_leading_comments(lines, start, ("#",))
                end = getattr(child, "end_lineno", None) or child.lineno

                owner_match = (
                    owner_q is None
                    or ".".join(scope) == owner_q
                    or (scope and scope[-1] == owner_q)
                )
                if symbol is None or (child.name == base_q and owner_match):
                    matches.append((qual, start, end))
                _visit(child, qual_parts)

    _visit(tree, [])
    return matches, available


def find_indent_symbols(
    lines: List[str], symbol: Optional[str], is_gd: bool
) -> Tuple[List[Tuple[str, int, int]], List[str]]:
    """Indentation-based fallback for GDScript and broken Python files."""
    _, base_q = normalize_query(symbol or "")
    if is_gd:
        decl_re = re.compile(
            r"^(\s*)(?:static\s+)?(?:func|class_name|class)\s+([A-Za-z_]\w*)\b"
        )
    else:
        decl_re = re.compile(r"^(\s*)(?:async\s+)?(?:def|class)\s+([A-Za-z_]\w*)\b")
    prefixes = ("#", "@")

    matches: List[Tuple[str, int, int]] = []
    available: List[str] = []
    n = len(lines)

    for i, line in enumerate(lines):
        m = decl_re.match(line)
        if not m:
            continue
        indent = len(m.group(1).expandtabs(4))
        name = m.group(2)
        available.append(f"{name}:{i + 1}")
        if symbol is not None and name != base_q:
            continue

        start = include_leading_comments(lines, i + 1, prefixes)
        end = i + 1
        for j in range(i + 1, n):
            s = lines[j].strip()
            if not s or s.startswith("#"):
                continue
            cur_indent = len(
                lines[j][: len(lines[j]) - len(lines[j].lstrip())].expandtabs(4)
            )
            if cur_indent <= indent:
                break
            end = j + 1
        matches.append((name, start, end))

    return matches, available


def _try_skip_char_literal(line: str, k: int) -> Optional[int]:
    """If line[k] == \"'\" begins a valid short char literal on the same line, return index after closing \"'\".

    Returns None for Rust lifetimes (&'static, 'a) and C++14 digit separators (1'000).
    """
    length = len(line)
    # C++14 / Rust / Swift numeric separator: 1'000 or 0xFF'00
    if k > 0 and k + 1 < length and line[k - 1].isalnum() and line[k + 1].isalnum():
        return None
    if k + 2 >= length:
        return None
    nxt = line[k + 1]
    if nxt == "\\":
        # Escaped char literal: '\n', '\'', '\x7f', '\u{1F600}'
        end = k + 2
        while end < length and end <= k + 12:
            if line[end] == "'" and line[end - 1] != "\\":
                return end + 1
            if line[end] == "'" and line[end - 1] == "\\" and end == k + 3 and nxt == "\\":
                # Handles '\\' where k+1='\\', k+2='\\', k+3='\''
                return end + 1
            end += 1
        return None
    # Standard 1-char literal: 'x', '{', '}'
    if line[k + 2] == "'":
        return k + 3
    return None


def scan_brace_end(
    lines: List[str], start_idx: int, ext: str = "", start_col: int = 0
) -> Optional[int]:
    """Scan from start_idx (0-based) to find the closing '}' line (1-based).

    Tracks paren_depth before opening '{' so destructured parameters like
    `({ label }: Props)` or default struct args `Vec3 p = {0, 0}` are ignored.
    Returns None if a top-level ';' is encountered before any '{' (forward decl/prototype).
    """
    depth = 0
    paren_depth = 0
    saw_open = False
    in_block_comment = False
    quote_char: Optional[str] = None
    single_quote_is_string = ext in SINGLE_QUOTE_STRING_EXTS
    ts_like = ext in {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}

    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        k = start_col if idx == start_idx else 0
        length = len(line)
        while k < length:
            ch = line[k]
            nxt = line[k + 1] if k + 1 < length else ""

            if in_block_comment:
                if ch == "*" and nxt == "/":
                    in_block_comment = False
                    k += 2
                    continue
                k += 1
                continue

            if quote_char is not None:
                if ch == "\\":
                    k += 2
                    continue
                if ch == quote_char:
                    quote_char = None
                k += 1
                continue

            if ch == "/" and nxt == "/":
                break
            if ch == "/" and nxt == "*":
                in_block_comment = True
                k += 2
                continue
            if ch in ('"', "`"):
                quote_char = ch
                k += 1
                continue
            if ch == "'":
                if single_quote_is_string:
                    quote_char = "'"
                    k += 1
                    continue
                after_char = _try_skip_char_literal(line, k)
                if after_char is not None:
                    k = after_char
                    continue
                # Otherwise treat as Rust lifetime ('a, &'static) or C++14 separator (1'000)
                k += 1
                continue

            if not saw_open:
                if ch == "(":
                    paren_depth += 1
                    k += 1
                    continue
                if ch == ")":
                    paren_depth = max(0, paren_depth - 1)
                    k += 1
                    continue
                if paren_depth > 0:
                    k += 1
                    continue

            if ch == "{":
                depth += 1
                saw_open = True
            elif ch == "}":
                depth -= 1
                if saw_open and depth <= 0:
                    # Guard TS object return types like `(): { ok: boolean } {`,
                    # `(): Promise<{ ok: boolean }> {`, or `(): { ok: boolean } | null {`
                    if ts_like and idx <= start_idx + 3:
                        rest = line[k + 1 :].lstrip()
                        before_semi = rest.split(";", 1)[0]
                        if rest.startswith(("{", "=>")) or (
                            rest.startswith((">", "|", "&", "[", ","))
                            and ("{" in before_semi or "=>" in before_semi)
                        ):
                            saw_open = False
                            depth = 0
                            k += 1
                            continue
                    return idx + 1
            elif ch == ";" and not saw_open:
                return None
            k += 1

        # Only template backticks (`) may span lines unescaped; reset " and ' at EOL
        if quote_char is not None and quote_char != "`":
            quote_char = None

    return len(lines) if saw_open else None


def scan_statement_end(lines: List[str], start_idx: int) -> int:
    """Scan a concise arrow expression body (without '{') up to ';' or end of line."""
    paren_depth = 0
    for idx in range(start_idx, min(len(lines), start_idx + 30)):
        line = lines[idx]
        for ch in line:
            if ch == "(":
                paren_depth += 1
            elif ch == ")":
                paren_depth = max(0, paren_depth - 1)
            elif ch == ";" and paren_depth == 0:
                return idx + 1
        if paren_depth == 0 and not line.rstrip().endswith(("=>", "+", "-", "?", ":", "&&", "||")):
            return idx + 1
    return start_idx + 1


def find_brace_symbols(
    lines: List[str], symbol: Optional[str], ext: str = ""
) -> Tuple[List[Tuple[str, int, int]], List[str]]:
    """Locate brace-delimited functions, arrow functions, methods, classes, structs, or enums."""
    owner_q, base_q = normalize_query(symbol or "")

    type_decl_re = re.compile(
        r"^\s*(?:template\s*<[^>]*>\s*)?(?:(?:export|default|public|private|protected|internal|static|abstract|sealed|final|open|data|pub(?:\([^)]*\))?)\s+)*"
        r"(?:class|struct|interface|trait|enum|record|type|impl|namespace|message|service|object|protocol|actor)\s+"
        r"(?:[A-Z_][A-Z0-9_]*\s+)*([A-Za-z_$~][\w$]*)\b"
    )
    arrow_fn_re = re.compile(
        r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:<[^>]+>\s*)?(?:\(.*\)|[A-Za-z_$][\w$]*)\s*(?::[^=]+?)?=>\s*(.*)$"
    )
    any_fn_re = re.compile(
        r"^\s*(?=\S)(?!return\b|else\b|case\b|throw\b|new\b|delete\b|await\b|yield\b)"
        r"([\w:<>*&\[\],.?$\s]+?\s+|func\s+(?:\([^)]*\)\s*)?|fn\s+|fun\s+|function\s+&?\s*)?"
        r"(~?[A-Za-z_$][\w$]*(?:::(?:~?[A-Za-z_$][\w$]*))*)\s*(?:<[^>]+>)?\s*\("
    )

    matches: List[Tuple[str, int, int]] = []
    proto_fallbacks: List[Tuple[str, int, int]] = []
    available: List[str] = []
    type_stack: List[Tuple[str, int]] = []  # Stack of (TypeName, end_lineno)

    comment_prefixes = ("//", "#", "@", "#[", "template")

    for i, line in enumerate(lines):
        lineno = i + 1
        while type_stack and lineno > type_stack[-1][1]:
            type_stack.pop()

        if len(line) > 350:
            continue

        tm = type_decl_re.match(line)
        if tm:
            tname = tm.group(1)
            end_ln = scan_brace_end(lines, i, ext)
            if end_ln is not None:
                available.append(f"{tname}:{lineno}")
                owner_names = [t[0] for t in type_stack]
                if (symbol is None or tname == base_q) and (
                    owner_q is None
                    or owner_q in owner_names
                    or "::".join(owner_names) == owner_q
                    or ".".join(owner_names) == owner_q
                ):
                    start_ln = include_leading_comments(lines, lineno, comment_prefixes)
                    matches.append((tname, start_ln, end_ln))
                type_stack.append((tname, end_ln))
                continue

        am = arrow_fn_re.match(line)
        if am:
            aname = am.group(1)
            rhs = am.group(2).strip()
            rhs_col = am.start(2)
            if rhs.startswith("{") or not rhs:
                end_ln = scan_brace_end(lines, i, ext, start_col=rhs_col)
                if end_ln is None:
                    end_ln = scan_statement_end(lines, i)
            else:
                end_ln = scan_statement_end(lines, i)
            available.append(f"{aname}:{lineno}")
            if (symbol is None or aname == base_q) and owner_q is None:
                start_ln = include_leading_comments(lines, lineno, comment_prefixes)
                matches.append((aname, start_ln, end_ln))
            continue

        fm = any_fn_re.match(line)
        if fm:
            prefix_str = (fm.group(1) or "").strip()
            raw_name = fm.group(2)
            short_name = raw_name.split("::")[-1]
            if short_name in CONTROL_NAMES:
                continue

            enclosing_name = type_stack[-1][0] if type_stack else None
            qual = (
                raw_name
                if "::" in raw_name
                else (f"{enclosing_name}.{short_name}" if enclosing_name else short_name)
            )
            end_ln = scan_brace_end(lines, i, ext)
            if end_ln is not None:
                available.append(f"{qual}:{lineno}")

            if symbol is not None and short_name != base_q:
                continue

            if owner_q is not None:
                stack_names = [t[0] for t in type_stack]
                qual_owner = (
                    "::".join(raw_name.split("::")[:-1]) if "::" in raw_name else None
                )
                if (
                    owner_q not in stack_names
                    and owner_q != qual_owner
                    and owner_q != "::".join(stack_names)
                    and owner_q != ".".join(stack_names)
                ):
                    continue

            start_ln = include_leading_comments(lines, lineno, comment_prefixes)
            if end_ln is not None:
                matches.append((qual, start_ln, end_ln))
            elif symbol is not None and ";" in line:
                # Only allow prototype fallback when there is an explicit return-type/modifier prefix
                # OR it is a constructor/destructor declaration inside its matching class/struct.
                is_ctor_or_dtor = bool(
                    short_name.startswith("~")
                    or (enclosing_name and short_name == enclosing_name)
                )
                if prefix_str or is_ctor_or_dtor:
                    proto_fallbacks.append((qual, start_ln, lineno))

    return (matches if matches else proto_fallbacks), available


def find_symbols(
    text: str, lines: List[str], ext: str, symbol: Optional[str] = None
) -> Tuple[List[Tuple[str, int, int]], List[str]]:
    """Use the same language dispatch for targeted reads and full indexing."""
    if ext in (".py", ".pyw"):
        return find_python_symbols(text, lines, symbol)
    if ext == ".gd":
        return find_indent_symbols(lines, symbol, is_gd=True)
    return find_brace_symbols(lines, symbol, ext=ext)


def format_span(
    rel_label: str,
    qual: str,
    lines: List[str],
    start: int,
    end: int,
    max_lines: int,
    show_numbers: bool,
) -> str:
    out: List[str] = [f"# {rel_label}:{start}-{end} ({qual})"]
    span_lines = lines[start - 1 : end]
    truncated = False
    if len(span_lines) > max_lines:
        span_lines = span_lines[:max_lines]
        truncated = True

    width = len(str(start + len(span_lines) - 1))
    for offset, content in enumerate(span_lines):
        ln = start + offset
        if show_numbers:
            out.append(f"{ln:>{width}}: {content}")
        else:
            out.append(content)

    if truncated:
        omitted = (end - start + 1) - max_lines
        out.append(
            f"... [{omitted} lines omitted at --max-lines={max_lines}; narrow to Class.method or raise --max-lines]"
        )
    return "\n".join(out)


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract a complete function, method, class, or struct by symbol name."
    )
    parser.add_argument("file", help="Path to the source file.")
    parser.add_argument(
        "symbol",
        help="Symbol name to extract (e.g., `Tick`, `GameActor::Tick`, `~GameActor`, `MyClass.run`).",
    )
    parser.add_argument(
        "--max-lines",
        type=int,
        default=200,
        help="Maximum lines per matched symbol before truncating (default: 200).",
    )
    parser.add_argument(
        "--no-line-numbers",
        action="store_true",
        help="Omit line number prefixes in output.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    configure_stdio()
    args = parse_args(argv)
    path = Path(args.file)
    if not path.exists() or not path.is_file():
        print(f"Error: file not found: {path}", file=sys.stderr)
        return 1

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"Error reading file: {exc}", file=sys.stderr)
        return 1

    lines = text.splitlines()
    matches, available = find_symbols(text, lines, path.suffix.lower(), args.symbol)

    if not matches:
        hint = f" Available: {', '.join(available[:12])}" if available else ""
        print(
            f"Symbol '{args.symbol}' not found in {args.file}.{hint}",
            file=sys.stderr,
        )
        return 1

    max_lines = max(10, args.max_lines)
    blocks = [
        format_span(
            args.file,
            qual,
            lines,
            start,
            end,
            max_lines,
            not args.no_line_numbers,
        )
        for qual, start, end in matches
    ]
    print("\n\n".join(blocks))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
