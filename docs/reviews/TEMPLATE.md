---
packet_id: P-XX
base_sha: 0000000000000000000000000000000000000000
head_sha: 0000000000000000000000000000000000000000
reviewer: reviewer
verdict: APPROVE
tracked_tree_clean: true
verification:
  - command: exact command
    exit_code: 0
---

# Acceptance criteria
Each criterion from the packet with a met / not-met judgement and the evidence.
1. AC-1 — met — …
2. AC-2 — met — …

# Verification evidence
Every verification command the reviewer re-ran, with its actual exit code and a
one-line summary. These are the reviewer's own results, not the implementer's.

# Findings
Numbered `file:line — finding, reproduction, expected, actual`. Empty for an
APPROVE. For REQUEST_CHANGES, set `verdict` accordingly and list the blockers.

# Verdict
`APPROVE <full-head-sha>` or `REQUEST_CHANGES`. There is no conditional
approval. This record is transcribed from the reviewer's final output, has no
unresolved findings for an APPROVE, and is added during the pending merge so it
becomes part of the merge commit — it is human-readable evidence, not a token.
