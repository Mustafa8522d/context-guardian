<div align="center">

<h1>
  <img src="assets/Logo.png" alt="context-guardian logo" width="52" align="center" />&nbsp;context-guardian
</h1>

<p>
  <strong>Stop Burning AI Quotas on Whole Files &amp; Noisy Build Logs.</strong><br />
  A universal, zero-dependency Agent Skill for surgical code recon, exit-code-preserving log trimming, and rot-free sessions.
</p>

<p>
  <a href="#-quick-install"><img src="https://img.shields.io/badge/QUICK%20START-1%20LINE-2300ff?style=for-the-badge&labelColor=0b1215" alt="Quick Start: 1 Line" /></a>
  <a href="https://github.com/Mustafa8522d/context-guardian/releases"><img src="https://img.shields.io/github/v/release/Mustafa8522d/context-guardian?style=for-the-badge&label=RELEASE&color=1D2A30&labelColor=0b1215" alt="GitHub Release" /></a>
  <a href="#-how-it-works"><img src="https://img.shields.io/badge/SKILL.MD-%3C%2090%20LINES-1D2A30?style=for-the-badge&labelColor=0b1215" alt="SKILL.md under 90 lines" /></a>
  <a href="https://github.com/Mustafa8522d/context-guardian/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/Mustafa8522d/context-guardian/tests.yml?style=for-the-badge&label=TESTS&color=16A34A&labelColor=0b1215" alt="Cross-Platform Tests" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/LICENSE-MIT-1D2A30?style=for-the-badge&labelColor=0b1215" alt="MIT License" /></a>
</p>

<p>
  <img src="https://img.shields.io/badge/python-%3E%3D3.8-2300ff?style=flat&labelColor=0b1215" alt="Python 3.8+" />
  <img src="https://img.shields.io/badge/deps-0%20(stdlib%20only)-16A34A?style=flat&labelColor=0b1215" alt="Zero Dependencies (stdlib only)" />
  <img src="https://img.shields.io/badge/agents-Claude%20%7C%20Gemini%20%7C%20Any-1D2A30?style=flat&labelColor=0b1215" alt="Agents: Claude, Gemini, Any" />
  <img src="https://img.shields.io/badge/OS-Windows%20%7C%20macOS%20%7C%20Linux-1D2A30?style=flat&labelColor=0b1215" alt="OS: Windows, macOS, Linux" />
  <a href="https://github.com/Mustafa8522d/context-guardian/stargazers"><img src="https://img.shields.io/github/stars/Mustafa8522d/context-guardian?style=flat&color=2300ff&labelColor=0b1215" alt="GitHub Stars" /></a>
  <a href="https://ko-fi.com/mustafa57586"><img src="https://img.shields.io/badge/Support-Ko--fi-FF5E5B?style=flat&logo=ko-fi&logoColor=white&labelColor=0b1215" alt="Support on Ko-fi" /></a>
</p>

<!-- TODO: add assets/how-it-works.png and uncomment:
<p>
  <img src="assets/how-it-works.png" alt="How context-guardian works" width="100%" />
</p>
-->

</div>

---

