<h1 align="center">Context Guardian</h1>

<p align="center">
  <strong>Find the functions and tests that matter to a coding task.</strong><br>
  A local Python CLI and agent skill for reading code, trimming logs and handing off work.
</p>

<div align="center">

[![Release](https://img.shields.io/github/v/release/Mustafa8522d/context-guardian)](https://github.com/Mustafa8522d/context-guardian/releases)
[![Tests](https://img.shields.io/github/actions/workflow/status/Mustafa8522d/context-guardian/tests.yml?label=tests)](https://github.com/Mustafa8522d/context-guardian/actions/workflows/tests.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](.github/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

[Quick start](#quick-start) · [Agent setup](#agent-skill) · [Commands](#terminal-commands) · [Benchmarks](BENCHMARKS.md) · [Releases](https://github.com/Mustafa8522d/context-guardian/releases)

</div>

## Quick start

Run this example in a fresh checkout with **Python 3.10+** and **Git**. It works without an API key or third-party Python packages.

```bash
git clone --depth 1 --branch v2.2.0 https://github.com/Mustafa8522d/context-guardian.git
cd context-guardian
python scripts/cg.py focus "Fix Rust compiler error handling" --budget 1500
```

**What did the search find?** In this repository, the command returns three definitions in an estimated **1,167 tokens**. Each result includes the source code, file path and line numbers.

| Where to look | What it tells you |
| --- | --- |
| [Regression test](tests/test_context_guardian.py#L427-L453) | Which lines of a Rust compiler error must survive trimming |
| [`_scan_compiler_diag`](scripts/trim_log.py#L265-L283) | Where a multiline diagnostic ends |
| [`group_trace_blocks`](scripts/trim_log.py#L286-L344) | How the trimmer keeps those lines together |

> **Got `0 definitions`?** The search starts in your current directory. Run `cg map` to check the root, or pass `--path /path/to/project` and use a name from that project. If the summary shows matches over budget, increase `--budget`.

## Install

### Terminal CLI

Install the tagged release once to use `cg` in any project.

```bash
pipx install git+https://github.com/Mustafa8522d/context-guardian.git@v2.2.0
cg --help
```

Already in a checkout? Run `pipx install .` or `python -m pip install .` inside a virtual environment. Packaging uses setuptools at build time. To remove the CLI, use `pipx uninstall context-guardian` or `python -m pip uninstall context-guardian` in the same environment.

### Agent skill

The skill guides your coding agent through repository mapping, targeted reads, log trimming and session handoffs. The installers set up the skill separately from the terminal command.

```bash
# macOS / Linux
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.2.0/install.sh | bash
```

```powershell
# Windows (PowerShell)
irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.2.0/install.ps1 | iex
```

By default, the installer detects Claude Code and Antigravity/Gemini. It installs both if neither is detected. The installer scripts come from `v2.2.0` and track `main` for the skill itself. For a fixed version, use the manual clone instructions below.

| Agent | Install flag | Lands in | Invoke |
| :--- | :--- | :--- | :--- |
| Claude Code | default / `--all-agents` | `~/.claude/skills/context-guardian` | `/context-guardian` or `cg map` |
| Antigravity / Gemini | default / `--all-agents` | `~/.gemini/config/skills/context-guardian` | `/context-guardian` or `cg map` |
| Codex | `--codex` / `--all-agents` | `~/.codex/skills/context-guardian` | `cg map` (optional `extras/agents-snippet.md`) |
| Cursor | `--cursor` / `--project --cursor` | `~/.cursor/skills/context-guardian` (or `.cursor/rules/context-guardian.mdc` with `--project`) | `cg map` or reference the rule |
| Windsurf | `--windsurf` / `--project --windsurf` | `~/.codeium/windsurf/skills/context-guardian` (or `.windsurf/rules/context-guardian.md` with `--project`) | `cg map` or reference the rule |

<details>
<summary>Inspect the installers and preview changes</summary>

**macOS / Linux:**
```bash
curl -fsSLO https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.2.0/install.sh
less install.sh
bash install.sh --dry-run
bash install.sh
```

**Windows (PowerShell):**
```powershell
Invoke-WebRequest https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.2.0/install.ps1 -OutFile install.ps1
Get-Content install.ps1
.\install.ps1 -DryRun
.\install.ps1
```

</details>

<details>
<summary>Multi-editor and per-project flags</summary>

**macOS / Linux:**
```bash
# Antigravity, Claude Code, Codex, Cursor, and Windsurf
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.2.0/install.sh | bash -s -- --all-agents

# Codex only
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.2.0/install.sh | bash -s -- --codex

# Current project (.agents/skills/context-guardian + Cursor/Windsurf rules + cg init)
curl -fsSL https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.2.0/install.sh | bash -s -- --project --cursor --windsurf
```

**Windows (PowerShell):**
```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.2.0/install.ps1))) -AllAgents
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/Mustafa8522d/context-guardian/v2.2.0/install.ps1))) -Project -Cursor -Windsurf
```

Pass `--dry-run` (or `-DryRun`) with any combination to preview planned targets without modifying files.

</details>

<details>
<summary>Manual git clone (pinned to v2.2.0)</summary>

```bash
# Antigravity / Gemini (global)
git clone --depth 1 --branch v2.2.0 https://github.com/Mustafa8522d/context-guardian.git ~/.gemini/config/skills/context-guardian

# Claude Code (global)
git clone --depth 1 --branch v2.2.0 https://github.com/Mustafa8522d/context-guardian.git ~/.claude/skills/context-guardian

# Codex (global)
git clone --depth 1 --branch v2.2.0 https://github.com/Mustafa8522d/context-guardian.git ~/.codex/skills/context-guardian

# Per-project workspace
git clone --depth 1 --branch v2.2.0 https://github.com/Mustafa8522d/context-guardian.git .agents/skills/context-guardian
```

</details>

<details>
<summary>Update or remove the agent skill</summary>

- **Update:** Re-run the installer with the same flags, or run `git -C <install-dir> pull --ff-only`.
- **Uninstall:** Delete the cloned skill directory (for example `~/.claude/skills/context-guardian`, `~/.gemini/config/skills/context-guardian`, `~/.codex/skills/context-guardian`, or `.agents/skills/context-guardian`). If you installed per-project rules or initialized a repo, also remove `.cursor/rules/context-guardian.mdc`, `.windsurf/rules/context-guardian.md`, `.ai/`, and the `.ai/` entry in `.git/info/exclude`. If you enabled the optional `PreToolUse` hook, remove it from `hooks.json` or `settings.json` (see [references/hooks_guide.md](references/hooks_guide.md)).

</details>

## Usage

### Terminal commands

Use `cg COMMAND --help` for flags. From the checkout, `python scripts/cg.py` works in place of `cg`.

| Example | Result |
| :--- | :--- |
| `cg focus "Fix Rust compiler error handling" --budget 1500` | Ranked source definitions with paths and line numbers |
| `cg map --depth 4` | File tree and symbol previews |
| `cg diff` | Symbols in modified, staged and untracked files. Falls back to a full map outside Git |
| `cg read scripts/trim_log.py is_critical_line` | Definition by name, with a default display limit of 200 lines |
| `cg trim -- python -m unittest discover -s tests -v` | Trimmed output with the command's exit code |
| `cg init` | Create `.ai/` and exclude local notes in Git |
| `cg status --strict` | Check notes and return a nonzero status for health issues |
| `cg stats --json` | Current map and last saved log estimates, without session tracking |
| `cg handoff` | After init, create a template to fill in. Existing notes are never replaced |

### How focus chooses code

```bash
cg focus "duplicate warnings" --path scripts --limit 3 --budget 1000
cg focus IgnoreMatcher.is_ignored --limit 1 --json
```

Focus splits identifiers such as `readSymbol` and `read_symbol`, ranks name, path and source matches, and gives rarer words more weight. It checks definitions beyond the map's eight-symbol preview. It uses local keyword matching, so try the exact symbol or narrower terms when a paraphrase misses.

- The defaults are 3,000 estimated tokens and at most 8 definitions. Each estimate rounds the UTF-8 byte count up to units of four, including headers, line numbers and line breaks. Actual model counts vary.
- Focus skips overlapping spans and definitions that do not fit. It can leave budget unused. Plain text goes to stdout and the summary to stderr. With `--json`, the budget covers the `context` field only. Metadata includes selected ranges, matched terms and counts.
- The scanner respects nested `.gitignore` and `.cgignore` rules using the project's lightweight matcher. It skips linked entries, unrecognized extensions, non-UTF-8 or NUL-containing sources, and files over 512 KiB. Language parsing is best effort. No index is stored.
- Exit codes are `0` for a result, `1` if nothing matched or fit, and `2` for invalid arguments. Raise the budget or use `cg read` for a long definition.

<details>
<summary>Chat commands for agents</summary>

| Trigger | Action |
| :--- | :--- |
| `/context-guardian` | Activate the skill explicitly. |
| `cg init` | Create `.ai/` and add it to `.git/info/exclude` without editing `.gitignore`. |
| `cg status` | Check `.ai/STATE.md` and `.ai/HANDOFF.md` for missing files or symbols, and print estimated savings. |
| `cg map` | Print a filtered repository map with line-numbered symbols. |
| `cg diff` | Print symbols only for modified, staged, and untracked git files. |
| `cg focus "task"` | Find relevant definitions with a configurable budget. |
| `cg stats` | Compare the current map and last saved log with their inputs. |
| `cg state` | Update `.ai/STATE.md` (kept under 80 lines). |
| `cg handoff` | Write `.ai/HANDOFF.md` from `references/handoff_template.md`. |
| `cg resume` | Read `.ai/HANDOFF.md` (and `.ai/STATE.md` if present) and continue. |

The agent can fill in a handoff from the conversation. `cg state` and `cg resume` are chat instructions only.

</details>

<details>
<summary>Run individual scripts without installing the CLI</summary>

```bash
python scripts/read_symbol.py scripts/trim_log.py is_critical_line
python scripts/cg_doctor.py --path . --init
python scripts/cg_doctor.py --path .
python scripts/repo_map.py --path . --symbols
python scripts/repo_map.py --path . --changed --symbols
python scripts/trim_log.py --save-raw .ai/last_run.log -- python -m unittest discover -s tests -v
```

</details>

<details>
<summary>Project files and their roles</summary>

| File | Role |
| :--- | :--- |
| [`SKILL.md`](SKILL.md) | Agent protocol (kept under 90 lines) |
| [`scripts/cg.py`](scripts/cg.py) | Terminal command dispatcher |
| [`scripts/focus.py`](scripts/focus.py) | Task ranking and budgeted source extraction |
| [`benchmarks/run.py`](benchmarks/run.py) | Offline retrieval benchmarks |
| [`scripts/repo_map.py`](scripts/repo_map.py) | Filtered repository and symbol tree (`--symbols`, `--changed`) |
| [`scripts/read_symbol.py`](scripts/read_symbol.py) | Complete function, class, struct, and method extractor |
| [`scripts/trim_log.py`](scripts/trim_log.py) | ANSI/noise log trimmer and `-- <cmd>` exit-code wrapper |
| [`scripts/cg_doctor.py`](scripts/cg_doctor.py) | `.ai/` initializer, stale-reference checker, and savings estimator |
| [`scripts/cg_guard_hook.py`](scripts/cg_guard_hook.py) | Opt-in `PreToolUse` read guard for Antigravity and Claude Code |
| [`references/hooks_guide.md`](references/hooks_guide.md) | Setup and disable instructions for the optional guard hook |
| [`extras/`](extras/) | Rule templates for Cursor, Windsurf, `AGENTS.md`, and hook JSON configs |

</details>

## Measuring context size

The demo shows how a repository map compares with the files on disk and how `cg read` isolates one function. Actual session usage depends on what the agent reads.

![Terminal output: cg_doctor.py reporting recon savings, then read_symbol.py extracting is_critical_line from trim_log.py](assets/demo.svg)

The [benchmark report](BENCHMARKS.md) covers 14 retrieval tasks, including three misses at a budget of 1,500 estimated tokens.

## Limitations

- Symbol extraction uses Python's `ast` module for `.py` files and regex + brace/indent scanning for other languages (JS/TS, C/C++, C#, Rust, Go, Java, Kotlin, Swift, Dart, PHP, GDScript, SQL, HLSL/GLSL, Protobuf). Heavily macro-generated C/C++ or unusual multi-line syntax can still be missed.
- `trim_log.py -- <cmd>` buffers output until the subprocess exits, so do not wrap interactive prompts or long-running servers with it.
- The doctor estimates tokens using bytes for the map and characters for logs, divided by four. It has no access to session billing.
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
