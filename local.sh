#!/usr/bin/env bash
# Install only on explicit setup. MCP reserves stdout for JSON-RPC.
set -euo pipefail
cd "$(dirname "$0")"
root=$PWD
python="$root/.venv-local/bin/python"
entry="$root/scripts/local.py"
if [ "${1:-}" = setup ]; then
  client=${2:-none}
  case "$client" in
    codex|claude|both|none) ;;
    *) echo "Usage: ./local.sh setup [codex|claude|both]" >&2; exit 2 ;;
  esac
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else "Use Python 3.10 or newer")'
  python3 -m venv "$root/.venv-local"
  "$python" -m pip install -r requirements-local.txt
  if [ "$client" = codex ] || [ "$client" = both ]; then
    codex mcp add mobile-qa -- "$python" "$entry" mcp
  fi
  if [ "$client" = claude ] || [ "$client" = both ]; then
    claude mcp add --transport stdio --scope user mobile-qa -- "$python" "$entry" mcp
  fi
  exec "$python" "$entry" doctor
fi
if [ ! -x "$python" ]; then
  echo "Run ./local.sh setup [codex|claude|both] first." >&2
  exit 1
fi
exec "$python" "$entry" "$@"
