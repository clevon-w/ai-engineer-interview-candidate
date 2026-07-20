# Claude Code harness

Project-specific harness that coordinates the OrbitMesh assignment with role
separation, deterministic protection of supplied files, and gated integration.
Design rationale: `docs/decisions.md` (ADR-001/002) and the plan referenced in
`docs/status.md`.

## Map
- `settings.json` — permissions (deny/ask/allow) + hook registration + session
  orientation.
- `hooks/` — deterministic enforcement:
  - `protect_paths.py` (PreToolUse Edit|Write|NotebookEdit) — blocks writes to
    corpus/, check_contract.py, checksums, .env*.
  - `bash_guard.py` (PreToolUse Bash) — protected-path mutation, secret reads,
    main-branch commit/merge gate, staged-content scan, force-push.
  - `verify_protected.sh` (Stop/SubagentStop) — checksum backstop; blocks
    finishing if protected files drift.
  - `lint_feedback.sh` (PostToolUse Edit|Write) — non-gating ruff feedback.
  - `implementer_guard.py`, `doc_writer_guard.py` — agent-scoped limits.
  - `run_drill.sh` — adversarial self-test of every control (run after any
    hook/permission/CLI change).
- `checksums/protected.sha256` — pristine hashes of corpus/ + check_contract.py.
- `approvals/` — merge-gate tokens `<branch / → -->.approved` holding the
  approved head SHA (gitignored).
- `agents/` — corpus-analyst, implementer, reviewer, logic-auditor, red-team,
  release-verifier, doc-writer.
- `rules/` — path-scoped constraints (00-roles, secrets always on; python,
  corpus, evals, ci scoped).
- `skills/` — procedures loaded on demand (corpus-map, jsonl-contract,
  packet-authoring, implement-packet, review-packet, redteam-guardrails,
  eval-methodology, release-gate).

## Golden rules
1. Re-run `bash .claude/hooks/run_drill.sh` after any change under `hooks/` or
   `settings.json`; all checks must pass before the change is used.
2. `main` moves only via a reviewed, token-gated `--no-ff` merge.
3. The coordinator writes an approval token only after an APPROVE verdict is
   recorded in `docs/reviews/`.
4. Protected files are never edited; if one looks wrong, report it.

## Maintenance
Permission-pattern spelling and some hook-event names vary across CLI
versions. `run_drill.sh` exercises the hook *scripts* directly, so it stays
valid across versions; after a CLI upgrade, also spot-check live wiring
(attempt a corpus edit and `cat .env` in a session) since settings.json syntax
is what changes.
