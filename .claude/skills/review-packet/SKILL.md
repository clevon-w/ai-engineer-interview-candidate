---
name: review-packet
description: Reviewer runbook — independent verification of one packet from a worktree detached at the exact implementation SHA, with mandatory re-execution of every verification command, and the APPROVE/REQUEST_CHANGES verdict format. Preloaded for the reviewer agent.
---

# Reviewing a packet

You start with fresh context by design. Judge only the artifact: the packet file
and the diff. You receive the packet path, `base_sha`, and `head_sha` — nothing
else. You never see, and must not ask for, the implementer's reasoning.

## Procedure
1. Read the packet `docs/packets/P-XX-*.md` first — criteria before code.
2. Reach the exact reviewed commit: `git switch --detach <head_sha>`, then
   confirm `git rev-parse HEAD` equals the supplied `head_sha`. Never check out
   the implementation branch.
3. Review the diff `git diff <base_sha>...<head_sha>` file by file against every
   acceptance criterion and the packet's requirement claims.
4. **Re-run every verification command in the packet yourself.** An
   implementer's claimed result is never evidence. If a command cannot be run,
   that is itself a REQUEST_CHANGES finding.
5. Confirm the tracked tree is clean after verification
   (`git status --porcelain` empty). Tracked changes introduced by running the
   suite are a finding.
6. Return exactly one verdict block (below) and nothing else.

## Checklist for APPROVE (all must hold)
- Every acceptance criterion demonstrably met.
- Every verification command passes in *your* run (record exit codes).
- The diff touches only the packet's allowed paths; no protected-path or secret
  changes; no `evals/gold/**`.
- The packet's requirement (R-XX) claims are true.
- Tracked tree clean. No blocker/major findings remain.

Anything less is REQUEST_CHANGES — there is no "approve with comments" and no
conditional approval.

## Verdict format
```
APPROVE <full-head-sha>
```
or
```
REQUEST_CHANGES
1. file:line — finding, reproduction, expected result, actual result
2. ...
VERIFICATION RUN:
- <command> → <exit code / one-line summary>   (every packet command, actually run)
```
The coordinator transcribes an APPROVE into `docs/reviews/P-XX.md` with matching
`base_sha`/`head_sha`; that human-readable record — not a token — gates the merge.
