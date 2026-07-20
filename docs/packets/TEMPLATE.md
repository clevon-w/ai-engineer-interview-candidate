---
id: P-XX
title: concise outcome
status: ready
base_sha: 0000000000000000000000000000000000000000
requirements:
  - R-XX
allowed_paths:
  - path/**
verification:
  - command: exact approved command
    expected_exit: 0
---

# Outcome
One coherent capability this packet delivers. What is true after merge that was
not true before.

# Requirement links
Which `R-XX` from `docs/requirements.md` this packet satisfies or advances, and
how the reviewer can confirm the claim.

# Context to load
Files, rules, and skills the implementer must read. Enough to work without the
coordinator's conversation. Name any additional skill the packet requires.

# Allowed paths
The globs the diff may touch. Must exclude protected paths and `evals/gold/**`.

# Non-goals
Adjacent work explicitly out of scope. "If you find you need X, stop and report
it in the handoff — do not do it."

# Acceptance criteria
Numbered, each objectively reviewable by command or file inspection.
1. AC-1 — …
2. AC-2 — …

# Verification commands
The exact commands the reviewer will re-run (from the approved catalogue).
Offline and deterministic.

# Handoff format
What the implementer returns: the full `head_sha`, files changed, tests added,
each verification command with its actual result, assumptions, known
limitations, and open questions. Report failures honestly.
