# Changelog

All notable changes to `context-guardian` are documented here. Starting after `v2.0`, releases use `vX.Y.Z` tags.

## Unreleased

- Reorganized the README around a reproducible focus example, separate CLI and agent setup, and troubleshooting for empty results.

## v2.2.0

- Added an installable `cg` command for `focus`, `map`, `diff`, `read`, `trim`, `init`, `status`, `stats` and `handoff`. Existing standalone scripts still work.
- Added local task-based symbol ranking with `--path`, `--budget`, `--limit` and `--json`. Focus uses nested ignore rules, skips links and returns non-overlapping definitions within an estimated byte-based budget.
- Added offline retrieval measurements in `BENCHMARKS.md`, expanded the suite from 30 to 40 tests and added an installed CLI check to CI.
- Moved both macOS CI jobs to Intel runners after repeated ARM64 capacity cancellations.
- Fixed the contribution guide link in the pull request template.

## v2.1.0

- Narrowed broad `except Exception` handlers in the scripts to specific exception types (e.g. `OSError`, `ValueError`, `UnicodeDecodeError`); the guard hook still fails open on stdin errors.
- Restructured `README.md` (install command and real demo on the first screen, before/after comparison, 4-step workflow, supported-agents table, update/uninstall instructions, and key-files table) and tightened `SKILL.md`.
- Replaced the old `assets/demo.png` screenshot with `assets/demo.svg`, rendered from real command output by `assets/render_demo.py`, and removed unused images.
- Added `SECURITY.md`, `CONTRIBUTING.md`, `AGENTS.md`, and GitHub PR and bug-report templates.

## v2.0

- Added multi-editor flags to `install.sh` and `install.ps1`: `--codex`, `--cursor`, `--windsurf`, `--project`, `--project-dir <DIR>`, `--all-agents`, `--dry-run`, and `--help` (default auto-detection for `~/.claude` and `~/.gemini` unchanged).
- Added PowerShell native switches (`-AllAgents`, `-ProjectDir`, etc.), relative `-ProjectDir` resolution against PowerShell's current directory, and `python3` / `py -3` fallbacks in `install.ps1`.
- Added rule templates in `extras/cursor-rule.mdc`, `extras/windsurf-rule.md`, and `extras/agents-snippet.md`.
- Expanded `tests/test_context_guardian.py` to 30 tests covering rule templates and installer dry runs across POSIX and Windows.

## v1.3

- Added `scripts/cg_doctor.py` (`cg init` creates `.ai/` and adds it to `.git/info/exclude`; `cg status` checks `.ai/STATE.md` and `.ai/HANDOFF.md` for missing files/symbols, checks the 80-line limit, and estimates recon and log-trim savings).
- Added opt-in `PreToolUse` guard hook `scripts/cg_guard_hook.py` (Antigravity and Claude Code protocols, fail-open on malformed stdin, multimodal images/PDFs allowed by default unless `--block-media` is passed, optional `--session-warn N` with LRU state in `.ai/.hook_state.json`).
- Added hook templates in `extras/antigravity-hooks.json`, `extras/claude-hooks.json`, and setup docs in `references/hooks_guide.md`.

## v1.2 (commits `f5c28c9`..`4cfaec2`)

- Added multi-line signature joining (up to 7 continuation lines with inline `//` comment stripping) for C/C++, C#, and Java in `scripts/repo_map.py`.
- Added multi-line stack trace and compiler diagnostic grouping (Python tracebacks, Java/Kotlin traces with `Caused by:`, and C++/Rust error spans, capped at 25 lines per block) in `scripts/trim_log.py`.
- Tightened the re-read rule in `SKILL.md` so agents re-read symbols via `read_symbol.py` after chat compaction.

## v1.1

- Added `scripts/read_symbol.py` (Python `ast`, GDScript indentation scanner, and comment/string/paren-aware brace scanner for C/C++, JS/TS, Rust, Go, C#, Java, Kotlin, Swift, Dart, PHP).
- Added `--changed` (`cg diff`), `.gitignore` / `.cgignore` inheritance across subdirectories, and expanded language patterns in `scripts/repo_map.py`.
- Added direct command execution (`trim_log.py -- <cmd>`) preserving exit codes, `--save-raw`, and cross-file warning deduplication in `scripts/trim_log.py`.
- Added cross-platform GitHub Actions CI (`.github/workflows/tests.yml`) and initial `unittest` suite.

## v1.0.0

- Initial release with `SKILL.md`, `scripts/repo_map.py`, `scripts/trim_log.py`, `references/handoff_template.md`, and one-line installers.
