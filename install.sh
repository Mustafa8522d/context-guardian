#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/Mustafa8522d/context-guardian.git"
CLAUDE_ROOT="$HOME/.claude"
GEMINI_ROOT="$HOME/.gemini"

if ! command -v git >/dev/null 2>&1; then
  echo "Error: git is required to install context-guardian." >&2
  exit 1
fi

TARGETS=()
if [ -d "$CLAUDE_ROOT" ]; then
  TARGETS+=("$CLAUDE_ROOT/skills/context-guardian")
fi
if [ -d "$GEMINI_ROOT" ]; then
  TARGETS+=("$GEMINI_ROOT/config/skills/context-guardian")
fi

# If neither agent directory exists yet, install to both
if [ "${#TARGETS[@]}" -eq 0 ]; then
  TARGETS=(
    "$CLAUDE_ROOT/skills/context-guardian"
    "$GEMINI_ROOT/config/skills/context-guardian"
  )
fi

for target in "${TARGETS[@]}"; do
  if [ -d "$target/.git" ]; then
    echo "Updating context-guardian in $target ..."
    git -C "$target" pull --ff-only
  elif [ -e "$target" ]; then
    echo "Warning: skipping $target (exists but is not a git repository)." >&2
    continue
  else
    mkdir -p "$(dirname "$target")"
    echo "Installing context-guardian to $target ..."
    git clone --depth 1 "$REPO_URL" "$target"
  fi
done

echo ""
echo "context-guardian is ready!"
echo "Installed/updated targets:"
for target in "${TARGETS[@]}"; do
  echo "  - $target"
done
echo ""
echo "Quick commands:"
echo "  /context-guardian   Activate the full protocol"
echo "  cg init             Create .ai/ and exclude it via .git/info/exclude"
echo "  cg status           Check .ai/ memory health and estimate token savings"
echo "  cg map              Map repo + symbols with zero token bloat"
echo "  cg diff             Map only modified/untracked git files + symbols"
echo "  cg handoff          Generate .ai/HANDOFF.md for a clean chat switch"
echo "  cg resume           Continue immediately from .ai/HANDOFF.md"
