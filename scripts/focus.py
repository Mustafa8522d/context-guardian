"""Rank local definitions by keyword evidence and pack whole spans into a budget."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

if __package__:
    from . import read_symbol, repo_map
else:
    import read_symbol
    import repo_map

BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
STOP = set("a an and at by fix for from how in is of on or the to with".split())
LANGUAGES = {"py": "python", "rs": "rust", "gd": "gdscript", "js": "javascript"}


def words(value: str) -> set[str]:
    tokens = set(re.findall(r"[^\W_]+", BOUNDARY.sub(" ", value).casefold())) - STOP
    return {
        word[:-1] if len(word) > 4 and word.endswith("s")
        and not word.endswith(("ss", "us", "is")) else word
        for word in tokens
    }


def units(text: str) -> int:
    """Conservative rounding of the four UTF-8 bytes per token heuristic."""
    return (len(text.encode("utf-8")) + 3) // 4


def sources(root: Path) -> Iterator[Path]:
    """Walk in stable order with parent and nested ignore rules."""
    top = repo_map.get_git_root(root)
    parents: list[Path] = []
    if top and top in root.parents:
        parents = list(reversed(root.parents[:root.parents.index(top) + 1]))
    # Each child inherits only its ancestors' rules, never those of sibling trees.
    matchers = {root: repo_map.IgnoreMatcher(root, extra_roots=parents)}
    for current, dirs, files in os.walk(root):
        folder = Path(current)
        matcher = matchers.pop(folder)
        children = []
        for name in sorted(dirs):
            path = folder / name
            if repo_map.is_ignored_dir(name) or is_link(path) or matcher.is_ignored(path, True):
                continue
            child = repo_map.IgnoreMatcher(path)
            child.rules = matcher.rules + child.rules
            matchers[path] = child
            children.append(name)
        dirs[:] = children
        for name in sorted(files):
            path = folder / name
            if (path.suffix.lower() in repo_map.EXT_TO_LANG and not repo_map.is_ignored_file(name)
                    and not is_link(path) and not matcher.is_ignored(path, False)):
                yield path


def is_link(path: Path) -> bool:
    try:
        info = path.lstat()
    except OSError:
        return True
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


@dataclass
class Match:
    path: str
    name: str
    start: int
    end: int
    hits: dict[str, int]
    exact: int
    block: str


def search(root: Path, query: str, budget: int = 3000, limit: int = 8) -> dict:
    """Score each query term once per definition. Name hits outweigh body hits."""
    root = root.resolve()
    terms = words(query)
    identifiers = set(re.findall(r"[\w.$:~]+", query.casefold())) - STOP
    if not terms or budget < 1 or limit < 1:
        raise ValueError("provide searchable terms and a positive budget and limit")
    candidates = []
    frequency: Counter[str] = Counter()
    scanned = skipped = 0
    for path in sources(root):
        try:
            info = path.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > repo_map.MAX_FILE_BYTES:
                skipped += 1
                continue
            text = path.read_text(encoding="utf-8-sig")
            if "\0" in text:
                skipped += 1
                continue
            lines = text.splitlines()
            ext = path.suffix.lower()
            spans, _ = read_symbol.find_symbols(text, lines, ext)
        except (OSError, UnicodeError, RecursionError):
            skipped += 1
            continue

        scanned += 1
        rel = path.relative_to(root).as_posix()
        path_hits = terms & words(rel)
        lang = repo_map.EXT_TO_LANG[ext]
        language = LANGUAGES.get(lang, lang) if ext not in (".ts", ".tsx") else "typescript"
        for name, start, end in spans:
            leaf = re.split(r"::|\.", name)[-1]
            body_hits = terms & words("\n".join(lines[start - 1:end]))
            name_hits = terms & words(leaf)
            qualified_hits = terms & words(name)
            if not (body_hits or qualified_hits or path_hits):
                continue
            hits = {term: 2 for term in path_hits}
            hits.update({term: 3 for term in body_hits})
            hits.update({term: 4 for term in qualified_hits})
            hits.update({term: 8 for term in name_hits})
            if language in terms:
                hits.setdefault(language, 1)
            exact = 2 if name.casefold() in identifiers else int(leaf.casefold() in identifiers)
            if len(terms) > 1 and len(hits) == 1:
                exact = 0
            frequency.update(hits.keys())
            block = read_symbol.format_span(rel, name, lines, start, end, end - start + 1, True)
            if units(block + "\n") > budget:
                block = ""  # Keep ranking evidence, release oversized source text.
            candidates.append(Match(rel, name, start, end, hits, exact, block))

    def rank(item: Match) -> tuple:
        # Prefer rare words over terms shared by many definitions.
        score = sum(weight * 1000 // frequency[word].bit_length()
                    for word, weight in item.hits.items())
        return (-item.exact, -score, -len(item.hits), len(item.block), item.path, item.start)

    selected: list[Match] = []
    context = ""
    oversized = 0
    # When multiple terms match together, avoid filling the budget with incidental hits.
    minimum = 2 if any(c.block and len(c.hits) >= 2 for c in candidates) else 1
    for item in sorted(candidates, key=rank):
        if not item.exact and len(item.hits) < minimum:
            continue
        if any(item.path == other.path and item.start <= other.end and other.start <= item.end
               for other in selected):
            continue
        proposed = context + ("\n" if context else "") + item.block + "\n"
        if not item.block or units(proposed) > budget:
            oversized += 1
            continue
        selected.append(item)
        context = proposed
        if len(selected) == limit:
            break
    return {
        "context": context, "budget": budget, "estimated_tokens": units(context),
        "scanned_files": scanned, "skipped_files": skipped, "over_budget": oversized,
        "matches": [
            {"path": m.path, "symbol": m.name, "start": m.start, "end": m.end,
             "terms": sorted(m.hits)} for m in selected
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cg focus", description=__doc__)
    parser.add_argument("query", help="task, keywords or symbol name")
    parser.add_argument("--path", type=Path, default=Path.cwd(), help="project directory")
    parser.add_argument("--budget", type=int, default=3000, help="estimated context tokens (default: 3000)")
    parser.add_argument("--limit", type=int, default=8, help="maximum definitions (default: 8)")
    parser.add_argument("--json", action="store_true", help="include metadata outside the context budget")
    args = parser.parse_args(argv)
    if not args.path.is_dir():
        parser.error(f"directory not found: {args.path}")
    try:
        result = search(args.path.resolve(), args.query, args.budget, args.limit)
    except ValueError as exc:
        parser.error(str(exc))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        sys.stdout.write(result["context"])
        print(f"{len(result['matches'])} definitions, {result['estimated_tokens']}/{args.budget} "
              f"estimated tokens, {result['scanned_files']} files scanned, "
              f"{result['skipped_files']} skipped, {result['over_budget']} over budget", file=sys.stderr)
    return 0 if result["matches"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
