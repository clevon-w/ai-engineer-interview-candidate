---
id: APP-002
title: Interactive CLI
status: merged
base_sha: b4b95b59bd10281a2e8d03ae2f41e09f096aac68
requirements:
  - R-02
  - R-17
  - R-18
  - R-19
  - R-21
allowed_paths:
  - Makefile
  - scripts/chat.sh
  - src/orbitmesh/chat.py
  - src/orbitmesh/cli.py
  - src/orbitmesh/transport.py
  - tests/test_interactive_cli.py
  - tests/test_jsonl_transport.py
verification:
  - command: make test
    expected_exit: 0
  - command: printf 'My node keeps disconnecting.\nexit\n' | make chat
    expected_exit: 0
  - command: printf '{"session_id":"case-1","message":"My node keeps disconnecting"}\n' | ./scripts/chat.sh --jsonl
    expected_exit: 0
  - command: python3 scripts/check_contract.py
    expected_exit: 0
  - command: shasum -a 256 -c .claude/checksums/protected.sha256
    expected_exit: 0
---

# Outcome

Add a concise human-facing terminal mode to the dependency-free APP-001
application. `make chat` and `./scripts/chat.sh` launch the interactive mode;
`./scripts/chat.sh --jsonl` retains its existing external contract. Both modes
must call one shared application-level chat handler backed by the same
deterministic dummy agent and validated response model.

# Committed base

The application base is committed at
`b4b95b59bd10281a2e8d03ae2f41e09f096aac68`. That commit contains the merged
APP-001 implementation, Python 3.9 compatibility repair, approval evidence,
and lifecycle closeout. Before this packet was authored, the unchanged
`python3 scripts/check_contract.py` passed 20/20 checks with zero warnings.

# Requirement links

- `R-02`: advance the process-local session boundary by keeping one generated
  session ID for an interactive run and a distinct ID for the next run. This
  remains deterministic dummy state, not real support-conversation reasoning.
- `R-17`: add the required `make chat` entry point while preserving `setup` and
  `test`; later packets still own `ingest` and `eval`.
- `R-18`: make `scripts/chat.sh` interactive by default while retaining the
  required `--jsonl` adapter. `scripts/ingest.sh` remains deferred.
- `R-19`: preserve APP-001 JSONL framing, response fields, action allowlist,
  session continuity, and stdout/stderr separation.
- `R-21`: keep the protected assignment checker unchanged and green.

# Context and existing architecture

Read `README.md`, `AGENTS.md`, `.claude/rules/application.md`, this packet, and
the `implement-packet` plus `jsonl-contract` skills. Inspect
`scripts/check_contract.py` read-only. Do not load the corpus because this
packet makes no product claims.

APP-001 currently has transport parsing and process lifecycle in
`src/orbitmesh/cli.py`; `DummyAgent` and `TransportResponse` live in
`src/orbitmesh/transport.py`. `run_jsonl` currently invokes `DummyAgent`
directly. Establish one narrow shared application layer, preferably
`src/orbitmesh/chat.py`, with an interface equivalent to:

```python
service.handle(session_id: str, message: str) -> TransportResponse
```

Both `run_jsonl` and the interactive loop must create/use that handler rather
than invoking separate dummy logic. The shared layer owns request validation,
session-aware agent invocation, and validated response production. The two
transport modes own only parsing/prompts, formatting, lifecycle, and
transport-specific error handling. Use dependency injection for streams,
session-ID generation, or the service where it makes deterministic tests
clear; do not introduce a framework.

# Implementation allowed paths

The implementation diff after the committed packet may change only:

- `Makefile`
- `scripts/chat.sh`
- `src/orbitmesh/chat.py`
- `src/orbitmesh/cli.py`
- `src/orbitmesh/transport.py`
- `tests/test_interactive_cli.py`
- `tests/test_jsonl_transport.py`

The coordinator-authored addition of this packet is expected in the complete
`base_sha...head_sha` review diff but is not implementer-owned. The implementer
must not edit this packet or any other documentation. No lint or type-check
command is configured in the current Makefile or `pyproject.toml`, so none is
invented for this packet.

