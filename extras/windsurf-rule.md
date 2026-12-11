# Context Guardian (Windsurf Rule)

Maximize answer accuracy while minimizing input token growth across every workspace. **Never trade correctness for brevity.**

> **Skill directory:** `<skill_dir>` *(for manual copies, replace with `~/.codeium/windsurf/skills/context-guardian` globally or `.agents/skills/context-guardian` per project).*

## Shorthand Commands (Run Immediately)
- `cg map` — `python "<skill_dir>/scripts/repo_map.py" --path . --symbols`
- `cg diff` — `python "<skill_dir>/scripts/repo_map.py" --path . --changed --symbols`
- `cg init` — `python "<skill_dir>/scripts/cg_doctor.py" --path . --init`
- `cg status` — `python "<skill_dir>/scripts/cg_doctor.py" --path .`
- `cg state` — Update `.ai/STATE.md` (<80 lines) with architecture, settled decisions, active files, and next milestone.
- `cg handoff` — Write `.ai/HANDOFF.md` using `<skill_dir>/references/handoff_template.md`.
- `cg resume` — Read `.ai/HANDOFF.md` (and `.ai/STATE.md` if present) and continue immediately.

## Core Invariants
1. **Zero-Token Recon:** Run `repo_map.py --symbols` (or `--changed --symbols` when resuming active edits) before listing directories. Never open lockfiles, minified bundles, binaries, or build/engine caches (`node_modules`, `dist`, `build`, `.venv`, `Intermediate`, `Library`, `.pio`, `target`).
2. **Surgical Reading (0% Quality Loss):** Use `python "<skill_dir>/scripts/read_symbol.py" <file> <Symbol>` or targeted line ranges; always read the full enclosing unit and relevant types before editing. Re-read via `read_symbol.py` if context was compacted.
3. **Noise-Free Logs:** Wrap verbose test/compiler commands with `python "<skill_dir>/scripts/trim_log.py" --save-raw .ai/last_run.log -- <command>` to preserve exit codes and keep only errors, stack traces, and summaries.
4. **Memory & Handoffs:** Keep `.ai/STATE.md` under 80 lines, check freshness with `cg status`, and hand off via `.ai/HANDOFF.md` before context rot.
