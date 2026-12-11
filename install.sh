#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/Mustafa8522d/context-guardian.git"
CLAUDE_ROOT="$HOME/.claude"
GEMINI_ROOT="$HOME/.gemini"
CODEX_ROOT="$HOME/.codex"
CURSOR_ROOT="$HOME/.cursor"
WINDSURF_ROOT="$HOME/.codeium/windsurf"

OPT_CODEX=0
OPT_CURSOR=0
OPT_WINDSURF=0
OPT_PROJECT=0
OPT_PROJECT_DIR=""
OPT_ALL_AGENTS=0
OPT_DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: install.sh [OPTIONS]

Install or update context-guardian across AI coding agents.
With no target flags, auto-detects ~/.claude and ~/.gemini (installs to both if neither exists).

Options:
  --codex               Install/update for Codex (~/.codex/skills/context-guardian)
  --cursor              Install/update for Cursor (~/.cursor/skills/context-guardian)
  --windsurf            Install/update for Windsurf (~/.codeium/windsurf/skills/context-guardian)
  --project             Install/update into current project (.agents/skills/context-guardian)
                        and copy selected editor rules (.cursor/rules, .windsurf/rules)
  --project-dir <DIR>   Target project directory (implies --project)
  --all-agents          Install/update for Antigravity, Claude Code, Codex, Cursor, and Windsurf
  --dry-run             Print planned targets and actions without modifying disk
  -h, --help            Show this help message
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --codex)
      OPT_CODEX=1
      ;;
    --cursor)
      OPT_CURSOR=1
      ;;
    --windsurf)
      OPT_WINDSURF=1
      ;;
    --project)
      OPT_PROJECT=1
      ;;
    --project-dir)
      if [ "$#" -lt 2 ]; then
        echo "Error: --project-dir requires a directory argument." >&2
        exit 1
      fi
      shift
      OPT_PROJECT_DIR="$1"
      OPT_PROJECT=1
      ;;
    --all-agents)
      OPT_ALL_AGENTS=1
      ;;
    --dry-run)
      OPT_DRY_RUN=1
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: unknown option '$1'. Use --help for usage." >&2
      exit 1
      ;;
  esac
  shift
done

if [ "$OPT_DRY_RUN" -eq 0 ] && ! command -v git >/dev/null 2>&1; then
  echo "Error: git is required to install context-guardian." >&2
  exit 1
fi

TARGETS=()
add_target() {
  local candidate="$1"
  local existing
  for existing in "${TARGETS[@]+"${TARGETS[@]}"}"; do
    if [ "$existing" = "$candidate" ]; then
      return
    fi
  done
  TARGETS+=("$candidate")
}

EXPLICIT_GLOBAL=0
if [ "$OPT_ALL_AGENTS" -eq 1 ]; then
  EXPLICIT_GLOBAL=1
  add_target "$CLAUDE_ROOT/skills/context-guardian"
  add_target "$GEMINI_ROOT/config/skills/context-guardian"
  add_target "$CODEX_ROOT/skills/context-guardian"
  add_target "$CURSOR_ROOT/skills/context-guardian"
  add_target "$WINDSURF_ROOT/skills/context-guardian"
elif [ "$OPT_PROJECT" -eq 0 ]; then
  if [ "$OPT_CODEX" -eq 1 ]; then
    EXPLICIT_GLOBAL=1
    add_target "$CODEX_ROOT/skills/context-guardian"
  fi
  if [ "$OPT_CURSOR" -eq 1 ]; then
    EXPLICIT_GLOBAL=1
    add_target "$CURSOR_ROOT/skills/context-guardian"
  fi
  if [ "$OPT_WINDSURF" -eq 1 ]; then
    EXPLICIT_GLOBAL=1
    add_target "$WINDSURF_ROOT/skills/context-guardian"
  fi
fi

PROJECT_BASE=""
PROJECT_SKILL_TARGET=""
if [ "$OPT_PROJECT" -eq 1 ]; then
  if [ -n "$OPT_PROJECT_DIR" ]; then
    PROJECT_BASE="${OPT_PROJECT_DIR%/}"
  else
    PROJECT_BASE="$(pwd)"
  fi
  PROJECT_SKILL_TARGET="$PROJECT_BASE/.agents/skills/context-guardian"
  add_target "$PROJECT_SKILL_TARGET"
fi

# Default behavior when no explicit targets were passed: auto-detect ~/.claude and ~/.gemini
if [ "$EXPLICIT_GLOBAL" -eq 0 ] && [ "$OPT_PROJECT" -eq 0 ]; then
  if [ -d "$CLAUDE_ROOT" ]; then
    add_target "$CLAUDE_ROOT/skills/context-guardian"
  fi
  if [ -d "$GEMINI_ROOT" ]; then
    add_target "$GEMINI_ROOT/config/skills/context-guardian"
  fi
  if [ "${#TARGETS[@]}" -eq 0 ]; then
    add_target "$CLAUDE_ROOT/skills/context-guardian"
    add_target "$GEMINI_ROOT/config/skills/context-guardian"
  fi