# Protected paths

Never modify:

- `corpus/**`
- `scripts/check_contract.py`
- `.claude/**`
- `.agents/**`
- `docs/harness/**`
- `evals/gold/**`
- `.env` or any `.env.*` file

Do not read hidden/gold evaluation cases or credentials. Do not change any
assignment-supplied source outside the explicit implementation allowlist.

# Functional requirements

1. `make chat` launches interactive mode through the repository-relative
   `scripts/chat.sh` entry point.
2. Interactive mode displays a concise heading, exit instructions, a clear
   `You:` prompt, and an `Assistant:` response label.
3. It accepts multiple messages in one process and reuses one generated,
   non-empty session ID for every forwarded message in that run.
4. A separately started interactive run generates a different session ID.
   Tests must inject a deterministic ID source; production may use the Python
   standard library UUID facility.
5. `exit` and `quit`, case-insensitively and with surrounding whitespace,
   terminate successfully without being sent to the handler.
6. EOF and `KeyboardInterrupt` terminate successfully without a traceback.
7. Empty/whitespace-only input is not forwarded. Reprompt silently or show one
   short validation message.
8. The interactive transport displays `response.response`. It renders each
   citation readably when citations are present, including both `source_id`
   and `locator`; the current dummy may continue returning an empty list.
9. Do not display `action` by default unless the existing design deliberately
   exposes it. The response must still be the same validated model containing
   `response`, `citations`, and an allowlisted `action`.
10. Expected terminal events are handled cleanly. An unexpected fatal internal
    error produces a concise user-facing error, emits no secret or uncontrolled
    traceback, and returns non-zero.
11. JSONL mode retains externally observable APP-001 behavior: one response
    object per non-blank input line, JSON-only stdout, diagnostics on stderr,
    live multi-input processing, clean EOF, repeated-session continuity, and
    separate-session isolation.
12. Setup, tests, and both modes remain dependency-free and offline; no key,
    network, database, Docker daemon, embedding model, or LLM is used.

# Non-goals

- No corpus ingestion, Markdown parsing, chunking, retrieval, citations to
  corpus documents, embeddings, Qdrant, or Docker.
- No OpenRouter, API key, LLM, real support reasoning, troubleshooting facts,
  or new deterministic product-script dialogue.
- No prompt-injection or product guardrail implementation beyond generic input
  validation already needed by the shared handler.
- No persistent sessions or recovery across process restarts.
- No web/graphical UI, TUI framework, colors, animations, banner art,
  telemetry, analytics, or plugins.
- No broad refactor, dependency-heavy CLI framework, README rewrite, ingestion
  script, `make ingest`, `make eval`, CI, or evaluation work.
- Do not change the APP-001 JSONL error contract unless a directly reproduced
  defect makes it necessary; report such a defect before expanding scope.

# Acceptance criteria

1. **AC-1 — Entry point.** Piped smoke input through `make chat` displays the
   heading, exit help, `You:` prompt, and `Assistant:` label, produces one
   assistant response, and exits `0`.
2. **AC-2 — Persistent run.** Deterministic tests prove at least two ordinary
   messages are accepted in one interactive loop before exit.
3. **AC-3 — One session per run.** A recording shared handler observes the
   same generated session ID for every message in one run.
4. **AC-4 — New session per run.** Two separately invoked interactive loops
   receive distinct generated session IDs.
5. **AC-5 — Exit commands.** Tests cover `exit`, `quit`, mixed case, and
   surrounding whitespace; none is forwarded and all exit cleanly.
6. **AC-6 — Empty input.** Blank/whitespace input is not forwarded.
7. **AC-7 — Terminal events.** Injected EOF and `KeyboardInterrupt` exit `0`
   without a traceback; at least one subprocess smoke covers the real entry
   point and clean EOF lifecycle.
