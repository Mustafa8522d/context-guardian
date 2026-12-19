# context-guardian

**An agent skill and zero-dependency Python CLI that keeps coding-agent context small without guessing code.**

[SKILL.md](SKILL.md) · [Hooks guide](references/hooks_guide.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

[![Release](https://img.shields.io/github/v/release/Mustafa8522d/context-guardian)](https://github.com/Mustafa8522d/context-guardian/releases)
[![Tests](https://img.shields.io/github/actions/workflow/status/Mustafa8522d/context-guardian/tests.yml?label=tests)](https://github.com/Mustafa8522d/context-guardian/actions/workflows/tests.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](.github/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

```bash
# macOS / Linux (see Install below to inspect the script first or target other editors)
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.1.0/install.sh | bash
```

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.1.0/install.ps1 | iex
```

![Terminal output: cg_doctor.py reporting recon savings, then read_symbol.py extracting is_critical_line from trim_log.py](assets/demo.svg)

## What changes

| Without `context-guardian` | With `context-guardian` |
| :--- | :--- |
| Scans directories blindly and opens lockfiles, `node_modules`, or engine caches (`Intermediate`, `Library`, `.pio`, `target`). | `repo_map.py --symbols` prints a filtered symbol tree respecting `.gitignore` and `.cgignore` (`--changed` limits output to dirty git files). |
| Reads all 550 lines of `scripts/trim_log.py` just to inspect one function, or edits from partial excerpts. | `read_symbol.py` extracts the enclosing function, method, class, or struct with decorators, doc-comments, and line numbers (6 lines for `is_critical_line`). |
| Dumps verbose build and test output into chat, while shell pipes hide the original exit code. | `trim_log.py -- <cmd>` strips ANSI escapes, deduplicates warnings, keeps stack traces (up to 25 lines per trace) and ±3 error lines, saves raw output via `--save-raw`, and preserves the exit code. |
| Loses track of settled decisions across long sessions or reads stale notes in a fresh chat. | `.ai/STATE.md` (under 80 lines) and `.ai/HANDOFF.md` carry state between chats; `cg_doctor.py` checks referenced paths and symbols against the working tree. |

Measured on this repository with `python scripts/cg_doctor.py --path .`: the `repo_map.py --symbols` map covers 30 files (231.3 KB) in 2.0 KB, about 58,700 estimated tokens saved (99.1%). Reading `is_critical_line` with `read_symbol.py` returns 6 lines instead of all 550 lines of `scripts/trim_log.py`.

## How it works

1. **Map before reading.** At the start of a task, the agent runs `repo_map.py --symbols` (or `--changed --symbols` on active edits) instead of listing folders and opening files at random.
2. **Read the exact enclosing unit.** Before editing, the agent extracts the full function, class, or struct via `read_symbol.py` so it keeps context small without guessing signatures.
3. **Wrap noisy commands.** Compilers, test runners, and game-engine builds run through `trim_log.py --save-raw .ai/last_run.log -- <cmd>` so only errors, traces, and summaries enter chat while the real exit code is preserved.
4. **Keep delta notes and hand off cleanly.** Settled decisions live in `.ai/STATE.md` (<80 lines); when a milestone finishes or a chat grows heavy, `cg handoff` writes `.ai/HANDOFF.md` for a fresh session.

Example in chat:

> `cg map`, then check why `trim_log.py` dropped a Rust error span in `tests/test_context_guardian.py` and run the suite trimmed.

6 rules in the protocol (full text in [SKILL.md](SKILL.md)):

1. Run `repo_map.py` before opening files; skip lockfiles, bundles, binaries, and build caches.
2. Read the complete enclosing symbol via `read_symbol.py` before editing; never guess signatures.
3. Wrap verbose build and test commands with `trim_log.py -- <cmd>`.
4. Keep `.ai/STATE.md` under 80 lines and verify it with `cg status`.
5. Hand off to `.ai/HANDOFF.md` on milestone boundaries, domain switches, or after 12+ heavy turns.
6. Batch related reads and edits; skip `.ai/` notes for trivial one-shot questions.

## Install

Requires **Python 3.10+** (standard library only, no `pip` packages) and **git**.

With no flags, the installer auto-detects `~/.claude` and `~/.gemini` (installing to both if neither exists). Note that the pinned `v2.1.0` installer scripts clone the repository's `main` branch and pull fast-forward updates on re-run; use manual `git clone --branch v2.1.0` below if you want the exact `v2.1.0` tag frozen on disk.

### Download and inspect first (recommended)

**macOS / Linux:**
```bash
curl -fsSLO https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.1.0/install.sh
less install.sh
bash install.sh --dry-run
bash install.sh
```

**Windows (PowerShell):**
```powershell
Invoke-WebRequest https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.1.0/install.ps1 -OutFile install.ps1
Get-Content install.ps1
.\install.ps1 -DryRun
.\install.ps1
```

### Supported agents

| Agent | Install flag | Lands in | Invoke |
| :--- | :--- | :--- | :--- |
| Claude Code | default / `--all-agents` | `~/.claude/skills/context-guardian` | `/context-guardian` or `cg map` |
| Antigravity / Gemini | default / `--all-agents` | `~/.gemini/config/skills/context-guardian` | `/context-guardian` or `cg map` |
| Codex | `--codex` / `--all-agents` | `~/.codex/skills/context-guardian` | `cg map` (optional `extras/agents-snippet.md`) |
| Cursor | `--cursor` / `--project --cursor` | `~/.cursor/skills/context-guardian` (or `.cursor/rules/context-guardian.mdc` with `--project`) | `cg map` or reference the rule |
| Windsurf | `--windsurf` / `--project --windsurf` | `~/.codeium/windsurf/skills/context-guardian` (or `.windsurf/rules/context-guardian.md` with `--project`) | `cg map` or reference the rule |

<details>
<summary>Multi-editor and per-project flags</summary>

**macOS / Linux:**
```bash
# Antigravity, Claude Code, Codex, Cursor, and Windsurf
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.1.0/install.sh | bash -s -- --all-agents

# Codex only
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.1.0/install.sh | bash -s -- --codex

# Current project (.agents/skills/context-guardian + Cursor/Windsurf rules + cg init)
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.1.0/install.sh | bash -s -- --project --cursor --windsurf
```

**Windows (PowerShell):**
```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.1.0/install.ps1))) -AllAgents
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.1.0/install.ps1))) -Project -Cursor -Windsurf
```

Pass `--dry-run` (or `-DryRun`) with any combination to preview planned targets without modifying files.

</details>

<details>
<summary>Manual git clone (pinned to v2.1.0)</summary>

```bash
# Antigravity / Gemini (global)
git clone --depth 1 --branch v2.1.0 https://github.com/Mustafa8522d/context-guardian.git ~/.gemini/config/skills/context-guardian

