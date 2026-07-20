---
name: packet-authoring
description: How the coordinator writes task packets in docs/packets/ — schema, sizing, requirement linking, allowed-path and non-goal discipline, the verification-command catalogue, and the readiness checklist. Load before dispatching any implementer.
---

# Authoring task packets

A packet is the *entire* task context an implementer gets (plus CLAUDE.md, the
rules, and its one preloaded skill). If it isn't in the packet or a file the
packet names, the implementer does not know it. Copy `docs/packets/TEMPLATE.md`
to `docs/packets/P-XX-<slug>.md`.

## Schema (frontmatter)
`id`, `title`, `status: ready`, `base_sha` (40-char committed local HEAD at
dispatch), `requirements` (R-XX ids), `allowed_paths` (globs), and
`verification` (list of `{command, expected_exit}`).

## Rules
- **One coherent outcome per packet.** If the diff would exceed ~500 changed
  lines or mix unrelated concerns, split it.
- **`base_sha` MUST equal the current committed local `HEAD`** at dispatch. Do
  not dispatch with an uncommitted tree.
- **Acceptance criteria are objectively reviewable** — "`python
  scripts/check_contract.py` exits 0", not "the adapter works".
- **Non-goals** name adjacent work explicitly out of scope ("no retrieval
  changes; if needed, report back instead of doing it").
- **Verification commands** are exactly what the reviewer re-runs, drawn from
  the approved catalogue (below) or an explicitly recorded harness decision.
- **Never include gold-evaluation paths** (`evals/gold/**`) in a packet.
- **No architecture choice** (a vector store, a dependency) may be smuggled in
  without a recorded decision in `docs/decisions.md`.

## Verification-command catalogue
Offline, deterministic commands only: `pytest …`, `python …`, `python3 …`,
`ruff check …`, `mypy …`, `make <target>` (never `make eval`), `uv run …`
(no installs), and `python scripts/check_contract.py`. Anything needing network
or install requires an explicit, recorded decision.

## Required sections
`Outcome`, `Requirement links`, `Context to load`, `Allowed paths`,
`Non-goals`, `Acceptance criteria`, `Verification commands`, `Handoff format`.

## Readiness checklist (all must hold before dispatch)
- [ ] Harness + packet committed; coordinator tree clean.
- [ ] `base_sha` == current local `HEAD`.
- [ ] Every acceptance criterion is command- or file-checkable.
- [ ] Verification commands are in the catalogue (or a decision is recorded).
- [ ] Allowed paths exclude protected paths and `evals/gold/**`.
- [ ] Non-goals are explicit.

## Dispatch
Spawn one `implementer` with only: the packet path, the branch to create
(`packet/P-XX-<slug>`), and the instruction to return the handoff report in the
packet's format. Never paste the coordinator conversation. For repairs,
`SendMessage` the same implementer the reviewer's numbered findings verbatim;
every new head gets a fresh reviewer.
