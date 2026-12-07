# Optional Guard Hooks Setup

`scripts/cg_guard_hook.py` is an optional, stdlib-only `PreToolUse` hook that enforces context-guardian's read discipline automatically before the agent opens a file.

## What It Blocks
- **Lockfiles**: `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `cargo.lock`, `poetry.lock`, `uv.lock`
- **Heavy / generated directories**: `node_modules`, `dist`, `build`, `.next`, `.nuxt`, `coverage`, `.venv`, `venv`, `target`, `vendor`, `__pycache__`, `.pio`, `Intermediate`, `Saved`, `DerivedDataCache`, `Binaries`, `Library`, `Temp`, `obj`
- **Minified bundles**: `*.min.js`, `*.min.css`
- **Binary / engine assets**: `.uasset`, `.umap`, `.blend`, `.fbx`, `.wav`, `.mp4`, `.exe`, `.dll`, `.so`, `.o`, `.bin`, `.elf`, `.zip`, `.pak`, `.dds`, `.tga`, `.glb`, `.gltf`, `.woff`, `.woff2`, `.pyc`, `.pdb` *(multimodal images `.png`/`.jpg`/`.jpeg` and `.pdf` are allowed by default; pass `--block-media` to block them too)*

The hook auto-detects Antigravity and Claude Code payloads, exits `0` on every invocation, and fails open on empty or malformed input so it never breaks a session.

---

## Antigravity Setup

Add the `"context-guardian-guard"` entry to either:
- **Project-local**: `<repo>/.agents/hooks.json`
- **Global**: `~/.gemini/config/hooks.json`

Copy from `extras/antigravity-hooks.json` (or merge into your existing `hooks.json`):

```json
{
  "context-guardian-guard": {
    "enabled": true,
    "PreToolUse": [
      {
        "matcher": "read_file|view_file",
        "hooks": [
          {
            "type": "command",
            "command": "python ~/.gemini/config/skills/context-guardian/scripts/cg_guard_hook.py",
            "timeout": 10
          }
        ]
      }
    ]
  }
}
```

> **Notes:**
> - On macOS/Linux systems where only `python3` is on `PATH`, replace `python` with `python3`.
> - On Windows (`cmd.exe` or direct process spawn where `~` may not expand), replace `~` with `%USERPROFILE%` or your full user path (e.g., `C:/Users/<you>/.gemini/config/skills/context-guardian/scripts/cg_guard_hook.py`).

---

## Claude Code Setup

Merge the `"hooks"` block from `extras/claude-hooks.json` into `~/.claude/settings.json` (global) or `.claude/settings.json` (project-local):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Read",
        "hooks": [
          {
            "type": "command",
            "command": "python ~/.claude/skills/context-guardian/scripts/cg_guard_hook.py",
            "timeout": 10
          }
        ]
      }
    ]
  }
}
```

---

## Optional Session-Length Reminders (`--session-warn`)

Append `--session-warn 25` to the hook command to print a gentle reminder on `stderr` every 25 allowed reads per session (state is tracked in `<cwd>/.ai/.hook_state.json` only when `<cwd>/.ai/` already exists—e.g., after `cg init`—so uninitialized repos never get untracked `.ai/` folders):

```json
"command": "python ~/.gemini/config/skills/context-guardian/scripts/cg_guard_hook.py --session-warn 25"
```

When a session hits a multiple of `N` reads, the hook emits:
```text
[context-guardian] Session reached 25 reads — consider running 'cg handoff' soon.
```

---

## Disabling Cleanly

- **Antigravity**: Set `"enabled": false` inside `"context-guardian-guard"` (or remove the `"context-guardian-guard"` key from `hooks.json`).
- **Claude Code**: Remove the `"Read"` matcher entry from `"hooks"."PreToolUse"` in `settings.json`.
- **Disable reminders only**: Remove `--session-warn <N>` (or set `--session-warn 0`).
