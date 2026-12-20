#!/usr/bin/env bash
set -euo pipefail

# Triple A Studio v4.0 — Unlimited Free Video Assets Installer
# Supports Claude Code, Antigravity/Gemini, Cursor, Codex, Windsurf, Cline,
# Roo Code, OpenCode, GitHub Copilot, OpenClaw, or a custom directory.

REPO_URL="${UVA_REPO_URL:-https://github.com/thatsokdude/unlimited-video-asset.git}"
SKILL_NAME="unlimited-video-asset"
AGENT=""
CUSTOM_DIR=""
RUN_DOCTOR=1
UNINSTALL=0
PRINT_MCP=0

usage() {
  cat <<EOF
Triple A Studio — Unlimited Free Video Assets Installer (v4.0)

Usage:
  ./install.sh [options]

Options:
  --agent <name>      Target AI agent:
                      claude | antigravity | cursor | codex | windsurf |
                      cline | roo | opencode | copilot | openclaw | all
                      (default: auto-detect installed agents)
  --dir <path>        Install into a custom directory
  --uninstall         Remove installed skill directory (safe check enforced)
  --print-mcp-config  Print ready-to-paste MCP server JSON config and exit
  --no-doctor         Skip running scripts/doctor.py after installation
  -h, --help          Show this help message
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
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    --print-mcp-config)
      PRINT_MCP=1
      shift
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

safe_target_check() {
  local raw="$1"
  if [[ -z "$raw" ]]; then
    echo "Error: target path cannot be empty." >&2
    exit 1
  fi
  local abs
  if [[ -d "$raw" ]]; then
    abs="$(cd "$raw" && pwd)"
  else
    local parent
    parent="$(dirname "$raw")"
    mkdir -p "$parent"
    abs="$(cd "$parent" && pwd)/$(basename "$raw")"
  fi

  case "$abs" in
    "/"|"$HOME"|"/tmp"|"/usr"|"/etc"|"/var"|"/opt"|"/bin"|"/sbin"|".")
      echo "Error: refusing unsafe target directory: $abs" >&2
      exit 1
      ;;
  esac

  if [[ -d "$abs" && ! -f "$abs/SKILL.md" && -n "$(ls -A "$abs" 2>/dev/null || true)" ]]; then
    echo "Error: refusing to modify existing non-skill directory (no SKILL.md found): $abs" >&2
    exit 1
  fi
  echo "$abs"
}

resolve_targets() {
  TARGETS=()
  if [[ -n "$CUSTOM_DIR" ]]; then
    TARGETS+=("$CUSTOM_DIR")
    return
  fi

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
    windsurf)
      TARGETS+=("$HOME/.codeium/windsurf/skills/$SKILL_NAME")
      ;;
    cline)
      TARGETS+=("$HOME/.cline/skills/$SKILL_NAME")
      ;;
    roo)
      TARGETS+=("$HOME/.roo/skills/$SKILL_NAME")
      ;;
    opencode)
      TARGETS+=("$HOME/.config/opencode/skills/$SKILL_NAME")
      ;;
    copilot)
      TARGETS+=("$HOME/.copilot/skills/$SKILL_NAME")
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
        "$HOME/.codeium/windsurf/skills/$SKILL_NAME"
        "$HOME/.cline/skills/$SKILL_NAME"
        "$HOME/.roo/skills/$SKILL_NAME"
        "$HOME/.config/opencode/skills/$SKILL_NAME"
        "$HOME/.copilot/skills/$SKILL_NAME"
        "$HOME/.openclaw/skills/$SKILL_NAME"
      )
      ;;
    "")
      [[ -d "$HOME/.claude" ]] && TARGETS+=("$HOME/.claude/skills/$SKILL_NAME")
      [[ -d "$HOME/.gemini" ]] && TARGETS+=("$HOME/.gemini/antigravity/skills/$SKILL_NAME")
      [[ -d "$HOME/.cursor" ]] && TARGETS+=("$HOME/.cursor/skills/$SKILL_NAME")
      [[ -d "$HOME/.codex" ]] && TARGETS+=("$HOME/.codex/skills/$SKILL_NAME")
      [[ -d "$HOME/.codeium/windsurf" ]] && TARGETS+=("$HOME/.codeium/windsurf/skills/$SKILL_NAME")
      [[ -d "$HOME/.cline" ]] && TARGETS+=("$HOME/.cline/skills/$SKILL_NAME")
      [[ -d "$HOME/.roo" ]] && TARGETS+=("$HOME/.roo/skills/$SKILL_NAME")
      [[ -d "$HOME/.config/opencode" ]] && TARGETS+=("$HOME/.config/opencode/skills/$SKILL_NAME")
      [[ -d "$HOME/.copilot" ]] && TARGETS+=("$HOME/.copilot/skills/$SKILL_NAME")
      [[ -d "$HOME/.openclaw" ]] && TARGETS+=("$HOME/.openclaw/skills/$SKILL_NAME")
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
}

print_mcp_config() {
  local base_dir="${1:-}"
  if [[ -z "$base_dir" ]]; then
    if [[ -n "$SCRIPT_DIR" ]]; then
      base_dir="$SCRIPT_DIR"
    else
      base_dir="$HOME/.claude/skills/$SKILL_NAME"
    fi
  fi
  cat <<EOF
{
  "mcpServers": {
    "unlimited-video-asset": {
      "command": "python3",
      "args": ["${base_dir}/scripts/mcp_server.py"]
    }
  }
}
EOF
}

if [[ "$PRINT_MCP" -eq 1 ]]; then
  if [[ -n "$CUSTOM_DIR" ]]; then
    print_mcp_config "$CUSTOM_DIR"
  else
    print_mcp_config
  fi
  exit 0
fi

resolve_targets

if [[ "$UNINSTALL" -eq 1 ]]; then
  echo "==> Uninstalling Unlimited Video Asset..."
  for raw in "${TARGETS[@]}"; do
    if [[ -d "$raw" ]]; then
      abs="$(safe_target_check "$raw")"
      rm -rf "$abs"
      echo "✓ Removed $abs"
    else
      echo "- Not installed at $raw"
    fi
  done
  exit 0
fi

install_to() {
  local target
  target="$(safe_target_check "$1")"
  mkdir -p "$(dirname "$target")"

  if [[ -n "$SCRIPT_DIR" ]]; then
    if [[ "$(cd "$SCRIPT_DIR" && pwd)" == "$target" ]]; then
      echo "✓ Already installed in $target"
      return
    fi
    rm -rf "$target"
    mkdir -p "$target"
    cp -R \
      "$SCRIPT_DIR/SKILL.md" \
      "$SCRIPT_DIR/README.md" \
      "$SCRIPT_DIR/AGENTS.md" \
      "$SCRIPT_DIR/LICENSE" \
      "$SCRIPT_DIR/pyproject.toml" \
      "$SCRIPT_DIR/.claude-plugin" \
      "$SCRIPT_DIR/studio" \
      "$SCRIPT_DIR/assets" \
      "$SCRIPT_DIR/scripts" \
      "$SCRIPT_DIR/references" \
      "$target/"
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
echo "Done! Your AI agent will now automatically fetch free B-roll, photos, SFX, music, icons & social clips whenever you ask."
echo "Tip: Run './install.sh --print-mcp-config' to connect the 14-tool MCP server too."
