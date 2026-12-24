#!/usr/bin/env python3
"""Unified command line for Context Guardian."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__:
    from . import cg_doctor, focus, read_symbol, repo_map, trim_log
else:
    import cg_doctor
    import focus
    import read_symbol
    import repo_map
    import trim_log


def stats(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="cg stats", description="Estimate map and log reductions.")
    parser.add_argument("--path", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.path.is_dir():
        parser.error(f"directory not found: {args.path}")
    recon = cg_doctor.estimate_recon_savings(args.path)
    log = cg_doctor.estimate_log_savings(args.path)
    if args.json:
        print(json.dumps({"recon": recon, "last_run_log": log}, indent=2))
    else:
        print(f"Map: {recon['map_shown_files']}/{recon['source_files']} files shown, "
              f"{recon['map_bytes']:,} bytes vs {recon['source_bytes']:,} total bytes")
        if log:
            print(f"Last log: {log['trimmed_chars']:,} of {log['raw_chars']:,} characters")
        else:
            print("No .ai/last_run.log found.")
    return 0


def handoff(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="cg handoff", description="Start a handoff after cg init.")
    parser.add_argument("--path", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    folder = args.path / ".ai"
    if not folder.is_dir() or folder.is_symlink() or folder.resolve().parent != args.path.resolve():
        parser.error("expected a local .ai directory. Run cg init first.")
    base = Path(__file__).resolve().parent
    template = (base.parent if base.name == "scripts" else base) / "references" / "handoff_template.md"
    target = folder / "HANDOFF.md"
    try:
        content = template.read_text(encoding="utf-8")
        with target.open("x", encoding="utf-8", newline="\n") as out:
            out.write(content)
    except FileExistsError:
        print(f"Keeping existing handoff: {target}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"Cannot create handoff: {exc}", file=sys.stderr)
        return 1
    print(f"Fill in the handoff template at {target}")
    return 0


def main(argv: list[str] | None = None) -> int:
    repo_map.configure_stdio()
    commands = {
        "focus": (focus.main, [], "rank definitions for a task within a token estimate"),
        "map": (repo_map.main, ["--symbols"], "list files and symbols"),
        "diff": (repo_map.main, ["--changed", "--symbols"], "map working tree changes"),
        "read": (read_symbol.main, [], "read a named definition from a file"),
        "trim": (trim_log.main, [], "trim stdin, a log, or a command after --"),
        "init": (cg_doctor.main, ["--init"], "initialize local .ai notes"),
        "status": (cg_doctor.main, [], "check notes and estimated savings"),
        "stats": (stats, [], "compare map and last log sizes"),
        "handoff": (handoff, [], "create a handoff template without overwriting notes"),
    }
    parser = argparse.ArgumentParser(
        prog="cg", usage="cg COMMAND [options]", description="Context Guardian",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(f"  {key:10} {help_text}" for key, (_, _, help_text) in commands.items())
        + "\n\nRun cg COMMAND --help for options.",
    )
    parser.add_argument("command", choices=commands, help=argparse.SUPPRESS)
    # Forward all options, including a literal --, to the original tool.
    args = sys.argv[1:] if argv is None else argv
    command = parser.parse_args(args[:1]).command
    run, defaults, _ = commands[command]
    return run([*defaults, *args[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
