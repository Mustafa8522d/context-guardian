## Context Guardian (`AGENTS.md` Snippet)

For multi-step coding, debugging, or refactoring tasks (and on `cg map`, `cg diff`, `cg init`, `cg status`, `cg state`, `cg handoff`, `cg resume`), follow the `context-guardian` protocol installed at `~/.codex/skills/context-guardian` (or `.agents/skills/context-guardian`):

- **Recon first:** Run `python "<skill_dir>/scripts/repo_map.py" --path . --symbols` (or `--changed --symbols` for active git edits). Do not open lockfiles, minified bundles, binaries, or generated/cache directories.
- **Targeted reads:** Extract complete functions/classes via `python "<skill_dir>/scripts/read_symbol.py" <file> <Symbol>` and always read the full enclosing unit before editing. Skip re-reading unchanged files only while still verbatim in recent context.
- **Trimmed commands:** Run verbose builds/tests via `python "<skill_dir>/scripts/trim_log.py" --save-raw .ai/last_run.log -- <command>` to keep real exit codes, stack traces, and summaries without log bloat.
- **Delta memory & handoffs:** Initialize `.ai/` cleanly with `python "<skill_dir>/scripts/cg_doctor.py" --path . --init`, verify freshness with `cg_doctor.py --path .`, keep `.ai/STATE.md` under 80 lines, and write `.ai/HANDOFF.md` from `<skill_dir>/references/handoff_template.md` before context degrades.