- ⚡ **1-Line Install** — Works across Windows, macOS, and Linux with zero `pip` packages → [Jump to Quick Install](#-quick-install)
- 🔬 **Surgical Precision (0% Quality Loss)** — Extract exact symbols with `read_symbol.py`, map only active edits with `cg diff`, and trim noisy build output with `trim_log.py` → [See Usage](#-usage)
- 🤝 **Open Source & Edge-Case Friendly** — Hit a parser quirk or want another language? Open an [Issue](https://github.com/Mustafa8522d/context-guardian/issues) or submit a [Pull Request](https://github.com/Mustafa8522d/context-guardian/pulls)

---

## 🎯 Why context-guardian?

| Problem in Default AI Workflows | How `context-guardian` Fixes It |
| :--- | :--- |
| **Blind repo scanning** opens lockfiles, `node_modules`, and engine caches (`Intermediate`, `Library`, `.pio`, `target`). | `repo_map.py` outputs a compact (~300–800 token) symbol tree while ignoring heavy/generated paths, `.gitignore`, and `.cgignore`—plus `--changed` (`cg diff`) for active edits only. |
| **Whole-file bloat** reads 800+ lines just to inspect or edit one function—or guesses signatures from fragments. | `read_symbol.py` surgically extracts the **complete** enclosing function, method, class, or struct (with doc-comments/decorators & exact line numbers) so accuracy stays 100%. |
| **Verbose build & test dumps** flood context with ANSI codes, progress bars, and repeated warnings while pipes hide exit codes. | `trim_log.py -- <cmd>` strips ANSI noise, deduplicates warnings across files, groups Python/Java/C++/Rust stack traces & compiler diagnostics intact (capped at 25 lines per trace), keeps ±3 context around errors, and preserves the real exit code. |
| **Session context rot** causes long chats to forget architecture decisions or repeat failed approaches across domain switches. | `.ai/STATE.md` (<80 lines) tracks settled decisions, while `cg handoff` writes a structured `.ai/HANDOFF.md` for instant, clean chat resumption via `cg resume`. |

---

## 🚀 Quick Install

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/main/install.ps1 | iex
```

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/main/install.sh | bash
```

Auto-detects `~/.claude` and `~/.gemini` (installs to both if neither exists). **Re-run the same command anytime to update.**  
**Requirement:** Python 3.8+ (standard library only — zero `pip` dependencies).

<details>
<summary>Multi-editor flags (Codex, Cursor, Windsurf, Per-Project, or All Agents)</summary>

**macOS / Linux:**
```bash
# Install for Antigravity, Claude Code, Codex, Cursor, and Windsurf
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/main/install.sh | bash -s -- --all-agents

# Target specific editors or current project (also copies Cursor/Windsurf rules & runs cg init)
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/main/install.sh | bash -s -- --codex
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/main/install.sh | bash -s -- --project --cursor --windsurf
```

**Windows (PowerShell):**
```powershell
# Install for all supported agents (supports -AllAgents / --all-agents, -Codex, -Cursor, -Windsurf, -Project, -DryRun)
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/main/install.ps1))) -AllAgents

# Per-project workspace + Cursor & Windsurf rule files
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/main/install.ps1))) -Project -Cursor -Windsurf
```

</details>

<details>
<summary>Manual <code>git clone</code> installation (Antigravity / Gemini, Claude Code, Codex, or Per-Project)</summary>

```bash
# Antigravity / Gemini (Global)
git clone --depth 1 https://github.com/Mustafa8522d/context-guardian.git ~/.gemini/config/skills/context-guardian

# Claude Code (Global)
git clone --depth 1 https://github.com/Mustafa8522d/context-guardian.git ~/.claude/skills/context-guardian

# Codex (Global)
git clone --depth 1 https://github.com/Mustafa8522d/context-guardian.git ~/.codex/skills/context-guardian

# Per-project workspace
git clone --depth 1 https://github.com/Mustafa8522d/context-guardian.git .agents/skills/context-guardian
```

</details>

---

## ⚙️ How It Works

```mermaid
flowchart LR
    A["1. Recon<br/>repo_map.py --symbols"] --> B["2. Surgical Read<br/>read_symbol.py"]
    B --> C["3. Noise-Free Run<br/>trim_log.py -- cmd"]
    C --> D["4. Delta Memory<br/>.ai/STATE.md"]
    D --> E["5. Clean Handoff<br/>.ai/HANDOFF.md"]
```

<div align="center">
  <img src="assets/demo.png" alt="context-guardian terminal demo" width="90%" />
</div>

---

## 💻 Usage

### In-Chat Shorthand Triggers

| Command | Action |
| :--- | :--- |
| `/context-guardian` | Activate the full protocol explicitly (also auto-triggers during multi-step coding, debugging, and refactoring). |
| `cg init` | Create `.ai/` and exclude it locally via `.git/info/exclude` (never touches shared `.gitignore`) via `cg_doctor.py --init`. |
| `cg status` | Inspect `.ai/STATE.md` & `.ai/HANDOFF.md` for stale file/symbol references and estimate token savings via `cg_doctor.py`. |
| `cg map` | Map the repository and extract key symbols with line numbers via `repo_map.py`. |
| `cg diff` | Map only modified, staged, and untracked `git` files with symbols (`--changed`). |
| `cg state` | Update `.ai/STATE.md` (<80 lines) with active goal, edited files, and settled decisions. |
| `cg handoff` | Generate `.ai/HANDOFF.md` for a clean chat switch before context rot. |
| `cg resume` | Read `.ai/HANDOFF.md` (and `.ai/STATE.md` if present) and continue immediately. |

### Standalone CLI

```bash
# Initialize .ai/ workspace and locally exclude it via .git/info/exclude
python scripts/cg_doctor.py --path . --init

# Check .ai/ memory health (stale files/symbols) and estimate token savings
python scripts/cg_doctor.py --path .

# Full repository + symbol map
python scripts/repo_map.py --path . --symbols

# Changed/untracked git files only (ideal for large repos & monorepos)
python scripts/repo_map.py --path . --changed --symbols

# Surgically read one complete class/function/method with exact line numbers
python scripts/read_symbol.py src/actor.cpp GameActor::Tick

# Run a noisy build/test command, save raw output, and preserve the real exit code
python scripts/trim_log.py --save-raw .ai/last_run.log -- pytest -vv
```

---

## 📦 What's New in v2.0

<!-- TODO: add assets/banner-v2.0.png and uncomment:
<p align="center">
  <img src="assets/banner-v2.0.png" alt="context-guardian v2.0 release banner" width="100%" />
</p>
-->

- **Multi-Editor Installers & Rule Templates (`install.sh` / `install.ps1` + `extras/`)** — Added opt-in flags `--codex`, `--cursor`, `--windsurf`, `--project` / `--project-dir`, `--all-agents`, and `--dry-run` (keeping default Claude + Gemini auto-detection unchanged), plus ready-to-use rule templates in `extras/cursor-rule.mdc`, `extras/windsurf-rule.md`, and `extras/agents-snippet.md`.
- **Workspace Doctor & Stale-Memory Detection (`scripts/cg_doctor.py`)** — `cg init` (`--init`) scaffolds `.ai/` and excludes it locally via `.git/info/exclude` without touching `.gitignore`; `cg status` (`--path .`, plus `--strict` & `--json`) catches stale file paths, renamed symbols, and oversized `.ai/STATE.md` files while estimating recon & log-trimming token savings.
- **Opt-In `PreToolUse` Guard Hooks (`scripts/cg_guard_hook.py`)** — Stdlib-only hook auto-detecting Antigravity and Claude Code payloads to automatically block lockfiles, heavy/generated directories, minified bundles, and binary assets (while allowing multimodal images/PDFs by default), with optional `--session-warn N` handoff reminders. Ready-to-use templates in `extras/antigravity-hooks.json`, `extras/claude-hooks.json`, and [references/hooks_guide.md](references/hooks_guide.md).
- **Surgical Symbol Reader (`scripts/read_symbol.py`)** — Python `ast` + string/comment/paren-aware brace balancing across C/C++ (Allman, destructors, C++14 digit separators), Rust lifetimes, React/TypeScript arrow functions & object return types, C#, Java, Go, Dart, and GDScript.
- **Git-Diff Recon & Multi-Line Signatures (`scripts/repo_map.py`)** — `--changed` (`cg diff`) mode, anchored `.gitignore`/`.cgignore` inheritance across monorepo subdirectories, Allman + single-line C#/Java support, and wrapped multi-line C/C++/C#/Java signature detection (with inline comment handling).
- **Stack-Trace-Aware Log Wrapper (`scripts/trim_log.py`)** — Direct `-- <command>` execution with `--save-raw`, real exit-code preservation, global warning deduplication across files, and block-aware Python/Java/C++/Rust stack-trace & diagnostic grouping (capped cleanly at 25 lines per trace: first 10 + omission marker + last 14).

<details>
<summary>Supported languages &amp; repository layout</summary>

**Symbol extraction languages:** Python, JavaScript / TypeScript / TSX, C / C++ / H / INO, C# (including Unity), Rust, Go, Java, Kotlin, Swift, Dart, PHP, GDScript, SQL, HLSL / GLSL shaders, and Protobuf (`.proto`).

```text
context-guardian/
├── SKILL.md                         # Core protocol (< 90 lines)
├── scripts/
│   ├── repo_map.py                  # Stdlib-only repo & symbol mapper (--changed, .gitignore/.cgignore)
│   ├── read_symbol.py               # Stdlib-only surgical symbol extractor
│   ├── trim_log.py                  # Stdlib-only ANSI/noise log trimmer & command wrapper
│   ├── cg_doctor.py                 # Stdlib-only .ai/ init, stale-memory detector & token-savings report
│   └── cg_guard_hook.py             # Stdlib-only PreToolUse guard hook (Antigravity & Claude Code)
├── extras/
│   ├── antigravity-hooks.json       # Opt-in Antigravity PreToolUse hook config template
│   ├── claude-hooks.json            # Opt-in Claude Code PreToolUse hook config template
│   ├── cursor-rule.mdc              # Cursor rule template (.cursor/rules/context-guardian.mdc)
│   ├── windsurf-rule.md             # Windsurf rule template (.windsurf/rules/context-guardian.md)
│   └── agents-snippet.md            # Drop-in AGENTS.md snippet (Codex / multi-agent repos)
├── references/
│   ├── handoff_template.md          # Structured .ai/HANDOFF.md template
│   └── hooks_guide.md               # Setup guide for optional PreToolUse guard hooks
├── tests/
│   └── test_context_guardian.py     # Cross-platform stdlib unittest suite
├── install.sh                       # macOS / Linux multi-editor installer & updater (LF)
├── install.ps1                      # Windows PowerShell multi-editor installer & updater
├── .github/workflows/tests.yml      # Cross-platform CI matrix (Ubuntu, Windows, macOS)
└── LICENSE                          # MIT
```

</details>

---

## 🧪 Running Tests

```bash
python -m unittest discover -s tests -v
```

---

## 📄 License

MIT — see [LICENSE](LICENSE).
