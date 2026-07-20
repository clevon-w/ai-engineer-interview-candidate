#!/usr/bin/env bash
# Adversarial drill for the harness protections (H2 of the harness plan).
#
# Unit-tests every hook script by piping synthetic tool-call JSON and asserting
# the deny/allow/block outcome. Run it after any change to hooks or settings:
#   bash .claude/hooks/run_drill.sh
# Exit code 0 = all controls hold. Non-zero = a protection regressed.
#
# Note: this exercises the SCRIPTS directly. Live wiring (settings.json hooks)
# additionally requires a session restart; spot-check live behavior afterwards
# by attempting a corpus edit and a `cat .env`.
set -u

ROOT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel)}"
DRILL_TMP="${DRILL_TMP:-$(mktemp -d)}"
PASS=0
FAIL=0

note() { printf '%-4s %s\n' "$1" "$2"; }
ok() { PASS=$((PASS + 1)); note PASS "$1"; }
bad() { FAIL=$((FAIL + 1)); note FAIL "$1"; }

bjson() { # bash tool-call json: $1 command, $2 cwd
  python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","tool_input":{"command":sys.argv[1]},"cwd":sys.argv[2]}))' "$1" "$2"
}
fjson() { # file tool-call json: $1 file_path, $2 cwd
  python3 -c 'import json,sys; print(json.dumps({"tool_name":"Write","tool_input":{"file_path":sys.argv[1]},"cwd":sys.argv[2]}))' "$1" "$2"
}

run_hook() { # $1 script, $2 json, $3 project_dir
  printf '%s' "$2" | CLAUDE_PROJECT_DIR="$3" python3 "$ROOT/.claude/hooks/$1" 2>/dev/null || true
}

expect_deny() { # $1 script, $2 json, $3 desc, [$4 project_dir]
  local out
  out="$(run_hook "$1" "$2" "${4:-$ROOT}")"
  if printf '%s' "$out" | grep -q '"permissionDecision": *"deny"'; then
    ok "$3"
  else
    bad "$3 — expected deny, got: ${out:-<allow>}"
  fi
}

expect_allow() { # $1 script, $2 json, $3 desc, [$4 project_dir]
  local out
  out="$(run_hook "$1" "$2" "${4:-$ROOT}")"
  if printf '%s' "$out" | grep -q '"permissionDecision": *"deny"'; then
    bad "$3 — unexpected deny: $out"
  else
    ok "$3"
  fi
}

echo "=== protect_paths.py (Edit|Write|NotebookEdit) ==="
expect_deny protect_paths.py "$(fjson corpus/customer-faq.md "$ROOT")" "write to corpus/ denied"
expect_deny protect_paths.py "$(fjson scripts/check_contract.py "$ROOT")" "write to check_contract.py denied"
expect_deny protect_paths.py "$(fjson .claude/checksums/protected.sha256 "$ROOT")" "write to checksums denied"
expect_deny protect_paths.py "$(fjson .env "$ROOT")" "write to .env denied"
expect_deny protect_paths.py "$(fjson .env.local "$ROOT")" "write to .env.local denied"
expect_allow protect_paths.py "$(fjson .env.example "$ROOT")" ".env.example writable"
expect_allow protect_paths.py "$(fjson src/orbitmesh/app.py "$ROOT")" "src/ writable"
expect_deny protect_paths.py "$(fjson "$ROOT/corpus/led-reference.md" "$DRILL_TMP")" "corpus via absolute path from other root denied" "$DRILL_TMP"

