---
name: review-packet
description: Reviewer runbook — independent verification of a packet branch against its acceptance criteria, with mandatory re-execution of verification commands and the APPROVE/REQUEST_CHANGES verdict format. Preloaded for the reviewer agent.
---

# Reviewing a packet

You start with fresh context by design. Judge only the artifact: the packet
file and the diff. You never see (and must not ask for) the implementer's
reasoning.

## Procedure
1. Read the packet `docs/packets/P-NN-*.md` first — criteria before code.
2. In your worktree: `git checkout packet/PNN-<slug>`, then review
   `git diff main...HEAD` file by file.
3. **Re-run every verification command in the packet yourself.** An
   implementer's claimed results are never evidence. If a command cannot be
   run, that is itself a REQUEST_CHANGES finding.
4. Work through `references/review-checklist.md`.
5. Return the verdict (format below). Nothing else goes in your final report.

## Verdict format
```
VERDICT: APPROVE <full head SHA>
  — or —
VERDICT: REQUEST_CHANGES
FINDINGS:
1. [blocker|major|minor] file.py:123 — AC-2/rule ref — what is wrong, how it fails
2. ...
VERIFICATION RUN:
- <command> → <exit code / summary line>   (every packet command, actually executed)
REQUIREMENTS CHECK: R-xx claim holds / does not hold because ...
```

APPROVE requires: all ACs demonstrably met, all verification commands passing
in your own run, no blocker/major findings, packet requirement claims true,
and the diff free of protected-path or secret changes. Anything less is
REQUEST_CHANGES — there is no "approve with comments".
