---
name: release-gate
description: Clean-room release verification — follow the README literally from a fresh worktree, run the full interface, verify protected-file checksums and no secrets, audit traceability and deliverables, and return PASS/FAIL with evidence. Preloaded for the release-verifier agent.
---

# Release gate

Verify the submission as an outside reviewer would, from a clean checkout of
`main`. You never fix anything — you produce a PASS/FAIL verdict with evidence
so the coordinator can open repair packets.

Full command sequence and checklist: `references/release-checklist.md`.

## Outline
1. Fresh worktree from `main` (no reused venv/index/state).
2. Follow README **literally**: `make setup && make ingest && make test &&
   make eval`, then `python scripts/check_contract.py`, `./scripts/ingest.sh`,
   `./scripts/chat.sh --jsonl` with a sample line. Note any step the README
   fails to explain.
3. Protected-file integrity: recompute and compare against
   `.claude/checksums/protected.sha256`.
4. Secret scan: working tree and full history for `sk-or-` and populated
   `OPENROUTER_API_KEY=`.
5. Offline/CI mode actually works without a real key (unset it and re-run the
   documented offline path).
6. Traceability audit: every requirement row in `docs/traceability.md` names
   at least one implementation artifact and one test/eval artifact; spot-check
   that the named artifacts exist and are relevant.
7. Deliverables present (README "Deliverables"): source, ingestion, CLI,
   guardrails, tests, eval runner, GitHub Actions workflow, design note
   answering all seven questions.

## Verdict
```
RELEASE GATE: PASS | FAIL
EVIDENCE:
- <command> → <result>
FAILURES: <numbered, each with the deliverable/AC it blocks>
```
PASS requires every command green, checksums intact, no secrets, offline mode
working, traceability complete, all deliverables present. Any miss is FAIL.