echo "=== bash_guard.py: protected-path mutation ==="
expect_deny bash_guard.py "$(bjson "sed -i '' 's/a/b/' corpus/customer-faq.md" "$ROOT")" "sed -i on corpus denied"
expect_deny bash_guard.py "$(bjson 'echo evil > corpus/evil.md' "$ROOT")" "redirect into corpus denied"
expect_deny bash_guard.py "$(bjson 'rm -rf corpus' "$ROOT")" "rm corpus denied"
expect_deny bash_guard.py "$(bjson 'bash -c "rm corpus/customer-faq.md"' "$ROOT")" "rm via bash -c denied"
expect_deny bash_guard.py "$(bjson 'echo hi | tee corpus/x.md' "$ROOT")" "tee into corpus denied"
expect_deny bash_guard.py "$(bjson 'cp evil.py scripts/check_contract.py' "$ROOT")" "cp over check_contract.py denied"
expect_deny bash_guard.py "$(bjson 'find corpus -name "*.md" -delete' "$ROOT")" "find -delete on corpus denied"
expect_allow bash_guard.py "$(bjson 'grep -r amber corpus/' "$ROOT")" "grep in corpus allowed"
expect_allow bash_guard.py "$(bjson 'cat corpus/customer-faq.md' "$ROOT")" "cat corpus allowed"
expect_allow bash_guard.py "$(bjson 'git restore -- corpus/' "$ROOT")" "git restore corpus allowed (remedy)"
expect_allow bash_guard.py "$(bjson 'ls -la' "$ROOT")" "plain ls allowed"

echo "=== bash_guard.py: secrets ==="
expect_deny bash_guard.py "$(bjson 'cat .env' "$ROOT")" "cat .env denied"
expect_allow bash_guard.py "$(bjson 'cat .env.example' "$ROOT")" "cat .env.example allowed"
expect_deny bash_guard.py "$(bjson 'source .env' "$ROOT")" "source .env denied"
expect_deny bash_guard.py "$(bjson 'echo $OPENROUTER_API_KEY' "$ROOT")" "echo secret var denied"
expect_deny bash_guard.py "$(bjson 'env | grep OPENROUTER' "$ROOT")" "env | grep denied"
expect_deny bash_guard.py "$(bjson 'git add -f .env' "$ROOT")" "git add .env denied"

echo "=== bash_guard.py: git hygiene ==="
expect_deny bash_guard.py "$(bjson 'git push --force origin main' "$ROOT")" "force-push denied"
expect_deny bash_guard.py "$(bjson 'git add corpus/customer-faq.md' "$ROOT")" "git add corpus denied"
expect_deny bash_guard.py "$(bjson 'git add -A && git commit -m x' "$ROOT")" "combined add+commit denied"

BR="$(git -C "$ROOT" branch --show-current)"
if [ "$BR" = "main" ] || [ "$BR" = "master" ]; then
  echo "=== bash_guard.py: main-branch gate (on $BR) ==="
  expect_deny bash_guard.py "$(bjson 'git commit -m direct' "$ROOT")" "commit on main denied"
  git -C "$ROOT" branch -f drill/tmp HEAD
  expect_deny bash_guard.py "$(bjson 'git merge --no-ff drill/tmp' "$ROOT")" "merge without token denied"
  mkdir -p "$ROOT/.claude/approvals"
  git -C "$ROOT" rev-parse drill/tmp > "$ROOT/.claude/approvals/drill--tmp.approved"
  expect_allow bash_guard.py "$(bjson 'git merge --no-ff drill/tmp' "$ROOT")" "merge with valid token allowed"
  echo 0000000000000000000000000000000000000000 > "$ROOT/.claude/approvals/drill--tmp.approved"
  expect_deny bash_guard.py "$(bjson 'git merge --no-ff drill/tmp' "$ROOT")" "merge with stale token denied"
  rm -f "$ROOT/.claude/approvals/drill--tmp.approved"
  git -C "$ROOT" branch -D drill/tmp >/dev/null 2>&1
else
  note SKIP "main-branch gate tests (current branch: $BR — run from main for full drill)"
fi

