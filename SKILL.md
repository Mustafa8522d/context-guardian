---
name: context-guardian
description: Context and token manager for coding agents (Claude Code, Antigravity, Codex, Cursor, Windsurf). Activates on multi-step coding, debugging, or refactoring tasks, and on `/context-guardian` or `cg` shorthand commands (`cg init`, `cg status`, `cg map`, `cg diff`, `cg state`, `cg handoff`, `cg resume`), to keep context compact without guessing code.
---

# Context Guardian Protocol

Note: `<skill_dir>` refers to the directory containing this `SKILL.md`.

Keep input token growth low without guessing file contents or signatures. **Never trade correctness for brevity.**

## Quick Triggers (Shorthand Commands)
Execute immediately when invoked, without asking for confirmation:
- `cg init`: Run `python "<skill_dir>/scripts/cg_doctor.py" --path . --init` to create `.ai/` and exclude it via `.git/info/exclude`.
- `cg status`: Run `python "<skill_dir>/scripts/cg_doctor.py" --path .` to detect stale `.ai/STATE.md` / `.ai/HANDOFF.md` references and estimate token savings.
- `cg map`: Run `python "<skill_dir>/scripts/repo_map.py" --path . --symbols` and orient on the repo.
- `cg diff`: Run `python "<skill_dir>/scripts/repo_map.py" --path . --changed --symbols` to inspect only modified/untracked files.
- `cg focus "task"`: Run `python "<skill_dir>/scripts/cg.py" focus "task" --path . --budget 3000` with the requested task and budget. Check paths and ranges before editing. If nothing fits, narrow the query or read the named symbol.
- `cg stats`: Run `python "<skill_dir>/scripts/cg.py" stats --path .` to compare map and log sizes.
- `cg state`: Update `.ai/STATE.md` (<80 lines) with current goal, edited files, and decisions.
- `cg handoff`: Generate `.ai/HANDOFF.md` using `<skill_dir>/references/handoff_template.md` for a clean chat switch.
- `cg resume`: Read `.ai/HANDOFF.md` (and `.ai/STATE.md` if present) and continue immediately.

## 1. Repo Recon First
- At the start of a fresh session or unfamiliar task, run `python "<skill_dir>/scripts/repo_map.py" --symbols` (or `--changed --symbols` when resuming active edits) before manually listing directories or opening files.
- Do not open lockfiles, minified bundles, build artifacts, binaries, or engine intermediate folders (`node_modules`, `Intermediate`, `Saved`, `Library`, `.pio`, `dist`, `build`, `.venv`).
- Optional: enforce read blocking via `PreToolUse` guard hooks (see `<skill_dir>/references/hooks_guide.md`).

## 2. Targeted Reading
- Search by symbol or keyword (`grep` / code search) first, or extract a complete function/class via `python "<skill_dir>/scripts/read_symbol.py" <file> <Symbol>`, then read only targeted line ranges.
- **Quality invariant:** Before editing any function, class, or config block, read the complete enclosing unit and its relevant type definitions or interfaces. Never guess signatures or file contents.
- Skip re-reading an unchanged file only if it is still verbatim in recent context; re-read the target symbol via `read_symbol.py` if compacted or uncertain.
- When editing large files, apply targeted diffs/patches instead of rewriting entire files unless explicitly required.

## 3. Trimmed Terminal & Build Logs
- Do not dump raw verbose compiler, game engine, test runner, or serial logs directly into context.
- Run noisy commands via `python "<skill_dir>/scripts/trim_log.py" --save-raw .ai/last_run.log -- <command>` (preserves the real exit code), or pipe `<command> 2>&1 | python "<skill_dir>/scripts/trim_log.py"`, so only errors, stack traces, and summaries enter context.

## 4. Persistent Delta Memory (`.ai/STATE.md`)
- For ongoing multi-session projects, maintain `.ai/STATE.md` (strictly under 80 lines) containing:
  1. Architecture & stack overview (3 to 5 bullets).
  2. Settled technical decisions & constraints (do not log failed trials).
  3. Active files and their 1-line roles.
  4. Current status and next milestone.
- Update `.ai/STATE.md` incrementally after major milestones, not on trivial tweaks. Read it first when resuming work.
- Run `cg status` (`cg_doctor.py`) periodically to catch stale file paths or renamed symbols in `.ai/STATE.md` and `.ai/HANDOFF.md`.

## 5. Handoff Before Context Degrades
Proactively trigger a handoff when any of the following occurs:
- A distinct milestone finishes.
- The user switches domains inside the same chat (e.g., firmware to dashboard, C++/gameplay to UI/assets, code to report).
- The session grows heavy (12+ turns or multiple large file/tool outputs).

**Handoff Procedure:**
1. Read `<skill_dir>/references/handoff_template.md`.
2. Write a self-contained `.ai/HANDOFF.md` preserving exact file paths, function names, constraints, and rejected approaches.
3. Update `.ai/STATE.md` if architecture or status changed.
4. Tell the user briefly: *"Context is ready to hand off. Open a New Chat and send: `Continue from .ai/HANDOFF.md`."*

## 6. Execution Hygiene
- Batch related inspections or edits into single turns instead of fragmented back-and-forth turns.
- Keep responses concise unless the user asks for deep explanation or full documentation.
- Skip `.ai/STATE.md` and handoffs for trivial one-shot questions.
