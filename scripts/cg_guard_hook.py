#!/usr/bin/env python3
"""Optional PreToolUse guard hook for context-guardian (Antigravity & Claude Code).

Standard library only (Python 3.10+). Reads a JSON hook payload from stdin,
auto-detects Antigravity vs Claude Code protocol, blocks wasteful reads of
lockfiles, heavy generated/vendor directories, minified assets, and binary
files, and always exits 0 (failing open on empty or invalid stdin so it never
breaks an agent session).
"""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

READ_TOOLS = {
    "read_file",
    "view_file",
    "Read",
    "read",
}

_READ_TOOLS_LOWER = {name.lower() for name in READ_TOOLS}

BLOCKED_LOCKFILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "cargo.lock",
    "poetry.lock",
    "uv.lock",
}

BLOCKED_DIRS = {
    "node_modules",
    "intermediate",
    "saved",
    "deriveddatacache",
    "binaries",
    "library",
    "temp",
    "obj",
    ".pio",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "coverage",
    ".venv",
    "venv",
    "target",
    "vendor",
    "__pycache__",
}

BLOCKED_SUFFIXES = (
    ".min.js",
    ".min.css",
)

MEDIA_EXTS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".pdf",
}

BLOCKED_EXTS = {
    ".uasset",
    ".umap",
    ".blend",
    ".fbx",
    ".wav",
    ".mp4",
    ".exe",
    ".dll",
    ".so",
    ".o",
    ".bin",
    ".elf",
    ".zip",
    ".pak",
    ".dds",
    ".tga",
    ".glb",
    ".gltf",
    ".woff",
    ".woff2",
    ".pyc",
    ".pdb",
}

_ANTIGRAVITY_PATH_KEYS = (
    "Path",
    "path",
    "AbsolutePath",
    "file_path",
    "TargetFile",
    "file",
)

_CLAUDE_PATH_KEYS = (
    "file_path",
    "path",
    "file",
    "Path",
    "AbsolutePath",
    "TargetFile",
)

_MAX_TRACKED_SESSIONS = 100


def configure_stdio() -> None:
    """Ensure UTF-8 safe stdin/stdout/stderr across Windows and POSIX."""
    for stream_name in ("stdin", "stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass


def detect_protocol(payload: Any) -> str:
    """Detect whether the hook payload comes from Antigravity or Claude Code."""
    if not isinstance(payload, dict):
        return "unknown"
    if isinstance(payload.get("toolCall"), dict) or "hookEventName" in payload:
        return "antigravity"
    if "tool_name" in payload or isinstance(payload.get("tool_input"), dict):
        return "claude"
    return "unknown"


def _first_str_value(mapping: Dict[str, Any], keys: Tuple[str, ...]) -> str:
    for key in keys:
        val = mapping.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def extract_tool_and_path(payload: Dict[str, Any], protocol: str) -> Tuple[str, str]:
    """Extract (tool_name, target_path) from a parsed hook payload."""
    if protocol == "antigravity":
        tool_call = payload.get("toolCall")
        if not isinstance(tool_call, dict):
            return "", ""
        raw_name = tool_call.get("name", "")
        tool_name = raw_name.strip() if isinstance(raw_name, str) else ""
        args = tool_call.get("args")
        target = _first_str_value(args, _ANTIGRAVITY_PATH_KEYS) if isinstance(args, dict) else ""
        return tool_name, target

    if protocol == "claude":
        raw_name = payload.get("tool_name", "")
        tool_name = raw_name.strip() if isinstance(raw_name, str) else ""
        tool_input = payload.get("tool_input")
        target = _first_str_value(tool_input, _CLAUDE_PATH_KEYS) if isinstance(tool_input, dict) else ""
        return tool_name, target

    return "", ""


def _normalize_segments(path_str: str) -> List[str]:
    """Normalize a POSIX or Windows path lexically and split into segments."""
    cleaned = path_str.strip().replace("\\", "/")
    if not cleaned:
        return []
    # Preserve Windows drive prefix (e.g. "C:/foo") across posixpath.normpath
    normed = posixpath.normpath(cleaned)
    return [seg for seg in re.split(r"/+", normed) if seg and seg != "."]


def check_blocked_path(
    target: str, cwd: Optional[str] = None, block_media: bool = False
) -> Optional[str]:
    """Return a block category string if target should not be read, else None."""
    if not isinstance(target, str) or not target.strip():
        return None

    target_segs = _normalize_segments(target)
    if not target_segs:
        return None

    # When target lies inside cwd, inspect only segments relative to cwd so
    # ancestor OS directories (e.g. Windows AppData/Local/Temp or macOS ~/Library)
    # do not cause false positives on workspace source files.
    segs_to_check = target_segs
    if isinstance(cwd, str) and cwd.strip():
        cwd_segs = _normalize_segments(cwd)
        if (
            cwd_segs
            and len(target_segs) > len(cwd_segs)
            and [s.lower() for s in target_segs[: len(cwd_segs)]]
            == [s.lower() for s in cwd_segs]
        ):
            segs_to_check = target_segs[len(cwd_segs) :]

    basename = target_segs[-1]
    basename_lower = basename.lower()

    if basename_lower in BLOCKED_LOCKFILES:
        return "lockfile"

    for seg in segs_to_check:
        seg_lower = seg.lower()
        if seg_lower in BLOCKED_DIRS:
            return f"heavy directory '{seg}'"

    if basename_lower.endswith(BLOCKED_SUFFIXES):
        return "minified file"

    _, ext = os.path.splitext(basename_lower)
    if ext in BLOCKED_EXTS or (block_media and ext in MEDIA_EXTS):
        return f"binary/asset file '{ext}'"

    return None


def _deny_reason(target: str, category: str) -> str:
    return (
        f"[context-guardian] Blocked reading '{target}' ({category}). "
        "Use repo_map.py, grep/search, or read_symbol.py instead."
    )


def build_response(
    protocol: str, blocked_category: Optional[str], target: str = ""
) -> Dict[str, Any]:
    """Build host-specific PreToolUse JSON response."""
    if blocked_category:
        reason = _deny_reason(target, blocked_category)
        if protocol == "claude":
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }
        return {
            "decision": "deny",
            "reason": reason,
        }

    if protocol == "antigravity":
        return {"decision": "allow"}
    return {}


