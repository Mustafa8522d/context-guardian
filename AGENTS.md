# AGENTS.md

Instructions for coding agents working on the `context-guardian` repository itself.

## Repository layout

- `SKILL.md`: Core agent protocol (must stay under 90 lines).
- `scripts/cg.py` and `scripts/focus.py`: CLI dispatch, task ranking and budgeted extraction.
- `pyproject.toml`: Installable CLI package and handoff template.
- `benchmarks/run.py`: Offline retrieval cases and measurements for `BENCHMARKS.md`.
- `scripts/repo_map.py`: Repository and symbol mapper (`--symbols`, `--changed`).
- `scripts/read_symbol.py`: Enclosing function, class, struct, and method extractor.
- `scripts/trim_log.py`: ANSI/noise log trimmer and `-- <command>` exit-code wrapper.
- `scripts/cg_doctor.py`: `.ai/` initializer (`.git/info/exclude`), stale-reference checker, and savings estimator.
- `scripts/cg_guard_hook.py`: Opt-in `PreToolUse` guard hook for Antigravity and Claude Code.
- `extras/`: Editor rule templates (`cursor-rule.mdc`, `windsurf-rule.md`, `agents-snippet.md`) and hook configs.
- `references/`: `handoff_template.md` and `hooks_guide.md`.
- `assets/render_demo.py`: Generates `assets/demo.svg` from live command output.
- `install.sh` / `install.ps1`: POSIX and PowerShell installers.
- `tests/test_context_guardian.py` and `tests/test_cli.py`: Stdlib `unittest` suite (40 tests).

## Rules when editing this repo

1. **Stdlib only, Python 3.10+.** Do not add third-party runtime dependencies to `scripts/` or `assets/render_demo.py`.
2. **Run tests before and after edits:**
   ```bash
   python -m unittest discover -s tests -v
   ```
3. **Keep `SKILL.md` under 90 lines.** Tested by `test_skill_md_stays_under_90_lines`.
4. **Do not fake or hand-edit `assets/demo.svg`.** Regenerate it by running `python assets/render_demo.py`. Confirm no local absolute paths (`C:\`, `D:\`, `/Users/`, `/home/`) appear in the SVG.
5. **Preserve line endings:** `*.py` and `*.sh` use LF; `*.ps1` uses CRLF (`.gitattributes`).
6. **Keep `cg_guard_hook.py` fail-open and side-effect free:** It must exit `0` on empty or malformed `stdin` and must never create `.ai/` when `--session-warn` runs in an uninitialized repo.
7. **Keep docs synced with code:** When changing flags, supported paths, or counts mentioned in `README.md`, update `README.md` and `CHANGELOG.md` (`## Unreleased`) in the same change.
