#!/usr/bin/env python3
"""Noise-reducing log trimmer and exit-code-preserving command wrapper.

Standard library only. Reads stdin, --file, or runs `-- <command...>`, strips ANSI
escapes, collapses progress noise and duplicate warnings, preserves errors with
+/-3 lines of context, head/tail/summary lines, and enforces a --max-lines cap.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

ANSI_RE = re.compile(
    r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\-_])"
)

CRITICAL_RE = re.compile(
    r"\b(?:error|errors|fail|failed|failure|failures|exception|traceback|fatal|undefined|panic|assert|assertion|unresolved|segfault)\b|(?:Error|Exception)\b",
    re.IGNORECASE,
)

BENIGN_CRITICAL_RE = re.compile(
    r"(?:"
    r"\b(?:0|no|zero|without)\s+(?:errors?|failures?|failed)\b"
    r"|\b(?:errors?|failures?|failed)\s*[:=]\s*0\b"
    r"|^\s*(?:Compiling|Building|Linking|Scanning|Generating|Copying|Checking)\s+\S+(?:\s+\S+){0,3}\s*$"
    r")",
    re.IGNORECASE,
)

REAL_ERROR_RE = re.compile(
    r"(?:\b(?:fatal|traceback|undefined|panic|unresolved|segfault)\b"
    r"|\b(?:errors?|failures?|failed)\s*[:=]\s*[1-9]\d*\b"
    r"|\b(?:errors?|fail|failed|failures?|exception)\s*[:(!](?!\s*0\b)"
    r"|\b[1-9]\d*\s+(?:errors?|failures?|failed)\b)",
    re.IGNORECASE,
)

WARNING_RE = re.compile(
    r"(?:\bwarning\s*[:(\[]|\bwarn\s*[:(\[]|^\s*warning\b)",
    re.IGNORECASE,
)

SUMMARY_RE = re.compile(
    r"\bexit(?:ed)?\s+(?:code|status|with)\b"
    r"|\breturncode\b"
    r"|\bpassed\b"
    r"|\bsucceeded\b"
    r"|\bfinished\b"
    r"|\bsummary\b"
    r"|\btotal\s*:"
    r"|\bran\s+\d+\s+test\w*\b"
    r"|\bbuild\s+(?:succeeded|complete|finished)\b"
    r"|\bwarnings?\s+generated\b"
    r"|^\s*ok\b",
    re.IGNORECASE,
)

PROGRESS_NOISE_RE = re.compile(
    r"(?:"
    r"^\s*\[\s*\d+(?:\.\d+)?%\s*\]"  # [ 42%]
    r"|^\s*\[\s*\d+\s*/\s*\d+\s*\]"  # [12/100]
    r"|^\s*\d{1,3}(?:\.\d+)?%\s*(?:\||\[|#|=|-|━|█|▓|▒|░)"  # 42% [####]
    r"|(?:[█▓▒░━#]{6,})"  # progress bar blocks
    r"|\b\d+(?:\.\d+)?\s*(?:B|KB|KiB|MB|MiB|GB|GiB)/s\b"  # transfer rates
    r"|\bETA\s*:?\s*\d+[:\dsmh]+"  # ETA 00:12
    r"|^\s*(?:Downloading|Unpacking|Extracting|Fetching|Installing|Compiling|Building|Linking)\s+.*\b\d{1,3}%\b"
    r")",
    re.IGNORECASE,
)

HEAD_KEEP = 10
TAIL_KEEP = 25
CONTEXT_RADIUS = 3
MAX_TRACE_BLOCK_LINES = 25
TRACE_HEAD_KEEP = 10
TRACE_TAIL_KEEP = 14

PY_TRACE_START_RE = re.compile(r"^\s*Traceback \(most recent call last\):\s*$")
PY_TRACE_BRIDGE_RE = re.compile(
    r"^\s*(?:During handling of the above exception, another exception occurred:"
    r"|The above exception was the direct cause of the following exception:)\s*$"
)
PY_TRACE_EXC_RE = re.compile(
    r"^[A-Za-z_][\w.]*(?:Error|Exception|Warning|Exit|Interrupt)\b|^[A-Za-z_][\w.]*:\s"
)

JAVA_TRACE_START_RE = re.compile(
    r"(?:^|\s)(?:[A-Za-z_][\w.$]*(?:Exception|Error)\b|Caused by:|Exception in thread\b)"
)
JAVA_TRACE_CONT_RE = re.compile(
    r"^(?:\s+at\s+\S+|\s+\.\.\.\s+\d+\s+(?:more|common frames omitted)\b|\s*(?:Caused by|Suppressed):)"
)

COMPILER_ERR_START_RE = re.compile(
    r"(?:^|\s)(?:error(?:\[E\d+\])?:|fatal error:)", re.IGNORECASE
)
COMPILER_DIAG_CONT_RE = re.compile(
    r"^(?:"
    r"\s*-->\s+"
    r"|\s*\d*\s*\|"
    r"|\s*[\^~]+(?:\s|$|.*)"
    r"|\s*=\s*(?:note|help):"
    r"|\s*(?:note|help|warning):"
    r"|\S+:\d+(?::\d+)?:\s*(?:(?:note|help|warning):|required from|in instantiation of)"
    r"|\s*(?:in instantiation of|required from|In file included from|from\s+\S+:\d+)"
    r")",
    re.IGNORECASE,
)
CARET_LINE_RE = re.compile(r"^\s*[\^~]+\s*$")


def configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError, AttributeError):
            pass
    if hasattr(sys.stdin, "reconfigure"):
        try:
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError, AttributeError):
            pass


def is_critical_line(line: str) -> bool:
    if not CRITICAL_RE.search(line):
        return False
    if BENIGN_CRITICAL_RE.search(line) and not REAL_ERROR_RE.search(line):
        return False
    return True


def clean_line(raw: str) -> str:
    # Handle carriage-return progress overwrites by keeping the last segment
    if "\r" in raw:
        parts = [p for p in raw.split("\r") if p]
        raw = parts[-1] if parts else ""
    cleaned = ANSI_RE.sub("", raw)
    return cleaned.rstrip()


def preprocess_lines(raw_lines: List[str]) -> Tuple[List[str], int]:
    """Strip ANSI, collapse progress bursts, consecutive & global warning duplicates.

    Returns (processed_lines, collapsed_count).
    """
    processed: List[str] = []
    collapsed_count = 0
    progress_burst = 0
    prev_line: Optional[str] = None
    repeat_count = 0
    seen_warnings: Dict[str, int] = {}
    warning_extra_counts: Dict[str, int] = {}

    def flush_repeats() -> None:
        nonlocal repeat_count, collapsed_count
        if repeat_count > 0 and processed:
            processed[-1] = f"{processed[-1]}  (repeated {repeat_count + 1}x)"
            collapsed_count += repeat_count
            repeat_count = 0

    def flush_progress() -> None:
        nonlocal progress_burst, collapsed_count
        if progress_burst > 0:
            collapsed_count += progress_burst
            progress_burst = 0

    for raw in raw_lines:
        line = clean_line(raw)
        is_critical = is_critical_line(line)
        is_summary = bool(SUMMARY_RE.search(line))

        if not is_critical and not is_summary and PROGRESS_NOISE_RE.search(line):
            flush_repeats()
            progress_burst += 1
            prev_line = None
            continue

        flush_progress()

        # Deduplicate identical warning lines globally (both consecutive and across files)
        if not is_critical and not is_summary and WARNING_RE.search(line):
            flush_repeats()
            prev_line = None
            if line in seen_warnings:
                warning_extra_counts[line] = warning_extra_counts.get(line, 0) + 1
                collapsed_count += 1
                continue
            seen_warnings[line] = len(processed)
            processed.append(line)
            continue

        if prev_line is not None and line == prev_line and line != "":
            repeat_count += 1
            continue

        flush_repeats()
        processed.append(line)
        prev_line = line

    flush_repeats()
    flush_progress()

    for warn_line, extra in warning_extra_counts.items():
        first_idx = seen_warnings[warn_line]
        processed[first_idx] = f"{processed[first_idx]}  (seen {extra + 1}x)"

    return processed, collapsed_count


def _scan_python_traceback(lines: List[str], start: int) -> int:
    """Return inclusive end index of a Python traceback starting at `start`."""
    n = len(lines)
    j = start + 1
    while j < n:
        ln = lines[j]
        if not ln.strip():
            # Allow a blank line only if immediately followed by a chained-exception bridge
            if j + 1 < n and PY_TRACE_BRIDGE_RE.match(lines[j + 1]):
                j += 1
                continue
            break
        if ln[0] in (" ", "\t"):
            j += 1
            continue
        if PY_TRACE_START_RE.match(ln) or PY_TRACE_BRIDGE_RE.match(ln):
            j += 1
            continue
        if PY_TRACE_EXC_RE.match(ln) or is_critical_line(ln):
            j += 1
            # Consume indented continuation lines of multi-line exception message
            while j < n and lines[j] and lines[j][0] in (" ", "\t"):
                j += 1
            # If chained traceback follows immediately, keep scanning
            if j < n and PY_TRACE_BRIDGE_RE.match(lines[j]):
                continue
            if j + 1 < n and not lines[j].strip() and PY_TRACE_BRIDGE_RE.match(lines[j + 1]):
                j += 1
                continue
            break
        break
    return max(start, j - 1)


def _scan_java_trace(lines: List[str], start: int) -> int:
    """Return inclusive end index of a Java/Kotlin stack trace starting at `start`."""
    n = len(lines)
    j = start + 1
    while j < n:
        ln = lines[j]
        if JAVA_TRACE_CONT_RE.match(ln):
            j += 1
            continue
        break
    return max(start, j - 1)


def _scan_compiler_diag(lines: List[str], start: int) -> int:
    """Return inclusive end index of a C++/Rust multi-line compiler diagnostic."""
    n = len(lines)
    j = start + 1
    while j < n:
        ln = lines[j]
        if not ln.strip():
            break
        if COMPILER_DIAG_CONT_RE.match(ln):
            j += 1
            continue
        # Indented source snippet line immediately before a caret/underline line
        if ln[0] in (" ", "\t") and j + 1 < n and (
            CARET_LINE_RE.match(lines[j + 1]) or COMPILER_DIAG_CONT_RE.match(lines[j + 1])
        ):
            j += 1
            continue
        break
    return max(start, j - 1)


def group_trace_blocks(lines: List[str]) -> Tuple[List[str], int, Set[int]]:
    """Group multi-line stack traces and compiler diagnostics, capping any block >25 lines.

    Blocks exceeding MAX_TRACE_BLOCK_LINES (25) keep first 10 lines + 1 omission marker
    + last 14 lines (= 25 lines exact). Returns (updated_lines, extra_omitted_count, trace_line_indices).
    """
    n = len(lines)
    out: List[str] = []
    trace_indices: Set[int] = set()
    omitted_total = 0
    i = 0

    while i < n:
        ln = lines[i]
        block_end: Optional[int] = None

        if PY_TRACE_START_RE.match(ln):
            end = _scan_python_traceback(lines, i)
            if end > i:
                block_end = end
        elif (
            JAVA_TRACE_START_RE.search(ln)
            and i + 1 < n
            and JAVA_TRACE_CONT_RE.match(lines[i + 1])
        ):
            end = _scan_java_trace(lines, i)
            if end > i:
                block_end = end
        elif is_critical_line(ln) and COMPILER_ERR_START_RE.search(ln):
            end = _scan_compiler_diag(lines, i)
            if end > i:
                block_end = end

        if block_end is None:
            out.append(ln)
            i += 1
            continue

        block = lines[i : block_end + 1]
        if len(block) > MAX_TRACE_BLOCK_LINES:
            dropped = len(block) - (TRACE_HEAD_KEEP + TRACE_TAIL_KEEP)
            omitted_total += dropped
            marker = (
                f"[... {dropped} stack/error lines omitted; see --save-raw log ...]"
            )
            kept_block = [
                *block[:TRACE_HEAD_KEEP],
                marker,
                *block[-TRACE_TAIL_KEEP:],
            ]
        else:
            kept_block = block

        start_out = len(out)
        out.extend(kept_block)
        trace_indices.update(range(start_out, len(out)))
        i = block_end + 1

    return out, omitted_total, trace_indices


def select_indices(
    lines: List[str],
    max_lines: int,
    trace_indices: Optional[Set[int]] = None,
) -> Tuple[List[int], Set[int]]:
    """Select line indices to keep, respecting priority and max_lines."""
    n = len(lines)
    if n == 0:
        return [], set()

    critical_indices: Set[int] = set(trace_indices) if trace_indices else set()
    summary_indices: Set[int] = set()
    head_indices: Set[int] = set(range(min(HEAD_KEEP, n)))
    tail_indices: Set[int] = set(range(max(0, n - TAIL_KEEP), n))

    for i, line in enumerate(lines):
        if is_critical_line(line):
            lo = max(0, i - CONTEXT_RADIUS)
            hi = min(n, i + CONTEXT_RADIUS + 1)
            critical_indices.update(range(lo, hi))
        elif SUMMARY_RE.search(line):
            summary_indices.add(i)

    # Priority order when enforcing hard cap:
    # 1) critical (+/-3 context), 2) summary, 3) tail, 4) head
    kept: Set[int] = set()
    budget = max(1, max_lines)

    for group in (critical_indices, summary_indices, tail_indices, head_indices):
        if len(kept) >= budget:
            break
        remaining = budget - len(kept)
        candidates = sorted(group - kept)
        if len(candidates) <= remaining:
            kept.update(candidates)
        else:
            if group is head_indices:
                kept.update(candidates[:remaining])
            else:
                kept.update(candidates[-remaining:])

    return sorted(kept), critical_indices


def render_output(
    lines: List[str],
    kept_indices: List[int],
    critical_indices: Set[int],
    collapsed_count: int,
    max_lines: int,
    display_cap: Optional[int] = None,
) -> List[str]:
    """Render selected lines with gap markers while strictly capping output to max_lines."""
    if not kept_indices:
        return []

    total_omitted = collapsed_count + (len(lines) - len(kept_indices))
    reserve_footer = 1 if total_omitted > 0 else 0

    def build(indices: List[int]) -> List[str]:
        out: List[str] = []
        prev: Optional[int] = None
        for idx in indices:
            if prev is not None and idx > prev + 1:
                gap = idx - prev - 1
                out.append(f"... [{gap} lines omitted] ...")
            out.append(lines[idx])
            prev = idx
        return out

    indices = list(kept_indices)
    rendered = build(indices)
    limit = max(1, max_lines - reserve_footer)

    while len(rendered) > limit and len(indices) > 1:
        # Drop non-critical filler lines before touching any critical (+/-3 context) lines
        drop_pos = 0
        for pos, idx in enumerate(indices):
            if idx not in critical_indices and not SUMMARY_RE.search(lines[idx]):
                drop_pos = pos
                break
        indices.pop(drop_pos)
        rendered = build(indices)

    if len(rendered) > limit:
        rendered = rendered[-limit:]

    final_omitted = collapsed_count + (len(lines) - len(indices))
    if final_omitted > 0:
        shown_cap = display_cap if display_cap is not None else max_lines
        rendered.append(
            f"[trim_log] {final_omitted} noisy/non-critical lines omitted (cap={shown_cap})."
        )
    return rendered[:max_lines]


def run_wrapped_command(cmd: List[str]) -> Tuple[str, int]:
    """Run command capturing merged stdout+stderr and returning (output, exit_code)."""
    resolved = shutil.which(cmd[0]) or cmd[0]
    try:
        proc = subprocess.run(
            [resolved, *cmd[1:]],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        return proc.stdout or "", proc.returncode
    except OSError as exc:
        return f"ERROR: failed to execute '{cmd[0]}': {exc}\n", 127


def parse_args(argv: Optional[List[str]] = None) -> Tuple[argparse.Namespace, List[str]]:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    cmd: List[str] = []
    if "--" in raw_argv:
        sep = raw_argv.index("--")
        cmd = raw_argv[sep + 1 :]
        raw_argv = raw_argv[:sep]

    parser = argparse.ArgumentParser(
        description=(
            "Strip ANSI noise and trim verbose logs while preserving errors and summaries. "
            "Pass `-- <command...>` to execute a command directly and preserve its exit code."
        )
    )
    parser.add_argument(
        "--file",
        help="Path to a log file to trim (reads stdin if omitted and no `-- <cmd>` given).",
    )
    parser.add_argument(
        "--max-lines",
        type=int,
        default=120,
        help="Hard cap on output lines (default: 120).",
    )
    parser.add_argument(
        "--save-raw",
        help="Optional file path (e.g., .ai/last_run.log) to save the full untrimmed log.",
    )
    return parser.parse_args(raw_argv), cmd


def main(argv: Optional[List[str]] = None) -> int:
    configure_stdio()
    args, cmd = parse_args(argv)
    max_lines = max(5, args.max_lines)
    exit_code = 0

    if cmd:
        raw_text, exit_code = run_wrapped_command(cmd)
    elif args.file:
        path = Path(args.file)
        if not path.exists() or not path.is_file():
            print(f"Error: file not found: {path}", file=sys.stderr)
            return 1
        try:
            raw_text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"Error reading file: {exc}", file=sys.stderr)
            return 1
    else:
        raw_text = sys.stdin.read()

    if args.save_raw:
        try:
            raw_out = Path(args.save_raw)
            raw_out.parent.mkdir(parents=True, exist_ok=True)
            raw_out.write_text(raw_text, encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"Warning: could not save raw log to {args.save_raw}: {exc}", file=sys.stderr)

    reserve_exit_line = 1 if (cmd and exit_code != 0) else 0
    effective_cap = max(1, max_lines - reserve_exit_line)

    raw_lines = raw_text.splitlines()
    if raw_lines:
        processed, collapsed_count = preprocess_lines(raw_lines)
        grouped, trace_omitted, trace_indices = group_trace_blocks(processed)
        collapsed_count += trace_omitted
        kept_indices, critical_indices = select_indices(
            grouped, effective_cap, trace_indices=trace_indices
        )
        output = render_output(
            grouped,
            kept_indices,
            critical_indices,
            collapsed_count,
            effective_cap,
            display_cap=max_lines,
        )
        if output:
            print("\n".join(output))

    if cmd and exit_code != 0:
        print(f"[trim_log] command exited with code {exit_code}.")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
