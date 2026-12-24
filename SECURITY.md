# Security Policy

`context-guardian` runs locally on your machine through its installers, Python scripts, and optional `PreToolUse` hook. This file states what those components touch and how to report security issues.

## What runs on your machine

- **Python scripts (`scripts/*.py`):** Standard library only (Python 3.10+). None of the scripts make network requests.
  - `cg focus` scans local source files and prints selected code. Review text and JSON before sharing, since snippets can contain private information. No index or query history is written.
  - `cg handoff` creates a new `.ai/HANDOFF.md` from the packaged template only when the local directory exists. It refuses to replace an existing file.
  - `repo_map.py` and `read_symbol.py` are read-only (besides running `git` in `repo_map.py` to inspect working-tree status).
  - `cg_doctor.py --init` creates `<repo>/.ai/` and appends `.ai/` to `<repo>/.git/info/exclude` without modifying `.gitignore`.
  - `trim_log.py -- <command>` executes the command you pass with its arguments (without a shell) and writes raw output only when `--save-raw <path>` is specified.
- **Optional `PreToolUse` hook (`scripts/cg_guard_hook.py`):** Off by default. When enabled, it reads tool-call JSON from `stdin`, checks the requested file path against blocked patterns, and exits `0` (failing open on empty or malformed input). When `--session-warn N` is passed and `<cwd>/.ai/` already exists, it records read counts in `<cwd>/.ai/.hook_state.json`. It never reads file contents or accesses the network.
- **Installers (`install.sh`, `install.ps1`):** Clone this repository with `git clone --depth 1` into the selected agent skill directories (or run `git pull --ff-only` when updating an existing clone). With `--project`, they also copy selected rule templates into `.cursor/rules/` or `.windsurf/rules/` and run `cg_doctor.py --init`. They do not modify shell profiles, global Git configuration, or `.gitignore`. Pass `--dry-run` (or `-DryRun`) to preview every target before running.

## Safe usage

- Download and inspect `install.sh` or `install.ps1` before running them, or clone the repository manually.
- Only run `trim_log.py -- <command>` and the skill scripts inside repositories you trust.
- Review `.ai/STATE.md`, `.ai/HANDOFF.md`, and `.ai/last_run.log` before sharing them outside your machine, as command logs can contain local paths or environment output.

## Reporting a vulnerability

If you find a security bug (such as path traversal, unintended file modification, command injection in installers or scripts, or unsafe hook behavior):

1. Open a private security advisory through the repository's **Security > Advisories** tab on GitHub, if enabled.
2. If private reporting is unavailable, open a GitHub issue describing the problem without posting sensitive exploit details or private data, and request a private channel.

Include the affected file, reproduction steps, OS, and Python version.
