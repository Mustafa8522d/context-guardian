# context-guardian

![context-guardian terminal demo](assets/demo.png)

![context-guardian terminal demo](assets/demo.png)

A universal, model-agnostic Agent Skill that prevents context bloat and quota burn across **Claude**, **Gemini**, and other AI coding agents—**without sacrificing code quality or accuracy**.

Works out of the box across every stack: games (Unreal/Unity/Godot), web & mobile apps, embedded/hardware (C/C++/Arduino/PlatformIO), Python/Rust/Go/C#/Dart, and technical docs.

---

## Why `context-guardian`?

Long coding sessions degrade fast: raw build logs, lockfiles, repeated file reads, and sprawling directory listings silently consume tens of thousands of input tokens, accelerating quota exhaustion and context rot.

`context-guardian` enforces a lightweight discipline and ships two zero-dependency Python 3 utilities so agents stay fast, surgical, and accurate across long multi-session workflows.

---

## Core Features

- **Zero-Token Repo & Symbol Mapping (`scripts/repo_map.py`)**
  Python 3 standard library only. Prints a compact (~300–800 token) project tree with regex-extracted classes, structs, functions, and line numbers across Python, JS/TS/TSX, C/C++/H/INO (including Allman-style), C#, Rust, Go, Dart, and GDScript. Automatically skips `node_modules`, build/engine caches (`Intermediate`, `Saved`, `Library`, `.pio`, `dist`, `target`), lockfiles, minified bundles, and binaries, and appends compact `git status --short` / `git diff --stat`.
- **Surgical Reading Invariant**
  Search by symbol/keyword first, read only targeted line ranges, and never re-read unchanged files—while always reading the full enclosing unit and type definitions before editing so accuracy never drops.
- **Noise-Free Log Trimming (`scripts/trim_log.py`)**
  Python 3 standard library only. Strips ANSI escapes, collapses progress bars and duplicate lines, guards against false positives (`0 errors`, `Compiling ErrorHandler.cpp`), and preserves head/tail lines, exit summaries, and real errors with ±3 lines of context under a strict `--max-lines` cap.
- **Persistent Delta Memory (`.ai/STATE.md`)**
  Keeps a sub-80-line living summary of architecture, settled decisions, active files, and next milestones across sessions.
- **Smart Session Handoffs (`.ai/HANDOFF.md`)**
  Proactively hands off at milestone boundaries, domain switches, or heavy sessions using `references/handoff_template.md`—preserving exact file paths, symbols, constraints, and rejected approaches so the next chat never repeats failed trials.

---

## Quick Install

### Antigravity (Global)
```bash
git clone https://github.com/Mustafa8522d/context-guardian.git ~/.gemini/config/skills/context-guardian
```
*(Windows PowerShell: `git clone https://github.com/Mustafa8522d/context-guardian.git "$HOME\.gemini\config\skills\context-guardian"`)*

### Claude Code (Global)
```bash
git clone https://github.com/Mustafa8522d/context-guardian.git ~/.claude/skills/context-guardian
```

### Per-Project Workspace
```bash
# Antigravity / universal .agents convention
git clone https://github.com/Mustafa8522d/context-guardian.git .agents/skills/context-guardian

# Or Claude Code project-scoped skill
git clone https://github.com/Mustafa8522d/context-guardian.git .claude/skills/context-guardian
```

---

## Usage

### With Your AI Agent
- **Start a task:**
  `Use context-guardian to refactor the WebSocket reconnect flow in src/net/.`
- **Trigger a clean handoff before context rot:**
  `Handoff now`
- **Resume in a fresh chat:**
  `Continue from .ai/HANDOFF.md`

### Standalone CLI

**Map a repository with symbols:**
```bash
python scripts/repo_map.py --path . --depth 3 --max-files 80 --symbols
```

**Trim noisy compiler, test, or build logs (capturing `stderr`):**
```bash
# Pipe directly
pytest -vv 2>&1 | python scripts/trim_log.py --max-lines 120

# Or trim a saved log file
python scripts/trim_log.py --file build.log --max-lines 100
```

---

## Repository Layout

```text
context-guardian/
├── SKILL.md                       # Core agent protocol
├── scripts/
│   ├── repo_map.py                # Stdlib-only repo & symbol mapper
│   └── trim_log.py                # Stdlib-only ANSI & noise log trimmer
├── references/
│   └── handoff_template.md        # Structured .ai/HANDOFF.md template
├── .gitignore
├── LICENSE
└── README.md
```

---

## License

MIT — see [LICENSE](LICENSE).
