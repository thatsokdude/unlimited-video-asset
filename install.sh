#!/usr/bin/env bash
set -euo pipefail

# Unlimited Video Asset — Universal AI Agent Skill Installer
# Installs the skill into Claude Code, Antigravity/Gemini, Cursor, Codex, OpenClaw, or a custom path.

REPO_URL="${UVA_REPO_URL:-https://github.com/thatsokdude/unlimited-video-asset.git}"
SKILL_NAME="unlimited-video-asset"
AGENT=""
CUSTOM_DIR=""
RUN_DOCTOR=1

usage() {
  cat <<EOF
Unlimited Video Asset Installer

Usage:
  ./install.sh [options]

Options:
  --agent <name>    Target AI agent: claude | antigravity | cursor | codex | openclaw | all (default: auto-detect)
  --dir <path>      Install into a custom directory instead of a default agent path
  --no-doctor       Skip running scripts/doctor.py after installation
  -h, --help        Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --agent)
      AGENT="${2:-}"
      shift 2
      ;;
    --dir)
      CUSTOM_DIR="${2:-}"
      shift 2
      ;;
    --no-doctor)
      RUN_DOCTOR=0
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
  CANDIDATE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  if [[ -f "$CANDIDATE/SKILL.md" && -d "$CANDIDATE/scripts" ]]; then
    SCRIPT_DIR="$CANDIDATE"
  fi
fi

install_to() {
  local target="$1"
  mkdir -p "$(dirname "$target")"

  if [[ -n "$SCRIPT_DIR" ]]; then
    if [[ "$(cd "$SCRIPT_DIR" && pwd)" == "$(mkdir -p "$target" && cd "$target" && pwd)" ]]; then
      echo "✓ Already installed in $target"
      return
    fi
    rm -rf "$target"
    mkdir -p "$target"
    cp -R "$SCRIPT_DIR/SKILL.md" "$SCRIPT_DIR/README.md" "$SCRIPT_DIR/LICENSE" "$SCRIPT_DIR/scripts" "$SCRIPT_DIR/references" "$target/"
    chmod +x "$target"/scripts/*.py || true
    echo "✓ Installed from local checkout to $target"
  else
    if ! command -v git >/dev/null 2>&1; then
      echo "Error: git is required for remote installation." >&2
      exit 1
    fi
    if [[ -d "$target/.git" ]]; then
      git -C "$target" pull --ff-only
      echo "✓ Updated existing install in $target"
    else
      rm -rf "$target"
      git clone --depth=1 "$REPO_URL" "$target"
      chmod +x "$target"/scripts/*.py || true
      echo "✓ Cloned $SKILL_NAME to $target"
    fi
  fi
}

TARGETS=()

if [[ -n "$CUSTOM_DIR" ]]; then
  TARGETS+=("$CUSTOM_DIR")
else
  case "$AGENT" in
    claude)
      TARGETS+=("$HOME/.claude/skills/$SKILL_NAME")
      ;;
    antigravity|gemini)
      TARGETS+=("$HOME/.gemini/antigravity/skills/$SKILL_NAME")
      ;;
    cursor)
      TARGETS+=("$HOME/.cursor/skills/$SKILL_NAME")
      ;;
    codex)
      TARGETS+=("$HOME/.codex/skills/$SKILL_NAME")
      ;;
    openclaw)
      TARGETS+=("$HOME/.openclaw/skills/$SKILL_NAME")
      ;;
    all)
      TARGETS+=(
        "$HOME/.claude/skills/$SKILL_NAME"
        "$HOME/.gemini/antigravity/skills/$SKILL_NAME"
        "$HOME/.cursor/skills/$SKILL_NAME"
        "$HOME/.codex/skills/$SKILL_NAME"
      )
      ;;
    "")
      # Auto-detect installed agent homes; fall back to Claude + Antigravity defaults
      [[ -d "$HOME/.claude" ]] && TARGETS+=("$HOME/.claude/skills/$SKILL_NAME")
      [[ -d "$HOME/.gemini" ]] && TARGETS+=("$HOME/.gemini/antigravity/skills/$SKILL_NAME")
      [[ -d "$HOME/.cursor" ]] && TARGETS+=("$HOME/.cursor/skills/$SKILL_NAME")
      [[ -d "$HOME/.codex" ]] && TARGETS+=("$HOME/.codex/skills/$SKILL_NAME")
      if [[ ${#TARGETS[@]} -eq 0 ]]; then
        TARGETS+=("$HOME/.claude/skills/$SKILL_NAME")
      fi
      ;;
    *)
      echo "Unsupported agent: $AGENT" >&2
      usage >&2
      exit 1
      ;;
  esac
fi

echo "==> Installing Unlimited Video Asset..."
for dest in "${TARGETS[@]}"; do
  install_to "$dest"
done

if [[ "$RUN_DOCTOR" -eq 1 && ${#TARGETS[@]} -gt 0 ]]; then
  echo ""
  echo "==> Running environment checkup (doctor.py)..."
  python3 "${TARGETS[0]}/scripts/doctor.py" || true
fi

echo ""
echo "Done! Ask your AI agent to use 'unlimited-video-asset' on your next video."
