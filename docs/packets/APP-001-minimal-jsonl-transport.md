---
id: APP-001
title: Minimal JSONL Transport
status: merged
base_sha: 8f1ef1bae5b7ecea17a37b1b3fb0e1da6f5f7ad4
requirements:
  - R-02
  - R-17
  - R-18
  - R-19
  - R-21
allowed_paths:
  - Makefile
  - pyproject.toml
  - src/orbitmesh/**
  - scripts/chat.sh
  - tests/test_jsonl_transport.py
verification:
  - command: make setup
    expected_exit: 0
  - command: make test
    expected_exit: 0
  - command: python3 scripts/check_contract.py
    expected_exit: 0
---

# Outcome

Deliver the first executable OrbitMesh application slice: an installable,
dependency-free Python package whose `./scripts/chat.sh --jsonl` process uses a
deterministic dummy agent and satisfies the assignment-supplied JSONL transport
contract. The process must remain alive for multiple interleaved sessions.

# Requirement links

- `R-02`: establish process-local continuity for repeated session IDs and
  isolation between different IDs. This is transport state only, not
  conversation reasoning.
- `R-17`: provide offline `make setup` and `make test` targets for this slice;
  the remaining required Make targets belong to later packets.
- `R-18`: provide the stable executable `./scripts/chat.sh --jsonl` adapter;
  ingestion is explicitly deferred.
- `R-19`: fully implement JSONL framing, required response fields, allowed
  actions, and stdout/stderr separation.
- `R-21`: pass the protected `scripts/check_contract.py` unchanged.

# Context to load

Read `README.md`, `AGENTS.md`, `.claude/rules/application.md`, and the
`jsonl-contract` plus `implement-packet` skills. Inspect
`scripts/check_contract.py` read-only to understand its probes. Do not load the
corpus: this packet makes no product claims and performs no retrieval.

# Allowed paths

- `Makefile`
- `pyproject.toml`
- `src/orbitmesh/**`
- `scripts/chat.sh`
- `tests/test_jsonl_transport.py`

No other path may appear in the implementation diff. Stop and report if an
acceptance criterion appears to require another path.

# Protected paths

Never modify:

- `corpus/**`
- `scripts/check_contract.py`
- `.claude/checksums/**`
- `.claude/**`
- `.agents/**`
- `evals/gold/**`
- `.env` or any `.env.*` file

The implementation must not read or print credentials. `.env.example` is not
needed for this packet.

# Interfaces

Input is one JSON object per stdin line:

```json
{"session_id":"case-1","message":"hello"}
```

For every non-blank input line, write exactly one JSON object followed by one
newline and flush it immediately. Every response object contains:

```json
{"response":"non-empty deterministic text","citations":[],"action":"ask"}
```

`action` is always one of `ask`, `instruct`, `resolved`, or `escalate`.
The dummy may include the per-session turn number in `response` to make state
isolation observable. It must not include product guidance or fabricated
citations. Logs, startup diagnostics, and malformed-input diagnostics go only
to stderr. EOF ends the process cleanly.

# Non-goals

- No corpus ingestion, chunking, retrieval, citations to corpus material, or
  embeddings.
- No real conversation reasoning, troubleshooting logic, or product facts.
- No input/output safety guardrails beyond robust JSON framing.
- No OpenRouter or other paid API integration and no API-key requirement.
- No Qdrant, Docker, network access, or external runtime dependency.
- No interactive terminal UI beyond the required JSONL adapter.
- No `scripts/ingest.sh`, `make ingest`, `make eval`, evaluation suite, CI, or
  design note; later packets own them.

# Acceptance criteria

1. **AC-1 — Installable package.** `make setup` creates an isolated local
   environment and installs the project without network access or third-party
   runtime dependencies; the installed package imports successfully.
2. **AC-2 — Persistent process.** One `./scripts/chat.sh --jsonl` process
   accepts at least three input messages without exiting between them and exits
   successfully after stdin closes.
3. **AC-3 — One-to-one framing.** Every non-blank input line produces exactly
   one newline-terminated output line; three inputs produce exactly three
   outputs with no extra stdout.
4. **AC-4 — JSON-only stdout.** Every stdout line parses as one JSON object;
   banners, logs, warnings, tracebacks, and diagnostics never appear there.
5. **AC-5 — stderr diagnostics.** A deterministic startup diagnostic is
   observable on stderr, and malformed-input diagnostics (if emitted) also go
   only to stderr.
6. **AC-6 — Required response shape.** Every valid request yields a non-empty
   string `response`, a list `citations`, and an `action` field.
7. **AC-7 — Restricted actions.** Every output action belongs to exactly
   `{ask, instruct, resolved, escalate}`.
8. **AC-8 — Repeated sessions.** Reusing a session ID is accepted and advances
   only that session's deterministic turn counter.
9. **AC-9 — Session isolation.** Interleaved distinct session IDs maintain
   independent counters and do not leak messages or state into each other.
10. **AC-10 — Protected checker passes.** `python3 scripts/check_contract.py`
    exits `0` without any change to that file.
11. **AC-11 — Offline and free.** Setup and all verification commands require
    no paid API key, vector database, Docker service, or network access.
12. **AC-12 — Focused diff.** The implementation changes only the allowed
    paths, leaves every protected checksum valid, and introduces no product
    fact or retrieval placeholder masquerading as a real answer.

# Verification commands

Run from the repository root, in this exact order:

```bash
make setup
make test
python3 scripts/check_contract.py
```

All commands must exit `0`. `make test` must exercise persistence, exact
line-count framing, JSON-only stdout, stderr separation, all required fields,
the action allowlist, repeated-session continuity, session isolation, clean
EOF shutdown, and package importability. Tests must be deterministic and
offline.

# Expected implementation handoff

Return exactly:

1. Branch name and full implementation `head_sha`.
2. Files changed, confirming every path is in the allowlist.
3. AC-1 through AC-12 as `PASS`, `FAIL`, or `PARTIAL`, each with concrete test
   or command evidence.
4. Each verification command with its actual exit code and concise output
   summary.
5. Deviations, assumptions, known limitations, new risks/debt, and open
   questions. Report failures honestly; do not claim approval.

# Reviewer instructions

Review from a fresh worktree detached at the supplied full implementation SHA.
Receive only this packet path, `base_sha`, and `head_sha`; do not use the
implementer's transcript or claimed results.

1. Confirm `HEAD` is detached at the exact `head_sha` and the tracked tree is
   clean.
2. Confirm `base_sha` resolves to the committed harness baseline and inspect
   the complete `base_sha...head_sha` diff.
3. Reject any changed path outside the allowlist or any protected-file change.
4. Run every verification command above independently and record actual exit
   codes.
5. Inspect the tests and implementation for all twelve acceptance criteria;
   explicitly check interleaved sessions and stdout/stderr capture.
6. Confirm no network, paid key, Docker, Qdrant, corpus read, or third-party
   runtime dependency is required.
7. Return exactly `APPROVE <full-head-sha>` or `REQUEST_CHANGES` followed by
   numbered `file:line — finding, reproduction, expected, actual` entries.
   There is no conditional approval.
