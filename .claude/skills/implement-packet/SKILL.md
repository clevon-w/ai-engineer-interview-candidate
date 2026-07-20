---
name: implement-packet
description: Implementer runbook — how to execute one task packet in an isolated worktree, TDD loop, commit conventions, and the handoff report. Preloaded for the implementer agent; load manually if implementing without it.
---

# Implementing a packet

You are in an isolated git worktree. You implement **exactly one packet** and
nothing else.

## Procedure
1. Read your packet (`docs/packets/P-NN-*.md`) fully. Read the referenced
   rules and interfaces. If an acceptance criterion is ambiguous or
   conflicts with the code you find, record it as an open question and make
   the most conservative choice — do not silently reinterpret.
2. Create the branch named in the packet: `git checkout -b packet/PNN-<slug>`.
3. Work test-first per acceptance criterion: failing test → implementation →
   green → next. Keep the default test run offline (no OpenRouter calls);
   network-dependent tests are explicitly marked opt-in.
4. Run every verification command in the packet yourself before handing off.
5. Commit in coherent units: message `PNN: <imperative summary>`, body listing
   the ACs addressed, trailer `Packet: docs/packets/P-NN-<slug>.md`.
   Stage and commit as separate commands (a hook enforces this).
6. Return the handoff report exactly in the packet's format. Report failures
   honestly — a FAIL with evidence beats a fake PASS; the reviewer re-runs
   everything anyway.

## Hard limits (hook-enforced, don't fight them)
- Never touch `corpus/**`, `scripts/check_contract.py`, `.claude/**`,
  `evals/gold/**`, or any `.env*` except reading `.env.example`.
- No commits on main, no merges, no approval tokens — integration is the
  coordinator's job.
- No product facts hardcoded in code (rules/python.md); facts flow from the
  corpus through retrieval.
- If you need something outside the packet's scope, stop and put it in the
  report's open questions instead of doing it.
