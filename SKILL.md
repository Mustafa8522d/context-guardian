---
name: context-guardian
description: Universal token, quota, and context-quality optimizer for all models and project types (games, web/mobile apps, embedded/hardware, scripts, docs). Activates automatically during multi-step coding, debugging, refactoring, architecture, or content sessions—and immediately on explicit `/context-guardian` or `cg` shorthand commands (`cg init`, `cg status`, `cg map`, `cg diff`, `cg state`, `cg handoff`, `cg resume`)—to prevent context bloat without losing accuracy or code quality.
---

# Context Guardian Protocol

Note: `<skill_dir>` refers to the directory containing this `SKILL.md`.

Maximize answer accuracy while minimizing input token growth across every model and workspace. **Never trade correctness for brevity.**

## Quick Triggers (Shorthand Commands)
Execute immediately when invoked—do not ask for confirmation:
- `cg init` — Run `python "<skill_dir>/scripts/cg_doctor.py" --path . --init` to create `.ai/` and exclude it via `.git/info/exclude`.
- `cg status` — Run `python "<skill_dir>/scripts/cg_doctor.py" --path .` to detect stale `.ai/STATE.md` / `.ai/HANDOFF.md` references and estimate token savings.
- `cg map` — Run `python "<skill_dir>/scripts/repo_map.py" --path . --symbols` and orient on the repo.
- `cg diff` — Run `python "<skill_dir>/scripts/repo_map.py" --path . --changed --symbols` to inspect only modified/untracked files.
- `cg state` — Update `.ai/STATE.md` (<80 lines) with current goal, edited files, and decisions.
- `cg handoff` — Generate `.ai/HANDOFF.md` using `<skill_dir>/references/handoff_template.md` for a clean chat switch.
- `cg resume` — Read `.ai/HANDOFF.md` (and `.ai/STATE.md` if present) and continue immediately.

## 1. Zero-Token Recon First
- At the start of a fresh session or unfamiliar task, run `python "<skill_dir>/scripts/repo_map.py" --symbols` (or `--changed --symbols` when resuming active edits) before manually listing directories or opening files.
- Never open lockfiles, minified bundles, build artifacts, binaries, or engine intermediate folders (`node_modules`, `Intermediate`, `Saved`, `Library`, `.pio`, `dist`, `build`, `.venv`).
- Optional: enforce read blocking automatically via `PreToolUse` guard hooks—see `<skill_dir>/references/hooks_guide.md`.

## 2. Surgical Reading (Zero Quality Loss)
- Search by symbol or keyword (`grep` / code search) first, or extract a complete function/class directly via `python "<skill_dir>/scripts/read_symbol.py" <file> <Symbol>`, then read only targeted line ranges.
- **Quality Invariant:** Before editing any function, class, or config block, always read the complete enclosing unit (plus relevant type definitions/interfaces) so edits remain 100% accurate. Never guess signatures or file contents.
- Skip re-reading an unchanged file only if it is still verbatim in recent context; re-read the target symbol via read_symbol.py if compacted or uncertain.
- When editing large files, apply targeted diffs/patches instead of rewriting entire files unless explicitly required.

## 3. Noise-Free Terminal & Build Logs
- Never dump raw verbose compiler, game engine, test runner, or serial logs directly into context.
- Run noisy commands via `python "<skill_dir>/scripts/trim_log.py" --save-raw .ai/last_run.log -- <command>` (preserves the real exit code), or pipe `<command> 2>&1 | python "<skill_dir>/scripts/trim_log.py"`, so only errors, stack traces, and summaries enter context.

## 4. Persistent Delta Memory (`.ai/STATE.md`)
- For ongoing multi-session projects, maintain `.ai/STATE.md` (strictly under 80 lines) containing:
  1. Architecture & stack overview (3–5 bullets).
  2. Settled technical decisions & constraints (never log failed trials).
  3. Active files and their 1-line roles.
  4. Current status and next milestone.
- Update `.ai/STATE.md` incrementally after major milestones—not on trivial tweaks. Read it first when resuming work.
- Run `cg status` (`cg_doctor.py`) periodically to catch stale file paths or renamed symbols in `.ai/STATE.md` and `.ai/HANDOFF.md`.

## 5. Smart Handoff Before Context Rot
Proactively trigger a clean handoff when ANY of the following occurs:
- A distinct milestone finishes.
- The user switches domains inside the same chat (e.g., firmware → dashboard, C++/gameplay → UI/assets, code → report).
- The session grows heavy (12+ turns or multiple large file/tool outputs).

**Handoff Procedure:**
1. Read `<skill_dir>/references/handoff_template.md`.
2. Write a precise, self-contained `.ai/HANDOFF.md` preserving exact file paths, function names, constraints, and rejected approaches.
3. Update `.ai/STATE.md` if architecture/status changed.
4. Tell the user briefly: *"Context is clean to hand off. Open a New Chat and send: `Continue from .ai/HANDOFF.md`."*

## 6. Model-Agnostic Execution Hygiene
- Batch related inspections or edits into single turns instead of fragmented back-and-forth turns.
- Keep responses concise and high-signal unless the user asks for deep explanation or full documentation.
- Skip `.ai/STATE.md` and handoffs for trivial one-shot questions.
