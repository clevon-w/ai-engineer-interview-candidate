---
name: packet-authoring
description: How the coordinator writes task packets in docs/packets/ — template, sizing, requirement linking, non-goals discipline, and the lifecycle from ready to merged. Load before delegating any work to a subagent.
---

# Authoring task packets

A packet is the *entire* context an implementer gets about the task (plus
AGENTS.md, rules, and its preloaded skills). If it isn't in the packet or a
referenced file, the agent doesn't know it.

Template: `references/packet-template.md` → copy to
`docs/packets/P-<nn>-<slug>.md`.

## Rules
- **One reviewable diff per packet.** If the diff would exceed roughly 500
  changed lines or mix unrelated concerns, split it.
- **Requirements**: list the R-xx ids (from `docs/requirements.md`) this
  packet claims to satisfy or advance. The reviewer checks the claim; the
  traceability matrix row is updated on merge.
- **Acceptance criteria** must be checkable by command or file inspection —
  "AC-3: `python scripts/check_contract.py` exits 0", not "adapter works".
- **Non-goals** prevent scope creep: name adjacent things explicitly out
  (e.g. "no retrieval changes; if needed, report back instead").
- **Verification commands** are exactly what the reviewer re-runs. If a
  command needs setup (venv, docker), the packet says so.
- **Constraints** restate: protected paths, offline-by-default tests, budget
  notes for anything calling OpenRouter, and relevant rule files.
- Status field lifecycle: `ready → in-progress → in-review → approved →
  merged`; the coordinator updates it and mirrors it in `docs/status.md`.

## Delegation prompt shape
Spawn the implementer with only: packet path, branch name to create, and the
instruction to return the handoff report in the packet's format. Do not paste
the coordinator conversation. For repairs, SendMessage the same implementer
with the reviewer's numbered findings verbatim.