def _extract_cwd(payload: Dict[str, Any]) -> str:
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd.strip():
        return cwd.strip()
    workspaces = payload.get("workspacePaths")
    if isinstance(workspaces, list):
        for item in workspaces:
            if isinstance(item, str) and item.strip():
                return item.strip()
    try:
        return os.getcwd()
    except OSError:
        return ""


def _extract_session_id(payload: Dict[str, Any]) -> str:
    for key in ("conversationId", "session_id"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return "default"


def record_session_read(cwd: str, session_id: str) -> Optional[int]:
    """Increment per-session read count in <cwd>/.ai/.hook_state.json if `.ai/` exists.

    Never creates `.ai/` implicitly so uninitialized repos stay clean in `git status`.
    Maintains true LRU ordering when pruning beyond `_MAX_TRACKED_SESSIONS`.
    Returns the updated read count, or None if state could not be persisted.
    """
    if not cwd:
        return None
    try:
        ai_dir = Path(cwd) / ".ai"
        if not ai_dir.is_dir() or not os.access(str(ai_dir), os.W_OK):
            return None

        state_path = ai_dir / ".hook_state.json"
        state: Dict[str, int] = {}
        if state_path.is_file():
            try:
                loaded = json.loads(state_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    state = {
                        str(k): int(v)
                        for k, v in loaded.items()
                        if isinstance(v, int) and not isinstance(v, bool) and v >= 0
                    }
            except (OSError, ValueError, TypeError):
                state = {}

        # Pop & re-insert so dict insertion order reflects true recency (LRU)
        count = state.pop(session_id, 0) + 1
        state[session_id] = count

        if len(state) > _MAX_TRACKED_SESSIONS:
            for old_key in list(state.keys())[: len(state) - _MAX_TRACKED_SESSIONS]:
                state.pop(old_key, None)

        state_path.write_text(
            json.dumps(state, indent=2) + "\n",
            encoding="utf-8",
        )
        return count
    except OSError:
        return None


def evaluate_payload(
    payload: Any, session_warn: int = 0, block_media: bool = False
) -> Tuple[Dict[str, Any], Optional[str]]:
    """Evaluate a parsed hook payload and return (stdout_json, optional_stderr_warning)."""
    protocol = detect_protocol(payload)
    if protocol == "unknown" or not isinstance(payload, dict):
        return build_response("unknown", None), None

    tool_name, target = extract_tool_and_path(payload, protocol)
    if tool_name.lower() not in _READ_TOOLS_LOWER:
        return build_response(protocol, None), None

    cwd = _extract_cwd(payload)
    blocked_category = check_blocked_path(target, cwd=cwd, block_media=block_media)
    if blocked_category is not None:
        return build_response(protocol, blocked_category, target=target), None

    warning: Optional[str] = None
    if session_warn > 0:
        session_id = _extract_session_id(payload)
        count = record_session_read(cwd, session_id)
        if count is not None and count > 0 and count % session_warn == 0:
            warning = (
                f"[context-guardian] Session reached {count} reads — "
                "consider running 'cg handoff' soon."
            )

    return build_response(protocol, None), warning


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="PreToolUse guard hook for context-guardian (Antigravity & Claude Code)."
    )
    parser.add_argument(
        "--session-warn",
        type=int,
        default=0,
        metavar="N",
        help="Warn on stderr every N allowed reads per session when `.ai/` exists (default: 0 = disabled).",
    )
    parser.add_argument(
        "--block-media",
        action="store_true",
        help="Also block reading images (.png/.jpg/.jpeg) and .pdf files (allowed by default for multimodal inspection).",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    configure_stdio()
    try:
        args = parse_args(argv)
    except SystemExit as exc:
        if exc.code == 0:
            return 0
        # Fail-open if invoked with unexpected CLI flags
        print("{}")
        return 0

    try:
        raw_input = sys.stdin.read()
    except (OSError, UnicodeDecodeError, ValueError):
        # Fail-open so hook I/O errors never block an agent tool call
        print("{}")
        return 0

    if not raw_input or not raw_input.strip():
        print("{}")
        return 0

    try:
        payload = json.loads(raw_input)
    except (ValueError, TypeError):
        print("{}")
        return 0

    session_warn = args.session_warn if isinstance(args.session_warn, int) and args.session_warn > 0 else 0
    response, warning = evaluate_payload(
        payload, session_warn=session_warn, block_media=bool(args.block_media)
    )
    if warning:
        print(warning, file=sys.stderr)
    print(json.dumps(response))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
