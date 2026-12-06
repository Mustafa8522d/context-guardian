<p align="center">
  <img src="assets/Logo.png" width="180" alt="context-guardian logo" />
</p>
# context-guardian

A universal, model-agnostic Agent Skill that prevents context bloat and quota burn across **Claude**, **Gemini**, and other AI coding agents—without sacrificing code quality.

![context-guardian terminal demo](assets/demo.png)

Works across every stack: games (Unreal/Unity/Godot), web & mobile apps, embedded/hardware (C/C++/Arduino/PlatformIO), Python/Rust/Go/C#/Dart, and docs.

---

## Quick Install

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/main/install.sh | bash
```

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/main/install.ps1 | iex
```

Auto-detects `~/.claude` and `~/.gemini` (installs to both if neither exists). **Re-run the same command anytime to update.**

**Requirement:** Python 3.8+ (standard library only — zero `pip` dependencies).

<details>
<summary>Manual <code>git clone</code> installation</summary>

```bash
# Antigravity (Global)
git clone --depth 1 https://github.com/Mustafa8522d/context-guardian.git ~/.gemini/config/skills/context-guardian

# Claude Code (Global)
git clone --depth 1 https://github.com/Mustafa8522d/context-guardian.git ~/.claude/skills/context-guardian

# Per-project workspace
git clone --depth 1 https://github.com/Mustafa8522d/context-guardian.git .agents/skills/context-guardian
```

</details>

---

## Usage

| Command | Action |
| :--- | :--- |
| `/context-guardian` | Activate the full protocol explicitly (also auto-triggers during multi-step coding/debugging/refactoring). |
| `cg map` | Map the repo and extract key symbols with line numbers via `repo_map.py`. |
| `cg diff` | Map only modified, staged, and untracked `git` files with symbols (`--changed`). |
| `cg state` | Update `.ai/STATE.md` (<80 lines) with current goal, edited files, and decisions. |
| `cg handoff` | Generate `.ai/HANDOFF.md` for a clean chat switch before context rot. |
| `cg resume` | Read `.ai/HANDOFF.md` (and `.ai/STATE.md` if present) and continue immediately. |

**Standalone CLI:**
```bash
python scripts/repo_map.py --path . --symbols
python scripts/repo_map.py --path . --changed --symbols
python scripts/read_symbol.py src/actor.cpp GameActor::Tick
python scripts/trim_log.py --save-raw .ai/last_run.log -- pytest -vv
```

---

## What's Inside

- `SKILL.md` — Core protocol: zero-token recon, surgical reading invariant, delta memory (`.ai/STATE.md`), smart handoffs (`.ai/HANDOFF.md`), and `cg` shorthand triggers.
- `scripts/repo_map.py` — Stdlib-only repo & multi-language symbol mapper with `.gitignore`/`.cgignore` support, `--changed` git-diff recon, built-in noise ignores, and compact `git` status/diff.
- `scripts/read_symbol.py` — Stdlib-only surgical symbol reader (`ast` for Python + brace/indent balancing across C/C++, JS/TS, Rust, Go, C#, Java, Kotlin, Swift, Dart, GDScript) that extracts complete functions/classes with doc-comments and line numbers.
- `scripts/trim_log.py` — Stdlib-only log trimmer & command wrapper (`-- <cmd>`) that preserves real exit codes, strips ANSI escapes, deduplicates repeated warnings across files, and keeps real errors with ±3 lines of context.

---

## License

MIT — see [LICENSE](LICENSE).
