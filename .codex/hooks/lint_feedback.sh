#!/usr/bin/env bash
# PostToolUse on Edit|Write: non-gating ruff feedback for Python files.
# Exit 2 feeds stderr back to the agent; it does not undo the edit.
set -u

IN="$(cat 2>/dev/null || true)"
FILE="$(printf '%s' "$IN" | python3 -c 'import json,sys
try:
    d = json.load(sys.stdin)
    print((d.get("tool_input") or {}).get("file_path") or "")
except Exception:
    pass' 2>/dev/null)"

case "$FILE" in
  *.py) ;;
  *) exit 0 ;;
esac
[ -f "$FILE" ] || exit 0
command -v ruff >/dev/null 2>&1 || exit 0

C_OUT="$(ruff check --no-cache "$FILE" 2>&1)"; C_RC=$?
F_OUT="$(ruff format --check --no-cache "$FILE" 2>&1)"; F_RC=$?
[ "$C_RC" -eq 0 ] && [ "$F_RC" -eq 0 ] && exit 0

{
  echo "ruff findings for $FILE (fix before handoff):"
  [ "$C_RC" -ne 0 ] && printf '%s\n' "$C_OUT"
  [ "$F_RC" -ne 0 ] && printf '%s\n' "$F_OUT"
} >&2
exit 2
