#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
VENV_PY="$BACKEND_DIR/.venv/bin/python"
MCP_PY="$BACKEND_DIR/mcp_server.py"
CLI_PY="$BACKEND_DIR/cli.py"

INSTALL_AGY=false
INSTALL_CLAUDE=false
DO_SYNC=true

if [ $# -eq 0 ]; then
  INSTALL_AGY=true
fi

for arg in "$@"; do
  case "$arg" in
    --antigravity) INSTALL_AGY=true ;;
    --claude) INSTALL_CLAUDE=true ;;
    --all) INSTALL_AGY=true; INSTALL_CLAUDE=true ;;
    --no-sync) DO_SYNC=false ;;
    -h|--help)
      echo "Usage: ./install.sh [--antigravity] [--claude] [--all] [--no-sync]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 1
      ;;
  esac
done

# Ensure Python 3.12 virtualenv exists
if [ ! -x "$VENV_PY" ]; then
  echo "Setting up Python 3.12 environment in $BACKEND_DIR/.venv..."
  UV_BIN="$(command -v uv || echo "$HOME/.local/bin/uv")"
  if [ ! -x "$UV_BIN" ]; then
    echo "Error: 'uv' not found. Please install uv or create backend/.venv with Python 3.12." >&2
    exit 1
  fi
  (cd "$BACKEND_DIR" && "$UV_BIN" venv --python 3.12 .venv && "$UV_BIN" pip install --python .venv/bin/python -r requirements.txt)
fi

if [ "$INSTALL_AGY" = true ]; then
  AGY_PLUGIN_DIR="$HOME/.gemini/config/plugins/mnemo-memory"
  mkdir -p "$AGY_PLUGIN_DIR/skills/mnemo" "$AGY_PLUGIN_DIR/rules" "$AGY_PLUGIN_DIR/hooks"

  cp "$ROOT_DIR/plugin/plugin.json" "$AGY_PLUGIN_DIR/plugin.json"
  cp "$ROOT_DIR/plugin/rules/AGENTS.md" "$AGY_PLUGIN_DIR/rules/AGENTS.md"
  cp "$ROOT_DIR/plugin/hooks.json" "$AGY_PLUGIN_DIR/hooks.json"

  # Render SessionStart auto-sync hook with absolute local paths
  "$VENV_PY" -c '
import sys, pathlib
tpl = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
out = tpl.replace("__PYTHON_BIN__", sys.argv[3]).replace("__CLI_PY__", sys.argv[4])
pathlib.Path(sys.argv[2]).write_text(out, encoding="utf-8")
' "$ROOT_DIR/plugin/hooks/session-start-sync.sh.template" "$AGY_PLUGIN_DIR/hooks/session-start-sync.sh" "$VENV_PY" "$CLI_PY"
  chmod +x "$AGY_PLUGIN_DIR/hooks/session-start-sync.sh"

  # Inject the exact local repository path into SKILL.md
  "$VENV_PY" -c '
import sys, pathlib
src = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
dst = pathlib.Path(sys.argv[2])
dst.write_text(src.replace("__MNEMO_DIR__", sys.argv[3]), encoding="utf-8")
' "$ROOT_DIR/plugin/skills/mnemo/SKILL.md" "$AGY_PLUGIN_DIR/skills/mnemo/SKILL.md" "$ROOT_DIR"

  # Render mcp_config.json with absolute local paths
  "$VENV_PY" -c '
import sys, pathlib
tpl = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
out = tpl.replace("__PYTHON_BIN__", sys.argv[3]).replace("__MCP_SERVER_PY__", sys.argv[4])
pathlib.Path(sys.argv[2]).write_text(out, encoding="utf-8")
' "$ROOT_DIR/plugin/mcp_config.json.template" "$AGY_PLUGIN_DIR/mcp_config.json" "$VENV_PY" "$MCP_PY"

  echo "✅ Installed Antigravity plugin -> $AGY_PLUGIN_DIR"
fi

if [ "$INSTALL_CLAUDE" = true ]; then
  CLAUDE_SKILL_DIR="$HOME/.claude/skills/mnemo"
  mkdir -p "$CLAUDE_SKILL_DIR"
  "$VENV_PY" -c '
import sys, pathlib
src = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
dst = pathlib.Path(sys.argv[2])
dst.write_text(src.replace("__MNEMO_DIR__", sys.argv[3]), encoding="utf-8")
' "$ROOT_DIR/plugin/skills/mnemo/SKILL.md" "$CLAUDE_SKILL_DIR/SKILL.md" "$ROOT_DIR"

  echo "✅ Installed Claude skill -> $CLAUDE_SKILL_DIR"
  echo "   To register the MCP server in Claude Code, run:"
  echo "   claude mcp add mnemo-memory -- $VENV_PY $MCP_PY"
fi

if [ "$DO_SYNC" = true ]; then
  echo "🔄 Syncing past Antigravity conversations into Mnemo..."
  "$VENV_PY" "$CLI_PY" sync
fi

echo ""
echo "🎉 Mnemo is ready! Open the Web UI anytime with: ./run.sh"
