# context-guardian

[![Release](https://img.shields.io/github/v/release/Mustafa8522d/context-guardian)](https://github.com/Mustafa8522d/context-guardian/releases)
[![Tests](https://img.shields.io/github/actions/workflow/status/Mustafa8522d/context-guardian/tests.yml?label=tests)](https://github.com/Mustafa8522d/context-guardian/actions/workflows/tests.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](.github/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

An agent skill and zero-dependency Python CLI toolkit that keeps coding-agent context small. It maps repositories with line-numbered symbols, extracts single functions or classes by name, trims compiler and test logs while preserving exit codes, and checks `.ai/` session notes for stale paths or symbols.

![Terminal output of context-guardian scripts](assets/demo.png)

## Why

| Default agent behavior | What `context-guardian` does |
| :--- | :--- |
| Lists directories blindly and opens lockfiles, `node_modules`, or engine caches (`Intermediate`, `Library`, `.pio`, `target`). | `repo_map.py` prints a filtered symbol tree respecting `.gitignore` and `.cgignore`, and `--changed` limits output to modified or untracked git files. |
| Reads entire files just to inspect one function, or edits from partial excerpts. | `read_symbol.py` extracts the enclosing function, method, class, or struct with decorators, doc-comments, and line numbers. |
| Dumps verbose build and test output into chat, and shell pipes hide the original exit code. | `trim_log.py -- <cmd>` strips ANSI escapes, collapses repeated warnings, keeps stack traces (up to 25 lines per trace) and ±3 error lines, saves raw output with `--save-raw`, and exits with the command's real code. |
| Loses track of decisions across long chats or reads outdated notes in a fresh session. | `.ai/STATE.md` (kept under 80 lines) and `.ai/HANDOFF.md` carry state between chats, while `cg_doctor.py` checks referenced files and symbols against the working tree. |

Measured on this repository itself (`python scripts/cg_doctor.py --path .`): `repo_map.py --symbols` maps 23 files (214 KB of source, ~54,900 estimated tokens) into 1.8 KB (~450 tokens). Reading `is_critical_line` via `read_symbol.py` returns 6 lines instead of all 558 lines of `scripts/trim_log.py`.

## Install

Requires Python 3.10+ (standard library only, no `pip` packages) and `git`.

### Download and inspect first (recommended)

**macOS / Linux:**
```bash
curl -fsSLO https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.0/install.sh
less install.sh
bash install.sh
```

**Windows (PowerShell):**
```powershell
Invoke-WebRequest https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.0/install.ps1 -OutFile install.ps1
Get-Content install.ps1
.\install.ps1
```

### Direct one-line install (pinned to `v2.0`)

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.0/install.sh | bash
```

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.0/install.ps1 | iex
```

With no flags, the installer auto-detects `~/.claude` and `~/.gemini` (installing to both if neither exists). Re-run it to pull updates.

<details>
<summary>Multi-editor flags (Codex, Cursor, Windsurf, per-project, or all agents)</summary>

**macOS / Linux:**
```bash
# Antigravity, Claude Code, Codex, Cursor, and Windsurf
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.0/install.sh | bash -s -- --all-agents

# Codex only
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.0/install.sh | bash -s -- --codex

# Current project (.agents/skills/context-guardian + Cursor/Windsurf rules + cg init)
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.0/install.sh | bash -s -- --project --cursor --windsurf
```

**Windows (PowerShell):**
```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.0/install.ps1))) -AllAgents
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.0/install.ps1))) -Project -Cursor -Windsurf
```

Pass `--dry-run` (or `-DryRun`) to print planned targets without modifying files.

</details>

<details>
<summary>Manual git clone</summary>

```bash
# Antigravity / Gemini (global)
git clone --depth 1 --branch v2.0 https://github.com/Mustafa8522d/context-guardian.git ~/.gemini/config/skills/context-guardian

# Claude Code (global)
git clone --depth 1 --branch v2.0 https://github.com/Mustafa8522d/context-guardian.git ~/.claude/skills/context-guardian

# Codex (global)
git clone --depth 1 --branch v2.0 https://github.com/Mustafa8522d/context-guardian.git ~/.codex/skills/context-guardian

# Per-project workspace
git clone --depth 1 --branch v2.0 https://github.com/Mustafa8522d/context-guardian.git .agents/skills/context-guardian
```

</details>

## Usage

### Chat triggers

| Trigger | Action |
| :--- | :--- |
| `/context-guardian` | Activate the skill explicitly. |
| `cg init` | Create `.ai/` and add it to `.git/info/exclude` without editing `.gitignore`. |
| `cg status` | Check `.ai/STATE.md` and `.ai/HANDOFF.md` for missing files or symbols, and print estimated savings. |
| `cg map` | Print a filtered repository map with line-numbered symbols. |
| `cg diff` | Print symbols only for modified, staged, and untracked git files. |
| `cg state` | Update `.ai/STATE.md` (kept under 80 lines). |
| `cg handoff` | Write `.ai/HANDOFF.md` from `references/handoff_template.md`. |
| `cg resume` | Read `.ai/HANDOFF.md` (and `.ai/STATE.md` if present) and continue. |

### Standalone CLI

Extract a single function with exact line numbers:

```bash
python scripts/read_symbol.py scripts/trim_log.py is_critical_line
```

Output:
```text
# scripts/trim_log.py:132-137 (is_critical_line)
132: def is_critical_line(line: str) -> bool:
133:     if not CRITICAL_RE.search(line):
134:         return False
135:     if BENIGN_CRITICAL_RE.search(line) and not REAL_ERROR_RE.search(line):
136:         return False
137:     return True
```

Other CLI commands:
```bash
python scripts/cg_doctor.py --path . --init
python scripts/cg_doctor.py --path .
python scripts/repo_map.py --path . --symbols
python scripts/repo_map.py --path . --changed --symbols
python scripts/trim_log.py --save-raw .ai/last_run.log -- pytest -vv
```

Optional `PreToolUse` read-guard hooks for Antigravity and Claude Code are documented in [references/hooks_guide.md](references/hooks_guide.md). Release history is in [CHANGELOG.md](CHANGELOG.md).

## Limitations

- Symbol extraction uses Python's `ast` module for `.py` files and regex + brace/indent scanning for other languages (JS/TS, C/C++, C#, Rust, Go, Java, Kotlin, Swift, Dart, PHP, GDScript, SQL, HLSL/GLSL, Protobuf). Heavily macro-generated C/C++ or unusual multi-line syntax can still be missed.
- `trim_log.py -- <cmd>` buffers output until the subprocess exits, so do not wrap interactive prompts or long-running servers with it.
- Token counts reported by `cg_doctor.py` are rough estimates (`characters / 4`), not model-specific tokenizer counts.
- `cg_guard_hook.py` is opt-in and only runs in hosts that support command-based `PreToolUse` hooks (Antigravity and Claude Code).

## Development

Run the test suite (stdlib `unittest`, tested in CI on Ubuntu, macOS, and Windows with Python 3.10 and 3.12):

```bash
python -m unittest discover -s tests -v
```

## License

MIT. See [LICENSE](LICENSE).