# Claude Code (global)
git clone --depth 1 --branch v2.1.0 https://github.com/Mustafa8522d/context-guardian.git ~/.claude/skills/context-guardian

# Codex (global)
git clone --depth 1 --branch v2.1.0 https://github.com/Mustafa8522d/context-guardian.git ~/.codex/skills/context-guardian

# Per-project workspace
git clone --depth 1 --branch v2.1.0 https://github.com/Mustafa8522d/context-guardian.git .agents/skills/context-guardian
```

</details>

### Update and uninstall

- **Update:** Re-run the installer with the same flags, or run `git -C <install-dir> pull --ff-only`.
- **Uninstall:** Delete the cloned skill directory (for example `~/.claude/skills/context-guardian`, `~/.gemini/config/skills/context-guardian`, `~/.codex/skills/context-guardian`, or `.agents/skills/context-guardian`). If you installed per-project rules or initialized a repo, also remove `.cursor/rules/context-guardian.mdc`, `.windsurf/rules/context-guardian.md`, `.ai/`, and the `.ai/` entry in `.git/info/exclude`. If you enabled the optional `PreToolUse` hook, remove it from `hooks.json` or `settings.json` (see [references/hooks_guide.md](references/hooks_guide.md)).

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

```bash
python scripts/read_symbol.py scripts/trim_log.py is_critical_line
python scripts/cg_doctor.py --path . --init
python scripts/cg_doctor.py --path .
python scripts/repo_map.py --path . --symbols
python scripts/repo_map.py --path . --changed --symbols
python scripts/trim_log.py --save-raw .ai/last_run.log -- pytest -vv
```

## Key files

| File | Role |
| :--- | :--- |
| [`SKILL.md`](SKILL.md) | Agent protocol (kept under 90 lines) |
| [`scripts/repo_map.py`](scripts/repo_map.py) | Filtered repository and symbol tree (`--symbols`, `--changed`) |
| [`scripts/read_symbol.py`](scripts/read_symbol.py) | Complete function, class, struct, and method extractor |
| [`scripts/trim_log.py`](scripts/trim_log.py) | ANSI/noise log trimmer and `-- <cmd>` exit-code wrapper |
| [`scripts/cg_doctor.py`](scripts/cg_doctor.py) | `.ai/` initializer, stale-reference checker, and savings estimator |
| [`scripts/cg_guard_hook.py`](scripts/cg_guard_hook.py) | Opt-in `PreToolUse` read guard for Antigravity and Claude Code |
| [`references/hooks_guide.md`](references/hooks_guide.md) | Setup and disable instructions for the optional guard hook |
| [`extras/`](extras/) | Rule templates for Cursor, Windsurf, `AGENTS.md`, and hook JSON configs |

## Limitations

- Symbol extraction uses Python's `ast` module for `.py` files and regex + brace/indent scanning for other languages (JS/TS, C/C++, C#, Rust, Go, Java, Kotlin, Swift, Dart, PHP, GDScript, SQL, HLSL/GLSL, Protobuf). Heavily macro-generated C/C++ or unusual multi-line syntax can still be missed.
- `trim_log.py -- <cmd>` buffers output until the subprocess exits, so do not wrap interactive prompts or long-running servers with it.
- Token counts reported by `cg_doctor.py` are rough estimates (`characters / 4`), not model-specific tokenizer counts.
- `cg_guard_hook.py` is opt-in and only runs in hosts that support command-based `PreToolUse` hooks (Antigravity and Claude Code). See [SECURITY.md](SECURITY.md) for what the installers, scripts, and hook touch on disk.

## Development

Run the test suite (stdlib `unittest`, tested in CI on Ubuntu, macOS, and Windows with Python 3.10 and 3.12):

```bash
python -m unittest discover -s tests -v
```

Regenerate the README terminal demo after changing `cg_doctor.py` or `read_symbol.py` output:

```bash
python assets/render_demo.py
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for invariants and PR expectations.

## License

MIT. See [LICENSE](LICENSE).