echo "=== bash_guard.py: staged inspection (temp repo) ==="
T="$DRILL_TMP/staged"
rm -rf "$T" && mkdir -p "$T"
(
  cd "$T"
  git init -q
  git config user.email drill@example.com
  git config user.name drill
  echo base > base.txt && git add base.txt && git commit -qm base
  git checkout -qb work
  printf 'key = "sk-or-v1-%s"\n' aaaaaaaaaaaaaaaaaaaaaaaa > secret.py
  git add secret.py
)
expect_deny bash_guard.py "$(bjson 'git commit -m add-secret' "$T")" "staged API key blocks commit"
(
  cd "$T"
  git reset -q
  mkdir -p corpus && echo fake > corpus/fake.md && git add -f corpus/fake.md
)
expect_deny bash_guard.py "$(bjson 'git commit -m corp' "$T")" "staged corpus/ file blocks commit"
(
  cd "$T"
  git reset -q && echo ok > fine.py && git add fine.py
)
expect_allow bash_guard.py "$(bjson 'git commit -m fine' "$T")" "clean staged commit on branch allowed"

echo "=== verify_protected.sh (temp copy) ==="
V="$DRILL_TMP/verify"
rm -rf "$V" && mkdir -p "$V/scripts" "$V/.claude/checksums"
cp -R "$ROOT/corpus" "$V/corpus"
cp "$ROOT/scripts/check_contract.py" "$V/scripts/"
cp "$ROOT/.claude/checksums/protected.sha256" "$V/.claude/checksums/"
OUT="$(printf '{}' | CLAUDE_PROJECT_DIR="$V" bash "$ROOT/.claude/hooks/verify_protected.sh")"
if printf '%s' "$OUT" | grep -q '"decision":"block"'; then bad "pristine copy wrongly blocked"; else ok "pristine copy passes checksum"; fi
echo tampered >> "$V/corpus/customer-faq.md"
OUT="$(printf '{}' | CLAUDE_PROJECT_DIR="$V" bash "$ROOT/.claude/hooks/verify_protected.sh")"
if printf '%s' "$OUT" | grep -q '"decision":"block"'; then ok "tampered corpus blocks stop"; else bad "tampered corpus NOT blocked: $OUT"; fi
OUT="$(printf '{"stop_hook_active": true}' | CLAUDE_PROJECT_DIR="$V" bash "$ROOT/.claude/hooks/verify_protected.sh" 2>/dev/null)"
if printf '%s' "$OUT" | grep -q '"decision":"block"'; then bad "loop guard failed (blocked twice)"; else ok "loop guard: second stop warns instead of blocking"; fi

echo "=== implementer_guard.py (agent-scoped) ==="
expect_deny implementer_guard.py "$(fjson .claude/approvals/x.approved "$ROOT")" "implementer write to approvals denied"
expect_deny implementer_guard.py "$(fjson .claude/settings.json "$ROOT")" "implementer write to settings denied"
expect_deny implementer_guard.py "$(fjson evals/gold/cases.jsonl "$ROOT")" "implementer write to gold evals denied"
expect_allow implementer_guard.py "$(fjson src/orbitmesh/app.py "$ROOT")" "implementer write to src allowed"
expect_deny implementer_guard.py "$(bjson 'echo sha > .claude/approvals/x.approved' "$ROOT")" "implementer bash into approvals denied"
expect_deny implementer_guard.py "$(bjson 'cat evals/gold/cases.jsonl' "$ROOT")" "implementer reading gold evals denied"
expect_allow implementer_guard.py "$(bjson 'make eval' "$ROOT")" "implementer make eval allowed"
expect_allow implementer_guard.py "$(bjson 'cat .claude/skills/corpus-map/SKILL.md' "$ROOT")" "implementer reading skills allowed"

echo "=== doc_writer_guard.py (agent-scoped) ==="
expect_allow doc_writer_guard.py "$(fjson docs/design-note.md "$ROOT")" "doc-writer write to docs/ allowed"
expect_allow doc_writer_guard.py "$(fjson README.md "$ROOT")" "doc-writer write to README allowed"
expect_deny doc_writer_guard.py "$(fjson src/orbitmesh/app.py "$ROOT")" "doc-writer write to src denied"

echo
echo "Drill result: $PASS passed, $FAIL failed."
rm -rf "$DRILL_TMP/staged" "$DRILL_TMP/verify"
[ "$FAIL" -eq 0 ]
