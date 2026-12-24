"""Offline retrieval measurements. Run from a checkout with Python 3.10+."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import focus  # noqa: E402

# Each fixture has two files, twelve distractors per file and a target after
# the default map's eight-symbol preview. These are parser inputs, never executed.
FIXTURES = [
    ("Python", "billing.py", "invoice discount", "apply_invoice_discount",
     "def invoice_line_{}(price):\n    return price * 2\n",
     "def apply_invoice_discount(total, rebate):\n    return max(0, total - rebate)\n"),
    ("React/TSX", "cart.tsx", "checkout button", "CheckoutButton",
     "export const CartButton{} = () => <button>Cart</button>;\n",
     "export const CheckoutButton = () => {\n  return <button>Pay</button>;\n};\n"),
    ("Unreal-style C++", "Pawn.cpp", "player sprint speed", "APlayerPawn::GetSprintSpeed",
     "float APlayerPawn::GetWalkSpeed{}() const { return 300.f; }\n",
     "float APlayerPawn::GetSprintSpeed() const\n{\n    return WalkSpeed * 2.f;\n}\n"),
    ("Rust", "parser.rs", "decode packet header", "decode_header",
     "fn decode_body_{}(packet: &[u8]) -> usize { packet.len() }\n",
     "fn decode_header(packet: &[u8]) -> Option<&u8> {\n    packet.first()\n}\n"),
    ("Godot", "hero.gd", "reset jump cooldown", "reset_jump_cooldown",
     "func update_jump_{}():\n    pass\n",
     "func reset_jump_cooldown():\n    cooldown = 0.0\n"),
]

# Real tasks on the checkout's source files. Identify the expected implementation,
# not just a caller, docstring, or CLI argument containing the words.
TASKS = [
    ("trim_log.py", "Fix Rust compiler error handling", "_scan_compiler_diag"),
    ("trim_log.py", "filter duplicate warnings", "preprocess_lines"),
    ("cg_doctor.py", "stale memory references", "inspect_memory_file"),
    ("read_symbol.py", "Python decorator", "find_python_symbols"),
    ("cg_guard_hook.py", "session read warning", "record_session_read"),
    ("repo_map.py", "modified git files", "collect_changed_files"),
    ("trim_log.py", "remove repeated diagnostics", "preprocess_lines"),
    ("cg_doctor.py", "find missing files across sessions", "inspect_memory_file"),
    ("read_symbol.py", "locate matching closing brace", "scan_brace_end"),
]


def measure(root: Path, project: str, filename: str, query: str, symbol: str,
            budget: int, runs: int) -> dict:
    sizes = {p.relative_to(root).as_posix(): p.stat().st_size for p in focus.sources(root)}
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        result = focus.search(root, query, budget=budget, limit=3)
        times.append((time.perf_counter() - start) * 1000)
    ranked = [(item["path"], item["symbol"]) for item in result["matches"]]
    target = (filename, symbol)
    return {
        "project": project, "query": query, "expected": target, "returned": ranked,
        "rank": ranked.index(target) + 1 if target in ranked else None,
        "source_bytes": sum(sizes.values()), "target_file_bytes": sizes[filename],
        "context_bytes": len(result["context"].encode("utf-8")),
        "estimated_tokens": result["estimated_tokens"],
        "median_ms": round(statistics.median(times), 2),
    }


def run(budget: int, runs: int) -> list[dict]:
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for project, filename, query, symbol, template, target in FIXTURES:
            root = Path(tmp) / Path(filename).stem
            root.mkdir()
            for start, name in [(0, filename), (12, "other" + Path(filename).suffix)]:
                filler = "\n".join(template.replace("{}", str(i)) for i in range(start, start + 12))
                text = filler + ("\n" + target if name == filename else "")
                (root / name).write_text(text, encoding="utf-8", newline="\n")
            rows.append(measure(root, project, filename, query, symbol, budget, runs))
    for filename, query, symbol in TASKS:
        rows.append(measure(ROOT / "scripts", "scripts/", filename, query, symbol, budget, runs))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budget", type=int, default=1500)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if min(args.budget, args.runs) <= 0:
        parser.error("budget and runs must be positive")
    rows = run(args.budget, args.runs)
    if args.json:
        print(json.dumps({"budget": args.budget, "runs": args.runs, "rows": rows}, indent=2))
    else:
        print("| Project | Query | Rank | Source bytes | Target file bytes | Context bytes | Median ms |")
        print("| --- | --- | ---: | ---: | ---: | ---: | ---: |")
        for row in rows:
            print(f"| {row['project']} | {row['query']} | {row['rank'] or 'miss'} "
                  f"| {row['source_bytes']} | {row['target_file_bytes']} "
                  f"| {row['context_bytes']} | {row['median_ms']} |")
        for k in (1, 3):
            hits = sum(r["rank"] is not None and r["rank"] <= k for r in rows)
            print(f"Top {k}: {hits}/{len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