fi

copy_rule_template() {
  local src_file="$1"
  local dest_file="$2"
  local skill_dir_val="$3"
  if [ "$OPT_DRY_RUN" -eq 1 ]; then
    echo "[dry-run] Write rule: $dest_file"
    return
  fi
  if [ ! -f "$src_file" ]; then
    echo "Warning: rule template not found: $src_file" >&2
    return
  fi
  mkdir -p "$(dirname "$dest_file")"
  sed "s|<skill_dir>|$skill_dir_val|g" "$src_file" > "$dest_file"
  echo "Installed rule: $dest_file"
}

for target in "${TARGETS[@]}"; do
  if [ -d "$target/.git" ]; then
    if [ "$OPT_DRY_RUN" -eq 1 ]; then
      echo "[dry-run] Update: $target"
    else
      echo "Updating context-guardian in $target ..."
      git -C "$target" pull --ff-only
    fi
  elif [ -e "$target" ]; then
    echo "Warning: skipping $target (exists but is not a git repository)." >&2
    continue
  else
    if [ "$OPT_DRY_RUN" -eq 1 ]; then
      echo "[dry-run] Install: $target"
    else
      mkdir -p "$(dirname "$target")"
      echo "Installing context-guardian to $target ..."
      git clone --depth 1 "$REPO_URL" "$target"
    fi
  fi
done

# Project-scoped rule files & clean .ai/ init
if [ "$OPT_PROJECT" -eq 1 ]; then
  if [ "$OPT_CURSOR" -eq 1 ] || [ "$OPT_ALL_AGENTS" -eq 1 ]; then
    copy_rule_template \
      "$PROJECT_SKILL_TARGET/extras/cursor-rule.mdc" \
      "$PROJECT_BASE/.cursor/rules/context-guardian.mdc" \
      ".agents/skills/context-guardian"
  fi
  if [ "$OPT_WINDSURF" -eq 1 ] || [ "$OPT_ALL_AGENTS" -eq 1 ]; then
    copy_rule_template \
      "$PROJECT_SKILL_TARGET/extras/windsurf-rule.md" \
      "$PROJECT_BASE/.windsurf/rules/context-guardian.md" \
      ".agents/skills/context-guardian"
  fi
  DOCTOR_SCRIPT="$PROJECT_SKILL_TARGET/scripts/cg_doctor.py"
  if [ "$OPT_DRY_RUN" -eq 1 ]; then
    echo "[dry-run] Initialize .ai/ via cg_doctor.py --path \"$PROJECT_BASE\" --init"
  elif [ -f "$DOCTOR_SCRIPT" ]; then
    if command -v python3 >/dev/null 2>&1; then
      python3 -B "$DOCTOR_SCRIPT" --path "$PROJECT_BASE" --init >/dev/null || true
    elif command -v python >/dev/null 2>&1; then
      python -B "$DOCTOR_SCRIPT" --path "$PROJECT_BASE" --init >/dev/null || true
    fi
  fi
fi

echo ""
if [ "$OPT_DRY_RUN" -eq 1 ]; then
  echo "Dry run complete (no files were modified)."
else
  echo "context-guardian is ready!"
fi
echo "Targets:"
for target in "${TARGETS[@]}"; do
  echo "  - $target"
done
if [ "$OPT_CURSOR" -eq 1 ] && [ "$OPT_PROJECT" -eq 0 ]; then
  echo "Tip (Cursor): copy extras/cursor-rule.mdc to <project>/.cursor/rules/context-guardian.mdc (or re-run with --project --cursor)."
fi
if [ "$OPT_WINDSURF" -eq 1 ] && [ "$OPT_PROJECT" -eq 0 ]; then
  echo "Tip (Windsurf): copy extras/windsurf-rule.md to <project>/.windsurf/rules/context-guardian.md (or re-run with --project --windsurf)."
fi
if [ "$OPT_CODEX" -eq 1 ] || [ "$OPT_ALL_AGENTS" -eq 1 ]; then
  echo "Tip (Codex / AGENTS.md): optional snippet available at extras/agents-snippet.md."
fi
echo ""
echo "Quick commands:"
echo "  /context-guardian   Activate the full protocol"
echo "  cg init             Create .ai/ and exclude it via .git/info/exclude"
echo "  cg status           Check stale STATE/HANDOFF refs and token savings"
echo "  cg map              Map repo + symbols with zero token bloat"
echo "  cg diff             Map only modified/untracked git files + symbols"
echo "  cg handoff          Generate .ai/HANDOFF.md for a clean chat switch"
echo "  cg resume           Continue immediately from .ai/HANDOFF.md"