8. **AC-8 — Human rendering.** Response text is labeled clearly, and an
   injected response with citations renders every `source_id` and `locator`.
9. **AC-9 — Shared application layer.** Code inspection and tests demonstrate
   that interactive and JSONL modes call the same handler interface; neither
   transport directly implements separate dummy response/session logic.
10. **AC-10 — Validated model.** Both modes consume the same response type
    containing a non-empty `response`, list `citations`, and action in exactly
    `{ask, instruct, resolved, escalate}`.
11. **AC-11 — JSONL regression.** All APP-001 JSONL tests pass unchanged in
    externally observable behavior, including pure stdout and interleaved
    sessions.
12. **AC-12 — Protected checker.** The unchanged
    `python3 scripts/check_contract.py` exits `0` with 20/20 checks passing.
13. **AC-13 — Offline and focused.** No network/key/service/dependency is
    required, implementation changes only allowed paths, and protected
    checksums remain valid.
14. **AC-14 — Exact approval/integration.** A fresh reviewer approves the full
    implementation SHA and `main` integrates that exact SHA as the merge's
    second parent with a matching human-readable review record.
15. **AC-15 — Post-merge smoke.** The coordinator reruns `make test`, the
    interactive pipe smoke, the JSONL pipe smoke, and the unchanged checker on
    integrated `main`, all successfully.

# Exact verification commands

Run from the repository root in this exact order:

```bash
make test
printf 'My node keeps disconnecting.\nexit\n' | make chat
printf '{"session_id":"case-1","message":"My node keeps disconnecting"}\n' | ./scripts/chat.sh --jsonl
python3 scripts/check_contract.py
shasum -a 256 -c .claude/checksums/protected.sha256
```

All commands must exit `0`. The interactive smoke must contain the required
human-facing labels and no traceback. The JSONL smoke's stdout must contain
exactly one parseable response line; its startup diagnostic belongs on stderr.
`make test` must deterministically cover all functional requirements above,
including an actual-entry-point subprocess smoke.

# Expected implementation handoff

Return exactly:

1. Branch name and full implementation `head_sha`.
2. Files changed, with every implementation path matched to the allowlist and
   confirmation that this packet was not edited.
3. AC-1 through AC-15 as `PASS`, `FAIL`, or `PARTIAL`, with concrete evidence.
   AC-14 and AC-15 may be `PENDING COORDINATOR` at implementer handoff.
4. Every exact verification command with actual exit code and concise output.
5. The shared handler interface and which code paths call it.
6. Deviations, assumptions, limitations, risks/debt, and open questions. Do
   not claim review or approval.

# Reviewer instructions

The reviewer receives only this packet path, the full `base_sha`, and the full
implementation `head_sha`. Start in a fresh isolated worktree detached at the
exact head; verify `HEAD` and a clean tracked tree before testing.

1. Inspect the complete `base_sha...head_sha` history and diff. The addition of
   this coordinator-authored packet is the only expected path outside the
   implementation allowlist; confirm the implementation commits do not modify
   it. Reject every other out-of-scope or protected change.
2. Trace AC-1 through AC-15 to implementation and tests. AC-14/AC-15 are
   coordinator completion gates and should be judged ready to integrate rather
   than falsely claimed complete before merge.
3. Rerun every exact verification command independently in order and record
   actual exit codes. Confirm tracked state remains clean afterward.
4. Inspect and test that both modes invoke the same shared application handler,
   that one interactive run reuses its session ID, and a new run gets a new ID.
5. Capture interactive stdout/stderr and JSONL stdout/stderr separately.
   Confirm human labels/citations in interactive mode and JSON-only stdout in
   JSONL mode.
6. Confirm no protected file, hidden/gold eval, corpus content, dependency,
   network, key, vector store, Docker service, LLM, or product logic entered
   the change.
7. Return exactly `APPROVE <full-head-sha>` or `REQUEST_CHANGES` followed by
   numbered `file:line — finding, reproduction, expected, actual` entries.
   There is no conditional approval. Any repaired SHA receives a full new
   review.
