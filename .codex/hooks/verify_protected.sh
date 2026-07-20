#!/usr/bin/env bash
# Stop/SubagentStop backstop: protected files must match recorded checksums.
# Catches any mutation of corpus/ or scripts/check_contract.py regardless of
# how it happened (file tools, bash, scripts). Blocks finishing until restored.
set -u

ROOT="${CLAUDE_PROJECT_DIR:-$(pwd)}"
STDIN="$(cat 2>/dev/null || true)"
cd "$ROOT" 2>/dev/null || exit 0

MANIFEST=".claude/checksums/protected.sha256"
[ -f "$MANIFEST" ] || exit 0

if command -v shasum >/dev/null 2>&1; then SHA="shasum -a 256"; else SHA="sha256sum"; fi

CURRENT="$( { find corpus -type f 2>/dev/null | LC_ALL=C sort; [ -f scripts/check_contract.py ] && echo scripts/check_contract.py; } | xargs $SHA 2>/dev/null )"
RECORDED="$(cat "$MANIFEST")"

if [ "$CURRENT" = "$RECORDED" ]; then
  exit 0
fi

CHANGED="$(diff <(printf '%s\n' "$RECORDED") <(printf '%s\n' "$CURRENT") | sed -n 's/^[<>] [a-f0-9]*  //p' | sort -u | tr '\n' ' ')"

# Avoid an unbreakable loop if restoration itself is impossible; CI still catches it.
if printf '%s' "$STDIN" | grep -q '"stop_hook_active":[[:space:]]*true'; then
  echo "WARNING: protected files still differ from recorded checksums: $CHANGED" >&2
  exit 0
fi

printf '{"decision":"block","reason":"Protected assignment files were modified: %s. Restore them before finishing: git restore -- corpus/ scripts/check_contract.py (or git checkout main -- <path>). The supplied corpus and contract checker must never change; test fixtures belong in tests/fixtures/."}\n' "$CHANGED"
exit 0
