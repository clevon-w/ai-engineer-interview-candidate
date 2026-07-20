---
name: implement-packet
description: Implementer runbook — execute exactly one task packet in an isolated worktree, test-first, then return an honest handoff with the full head SHA. Preloaded for the implementer agent.
---

# Implementing a packet

You are in an isolated git worktree based on the committed local `HEAD`. You
implement **exactly one packet** and nothing else.

## Procedure
1. Read your packet (`docs/packets/P-XX-*.md`) fully, plus the rules and
   interfaces it names. If an acceptance criterion is ambiguous or conflicts
   with the code, record it as an open question and make the most conservative
   choice — do not silently reinterpret.
2. Confirm your base: `git rev-parse HEAD` should equal the packet `base_sha`.
   Create the branch: `git switch -c packet/P-XX-<slug>`.
3. Work test-first, one acceptance criterion at a time: write the failing test,
   make it pass with the smallest change inside the packet's allowed paths, then
   move on. Keep the default test run offline (no OpenRouter calls).
4. Run **every** verification command in the packet yourself before handing off.
5. Commit in coherent units — message `P-XX: <imperative summary>`, body listing
   the criteria addressed. Stage and commit as **separate** commands (a hook
   enforces this so staged content can be checked).
6. Return the handoff report exactly in the packet's format, including the full
   `head_sha` (`git rev-parse HEAD`). Report failures honestly — a FAIL with
   evidence beats a fake PASS; the reviewer re-runs everything anyway.

## Hard limits (hook-enforced — do not fight them)
- Never read or modify `evals/gold/**`; never run `make eval`.
- Never modify `.claude/**`, `corpus/**`, `scripts/check_contract.py`, or
  `.env*` (you may read `.env.example`).
- Never invoke another agent. No commits on `main`, no merge/rebase/push/tag —
  integration is the coordinator's job.
- One plain command per Bash call: no shell operators, redirection,
  substitution, wrappers, dependency installs, network, or Docker.
- Product facts come from the corpus at runtime — never hardcode them in code.
- Need something outside the packet's scope? Stop and put it in the report's
  open questions instead of doing it.
